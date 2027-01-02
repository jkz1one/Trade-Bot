"""Explicit existing-owner simulation runner. Check is read-only; run starts reads.

No enrollment, balance reset, migration or dashboard replacement. In-run flat
feed recovery requires an explicit bounded allowance in the reviewed launch.
The native execution gates remain authoritative even when wiring checks pass.
"""

import argparse
import asyncio
import json
import signal
import sqlite3
from datetime import datetime
from pathlib import Path

from app.domain.models import utc_now
from app.execution.failure import failure_details
from app.mixed import background
from app.mixed.connected_check import connection_report
from app.mixed.continuous_feed import ContinuousFeed, FeedPolicy
from app.mixed.observer import MixedObserver
from app.options.engine import fingerprint
from app.options.observer import JOURNAL_FILE_ERRORS, OptionObserver
from app.options.operator_inbox import private_directory, read
from app.options.read_gateway import ReadSchemas
from app.options.runtime_cli import existing_runtime, load, strategy_identity
from app.options.venue import private_path
from app.robinhood.schedule import XNYSCalendar


class ComponentFailure(RuntimeError):
    """A component stopped unexpectedly or exceeded graceful shutdown time."""

    def __init__(self, reason, details):
        super().__init__(reason)
        self.details = details


def inspect_owner(directory, settings, *, clock_source=utc_now):
    """Reject replay populations before opening writable state or credentials."""
    private_directory(directory)
    private_path(directory / "venue.db")
    observer = MixedObserver(
        directory / "options.db", settings.limits.population_id, clock=clock_source, native_journal=True
    )
    with observer.read() as db:
        if db.execute("SELECT 1 FROM sqlite_schema WHERE name='dashboard_snapshot'").fetchone():
            raise ValueError("A dashboard snapshot cannot be used as an execution source")
        row = db.execute("SELECT * FROM execution_option_runtime WHERE id=1").fetchone()
        control = db.execute("SELECT * FROM execution_control WHERE id=1").fetchone()
        if row is None or control is None:
            raise ValueError("Existing native runtime enrollment required")
        if (
            (row["reason"] or "").startswith("FROZEN_")
            or (control["halt_reason"] or "").startswith("FROZEN_")
            or db.execute(
                "SELECT 1 FROM execution_events WHERE kind='PORTFOLIO_REPLAY_STARTED' LIMIT 1"
            ).fetchone()
        ):
            raise ValueError("Frozen offline replay cannot become a connected owner")
        frozen = json.loads(row["config_json"])
        if frozen["runtime"] != settings.runtime.model_dump(mode="json"):
            raise ValueError("Runtime settings differ from the enrolled owner")
        config = json.loads(control["config_json"])
        if config["limits"] != settings.limits.model_dump(mode="json") or config[
            "policy"
        ] != settings.execution.model_dump(mode="json"):
            raise ValueError("Execution settings differ from the enrolled owner")
        strategy = db.execute(
            "SELECT policy_json FROM execution_option_strategy WHERE id=1"
        ).fetchone()
        expected_strategy = json.loads(strategy_identity(settings))
        if (
            strategy is None
            or json.loads(strategy[0]) != expected_strategy
            or frozen["strategy"] != expected_strategy
            or frozen["engine"] != config
        ):
            raise ValueError("Strategy or runtime owner settings differ from enrollment")
        result = {
            "owner_configuration_sha256": fingerprint(frozen),
            "owner_revision": db.execute(
                "SELECT COALESCE(MAX(sequence),0) FROM execution_events"
            ).fetchone()[0],
            "runtime_status": row["status"],
            "runtime_generation": row["generation"],
            "feed_sequence": row["feed_sequence"],
            "entry_halted": bool(control["halted"]),
            "halt_reason": control["halt_reason"],
        }
    # A crash may leave a durable venue fill awaiting journal reconciliation.
    # The owner's first tick runs before the collector requests held coverage.
    return observer, result


def check(directory, feed_directory, policy_file, schemas_file, *, clock_source=utc_now, _upgrade_review=None):
    paths = tuple(Path(p) for p in (directory, feed_directory, policy_file, schemas_file))
    if any(not p.is_absolute() for p in paths):
        raise ValueError("Absolute existing-owner and feed paths required")
    directory, feed_directory, policy_file, schemas_file = paths
    pending = directory.parent / "price-options-upgrade.json"
    if pending.exists() and (_upgrade_review is None or json.loads(read(pending, 512 * 1024)).get("review_sha256") != _upgrade_review):
        raise ValueError("Complete the pending strategy amendment before starting a runtime")
    settings = load(directory / "runtime.json")
    policy = FeedPolicy.model_validate_json(read(policy_file, 256 * 1024))
    schemas = ReadSchemas.model_validate_json(read(schemas_file, 256 * 1024))
    result = connection_report(
        settings,
        policy,
        schemas,
        journal=directory / "options.db",
        directory=feed_directory,
        now=clock_source(),
    )
    if not result["collector_can_start"]:
        raise ValueError("Collector and runtime wiring differ")
    observer, state = inspect_owner(directory, settings, clock_source=clock_source)
    # Execution freezes the venue's absolute path at enrollment. A second bind
    # mount may expose identical files but is only valid as a display source.
    with observer.read() as db:
        from app.mixed.strategy_upgrade import accepted_owner_hashes
        accepted = accepted_owner_hashes(db, state["owner_configuration_sha256"])
        frozen = json.loads(
            db.execute("SELECT config_json FROM execution_control WHERE id=1").fetchone()[0]
        )
    if frozen["venue_path"] != str(directory / "venue.db"):
        raise ValueError("Execution owner path differs from enrollment")
    private_directory(feed_directory)
    # Reuse the bounded read-only database reader, without opening the collector
    # lease or performing interrupted-attempt recovery during a check.
    with OptionObserver(feed_directory / "collector.db", policy.population_id, native_journal=True).read() as db:
        from zoneinfo import ZoneInfo

        from app.mixed.feed_rollover import load_rollovers, policy_for, verify_owner

        try:
            rows = load_rollovers(db, policy, schemas)
            verify_owner(rows, state["owner_configuration_sha256"], accepted)
        except ValueError:
            raise ValueError("Collector settings differ or rollover evidence is invalid") from None
        target = clock_source().astimezone(ZoneInfo("America/New_York")).date()
        effective = policy_for(policy, rows, target)
        result = connection_report(
            settings,
            effective,
            schemas,
            journal=directory / "options.db",
            directory=feed_directory,
            now=clock_source(),
        )
        result["accepted_owner_hashes"] = accepted
        result["rollover_sessions"] = [r.target_session.isoformat() for r in rows]
        result["effective_policy_sha256"] = fingerprint(effective)
    result.update(
        version="connected-runtime-check-v1",
        owner_state=state,
        state_modified=False,
        workers_started=False,
        dashboard_journal=str(directory / "options.db"),
        dashboard_population_id=settings.limits.population_id,
    )
    return result, settings, policy, schemas, observer


async def supervise(runtime_run, collector_run, stop, *, shutdown_seconds=30.0, publisher_run=None):
    """Drain both components before releasing either native ownership lease."""
    if type(stop) is not asyncio.Event or not 0 < shutdown_seconds <= 60:
        raise ValueError("Explicit shutdown event and bounded grace required")
    if stop.is_set():
        return
    unexpected = []

    async def component(name, operation):
        try:
            await operation(stop)
            if not stop.is_set():
                unexpected.append(name)
        finally:
            # Fence native entry immediately, before another scheduled task can
            # act on a component's unexpected return or failure.
            stop.set()

    tasks = {
        "RUNTIME": asyncio.create_task(component("RUNTIME", runtime_run), name="connected-runtime"),
        "COLLECTOR": asyncio.create_task(
            component("COLLECTOR", collector_run), name="connected-collector"
        ),
    }
    if publisher_run is not None:
        tasks["PUBLISHER"] = asyncio.create_task(
            component("PUBLISHER", publisher_run), name="connected-publisher"
        )
    waiter = asyncio.create_task(stop.wait(), name="connected-shutdown")
    forced = []
    try:
        await asyncio.wait([*tasks.values(), waiter], return_when=asyncio.FIRST_COMPLETED)
    finally:
        stop.set()
        waiter.cancel()
        await asyncio.gather(waiter, return_exceptions=True)
        _, pending = await asyncio.wait(tasks.values(), timeout=shutdown_seconds)
        forced = [name for name, task in tasks.items() if task in pending]
        for task in pending:
            task.cancel()
        # Cancellation must finish provider/model child cleanup before leases close.
        results = await asyncio.gather(*tasks.values(), return_exceptions=True)
    failures = [name for name, value in zip(tasks, results) if isinstance(value, BaseException)]
    if unexpected or forced or failures:
        details = [
            {"component": name, **failure_details(value)}
            for name, value in zip(tasks, results)
            if isinstance(value, BaseException)
        ]
        details.extend(
            {"component": name, "error_class": "UNEXPECTED_RETURN"} for name in unexpected
        )
        details.extend({"component": name, "error_class": "SHUTDOWN_TIMEOUT"} for name in forced)
        raise ComponentFailure(
            "CONNECTED_COMPONENT_STOPPED:" + ",".join(sorted(set(unexpected + forced + failures))),
            details,
        )


def dashboard_source(directory, snapshot_owner):
    """Allow a display alias only when it exposes the same native owner files."""
    if snapshot_owner is None:
        return Path(directory)
    owner, source = Path(directory), Path(snapshot_owner)
    if any(not p.is_absolute() or p.resolve() != p for p in (owner, source)):
        raise ValueError("Canonical absolute execution and display owner paths required")
    private_directory(owner)
    private_directory(source)
    for name in ("runtime.json", "options.db", "venue.db"):
        private_path(owner / name)
        private_path(source / name)
        if not (owner / name).samefile(source / name):
            raise ValueError("Dashboard source must alias the same execution owner files")
    return source


def dashboard_check(
    directory,
    snapshot_directory,
    reader_uid,
    reader_gid,
    *,
    clock_source=utc_now,
    snapshot_owner=None,
):
    if snapshot_directory is None:
        if reader_uid is not None or reader_gid is not None or snapshot_owner is not None:
            raise ValueError("Reader identity requires an enrolled snapshot directory")
        return None
    from app.mixed.dashboard_snapshot import check as snapshot_check, has_pending_snapshot

    result = snapshot_check(
        dashboard_source(directory, snapshot_owner),
        snapshot_directory,
        reader_uid,
        reader_gid,
        clock_source=clock_source,
    )
    if has_pending_snapshot(Path(snapshot_directory)):
        raise ValueError("Retained failed snapshot requires inspection")
    return result


async def publish_async(publisher):
    # SQLite backup/validation must not block native supervision. Cancellation
    # drains the bounded copy before any owning lease or descriptor can close.
    def copy():
        try:
            return publisher.publish(), None
        except TimeoutError as exc:
            # asyncio translates a timeout crossing a thread future and drops the
            # original stack. Return it intact for the bounded incident report.
            return None, exc

    task = asyncio.create_task(asyncio.to_thread(copy), name="connected-snapshot-copy")
    try:
        receipt, timeout = await asyncio.shield(task)
        if timeout is not None:
            raise timeout
        return receipt
    except asyncio.CancelledError:
        while not task.done():
            try:
                await asyncio.shield(task)
            except asyncio.CancelledError:
                pass
            except Exception:  # noqa: BLE001 -- consume copy failure, preserve cancellation
                break
        if not task.cancelled():
            task.exception()  # Consume any copy failure while retaining cancellation.
        raise


def protection_startup(directory, destination, uid, gid, observer, settings, *, now, snapshot_owner=None):
    """Only verified native holdings and intact display enrollment allow this path."""
    from types import SimpleNamespace
    from app.mixed.dashboard_snapshot import binding_for, bound_directory
    from app.mixed.portfolio_execution import policy as portfolio_policy
    from app.mixed.portfolio_observer import verified_portfolio

    source = dashboard_source(directory, snapshot_owner)
    binding, _ = binding_for(source, destination, uid, gid, clock_source=lambda: now)
    bound_directory(Path(destination), binding)
    private_path(Path(destination) / 'publisher.lock')
    with observer.read() as db:
        control = db.execute('SELECT * FROM execution_control WHERE id=1').fetchone()
        config = json.loads(control['config_json'])
        owner = SimpleNamespace(policy=settings.execution, limits=settings.limits,
            venue=SimpleNamespace(venue_id=config['venue_id']), _control=lambda _: control, _closed=False)
        if settings.execution.mixed_owner is None or settings.execution.mixed_owner.portfolio is None:
            raise ValueError('Display failure startup requires a verified portfolio owner')
        owner.portfolio_policy = portfolio_policy(owner)
        _, _, _, projection = verified_portfolio(owner, db, owner.portfolio_policy, now)
        if not projection.ledger.positions:
            raise ValueError('Display failure startup requires verified held positions')
        return {'status': 'PROTECTION_ONLY', 'startup_mode': 'PROTECTION_ONLY',
                'binding_sha256': fingerprint(binding), 'held_plays': len(projection.ledger.positions),
                'publication_available': False, 'state_modified': False, 'live_enabled': False}


def dashboard_preflight(directory, destination, uid, gid, observer, settings, *,
                        clock_source=utc_now, snapshot_owner=None, allow_protection=True):
    """Read-only startup classification; run repeats verification under its lease."""
    try:
        return dashboard_check(directory, destination, uid, gid,
            clock_source=clock_source, snapshot_owner=snapshot_owner), None
    except (OSError, ValueError, sqlite3.Error) as exc:
        if destination is None or not allow_protection:
            raise
        result = protection_startup(directory, destination, uid, gid, observer, settings,
            now=clock_source(), snapshot_owner=snapshot_owner)
        return result, exc


def publication_fault(runtime, recovery, error, *, now, stage, publisher=None):
    """Latch entry authority off without clearing any native uncertainty or limits."""
    detail = {'component': 'PUBLISHER', 'stage': stage, **failure_details(error)}
    if publisher is not None:
        detail['publication_stage'] = getattr(publisher, 'stage', 'UNAVAILABLE')
        detail['source_capture'] = dict(getattr(publisher, 'capture_metrics', {}))
        worker_failure = getattr(getattr(publisher, 'worker', None), 'failure', None)
        if worker_failure is not None:
            detail['verification_worker'] = worker_failure
    with runtime.c.engine.journal.write() as db:
        runtime._bound(db)
        runtime.c.engine._halt(db, 'CONNECTED_PUBLICATION_FAILED', now)
        runtime.c.engine.journal.event(db, now, 'CONNECTED_PUBLICATION_FAILED', detail)
    runtime.entry_fault = 'CONNECTED_PUBLICATION_FAILED'
    recovery.fenced = True
    return detail


async def await_ready(ready, stop):
    waits = [asyncio.create_task(ready.wait()), asyncio.create_task(stop.wait())]
    try:
        await asyncio.wait(waits, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for task in waits:
            task.cancel()
        await asyncio.gather(*waits, return_exceptions=True)
    return not stop.is_set()



def session_counts(engine):
    with engine.journal.read() as db:
        queries = {
            "delivered_packets": "SELECT COUNT(*) FROM execution_mixed_runtime_inputs WHERE status='DELIVERED'",
            "completed_cycles": "SELECT COUNT(*) FROM execution_option_runtime_slots WHERE status='COMPLETE'",
            "simulated_orders": "SELECT COUNT(*) FROM execution_portfolio_orders",
            "model_calls": "SELECT COUNT(*) FROM execution_model_calls",
            "reviewed_entry_resumes": "SELECT COUNT(*) FROM execution_events WHERE kind='OPTION_REVIEWED_RESUME'",
        }
        return {key: db.execute(sql).fetchone()[0] for key, sql in queries.items()}


def resume_flat(engine, now, *, fresh_startup_feed=False):
    """Explicit startup recovery only after native reconciliation, never held exposure."""
    from app.mixed.portfolio_controls import recoverable

    with engine.journal.write() as db:
        control = engine._control(db)
        allowed = {"OPTION_RUNTIME_STOPPED", "OPTION_RUNTIME_FAILED"}
        if fresh_startup_feed:
            allowed.add("OPTION_RUNTIME_FEED_UNAVAILABLE")
        if not control["halted"] or control["halt_reason"] not in allowed:
            raise ValueError("Only a reviewed runtime stop/failure may resume")
        recoverable(engine, db, now, flat=True)
        engine._resume(db, "Explicit reviewed flat connected simulation restart",
                       expected_revision=engine.journal.revision(db), now=now)


class FlatFeedRecovery:
    """Per-run opt-in; two advancing accepted packets and native flat recovery."""

    def __init__(self, maximum, generation, started_at, *, start_revision=0):
        if type(maximum) is not int or not 0 <= maximum <= 3:
            raise ValueError("Flat feed recovery allowance must be 0..3")
        self.maximum, self.generation, self.started_at = maximum, generation, started_at
        self.used, self.halt, self.first = 0, None, None
        self.start_revision, self.fenced = start_revision, False

    def _feed_state(self, runtime, db, current):
        if current['generation'] != self.generation:
            raise ValueError("Feed recovery cannot cross runtime generations")
        # A later feed error can overwrite the control row's halt reason.
        # Retained operator/other halt evidence still vetoes this allowance.
        if db.execute(
            "SELECT 1 FROM execution_events WHERE sequence>? AND ("
            "(kind='MANUAL_HALT' AND json_extract(payload,'$.reason')!='OPTION_RUNTIME_FEED_UNAVAILABLE') "
            "OR (kind='OPTIONS_OPERATOR_COMMAND' AND json_extract(payload,'$.result.status')='APPLIED' "
            "AND json_extract(payload,'$.command.action') IN ('HALT','REVOKE_KEY'))) LIMIT 1",
            (self.start_revision,),
        ).fetchone():
            return "OPERATOR_VETO"
        control = runtime.c.engine._control(db)
        if control['halted'] and control['halt_reason'] == 'OPTION_RUNTIME_FEED_UNAVAILABLE':
            return 'OPTION_RUNTIME_FEED_UNAVAILABLE'
        return None

    def _verified_state(self, runtime):
        with runtime.c.engine.journal.read(verify_restore=True) as db:
            return self._feed_state(runtime, db, runtime._bound(db))

    def _pending(self, state):
        if state == "OPERATOR_VETO":
            self.fenced = True
        elif state is None:
            self.halt, self.first = None, None
        return state == 'OPTION_RUNTIME_FEED_UNAVAILABLE'

    def observe(self, runtime, now):
        if self.used >= self.maximum or self.fenced:
            return False
        return self._recover(runtime, self._verified_state(runtime), lambda: now)

    async def poll(self, runtime, clock_source, stop):
        if self.used >= self.maximum or self.fenced or runtime.entry_fault or stop.is_set():
            return False
        state = await background.run(self._verified_state, runtime)
        if self.fenced or runtime.entry_fault or stop.is_set():
            return False
        return self._recover(runtime, state, clock_source)

    def _recover(self, runtime, state, clock_source):
        if not self._pending(state):
            return False
        from zoneinfo import ZoneInfo
        from app.execution.engine import ExecutionBlocked
        from app.mixed.portfolio_controls import recoverable
        from app.options.coordinator import DegenFrame
        from app.options.governor import _fresh

        engine = runtime.c.engine
        # A recovery can act only on evidence checked again under the owner writer.
        with engine.journal.write() as db:
            current = runtime._bound(db)
            if not self._pending(self._feed_state(runtime, db, current)):
                return False
            event = db.execute("SELECT sequence,occurred_at FROM execution_events "
                               "WHERE kind='MANUAL_HALT' ORDER BY sequence DESC LIMIT 1").fetchone()
            if event is None or datetime.fromisoformat(event['occurred_at']) < self.started_at:
                return False
            halted_at = datetime.fromisoformat(event['occurred_at'])
            if self.halt is None or self.halt[0] != event['sequence']:
                # Arm only while the native runtime itself reports the feed fault.
                # A manually retained halt on an otherwise healthy runtime is not ours.
                if current['status'] != 'BLOCKED' or current['reason'] != 'OPTION_RUNTIME_FEED_UNAVAILABLE':
                    return False
                self.halt = (event['sequence'], current['feed_sequence'])
                self.first = None
            if current['status'] != 'RUNNING' or current['reason'] is not None:
                self.first = None
                return False
            now = clock_source()
            if (now.astimezone(ZoneInfo('America/New_York')).date()
                    != self.started_at.astimezone(ZoneInfo('America/New_York')).date()
                    or engine.calendar.current_window(now) is None):
                return False
            for field, bound in (('feed_recorded_at', runtime.policy.feed_max_age_seconds),
                                  ('heartbeat_at', runtime.policy.heartbeat_max_age_seconds)):
                if current[field] is None or not 0 <= (now - datetime.fromisoformat(current[field])).total_seconds() < bound:
                    self.first = None
                    return False
            stamp = datetime.fromisoformat(current['feed_recorded_at'])
            sequence = current['feed_sequence']
            if sequence <= self.halt[1] or stamp <= halted_at:
                return False
            if self.first is not None and (sequence, stamp) == self.first[:2]:
                # A sample valid when accepted stays historical evidence while
                # awaiting the next poll. It cannot resume entry or be re-stamped.
                # A renewed feed/heartbeat fault above still clears the proof.
                return False
            frame = DegenFrame.model_validate_json(current['frame_json'])
            clocks = {q.symbol: q.source_at for q in frame.underlyings}
            if (set(clocks) != set(runtime.c.policy.symbols)
                    or len(clocks) != len(frame.underlyings)
                    or any(not _fresh(q.source_at, q.received_at, now,
                                      engine.limits.quote_max_age_seconds,
                                      engine.limits.max_receive_lag_seconds)
                           for q in frame.underlyings)):
                self.first = None
                return False
            try:
                recoverable(engine, db, now, flat=True)
                if self.first is None:
                    self.first = (sequence, stamp, clocks)
                    return False
                if (sequence <= self.first[0] or stamp <= self.first[1]
                        or any(clocks[symbol] <= self.first[2][symbol] for symbol in clocks)):
                    return False
                engine._resume(db, 'CONNECTED_FLAT_FEED_RECOVERY',
                               expected_revision=engine.journal.revision(db), now=now)
            except ExecutionBlocked:
                self.first = None
                return False
            self.used += 1
            self.halt, self.first = None, None
            return True


async def run(
    directory,
    feed_directory,
    policy_file,
    schemas_file,
    stop,
    *,
    clock_source=utc_now,
    snapshot_directory=None,
    reader_uid=None,
    reader_gid=None,
    snapshot_owner=None,
    resume_flat_reviewed_revision=None,
    max_feed_recoveries=0,
):
    if (type(max_feed_recoveries) is not int or not 0 <= max_feed_recoveries <= 3
            or (max_feed_recoveries and resume_flat_reviewed_revision is None)):
        raise ValueError("Bounded feed recovery requires an explicitly reviewed flat launch")
    report, settings, policy, schemas, observer = check(
        directory, feed_directory, policy_file, schemas_file, clock_source=clock_source
    )
    if resume_flat_reviewed_revision is not None and (
        type(resume_flat_reviewed_revision) is not int
        or report["owner_state"]["owner_revision"] != resume_flat_reviewed_revision
        or report["owner_state"]["halt_reason"] not in {"OPTION_RUNTIME_STOPPED", "OPTION_RUNTIME_FAILED"}
    ):
        raise ValueError("Exact stopped owner review required for explicit flat recovery")
    _, startup_publication_error = dashboard_preflight(
        directory, snapshot_directory, reader_uid, reader_gid, observer, settings,
        clock_source=clock_source, snapshot_owner=snapshot_owner,
        allow_protection=resume_flat_reviewed_revision is None,
    )
    if stop.is_set():
        return {"status": "NOT_STARTED", "live_enabled": False}
    # The owner lease and native recovery are acquired before collector recovery.
    # Both must succeed before either asynchronous component can read or trade.
    with existing_runtime(directory, clock=clock_source) as (runtime, enrolled):
        if settings != enrolled:
            raise ValueError("Runtime settings changed during startup")
        # Recheck under the owner lease, including the retained replay event.
        _, locked_owner = inspect_owner(Path(directory), enrolled, clock_source=clock_source)
        if resume_flat_reviewed_revision is not None and locked_owner["owner_revision"] != resume_flat_reviewed_revision:
            raise ValueError("Owner changed before reviewed recovery")
        feed = ContinuousFeed(feed_directory, policy, schemas)
        feed.cycle_needed = runtime.needs_cycle
        feed.delivery_event = asyncio.Event()
        from app.mixed.scope_refresh import ConnectedScopeRefresh, enabled
        scope_refresh = None
        recovery = FlatFeedRecovery(max_feed_recoveries, locked_owner['runtime_generation'] + 1,
                                    clock_source(), start_revision=locked_owner['owner_revision'])
        before_counts = session_counts(runtime.c.engine)
        publisher = None
        publication_failures = []
        try:
            if any(enabled(p.scope_binding) for p in (policy, *(r.policy for r in feed.rollovers))):
                if runtime.scope is None:
                    raise ValueError('Reviewed paid Scope refresh requires the native Scope runtime')
                scope_refresh = ConnectedScopeRefresh(runtime, feed, stop)
                runtime.c.scope_refresh = scope_refresh.fresh
                runtime.c.scope_entry_blockers = scope_refresh.entry_blockers
            if snapshot_directory is not None:
                from app.mixed.dashboard_snapshot import DashboardPublisher

                if startup_publication_error is None:
                    try:
                        publisher = DashboardPublisher(
                            dashboard_source(directory, snapshot_owner), snapshot_directory,
                            reader_uid, reader_gid, clock_source=clock_source,
                        )
                    except (OSError, ValueError, sqlite3.Error) as exc:
                        if resume_flat_reviewed_revision is not None:
                            raise
                        startup_publication_error = exc
                if startup_publication_error is not None:
                    # Repeat enrollment and held-account verification under the
                    # native owner lease. Never reopen/copy/delete a damaged display.
                    protection_startup(directory, snapshot_directory, reader_uid, reader_gid,
                        observer, enrolled, now=clock_source(), snapshot_owner=snapshot_owner)
                    publication_failures.append(publication_fault(runtime, recovery,
                        startup_publication_error, now=clock_source(), stage='STARTUP'))
            ready = asyncio.Event()

            async def trade(stop):
                await runtime.run(stop, ready=ready, delivery_event=feed.delivery_event)

            async def collect(stop):
                if not await await_ready(ready, stop):
                    return
                from app.mixed.portfolio_selection import held_instruments
                from app.mixed.scope_feed import owner_state as scope_owner_state
                operation = feed.run(
                    stop,
                    clock_source=clock_source,
                    held_source=lambda: held_instruments(runtime.c, require_reconciled=True),
                    calendar=XNYSCalendar(),
                    source_settings=enrolled,
                    **({"scope_state": lambda binding: scope_owner_state(observer, binding)}
                       if feed.policy.scope_binding or any(r.policy.scope_binding for r in feed.rollovers) else {}),
                    **({'scope_refresh': scope_refresh} if scope_refresh is not None else {}),
                )
                if resume_flat_reviewed_revision is None:
                    await operation
                    return
                collector = asyncio.create_task(operation)
                try:
                    startup_resumed = False
                    while not stop.is_set() and not collector.done():
                        at = clock_source()
                        if runtime.entry_fault:
                            await asyncio.sleep(0.25)
                            continue
                        if startup_resumed:
                            await recovery.poll(runtime, clock_source, stop)
                            await asyncio.sleep(0.25)
                            continue
                        with runtime.c.engine.journal.read() as db:
                            current = runtime._bound(db)
                            fresh = (
                                current["status"] == "RUNNING"
                                and current["feed_sequence"] > locked_owner["feed_sequence"]
                                and current["feed_recorded_at"] is not None
                                and 0 <= (at - datetime.fromisoformat(current["feed_recorded_at"])).total_seconds()
                                < runtime.policy.feed_max_age_seconds
                            )
                        if fresh:
                            resume_flat(runtime.c.engine, at, fresh_startup_feed=True)
                            startup_resumed = True
                            if not max_feed_recoveries:
                                break
                        await asyncio.sleep(0.1)
                    await collector
                finally:
                    if not collector.done():
                        collector.cancel()
                    await asyncio.gather(collector, return_exceptions=True)

            async def publish(stop):
                if not await await_ready(ready, stop):
                    return
                while not stop.is_set():
                    try:
                        dashboard_source(directory, snapshot_owner)
                        await publish_async(publisher)
                    except Exception as exc:
                        # A display failure removes entry authority, not the sole
                        # native protection owner. If durable fencing fails, let
                        # supervision stop everything with that failure explicit.
                        publication_failures.append(publication_fault(runtime, recovery, exc,
                            now=clock_source(), stage='RUNNING', publisher=publisher))
                        # No automatic retry of a retained partial publication.
                        # Report/controller reads can see the native incident.
                        await stop.wait()
                        return
                    try:
                        await asyncio.wait_for(stop.wait(), timeout=5)
                    except TimeoutError:
                        pass

            try:
                await supervise(trade, collect, stop, publisher_run=publish if publisher else None)
            except ComponentFailure as exc:
                exc.details.extend(publication_failures)
                # supervise has drained all components. If the publisher was healthy,
                # retain the terminal owner's state while its original leases are held.
                if publisher and all(part["component"] != "PUBLISHER" for part in exc.details):
                    try:
                        source = dashboard_source(directory, snapshot_owner)
                        _, state = inspect_owner(source, enrolled, clock_source=clock_source)
                        if state["runtime_status"] not in {"FAILED", "STOPPED"} or not state["entry_halted"]:
                            raise ValueError("Terminal halted owner required")
                        await publish_async(publisher)
                    except Exception as publication_error:
                        exc.details.append({"component": "TERMINAL_PUBLISHER",
                                            **failure_details(publication_error)})
                raise
            if publication_failures:
                raise ComponentFailure("CONNECTED_COMPONENT_STOPPED:PUBLISHER", publication_failures)
            after_counts = session_counts(runtime.c.engine)
            if publisher is not None:
                # All runtime/collector cleanup has finished. Publish the stopped
                # native state once, still under all three ownership leases.
                dashboard_source(directory, snapshot_owner)
                await publish_async(publisher)
        finally:
            try:
                if publisher is not None:
                    publisher.close()
            finally:
                feed.close()
    return {
        "status": "STOPPED",
        "session_activity": {key: after_counts[key] - before_counts[key] for key in before_counts},
        "population_id": settings.limits.population_id,
        "live_enabled": False,
        "entry_blockers": report["entry_blockers"],
        "automatic_resume": bool(max_feed_recoveries),
        "max_feed_recoveries": max_feed_recoveries,
        "feed_recoveries": recovery.used,
        "dashboard_published": snapshot_directory is not None,
    }


async def serve(args):
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)
    timer = loop.call_later(args.seconds, stop.set)
    try:
        return await run(
            args.directory,
            args.feed_directory,
            args.policy,
            args.schemas,
            stop,
            snapshot_directory=args.snapshot_directory,
            reader_uid=args.reader_uid,
            reader_gid=args.reader_gid,
            snapshot_owner=args.snapshot_owner,
            resume_flat_reviewed_revision=args.resume_flat_reviewed_revision,
            max_feed_recoveries=args.max_feed_recoveries,
        )
    finally:
        timer.cancel()
        for sig in (signal.SIGINT, signal.SIGTERM):
            loop.remove_signal_handler(sig)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("check", "run"))
    for name in ("directory", "feed-directory", "policy", "schemas"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--resume-flat-reviewed-revision", type=int)
    parser.add_argument("--max-feed-recoveries", type=int, default=0, choices=range(4))
    parser.add_argument("--seconds", type=int, help="Required run duration, 1..86400 seconds")
    parser.add_argument(
        "--snapshot-directory", help="Existing enrolled dashboard snapshot; never created by run"
    )
    parser.add_argument("--reader-uid", type=int)
    parser.add_argument("--reader-gid", type=int)
    parser.add_argument("--snapshot-owner", help="Verified alias for the enrolled display source")
    args = parser.parse_args(argv)
    if args.snapshot_directory is None:
        if (
            args.reader_uid is not None
            or args.reader_gid is not None
            or args.snapshot_owner is not None
        ):
            parser.error("Reader UID/GID require --snapshot-directory")
    elif args.reader_uid is None or args.reader_gid is None:
        parser.error("Snapshot directory requires explicit reader UID and GID")
    if args.operation == "run" and (args.seconds is None or not 1 <= args.seconds <= 86400):
        parser.error("Explicit bounded run duration required")
    if args.operation == "check" and args.resume_flat_reviewed_revision is not None:
        parser.error("Recovery is only available during an explicitly reviewed run")
    if args.max_feed_recoveries and (args.operation != 'run' or args.resume_flat_reviewed_revision is None):
        parser.error("Feed recovery requires a reviewed flat run")
    if args.operation == "check" and args.seconds is not None:
        parser.error("Check does not start workers")
    try:
        if args.operation == "check":
            result, settings, _, _, observer = check(
                args.directory, args.feed_directory, args.policy, args.schemas)
            snapshot, publication_error = dashboard_preflight(
                args.directory,
                args.snapshot_directory,
                args.reader_uid,
                args.reader_gid,
                observer,
                settings,
                snapshot_owner=args.snapshot_owner,
            )
            if snapshot is not None:
                result["dashboard_snapshot"] = snapshot
            if publication_error is not None:
                result['entry_blockers'] = [*result['entry_blockers'], 'CONNECTED_PUBLICATION_FAILED']
        else:
            result = asyncio.run(serve(args))
    except ComponentFailure as exc:
        print(
            json.dumps(
                {
                    "status": "UNAVAILABLE",
                    "reason": str(exc),
                    "failures": exc.details,
                    "live_enabled": False,
                }
            )
        )
        return 2
    except (OSError, ValueError, RuntimeError, sqlite3.Error, KeyError, TypeError) as exc:
        # Never echo provider exceptions, private configuration or credentials.
        print(
            json.dumps(
                {
                    "status": "UNAVAILABLE",
                    "reason": "CONNECTED_RUNTIME_UNAVAILABLE",
                    "failure": failure_details(exc),
                    **({"journal_issue": str(exc)} if type(exc) is ValueError and str(exc) in JOURNAL_FILE_ERRORS else {}),
                    "live_enabled": False,
                }
            )
        )
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
