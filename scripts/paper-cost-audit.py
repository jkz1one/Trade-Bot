"""Cold native charge reconciliation inside a fresh, isolated duration verifier."""

import json
import runpy
import sqlite3
import sys
import time
from contextlib import closing, contextmanager
from decimal import Context, Decimal, localcontext
from pathlib import Path

OUTPUT = Path('/evidence/run')
MANIFEST = Path('/qualification.json')
PROOF = '/opt/trade-bot/scripts/paper-soak-proof.py'


def reconcile(db, policy, records, limit):
    calls = db.execute('SELECT source_key,cost FROM execution_model_calls ORDER BY started_at,source_key LIMIT ?',
                       (limit + 1,)).fetchall()
    if not 0 < len(calls) <= limit or len({key for key, _ in calls}) != len(calls):
        raise ValueError('COST_AUDIT_CALLS_REQUIRED')
    costs = records(db, policy)
    if len(costs) != len(calls):
        raise ValueError('COST_AUDIT_COUNT_MISMATCH')
    for (key, raw), cost in zip(calls, costs, strict=True):
        if (key != cost.cost_id or raw is None or cost.amount is None or cost.amount != Decimal(raw)
                or cost.kind not in ('ENTRY_MODEL', 'MANAGEMENT_MODEL')):
            raise ValueError('COST_AUDIT_CHARGE_MISMATCH')
    return costs


def audit(path, records, metrics):
    from app.execution import checkpoint
    from app.mixed.observer import MAX_ROWS
    from app.options.lifecycle import OptionExecutionPolicy
    from app.options.observer import MAX_DATABASE_BYTES, journal_identity

    start = time.monotonic()
    deadline = start + 15
    identity = journal_identity(path, native_journal=True)
    with closing(checkpoint._db(path, deadline=deadline)) as db, localcontext(Context(prec=192)):
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_DATABASE_BYTES)
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        config = json.loads(db.execute('SELECT config_json FROM execution_control WHERE id=1').fetchone()[0])
        policy = OptionExecutionPolicy.model_validate(config['policy'])
        costs = reconcile(db, policy, records, MAX_ROWS)
    if journal_identity(path, native_journal=True) != identity:
        raise ValueError('COST_AUDIT_SOURCE_CHANGED')
    metrics.update(calls=len(costs), audit_seconds=round(time.monotonic() - start, 6))
    checkpoint._check_time(deadline)
    return costs


@contextmanager
def measure(report, records, costs, metrics):
    """Compare the actual costs consumed by the original observer, without replacing it."""
    monitor = sys.monitoring
    events = monitor.events
    tool = 3
    started = None
    observed = []

    def start(_code, _offset):
        nonlocal started
        if started is not None:
            raise ValueError('COST_AUDIT_MULTIPLE_REPORTS')
        started = time.monotonic()

    def returned(code, _offset, value):
        if code is report:
            metrics['report_seconds'] = time.monotonic() - started
        elif started is not None and 'report_seconds' not in metrics:
            observed.append(value)

    monitor.use_tool_id(tool, 'stopped-native-costs')
    try:
        monitor.register_callback(tool, events.PY_START, start)
        monitor.register_callback(tool, events.PY_RETURN, returned)
        monitor.set_local_events(tool, report, events.PY_START | events.PY_RETURN)
        monitor.set_local_events(tool, records, events.PY_RETURN)
        yield
    finally:
        monitor.set_local_events(tool, report, 0)
        monitor.set_local_events(tool, records, 0)
        monitor.register_callback(tool, events.PY_START, None)
        monitor.register_callback(tool, events.PY_RETURN, None)
        monitor.free_tool_id(tool)
    if not 0 < metrics.get('report_seconds', 0) <= 2 or observed != [costs]:
        raise ValueError('COST_AUDIT_REPORT_MISMATCH')


def verify(pin, start, end, metrics):
    proof = runpy.run_path(PROOF)
    proof['fixture_imports']()
    manifest = json.loads(MANIFEST.read_text())
    proof['contract'](OUTPUT, manifest)
    from app.mixed.paid_costs import records
    from app.options.observer import OptionObserver, READ_SECONDS

    if READ_SECONDS != 2 or manifest['profile'] != 'duration' or not manifest.get('activity_profile'):
        raise ValueError('COST_AUDIT_DURATION_REQUIRED')
    costs = audit(OUTPUT / 'owner/options.db', records, metrics)
    with measure(OptionObserver.report.__code__, records.__code__, costs, metrics):
        result = proof['verify'](OUTPUT, manifest, expected_pin=pin, expected_window={'start': start, 'end': end})
    return result | {'cost_audit': dict(metrics, status='MATCHED')}


if __name__ == '__main__':
    measurements = {}
    try:
        verified = verify(*sys.argv[1:], measurements)
    except Exception:
        print('COST_AUDIT ' + json.dumps(measurements), flush=True)
        raise
    print(json.dumps(verified, sort_keys=True))
