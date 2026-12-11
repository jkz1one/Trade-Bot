"""The migration rehearsal can change only its disposable owner copy."""

import asyncio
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
from test_robinhood_read_mapping import schemas as schemas  # noqa: PLC0414

from app.execution.telemetry_store import migrate_stopped
from app.options.runtime_cli import existing_runtime

spec = importlib.util.spec_from_file_location('migration_check', Path(__file__).resolve().parents[1] /
                                            'scripts/paper-migration-check.py')
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


@pytest.mark.parametrize('storage_profile', [probe.LEGACY_STORAGE, probe.ROW_STORAGE])
def test_standalone_child_at_container_path_with_readonly_source(initialized, tmp_path, storage_profile):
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
             '--source', '/source', '--output', '/evidence/replay', '--storage-profile', storage_profile]
    child = subprocess.run(args, text=True, capture_output=True, timeout=45, check=False)
    assert child.returncode == 0, child.stderr
    result = json.loads(child.stdout)
    assert result['status'] == 'MIGRATION_REHEARSAL_PASSED'
    assert result['source_modified'] is False
    assert result['financial_history'] == 'UNCHANGED'
    assert result['publication']['status'] == 'PUBLISHED'
    assert json.loads((output / 'replay/result.json').read_text()) == result
    assert probe.identity(source) == original
    args[args.index('child')] = 'verify-copy'
    args[args.index('--bind')] = '--ro-bind'
    audit = subprocess.run(args, text=True, capture_output=True, timeout=45, check=False)
    assert audit.returncode == 0, audit.stderr
    assert json.loads(audit.stdout)['status'] == 'MIGRATION_COPY_VERIFIED'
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


@pytest.mark.parametrize('prior_stages', [0, 1, 2, 3])
def test_row_rehearsal_keeps_native_history_and_audits_readonly_copy(initialized, schemas, tmp_path, prior_stages):
    import continuous_lifecycle as workload

    from app.execution import incremental_restore, packet_history, telemetry_store
    from app.mixed.continuous_feed import ContinuousFeed

    output, _ = initialized
    settings, policy = workload.proof_module().fixture_settings(output)
    times = [workload.BASE]
    feed = ContinuousFeed(output / 'collector', policy, schemas, create=True)
    try:
        with existing_runtime(output / 'owner', clock=lambda: times[0]) as (runtime, _):
            asyncio.run(workload.seed_history(runtime, feed, settings, policy, times,
                                              right='CALL', inputs=3, snapshots=12))
    finally:
        feed.close()
    source = output / 'owner'
    for migration in (telemetry_store, packet_history, incremental_restore)[:prior_stages]:
        migration.migrate_stopped(source / 'options.db', now=times[0])
    before = probe.identity(source)
    result = probe.rehearse(source, tmp_path / 'row', storage_profile=probe.ROW_STORAGE)
    assert result['status'] == 'MIGRATION_REHEARSAL_PASSED'
    assert result['storage']['authority_schema'] == incremental_restore.AUTHORITY_SCHEMA
    assert result['idempotence'] == 'VERIFIED_UNCHANGED_FILES'
    assert result['history']['tables'][packet_history.TABLES[0]]['rows'] == 3
    assert [r['status'] for r in result['migrations'].values()] == (
        ['ALREADY_MIGRATED'] * prior_stages + ['MIGRATED'] * (3 - prior_stages))
    after = probe.contents(tmp_path / 'row/owner/options.db')
    assert after['tables'] == result['history']['tables']
    assert after['restore_binding']['generation'] == result['history']['restore_binding']['generation'] + 3 - prior_stages
    assert probe.verify_copy(source, tmp_path / 'row', storage_profile=probe.ROW_STORAGE)['status'] == 'MIGRATION_COPY_VERIFIED'
    assert probe.identity(source) == before


@pytest.mark.parametrize('change', ['source', 'copy', 'profile', 'stage'])
def test_native_copy_audit_rejects_changed_evidence(initialized, tmp_path, change):
    output, _ = initialized
    source = output / 'owner'
    target = tmp_path / 'row'
    result = probe.rehearse(source, target, storage_profile=probe.ROW_STORAGE)
    if change == 'source':
        (source / 'runtime.json').write_text('{}')
    elif change == 'copy':
        (target / 'owner/runtime.json').write_text('{}')
    elif change == 'profile':
        result['storage']['row_checkpoint'] = None
    else:
        result['migrations']['packets']['status'] = 'ALREADY_MIGRATED'
    (target / 'result.json').write_text(json.dumps(result))
    with pytest.raises(ValueError):
        probe.verify_copy(source, target, storage_profile=probe.ROW_STORAGE)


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


def migration_item(host, record, evidence, *, verification=False):
    contract = record['resource_contract']
    return {
        'Id': record['container_id'], 'Name': '/' + record['name'], 'Image': record['image_id'],
        'State': {'Running': False, 'Status': 'exited', 'ExitCode': 0, 'OOMKilled': False}, 'RestartCount': 0,
        'Config': {'Image': record['image_id'], 'Entrypoint': ['python'], 'User': '0:0',
                   'Cmd': ['-I', '-W', 'error', '/probe.py', 'verify-copy' if verification else 'child',
                           '--source', '/source', '--output', '/evidence/replay',
                           '--storage-profile', record['storage_profile']],
                   'Labels': {host.LABEL: 'true', 'trade-bot.offline-soak.release': record['release']}},
        'HostConfig': {'NetworkMode': 'none', 'ReadonlyRootfs': True,
                       'NanoCpus': contract['cpus'] * 1000000000, 'Memory': contract['memory_bytes'],
                       'MemorySwap': contract['memory_swap_bytes'], 'PidsLimit': contract['pids_limit'],
                       'RestartPolicy': {'Name': 'no'}, 'Init': True, 'Privileged': False,
                       'CapAdd': [], 'CapDrop': ['ALL'], 'SecurityOpt': ['no-new-privileges:true'],
                       'Tmpfs': {'/tmp': 'rw,nosuid,nodev,noexec,size=268435456'}},
        'Mounts': [{'Type': 'bind', 'RW': not verification, 'Source': str(evidence / 'data'), 'Destination': '/evidence'},
                   {'Type': 'bind', 'RW': False, 'Source': record['source'], 'Destination': '/source'},
                   {'Type': 'bind', 'RW': False, 'Source': str(evidence / 'probe.py'), 'Destination': '/probe.py'}]}


@pytest.mark.parametrize('change', [None, 'image', 'network', 'write_source', 'write_copy', 'command', 'label'])
def test_exact_verifier_mount_and_image_contract(tmp_path, change):
    host = probe.module('paper-soak-host')
    record = {'container_id': 'c' * 64, 'name': 'migration-test', 'image_id': 'sha256:' + 'd' * 64,
              'release': 'a' * 40, 'source': '/state/owner', 'storage_profile': probe.ROW_STORAGE,
              'resource_contract': host.resources.limits(host.resources.PAPER)}
    item = migration_item(host, record, tmp_path, verification=True)
    if change == 'image':
        item['Image'] = 'sha256:' + 'f' * 64
    elif change == 'network':
        item['HostConfig']['NetworkMode'] = 'bridge'
    elif change == 'write_source':
        item['Mounts'][1]['RW'] = True
    elif change == 'write_copy':
        item['Mounts'][0]['RW'] = True
    elif change == 'command':
        item['Config']['Cmd'][4] = 'child'
    elif change == 'label':
        item['Config']['Labels'].pop(host.LABEL)
    assert probe.isolation_matches(item, record, tmp_path, verification=True) is (change is None)


@pytest.mark.parametrize('audit_passed', [False, True])
def test_host_verifies_same_image_copy_without_rerunning_migration(initialized, tmp_path, monkeypatch, audit_passed):
    import hashlib

    source_root, _ = initialized
    source = source_root / 'owner'
    host = probe.module('paper-soak-host')
    evidence = tmp_path / 'host-rehearsal'
    (evidence / 'data').mkdir(parents=True)
    result = probe.rehearse(source, evidence / 'data/replay', storage_profile=probe.ROW_STORAGE)
    script = evidence / 'probe.py'
    script.write_bytes(Path(probe.__file__).read_bytes())
    series_path = tmp_path / 'series'
    series_path.mkdir()
    image = 'sha256:' + 'b' * 64
    series = {'version': 'paper-soak-host-v4', 'artifact_kind': host.artifact.KIND,
              'release': 'a' * 40, 'image_id': image, 'profile': 'entry-repeat',
              'resources': host.resources.limits(host.resources.PAPER)}
    (series_path / 'host.json').write_text(json.dumps(series))
    record = {'version': 'paper-migration-check-host-v1', 'status': 'MIGRATION_REHEARSAL_PASSED',
              'name': evidence.name, 'evidence_directory': str(evidence), 'source': str(source),
              'source_qualification': str(series_path), 'source_mount': 'READ_ONLY',
              'storage_profile': probe.ROW_STORAGE, 'image_id': image, 'release': series['release'],
              'container_id': 'c' * 64, 'resource_contract': series['resources'],
              'probe_sha256': hashlib.sha256(script.read_bytes()).hexdigest(), 'result': result,
              'restart_count': 0, 'live_enabled': False, 'scheduler_resumed': False}
    original = migration_item(host, record, evidence)
    record['worker'] = original['State']
    (evidence / 'check.json').write_text(json.dumps(record))
    for name in ('bound_manifest', 'inspect_image'):
        monkeypatch.setattr(host, name, lambda *args: None)
    monkeypatch.setattr(host, 'status', lambda *args: {'status': 'ENTRY_SERIES_PASSED'})
    modules = {'paper-soak-host': host, 'paper-publisher-replay': probe.module('paper-publisher-replay'),
               'connected-session-host': SimpleNamespace(STATE=source_root)}
    monkeypatch.setattr(probe, 'module', modules.__getitem__)
    calls, verifier = [], {}
    def command(args):
        calls.append(args)
        if args[:2] == ['docker', 'create']:
            assert '--storage-profile' in args and 'verify-copy' in args and 'child' not in args
            assert f'type=bind,src={evidence}/data,dst=/evidence,readonly' in args
            verifier.update(record, name=args[args.index('--name') + 1], container_id='d' * 64)
            return 'd' * 64
        if args[:3] == ['docker', 'container', 'inspect']:
            return json.dumps([original if args[-1] == 'c' * 64 else migration_item(host, verifier, evidence, verification=True)])
        return ''
    monkeypatch.setattr(host, 'command', command)
    def run(args, **kwargs):
        # Real native verifier is separately tested; this simulates Docker transport.
        value = probe.verify_copy(source, evidence / 'data/replay', storage_profile=probe.ROW_STORAGE)
        if not audit_passed:
            value['status'] = 'FAILED'
        kwargs['stdout'].write(json.dumps(value))
        return subprocess.CompletedProcess(args, 0)
    monkeypatch.setattr(probe.subprocess, 'run', run)
    before = probe.identity(source)
    with pytest.raises(ValueError, match='NATIVE_MIGRATION_COPY_PROOF_REQUIRED'):
        probe.verify(evidence, image_id=image, series_evidence=series_path)
    assert not any(args[:2] == ['docker', 'create'] for args in calls)
    if audit_passed:
        assert probe.seal(evidence, image_id=image, series_evidence=series_path) == record
        assert calls[-1] == ['docker', 'stop', '--time', '5', 'd' * 64]
        created = sum(args[:2] == ['docker', 'create'] for args in calls)
        assert probe.verify(evidence, image_id=image, series_evidence=series_path) == record
        assert sum(args[:2] == ['docker', 'create'] for args in calls) == created == 1
        saved = (evidence / 'verification.json').read_text()
        proof = json.loads(saved)
        proof['pins']['result_sha256'] = 'f' * 64
        (evidence / 'verification.json').write_text(json.dumps(proof))
        with pytest.raises(ValueError, match='MIGRATION_VERIFICATION_CHANGED'):
            probe.verify(evidence, image_id=image, series_evidence=series_path)
        (evidence / 'verification.json').write_text(saved)
        log, = evidence.glob('*-verify-*.log')
        log.write_text('{}')
        with pytest.raises(ValueError, match='MIGRATION_VERIFICATION_CHANGED'):
            probe.verify(evidence, image_id=image, series_evidence=series_path)
        assert sum(args[:2] == ['docker', 'create'] for args in calls) == 1
    else:
        with pytest.raises(ValueError, match='MIGRATION_COPY_VERIFICATION_REQUIRED'):
            probe.seal(evidence, image_id=image, series_evidence=series_path)
        assert calls[-1] == ['docker', 'stop', '--time', '5', 'd' * 64]
    assert probe.identity(source) == before
