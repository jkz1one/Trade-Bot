"""Real pipe/process regressions; failure rescue also reaps every test child."""

import asyncio
import os
import signal
import sys

import pytest

from app.execution.process import _cleanup


async def discard(stream):
    while await stream.read(65536):
        pass


async def check_cleanup(child):
    task = asyncio.create_task(_cleanup(child))
    done, _ = await asyncio.wait({task}, timeout=2)
    completed = bool(done)
    stderr_drained = child.stderr.at_eof()
    if not completed:
        # Never abandon a hung regression: release its pipes and process group.
        try:
            os.killpg(child.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        await discard(child.stderr)
    elif not stderr_drained:
        await discard(child.stderr)
    await asyncio.wait_for(task, 2)
    assert child.returncode is not None
    with pytest.raises(ProcessLookupError):
        os.kill(child.pid, 0)
    assert completed, "cleanup stalled after its child was terminated"
    assert stderr_drained, "cleanup returned with an unread error-output pipe"


def test_cleanup_drains_full_stderr_pipe_before_waiting_for_exit():
    async def exercise():
        child = await asyncio.create_subprocess_exec(
            sys.executable, '-I', '-c',
            "import os; os.write(1,b'ready\\n'); os.write(2,b'x'*1048576)",
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE, start_new_session=True, limit=1024,
        )
        try:
            assert await child.stdout.readline() == b'ready\n'
            # Wait for actual pipe backpressure, not a machine-speed assumption.
            async with asyncio.timeout(2):
                while not child.stderr._paused:
                    await asyncio.sleep(0.001)
            await check_cleanup(child)
        finally:
            if child.returncode is None:
                os.killpg(child.pid, signal.SIGKILL)
                await asyncio.gather(discard(child.stdout), discard(child.stderr), child.wait())

    asyncio.run(exercise())


def test_cleanup_terminates_group_even_after_leader_exits():
    async def exercise():
        child = await asyncio.create_subprocess_exec(
            sys.executable, '-I', '-c',
            "import os,time; pid=os.fork(); "
            "os._exit(0) if pid else time.sleep(30)",
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE, start_new_session=True,
        )
        async with asyncio.timeout(2):
            while child.returncode is None:
                await asyncio.sleep(0.001)
        await check_cleanup(child)

    asyncio.run(exercise())


@pytest.mark.parametrize('reader_fails', [False, True])
def test_cleanup_preserves_one_diagnostic_reader_and_drains_after_its_failure(reader_fails):
    async def exercise():
        child = await asyncio.create_subprocess_exec(
            sys.executable, '-I', '-c',
            "import os,time; os.write(2,b'ready\\n'); time.sleep(30)",
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE, start_new_session=True,
        )
        ready = asyncio.Event()
        observed = []

        async def reader():
            observed.append(await child.stderr.readline())
            ready.set()
            if reader_fails:
                raise ValueError('PRIVATE_DIAGNOSTIC_TEXT')
            await discard(child.stderr)

        diagnostics = asyncio.create_task(reader())
        await asyncio.wait_for(ready.wait(), 2)
        await _cleanup(child, stderr_task=diagnostics)
        assert observed == [b'ready\n'] and diagnostics.done()
        assert child.returncode is not None and child.stderr.at_eof()
        if reader_fails:
            assert isinstance(diagnostics.exception(), ValueError)

    asyncio.run(exercise())
