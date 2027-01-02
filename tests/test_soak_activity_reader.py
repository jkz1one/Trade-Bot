"""HTTP and published report in a persistent, independently reaped process."""

import hashlib
import json
import os
import sqlite3
import time
from contextlib import closing
from types import SimpleNamespace

import pytest
from test_live_session_report import initialized as initialized, published as published

from soak_worker import ActivityReader, PASSWORD
from app.options.engine import fingerprint


def test_reader_uses_real_route_and_rejects_signature_damage_without_cached_success(published):
    dashboard = published / 'dashboard'
    binding = json.loads((dashboard / 'binding.json').read_text())
    (published / 'password').write_text(PASSWORD + '\n')
    (published / 'password').chmod(0o600)
    (published / 'report-copies').mkdir(mode=0o700)
    metrics = {}
    with closing(ActivityReader(dashboard, binding, metrics)) as reader:
        process = reader.process
        assert process.pid != os.getpid() == metrics['reader_process']['owner_pid']
        start = time.monotonic() - 1
        with closing(sqlite3.connect(published / 'owner/options.db')) as owner:
            owner.execute('BEGIN EXCLUSIVE')
            first = reader.inspect(start, metrics)
            second = reader.inspect(start, metrics)
            assert first['window_end'] < second['window_end']
            assert second['publication']['binding_sha256'] == fingerprint(binding)
            assert not second['live_enabled'] and not second['provider_calls']
        assert metrics['reader_process']['pairs'] == 2
        with closing(sqlite3.connect(dashboard / 'options.db')) as db, db:
            db.execute('UPDATE dashboard_projection SET signature=zeroblob(64)')
        with pytest.raises(ValueError, match='SOAK_DASHBOARD_UNAVAILABLE'):
            reader.inspect(start, metrics)
        assert metrics['dashboard_failure'] == {'http_status': 503, 'reason': 'STORED_EVIDENCE_UNAVAILABLE'}
        assert metrics['observer_failure']['frames'][-1]['file'] == 'app/mixed/dashboard_projection.py'
        assert metrics['reader_process']['pairs'] == 2
        assert not list((published / 'report-copies').iterdir())
    assert process.poll() is not None


@pytest.mark.parametrize('damage', ['pid', 'sequence', 'digest', 'status', 'stopped', 'binding', 'timeout'])
def test_stale_or_incomplete_reader_reply_cannot_qualify(tmp_path, damage):
    metrics = {'reader_process': {'pairs': 2, 'max_pair_seconds': 0.1}}
    binding = {'source': 'fixture'}
    reader = object.__new__(ActivityReader)
    reader.process = SimpleNamespace(pid=88, poll=lambda: None)
    reader.directory = tmp_path / 'dashboard'
    reader.binding = binding
    payload = json.dumps({'accounting': 'VERIFIED', 'report_source': 'PUBLISHED_DASHBOARD',
                          'publication': {'publication_state': 'STOPPED_RECORDS' if damage == 'stopped' else 'CURRENT',
                                          'binding_sha256': '' if damage == 'binding' else fingerprint(binding)}}).encode()
    (tmp_path / 'report-copies').mkdir()
    (tmp_path / 'report-copies/observation.json').write_bytes(payload)

    def exchange(raw, deadline):
        assert json.loads(raw) == {'sequence': 3, 'start': 123}
        if damage == 'timeout':
            raise TimeoutError()
        return {'pid': 89 if damage == 'pid' else 88, 'sequence': 2 if damage == 'sequence' else 3,
                'sha256': '' if damage == 'digest' else hashlib.sha256(payload).hexdigest(),
                'status': 'OTHER' if damage == 'status' else 'RECORDED'}

    reader.exchange = exchange
    with pytest.raises((ValueError, TimeoutError)):
        reader.inspect(123, metrics)
    assert metrics['reader_process']['pairs'] == 2
