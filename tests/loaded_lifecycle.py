"""Finite same-owner PAPER lifecycle/recovery workload; no service transports.

Idle gaps between five-minute slots are skipped ONLY while flat. Within each
active segment the synthetic market clock advances with real monotonic time.
This is not a continuous-day or production-artifact qualification.
"""

import asyncio
import json
import os
import sys
import time
from contextlib import closing
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from soak_diagnostics import entry_diagnostic
from soak_worker import BASE, save, seed_capacity
from test_observed_profile_lifecycle import market_reader
from test_option_runtime import enable, step
from test_robinhood_read_mapping import schemas

from app.execution import telemetry_store
from app.execution.economics import UsageEvidence
from app.execution.telemetry_store import migrate_stopped
from app.mixed.continuous_feed import ContinuousFeed
from app.mixed.dashboard_snapshot import DashboardPublisher
from app.mixed.observer import MixedObserver
from app.mixed.scope_schedule import wait_seconds
from app.options import entry_judgment, position_judgment
from app.options.engine import fingerprint
from app.options.entry_reasoning import plan_class
from app.options.runtime import read_packet
from app.options.runtime_cli import existing_runtime, initialize
from app.robinhood.schedule import XNYSCalendar


class SegmentClock:
    def __init__(self, at, *, started=None):
        self.origin, self.started = at, time.monotonic() if started is None else started
        if self.started > time.monotonic():
            raise ValueError('MONOTONIC_CLOCK_REWOUND')

    def __call__(self):
        return self.origin + timedelta(seconds=time.monotonic() - self.started)

    def jump_flat(self, at, positions, unresolved_orders=0):
        if positions or unresolved_orders or at <= self():
            raise ValueError('IDLE_CLOCK_JUMP_REQUIRES_FLAT_FORWARD_BOUNDARY')
        previous = self()
        self.origin, self.started = at, time.monotonic()
        return {'from': previous.isoformat(), 'to': at.isoformat(), 'reason': 'FLAT_IDLE_GAP_ONLY'}

    def checkpoint(self):
        # The origin pair survives a same-host process restart. Interpreter
        # startup and downtime still consume the original quote/approval lease.
        return {'at': self().isoformat(), 'clock_origin': self.origin.isoformat(),
                'clock_monotonic_origin': self.started}


def proof_module():
    import importlib.util

    path = Path(__file__).resolve().parents[1] / 'scripts/paper-soak-proof.py'
    spec = importlib.util.spec_from_file_location('lifecycle_proof', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def financial_state(engine, at):
    """Count real retained rows, not padding or inferred trading days."""
    with engine.journal.read(verify_restore=True) as db:
        tables = ('execution_portfolio_orders', 'execution_model_calls',
                  'execution_events', 'execution_option_opportunities', 'execution_option_runtime_slots')
        counts = {name: db.execute(f'SELECT COUNT(*) FROM {name}').fetchone()[0] for name in tables}
        calls = [dict(row) for row in db.execute('SELECT * FROM execution_model_calls ORDER BY rowid')]
        halted = engine._control(db)['halted']
        unresolved = db.execute("SELECT COUNT(*) FROM execution_portfolio_orders WHERE status NOT IN "
                                "('FILLED','CANCELED','REJECTED','EXPIRED')").fetchone()[0]
        selected_bytes = db.execute('SELECT COALESCE(SUM(length(intent_json)+length(approval_json)+'
                                    'length(COALESCE(observation_json,\'\'))),0) FROM execution_portfolio_orders').fetchone()[0]
        from test_paper_session_report import module as reports

        execution = reports.fill_evidence(db, BASE.isoformat(), at.isoformat())[2]
    snap = engine.venue.snapshot(at)
    return {'counts': counts, 'execution': execution, 'cash': str(snap.cash),
            'settled_cash': str(snap.settled_cash), 'positions': len(snap.positions),
            'submit_count': engine.venue.submit_count, 'entry_halted': halted, 'unresolved_orders': unresolved,
            'order_payload_bytes': selected_bytes,
            'model_calls_sha256': fingerprint(calls), 'model_costs': [r['cost'] for r in calls],
            'database_bytes': engine.journal.path.stat().st_size}


def unknown_checkpoint(engine, at, target, right, fault):
    with engine.journal.read(verify_restore=True) as db:
        rows = db.execute("SELECT * FROM execution_portfolio_orders WHERE status='UNKNOWN'").fetchall()
        assert len(rows) == 1, 'ONE_UNKNOWN_PORTFOLIO_ORDER_REQUIRED'
        row = rows[0]
        event = db.execute("SELECT payload FROM execution_events WHERE kind='ATTEMPT_UNCERTAIN' "
                           'AND client_id=? ORDER BY sequence DESC LIMIT 1', (row['client_id'],)).fetchone()
        assert event and json.loads(event[0])['error_class'] == 'FixtureProcessFailed', 'UNEXPECTED_ACCEPT_FAILURE'
    return {'at': at.isoformat(), 'target': target, 'client_id': row['client_id'],
            'before': financial_state(engine, at), 'owner_pid': os.getpid(),
            'right': right, 'fault': fault, 'failure_class': 'FixtureProcessFailed'}


def targeted_reader(at, policy, right, target):
    reader = market_reader(at, policy, right=right)

    async def capture(capture_policy, **kwargs):
        result = await reader(capture_policy, **kwargs)
        if target is None:
            return result
        # Explicit synthetic target touch and executable premium, never change
        # the held target/stop or timestamps to make the engine accept an entry.
        catalog = {item.instrument_id: item.contract.underlying for item in policy.candidates}
        for item in result.observations:
            for row in item['raw']['structuredContent']['data']['results']:
                quote = row.get('quote')
                if quote is None:
                    continue
                if item['tool'] == 'get_equity_quotes' and quote['symbol'] == target['symbol']:
                    price = Decimal(target['price'])
                    quote.update(bid_price=str(price if right == 'CALL' else price - Decimal('.01')),
                                 ask_price=str(price + Decimal('.01') if right == 'CALL' else price))
                elif item['tool'] == 'get_option_quotes' and catalog[quote['instrument_id']] == target['symbol']:
                    quote.update(bid_price='1.35', ask_price='1.36')
        return result

    return capture


async def exercise(output, phase, right, fault):
    proof = proof_module()
    settings, policy = proof.fixture_settings(output)
    schema = schemas.__wrapped__(SimpleNamespace())
    owner = output / 'owner'
    checkpoint = json.loads((output / 'crash.json').read_text()) if phase != 'trade' else None
    held_checkpoint = json.loads((output / 'held-crash.json').read_text()) if phase == 'protect' else None
    if checkpoint:
        assert (checkpoint['right'], checkpoint['fault']) == (right, fault), 'RECOVERY_SCENARIO_CHANGED'
    anchor = held_checkpoint or checkpoint
    clock = (SegmentClock(datetime.fromisoformat(anchor['clock_origin']), started=anchor['clock_monotonic_origin'])
             if anchor else SegmentClock(BASE))
    result = {'phase': phase, 'status': 'RUNNING', 'right': right, 'fault': fault,
              'clock': 'REAL_ELAPSED_WITH_DECLARED_FLAT_IDLE_GAPS', 'idle_gaps': [], 'entries': [],
              'history': [], 'publications': 0, 'provider_calls': False, 'live_enabled': False,
              'qualification_ready': False}
    save(output / (phase + '.json'), result)
    feed = ContinuousFeed(output / 'collector', policy, schema)
    publisher = DashboardPublisher(owner, output / 'dashboard', os.getuid(), os.getgid(),
                                   create=phase == 'trade', clock_source=clock)
    target = [checkpoint['target'] if checkpoint else None]
    model_calls = []
    children = []
    spawn = asyncio.create_subprocess_exec

    async def tracked_spawn(*args, **kwargs):
        child = await spawn(*args, **kwargs)
        children.append(child)
        return child

    def reaped():
        assert all(child.returncode is not None for child in children), 'UNREAPED_NATIVE_CHILD'
        result['native_children'] = [{'pid': child.pid, 'exit_code': child.returncode} for child in children]

    async def forbidden(*args, **kwargs):
        raise AssertionError('EXTERNAL_MODEL_OR_PROVIDER_TRANSPORT_FORBIDDEN')

    async def model(request, _secret, *, broad):
        if phase != 'trade':
            raise AssertionError('RECOVERY_MUST_NOT_REQUEST_NEW_ENTRY_MODEL')
        item = request.packet.opportunities[0]
        stop = item.candidate.proposal.underlying_invalidation
        anchor = item.underlying.ask if right == 'CALL' else item.underlying.bid
        goal = anchor + 2 * (anchor - stop)
        plan = plan_class(request.packet.policy)(
            decision_id=request.packet.decision_id, packet_hash=fingerprint(request.packet),
            action='ENTER', stock=False, scope=False, candidate_id=item.candidate.candidate_id,
            condition='NOW', underlying_invalidation=stop, underlying_target=goal,
            horizon_seconds=600, evidence_ids=item.evidence_ids,
            thesis='Known synthetic breakout', uncertainty='Lifecycle fixture, not strategy evidence')
        target[0] = {'symbol': item.underlying.symbol, 'price': str(goal)}
        model_calls.append(request.packet.cycle_key)
        return entry_judgment.result_for(request, plan=plan, count=100, usage=UsageEvidence(
            request_id=f'loaded-lifecycle-{len(model_calls)}', model=settings.execution.cost_policy.model,
            input_tokens=100, output_tokens=20))

    async def publish(stop):
        while not stop.is_set():
            value = await asyncio.to_thread(publisher.publish)
            assert value['status'] == 'PUBLISHED', value
            result['publications'] += 1
            try:
                await asyncio.wait_for(stop.wait(), 2)
            except TimeoutError:
                pass

    try:
        with pytest.MonkeyPatch.context() as patch, existing_runtime(owner, clock=clock) as (runtime, _):
            patch.setattr(entry_judgment, 'run_entry_process', forbidden)
            patch.setattr(position_judgment, 'run_position_process', forbidden)
            patch.setattr('app.options.read_capture._collect_owned', forbidden)
            patch.setattr(asyncio, 'create_subprocess_exec', tracked_spawn)
            runtime.c._model_run = model
            enable(runtime)  # Drive real tick/cycle code; no controller or resume permission.
            engine = runtime.c.engine

            async def deliver(*, cycle=False, touch=False):
                # Pacing is persisted in the collector; a fresh interpreter is
                # not permission to poll early or reset its sliding read quota.
                await asyncio.sleep(wait_seconds(feed, clock()))
                at = clock()
                reader = targeted_reader(at, policy, right, target[0] if touch else None)

                async def capture(*args, **kwargs):
                    response = await reader(*args, **kwargs)
                    await asyncio.sleep(max(0, (response.collected_at - clock()).total_seconds()))
                    return response

                outcome = await feed.tick(now=at, source_settings=settings,
                    window=XNYSCalendar().current_window(at) if cycle else None, reader=capture)
                assert outcome['status'] == 'DELIVERED', outcome
                await step(runtime)
                if background.done():
                    await background
                    raise AssertionError('PUBLISHER_STOPPED')
                return read_packet(feed.directory / 'feed.json')

            stop = asyncio.Event()
            background = asyncio.create_task(publish(stop))
            try:
                result['history'].append(financial_state(engine, clock()))
                if phase == 'trade':
                    for index in range(3):
                        if index:
                            result['idle_gaps'].append(clock.jump_flat(BASE + timedelta(minutes=5 * index),
                                engine.venue.snapshot(clock()).positions,
                                financial_state(engine, clock())['unresolved_orders']))
                        engine.venue.fault = fault if index == 2 else 'NONE'
                        before = engine.venue.submit_count
                        await deliver(cycle=True)
                        assert len(model_calls) == index + 1, 'EXPECTED_PAID_ENTRY_NOT_EVALUATED'
                        diagnostic = entry_diagnostic(owner / 'options.db', model_calls[-1])
                        result['entries'].append(diagnostic)
                        save(output / 'trade.json', result)
                        assert diagnostic['decision_status'] == ('UNKNOWN' if index == 2 else 'OPEN'), diagnostic
                        assert engine.venue.submit_count == before + 1, 'ENTRY_ACCEPT_COUNT_MISMATCH'
                        result['history'].append(financial_state(engine, clock()))
                        if index == 2:
                            assert result['history'][-1]['entry_halted'], 'UNKNOWN_MUST_FENCE_ENTRIES'
                            checkpoint = unknown_checkpoint(engine, clock(), target[0], right, fault)
                            checkpoint.update(clock.checkpoint())
                            save(output / 'crash.json', checkpoint)
                            reaped()
                            result['status'] = 'EXPECTED_OWNER_CRASH_READY'
                            save(output / 'trade.json', result)
                            # Deliberately skip owner/writer cleanup AFTER durable
                            # venue acceptance and recorded UNKNOWN. Parent reaps it.
                            os._exit(86)
                        await deliver()
                        assert len(engine.venue.snapshot(clock()).positions) == 1
                        await deliver(touch=True)
                        await deliver(touch=True)
                        state = financial_state(engine, clock())
                        assert state['positions'] == 0 and state['execution']['completed_round_trips'] == index + 1, state
                        result['history'].append(state)
                else:
                    before = financial_state(engine, clock())
                    assert before['submit_count'] == checkpoint['before']['submit_count'] == 5
                    assert before['model_calls_sha256'] == checkpoint['before']['model_calls_sha256']
                    assert before['entry_halted']
                    assert len(before['model_costs']) == 3 and all(Decimal(v) > 0 for v in before['model_costs'])
                    packet = read_packet(feed.directory / 'feed.json')
                    quote = next(q for q in packet.frame.quotes if q.instrument.contract.underlying == target[0]['symbol']
                                 and q.instrument.contract.right == right)
                    underlying = next(q for q in packet.frame.underlyings if q.symbol == target[0]['symbol'])
                    # Re-dispatch before reconciliation must never place again.
                    expected = 'FILLED' if phase == 'protect' else 'UNKNOWN'
                    assert await engine.dispatch(checkpoint['client_id'], quote, underlying, now=clock()) == expected
                    assert engine.venue.submit_count == 5
                    if phase == 'protect':
                        assert before['positions'] == 1
                        for key in ('cash', 'settled_cash', 'model_calls_sha256', 'execution'):
                            assert before[key] == held_checkpoint['before'][key], ('HELD_RESTART_CHANGED_ACCOUNT', key)
                        assert fingerprint(engine.venue.snapshot(clock()).positions) == held_checkpoint['positions_sha256']
                    await deliver()
                    if phase == 'recover':
                        # Quote-fill processing precedes the native snapshot in a
                        # tick. UNKNOWN must first be reconciled to the observed
                        # OPEN order; only the next fresh poll may fill it.
                        with engine.journal.read() as db:
                            row = db.execute('SELECT status FROM execution_portfolio_orders WHERE client_id=?',
                                             (checkpoint['client_id'],)).fetchone()
                        assert row[0] == 'OPEN' and engine.venue.submit_count == 5
                        result['reconciled_before_fill'] = financial_state(engine, clock())
                        await deliver()
                    held = financial_state(engine, clock())
                    assert held['positions'] == 1 and held['submit_count'] == 5, held
                    if phase == 'recover':
                        save(output / 'held-crash.json', {**clock.checkpoint(), 'before': held,
                             'positions_sha256': fingerprint(engine.venue.snapshot(clock()).positions),
                             'owner_pid': os.getpid()})
                        reaped()
                        result.update(status='EXPECTED_HELD_OWNER_CRASH_READY', recovered=held)
                        save(output / 'recover.json', result)
                        os._exit(87)
                    await deliver(touch=True)
                    await deliver(touch=True)
                    final = financial_state(engine, clock())
                    assert final['positions'] == 0 and final['submit_count'] == 6
                    assert final['execution']['completed_round_trips'] == 3
                    assert final['unresolved_orders'] == 0
                    assert final['counts']['execution_model_calls'] == 3
                    assert final['model_calls_sha256'] == before['model_calls_sha256']
                    assert final['entry_halted']  # A recovered order never clears the review hold.
                    await step(runtime)
                    duplicate = financial_state(engine, clock())
                    for key in ('cash', 'settled_cash', 'submit_count', 'model_calls_sha256', 'execution'):
                        assert duplicate[key] == final[key], ('DUPLICATE_OBSERVATION_CHANGED_ACCOUNT', key)
                    with engine.journal.read() as db:
                        from test_paper_session_report import module as reports

                        result['attempt_recovery'] = reports.attempt_recovery_counts(db, BASE.isoformat(), clock().isoformat())
                    assert result['attempt_recovery'] == {'matched_in_run': 1, 'unresolved_at_last_snapshot': 0}
                    result['history'].extend((held, final))
                    result['fresh_owner_pid'] = os.getpid()
                    assert result['fresh_owner_pid'] != checkpoint['owner_pid']
                    assert result['fresh_owner_pid'] != held_checkpoint['owner_pid']
            finally:
                primary = sys.exc_info()[1]
                stop.set()
                try:
                    await background
                except BaseException as exc:
                    result['publisher_error'] = {'class': type(exc).__name__, 'error': str(exc)[:200]}
                    if primary is None:
                        raise
            reaped()
        view = MixedObserver(owner / 'options.db', settings.limits.population_id,
                             clock=clock, native_journal=True).report(limit=100)
        assert view.get('status') == 'OK' and view.get('accounting') == 'VERIFIED', view
        assert not view['positions'] and view['fill_count'] == 6, view
        import sqlite3

        with closing(sqlite3.connect((owner / 'options.db').as_uri() + '?mode=ro', uri=True)) as db:
            db.row_factory = sqlite3.Row
            binding = telemetry_store.binding(db)
        with telemetry_store.connect_store(owner / 'options.db', binding) as db:
            result['diagnostic_writers'] = [dict(row) for row in db.execute('SELECT * FROM telemetry_writers')]
        assert sum(row['status'] != 'CLOSED' for row in result['diagnostic_writers']) == 2, 'CRASH_TRACE_GAPS_MUST_REMAIN_VISIBLE'
        result.update(status='RECOVERY_WORKLOAD_PASSED', final_accounting='VERIFIED_FLAT',
                      final_cash=view['cash'], finished_at=clock().isoformat())
    except BaseException as exc:
        result.update(status='FAILED', error_class=type(exc).__name__, error=str(exc)[:500])
        raise
    finally:
        publisher.close()
        feed.close()
        save(output / (phase + '.json'), result)
    return result


def run(output, phase, *, right, fault):
    if phase == 'trade':
        settings, policy = proof_module().fixture_settings(output)
        key = output / 'synthetic-key'
        key.write_text('offline-never-transmitted')
        key.chmod(0o600)
        initialize(output / 'owner', settings, clock=lambda: BASE - timedelta(minutes=5))
        with existing_runtime(output / 'owner', clock=lambda: BASE - timedelta(minutes=5)) as (runtime, _):
            seed_capacity(runtime.c.engine.journal, 112)
        migrate_stopped(output / 'owner/options.db', now=BASE - timedelta(minutes=5))
        ContinuousFeed(output / 'collector', policy, schemas.__wrapped__(SimpleNamespace()), create=True).close()
        save(output / 'policy.json', policy.model_dump(mode='json'))
    return asyncio.run(exercise(output, phase, right, fault))
