"""Finite-workload guards and raw fixture boundaries; no timing-performance claim."""

import asyncio
import importlib.util
from datetime import timedelta
from decimal import Decimal

import loaded_lifecycle as loaded
import pytest
from test_paper_soak_promotion import (
    initialized as initialized,  # noqa: PLC0414 -- shared pytest fixture
)
from test_robinhood_read_mapping import schemas as schemas  # noqa: PLC0414 -- shared pytest fixture

from app.execution.telemetry_store import migrate_stopped
from app.mixed.continuous_feed import ContinuousFeed
from app.options.runtime import read_packet
from app.options.runtime_cli import existing_runtime


@pytest.mark.parametrize('positions,unresolved,forward', [(1, 0, True), (0, 1, True), (0, 0, False)])
def test_clock_cannot_skip_held_pending_or_backwards_work(monkeypatch, positions, unresolved, forward):
    tick = [50.0]
    monkeypatch.setattr(loaded.time, 'monotonic', lambda: tick[0])
    clock = loaded.SegmentClock(loaded.BASE)
    tick[0] += 2.5
    assert clock() == loaded.BASE + timedelta(seconds=2.5)
    prior = clock()
    with pytest.raises(ValueError, match='FLAT_FORWARD_BOUNDARY'):
        clock.jump_flat(loaded.BASE + timedelta(minutes=5) if forward else loaded.BASE, positions, unresolved)
    assert clock() == prior


def test_clock_skip_retains_explicit_gap_and_uses_real_elapsed_afterward(monkeypatch):
    tick = [50.0]
    monkeypatch.setattr(loaded.time, 'monotonic', lambda: tick[0])
    clock = loaded.SegmentClock(loaded.BASE)
    tick[0] += 30
    result = clock.jump_flat(loaded.BASE + timedelta(minutes=5), {})
    assert result['from'] == (loaded.BASE + timedelta(seconds=30)).isoformat()
    tick[0] += 1.25
    assert clock() == loaded.BASE + timedelta(minutes=5, seconds=1.25)
    anchor = clock.checkpoint()
    tick[0] += 9
    restored = loaded.SegmentClock(loaded.datetime.fromisoformat(anchor['clock_origin']),
                                   started=anchor['clock_monotonic_origin'])
    assert restored() == clock() == loaded.BASE + timedelta(minutes=5, seconds=10.25)
    with pytest.raises(ValueError, match='MONOTONIC_CLOCK_REWOUND'):
        loaded.SegmentClock(loaded.BASE, started=tick[0] + 1)


def test_new_owner_padding_is_separate_and_real_financial_rows_stay_empty(initialized):
    output, _ = initialized
    with existing_runtime(output / 'owner', clock=lambda: loaded.BASE) as (runtime, _):
        before = loaded.financial_state(runtime.c.engine, loaded.BASE)
        count = loaded.seed_capacity(runtime.c.engine.journal, 1)
        after = loaded.financial_state(runtime.c.engine, loaded.BASE)
        assert before['counts'] == after['counts']
        assert after['counts']['execution_portfolio_orders'] == 0
        assert after['execution']['completed_round_trips'] == 0
        with pytest.raises(AssertionError, match='ONE_UNKNOWN_PORTFOLIO_ORDER_REQUIRED'):
            loaded.unknown_checkpoint(runtime.c.engine, loaded.BASE, {}, 'CALL', 'LOST_ACK')
    receipt = migrate_stopped(output / 'owner/options.db', now=loaded.BASE)
    assert receipt['archive_count'] == count and count > 0


@pytest.mark.parametrize('right', ['CALL', 'PUT'])
def test_synthetic_target_touch_preserves_original_source_clock_and_other_symbol(tmp_path, schemas, right):
    settings, policy = loaded.proof_module().fixture_settings(tmp_path)
    at = loaded.BASE
    target = {'symbol': 'SPY', 'price': '604' if right == 'CALL' else '596'}
    feed = ContinuousFeed(tmp_path / 'collector', policy, schemas, create=True)
    try:
        outcome = asyncio.run(feed.tick(now=at, source_settings=settings,
            reader=loaded.targeted_reader(at, policy, right, target)))
        assert outcome['status'] == 'DELIVERED'
        packet = read_packet(feed.directory / 'feed.json')
        for quote in packet.frame.quotes:
            assert quote.source_at == at and quote.received_at == at + timedelta(seconds=1)
            assert quote.bid == (Decimal('1.35') if quote.instrument.contract.underlying == 'SPY' else Decimal(1))
        underlying = next(u for u in packet.frame.underlyings if u.symbol == 'SPY')
        assert (underlying.bid if right == 'CALL' else underlying.ask) == Decimal(target['price'])
    finally:
        feed.close()
    # A restarted workload consumes the collector's saved schedule, not a new
    # in-memory "last poll" which would attempt an immediate forbidden read.
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(loaded, 'market_reader', lambda *a, **k: (_ for _ in ()).throw(AssertionError('no reread')))
        reopened = ContinuousFeed(tmp_path / 'collector', policy, schemas)
        try:
            delay = loaded.wait_seconds(reopened, at + timedelta(seconds=2))
            assert delay == policy.poll_seconds - 2
            assert asyncio.run(reopened.tick(now=at + timedelta(seconds=2))) == {'status': 'RATE_LIMITED'}
        finally:
            reopened.close()


@pytest.mark.parametrize('right,fault', [('STOCK', 'LOST_ACK'), ('CALL', 'TIMEOUT'), ('PUT', 'NONE')])
def test_runner_refuses_unbounded_fault_or_instrument_before_creating_output(tmp_path, right, fault):
    spec = importlib.util.spec_from_file_location('lifecycle_cli', loaded.Path(__file__).resolve().parents[1] /
                                                   'scripts/paper-lifecycle-check.py')
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    output = tmp_path / 'new'
    with pytest.raises(ValueError, match='FIXED_LIFECYCLE_SCENARIO_REQUIRED'):
        cli.run(output, right=right, fault=fault)
    assert not output.exists()
