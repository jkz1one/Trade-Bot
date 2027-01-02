"""Private verification process, authenticated read model, and failed-worker containment."""

import json
import os
import signal
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from datetime import timedelta

import pytest
from test_connected_runtime import digest
from test_dashboard_snapshot import owner, publisher
from test_degen_options import AT

from app.mixed import dashboard_snapshot
from app.mixed.dashboard_projection import PRIVATE_KEY, PUBLIC_KEY, PublishedObserver
from app.mixed.observer import MixedObserver


def report(directory, binding, at):
    return PublishedObserver(directory / 'options.db', binding['population_id'],
                             binding=binding, clock=lambda: at).report(limit=100)


def test_worker_is_reused_reaped_and_reader_does_not_replay_native_proofs(tmp_path, monkeypatch):
    monkeypatch.setenv('DASHBOARD_TEST_SECRET', 'must-not-reach-child')
    source, settings = owner(tmp_path, positions=True)
    before = digest(source)
    destination = tmp_path / 'dashboard'
    with closing(publisher(source, destination)) as p:
        first = p.publish()
        second = p.publish()
        process = p.worker.process
        assert first['verification_worker']['pid'] == second['verification_worker']['pid'] == process.pid
        assert process.pid != os.getpid() and process.poll() is None
        from pathlib import Path

        assert b'DASHBOARD_TEST_SECRET' not in Path(f'/proc/{process.pid}/environ').read_bytes()
        assert 0 < first['verification_worker_startup_seconds'] < 10
        for age in (0, 1, 12, 35):
            at = AT + timedelta(seconds=2 + age)
            expected = MixedObserver(source / 'options.db', settings.limits.population_id,
                                     clock=lambda at=at: at).report(limit=100)
            assert report(destination, p.binding, at) == expected

        def forbidden(*_args):
            raise AssertionError('Full native verification invoked')

        monkeypatch.setattr(MixedObserver, '_portfolio_verification', forbidden)
        assert report(destination, p.binding, AT + timedelta(seconds=3))['accounting'] == 'VERIFIED'
        with pytest.raises(AssertionError, match='Full native verification'):
            MixedObserver(source / 'options.db', settings.limits.population_id,
                          clock=lambda: AT + timedelta(seconds=3)).report()
    assert process.poll() is not None
    assert digest(source) == before


@pytest.mark.parametrize('damage', ['raw_row', 'projection', 'signature', 'receipt',
                                    'missing_proof', 'public_key', 'public_key_mode'])
def test_changed_published_content_never_uses_prepared_accounting(tmp_path, damage):
    source, _ = owner(tmp_path, positions=True)
    destination = tmp_path / 'dashboard'
    with closing(publisher(source, destination)) as p:
        p.publish()
        binding = p.binding
    at = AT + timedelta(seconds=3)
    assert report(destination, binding, at)['status'] == 'OK'
    if damage == 'public_key':
        (destination / PUBLIC_KEY).chmod(0o600)
        (destination / PUBLIC_KEY).write_bytes(b'x' * 32)
        (destination / PUBLIC_KEY).chmod(0o444)
    elif damage == 'public_key_mode':
        (destination / PUBLIC_KEY).chmod(0o666)
    else:
        with closing(sqlite3.connect(destination / 'options.db')) as db:
            if damage == 'raw_row':
                db.execute("UPDATE execution_events SET kind='CHANGED' WHERE sequence=(SELECT MAX(sequence) FROM execution_events)")
            elif damage == 'projection':
                value = json.loads(db.execute('SELECT payload FROM dashboard_projection').fetchone()[0])
                value['projection']['ledger']['cash'] = '9000000'
                db.execute('UPDATE dashboard_projection SET payload=?', (json.dumps(value),))
            elif damage == 'signature':
                db.execute('UPDATE dashboard_projection SET signature=?', (b'x' * 64,))
            elif damage == 'receipt':
                value = json.loads(db.execute('SELECT payload FROM dashboard_snapshot').fetchone()[0])
                value['published_at'] = at.isoformat()
                db.execute('UPDATE dashboard_snapshot SET payload=?', (json.dumps(value),))
            else:
                db.execute('DROP TABLE dashboard_projection')
            db.commit()
    assert report(destination, binding, at)['status'] == 'UNAVAILABLE'


def test_verified_display_cannot_silently_regenerate_lost_keys(tmp_path):
    source, _ = owner(tmp_path)
    destination = tmp_path / 'dashboard'
    with closing(publisher(source, destination)) as p:
        p.publish()
    (destination / PRIVATE_KEY).unlink()
    (destination / PUBLIC_KEY).unlink()
    with pytest.raises(ValueError, match='original publisher keys'):
        publisher(source, destination, create=False)


def test_unsigned_legacy_display_requires_native_republication_before_reader_use(tmp_path):
    source, _ = owner(tmp_path, positions=True)
    before = digest(source)
    destination = tmp_path / 'dashboard'
    with closing(publisher(source, destination)) as p:
        p.publish()
        binding = p.binding
    # Recreate the old disposable display format; the native owner stays intact.
    with closing(sqlite3.connect(destination / 'options.db')) as db:
        db.execute('DROP TABLE dashboard_projection')
        db.commit()
    for name in (PRIVATE_KEY, PUBLIC_KEY):
        (destination / name).unlink()
    assert report(destination, binding, AT + timedelta(seconds=3))['status'] == 'UNAVAILABLE'
    with closing(publisher(source, destination, create=False)) as p:
        assert p.publish()['held_plays'] == 2
    assert report(destination, binding, AT + timedelta(seconds=3))['accounting'] == 'VERIFIED'
    assert digest(source) == before


@pytest.mark.parametrize('fault', ['stopped', 'exited'])
def test_worker_failure_is_bounded_keeps_previous_display_and_pending_evidence(tmp_path, monkeypatch, fault):
    source, _ = owner(tmp_path, positions=True)
    destination = tmp_path / 'dashboard'
    before = digest(source)
    original_allowance = dashboard_snapshot.BACKUP_SECONDS
    with closing(publisher(source, destination)) as p:
        p.publish()
        previous = (destination / 'options.db').read_bytes()
        child = p.worker.process
        os.kill(child.pid, signal.SIGSTOP if fault == 'stopped' else signal.SIGKILL)
        if fault == 'exited':
            child.wait(timeout=2)
        # Fault containment only: shorten the job allowance to avoid a slow unit test.
        monkeypatch.setattr(dashboard_snapshot, 'BACKUP_SECONDS', .25)
        started = time.monotonic()
        with pytest.raises((TimeoutError, ValueError, BrokenPipeError)):
            p.publish()
        assert time.monotonic() - started < 2
        assert child.poll() is not None and p.worker.process is None and p.worker.failed
        assert p.worker.failure['status'] == 'FAILED'
        assert (destination / 'options.db').read_bytes() == previous
        assert (destination / '.pending.db').exists()
        assert report(destination, p.binding, AT + timedelta(seconds=3))['status'] == 'OK'
    assert digest(source) == before
    with pytest.raises(ValueError, match='Retained failed snapshot'):
        publisher(source, destination, create=False)
    pending = (destination / '.pending.db').read_bytes()
    monkeypatch.setattr(dashboard_snapshot, 'BACKUP_SECONDS', original_allowance)
    with closing(dashboard_snapshot.DashboardPublisher(source, destination, os.getuid(), os.getgid(),
            recover=True, clock_source=lambda: AT + timedelta(seconds=3))) as recovered:
        result = recovered.publish()
        assert result['held_plays'] == result['fills'] == 2
        assert recovered.worker.process.pid != child.pid
        assert (destination / result['retained_directory'] / '.pending.db').read_bytes() == pending
        assert report(destination, recovered.binding, AT + timedelta(seconds=3))['status'] == 'OK'
    assert digest(source) == before


@pytest.mark.parametrize('fault', ['hang', 'exit', 'malformed', 'oversized'])
def test_startup_failure_is_bounded_reaped_and_never_creates_a_display(tmp_path, monkeypatch, fault):
    from app.mixed import dashboard_worker

    real_popen = subprocess.Popen
    commands = {'hang': 'import time; time.sleep(10)', 'exit': 'raise SystemExit(2)',
                'malformed': 'print("[]", flush=True)',
                'oversized': 'print("x" * 8193, flush=True)'}
    processes = []

    def spawn(_command, **kwargs):
        process = real_popen([sys.executable, '-I', '-c', commands[fault]], **kwargs)
        processes.append(process)
        return process

    monkeypatch.setattr(dashboard_worker.subprocess, 'Popen', spawn)
    monkeypatch.setattr(dashboard_worker, 'STARTUP_SECONDS', .25)
    worker = dashboard_worker.DashboardWorker(tmp_path, {})
    started = time.monotonic()
    with pytest.raises((TimeoutError, ValueError)):
        worker.start()
    assert time.monotonic() - started < 2
    assert worker.failed and worker.process is None
    assert worker.failure['stage'] == 'WORKER_STARTUP'
    assert processes[0].poll() is not None
    assert not list(tmp_path.iterdir())
    with pytest.raises(ValueError, match='new explicit publisher'):
        worker.start()


@pytest.mark.parametrize('damage', ['missing', 'pid', 'nonfinite', 'negative_fills', 'held_plays'])
def test_malformed_success_receipt_cannot_leave_a_reusable_worker(tmp_path, monkeypatch, damage):
    from types import SimpleNamespace
    from app.mixed.dashboard_worker import DashboardWorker

    worker = DashboardWorker(tmp_path, {})
    worker.process = SimpleNamespace(pid=123)
    value = {'status': 'VERIFIED', 'pid': 123, 'seconds': .1, 'held_plays': 2, 'fills': 12}
    if damage == 'missing': del value['fills']
    elif damage == 'pid': value['pid'] = True
    elif damage == 'nonfinite': value['seconds'] = float('nan')
    elif damage == 'negative_fills': value['fills'] = -1
    elif damage == 'held_plays': value['held_plays'] = 3
    monkeypatch.setattr(worker, 'exchange', lambda *_: value)
    closed = []
    monkeypatch.setattr(worker, 'close', lambda: closed.append(True))
    with pytest.raises(ValueError, match='verification receipt changed'):
        worker.verify(tmp_path / '.pending.db', AT, time.monotonic() + 5)
    assert worker.failed and closed == [True]
    with pytest.raises(ValueError, match='explicit publisher recovery'):
        worker.verify(tmp_path / '.pending.db', AT, time.monotonic() + 5)


@pytest.mark.parametrize('damage', ['missing', 'pid', 'nonfinite', 'checkpoint', 'size', 'retries'])
def test_malformed_capture_receipt_poisons_worker_before_publication(tmp_path, monkeypatch, damage):
    from types import SimpleNamespace
    from app.mixed.dashboard_worker import DashboardWorker

    worker = DashboardWorker(tmp_path, {})
    worker.process = SimpleNamespace(pid=123)
    value = {'status': 'CAPTURED', 'pid': 123,
             'checkpoint': {'owner_revision': 1, 'runtime_generation': 1, 'feed_sequence': 1},
             'source_capture': {'phase': 'COMPLETE', 'attempts': 1, 'retries': 0,
                 'selected_bytes': 4096, 'selected_rows': 10, 'read_seconds': .1,
                 'materialize_seconds': .1}}
    if damage == 'missing': del value['checkpoint']
    elif damage == 'pid': value['pid'] = True
    elif damage == 'nonfinite': value['source_capture']['read_seconds'] = float('nan')
    elif damage == 'checkpoint': value['checkpoint']['feed_sequence'] = True
    elif damage == 'size': value['source_capture']['selected_bytes'] = 65 * 1024**2
    elif damage == 'retries': value['source_capture']['retries'] = 2
    monkeypatch.setattr(worker, 'exchange', lambda *_: value)
    closed = []
    monkeypatch.setattr(worker, 'close', lambda: closed.append(True))
    with pytest.raises(ValueError, match='capture receipt changed'):
        worker.capture(tmp_path / '.source-test/source.db', time.monotonic() + 5)
    assert worker.failed and closed == [True]


@pytest.mark.parametrize('path', ['outside.db', '.source-a/../source.db', '.source-a/.pending.db'])
def test_capture_worker_rejects_unbound_destination_before_reading_owner(tmp_path, path):
    from app.mixed.dashboard_worker import capture

    with pytest.raises(ValueError, match='Private source capture destination'):
        capture({'directory': str(tmp_path), 'path': str(tmp_path / path),
                 'binding': {'destination': str(tmp_path)}, 'deadline': time.monotonic() + 5}, {})
