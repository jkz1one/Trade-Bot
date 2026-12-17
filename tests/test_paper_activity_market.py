"""Whole-session fixture eligibility and native repeated lifecycle regressions.

These tests advance synthetic input times; they are not wall-clock duration or
host-capacity qualification. Application admission/accounting stay native.
"""
import asyncio
import json
import time
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
import soak_worker as worker
from loaded_lifecycle import proof_module, targeted_reader
from test_option_runtime import enable, step
from test_robinhood_read_mapping import schemas

from app.execution import incremental_restore, packet_history, telemetry_store
from app.execution.economics import UsageEvidence
from app.mixed.continuous_feed import ContinuousFeed
from app.options import entry_judgment
from app.options.degen import scan_degen
from app.options.engine import fingerprint
from app.options.entry_reasoning import plan_class
from app.options.runtime import read_packet
from app.options.runtime_cli import existing_runtime, initialize
from app.options.selection import plan_contract_reads
from app.robinhood.schedule import XNYSCalendar


@pytest.fixture
def fixture_market(tmp_path):
    proof = proof_module()
    settings, policy = proof.fixture_settings(tmp_path)
    schema = schemas.__wrapped__(SimpleNamespace())
    return SimpleNamespace(root=tmp_path, proof=proof, settings=settings, policy=policy, schema=schema)


def test_original_flat_extension_reproduces_loss_of_later_setups(fixture_market):
    f = fixture_market
    feed = ContinuousFeed(f.root / 'old-feed', f.policy, f.schema, create=True)
    try:
        for slot in (0, 1, 2, 3, 12, 24, 36, 48, 60):
            at = worker.BASE + timedelta(seconds=slot * 300 + 1)
            window = XNYSCalendar().current_window(at)
            result = asyncio.run(feed.tick(now=at, source_settings=f.settings, window=window,
                                reader=targeted_reader(at, f.policy, 'CALL', None)))
            assert result['status'] == 'DELIVERED'
            packet = read_packet(feed.directory / 'feed.json')
            for history in packet.frame.histories:
                scan = scan_degen(history, f.settings.setup, window, now=packet.recorded_at)
                orb = next(o for o in scan.observations if o.family == 'ORB_CONTINUATION' and o.right == 'CALL')
                assert not scan.issues
                if slot < 3:
                    assert orb.status == 'CONFIRMED'
                else:
                    assert orb.reasons == ('VOLUME_CONFIRMATION_REQUIRED', 'FIFTEEN_MINUTE_CONFIRMATION_REQUIRED')
    finally:
        feed.close()


def test_every_five_minute_input_preserves_history_and_native_contract_eligibility(fixture_market):
    f = fixture_market
    feed = ContinuousFeed(f.root / 'feed', f.policy, f.schema, create=True)
    earlier = {}
    try:
        for slot in range(72):
            at = worker.BASE + timedelta(seconds=slot * 300 + 1)
            window = XNYSCalendar().current_window(at)
            result = asyncio.run(feed.tick(now=at, source_settings=f.settings, window=window,
                                          reader=worker.activity_reader(at, f.policy)))
            assert result['status'] == 'DELIVERED', (slot, result)
            packet = read_packet(feed.directory / 'feed.json')
            inventories = {i.symbol: i for i in packet.frame.inventories}
            assert {h.symbol for h in packet.frame.histories} == {'SPY', 'QQQ'}
            assert all(q.source_at == at and q.received_at == at + timedelta(seconds=1)
                       for q in packet.frame.quotes)
            for history in packet.frame.histories:
                assert len(history.bars) == 6 + slot
                prefix = earlier.get(history.symbol, ())
                assert history.bars[:len(prefix)] == prefix  # Never revise completed candles.
                earlier[history.symbol] = history.bars
                assert history.source_at == history.bars[-1].ends_at <= at
                scan = scan_degen(history, f.settings.setup, window, now=packet.recorded_at)
                plan = plan_contract_reads(scan, inventories[history.symbol], f.settings.selection,
                                           f.settings.limits, now=packet.recorded_at)
                assert not scan.issues and not plan.issues, (slot, scan, plan)
                assert plan.instruments and all(i.contract.right == 'CALL' for i in plan.instruments)
    finally:
        feed.close()


@pytest.mark.parametrize('target', [None, {'symbol': 'SPY', 'price': '604'}])
def test_activity_history_repair_preserves_quotes_identity_and_source_clocks(fixture_market, target):
    from app.mixed.continuous_feed import planned
    f = fixture_market
    at = worker.BASE + timedelta(hours=3, seconds=1)
    plan, _ = planned(f.policy, (), at, XNYSCalendar().current_window(at), cycle=True)
    before = asyncio.run(targeted_reader(at, f.policy, 'CALL', target)(f.policy.capture, schemas=f.schema, plan=plan))
    after = asyncio.run(worker.activity_reader(at, f.policy, target)(f.policy.capture, schemas=f.schema, plan=plan))
    assert before.model_dump(exclude={'observations'}) == after.model_dump(exclude={'observations'})
    for old, new in zip(before.observations, after.observations, strict=True):
        if old['label'] != 'history':
            assert new == old
        else:
            assert {k: v for k, v in new.items() if k != 'raw'} == {k: v for k, v in old.items() if k != 'raw'}


@pytest.mark.parametrize('broken', [False, True])
def test_schedule_check_rejects_bad_fixture_before_creating_a_trading_owner(fixture_market, monkeypatch, broken):
    f = fixture_market
    if broken:
        monkeypatch.setattr(worker, 'activity_reader', lambda at, policy: targeted_reader(at, policy, 'CALL', None))
    slots = f.proof.module('paper-soak-host').activity_slots('duration')
    if broken:
        with pytest.raises(ValueError, match='ACTIVITY_FIXTURE_SCHEDULE_INELIGIBLE'):
            asyncio.run(worker.check_activity_market(f.root, f.settings, f.policy, f.schema, slots))
    else:
        result = asyncio.run(worker.check_activity_market(f.root, f.settings, f.policy, f.schema, slots))
        assert result['status'] == 'ELIGIBLE_SYNTHETIC_SCHEDULE'
        assert len(result['samples']) == 12
    saved = json.loads((f.root / 'activity-input-check.json').read_text())
    assert saved['status'] == ('FAILED' if broken else 'ELIGIBLE_SYNTHETIC_SCHEDULE')
    assert not (f.root / 'owner').exists()
    if broken:
        assert saved['samples'][-1]['slot'] == 12
        assert saved['samples'][-1]['plan_issues'] == ['NO_CONFIRMED_SETUP']


@pytest.mark.parametrize('offset', [-1, 0, 1, 61, 901])
def test_stock_candidates_reject_entry_cutoff_without_invalid_proposal(fixture_market, offset):
    from app.mixed.sources import candidates
    f = fixture_market
    calendar = XNYSCalendar()
    window = calendar.current_window(worker.BASE)
    cutoff = window.closes_at - timedelta(minutes=f.settings.execution.entry_cutoff_minutes)
    at = cutoff + timedelta(seconds=offset - 1)
    feed = ContinuousFeed(f.root / 'cutoff-feed', f.policy, f.schema, create=True)
    try:
        outcome = asyncio.run(feed.tick(now=at, source_settings=f.settings, window=window,
                                         reader=worker.activity_reader(at, f.policy)))
        assert outcome['status'] == 'DELIVERED'
        packet = read_packet(feed.directory / 'feed.json')
        histories = {h.symbol: h for h in packet.frame.histories}
        for item in packet.frame.stocks:
            found, rejected, _ = candidates(item, histories[item.quote.instrument.symbol], f.settings.setup,
                f.settings.stock_policy, f.settings.execution, calendar, now=packet.recorded_at,
                swing_unavailable=True)
            if offset < 0:
                assert found and all(c.proposal.valid_until == cutoff for c in found)
            else:
                assert not found
                if offset == 0:
                    # A read begun one second before this bar boundary finishes
                    # with the previous completed bar exactly at its age limit.
                    assert 'COMPLETED_BARS_STALE' in rejected['DEGEN']
                else:
                    assert rejected['ORB_CONTINUATION'] == ('STOCK_SOURCE_ENTRY_WINDOW_CLOSED',)
    finally:
        feed.close()


def prepare_market(f):
    """Close every setup handle before the first measured owner starts."""
    key = f.root / 'synthetic-key'
    key.write_text('offline-never-transmitted')
    key.chmod(0o600)
    owner = f.root / 'owner'
    now = [worker.BASE]

    def clock():
        now[0] += timedelta(microseconds=1)
        return now[0]

    history_inputs = getattr(f, 'history_inputs', 0)
    if history_inputs:
        now[0] -= timedelta(minutes=5, seconds=history_inputs * f.policy.poll_seconds)
    initialize(owner, f.settings, clock=clock)
    if history_inputs:
        from continuous_lifecycle import seed_history
        history_feed = ContinuousFeed(f.root / 'collector', f.policy, f.schema, create=True)
        try:
            with existing_runtime(owner, clock=clock) as (initial, _):
                f.history_seed = asyncio.run(seed_history(initial, history_feed, f.settings,
                    f.policy, now, right='CALL', inputs=history_inputs, snapshots=4 * history_inputs))
        finally:
            history_feed.close()
        now[0] = worker.BASE
    if getattr(f, 'publication_padding_mib', 0):
        # Optional disposable capacity fixture, before the stopped migration.
        # Never recreate the detached timing table inside a protected v4 writer.
        with existing_runtime(owner, clock=clock) as (initial, _):
            f.publication_padding_rows = worker.seed_capacity(
                initial.c.engine.journal, f.publication_padding_mib)
    for migration in (telemetry_store, packet_history, incremental_restore):
        migration.migrate_stopped(owner / 'options.db', now=clock())
    return now[0]


def test_native_same_owner_completes_all_six_hourly_round_trips(fixture_market, monkeypatch):
    f = fixture_market
    slots = f.proof.module('paper-soak-host').activity_slots('duration')
    owner = f.root / 'owner'
    history_inputs = getattr(f, 'history_inputs', 0)
    now = [f.prepared_at if hasattr(f, 'prepared_at') else prepare_market(f)]
    anchor, measuring = [time.monotonic()], [False]
    def clock():
        if measuring[0]:
            return now[0] + timedelta(seconds=time.monotonic() - anchor[0])
        now[0] += timedelta(microseconds=1)
        return now[0]
    def advance(at):
        # Jump only between fixture deliveries. Selection, payment, reservation
        # and native acceptance must consume their real original lease budget.
        now[0], anchor[0], measuring[0] = at, time.monotonic(), True
    target, entered, requested = [None], [], []

    async def model(request, _secret, *, broad):
        slot = int((request.packet.as_of - worker.BASE).total_seconds()) // 300
        requested.append(slot)
        if slot not in slots:
            plan = entry_judgment.hold(request.packet)
        else:
            assert slot not in entered
            entered.append(slot)
            item = request.packet.opportunities[0]
            stop, anchor = item.candidate.proposal.underlying_invalidation, item.underlying.ask
            target[0] = {'symbol': item.underlying.symbol, 'price': str(anchor + 2 * (anchor - stop))}
            plan = plan_class(request.packet.policy)(
                decision_id=request.packet.decision_id, packet_hash=fingerprint(request.packet),
                action='ENTER', stock=False, scope=False, candidate_id=item.candidate.candidate_id,
                condition='NOW', underlying_invalidation=stop, underlying_target=Decimal(target[0]['price']),
                horizon_seconds=600, evidence_ids=item.evidence_ids,
                thesis='Synthetic scheduled lifecycle', uncertainty='Offline test response')
        return entry_judgment.result_for(request, plan=plan, count=100, usage=UsageEvidence(
            request_id=f'synthetic-{len(requested)}', model=f.settings.execution.cost_policy.model,
            input_tokens=100, output_tokens=20))

    async def forbidden(*args, **kwargs):
        raise AssertionError('External model transport forbidden')
    monkeypatch.setattr('app.options.entry_judgment.run_entry_process', forbidden)
    monkeypatch.setattr('app.options.position_judgment.run_position_process', forbidden)
    feed = ContinuousFeed(f.root / 'collector', f.policy, f.schema, create=not history_inputs)
    try:
        with existing_runtime(owner, clock=clock) as (runtime, _):
            monkeypatch.setattr(runtime.c, '_model_run', model)
            enable(runtime)
            async def deliver(cycle=False):
                at = clock()
                held = runtime.c.engine.venue.snapshot(at).positions
                result = await feed.tick(now=at, source_settings=f.settings,
                    window=XNYSCalendar().current_window(at) if cycle else None,
                    reader=worker.activity_reader(at, f.policy, target[0] if held else None))
                assert result['status'] == 'DELIVERED', result
                advance(max(clock(), at + timedelta(seconds=1)))
                observer = getattr(f, 'step_observer', None)
                if observer is None:
                    await step(runtime)
                else:
                    # Drain both tasks before another synthetic clock jump or owner
                    # close, including on failure. Each entry retains elapsed time.
                    async def measured_step():
                        record = {'cycle': cycle, 'started_monotonic': time.monotonic()}
                        try:
                            await step(runtime)
                        finally:
                            record['finished_monotonic'] = time.monotonic()
                            f.native_steps.append(record)
                    outcomes = await asyncio.gather(measured_step(), observer(clock),
                                                    return_exceptions=True)
                    for outcome in outcomes:
                        if isinstance(outcome, BaseException):
                            raise outcome
            for slot in range(72):
                advance(worker.BASE + timedelta(seconds=slot * 300 + 1))
                asyncio.run(deliver(cycle=True))
                if slot in slots:
                    for _ in range(3):
                        advance(clock() + timedelta(seconds=10))
                        asyncio.run(deliver())
                    snap = runtime.c.engine.venue.snapshot(clock())
                    assert not snap.positions, slot
                    assert runtime.c.engine.venue.submit_count == 2 * len(entered), slot
            assert entered == list(slots)
            cutoff = XNYSCalendar().current_window(worker.BASE).closes_at - timedelta(
                minutes=f.settings.execution.entry_cutoff_minutes)
            model_slots = [s for s in range(72) if worker.BASE + timedelta(seconds=s * 300 + 1) < cutoff]
            assert requested == model_slots  # Native cutoff suppresses late model spending.
            snap = runtime.c.engine.venue.snapshot(clock())
            with runtime.c.engine.journal.read(verify_restore=True) as db:
                execution = worker.reports.fill_evidence(db, worker.BASE.isoformat(), clock().isoformat())[2]
                assert execution['completed_round_trips'] == 6 and execution['entry_fills'] == execution['exit_fills'] == 6
                assert worker.decision_coverage(db, worker.BASE, worker.NOMINAL_SECONDS)['target_met']
                assert db.execute("SELECT COUNT(*) FROM execution_portfolio_orders WHERE status!='FILLED'").fetchone()[0] == 0
                assert db.execute('SELECT COUNT(*) FROM execution_model_calls').fetchone()[0] == len(model_slots)
                decisions = [json.loads(r[0]) for r in db.execute('SELECT result_json FROM execution_option_opportunities')]
                assert all(d.get('reason') not in ('DEGEN_CYCLE_FAILED', 'ENTRY_HEALTH_BLOCKED') for d in decisions)
                assert all(d['reason'] == 'NO_ADMITTED_CONTRACT' for d in decisions[len(model_slots):])
                assert runtime.c.engine._control(db)['halted'] == 0
            assert snap.settled_cash > 0
        with existing_runtime(owner, clock=clock) as (restored, _):
            after = restored.c.engine.venue.snapshot(clock())
            assert after.cash == snap.cash and after.settled_cash == snap.settled_cash and not after.positions
    finally:
        feed.close()


def test_completed_duration_requires_full_elapsed_workload():
    assert worker.completed_duration(335, 335.1) == 'NOT_RUN'
    assert worker.completed_duration(worker.NOMINAL_SECONDS, worker.NOMINAL_SECONDS + .1) == 'OBSERVED'
    with pytest.raises(ValueError, match='ACTIVITY_MEASURED_DURATION_INCOMPLETE'):
        worker.completed_duration(worker.NOMINAL_SECONDS, 3901.36)
