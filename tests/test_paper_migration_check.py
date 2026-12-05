"""The migration rehearsal can change only its disposable owner copy."""

import fcntl
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from soak_worker import BASE, seed_capacity
from test_paper_soak_promotion import initialized as initialized  # noqa: PLC0414 -- shared fixture

from app.execution.telemetry_store import migrate_stopped
from app.options.runtime_cli import existing_runtime

spec = importlib.util.spec_from_file_location('migration_check', Path(__file__).resolve().parents[1] /
                                            'scripts/paper-migration-check.py')
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


def test_standalone_child_at_container_path_with_readonly_source(initialized, tmp_path):
    """Execute the real child CLI at /probe.py, not an import from the checkout."""
    if not shutil.which('bwrap') or not shutil.which('unshare'):
        pytest.skip('Requires Linux mount/user/network namespaces and bubblewrap')
    root, _ = initialized
    source = root / 'owner'
    original = probe.identity(source)
    output = tmp_path / 'container-output'
    output.mkdir(mode=0o700)
    # unshare creates the isolated network without configuring loopback; bwrap
    # inherits only that namespace. This is a path/mount regression, not Docker
    # or resource qualification. No source-path or migration logic is mocked.
    args = ['unshare', '-Urn', '--', 'bwrap', '--unshare-all', '--share-net',
            '--die-with-parent', '--clearenv', '--tmpfs', '/']
    for directory in ('/usr', '/lib', '/lib64', '/opt', '/workspace'):
        if Path(directory).exists():
            args += ['--ro-bind', directory, directory]
    args += ['--dev', '/dev', '--proc', '/proc', '--tmpfs', '/tmp']
    for directory in dict.fromkeys((sys.prefix, sys.base_prefix)):
        args += ['--ro-bind', directory, directory]
    args += ['--ro-bind', probe.__file__, '/probe.py', '--ro-bind', str(source), '/source',
             '--bind', str(output), '/evidence', '--remount-ro', '/', '--chdir', '/', '--',
             sys.executable, '-I', '-W', 'error', '/probe.py', 'child',
             '--source', '/source', '--output', '/evidence/replay']
    child = subprocess.run(args, text=True, capture_output=True, timeout=45, check=False)
    assert child.returncode == 0, child.stderr
    result = json.loads(child.stdout)
    assert result['status'] == 'MIGRATION_REHEARSAL_PASSED'
    assert result['source_modified'] is False
    assert result['financial_history'] == 'UNCHANGED'
    assert result['publication']['status'] == 'PUBLISHED'
    assert json.loads((output / 'replay/result.json').read_text()) == result
    assert probe.identity(source) == original


@pytest.mark.parametrize('already_migrated', [False, True])
def test_actual_migration_and_publication_preserve_source_and_financial_rows(initialized, tmp_path, already_migrated):
    root, _ = initialized
    source = root / 'owner'
    with existing_runtime(source, clock=lambda: BASE) as (runtime, _):
        seed_capacity(runtime.c.engine.journal, 1)
    if already_migrated:
        migrate_stopped(source / 'options.db', now=BASE)
    before = probe.identity(source)
    result = probe.rehearse(source, tmp_path / 'rehearsal')
    assert result['status'] == 'MIGRATION_REHEARSAL_PASSED'
    assert result['source_modified'] is False and result['financial_history'] == 'UNCHANGED'
    assert result['migration']['status'] == ('ALREADY_MIGRATED' if already_migrated else 'MIGRATED')
    assert result['publication']['held_plays'] == result['publication']['fills'] == 0
    assert probe.identity(source) == before
    assert not result['credentials_opened'] and not result['provider_calls'] and not result['live_enabled']


def test_active_owner_lease_prevents_copy_or_migration(initialized, tmp_path):
    root, _ = initialized
    source = root / 'owner'
    before = probe.identity(source)
    output = tmp_path / 'busy'
    with (source / 'options.db.runtime.lock').open('rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(BlockingIOError):
            probe.rehearse(source, output)
    assert probe.identity(source) == before and not (output / 'owner').exists()
    assert json.loads((output / 'result.json').read_text())['status'] == 'FAILED'


def test_existing_or_source_output_is_never_overwritten(initialized):
    root, _ = initialized
    source = root / 'owner'
    before = probe.identity(source)
    for output in (source, root):
        with pytest.raises(ValueError, match='NEW_SEPARATE_ABSOLUTE_OUTPUT'):
            probe.rehearse(source, output)
    assert probe.identity(source) == before


def test_tampered_authority_stops_before_migration(initialized, tmp_path):
    root, _ = initialized
    source = root / 'owner'
    (source / 'options.db.authority.db').write_bytes(b'corrupt')
    output = tmp_path / 'invalid'
    with pytest.raises(ValueError, match='VERIFIED_SOURCE_AUTHORITY_REQUIRED'):
        probe.rehearse(source, output)
    assert not (output / 'owner').exists()


def test_probe_mounts_only_original_readonly_and_disposable_output(tmp_path):
    replay = probe.module('paper-publisher-replay')
    host = replay.launcher()
    receipt = {'version': 'paper-soak-host-v4', 'release': 'a' * 40, 'image_id': 'sha256:' + 'b' * 64,
               'resources': host.resources.limits(host.resources.PAPER)}
    args = replay.create_args(host, 'migration-test', receipt, tmp_path / 'source',
                              tmp_path / 'data', tmp_path / 'probe.py')
    assert args[args.index('--network') + 1] == 'none'
    assert args[args.index('--memory') + 1] == args[args.index('--memory-swap') + 1] == str(2 * 1024**3)
    assert args[args.index('--cpus') + 1] == '2'
    mounts = [args[i + 1] for i, x in enumerate(args) if x == '--mount']
    assert mounts == [f'type=bind,src={tmp_path}/data,dst=/evidence',
                      f'type=bind,src={tmp_path}/source,dst=/source,readonly',
                      f'type=bind,src={tmp_path}/probe.py,dst=/probe.py,readonly']
    assert '--read-only' in args and '--init' in args


@pytest.mark.parametrize('times_out', [False, True])
def test_host_missing_result_or_timeout_stops_only_its_probe_and_retains_failure(tmp_path, monkeypatch, times_out):
    host = probe.module('paper-soak-host')
    host.EVIDENCE = tmp_path
    host.LOCK = tmp_path / 'lock'
    evidence = tmp_path / 'prior'
    evidence.mkdir()
    receipt = {'version': 'paper-soak-host-v4', 'artifact_kind': host.artifact.KIND,
               'release': 'a' * 40, 'image_id': 'sha256:' + 'b' * 64,
               'resources': host.resources.limits(host.resources.PAPER)}
    (evidence / 'host.json').write_text(json.dumps(receipt))
    monkeypatch.setattr(host, 'status', lambda _: {'status': 'ENTRY_SERIES_PASSED'})
    for name in ('bound_manifest', 'inspect_image', 'idle'):
        monkeypatch.setattr(host, name, lambda *a: None)
    monkeypatch.setattr(host.resources, 'require_capacity', lambda *a: None)
    calls = []
    def command(args):
        calls.append(args)
        if args[:3] == ['docker', 'container', 'inspect']:
            return json.dumps([{'State': {'Status': 'exited', 'ExitCode': 1, 'OOMKilled': False},
                                'RestartCount': 0}])
        return 'c' * 64
    monkeypatch.setattr(host, 'command', command)
    modules = {'paper-soak-host': host, 'paper-publisher-replay': probe.module('paper-publisher-replay'),
               'connected-session-host': SimpleNamespace(STATE=tmp_path / 'state')}
    monkeypatch.setattr(probe, 'module', modules.__getitem__)
    monkeypatch.setattr(probe, 'identity', lambda *a: {})
    monkeypatch.setattr(probe.os, 'geteuid', lambda: 0)
    def run(*args, **kwargs):
        if times_out:
            raise subprocess.TimeoutExpired(args[0], kwargs['timeout'])
        kwargs['stdout'].write('Traceback retained in worker.log\nIndexError: 1\n')
        return subprocess.CompletedProcess(args[0], 1)
    monkeypatch.setattr(probe.subprocess, 'run', run)
    if times_out:
        with pytest.raises(subprocess.TimeoutExpired):
            probe.start(evidence, tmp_path)
    else:
        probe.start(evidence, tmp_path)
    assert calls[-1] == ['docker', 'stop', '--time', '5', 'c' * 64]
    saved, = tmp_path.glob('trade-bot-migration-check-*/check.json')
    report = json.loads(saved.read_text())
    if times_out:
        assert report['status'] == 'FAILED' and report['error_class'] == 'TimeoutExpired'
    else:
        assert report['status'] == 'MIGRATION_REHEARSAL_FAILED'
        assert report['reason'] == 'MIGRATION_RESULT_MISSING' and report['result'] == {}
        assert 'IndexError' in Path(report['worker_log']).read_text()
    assert Path(report['worker_log']) == saved.with_name('worker.log')
    assert report['scheduler_resumed'] is False
