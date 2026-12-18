"""Bounded same-account recovery through the production continuous controller.

Only market/advice responses and declared native faults are fixtures. The real
controller owns polling, protection, decisions, publisher and shutdown. There
are no manual ticks, clock jumps or cleared recovery halts.
"""

import asyncio
import fcntl
import hashlib
import json
import os
import sqlite3
import sys
import time
from contextlib import asynccontextmanager, closing, contextmanager, nullcontext
from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from loaded_lifecycle import (
    SegmentClock,
    financial_state,
    proof_module,
    targeted_reader,
    unknown_checkpoint,
)
from soak_worker import BASE, awaiting_initial_publication, save, seed_capacity
from test_paper_session_report import module as reports
from test_robinhood_read_mapping import schemas

from app.execution import telemetry_store
from app.execution.economics import UsageEvidence
from app.execution.failure import failure_details
from app.mixed import connected_runtime as connected
from app.mixed import dashboard_reader
from app.mixed.continuous_feed import ContinuousFeed
from app.mixed.dashboard_snapshot import DashboardPublisher
from app.mixed.observer import MixedObserver
from app.options import entry_judgment, position_judgment
from app.options.engine import fingerprint
from app.options.entry_reasoning import plan_class
from app.options.runtime import read_packet
from app.options.runtime_cli import existing_runtime, initialize

HISTORY_PROFILE = 'retained-flat-history-v1'
HISTORY_INPUTS = 2500
HISTORY_SNAPSHOTS = 10000
OBSERVATION_PROFILE = 'published-live-terminal-audit-v1'


def dashboard_binding(output):
    directory = output / 'dashboard'
    binding = dashboard_reader.parse_binding((directory / 'binding.json').read_text())
    if (binding['source_journal'] != str(output / 'owner/options.db')
            or binding['destination'] != str(directory)):
        raise ValueError('LIFECYCLE_DASHBOARD_BINDING_CHANGED')
    return binding


def live_report(output, clock):
    """Use the production dashboard reader, with no read of the live owner."""
    from app.mixed.dashboard_projection import PublishedObserver

    directory = output / 'dashboard'
    binding = dashboard_binding(output)
    observer = PublishedObserver(directory / 'options.db', binding['population_id'],
                                 binding=binding, clock=clock)
    receipt, report = dashboard_reader.read_publication(directory, binding, clock,
                                                       lambda: observer.report(limit=100))
    if receipt['publication_state'] != 'CURRENT':
        raise ValueError('LIFECYCLE_CURRENT_PUBLICATION_REQUIRED')
    if report.get('status') != 'OK' or report.get('accounting') != 'VERIFIED':
        raise ValueError('LIFECYCLE_LIVE_ACCOUNTING_UNAVAILABLE')
    return {'status': 'LIVE_REPORT_VERIFIED', 'source': 'PUBLISHED_DASHBOARD',
            'receipt': receipt, 'report': report}


def terminal_audit(output, end):
    """Full source audit only after shutdown, holding the existing owner lease."""
    lock = output / 'owner/options.db.runtime.lock'
    fd = os.open(lock, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError('TERMINAL_REPORT_REQUIRES_STOPPED_OWNER') from exc
        report = reports.report(output, BASE.isoformat(), end,
                                scratch_directory=output / 'report-copies')
        save(output / 'terminal-report.json', report)
        assert not report['runtime_failures'] and not report['publication_failures'], report
        storage = report['runtime_timing'].get('storage') or {}
        assert storage.get('archive') == 'CONTENT_VERIFIED', storage
        assert storage.get('kind') == 'DETACHED', storage
        assert storage.get('dropped') == storage.get('write_failures') == 0, storage
        assert storage.get('writers_not_closed') == 2, storage
        assert report['run_execution'] == {
            'status': 'RECORDED', 'entry_fills': 3, 'exit_fills': 3,
            'completed_round_trips': 3, 'carry_in_exits': 0}, report
        assert report['account_total_fills'] == 6, report
        return {'status': 'TERMINAL_AUDIT_PASSED', 'source': 'STOPPED_NATIVE_FILES',
                'report_sha256': hashlib.sha256((output / 'terminal-report.json').read_bytes()).hexdigest(),
                'execution': report['run_execution'], 'account_total_fills': report['account_total_fills'],
                'storage': storage}
    finally:
        os.close(fd)


def history_reader(at, policy, right):
    from test_observed_profile_lifecycle import market_reader
    from test_swing_bar_mapping_proof import synthetic

    from app.options.read_capture import CaptureResult
    from app.options.read_gateway import CapturePlan

    async def capture(capture_policy, *, schemas, plan):
        market = CapturePlan.model_validate(plan.model_dump() | {
            'calls': [c for c in plan.calls if not c.label.startswith('swing-')]})
        value = await market_reader(at, policy, right=right)(capture_policy, schemas=schemas, plan=market)
        observations = list(value.observations)
        if len(market.calls) != len(plan.calls):
            _, history_plan, history = await asyncio.to_thread(synthetic, schemas, at)
            requested = [c for c in plan.calls if c.label.startswith('swing-')]
            if requested != list(history_plan.calls):
                raise ValueError('EXACT_HISTORY_FIXTURE_PLAN_REQUIRED')
            observations += history['result']['observations']
        return CaptureResult.model_validate(value.model_dump() | {'plan': plan, 'observations': observations})
    return capture


async def seed_history(runtime, feed, settings, policy, times, *, right,
                       inputs=HISTORY_INPUTS, snapshots=HISTORY_SNAPSHOTS):
    """Prepare volume through native APIs; not a timed ingestion/reliability test.

    Collector quotas/sequence, original packet hashes, snapshot lineage and the
    owner's restore fence remain real. Only fixture clocks are accelerated here;
    the subsequent continuous lifecycle starts at BASE and never skips time.
    """
    if type(inputs) is not int or type(snapshots) is not int or not 0 < inputs <= snapshots:
        raise ValueError('POSITIVE_HISTORY_VOLUME_REQUIRED')
    from app.mixed.runtime import validate_packet

    engine = runtime.c.engine
    started = time.monotonic()
    progress_path = feed.directory.parent / 'history-progress.json'
    progress = {'status': 'PREPARING', 'stage': 'INGEST', 'planned_inputs': inputs,
                'planned_snapshots': snapshots, 'completed_inputs': 0, 'completed_snapshots': 0,
                'history_committed': False}
    save(progress_path, progress)
    next_progress = started + 5
    feed.cycle_needed = lambda _now: False  # Market history, never historical model calls.
    first = times[0]
    # Batch disposable preparation only. Active lifecycle transactions are not patched.
    with engine.journal.write() as db, pytest.MonkeyPatch.context() as batch:
        # Reuse this fenced connection for native preparation calls. SQLite
        # permits one writer; after dirty-page spill, separate readers can also
        # self-block. Native validation must see this transaction's own rows.
        batch.setattr(engine.journal, 'write', lambda: nullcontext(db))
        batch.setattr(engine.journal, 'read', lambda **_kwargs: nullcontext(db))
        for index in range(inputs):
            at = first + timedelta(seconds=index * policy.poll_seconds)
            times[0] = at
            outcome = await feed.tick(now=at, source_settings=settings,
                                      reader=history_reader(at, policy, right))
            if outcome['status'] != 'DELIVERED':
                raise ValueError('HISTORY_CAPTURE_NOT_DELIVERED', outcome)
            packet = read_packet(feed.directory / 'feed.json')
            times[0] = packet.recorded_at
            validate_packet(runtime.c, packet)
            digest = fingerprint(packet)
            runtime.scope.record(db, packet, times[0], digest)
            runtime.mixed.record(db, packet, times[0], digest)
            for _ in range(snapshots // inputs + int(index < snapshots % inputs)):
                times[0] += timedelta(microseconds=1)
                result = engine.reconcile(engine.venue.snapshot(times[0]), now=times[0])
                if not result['reconciled']:
                    raise ValueError('HISTORY_RECONCILIATION_FAILED', result)
            runtime.mixed.complete(packet, None, _db=db)
            progress.update(completed_inputs=index + 1,
                            completed_snapshots=(snapshots // inputs) * (index + 1)
                                + min(index + 1, snapshots % inputs),
                            elapsed_seconds=time.monotonic() - started)
            if time.monotonic() >= next_progress:
                save(progress_path, progress)
                next_progress = time.monotonic() + 5
        progress.update(stage='COMMIT', elapsed_seconds=time.monotonic() - started)
        save(progress_path, progress)
    progress.update(stage='VERIFY', history_committed=True, elapsed_seconds=time.monotonic() - started)
    save(progress_path, progress)
    with engine.journal.read(verify_restore=True) as db:
        tables = ('execution_snapshots', 'execution_events', 'execution_mixed_runtime_inputs',
                  'execution_option_scope_runtime_inputs', 'execution_portfolio_orders', 'execution_model_calls')
        counts = {name: db.execute('SELECT COUNT(*) FROM ' + name).fetchone()[0] for name in tables}
        from app.mixed.runtime import stored_inputs
        from app.options.scope_runtime import stored_inputs as scope_inputs
        if stored_inputs(db, times[0])['statuses'] != {'DELIVERED': inputs}:
            raise ValueError('HISTORY_MIXED_LINEAGE_INCOMPLETE')
        if scope_inputs(db, times[0])['statuses'] != {'OBSERVED': inputs}:
            raise ValueError('HISTORY_SCOPE_LINEAGE_INCOMPLETE')
    if counts['execution_snapshots'] < snapshots or counts['execution_portfolio_orders'] or counts['execution_model_calls']:
        raise ValueError('HISTORY_FINANCIAL_BOUNDARY_CHANGED')
    progress.update(status='PREPARED', stage='COMPLETE', elapsed_seconds=time.monotonic() - started)
    save(progress_path, progress)
    return {'profile': HISTORY_PROFILE, 'counts': counts,
            'collector_attempts': feed.db.execute('SELECT COUNT(*) FROM attempts').fetchone()[0],
            'preparation_seconds': time.monotonic() - started,
            'preparation_clock': 'ACCELERATED_BEFORE_MEASURED_LIFECYCLE',
            'payload': 'NATIVE_MARKET_PACKETS_AND_FLAT_VENUE_SNAPSHOTS',
            'source_account_used': False, 'provider_calls': False}


def prepare(output, *, right='CALL', history_profile=None, storage_profile=None):
    if history_profile not in (None, HISTORY_PROFILE):
        raise ValueError('KNOWN_HISTORY_PROFILE_REQUIRED')
    settings, policy = proof_module().fixture_settings(output)
    schema = schemas.__wrapped__(SimpleNamespace())
    for path, text in ((output / 'synthetic-key', 'offline-never-transmitted'),
                       (output / 'policy.json', policy.model_dump_json()),
                       (output / 'schemas.json', schema.model_dump_json())):
        path.write_text(text)
        path.chmod(0o600)
    before = BASE - timedelta(minutes=5, seconds=HISTORY_INPUTS * policy.poll_seconds if history_profile else 0)
    times = [before]
    initialize(output / 'owner', settings, clock=lambda: times[0])
    feed = ContinuousFeed(output / 'collector', policy, schema, create=True)
    feed.close()
    with existing_runtime(output / 'owner', clock=lambda: times[0]) as (runtime, _):
        async def stopped_owner():
            stop, ready = asyncio.Event(), asyncio.Event()
            task = asyncio.create_task(runtime.run(stop, ready=ready))
            try:
                await asyncio.wait_for(ready.wait(), 15)
            finally:
                stop.set()
                await task
        asyncio.run(stopped_owner())
        if history_profile:
            feed = ContinuousFeed(output / 'collector', policy, schema)
            try:
                history = asyncio.run(seed_history(runtime, feed, settings, policy, times, right=right))
                save(output / 'history-seed.json', history)
            finally:
                feed.close()
        seed_capacity(runtime.c.engine.journal, 112)
    telemetry_store.migrate_stopped(output / 'owner/options.db', now=times[0])
    if storage_profile == 'row-checkpoint-v1':
        from app.execution import incremental_restore, packet_history
        packets = packet_history.migrate_stopped(output / 'owner/options.db', now=times[0])
        checkpoint = incremental_restore.migrate_stopped(output / 'owner/options.db', now=times[0])
        save(output / 'storage-profile.json', {'profile': storage_profile,
                                              'packets': packets, 'checkpoint': checkpoint})
    elif storage_profile is not None:
        raise ValueError('KNOWN_STORAGE_PROFILE_REQUIRED')
    publisher = DashboardPublisher(output / 'owner', output / 'dashboard', os.getuid(), os.getgid(),
                                   create=True, clock_source=lambda: BASE)
    try:
        publisher.publish()
        initial = dashboard_reader.file_identity(output / 'dashboard/options.db', os.getuid(), os.getgid())
    finally:
        publisher.close()
    (output / 'report-copies').mkdir(mode=0o700)
    save(output / 'prepare.json', {'status': 'HISTORY_PREPARED' if history_profile else 'PREPARED',
                                   'dashboard_identity': initial})


def same_account(before, after, keys):
    for key in keys:
        assert before[key] == after[key], ('RECOVERY_CHANGED_ACCOUNT', key)


@asynccontextmanager
async def supervised_controller(operation, stop, result):
    """Drain while the caller's fixture isolation remains installed on failure."""
    task = asyncio.create_task(operation)
    try:
        yield task
    finally:
        primary = sys.exc_info()[1]
        stop.set()
        try:
            result['shutdown'] = await asyncio.wait_for(task, 40)
        except BaseException as exc:
            result['shutdown_error'] = type(exc).__name__
            if isinstance(exc, connected.ComponentFailure):
                result['shutdown_component_failures'] = exc.details
            if primary is None:
                raise


async def exercise(output, phase, right, fault):
    settings, policy = proof_module().fixture_settings(output)
    owner = output / 'owner'
    checkpoint = json.loads((output / 'crash.json').read_text()) if phase != 'trade' else None
    held = json.loads((output / 'held-crash.json').read_text()) if phase == 'protect' else None
    anchor = held or checkpoint
    if checkpoint:
        assert (checkpoint['right'], checkpoint['fault']) == (right, fault)
    clock = (SegmentClock(datetime.fromisoformat(anchor['clock_origin']),
                          started=anchor['clock_monotonic_origin']) if anchor else SegmentClock(BASE))
    result = {'version': 'paper-continuous-recovery-v2', 'phase': phase, 'status': 'RUNNING',
              'right': right, 'fault': fault, 'clock': 'CONTINUOUS_REAL_ELAPSED',
              'controller': 'app.mixed.connected_runtime.run', 'provider_calls': False,
              'live_enabled': False, 'qualification_ready': False, 'history': [],
              'capture_attempts': 0, 'report_reads': 0, 'publications': 0,
              'observation_profile': OBSERVATION_PROFILE, 'report_source': 'PUBLISHED_DASHBOARD',
              'active_operation': 'CONTROLLER',
              'entry_cycles': [], 'native_children': []}
    if phase == 'trade':
        prepared = json.loads((output / 'prepare.json').read_bytes())
        result.update(prepared_dashboard_identity=prepared['dashboard_identity'], startup_publication_waits=0)
    save(output / (phase + '.json'), result)
    original_open, original_feed = connected.existing_runtime, ContinuousFeed.run
    original_publish, original_spawn = DashboardPublisher.publish, asyncio.create_subprocess_exec
    target = [checkpoint['target'] if checkpoint else None]
    active = [None]
    children = []
    models = []
    verified_held = [False]

    async def forbidden(*args, **kwargs):
        raise AssertionError('EXTERNAL_MODEL_OR_PROVIDER_TRANSPORT_FORBIDDEN')

    async def spawn(*args, **kwargs):
        child = await original_spawn(*args, **kwargs)
        children.append(child)
        return child

    def crash(status, code):
        assert all(c.returncode is not None for c in children), 'UNREAPED_NATIVE_CHILD'
        result.update(status=status, native_children=[{'pid': c.pid, 'exit_code': c.returncode} for c in children])
        save(output / (phase + '.json'), result)
        os._exit(code)

    async def model(request, _secret, *, broad):
        assert phase == 'trade' and len(models) < 3, 'UNEXPECTED_NEW_ENTRY_MODEL'
        models.append(request.packet.cycle_key)
        active[0].c.engine.venue.fault = fault if len(models) == 3 else 'NONE'
        item = request.packet.opportunities[0]
        stop = item.candidate.proposal.underlying_invalidation
        price = item.underlying.ask if right == 'CALL' else item.underlying.bid
        goal = price + 2 * (price - stop)
        target[0] = {'symbol': item.underlying.symbol, 'price': str(goal)}
        plan = plan_class(request.packet.policy)(decision_id=request.packet.decision_id,
            packet_hash=fingerprint(request.packet), action='ENTER', stock=False, scope=False,
            candidate_id=item.candidate.candidate_id, condition='NOW', underlying_invalidation=stop,
            underlying_target=goal, horizon_seconds=600, evidence_ids=item.evidence_ids,
            thesis='Synthetic confirmed breakout', uncertainty='Offline controller workload')
        return entry_judgment.result_for(request, plan=plan, count=100, usage=UsageEvidence(
            request_id=f'continuous-entry-{len(models)}', model=settings.execution.cost_policy.model,
            input_tokens=100, output_tokens=20))

    @contextmanager
    def opened(*args, **kwargs):
        with original_open(*args, **kwargs) as pair:
            runtime = active[0] = pair[0]
            runtime.c._model_run = model
            cycle, tick = runtime._cycle, runtime.tick
            before = financial_state(runtime.c.engine, clock())
            result['history'].append(before)
            if checkpoint:
                assert before['submit_count'] == 5 and before['entry_halted']
                same_account(checkpoint['before'], before, ('model_calls_sha256', 'model_costs'))
                if held:
                    same_account(held['before'], before, ('cash', 'settled_cash', 'execution', 'positions'))
                    assert fingerprint(runtime.c.engine.venue.snapshot(clock()).positions) == held['positions_sha256']

            async def observed_cycle(*args, **kwargs):
                value = await cycle(*args, **kwargs)
                state = financial_state(runtime.c.engine, clock())
                result['history'].append(state)
                result['entry_cycles'].append(models[-1] if models else None)
                assert state['submit_count'] == 2 * len(models) - 1, 'ENTRY_DID_NOT_ACCEPT_ONCE'
                if len(models) == 3:
                    receipt = unknown_checkpoint(runtime.c.engine, clock(), target[0], right, fault)
                    assert receipt['before']['entry_halted']
                    receipt.update(clock.checkpoint(), crash_point='COMPLETED_THIRD_CYCLE')
                    save(output / 'crash.json', receipt)
                    crash('EXPECTED_OWNER_CRASH_READY', 86)
                return value

            async def observed_tick():
                value = await tick()
                if phase == 'recover' and len(runtime.c.engine.venue.snapshot(clock()).positions) == 1:
                    state = financial_state(runtime.c.engine, clock())
                    assert state['submit_count'] == 5 and state['unresolved_orders'] == 0
                    same_account(checkpoint['before'], state, ('model_calls_sha256', 'model_costs'))
                    save(output / 'held-crash.json', {**clock.checkpoint(), 'before': state,
                         'owner_pid': os.getpid(),
                         'positions_sha256': fingerprint(runtime.c.engine.venue.snapshot(clock()).positions)})
                    result['history'].append(state)
                    crash('EXPECTED_HELD_OWNER_CRASH_READY', 87)
                if phase == 'protect':
                    verified_held[0] = True
                return value

            runtime._cycle, runtime.tick = observed_cycle, observed_tick
            yield pair

    async def collect(self, stop, **kwargs):
        async def capture(capture_policy, **request):
            at = clock()
            result['capture_attempts'] += 1
            runtime = active[0]
            positions = runtime.c.engine.venue.snapshot(at).positions
            # The synthetic market touches the approved target only after the
            # fill is durable. Recovery first proves held identity before exit.
            touch = bool(positions) and (phase == 'trade' or (phase == 'protect' and verified_held[0]))
            response = await targeted_reader(at, policy, right, target[0] if touch else None)(
                capture_policy, **request)
            await asyncio.sleep(max(0, (response.collected_at - clock()).total_seconds()))
            return response
        await original_feed(self, stop, **kwargs, reader=capture)

    def publish(self, *args, **kwargs):
        value = original_publish(self, *args, **kwargs)
        assert value['status'] == 'PUBLISHED', value
        result['publications'] += 1
        return value

    stop = asyncio.Event()
    try:
        with pytest.MonkeyPatch.context() as patch:
            patch.setattr(connected, 'existing_runtime', opened)
            patch.setattr(ContinuousFeed, 'run', collect)
            patch.setattr(DashboardPublisher, 'publish', publish)
            patch.setattr(asyncio, 'create_subprocess_exec', spawn)
            patch.setattr(entry_judgment, 'run_entry_process', forbidden)
            patch.setattr(position_judgment, 'run_position_process', forbidden)
            patch.setattr('app.options.read_capture._collect_owned', forbidden)
            args = owner, output / 'collector', output / 'policy.json', output / 'schemas.json'
            state = connected.check(*args, clock_source=clock)[0]['owner_state']
            operation = connected.run(*args, stop, clock_source=clock,
                snapshot_directory=output / 'dashboard', reader_uid=os.getuid(), reader_gid=os.getgid(),
                resume_flat_reviewed_revision=state['owner_revision'] if phase == 'trade' else None)
            async with supervised_controller(operation, stop, result) as task:
                await observe_controller(task, result, output, phase, clock, active, checkpoint)
        result['active_operation'] = 'FINAL_ACCOUNTING'
        view = MixedObserver(owner / 'options.db', settings.limits.population_id,
                             clock=clock, native_journal=True).report(limit=100)
        assert view['status'] == 'OK' and view['accounting'] == 'VERIFIED'
        assert not view['positions'] and view['fill_count'] == 6, view
        assert all(c.returncode is not None for c in children)
        with closing(sqlite3.connect((owner / 'options.db').as_uri() + '?mode=ro', uri=True)) as db:
            db.row_factory = sqlite3.Row
            binding = telemetry_store.binding(db)
        with telemetry_store.connect_store(owner / 'options.db', binding) as db:
            result['diagnostic_writers'] = [dict(row) for row in db.execute('SELECT * FROM telemetry_writers')]
        assert sum(w['status'] != 'CLOSED' for w in result['diagnostic_writers']) == 2
        result['active_operation'] = 'TERMINAL_AUDIT'
        save(output / (phase + '.json'), result)
        result['terminal_audit'] = terminal_audit(output, clock().isoformat())
        result.update(status='RECOVERY_WORKLOAD_PASSED', final_accounting='VERIFIED_FLAT',
                      final_cash=view['cash'], finished_at=clock().isoformat(),
                      active_operation=None,
                      native_children=[{'pid': c.pid, 'exit_code': c.returncode} for c in children])
    except BaseException as exc:
        result.update(status='FAILED', error_class=type(exc).__name__, error=str(exc)[:500])
        result['frames'] = failure_details(exc)['frames']
        if isinstance(exc, connected.ComponentFailure):
            result['component_failures'] = exc.details
        raise
    finally:
        save(output / (phase + '.json'), result)
    return result


def first_report_elapsed(clock):
    # The trade clock starts at BASE before the owner checks. Never restart
    # this allowance when the observer wakes or the first file is replaced.
    elapsed = (clock() - BASE).total_seconds()
    if not 0 <= elapsed < dashboard_reader.MAX_PUBLICATION_AGE:
        raise ValueError('SOAK_FIRST_PUBLICATION_DEADLINE')
    return elapsed


async def observe_controller(task, result, output, phase, clock, active, checkpoint):
    next_report = clock() + timedelta(seconds=5)
    while True:
        if task.done():
            await task
            raise AssertionError('CONTROLLER_STOPPED_EARLY')
        if active[0] is not None and active[0].entry_fault is not None:
            raise AssertionError('CONTROLLER_ENTRY_FAILED', active[0].entry_fault)
        if clock() >= next_report:
            result['active_operation'] = 'LIVE_REPORT'
            first = phase == 'trade' and not result['report_reads']
            if first:
                elapsed = first_report_elapsed(clock)
                # Only the stopped file installed by prepare may still be pending.
                # A replacement must pass the reader, even if publish has not returned.
                if not result['publications'] and awaiting_initial_publication(
                        output / 'dashboard', dashboard_binding(output),
                        tuple(result['prepared_dashboard_identity']), elapsed):
                    result['startup_publication_waits'] += 1
                    if result['startup_publication_waits'] == 1:
                        save(output / 'trade.json', result)
                    await asyncio.sleep(.25)
                    continue
            report = await asyncio.to_thread(live_report, output, clock)
            if first:
                result['first_current_report_seconds'] = first_report_elapsed(clock)
            save(output / 'latest-live-report.json', report)
            result['report_reads'] += 1
            result['active_operation'] = 'CONTROLLER'
            next_report = clock() + timedelta(seconds=30)
            save(output / (phase + '.json'), result)
        if phase == 'protect' and active[0] is not None:
            current = financial_state(active[0].c.engine, clock())
            if current['execution']['completed_round_trips'] == 3 and current['unresolved_orders'] == 0:
                assert current['positions'] == 0 and current['submit_count'] == 6 and current['entry_halted']
                same_account(checkpoint['before'], current, ('model_calls_sha256', 'model_costs'))
                assert len(current['model_costs']) == 3 and all(Decimal(v) > 0 for v in current['model_costs'])
                result['history'].append(current)
                break
        await asyncio.sleep(.25)


def run(output, phase, *, right, fault, history_profile=None, storage_profile=None):
    if history_profile not in (None, HISTORY_PROFILE):
        raise ValueError('KNOWN_HISTORY_PROFILE_REQUIRED')
    if storage_profile not in (None, 'row-checkpoint-v1') or (storage_profile and not history_profile):
        raise ValueError('HISTORY_STORAGE_PROFILE_REQUIRED')
    if phase == 'prepare':
        if history_profile is None:
            raise ValueError('HISTORY_PROFILE_REQUIRED')
        prepare(output, right=right, history_profile=history_profile, storage_profile=storage_profile)
        return
    if phase == 'trade' and history_profile is None:
        prepare(output, right=right)
    if history_profile and json.loads((output / 'history-seed.json').read_text())['profile'] != history_profile:
        raise ValueError('HISTORY_SEED_REQUIRED')
    if storage_profile and json.loads((output / 'storage-profile.json').read_text())['profile'] != storage_profile:
        raise ValueError('STORAGE_PROFILE_REQUIRED')
    return asyncio.run(exercise(output, phase, right, fault))
