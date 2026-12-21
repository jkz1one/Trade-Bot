"""Offline verifier boundaries with real SQLite, monitor events and simulated Docker."""

import copy
import importlib.util
import json
import sqlite3
import sys
from contextlib import closing
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('cost_audit', ROOT / 'scripts/paper-cost-audit.py')
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def charges(count=66):
    return tuple(SimpleNamespace(cost_id=f'c{i:02}', kind='ENTRY_MODEL', amount=Decimal('0.001'),
                                 evidence_hash='a' * 64) for i in range(count))


@pytest.mark.parametrize('defect', [None, 'empty', 'excess', 'duplicate', 'missing', 'key', 'amount', 'null', 'kind'])
def test_native_charge_reconciliation(defect):
    data = charges()
    rows = [(d.cost_id, '0.001') for d in data]
    if defect == 'empty':
        rows.clear()
    elif defect == 'excess':
        rows.append(('extra', '0.001'))
    elif defect == 'duplicate':
        rows[1] = rows[0]
    elif defect == 'missing':
        data = data[:-1]
    elif defect == 'key':
        data[15].cost_id = 'unrelated'
    elif defect == 'amount':
        data[14].amount = Decimal('0.002')
    elif defect == 'null':
        rows[4] = (rows[4][0], None)
        data[4].amount = None
    elif defect == 'kind':
        data[1].kind = 'DATA'
    with closing(sqlite3.connect(':memory:')) as db:
        db.row_factory = sqlite3.Row
        db.execute('CREATE TABLE execution_model_calls(source_key TEXT,cost TEXT,started_at TEXT DEFAULT "now")')
        db.executemany('INSERT INTO execution_model_calls(source_key,cost) VALUES (?,?)', reversed(rows))
        db.execute('PRAGMA query_only=ON')
        if not defect:
            assert audit.reconcile(db, None, lambda *_: data, 66) == data
        else:
            with pytest.raises(ValueError, match='COST_AUDIT'):
                audit.reconcile(db, None, lambda *_: data, 66)


@pytest.mark.parametrize('defect', [None, 'late', 'absent', 'twice', 'changed', 'other', 'raised'])
def test_one_actual_report_consumes_the_entire_cold_result(monkeypatch, defect):
    cold = charges()
    next_read = copy.deepcopy(cold)
    if defect == 'changed':
        next_read[-1].evidence_hash = 'b' * 64
    ticks = iter([3, 5.01 if defect == 'late' else 3.6])
    monkeypatch.setattr(audit, 'time', SimpleNamespace(monotonic=lambda: next(ticks)))

    def records():
        return next_read

    def report():
        if defect != 'other':
            records()
        if defect == 'raised':
            raise ValueError('original failure')

    metrics = {}

    def run():
        with audit.measure(report.__code__, records.__code__, cold, metrics):
            records()
            if defect != 'absent':
                report()
            if defect == 'twice':
                report()

    if defect:
        with pytest.raises(ValueError, match='original failure' if defect == 'raised' else 'COST_AUDIT'):
            run()
    else:
        run()
        assert metrics['report_seconds'] == pytest.approx(.6)
    assert sys.monitoring.get_tool(3) is None


@pytest.mark.parametrize('defect', [None, 'deadline', 'receipt', 'identity'])
def test_two_reads_share_only_exact_native_cost_proofs(tmp_path, monkeypatch, defect):
    """Real SQL and paid_costs module. Stub request validation and outer proof dependencies."""
    from datetime import UTC, datetime, timedelta

    root = tmp_path / 'run'
    (root / 'owner').mkdir(parents=True)
    path = root / 'owner/options.db'
    now = datetime(2026, 10, 28, 14, tzinfo=UTC)
    with closing(sqlite3.connect(path)) as db:
        db.executescript("""
            CREATE TABLE execution_control(id,config_json);
            INSERT INTO execution_control VALUES(1,'{"policy":{}}');
            CREATE TABLE execution_option_strategy(id,policy_json);
            INSERT INTO execution_option_strategy VALUES(1,'{}');
            CREATE TABLE execution_option_opportunities(cycle_key,result_json,inputs_json,started_at,fingerprint);
            CREATE TABLE execution_model_calls(source_key,started_at,cost);
            CREATE TABLE execution_portfolio_orders(client_id,source_key,approval_json,intent_json);
        """)
        for n in range(66):
            db.execute("INSERT INTO execution_option_opportunities VALUES(?, '{}','{}',?,'fp')",
                       (str(n), now.isoformat()))
            db.execute("INSERT INTO execution_model_calls VALUES(?,?,'0.001')", (str(n), now.isoformat()))
        db.commit()

    def installed(name, **fields):
        monkeypatch.setitem(sys.modules, 'app.' + name, SimpleNamespace(**fields))

    validated = []

    def validate(key, data, *args, **kwargs):
        validated.append(key)
        if data:
            raise ValueError('CHANGED_REQUEST')
        packet = SimpleNamespace(as_of=now, valid_until=now + timedelta(seconds=5))
        return SimpleNamespace(packet=packet), None, None

    installed('mixed.models', CostRecord=SimpleNamespace)
    installed('mixed.entry', _validate_entry_sources=validate)
    installed('options.engine', fingerprint=lambda value: 'a' * 64, exact=lambda fn: fn)
    installed('mixed.observer', MAX_ROWS=2000)
    policy = SimpleNamespace(mixed_owner=SimpleNamespace(reasoning='mixed-paid-entry-v1', portfolio=True))
    installed('options.lifecycle', OptionExecutionPolicy=SimpleNamespace(model_validate=lambda _: policy))
    native = importlib.util.spec_from_file_location('app.mixed.paid_costs', ROOT / 'app/mixed/paid_costs.py')
    paid = importlib.util.module_from_spec(native)
    monkeypatch.setitem(sys.modules, native.name, paid)
    native.loader.exec_module(paid)

    def connect(source, *, deadline=None):
        db = sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)
        db.row_factory = sqlite3.Row
        return db

    def check_deadline(deadline):
        if defect == 'deadline':
            raise TimeoutError('expired')

    installed('execution', checkpoint=SimpleNamespace(_db=connect, _check_time=check_deadline))
    identities = iter([1, 2 if defect == 'identity' else 1])

    class Observer:
        def report(self):
            with closing(connect(path)) as db:
                assert len(paid.records(db, policy)) == 66

    installed('options.observer', OptionObserver=Observer, READ_SECONDS=2, MAX_DATABASE_BYTES=2**26,
              journal_identity=lambda *a, **kw: next(identities))

    def verify(output, manifest, *, expected_pin, expected_window):
        assert output == root and expected_pin == 'pin' and expected_window == {'start': 's', 'end': 'e'}
        assert len(validated) == 66
        if defect == 'receipt':
            with closing(sqlite3.connect(path)) as db:
                db.execute("""UPDATE execution_option_opportunities SET result_json='{"changed":1}'
                              WHERE cycle_key='9'""")
                db.commit()
        Observer().report()
        return {'status': 'TERMINAL_TIMING_VERIFIED'}

    proof = {'fixture_imports': lambda: None, 'contract': lambda *args: None, 'verify': verify}
    manifest = tmp_path / 'manifest.json'
    manifest.write_text(json.dumps({'profile': 'duration', 'activity_profile': 'same-owner-targets-v2'}))
    monkeypatch.setattr(audit, 'MANIFEST', manifest)
    monkeypatch.setattr(audit, 'OUTPUT', root)
    monkeypatch.setattr(audit, 'runpy', SimpleNamespace(run_path=lambda _: proof))
    if defect:
        message = {'deadline': 'expired', 'identity': 'SOURCE_CHANGED', 'receipt': 'CHANGED_REQUEST'}[defect]
        with pytest.raises((TimeoutError, ValueError), match=message):
            audit.verify('pin', 's', 'e', {})
    else:
        value = audit.verify('pin', 's', 'e', {})
        assert value['cost_audit']['status'] == 'MATCHED' and value['cost_audit']['calls'] == 66
        assert value['status'] == 'TERMINAL_TIMING_VERIFIED' and len(validated) == 66
