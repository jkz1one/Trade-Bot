"""Error-path ownership: a failed diagnostic must drain the isolated controller."""

import asyncio
from types import SimpleNamespace

import continuous_lifecycle as workload
import pytest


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
