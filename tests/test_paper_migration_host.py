"""Host-side copy isolation and cleanup with no installed application imports."""

import importlib.util
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

spec = importlib.util.spec_from_file_location('migration_check', Path(__file__).resolve().parents[1] /
                                            'scripts/paper-migration-check.py')
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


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


@pytest.mark.parametrize('defect', ['missing', 'timeout', 'writable', 'network', 'restarted'])
def test_host_stops_only_its_probe_and_retains_failure(tmp_path, monkeypatch, defect):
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
            saved, = tmp_path.glob('trade-bot-migration-check-*/check.json')
            item = migration_item(host, json.loads(saved.read_text()), saved.parent)
            item['State'].update(Status='exited' if started else 'created', ExitCode=int(bool(started)))
            if defect == 'writable':
                item['Mounts'][1]['RW'] = True
            if defect == 'network':
                item['HostConfig']['NetworkMode'] = 'bridge'
            if defect == 'restarted':
                item['RestartCount'] = 1
            return json.dumps([item])
        return 'c' * 64
    monkeypatch.setattr(host, 'command', command)
    modules = {'paper-soak-host': host, 'paper-publisher-replay': probe.module('paper-publisher-replay'),
               'connected-session-host': SimpleNamespace(STATE=tmp_path / 'state')}
    monkeypatch.setattr(probe, 'module', modules.__getitem__)
    monkeypatch.setattr(probe, 'identity', lambda *a: {})
    monkeypatch.setattr(probe.os, 'geteuid', lambda: 0)
    started = []
    def run(*args, **kwargs):
        started.append(args[0])
        if defect == 'timeout':
            raise subprocess.TimeoutExpired(args[0], kwargs['timeout'])
        kwargs['stdout'].write('Traceback retained in worker.log\nIndexError: 1\n')
        return subprocess.CompletedProcess(args[0], 1)
    monkeypatch.setattr(probe.subprocess, 'run', run)
    if defect in ('writable', 'network', 'restarted'):
        with pytest.raises(ValueError, match='MIGRATION_WORKER_ISOLATION_MISMATCH'):
            probe.start(evidence, tmp_path)
        assert not started
    elif defect == 'timeout':
        with pytest.raises(subprocess.TimeoutExpired):
            probe.start(evidence, tmp_path)
    else:
        probe.start(evidence, tmp_path)
    assert calls[-1] == ['docker', 'stop', '--time', '5', 'c' * 64]
    saved, = tmp_path.glob('trade-bot-migration-check-*/check.json')
    report = json.loads(saved.read_text())
    if defect in ('writable', 'network', 'restarted'):
        assert report['status'] == 'FAILED' and report['error_class'] == 'ValueError'
    elif defect == 'timeout':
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
