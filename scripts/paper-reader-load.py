"""Bounded HTTP contention comparison. No trading owner, retries or qualification."""

import hashlib
import json
import multiprocessing
import os
import secrets
import signal
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

ORDER = [('idle', 0)]
for duty in (50, 100):
    ORDER.extend((mode, duty) for mode in ('shared', 'split', 'split', 'shared'))
ORDER.append(('idle', 0))


def compete(channel, duty):
    """Same CPU pulses and wall budget for both placements, no evidence access."""
    channel.send_bytes(b'ready')
    if not channel.poll(5) or channel.recv_bytes(4) != b'go':
        return
    start, cpu = time.monotonic(), time.thread_time()
    for pulse in range(24):
        busy = start + (pulse + duty / 100) / 10
        while time.monotonic() < busy:
            pass
        left = start + (pulse + 1) / 10 - time.monotonic()
        if left > 0:
            time.sleep(left)
    channel.send_bytes(json.dumps([start, time.monotonic(), time.thread_time() - cpu, os.getpid()]).encode())


@contextmanager
def competitor(mode, duty):
    if mode == 'idle':
        yield None
        return
    ctx = multiprocessing.get_context('spawn')
    worker = ctx.Process if mode == 'split' else threading.Thread
    parent, child = ctx.Pipe()
    with parent, child:
        job = worker(target=compete, args=(child, duty), daemon=True)
        job.start()
        try:
            if not parent.poll(4) or parent.recv_bytes(8) != b'ready':
                raise TimeoutError('Load did not start')
            yield parent
        finally:
            job.join(4)
            if mode == 'split':
                if job.is_alive():
                    job.kill()
                    job.join(1)
                if job.exitcode != 0:
                    raise RuntimeError('Load process failed')
                job.close()
            elif job.is_alive():
                raise TimeoutError('Load thread did not exit')


@contextmanager
def observation(channel, trace):
    """Measure only the observer on its actual HTTP worker thread."""
    from app.execution.failure import failure_details
    from app.options.observer import OptionObserver

    code = OptionObserver.report.__code__
    monitor = sys.monitoring
    events = monitor.events

    def start(_code, _offset):
        trace['start'] = time.monotonic()
        trace['cpu'] = time.thread_time()
        if channel is not None:
            channel.send_bytes(b'go')

    def finish(_code, _offset, _result):
        trace['end'] = time.monotonic()
        trace['cpu'] = time.thread_time() - trace['cpu']

    def handled(current, _offset, exc):
        if current is code:
            failure = failure_details(exc)
            trace['exception'] = failure['error_class']
            trace['location'] = failure['frames'][-1:] or []
            if str(exc) == 'Database identity/deadline changed':
                trace['cause'] = 'IDENTITY_OR_DEADLINE'
            else:
                trace['cause'] = failure.get('sqlite_errorname', 'OTHER')

    monitor.use_tool_id(3, 'offline-http-reader')
    callbacks = {events.PY_START: start, events.PY_RETURN: finish, events.EXCEPTION_HANDLED: handled}
    try:
        for event, callback in callbacks.items():
            monitor.register_callback(3, event, callback)
        monitor.set_local_events(3, code, events.PY_START | events.PY_RETURN)
        monitor.set_events(3, events.EXCEPTION_HANDLED)
        yield
    finally:
        monitor.set_events(3, 0)
        monitor.set_local_events(3, code, 0)
        for event in callbacks:
            monitor.register_callback(3, event, None)
        monitor.free_tool_id(3)


def sample(app, password, mode, duty, row):
    from fastapi.testclient import TestClient

    trace = {}
    with competitor(mode, duty) as channel, TestClient(app) as client:
        client.auth = ('trader', password)
        with observation(channel, trace):
            response = client.get('/api/mixed')
        start, end = trace['start'], trace['end']
        row.update(http=response.status_code, wall=round(end - start, 6), cpu=round(trace['cpu'], 6))
        if channel is not None:
            if not channel.poll(4):
                raise TimeoutError('Missing load sample')
            a, b, cpu, pid = json.loads(channel.recv_bytes(256))
            if (pid == os.getpid()) != (mode == 'shared'):
                raise ValueError('Load placement mismatch')
            overlap = min(end, b) - max(start, a)
            row.update(load_cpu=round(cpu, 6), overlap=round(overlap, 6))
            if overlap < .8 * min(end - start, b - a) or cpu < 2.4 * duty / 100 * .6:
                raise ValueError('Insufficient measured competition')
    body = response.json()
    if (response.status_code == 200 and body.get('status') == 'OK' and body.get('accounting') == 'VERIFIED'
            and body.get('live_enabled') is False and not trace.get('exception')):
        row['result'] = 'VERIFIED'
        return hashlib.sha256(response.content).digest(), body['fill_count'], len(body['positions'])
    row.update({k: trace[k] for k in ('cause', 'exception', 'location') if k in trace})
    if (mode == 'shared' and response.status_code == 503 and body.get('reason') == 'STORED_EVIDENCE_UNAVAILABLE'
            and end - start >= 2 and trace.get('cause') in ('SQLITE_INTERRUPT', 'IDENTITY_OR_DEADLINE')):
        row['result'] = 'STORED_READ_DEADLINE'
        return None
    raise ValueError('Unexpected HTTP outcome')


def compare(directory, result, expected):
    from app.mixed.dashboard_reader import create_app, parse_binding
    from app.mixed.dashboard_snapshot import published
    from app.options.observer import READ_SECONDS

    binding = parse_binding((directory / 'binding.json').read_text())
    if READ_SECONDS != 2 or binding['destination'] != str(directory):
        raise ValueError('Original display and observer budget required')
    receipt = published(directory, binding, include_runtime=True)
    if receipt['stored_runtime'] != {'status': 'STOPPED', 'halted': True}:
        raise ValueError('Stopped publication required')
    if any(receipt[k] != expected[k] for k in ('published_at', 'checkpoint')):
        raise ValueError('Retained generation changed')
    at = datetime.fromisoformat(receipt['published_at'])
    result.update(clock='TERMINAL_PUBLICATION_ONLY', published_at=at.isoformat(),
                  sequence=expected['checkpoint']['feed_sequence'], rows=[])
    with tempfile.TemporaryDirectory() as scratch:
        password = secrets.token_hex(24)
        key = Path(scratch) / 'fixture'
        key.write_text(password)
        key.chmod(0o600)
        app = create_app(directory, binding, str(key), clock_source=lambda: at, allow_degraded=True)
        baseline = None
        for mode, duty in ORDER:
            row = {'mode': mode, 'duty': duty}
            result['rows'].append(row)
            observed = sample(app, password, mode, duty, row)
            if baseline is None:
                if observed is None or observed[1:] != (expected['fills'], expected['positions']):
                    raise ValueError('Retained accounting changed')
                baseline = observed
                result.update(fills=baseline[1], positions=baseline[2])
            elif observed is not None and observed != baseline:
                raise ValueError('HTTP responses differ')
    matched = any(sum(r['result'] == 'STORED_READ_DEADLINE' and r['duty'] == d
                      for r in result['rows']) == 2 for d in (50, 100))
    result['finding'] = 'SHARED_ONLY_DEADLINE_REPRODUCED' if matched else 'INCONCLUSIVE'


def main(directory):
    signal.alarm(45)
    os.umask(0o077)
    result = {'scope': 'SYNTHETIC_CPU_COMPARISON_ONLY', 'qualified': False}
    try:
        available = sorted(os.sched_getaffinity(0))
        if len(available) < 2:
            raise ValueError('Original CPU affinity required')
        os.sched_setaffinity(0, available[:2])
        compare(directory, result, json.loads(sys.stdin.buffer.read(1024)))
    except Exception as error:
        from app.execution.failure import failure_details
        result.update(finding='STOPPED', guard_failure=failure_details(error))
    print(json.dumps(result, allow_nan=False))


if __name__ == '__main__':
    main(Path('/evidence/run/dashboard'))
