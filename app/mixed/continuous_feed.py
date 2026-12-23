"""Durable normalized delivery from the fixed read gateway, separate from trading.

Unknown entitlement, missing executable sizes and unreviewed contracts stay blocked.
This module never imports a model worker or submits an order.
"""

import asyncio
import fcntl
import os
import sqlite3
import time
from datetime import timedelta
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from jsonschema.exceptions import ValidationError as SchemaError
from pydantic import Field, model_validator

from app.mixed.carry import SwingCarryIntent
from app.mixed.sources import StockCycleInput
from app.mixed.stock_models import StockInstrument
from app.mixed.swing_feed import SwingHistoryPolicy
from app.mixed.scope_feed import ScopeFeedBinding
from app.options.coordinator import DegenFrame
from app.options.earnings_context import CompanyEarningsBinding, for_delivery
from app.options.engine import clock, fingerprint
from app.options.models import Name, OptionInstrument, OptionRecord
from app.options.read_capture import CapturePolicy, CaptureResult, collect
from app.options.read_gateway import CapturePlan, ReadSample, same_schema_contract
from app.options.read_mapping import (
    equity_history,
    equity_and_stock_quotes,
    option_quotes_and_metadata,
    reviewed_schemas,
)
from app.options.runtime_models import PortfolioRuntimePacket
from app.options.selection import OptionInventory


class FeedPolicy(OptionRecord):
    version: Literal["portfolio-continuous-feed-v2"] = "portfolio-continuous-feed-v2"
    population_id: Name
    observed_simulation: Literal["robinhood-observed-v1"] | None = Field(
        default=None, exclude_if=lambda v: v is None
    )
    stocks: tuple[StockInstrument, ...] = Field(min_length=1, max_length=2)
    candidates: tuple[OptionInstrument, ...] = Field(default=(), max_length=8)
    poll_seconds: int = Field(default=10, strict=True, ge=5, le=30)
    calls_per_minute: int = Field(default=24, strict=True, ge=1, le=120)
    capture: CapturePolicy
    swing_history: SwingHistoryPolicy | None = Field(default=None, exclude_if=lambda v: v is None)
    company_earnings: CompanyEarningsBinding | None = Field(default=None, exclude_if=lambda v: v is None)
    swing_observed_simulation: Literal["robinhood-observed-v1"] | None = Field(default=None, exclude_if=lambda v: v is None)

    scope_binding: ScopeFeedBinding | None = Field(default=None, exclude_if=lambda v: v is None)

    carry_intents: tuple[SwingCarryIntent, ...] = Field(
        default=(), max_length=32, exclude_if=lambda v: not v
    )

    @model_validator(mode="after")
    def carry_schedule(self):
        if self.swing_observed_simulation is not None and (self.observed_simulation is None or self.swing_history is None):
            raise ValueError("Observed Swing requires explicit PAPER data basis and history enrollment")
        if any(i.simulation_terms is not None for i in self.candidates) and self.observed_simulation is None:
            raise ValueError("Simulated contract terms require explicit observed simulation")
        if self.scope_binding is not None and (self.observed_simulation is None or len(self.candidates) > 7):
            raise ValueError("Scope requires observed PAPER data and one reserved candidate slot")
        sessions = tuple(i.target_session for i in self.carry_intents)
        if len(set(sessions)) != len(sessions) or (sessions and self.swing_history is None):
            raise ValueError("Unique carry sessions and explicit Swing history enrollment required")
        return self


def carry_intent_for(policy, target):
    return next((i for i in policy.carry_intents if i.target_session == target), None)


def planned(policy, held, now, window, *, cycle):
    """Deduplicate held/candidate contracts and shared equity reads before spending quota."""
    symbols = tuple(i.symbol for i in policy.stocks)
    if len(set(symbols)) != len(symbols) or not set(symbols) <= {"SPY", "QQQ"}:
        raise ValueError("Reviewed equity feed universe required")
    if any(i.provider != "robinhood" for i in (*policy.stocks, *policy.candidates, *held)):
        raise ValueError("Reviewed Robinhood instrument identities required")
    stock_ids = {i.instrument_id: i for i in policy.stocks}
    options = {i.instrument_id: i for i in policy.candidates if now < i.contract.last_trading_at}
    scope = policy.scope_binding
    if scope is not None and now < scope.instrument.contract.last_trading_at:
        options[scope.instrument.instrument_id] = scope.instrument
    for i in held:
        if isinstance(i, StockInstrument):
            if stock_ids.get(i.instrument_id) != i:
                raise ValueError("Held stock missing from reviewed feed universe")
        else:
            if i.contract.underlying not in symbols and not (scope is not None and i.contract.underlying == "SPX" and i.contract.root == "SPXW"):
                # Keep supported peers updating. The normalized envelope records
                # this exact held contract as unavailable; no quote is invented.
                continue
            if i.instrument_id in options and options[i.instrument_id] != i:
                raise ValueError("Held option metadata conflicts with reviewed catalog")
            options[i.instrument_id] = i
    if len(options) > 10:
        raise ValueError("Held plus candidate read capacity exceeded")
    calls = [
        ReadSample(label="equities", tool="get_equity_quotes", arguments={"symbols": list(symbols)})
    ]
    ids = sorted(options)
    for offset in range(0, len(ids), 8):
        calls.append(
            ReadSample(
                label="options" if offset == 0 else "options-held-overflow",
                tool="get_option_quotes",
                arguments={"instrument_ids": ids[offset:offset + 8]},
            )
        )
    if cycle and window is not None:
        end = now - timedelta(seconds=now.timestamp() % 300)
        if end > window.opens_at:
            calls.insert(0,
                ReadSample(
                    label="history",
                    tool="get_equity_historicals",
                    arguments={
                        "symbols": list(symbols),
                        "start_time": window.opens_at.isoformat(),
                        "end_time": end.isoformat(),
                        "interval": "5minute",
                        "bounds": "regular",
                        "adjustment_type": "split",
                    },
                )
            )
    return CapturePlan(
        purpose="SCHEMA_MAPPING_EVIDENCE",
        symbols=symbols,
        instrument_ids=tuple(sorted(options)),
        calls=tuple(calls),
    ), tuple(options.values())


def normalize(
    policy,
    schemas,
    captured,
    catalog,
    held,
    *,
    sequence,
    now,
    history_issues=(),
    source_settings=None,
    swing_sources=None,
    swing_evidence=None,
    scope_capture=None,
    scope_record=None,
):
    """A successful transport never upgrades unknown data into execution authority."""
    captured = CaptureResult.model_validate(captured.model_dump())
    if (
        not same_schema_contract(captured.schemas, schemas)
        or captured.plan is None
    ):
        raise ValueError("Original schema-bound capture required")
    if not captured.started_at <= captured.collected_at <= now:
        raise ValueError("Original capture clocks required")
    # Admission binds the enrolled consumer contract; payload validation must use
    # the actual discovered schema retained with these original responses.
    schemas = captured.schemas
    quotes, underlyings, stocks, histories, metadata = (), (), (), (), ()
    issues = list(history_issues)
    optional = tuple(
        c
        for c in captured.plan.calls
        if c.tool == "get_equity_historicals"
        and (
            (c.label == "history" and c.arguments.get("interval") == "5minute")
            or (
                policy.swing_history is not None
                and c.label.startswith("swing-")
                and c.arguments.get("interval") in {"day", "hour", "30minute"}
            )
        )
    )
    if (
        len(captured.observations) > len(captured.plan.calls)
        or (
            captured.status == "COMPLETE" and len(captured.observations) != len(captured.plan.calls)
        )
        or (captured.status == "FAILED" and not optional)
    ):
        raise ValueError("Complete required market-read coverage required")
    optional_failed = False

    def unavailable(call):
        issue = (
            "INTRADAY_HISTORY_UNAVAILABLE"
            if call.label == "history"
            else "SWING_HISTORY_UNAVAILABLE"
        )
        if issue not in issues:
            issues.append(issue)

    for index, call in enumerate(captured.plan.calls):
        receipt = captured.observations[index] if index < len(captured.observations) else None
        if receipt is None and captured.status == "FAILED" and call in optional:
            optional_failed = True
            unavailable(call)
            continue
        if (
            receipt is None
            or receipt.get("label") != call.label
            or receipt.get("tool") != call.tool
        ):
            raise ValueError("Original read receipt coverage changed")
        if receipt.get("completed") is not True:
            if captured.status == "FAILED" and call in optional:
                optional_failed = True
                unavailable(call)
                continue
            raise ValueError("Required original market read incomplete")
        from app.options.read_mapping import instant
        received = instant(receipt.get("received_at", captured.collected_at))
        if not captured.started_at <= received <= captured.collected_at:
            raise ValueError("Original receipt outside capture clocks")
        args = (schemas, call, receipt["raw"])
        if call.tool == "get_equity_quotes":
            for one, raw in available_quotes(*args, issues=issues):
                try:
                    u, s = equity_and_stock_quotes(
                        schemas,
                        one,
                        raw,
                        received_at=received,
                        instruments=tuple(
                            i for i in policy.stocks if i.symbol in one.arguments["symbols"]
                        ),
                    )
                    underlyings += u
                    stocks += s
                except (ValueError, TypeError, ArithmeticError):
                    issues.append("UNUSABLE_EQUITY:" + one.arguments["symbols"][0])
        elif call.tool == "get_option_quotes":
            for one, raw in available_quotes(*args, issues=issues):
                items = tuple(
                    i for i in catalog if i.instrument_id in one.arguments["instrument_ids"]
                )
                try:
                    q, m = option_quotes_and_metadata(
                        schemas, one, raw, received_at=received, instruments=items
                    )
                    quotes += q
                    metadata += m
                except (ValueError, TypeError, ArithmeticError):
                    issues.append("UNUSABLE_OPTION:" + one.arguments["instrument_ids"][0])
        elif call.tool == "get_equity_historicals":
            if call.label.startswith("swing-") and policy.swing_history is not None:
                # This original capture is separately normalized into the durable
                # pre-open cache. It is not a current intraday strategy frame.
                continue
            try:
                histories = equity_history(*args, received_at=received)
            except (ValueError, TypeError, ArithmeticError, SchemaError):
                if call not in optional:
                    raise
                unavailable(call)
        else:
            raise ValueError("Only reviewed normalized mappings may deliver runtime inputs")
    if captured.status == "FAILED" and not optional_failed:
        issues.append("CAPTURE_INCOMPLETE")
    held_ids = {i.instrument_id for i in held}
    candidate_ids = {i.instrument_id for i in policy.candidates}
    if policy.scope_binding is not None:
        candidate_ids.add(policy.scope_binding.instrument.instrument_id)
    candidate_quotes = tuple(q for q in quotes if q.instrument.instrument_id in candidate_ids)
    held_quotes = tuple(
        q
        for q in quotes
        if q.instrument.instrument_id in held_ids
        and q.instrument.instrument_id not in candidate_ids
    )
    inventories = []
    for symbol in (i.symbol for i in policy.stocks):
        items = tuple(
            m
            for m in metadata
            if m.instrument.instrument_id in candidate_ids
            and m.instrument.contract.underlying == symbol
            and m.instrument.contract.expiration
            == now.astimezone(ZoneInfo("America/New_York")).date()
        )
        if items:
            inventories.append(
                OptionInventory(
                    request_id=captured.request_id,
                    symbol=symbol,
                    expiration=items[0].instrument.contract.expiration,
                    source=items[0].source,
                    source_at=min(m.source_at for m in items),
                    received_at=max(m.received_at for m in items),
                    entitlement="UNKNOWN",
                    complete=all(m.complete for m in items),
                    contracts=items,
                )
            )
    frame = DegenFrame(
        portfolio_version="portfolio-frame-v2",
        stocks=tuple(StockCycleInput(quote=q) for q in stocks),
        quotes=candidate_quotes,
        held_quotes=held_quotes,
        underlyings=underlyings,
        histories=histories,
        inventories=tuple(inventories),
    )
    scope_action = None
    if source_settings is not None:
        if (
            source_settings.limits.population_id != policy.population_id
            or source_settings.stock_policy is None
            or source_settings.stock_policy.instruments != policy.stocks
        ):
            raise ValueError("Matching runtime owner and stock universe required")
        if (
            source_settings.stock_policy.swing is not None
            or source_settings.swing_policy is not None
        ):
            from app.mixed.swing_binding import policy_from_settings
            from app.mixed.swing_delivery import assemble

            frame, missing = assemble(
                frame,
                swing_sources,
                policy_from_settings(
                    source_settings,
                    policy.candidates,
                    carry_intent_for(policy, now.astimezone(ZoneInfo("America/New_York")).date()),
                    observed_simulation=policy.swing_observed_simulation,
                ),
                metadata,
                swing_evidence,
                now=now,
            )
            issues.extend(missing)
            if missing or history_issues:
                frame = DegenFrame.model_validate(
                    frame.model_dump() | {
                        "swing_unavailable": True, "swing": (), "swing_batches": (),
                        "stocks": tuple(StockCycleInput(quote=x.quote) for x in frame.stocks),
                    }
                )
        if policy.scope_binding is not None:
            from app.mixed.scope_feed import deliver
            try:
                frame, scope_action, scope_issues = deliver(
                    policy.scope_binding, scope_capture, frame, metadata, now=now,
                    settings=source_settings, sequence=sequence, record=scope_record)
            except (ValueError, KeyError, TypeError, ArithmeticError):
                # Reject this optional strategy's evidence, not its usable peers.
                # No provider payload or inferred substitute enters the packet.
                scope_action, scope_issues = None, ('SCOPE_INPUT_REJECTED',)
            issues.extend(scope_issues)
        if source_settings.scope_policy is not None and frame.scope is None:
            issues.append("SCOPE_CURRENT_INPUT_UNAVAILABLE")
    elif swing_sources is not None or swing_evidence is not None:
        raise ValueError("Swing delivery requires enrolled runtime settings")
    # Missing family sources cannot create candidates for that family, but do
    # not discard ordinary strategy inputs. Shared quote/history failures still
    # block the cycle; active Scope watches retain their native coverage guard.
    cycle_issues = [
        issue for issue in issues
        if not issue.startswith(("SCOPE_", "SPX_"))
        and not (
            frame.swing_unavailable
            and (issue.startswith("SWING_") or issue in history_issues)
        )
    ]
    cycle = bool(histories) and len(stocks) == len(policy.stocks) and not cycle_issues
    if not cycle or scope_action is not None:
        frame = market_frame(frame)
    if policy.observed_simulation is not None:
        if source_settings is None or source_settings.limits.mode != "PAPER":
            raise ValueError("Observed simulation requires explicit PAPER runtime settings")
        from app.mixed.observed_simulation import annotate

        frame = annotate(frame)
    packet = PortfolioRuntimePacket(
        population_id=policy.population_id,
        sequence=sequence,
        recorded_at=now,
        kind="WATCH" if scope_action else ("CYCLE" if cycle else "MARKET"),
        action=scope_action,
        company_earnings=for_delivery(policy.company_earnings, now),
        coverage_issues=tuple(issues)
        + tuple(
            "UNREVIEWED_HELD_MAPPING:" + i.instrument_id
            for i in held
            if isinstance(i, OptionInstrument)
            and i.contract.underlying not in {*[s.symbol for s in policy.stocks], *( ["SPX"] if policy.scope_binding else [])}
        ),
        frame=frame,
    )
    return bounded_delivery(packet)


def market_frame(frame):
    """Keep all protection books while removing CYCLE-only strategy context."""
    return DegenFrame.model_validate(
        frame.model_dump()
        | {
            "histories": (),
            "inventories": (),
            "swing": (),
            "swing_batches": (),
            "stocks": tuple(StockCycleInput(quote=s.quote) for s in frame.stocks),
        }
    )


def bounded_delivery(packet):
    """Oversized strategy context must not make held-market delivery unreadable."""
    from app.options.runtime import MAX_PACKET_BYTES

    if len(packet.model_dump_json().encode()) <= MAX_PACKET_BYTES:
        return packet
    packet = PortfolioRuntimePacket.model_validate(
        packet.model_dump()
        | {
            "kind": "MARKET",
            "frame": market_frame(packet.frame),
            "coverage_issues": (*packet.coverage_issues, "RUNTIME_STRATEGY_PACKET_CAPACITY"),
        }
    )
    if len(packet.model_dump_json().encode()) > MAX_PACKET_BYTES:
        raise ValueError("Market evidence exceeds runtime packet capacity")
    return packet


def available_quotes(schemas, call, raw, *, issues):
    """Validate the complete wire response, then map only exact available subjects.

    Missing data is recorded separately. Extra/duplicate identities are rejected.
    The original unmodified batch response stays in the durable capture receipt.
    """
    from app.options.read_mapping import response

    _, data = response(schemas, call, raw, call.tool)
    field, key = (
        ("symbols", "symbol")
        if call.tool == "get_equity_quotes"
        else ("instrument_ids", "instrument_id")
    )
    expected = call.arguments[field]
    missing = ()
    if field == "symbols" and data.get("not_found"):
        missing = data["not_found"]
        if (len(missing) > len(expected) or len(set(missing)) != len(missing)
                or any(symbol not in expected for symbol in missing)):
            raise ValueError("Unexpected or duplicate missing equity symbol")
        # Each synthetic single-symbol response below contains only a verified
        # peer. Do not forward batch omissions into that peer's strict mapper.
        data = {k: v for k, v in data.items() if k != "not_found"}
    found = {}
    for row in data["results"] or []:
        if not isinstance(row, dict) or not isinstance(row.get("quote"), dict):
            continue
        identity = row["quote"][key]
        if identity not in expected or identity in found:
            raise ValueError("Unexpected or duplicate batched quote")
        found[identity] = row
    result = []
    for identity in expected:
        if identity not in found:
            issues.append("MISSING_QUOTE:" + identity)
            continue
        if identity in missing:
            issues.append("UNUSABLE_EQUITY:" + identity)
            continue
        one = ReadSample(label=call.label, tool=call.tool, arguments={field: [identity]})
        sliced = {
            **raw,
            "structuredContent": {
                **raw["structuredContent"],
                "data": {**data, "results": [found[identity]]},
            },
        }
        result.append((one, sliced))
    return result


class ContinuousFeed:
    """One collector lease, persisted quotas/sequences, atomic file delivery and recovery."""

    def __init__(self, directory, policy, schemas, *, create=False):
        self.directory = Path(directory)
        if not self.directory.is_absolute():
            raise ValueError("Absolute dedicated feed directory required")
        self.policy = FeedPolicy.model_validate(policy.model_dump())
        self.cycle_needed = None
        self.delivery_event = None
        self._checked_history = None
        self._checked_binding = None
        self._tick_active = False
        self.schemas = reviewed_schemas(schemas)
        if create:
            self.directory.mkdir(mode=0o700)
        from app.options.operator_inbox import private_directory

        private_directory(self.directory)
        self.lock = os.open(
            self.directory / "collector.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600
        )
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            database = self.directory / "collector.db"
            if create == database.exists():
                raise ValueError("Explicit new or existing feed enrollment required")
            if create:
                fd = os.open(database, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.close(fd)
            self.db = sqlite3.connect(database)
            self.db.row_factory = sqlite3.Row
            frozen = fingerprint({"policy": self.policy, "schemas": self.schemas})
            if create:
                self.db.executescript(
                    "CREATE TABLE control(id INTEGER PRIMARY KEY,configuration TEXT NOT NULL); CREATE TABLE attempts(sequence INTEGER PRIMARY KEY,started_at TEXT NOT NULL,calls INTEGER NOT NULL,status TEXT NOT NULL,request_hash TEXT NOT NULL,raw_json TEXT,packet_json TEXT,packet_hash TEXT);"
                )
                self.db.execute("INSERT INTO control VALUES(1,?)", (frozen,))
                if self.policy.swing_history is not None:
                    self.db.execute(
                        "CREATE TABLE swing_history(target_session TEXT PRIMARY KEY,attempt_sequence INTEGER NOT NULL,payload_json TEXT NOT NULL,payload_hash TEXT NOT NULL)"
                    )
                    self.db.execute(
                        "CREATE TABLE swing_read_budget(sequence INTEGER PRIMARY KEY,calls INTEGER NOT NULL)"
                    )
            from app.mixed.feed_rollover import load_rollovers

            self.rollovers = load_rollovers(self.db, self.policy, self.schemas)
            self.db.execute("CREATE INDEX IF NOT EXISTS attempts_started_at ON attempts(started_at)")
            self.db.execute('CREATE TABLE IF NOT EXISTS attempt_timings(sequence INTEGER PRIMARY KEY,payload_json TEXT NOT NULL)')
            self.db.execute('CREATE TABLE IF NOT EXISTS cycle_requests(sequence INTEGER PRIMARY KEY,requested INTEGER NOT NULL)')
            self.db.execute("UPDATE attempts SET status='INTERRUPTED' WHERE status='STARTED'")
            self.db.commit()
            self.recover()
        except BaseException:
            if hasattr(self, "db"):
                self.db.close()
            os.close(self.lock)
            raise

    def close(self):
        self.db.close()
        os.close(self.lock)

    def policy_for(self, target):
        from app.mixed.feed_rollover import policy_for

        return policy_for(self.policy, self.rollovers, target)

    def swing_snapshot(self, target):
        """Revalidate cached native histories against the retained original capture."""
        if self.policy.swing_history is None:
            raise ValueError("Swing history collection not enrolled")
        row = self.db.execute(
            "SELECT * FROM swing_history WHERE target_session=?", (target.isoformat(),)
        ).fetchone()
        if row is None:
            return None
        from app.mixed.swing_feed import SwingHistorySnapshot, snapshot
        from app.options.read_capture import policy_digest
        attempt = self.db.execute(
            "SELECT raw_json, request_hash FROM attempts WHERE sequence=?", (row["attempt_sequence"],)
        ).fetchone()
        if attempt is None or attempt["raw_json"] is None:
            raise ValueError("Original Swing capture missing")
        # Keep one verified original per collector. Compare actual stored bytes, not
        # only the claimed hashes. Restart or a changed input forces full verification.
        inputs = (target, tuple(row), tuple(attempt), fingerprint(self.schemas),
                  fingerprint(self.policy.capture), fingerprint(self.policy_for(target).swing_history),
                  tuple(i.symbol for i in self.policy.stocks))
        if self._checked_history and self._checked_history[0] == inputs:
            return self._checked_history[1].model_copy(deep=True)
        value = SwingHistorySnapshot.model_validate_json(row["payload_json"])
        captured = CaptureResult.model_validate_json(attempt["raw_json"])
        if (
            value.target_session != target
            or fingerprint(value) != row["payload_hash"]
            or captured.policy_sha256 != policy_digest(self.policy.capture)
            or not same_schema_contract(captured.schemas, self.schemas)
            or captured.plan is None
            or fingerprint(captured.plan) != attempt["request_hash"]
            or value
            != snapshot(
                self.policy_for(target).swing_history,
                tuple(i.symbol for i in self.policy.stocks),
                self.schemas,
                captured,
            )
        ):
            raise ValueError("Stored Swing history binding changed")
        self._checked_history = (inputs, value.model_copy(deep=True))
        return value

    def recover(self):
        row = self.db.execute(
            "SELECT * FROM attempts WHERE packet_json IS NOT NULL ORDER BY sequence DESC LIMIT 1"
        ).fetchone()
        if row:
            packet = PortfolioRuntimePacket.model_validate_json(row["packet_json"])
            if fingerprint(packet) != row["packet_hash"]:
                raise ValueError("Retained normalized feed changed")
            self.publish(packet)

    def publish(self, packet):
        destination = self.directory / "feed.json"
        if destination.exists():
            from app.options.runtime import read_packet

            previous = read_packet(destination)
            row = self.db.execute(
                "SELECT packet_hash FROM attempts WHERE sequence=?", (previous.sequence,)
            ).fetchone()
            if (
                row is None
                or fingerprint(previous) != row[0]
                or previous.sequence > packet.sequence
            ):
                raise ValueError("Feed file is not an owned delivered prefix")
        temporary = self.directory / (".delivery-" + str(packet.sequence))
        fd = os.open(temporary, os.O_CREAT | os.O_TRUNC | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as stream:
            stream.write(packet.model_dump_json())
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, destination)
        from app.options.operator_inbox import sync_directory

        sync_directory(self.directory)

    async def tick(self, **kwargs):
        if self._tick_active:
            return {'status': 'CAPTURE_IN_PROGRESS'}
        self._tick_active = True
        try:
            result = await self._tick(**kwargs)
            if self.delivery_event is not None and result["status"] == "DELIVERED":
                self.delivery_event.set()
            return result
        finally:
            self._tick_active = False

    async def _tick(
        self,
        *,
        now,
        held=(),
        window=None,
        reader=collect,
        source_settings=None,
        swing_evidence=None,
        scope_state=None,
        paid_scope_refresh=None,
    ):
        from app.mixed.feed_timing import AttemptTimer
        timing = AttemptTimer()
        now = clock(now)
        if paid_scope_refresh is not None:
            from app.mixed.scope_refresh import validate_ticket
            validate_ticket(self, paid_scope_refresh, now)
        last = self.db.execute("SELECT sequence,status,started_at FROM attempts ORDER BY sequence DESC LIMIT 1").fetchone()
        from datetime import datetime

        if last:
            if last["status"] == "STARTED":
                return {"status": "CAPTURE_IN_PROGRESS"}
            if last["status"] == "NORMALIZED":
                self.recover()
            previous = datetime.fromisoformat(last["started_at"])
            if now < previous:
                raise ValueError("Collector clock regressed")
            from app.mixed.scope_schedule import spacing
            if paid_scope_refresh is None and (now - previous).total_seconds() < spacing(self, now):
                return {"status": "RATE_LIMITED"}
        slot = int(now.timestamp()) // 300
        # A quote rejected on the first poll must not consume the entire scan
        # interval. Retry at the normal poll cadence, at most three attempts,
        # stopping once a CYCLE is delivered. Persisted attempts bound retries
        # across restart, including failed captures and MARKET downgrades.
        slot_start = datetime.fromtimestamp(slot * 300, tz=now.tzinfo)
        attempts, delivered_cycles = self.db.execute(
            "SELECT COUNT(*), COALESCE(SUM(status='DELIVERED' AND "
            "json_extract(packet_json, '$.kind')='CYCLE'),0) FROM attempts "
            "WHERE started_at>=? AND started_at<?",
            (slot_start.isoformat(), (slot_start + timedelta(minutes=5)).isoformat()),
        ).fetchone()
        cycle = attempts < 3 and delivered_cycles == 0
        if self.cycle_needed is not None:
            requested = self.cycle_needed(now)
            if type(requested) is not bool:
                raise ValueError('Native cycle request must be boolean')
            # Count actual strategy attempts, not intervening protection-only
            # polls. Unknown legacy attempts count conservatively across restart.
            tried = self.db.execute(
                'SELECT COUNT(*) FROM attempts a LEFT JOIN cycle_requests r USING(sequence) '
                'WHERE a.started_at>=? AND a.started_at<? AND (r.requested=1 OR r.sequence IS NULL)',
                (slot_start.isoformat(), (slot_start + timedelta(minutes=5)).isoformat()),
            ).fetchone()[0]
            cycle = requested and tried < 3
        target_day = now.astimezone(ZoneInfo("America/New_York")).date()
        effective = self.policy_for(target_day)
        scope_binding = effective.scope_binding
        scope_enabled = scope_binding is not None and scope_binding.session.opens_at <= now < scope_binding.session.closes_at
        plan, catalog = planned(effective, held, now, window, cycle=cycle or scope_enabled)
        extra_calls = 3 if scope_enabled else 0
        used = self.db.execute(
            "SELECT COALESCE(SUM(calls),0) FROM attempts WHERE started_at>?",
            ((now - timedelta(minutes=1)).isoformat(),),
        ).fetchone()[0]
        if used + len(plan.calls) + extra_calls > self.policy.calls_per_minute:
            return {"status": "RATE_LIMITED"}
        history_calls = ()
        from app.mixed.scope_refresh import paced
        if (self.policy.swing_history is not None and paid_scope_refresh is None
                and not (scope_enabled and paced(scope_binding))):
            from app.robinhood.schedule import XNYSCalendar
            from app.mixed.swing_feed import planned_history, target_session

            history_target = target_session(now, XNYSCalendar())
            history_policy = self.policy_for(history_target).swing_history if history_target else self.policy.swing_history
            from app.mixed.background import run as background
            timing.step('HISTORY_PLAN')
            target, proposed = await background(planned_history,
                history_policy, tuple(i.symbol for i in self.policy.stocks), now
            )
            timing.step('PREPARE')
            history_used = self.db.execute(
                "SELECT COALESCE(SUM(b.calls),0) FROM swing_read_budget b JOIN attempts a USING(sequence) WHERE a.started_at>?",
                ((now - timedelta(minutes=1)).isoformat(),),
            ).fetchone()[0]
            # Reserve equity + held-option books at every poll, plus one intraday
            # history cycle at the open. Failed backfills spend their budget too,
            # including after restart, and cannot consume the quote reserve.
            quote_reserve = (
                2 * ((60 + self.policy.poll_seconds - 1) // self.policy.poll_seconds) + 1
            )
            if (
                target is not None
                and await self.history_read('swing_snapshot', target) is None
                and used + len(plan.calls) + len(proposed) + extra_calls <= self.policy.calls_per_minute
                and len(plan.calls) + len(proposed) + extra_calls <= 8
                and history_used + len(proposed) <= self.policy.calls_per_minute - quote_reserve
            ):
                history_calls = proposed
                plan = CapturePlan.model_validate(
                    {**plan.model_dump(), "calls": (*plan.calls, *history_calls)}
                )
        sequence = (last["sequence"] if last else 0) + 1
        self.db.execute(
            "INSERT INTO attempts VALUES(?,?,?,'STARTED',?,NULL,NULL,NULL)",
            (sequence, now.isoformat(), len(plan.calls) + extra_calls, fingerprint(plan)),
        )
        self.db.execute('INSERT INTO cycle_requests VALUES(?,?)', (sequence, int(cycle)))
        if paid_scope_refresh is not None:
            self.db.execute("UPDATE scope_refresh_requests SET status='CAPTURING',capture_sequence=? "
                            "WHERE cycle_key=? AND status='QUEUED'",
                            (sequence, paid_scope_refresh['cycle_key']))
        if history_calls:
            self.db.execute(
                "INSERT INTO swing_read_budget VALUES(?,?)", (sequence, len(history_calls))
            )
        self.db.commit()
        stage = "CAPTURE"
        captured = None
        capture_timing = None
        try:
            scope_capture = None
            scope_record = None
            if scope_enabled:
                if scope_state is None:
                    raise ValueError("Connected Scope requires native watch state")
                scope_record = scope_state(scope_binding)
                if scope_record is None:
                    sent = self.db.execute("SELECT 1 FROM attempts WHERE json_extract(packet_json, '$.action.kind')='CALL' AND json_extract(packet_json, '$.action.play_key')=? LIMIT 1", (scope_binding.play_key(),)).fetchone()
                    if sent:
                        scope_record = {'status': 'CALL_ALREADY_DELIVERED'}
            timing.step('CAPTURE')
            captured = await reader(self.policy.capture, schemas=self.schemas, plan=plan,
                                    **({"scope_input": True} if scope_enabled else {}))
            capture_timing = captured.timing
            timing.step('PERSIST_CAPTURE')
            if scope_enabled:
                if not captured.scope_requested:
                    raise ValueError("Combined Scope capture missing its requested evidence")
                scope_capture = CaptureResult(
                    request_id=captured.request_id, policy_sha256=captured.policy_sha256,
                    operation="SCOPE_INPUT", started_at=captured.started_at,
                    collected_at=captured.collected_at, elapsed_seconds=captured.elapsed_seconds,
                    status="FAILED" if captured.scope_error_class else "COMPLETE",
                    error_class=captured.scope_error_class, observations=captured.scope_observations)
                self.db.execute("CREATE TABLE IF NOT EXISTS scope_read_receipts(sequence INTEGER PRIMARY KEY, capture_json TEXT NOT NULL)")
                self.db.execute("INSERT INTO scope_read_receipts VALUES(?,?)", (sequence, scope_capture.model_dump_json()))
                self.db.commit()
            self.db.execute(
                "UPDATE attempts SET raw_json=? WHERE sequence=?",
                (captured.model_dump_json(), sequence),
            )
            self.db.commit()
            from app.options.read_capture import policy_digest

            stage = "SOURCE_BINDING"
            timing.step('SOURCE_BINDING')
            if (
                captured.plan != plan
                or captured.policy_sha256 != policy_digest(self.policy.capture)
                or captured.started_at < now
            ):
                raise ValueError("Collector response plan changed")
            stage = "CAPTURE"
            if not same_schema_contract(captured.schemas, self.schemas):
                # A failed connection/discovery is not a market normalization error.
                # Never substitute the enrolled schema for missing original evidence.
                raise ValueError("Original schema-bound capture required")
            stage = "SOURCE_BINDING"
            swing, history_issues, history_diagnostic = None, (), None
            if history_calls:
                from app.mixed.swing_feed import snapshot

                try:
                    from app.mixed.background import run as background
                    timing.step('HISTORY_VALIDATE')
                    swing = await background(snapshot,
                        history_policy,
                        tuple(i.symbol for i in self.policy.stocks),
                        self.schemas,
                        captured,
                    )
                except (ValueError, TypeError, ArithmeticError, SchemaError) as exc:
                    # Unavailable history must not discard usable held quotes.
                    history_issues = ("SWING_HISTORY_UNAVAILABLE",)
                    from app.mixed.swing_bar_mapping import HistoryMappingError
                    history_diagnostic = (exc.detail if isinstance(exc, HistoryMappingError) else
                                          {"reason": "HISTORY_MAPPING_UNAVAILABLE", "error_class": type(exc).__name__})
            bound = None
            if source_settings is not None and self.policy.swing_history is not None:
                timing.step('HISTORY_BINDING')
                bound = await self.history_read('load_swing_sources',
                    source_settings,
                    captured.collected_at.astimezone(ZoneInfo("America/New_York")).date(),
                    now=captured.collected_at,
                )
            if captured.collected_at.astimezone(ZoneInfo("America/New_York")).date() != target_day:
                history_issues = (*history_issues, "SESSION_BOUNDARY_DURING_CAPTURE")
            stage = "NORMALIZE"
            timing.step('NORMALIZE')
            from app.mixed.background import run as background
            packet = await background(
                normalize,
                effective,
                self.schemas,
                captured,
                catalog,
                held,
                sequence=sequence,
                now=captured.collected_at,
                history_issues=history_issues,
                source_settings=source_settings,
                swing_sources=bound,
                swing_evidence=swing_evidence,
                scope_capture=scope_capture, scope_record=scope_record,
            )
            if paid_scope_refresh is not None:
                if packet.action is not None:
                    raise ValueError('Paid refresh cannot create or advance a Scope watch')
                packet = PortfolioRuntimePacket.model_validate(packet.model_dump() | {
                    'kind': 'MARKET', 'frame': market_frame(packet.frame)})

            def quotes(frame):
                result = {
                    q.instrument.instrument_id: q
                    for q in (
                        *frame.quotes,
                        *frame.held_quotes,
                        *(s.quote for s in frame.stocks),
                    )
                }
                from app.options.models import IndexReference
                for ref in (*frame.underlyings, *frame.held_underlyings):
                    if isinstance(ref, IndexReference):
                        result['INDEX:' + ref.symbol] = ref
                return result

            stage = "SOURCE_CLOCK_CHECK"
            timing.step('SOURCE_CLOCK_CHECK')
            unchecked = quotes(packet.frame)
            # Missing deliveries never erase a subject's last original source
            # clock. Walk retained envelopes until each current subject is found.
            next_yield = time.monotonic() + 0.02
            for prior in self.db.execute(
                "SELECT packet_json,packet_hash FROM attempts WHERE packet_json IS NOT NULL ORDER BY sequence DESC"
            ):
                if not unchecked:
                    break
                if time.monotonic() >= next_yield:
                    await asyncio.sleep(0)
                    next_yield = time.monotonic() + 0.02
                previous = PortfolioRuntimePacket.model_validate_json(prior[0])
                if fingerprint(previous) != prior[1]:
                    raise ValueError("Retained normalized feed changed")
                for identity, old in quotes(previous.frame).items():
                    q = unchecked.pop(identity, None)
                    if q is not None and (
                        q.source_at < old.source_at
                        or (
                            q.source_at == old.source_at
                            and q.model_dump(exclude={"received_at", "receipt_sha256", "provider_updated_at"})
                            != old.model_dump(exclude={"received_at", "receipt_sha256", "provider_updated_at"})
                        )
                    ):
                        raise ValueError("Source evidence regressed or changed at the same clock")
            stage = "PUBLISH"
            timing.step('PUBLISH')
            self.db.execute(
                "UPDATE attempts SET status='NORMALIZED',packet_json=?,packet_hash=? WHERE sequence=?",
                (packet.model_dump_json(), fingerprint(packet), sequence),
            )
            if swing is not None:
                self.db.execute(
                    "INSERT INTO swing_history VALUES(?,?,?,?)",
                    (
                        swing.target_session.isoformat(),
                        sequence,
                        swing.model_dump_json(),
                        fingerprint(swing),
                    ),
                )
            self.db.commit()
            self.publish(packet)
            self.db.execute("UPDATE attempts SET status='DELIVERED' WHERE sequence=?", (sequence,))
            self.db.commit()
            return {
                "status": "DELIVERED",
                "sequence": sequence,
                "entitlement": "UNKNOWN",
                "stock_sizes": "MISSING",
                **({"history_preparation": {
                    "status": "CAPTURED" if swing is not None else "BLOCKED",
                    "diagnostic": history_diagnostic,
                }} if history_calls else {}),
            }
        except (OSError, ValueError, TypeError, SchemaError) as exc:
            import json
            from app.execution.failure import failure_details

            # Append bounded public metadata; preserve original raw/packet data.
            details = {"stage": stage, **failure_details(exc)}
            capture_timing = getattr(exc, 'capture_timing', capture_timing)
            from app.options.read_capture import CaptureProgress
            progress = getattr(exc, 'capture_progress', None)
            if isinstance(progress, CaptureProgress):
                details['read_progress'] = progress.model_dump(mode='json')
            if captured is not None and captured.failure is not None:
                details['capture_failure'] = captured.failure.model_dump(mode='json')
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS attempt_failures(sequence INTEGER PRIMARY KEY,details_json TEXT NOT NULL)"
            )
            self.db.execute("INSERT INTO attempt_failures VALUES(?,?)", (sequence, json.dumps(details)))
            self.db.execute(
                "UPDATE attempts SET status='FAILED' WHERE sequence=? AND status='STARTED'",
                (sequence,),
            )
            self.db.commit()
            return {"status": "FAILED", "sequence": sequence, "failure": details}
        finally:
            import json
            status = self.db.execute('SELECT status FROM attempts WHERE sequence=?', (sequence,)).fetchone()[0]
            # A cancelled attempt has no success measurement. Its durable attempt
            # remains STARTED until ordinary restart recovery marks it interrupted.
            if status == 'STARTED':
                status = 'INTERRUPTED'
            self.db.execute('INSERT INTO attempt_timings VALUES(?,?)',
                            (sequence, json.dumps(timing.finish(status, capture_timing))))
            self.db.commit()

    def load_swing_sources(self, settings, target, *, now):
        """Read and rebuild the full typed original, without inserting or refreshing it."""
        from app.mixed.swing_binding import BoundSwingSources, bind_sources, policy_from_settings
        from app.options.runtime_models import RuntimeSettings

        settings = RuntimeSettings.model_validate(settings.model_dump())
        if (
            self.db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='swing_source_bindings'"
            ).fetchone()
            is None
        ):
            return None
        row = self.db.execute(
            "SELECT * FROM swing_source_bindings WHERE target_session=?", (target.isoformat(),)
        ).fetchone()
        if row is None:
            return None
        history = self.swing_snapshot(target)
        if history is None:
            raise ValueError("Original Swing history missing")
        effective = self.policy_for(target)
        policy = policy_from_settings(
            settings, effective.candidates, carry_intent_for(effective, target),
            observed_simulation=effective.swing_observed_simulation,
        )
        key = (target, tuple(row), fingerprint(history), fingerprint(policy))
        if self._checked_binding and self._checked_binding[0] == key:
            bound = self._checked_binding[1]
            if bound.created_at > clock(now):
                raise ValueError("Original Swing binding changed")
            return bound.model_copy(deep=True)
        bound = BoundSwingSources.model_validate_json(row["payload_json"])
        if (
            bound.created_at > clock(now)
            or bound.target_session != target
            or fingerprint(bound) != row["payload_hash"]
            or bound != bind_sources(history, policy, created_at=bound.created_at)
        ):
            raise ValueError("Original Swing binding changed")
        self._checked_binding = (key, bound.model_copy(deep=True))
        return bound

    async def history_read(self, operation, *args, **kwargs):
        """Use a short-lived read-only connection; keep the sole writer on its loop."""
        import copy
        from urllib.parse import quote
        from app.mixed.background import run as background

        if operation not in {'swing_snapshot', 'load_swing_sources', 'bind_swing_sources'}:
            raise ValueError('Unsupported history operation')
        view = copy.copy(self)

        def read():
            db = sqlite3.connect('file:' + quote(str(self.directory / 'collector.db')) + '?mode=ro',
                                 uri=True, timeout=0, isolation_level=None)
            db.row_factory = sqlite3.Row
            try:
                db.execute('PRAGMA query_only=ON')
                view.db = db
                return getattr(view, operation)(*args, **kwargs)
            finally:
                db.close()

        result = await background(read)
        self._checked_history, self._checked_binding = view._checked_history, view._checked_binding
        return result

    async def bind_swing_sources_async(self, settings, *, now):
        prepared = await self.history_read('bind_swing_sources', settings, now=now, _prepare_only=True)
        from app.mixed.swing_binding import BoundSwingSources
        if not isinstance(prepared, BoundSwingSources):
            return prepared
        self.save_swing_binding(prepared)
        return self.swing_binding_report(prepared)

    def save_swing_binding(self, bound):
        """Commit only derived evidence on the original collector connection."""
        self.db.execute(
            'CREATE TABLE IF NOT EXISTS swing_source_bindings(target_session TEXT PRIMARY KEY,payload_json TEXT NOT NULL,payload_hash TEXT NOT NULL)')
        current = self.db.execute('SELECT payload_json,payload_hash FROM swing_source_bindings WHERE target_session=?',
                                 (bound.target_session.isoformat(),)).fetchone()
        encoded = (bound.model_dump_json(), fingerprint(bound))
        if current is None:
            self.db.execute('INSERT INTO swing_source_bindings VALUES(?,?,?)',
                            (bound.target_session.isoformat(), *encoded))
        elif tuple(current) != encoded:
            raise ValueError('Original Swing binding changed during preparation')
        self.db.commit()

    @staticmethod
    def swing_binding_report(bound):
        return {
            'status': bound.status, 'blockers': list(bound.blockers),
            'target_session': bound.target_session.isoformat(),
            'created_at': bound.created_at.isoformat(), 'binding_hash': fingerprint(bound),
            'stock_sources': len(bound.stocks), 'option_seeds': len(bound.seeds),
            'option_batches': len(bound.batches), 'trading_ready': False,
        }

    def bind_swing_sources(self, settings, *, now, _prepare_only=False):
        """Create once or verify an existing session's source-binding receipt.

        This is derived collector evidence, separate from native execution state.
        Blocked receipts are retained too; neither restart nor later prices can
        rewrite the original preparation time or upgrade unknown entitlement.
        """
        from zoneinfo import ZoneInfo

        from app.mixed.swing_binding import bind_sources, policy_from_settings
        from app.options.runtime_models import RuntimeSettings

        settings = RuntimeSettings.model_validate(settings.model_dump())
        if settings.stock_policy is None or (
            settings.stock_policy.swing is None and settings.swing_policy is None
        ):
            return None
        if (
            self.policy.swing_history is None
            or settings.limits.population_id != self.policy.population_id
            or settings.stock_policy.instruments != self.policy.stocks
        ):
            raise ValueError("Matching owner and Swing history enrollment required")
        now = clock(now)
        from app.robinhood.schedule import XNYSCalendar

        cal = XNYSCalendar().calendar
        day = now.astimezone(ZoneInfo("America/New_York")).date().isoformat()
        target = cal.date_to_session(day, direction="next")
        if now >= cal.session_close(target).to_pydatetime():
            target = cal.next_session(target)
        history = self.swing_snapshot(target.date())
        if history is None:
            return {
                "status": "BLOCKED",
                "blockers": ["SWING_PREOPEN_HISTORY_UNAVAILABLE"],
                "target_session": target.date().isoformat(),
                "trading_ready": False,
            }
        effective = self.policy_for(target.date())
        policy = policy_from_settings(
            settings, effective.candidates, carry_intent_for(effective, target.date()),
            observed_simulation=effective.swing_observed_simulation,
        )
        # Additive, derived evidence only. Existing history enrollment and raw
        # captures are untouched; no execution or fixture database is migrated.
        bound = self.load_swing_sources(settings, target.date(), now=now)
        if bound is None:
            bound = bind_sources(history, policy, created_at=now)
        if _prepare_only:
            return bound
        self.save_swing_binding(bound)
        return self.swing_binding_report(bound)

    async def run(self, stop, *, clock_source, held_source, calendar, source_settings=None, scope_state=None,
                  scope_refresh=None, reader=collect):
        while not stop.is_set():
            now = clock(clock_source())
            async def capture(ticket=None):
                return await self.tick(
                    now=now, held=held_source(), window=calendar.current_window(now),
                    source_settings=source_settings, scope_state=scope_state, reader=reader,
                    **({'paid_scope_refresh': ticket} if ticket is not None else {}))
            if scope_refresh is not None and scope_refresh.pending is not None:
                await scope_refresh.collect(capture, now=now)
            else:
                await capture()
            if source_settings is not None and self.policy.swing_history is not None:
                await self.bind_swing_sources_async(source_settings, now=clock_source())
            if stop.is_set():
                break
            # Charge elapsed capture/validation time to the poll interval. An
            # additional full sleep after a slow read ages the last good book.
            # Persisted attempts still enforce minimum spacing and rolling quota.
            from app.mixed.scope_schedule import wait_seconds
            finished = clock(clock_source())
            if scope_refresh is not None:
                from app.mixed.scope_refresh import paced
                binding = self.policy_for(finished.astimezone(ZoneInfo('America/New_York')).date()).scope_binding
                delay = wait_seconds(self, finished) if paced(binding) else self.policy.poll_seconds
                await scope_refresh.wait(delay)
            else:
                delay = wait_seconds(self, finished)
                try:
                    await asyncio.wait_for(stop.wait(), timeout=delay)
                except TimeoutError:
                    pass


def held_from_observer(observer):
    """Read exact current holdings and pending entries; no dependency on candidate lists."""
    report = observer.report(limit=100)
    if report.get("schema") != "mixed-portfolio-observer-v2" or report.get("status") != "OK":
        raise ValueError("Stored portfolio ownership unavailable")
    originals = [p["entry"] for p in report["positions"]]
    originals.extend(
        o["intent"] for o in report["orders"] if o["unresolved"] and o["intent"]["side"] == "BUY"
    )
    found = {}
    for entry in originals:
        raw = entry["instrument"]
        cls = OptionInstrument if "contract" in raw else StockInstrument
        i = cls.model_validate(raw)
        if i.instrument_id in found and found[i.instrument_id] != i:
            raise ValueError("Stored portfolio instrument conflict")
        found[i.instrument_id] = i
    return tuple(found.values())
