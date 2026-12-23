"""Explicit delivered mixed runtime evidence; no provider or model authority."""

import asyncio
from contextlib import nullcontext
import json
from datetime import datetime

from app.execution import packet_history
from app.execution.engine import ExecutionBlocked
from app.mixed.sources import StockSwingSource, geometry
from app.options.engine import exact, fingerprint
from app.options.governor import _fresh
from app.options.models import paper_market_evidence
from app.options.runtime_models import MixedRuntimePacket, PortfolioRuntimePacket


def enrollment(c, policy):
    if (c.engine.policy.mixed_owner is not None) != (policy.mixed_inputs is not None) or (
        (c.stock_policy is not None) != (policy.mixed_inputs is not None)
    ):
        raise ValueError("Mixed runtime requires complete explicit enrollment")


def validate_packet(c, packet, *, held=None):
    if not isinstance(packet, MixedRuntimePacket):
        raise ValueError("Explicit mixed runtime packet required")  # noqa: TRY004
    if c.scope_policy is None and (packet.frame.scope is not None or packet.action is not None):
        raise ValueError("Scope inputs require explicit native Scope enrollment")
    instruments = c.stock_policy.instruments
    if getattr(c.engine, "portfolio_policy", None) is not None or held is not None:
        from app.mixed.portfolio_selection import held_instruments

        held = held_instruments(c) if held is None else held
        allowed = {i.instrument_id: i for i in (*instruments, *held)}
        for q in (*packet.frame.held_quotes, *(x.quote for x in packet.frame.held_stocks)):
            if (
                allowed.get(q.instrument.instrument_id) != q.instrument
                or not q.source_at <= q.received_at <= packet.recorded_at
            ):
                raise ValueError("Exact held or pending quote identity and source clocks required")
        symbols = {i.symbol if hasattr(i, "symbol") else i.contract.underlying for i in held}
        for u in packet.frame.held_underlyings:
            if u.symbol not in symbols or not u.source_at <= u.received_at <= packet.recorded_at:
                raise ValueError("Exact held underlying identity and source clocks required")
    quotes = [x.quote for x in packet.frame.stocks]
    if len({q.instrument.instrument_id for q in quotes}) != len(quotes) or any(
        q.instrument not in instruments for q in quotes
    ):
        raise ValueError("Exact unique frozen stock identities required")
    if packet.kind == "CYCLE" and {q.instrument.instrument_id for q in quotes} != {
        i.instrument_id for i in instruments
    }:
        raise ValueError("Complete mixed cycle stock coverage required")
    limits = c.engine.policy.mixed_owner.stocks
    for value in (
        *packet.frame.histories,
        *packet.frame.inventories,
        *packet.frame.quotes,
        *packet.frame.underlyings,
    ):
        if not value.source_at <= value.received_at <= packet.recorded_at:
            raise ValueError("Mixed inputs must be available at recorded delivery")
        if hasattr(value, "bars") and any(b.ends_at > value.source_at for b in value.bars):
            raise ValueError("Mixed inputs require completed recorded bars")
    for item in packet.frame.stocks:
        q = item.quote
        if (
            q.source != limits.quote_source
            or not q.source_at <= q.received_at <= packet.recorded_at
        ):
            raise ValueError("Available original stock quote clocks required")
        if item.swing is not None:
            if c.stock_policy.swing is None or item.swing.instrument != q.instrument:
                raise ValueError("Original enrolled stock source required")
            if item.swing.created_at > packet.recorded_at:
                raise ValueError("Stock source unavailable at delivery")
        if (
            item.catalyst is not None
            and not item.catalyst.source_at <= item.catalyst.received_at <= packet.recorded_at
        ):
            raise ValueError("Stock catalyst unavailable at delivery")


@exact
def observe_quotes(c, quotes):
    """Retire locked unfilled stock sources on delivered executable observations."""
    if c.stock_policy.swing is None or not quotes:
        return
    from app.mixed.selection import retire

    at = c.now()
    window = c.engine.calendar.current_window(at)
    if window is None:
        return
    limits = c.engine.policy.mixed_owner.stocks
    with c.engine.journal.write() as db:
        c._bound(db)
        for q in quotes:
            if (
                q.instrument not in c.stock_policy.instruments
                or q.source != limits.quote_source
                or not q.complete
                or not paper_market_evidence(q)
                or not _fresh(
                    q.source_at,
                    q.received_at,
                    at,
                    limits.quote_max_age_seconds,
                    limits.max_receive_lag_seconds,
                )
            ):
                continue
            row = db.execute(
                "SELECT source_hash,source_json FROM execution_mixed_stock_sources WHERE session=? AND symbol=?",
                (window.session_date, q.instrument.symbol),
            ).fetchone()
            if row is None:
                continue
            source = StockSwingSource.model_validate_json(row["source_json"])
            if fingerprint(source) != row["source_hash"] or source.instrument != q.instrument:
                raise ExecutionBlocked("STOCK_ORIGINAL_SOURCE_CHANGED")
            for family in c.stock_policy.swing.families:
                reference, stop, reasons = geometry(source, family, c.stock_policy.swing)
                if not reasons and (q.bid <= stop or q.bid >= 2 * reference - stop):
                    retire(
                        c.engine,
                        db,
                        row["source_hash"],
                        family,
                        "INVALIDATED" if q.bid <= stop else "TARGET_CONSUMED",
                        q.model_dump(mode="json"),
                        at,
                    )


class MixedRuntimeInputs:
    def __init__(self, runtime):
        self.r = runtime
        self.latest = None
        with runtime.c.engine.journal.write() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS execution_mixed_runtime_inputs(sequence INTEGER PRIMARY KEY,packet_hash TEXT NOT NULL,packet_json TEXT NOT NULL,accepted_at TEXT NOT NULL,status TEXT NOT NULL)"
            )
            if db.execute(
                "SELECT 1 FROM execution_mixed_runtime_inputs WHERE status='ACCEPTED'"
            ).fetchone():
                runtime.c.engine._halt(db, "MIXED_RUNTIME_DELIVERY_INTERRUPTED", runtime.c.now())
                db.execute(
                    "UPDATE execution_mixed_runtime_inputs SET status='INTERRUPTED' WHERE status='ACCEPTED'"
                )

    def accept(self, packet, at):
        validate_packet(self.r.c, packet)
        with self.r.c.engine.journal.write() as db:
            self.record(db, packet, at, fingerprint(packet))
        self.latest = packet

    def record(self, db, packet, at, digest, *, existing_only=False):
        """Persist a validated packet inside the owner's receipt transaction."""
        self.r._bound(db)
        prior = db.execute(
            "SELECT packet_hash,status FROM execution_mixed_runtime_inputs WHERE sequence=?",
            (packet.sequence,),
        ).fetchone()
        if prior is not None:
            if prior["packet_hash"] != digest or prior["status"] != "DELIVERED":
                raise ValueError("Mixed runtime delivery changed or interrupted")
        else:
            if existing_only:
                raise ValueError("Mixed runtime receipt missing for repeated packet")
            previous = (
                db.execute(
                    "SELECT MAX(sequence) FROM execution_mixed_runtime_inputs"
                ).fetchone()[0]
                or 0
            )
            portfolio = self.r.c.engine.portfolio_policy is not None
            if packet.sequence <= previous or (
                not portfolio and packet.sequence != previous + 1
            ):
                raise ValueError("Mixed runtime delivery sequence gap")
            if portfolio and packet.sequence > previous + 1:
                self.r.c.engine.journal.event(
                    db,
                    at,
                    "PORTFOLIO_FEED_GAP",
                    {
                        "previous_sequence": previous,
                        "received_sequence": packet.sequence,
                        "missed_packets": packet.sequence - previous - 1,
                        "continuous_coverage": False,
                    },
                )
            db.execute(
                "INSERT INTO execution_mixed_runtime_inputs VALUES(?,?,?,?,'ACCEPTED')",
                (packet.sequence, digest, packet_history.store(db, packet.model_dump_json()), at.isoformat()),
            )

    def complete(self, packet, issue, *, _db=None):
        with nullcontext(_db) if _db is not None else self.r.c.engine.journal.write() as db:
            state = self.r._bound(db)
            if state["feed_sequence"] != packet.sequence or state["frame_hash"] != fingerprint(
                packet
            ):
                raise ExecutionBlocked("MIXED_RUNTIME_DELIVERY_SUPERSEDED")
            db.execute(
                "UPDATE execution_mixed_runtime_inputs SET status=? WHERE sequence=? AND status='ACCEPTED'",
                ("BLOCKED" if issue else "DELIVERED", packet.sequence),
            )

    async def wait_for_protection(self):
        pending = self.r._scope_tick
        while pending is not None:
            if not await asyncio.shield(pending):
                raise ExecutionBlocked("MIXED_RUNTIME_PROTECTION_TICK_INCOMPLETE")
            if self.r._scope_tick is pending:
                break
            pending = self.r._scope_tick

    def protection_complete(self):
        """Only a completed successful tick permits synchronous entry review."""
        pending = self.r._scope_tick
        return (pending is None or (pending.done() and not pending.cancelled()
                and pending.exception() is None and bool(pending.result())))

    def delivered(self, db, asset, now):
        pending = self.r._scope_tick
        if pending is not None and (not pending.done() or pending.cancelled() or not pending.result()):
            raise ExecutionBlocked("MIXED_RUNTIME_PROTECTION_TICK_INCOMPLETE")
        packet = self.latest
        if (
            packet is None
            or not self.r.running
            or (self.r.stop and self.r.stop.is_set())
            or not 0
            <= (now - packet.recorded_at).total_seconds()
            < self.r.policy.feed_max_age_seconds
        ):
            raise ExecutionBlocked(f"FRESH_DELIVERED_{asset}_INPUT_REQUIRED")
        state = self.r._bound(db)
        row = db.execute(
            "SELECT packet_hash,status FROM execution_mixed_runtime_inputs WHERE sequence=?",
            (packet.sequence,),
        ).fetchone()
        if (
            state["status"] != "RUNNING"
            or state["feed_sequence"] != packet.sequence
            or row is None
            or row["status"] != "DELIVERED"
            or state["frame_hash"] != row["packet_hash"]
            or row["packet_hash"] != fingerprint(packet)
            or self.r.c.engine._control(db)["halted"]
        ):
            raise ExecutionBlocked(f"DELIVERED_{asset}_RECEIPT_NOT_READY")
        if packet.action is not None:
            scope = db.execute(
                "SELECT status FROM execution_option_scope_runtime_inputs WHERE sequence=?",
                (packet.sequence,),
            ).fetchone()
            if scope is None or scope[0] != "RECORDED":
                raise ExecutionBlocked("SCOPE_ACTION_NOT_COMPLETED")
        return packet

    def option_market(self, db, instrument, now):
        packet = self.delivered(db, "OPTION", now)
        quotes = [q for q in packet.frame.quotes if q.instrument == instrument]
        underlyings = [u for u in packet.frame.underlyings if u.symbol == instrument.contract.underlying]
        if len(quotes) != 1 or len(underlyings) != 1:
            raise ExecutionBlocked("EXACT_DELIVERED_OPTION_MARKET_REQUIRED")
        return packet.sequence, quotes[0], underlyings[0]

    async def fresh(self, instrument):
        await self.wait_for_protection()
        with self.r.c.engine.journal.read() as db:
            packet = self.delivered(db, "STOCK", self.r.c.now())
        quotes = [x.quote for x in packet.frame.stocks if x.quote.instrument == instrument]
        if len(quotes) != 1:
            raise ExecutionBlocked("EXACT_DELIVERED_STOCK_QUOTE_REQUIRED")
        return quotes[0]


def delivery_sequence_valid(db, sequence, previous, *, portfolio):
    if sequence == previous + 1:
        return True
    return bool(
        portfolio
        and sequence > previous
        and db.execute(
            "SELECT 1 FROM execution_events WHERE kind='PORTFOLIO_FEED_GAP' AND json_extract(payload,'$.previous_sequence')=? AND json_extract(payload,'$.received_sequence')=?",
            (previous, sequence),
        ).fetchone()
    )


def stored_inputs(db, now):
    """Verify the complete delivered prefix without feed, runtime or order authority."""
    from types import SimpleNamespace

    from app.mixed.selection import configuration
    from app.options.lifecycle import OptionExecutionPolicy

    config = json.loads(
        db.execute("SELECT config_json FROM execution_control WHERE id=1").fetchone()[0]
    )
    c = SimpleNamespace(
        stock_policy=configuration(db),
        engine=SimpleNamespace(policy=OptionExecutionPolicy.model_validate(config["policy"])),
        scope_policy=None,
    )
    from app.options.scope_arbitration import configuration as scope_configuration

    if c.engine.policy.scope_arbitration is not None:
        c.scope_policy = scope_configuration(db)
    state = db.execute("SELECT * FROM execution_option_runtime WHERE id=1").fetchone()
    if (
        state is None
        or c.stock_policy is None
        or c.engine.policy.mixed_owner is None
        or json.loads(state["config_json"])["runtime"].get("mixed_inputs")
        != "mixed-runtime-inputs-v1"
    ):
        raise ValueError("Frozen mixed runtime delivery enrollment required")
    portfolio = c.engine.policy.mixed_owner.portfolio is not None
    packet_type = PortfolioRuntimePacket if portfolio else MixedRuntimePacket
    entries = []
    if portfolio:
        from app.mixed.portfolio_store import intent

        entries = [
            intent(r)
            for r in db.execute(
                "SELECT * FROM execution_portfolio_orders WHERE json_extract(intent_json,'$.side')='BUY'"
            )
        ]
    statuses, last = {}, None
    for row in db.execute("SELECT * FROM execution_mixed_runtime_inputs ORDER BY sequence"):
        packet = packet_type.model_validate_json(packet_history.resolve(db, row["packet_json"]))
        validate_packet(
            c,
            packet,
            held=tuple(e.instrument for e in entries if e.prepared_at <= packet.recorded_at)
            if portfolio
            else None,
        )
        accepted = datetime.fromisoformat(row["accepted_at"])
        if (
            row["sequence"] != packet.sequence
            or not delivery_sequence_valid(
                db, packet.sequence, last.sequence if last else 0, portfolio=portfolio
            )
            or packet.population_id != config["limits"]["population_id"]
            or fingerprint(packet) != row["packet_hash"]
            or not packet.recorded_at <= accepted <= now
            or (last and packet.recorded_at < last.recorded_at)
            or row["status"] not in {"ACCEPTED", "DELIVERED", "BLOCKED", "INTERRUPTED"}
        ):
            raise ValueError("Mixed runtime delivery evidence changed")
        statuses[row["status"]] = statuses.get(row["status"], 0) + 1
        last = packet
    if last is not None:
        delivered = state["feed_sequence"]
        if delivered != last.sequence and not (
            delivery_sequence_valid(db, last.sequence, delivered, portfolio=portfolio)
            and row["status"] in {"ACCEPTED", "INTERRUPTED"}
        ):
            raise ValueError("Mixed runtime delivery prefix changed")
        delivered_row = db.execute(
            "SELECT packet_hash FROM execution_mixed_runtime_inputs WHERE sequence=?", (delivered,)
        ).fetchone()
        if delivered and (delivered_row is None or delivered_row[0] != state["frame_hash"]):
            raise ValueError("Mixed runtime delivered hash changed")
    return {
        "statuses": statuses,
        "latest_sequence": last.sequence if last else 0,
        **({"company_earnings": last.company_earnings.model_dump(mode="json"),
            "company_earnings_delivery_status": row["status"]}
           if isinstance(last, PortfolioRuntimePacket) and last.company_earnings is not None else {}),
        "execution_authority": False,
    }


def stored_company_earnings(db, now):
    """Display the latest packet's calendar context without reviving an older one."""
    from zoneinfo import ZoneInfo

    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='execution_mixed_runtime_inputs'").fetchone():
        return None
    row = db.execute("SELECT * FROM execution_mixed_runtime_inputs ORDER BY sequence DESC LIMIT 1").fetchone()
    if row is None:
        return None
    raw = json.loads(packet_history.resolve(db, row["packet_json"]))
    if raw.get("version") != "mixed-normalized-portfolio-v2":
        return None
    packet = PortfolioRuntimePacket.model_validate(raw)
    if (fingerprint(packet) != row["packet_hash"] or row["sequence"] != packet.sequence
            or not packet.recorded_at <= datetime.fromisoformat(row["accepted_at"]) <= now
            or row["status"] not in {"ACCEPTED", "DELIVERED", "BLOCKED", "INTERRUPTED"}):
        raise ValueError("Original earnings delivery changed")
    evidence = packet.company_earnings
    if evidence is None:
        return None
    return evidence.model_dump(mode="json") | {
        "delivery_status": row["status"], "feed_sequence": packet.sequence,
        "delivered_at": packet.recorded_at.isoformat(),
        "receipt_age_seconds": (now - evidence.received_at).total_seconds(),
        "current_session": evidence.target_session == now.astimezone(ZoneInfo("America/New_York")).date(),
    }
