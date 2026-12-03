"""Real backup/migration plus interruption checks; no deployed account is used."""

import fcntl
import importlib.util
import json
import multiprocessing
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from test_dashboard_snapshot import owner

from app.execution import telemetry_store

SPEC = importlib.util.spec_from_file_location('account_upgrade', Path(__file__).resolve().parents[1] /
                                            'scripts/paper-account-upgrade.py')
upgrade = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(upgrade)
probe = upgrade.rehearsal()


@pytest.fixture
def account(tmp_path):
    # Actual stock orders/fills/receipts and held positions, not invented rows.
    source, _ = owner(tmp_path, positions=True)
    rehearsed = probe.rehearse(source, tmp_path / 'rehearsal')
    assert rehearsed['publication']['held_plays'] == 2
    expected = {k: rehearsed[k] for k in ('source_identity', 'history', 'migration')}
    return source, expected


def test_upgrade_keeps_financial_history_and_verified_paired_backup(account, tmp_path):
    source, expected = account
    output = tmp_path / 'upgrade'
    result = upgrade.upgrade(source, output, expected)
    assert result['status'] == 'ACCOUNT_MIGRATED' and result['financial_history'] == 'UNCHANGED'
    assert result['automatic_restore'] is result['scheduler_resumed'] is result['live_enabled'] is False
    assert probe.contents(output / 'backup/options.db') == expected['history']
    assert probe.contents(source / 'options.db')['tables'] == expected['history']['tables']
    backup = json.loads((output / 'backup.json').read_text())
    assert backup['backup_identity'] == probe.identity(output / 'backup')
    assert json.loads((output / 'result.json').read_text()) == result
    assert all(p.stat().st_mode & 0o777 == 0o600 for p in (output / 'backup').iterdir())
    assert expected['history']['tables']['execution_portfolio_orders']['rows'] == 2
    assert (source / 'options.db.timings.db').exists()


@pytest.mark.parametrize('blocker', ['changed', 'lease', 'backup_fsync'])
def test_failed_backup_or_source_check_cannot_start_migration(account, tmp_path, monkeypatch, blocker):
    source, expected = account
    original = probe.identity(source)
    fd = None
    if blocker == 'changed':
        expected['source_identity']['options.db']['sha256'] = '0' * 64
    elif blocker == 'lease':
        fd = os.open(source / 'options.db.runtime.lock', os.O_RDONLY)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    else:
        real = upgrade.sync
        def sync(path, **kwargs):
            if path.parent.name == 'backup':
                raise OSError('simulated disk synchronization failure')
            real(path, **kwargs)
        monkeypatch.setattr(upgrade, 'sync', sync)
    output = tmp_path / 'upgrade'
    try:
        with pytest.raises((OSError, ValueError)):
            upgrade.upgrade(source, output, expected)
    finally:
        if fd is not None:
            os.close(fd)
    assert probe.identity(source) == original
    saved = json.loads((output / 'result.json').read_text())
    assert saved['status'] == 'MIGRATION_REVIEW_REQUIRED' and not saved['migration_started']
    assert not (source / 'options.db.timings.db').exists()


@pytest.mark.parametrize('committed', [False, True])
def test_abrupt_child_exit_retains_backup_and_never_automatically_rewinds(account, tmp_path, committed):
    source, expected = account
    output = tmp_path / 'interrupted'
    def child():
        real = telemetry_store.migrate_stopped
        def interrupt(*args, **kwargs):
            if committed:
                real(*args, **kwargs)
            os._exit(83)
        telemetry_store.migrate_stopped = interrupt
        upgrade.upgrade(source, output, expected)
    process = multiprocessing.get_context('fork').Process(target=child)
    process.start()
    process.join(20)
    try:
        assert not process.is_alive() and process.exitcode == 83
    finally:
        if process.is_alive():
            process.kill()
            process.join()
    assert probe.contents(output / 'backup/options.db') == expected['history']
    assert probe.contents(source / 'options.db')['tables'] == expected['history']['tables']
    saved = json.loads((output / 'result.json').read_text())
    assert saved['migration_started'] and saved['stage'] == 'MIGRATION_STARTED'
    assert (source / 'options.db.timings.db').exists() is committed
    before = probe.identity(source)
    with pytest.raises(ValueError, match='NEW_SEPARATE'):
        upgrade.upgrade(source, output, expected)
    assert probe.identity(source) == before


def test_actual_child_mount_paths_keep_original_and_backup_separate(account, tmp_path):
    if not shutil.which('bwrap') or not shutil.which('unshare'):
        pytest.skip('Requires Linux mount/user/network namespaces and bubblewrap')
    source, expected = account
    output = tmp_path / 'container-output'
    output.mkdir(mode=0o700)
    expected_path = tmp_path / 'expected.json'
    expected_path.write_text(json.dumps(expected))
    args = ['unshare', '-Urn', '--', 'bwrap', '--unshare-all', '--share-net', '--die-with-parent',
            '--clearenv', '--tmpfs', '/']
    for directory in ('/usr', '/lib', '/lib64', '/opt', '/workspace'):
        if Path(directory).exists():
            args += ['--ro-bind', directory, directory]
    args += ['--dev', '/dev', '--proc', '/proc', '--tmpfs', '/tmp']
    for directory in dict.fromkeys((sys.prefix, sys.base_prefix)):
        args += ['--ro-bind', directory, directory]
    args += ['--ro-bind', upgrade.__file__, '/paper-account-upgrade.py',
             '--ro-bind', probe.__file__, '/paper-migration-check.py',
             '--ro-bind', str(expected_path), '/expected.json',
             '--bind', str(source), '/owner', '--bind', str(output), '/evidence',
             '--remount-ro', '/', '--chdir', '/', '--', sys.executable, '-I', '-W', 'error',
             '/paper-account-upgrade.py', 'child', '--source', '/owner',
             '--output', '/evidence/upgrade', '--expected', '/expected.json']
    child = subprocess.run(args, text=True, capture_output=True, timeout=45, check=False)
    assert child.returncode == 0, child.stderr
    result = json.loads(child.stdout)
    assert result['status'] == 'ACCOUNT_MIGRATED'
    assert probe.contents(output / 'upgrade/backup/options.db') == expected['history']
    assert probe.contents(source / 'options.db')['tables'] == expected['history']['tables']
