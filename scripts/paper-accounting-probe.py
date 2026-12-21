"""Observe the mounted R3 activity proof inside its offline image. Never issue a receipt."""

import json
import os
import re
import runpy
import sys
import time
from contextlib import contextmanager
from pathlib import Path

PROOF = Path('/opt/trade-bot/scripts/paper-soak-proof.py')
OUTPUT = Path('/evidence/run')


def describe(exc):
    from app.execution.failure import failure_details

    info = failure_details(exc)
    info['frames'] = info['frames'][-3:]
    if str(exc) == 'Database identity/deadline changed':
        info['condition'] = 'IDENTITY_OR_DEADLINE'
    elif type(exc) is ValueError and str(exc) in re.findall(
            r"raise ValueError\('([A-Z0-9_]+)'\)", PROOF.read_text()):
        info['condition'] = str(exc)
    if exc.__cause__ is not None:
        cause = failure_details(exc.__cause__)
        info['cause_class'] = cause['error_class']
        info['cause_location'] = cause['frames'][-1:]
    return info


@contextmanager
def observe(code, row, replay):
    monitor = sys.monitoring
    events = monitor.events
    tool = 3
    start = []
    watched = [code] if replay is None else [code, replay]
    replay_start = None
    in_report = False

    def entering(current, _offset):
        nonlocal replay_start, in_report
        if current is replay:
            if in_report:
                replay_start = time.monotonic()
                row.setdefault('first_replay_at_seconds', round(replay_start - start[-1][0], 6))
                row['replay_calls'] = row.get('replay_calls', 0) + 1
            return
        in_report = True
        start.append((time.monotonic(), time.thread_time()))
        row['calls'] = len(start)

    def returning(current, _offset, value):
        nonlocal in_report
        if current is replay:
            if in_report:
                elapsed = time.monotonic() - replay_start
                row['replay_seconds'] = round(row.get('replay_seconds', 0) + elapsed, 6)
                row['replays_completed'] = row.get('replays_completed', 0) + 1
            return
        in_report = False
        wall, cpu = start[-1]
        row.update(seconds=round(time.monotonic() - wall, 6),
                   cpu_seconds=round(time.thread_time() - cpu, 6))
        status = value.get('status')
        positions, fills = value.get('positions'), value.get('fill_count')
        row.update(status=status if status in ('OK', 'UNAVAILABLE', 'EMPTY') else 'OTHER',
                   verified=value.get('accounting') == 'VERIFIED',
                   positions=len(positions) if isinstance(positions, list) else None,
                   fills=fills if type(fills) is int else None)

    def handled(current, _offset, exc):
        if current is code:
            row['handled'] = describe(exc)

    callbacks = {events.PY_START: entering, events.PY_RETURN: returning, events.EXCEPTION_HANDLED: handled}
    monitor.use_tool_id(tool, 'stopped-accounting')
    try:
        for event, callback in callbacks.items():
            monitor.register_callback(tool, event, callback)
        for target in watched:
            monitor.set_local_events(tool, target, events.PY_START | events.PY_RETURN)
        monitor.set_events(tool, events.EXCEPTION_HANDLED)
        yield
    finally:
        monitor.set_events(tool, 0)
        for target in watched:
            monitor.set_local_events(tool, target, 0)
        for event in callbacks:
            monitor.register_callback(tool, event, None)
        monitor.free_tool_id(tool)


def measure(activity, code, path, row, replay):
    identity = path.stat()
    try:
        with observe(code, row, replay):
            return activity()
    except Exception as exc:
        row['failure'] = describe(exc)
    finally:
        row['same_file'] = os.path.samestat(identity, path.stat())


def experiment(activity, code, path, replay=None):
    row = {}
    value = measure(activity, code, path, row, replay)
    result = {'first': row}
    if value is not None:
        result['activity'] = value
    else:
        error = row.get('handled', {})
        if (row.get('failure', {}).get('condition') == 'ACTIVITY_FLAT_ACCOUNTING_REQUIRED'
                and row.get('status') == 'UNAVAILABLE' and row.get('seconds', 0) >= 2
                and row['same_file'] and (error.get('sqlite_errorname') == 'SQLITE_INTERRUPT'
                                          or error.get('condition') == 'IDENTITY_OR_DEADLINE')):
            control = result['warm_diagnostic_only'] = {}
            control['activity_completed'] = measure(activity, code, path, control, replay) is not None
    return result


def main(start, end):
    proof = runpy.run_path(str(PROOF))
    proof['fixture_imports']()
    manifest = json.loads(Path('/qualification.json').read_text())
    proof['contract'](OUTPUT, manifest)
    from app.options.observer import OptionObserver, READ_SECONDS
    from app.mixed.portfolio_store import _replay_order

    if READ_SECONDS != 2 or manifest['profile'] != 'duration':
        raise ValueError('R3_READ_CONTRACT_REQUIRED')

    def activity():
        return proof['activity_evidence'](OUTPUT, manifest, {'start': start, 'end': end})

    return experiment(activity, OptionObserver.report.__code__, OUTPUT / 'owner/options.db', _replay_order.__code__)


if __name__ == '__main__':
    print(json.dumps(main(*sys.argv[1:])))
