"""Error-path ownership: a failed diagnostic must drain the isolated controller."""

import asyncio
import json
from types import SimpleNamespace

import continuous_lifecycle as workload
import pytest
from test_paper_soak_promotion import initialized as initialized  # noqa: PLC0414
from test_robinhood_read_mapping import schemas as schemas  # noqa: PLC0414

from app.mixed.continuous_feed import ContinuousFeed
from app.options.runtime_cli import existing_runtime


def test_history_preparation_retains_enrolled_preopen_bar_mapping(tmp_path, schemas):
    from datetime import timedelta
    settings, policy = workload.proof_module().fixture_settings(tmp_path)
    at = workload.BASE - timedelta(minutes=5, seconds=workload.HISTORY_INPUTS * policy.poll_seconds)
    feed = ContinuousFeed(tmp_path / 'collector', policy, schemas, create=True)
    feed.cycle_needed = lambda _now: False
    try:
        outcome = asyncio.run(feed.tick(now=at, source_settings=settings,
                                        reader=workload.history_reader(at, policy, 'CALL')))
        assert outcome['status'] == 'DELIVERED'
        assert feed.swing_snapshot(at.date()) is not None
    finally:
        feed.close()


def test_native_history_preserves_restore_lineage_money_and_collector_sequence(initialized, schemas):
    from datetime import timedelta

    from test_observed_profile_lifecycle import market_reader
    output, _ = initialized
    settings, policy = workload.proof_module().fixture_settings(output)
    times = [workload.BASE]
    feed = ContinuousFeed(output / 'collector', policy, schemas, create=True)
    try:
        with existing_runtime(output / 'owner', clock=lambda: times[0]) as (runtime, _):
            before = workload.financial_state(runtime.c.engine, times[0])
            with runtime.c.engine.journal.read() as db:
                snapshots_before = db.execute('SELECT COUNT(*) FROM execution_snapshots').fetchone()[0]
            seed = asyncio.run(workload.seed_history(runtime, feed, settings, policy, times,
                                                      right='PUT', inputs=3, snapshots=10))
            after = workload.financial_state(runtime.c.engine, times[0])
        assert seed['counts']['execution_snapshots'] == snapshots_before + 10
        assert seed['counts']['execution_mixed_runtime_inputs'] == 3
        assert seed['counts']['execution_option_scope_runtime_inputs'] == 3
        assert seed['collector_attempts'] == 3
        import json
        progress = json.loads((output / 'history-progress.json').read_text())
        assert progress['status'] == 'PREPARED' and progress['history_committed'] is True
        assert progress['completed_inputs'] == 3 and progress['completed_snapshots'] == 10
        workload.same_account(before, after, ('cash', 'settled_cash', 'positions', 'submit_count', 'model_costs'))
    finally:
        feed.close()
    # Reopen both real stores, verifying the restore digest and monotonic feed.
    with existing_runtime(output / 'owner', clock=lambda: times[0]) as (runtime, _), runtime.c.engine.journal.read(verify_restore=True) as db:
        assert db.execute('SELECT feed_sequence FROM execution_option_runtime').fetchone()[0] == 3
    feed = ContinuousFeed(output / 'collector', policy, schemas)
    try:
        at = times[0] + timedelta(seconds=policy.poll_seconds)
        result = asyncio.run(feed.tick(now=at, source_settings=settings,
                                        reader=market_reader(at, policy, right='PUT')))
        assert result['status'] == 'DELIVERED' and result['sequence'] == 4
    finally:
        feed.close()


@pytest.mark.parametrize('shutdown_error', [False, True])
def test_failed_observation_drains_before_fixture_isolation_is_restored(shutdown_error):
    isolated = SimpleNamespace(value=False)
    result = {}

    async def check():
        stop, ready = asyncio.Event(), asyncio.Event()

        async def controller():
            ready.set()
            await stop.wait()
            assert isolated.value is True
            if shutdown_error:
                raise RuntimeError('shutdown failed')
            return {'status': 'STOPPED'}

        with pytest.raises(ValueError, match='observation failed'), pytest.MonkeyPatch.context() as patch:
            patch.setattr(isolated, 'value', True)
            async with workload.supervised_controller(controller(), stop, result) as task:
                await ready.wait()
                raise ValueError('observation failed')
        assert task.done() and not task.cancelled()
        assert isolated.value is False and stop.is_set()

    asyncio.run(check())
    if shutdown_error:
        assert result['shutdown_error'] == 'RuntimeError'
    else:
        assert result['shutdown'] == {'status': 'STOPPED'}


def test_controller_failure_is_retrieved_and_not_reported_as_clean_shutdown():
    async def check():
        stop, ready = asyncio.Event(), asyncio.Event()

        async def controller():
            ready.set()
            raise RuntimeError('controller failed')

        result = {}
        with pytest.raises(RuntimeError, match='controller failed'):
            async with workload.supervised_controller(controller(), stop, result):
                await ready.wait()
        assert result == {'shutdown_error': 'RuntimeError'}

    asyncio.run(check())


def test_component_failure_survives_controller_shutdown_without_private_text():
    from app.execution.process import FixtureProcessTimeout
    from app.mixed.connected_runtime import ComponentFailure, supervise
    result = {}

    async def check():
        async def fail(stop):
            raise FixtureProcessTimeout('PRIVATE_PROVIDER_CONTENT')

        async def wait(stop):
            await stop.wait()

        stop = asyncio.Event()
        with pytest.raises(ComponentFailure):
            async with workload.supervised_controller(supervise(fail, wait, stop), stop, result) as task:
                await task

    asyncio.run(check())
    assert result['shutdown_component_failures'][0]['component'] == 'RUNTIME'
    assert result['shutdown_component_failures'][0]['error_class'] == 'FixtureProcessTimeout'
    assert 'PRIVATE_PROVIDER_CONTENT' not in json.dumps(result)


def test_entry_failure_stops_observation_without_waiting_for_phase_deadline(tmp_path):
    async def check():
        stop = asyncio.Event()
        task = asyncio.create_task(stop.wait())
        try:
            with pytest.raises(AssertionError, match='CONTROLLER_ENTRY_FAILED'):
                await workload.observe_controller(task, {}, tmp_path, 'trade', lambda: workload.BASE,
                                                  [SimpleNamespace(entry_fault='ENTRY_THREAD_FAILED')], None)
        finally:
            stop.set()
            await task

    asyncio.run(check())
