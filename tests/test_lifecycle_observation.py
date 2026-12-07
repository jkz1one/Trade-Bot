"""Live reads use the published view; complete audit follows owner shutdown."""

import copy
import fcntl
import json
import os
import sqlite3
from contextlib import closing
from datetime import timedelta

import continuous_lifecycle as workload
import pytest
from test_paper_soak_promotion import initialized as initialized  # noqa: PLC0414


@pytest.fixture
def published(initialized):
    output, _ = initialized
    publisher = workload.DashboardPublisher(output / 'owner', output / 'dashboard', os.getuid(), os.getgid(),
                                           create=True, clock_source=lambda: workload.BASE)
    try:
        assert publisher.publish()['status'] == 'PUBLISHED'
    finally:
        publisher.close()
    return output


def test_live_observation_works_while_owner_is_exclusively_locked(published, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('FULL_SOURCE_REPORT_IN_LIVE_LOOP')
    monkeypatch.setattr(workload.reports, 'report', forbidden)
    monkeypatch.setattr(workload.reports, 'REPORT_COPY_SECONDS', .05)
    before = {p: p.read_bytes() for p in (published / 'owner').iterdir() if p.is_file()}
    with closing(sqlite3.connect(published / 'owner/options.db', timeout=0)) as owner:
        owner.execute('BEGIN EXCLUSIVE')
        try:
            with pytest.raises(TimeoutError, match='REPORT_SOURCE_COPY_DEADLINE'):
                workload.reports.connection(published / 'owner/options.db')
            result = workload.live_report(published, lambda: workload.BASE + timedelta(seconds=1))
        finally:
            owner.rollback()
    assert result['status'] == 'LIVE_REPORT_VERIFIED'
    assert result['report']['accounting'] == 'VERIFIED'
    assert result['receipt']['publication_age_seconds'] == 1
    assert all(path.read_bytes() == value for path, value in before.items())


@pytest.mark.parametrize('damage', ['stale', 'binding', 'missing', 'accounting', 'terminal'])
def test_live_observation_does_not_hide_missing_or_invalid_display(published, damage):
    at = workload.BASE
    if damage == 'stale':
        at += timedelta(seconds=31)
    elif damage == 'binding':
        path = published / 'dashboard/binding.json'
        value = json.loads(path.read_text()); value['source_journal'] = '/another/owner/options.db'
        path.write_text(json.dumps(value))
    elif damage == 'missing':
        (published / 'dashboard/options.db').unlink()
    else:
        with sqlite3.connect(published / 'dashboard/options.db') as db:
            if damage == 'terminal':
                db.execute("UPDATE execution_option_runtime SET status='STOPPED'")
                db.execute('UPDATE execution_control SET halted=1')
            else:
                db.execute("UPDATE execution_portfolio_control SET snapshot_json='{}'")
    with pytest.raises((ValueError, FileNotFoundError)):
        workload.live_report(published, lambda: at)


def good_report():
    return {'runtime_failures': [], 'publication_failures': [],
            'runtime_timing': {'storage': {'kind': 'DETACHED', 'archive': 'CONTENT_VERIFIED',
                'dropped': 0, 'write_failures': 0, 'writers_not_closed': 2}},
            'run_execution': {'status': 'RECORDED', 'entry_fills': 3, 'exit_fills': 3,
                              'completed_round_trips': 3, 'carry_in_exits': 0},
            'account_total_fills': 6}


def test_full_audit_refuses_running_owner_and_holds_lease_during_read(initialized, monkeypatch):
    output, _ = initialized
    lock = output / 'owner/options.db.runtime.lock'
    with lock.open('rb') as owner:
        fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
        def forbidden(*args, **kwargs):
            raise AssertionError('AUDIT_STARTED_WHILE_OWNER_ACTIVE')
        monkeypatch.setattr(workload.reports, 'report', forbidden)
        with pytest.raises(ValueError, match='TERMINAL_REPORT_REQUIRES_STOPPED_OWNER'):
            workload.terminal_audit(output, workload.BASE.isoformat())
    def read(*args, **kwargs):
        with lock.open('rb') as entrant, pytest.raises(BlockingIOError):
            fcntl.flock(entrant, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return good_report()
    monkeypatch.setattr(workload.reports, 'report', read)
    result = workload.terminal_audit(output, workload.BASE.isoformat())
    assert result['status'] == 'TERMINAL_AUDIT_PASSED'
    assert json.loads((output / 'terminal-report.json').read_text()) == good_report()
    with lock.open('rb') as entrant:
        fcntl.flock(entrant, fcntl.LOCK_EX | fcntl.LOCK_NB)


@pytest.mark.parametrize('damage', ['runtime', 'publisher', 'missing_storage', 'archive', 'dropped',
                                  'write_failure', 'writers', 'round_trips', 'fills', 'timeout'])
def test_full_audit_still_rejects_all_original_failure_boundaries(initialized, monkeypatch, damage):
    output, _ = initialized
    value = copy.deepcopy(good_report())
    storage = value['runtime_timing']['storage']
    if damage == 'runtime': value['runtime_failures'] = [{'error_class': 'TimeoutError'}]
    elif damage == 'publisher': value['publication_failures'] = [{'error_class': 'TimeoutError'}]
    elif damage == 'missing_storage': value['runtime_timing'].pop('storage')
    elif damage == 'archive': storage['archive'] = 'UNVERIFIED'
    elif damage == 'dropped': storage['dropped'] = 1
    elif damage == 'write_failure': storage['write_failures'] = 1
    elif damage == 'writers': storage['writers_not_closed'] = 3
    elif damage == 'round_trips': value['run_execution']['completed_round_trips'] = 2
    elif damage == 'fills': value['account_total_fills'] = 5
    def read(*args, **kwargs):
        if damage == 'timeout': raise TimeoutError('REPORT_SOURCE_COPY_DEADLINE')
        return value
    monkeypatch.setattr(workload.reports, 'report', read)
    with pytest.raises(TimeoutError if damage == 'timeout' else AssertionError):
        workload.terminal_audit(output, workload.BASE.isoformat())
