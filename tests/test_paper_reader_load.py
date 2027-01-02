"""Decision rules for the exact R2 retained-only comparison."""

import importlib.util
import json
from pathlib import Path

import pytest

from app.mixed import dashboard_reader, dashboard_snapshot

spec = importlib.util.spec_from_file_location('reader_load', Path(__file__).resolve().parents[1]
                                             / 'scripts/paper-reader-load.py')
load = importlib.util.module_from_spec(spec)
spec.loader.exec_module(load)


@pytest.mark.parametrize('scenario', ['shared_only', 'single', 'clean', 'bad_response', 'accounting',
                                      'snapshot', 'active', 'split_error'])
def test_diagnosis_requires_consistent_accounting_and_shared_only_deadlines(tmp_path, monkeypatch, scenario):
    (tmp_path / 'binding.json').write_text('{}')
    monkeypatch.setattr(dashboard_reader, 'parse_binding', lambda _: {'destination': str(tmp_path)})
    expected = {'published_at': '2026-10-28T18:37:29.335888+00:00',
                'checkpoint': {'feed_sequence': 1663}, 'fills': 10, 'positions': 0}
    receipt = expected | {'stored_runtime': {'status': 'STOPPED', 'halted': True}}
    if scenario == 'active':
        receipt['stored_runtime'] = {'status': 'RUNNING', 'halted': False}
    if scenario == 'snapshot':
        receipt['checkpoint'] = {'feed_sequence': 1662}
    monkeypatch.setattr(dashboard_snapshot, 'published', lambda *a, **k: receipt)
    monkeypatch.setattr(dashboard_reader, 'create_app', lambda *a, **k: object())
    calls = []

    def sample(app, password, mode, duty, row):
        calls.append((mode, duty))
        if mode == 'split' and scenario == 'split_error':
            raise ValueError('Split error')
        if len(calls) == 3 and scenario == 'bad_response':
            return b'changed', 10, 0
        if mode == 'shared' and duty == 100 and (
            scenario == 'shared_only' or (scenario == 'single' and len(calls) == 6)
        ):
            row['result'] = 'STORED_READ_DEADLINE'
            return None
        row['result'] = 'VERIFIED'
        return b'same', 9 if scenario == 'accounting' else 10, 0

    monkeypatch.setattr(load, 'sample', sample)
    result = {}
    if scenario in ('shared_only', 'single', 'clean'):
        load.compare(tmp_path, result, expected)
        assert result['finding'] == ('SHARED_ONLY_DEADLINE_REPRODUCED'
                                     if scenario == 'shared_only' else 'INCONCLUSIVE')
        assert calls == load.ORDER and len(calls) == 10
        assert calls[0] == calls[-1] == ('idle', 0)
    else:
        with pytest.raises(ValueError):
            load.compare(tmp_path, result, expected)
        assert 'finding' not in result
        assert len(calls) == {'bad_response': 3, 'accounting': 1, 'snapshot': 0,
                              'active': 0, 'split_error': 3}[scenario]
    assert 'password' not in json.dumps(result)
