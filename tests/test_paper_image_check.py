"""Production import smoke, retained-image identity and split helper binding."""
import copy
import json
import shutil
import subprocess
import venv
from types import SimpleNamespace

import pytest

from test_paper_runtime_artifact import ROOT, module

check = module('paper-image-check')
artifact = module('paper-artifact')


def copy_inputs(destination):
    destination.mkdir()
    for name in artifact.BUILD_INPUTS:
        source = ROOT / name
        if source.is_dir():
            shutil.copytree(source, destination / name, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        else:
            shutil.copyfile(source, destination / name)
    return destination


def test_original_runtime_need_not_contain_new_image_helper(tmp_path):
    root = copy_inputs(tmp_path / 'original')
    original = check.fixed_inputs(root)
    (root / 'scripts/paper-image-check.py').unlink()
    assert check.fixed_inputs(root) == original
    (root / 'app/__init__.py').write_text('changed')
    assert check.fixed_inputs(root) != original


@pytest.mark.parametrize('runtime,pin', [('a' * 39, 'sha256:' + 'b' * 64),
                                      ('a' * 40, None), ('a' * 40, 'mutable-tag')])
def test_runtime_override_requires_paired_immutable_image(monkeypatch, runtime, pin):
    monkeypatch.setenv(artifact.RUNTIME_ENV, runtime)
    monkeypatch.delenv(artifact.PIN_ENV, raising=False)
    if pin is not None:
        monkeypatch.setenv(artifact.PIN_ENV, pin)
    with pytest.raises(ValueError, match='PAIRED_RUNTIME'):
        artifact.runtime_release('c' * 40)


def test_explicit_runtime_override_keeps_helper_release_separate(monkeypatch):
    monkeypatch.setenv(artifact.RUNTIME_ENV, 'a' * 40)
    monkeypatch.setenv(artifact.PIN_ENV, 'sha256:' + 'b' * 64)
    assert artifact.runtime_release('c' * 40) == 'a' * 40
    monkeypatch.delenv(artifact.RUNTIME_ENV)
    assert artifact.runtime_release('c' * 40) == 'c' * 40


@pytest.fixture
def retained(tmp_path, monkeypatch):
    helper = copy_inputs(tmp_path / 'source')
    output = tmp_path / 'evidence'
    output.mkdir()
    shutil.copytree(helper, output / 'helper')
    source = tmp_path / 'series'
    source.mkdir()
    qualification = {'release': 'a' * 40, 'image_id': 'sha256:' + 'b' * 64,
                     'application_manifest_sha256': 'c' * 64, 'artifact_inputs_sha256': 'd' * 64}
    (source / 'host.json').write_text(json.dumps(qualification))
    binding = check.helper_binding(helper, 'e' * 40)
    contract = {**qualification, 'helper_release': 'e' * 40, 'helper_binding': binding}
    (output / 'contract.json').write_text(json.dumps(contract))
    resources = {'profile': 'paper-2cpu-2g-v1', 'cpus': 2, 'memory_bytes': 2 * 1024**3,
                 'memory_swap_bytes': 2 * 1024**3, 'pids_limit': 128}
    result = {'status': 'PRODUCTION_IMPORTS_PASSED', 'binding_sha256': check.digest(contract),
              'application_manifest_sha256': qualification['application_manifest_sha256'],
              'fixture_dependencies_visible': False, 'native_isolated_child': True, 'cli_checks': 7,
              'application_files': 346, 'runtime_pins': 60,
              'account_modified': False, 'provider_calls': False, 'live_enabled': False}
    record = {'version': 'paper-image-check-v1', 'status': 'IMAGE_CHECK_PASSED', **contract,
              'evidence_directory': str(output), 'contract': contract, 'resources': resources,
              'container_id': 'f' * 64, 'source_qualification': str(source),
              'source_qualification_sha256': check.digest(qualification), 'result': result}
    (output / 'result.json').write_text(json.dumps(result))
    (output / 'check.json').write_text(json.dumps(record))
    args = check.create_args(output, contract, resources)
    item = {'Id': 'f' * 64, 'Image': qualification['image_id'], 'RestartCount': 0,
            'State': {'Status': 'exited', 'ExitCode': 0, 'Running': False, 'OOMKilled': False},
            'Config': {'User': '0:0', 'Entrypoint': ['python'], 'Cmd': args[args.index(qualification['image_id']) + 1:],
                       'WorkingDir': '/opt/trade-bot', 'Labels': {check.LABEL: 'true'},
                       'Env': ['TRADER_LIVE_ENABLED=false']},
            'HostConfig': {'NetworkMode': 'none', 'ReadonlyRootfs': True, 'Privileged': False, 'Init': True,
                           'NanoCpus': 2 * 10**9, 'Memory': 2 * 1024**3, 'MemorySwap': 2 * 1024**3,
                           'PidsLimit': 128, 'RestartPolicy': {'Name': 'no'}, 'CapDrop': ['ALL'],
                           'SecurityOpt': ['no-new-privileges:true'],
                           'Tmpfs': {'/tmp': 'rw,nosuid,nodev,noexec,size=268435456'}},
            'Mounts': check.mounts(output)}
    host = SimpleNamespace(resources=SimpleNamespace(PAPER='paper-2cpu-2g-v1', limits=lambda _: resources),
                           status=lambda _: {'status': 'ENTRY_SERIES_PASSED'}, bound_manifest=lambda *a: None,
                           inspect_image=lambda _: None, command=lambda _: json.dumps([item]))
    original = check.module
    monkeypatch.setattr(check, 'module', lambda name, *a: host if name == 'paper-soak-host' else original(name, *a))
    monkeypatch.setattr(check, 'clean_release', lambda _: 'e' * 40)
    return output, helper, record, item, host


def test_saved_smoke_requires_exact_stopped_container_and_helper_bytes(retained):
    output, helper, record, _, _ = retained
    assert check.verify(output, helper) == record
    (helper / 'scripts/paper-session-report.py').write_text('changed')
    with pytest.raises(ValueError, match='MATCHING_IMAGE_SMOKE_REQUIRED'):
        check.verify(output, helper)


@pytest.mark.parametrize('change', ['running', 'restart', 'oom', 'image', 'network', 'writable',
                                  'mount', 'command', 'helper', 'result', 'qualification'])
def test_smoke_rejects_changed_or_unfinished_evidence(retained, change):
    output, helper, record, item, host = retained
    if change == 'running':
        item['State']['Running'] = True
    elif change == 'restart':
        item['RestartCount'] = 1
    elif change == 'oom':
        item['State']['OOMKilled'] = True
    elif change == 'image':
        item['Image'] = 'sha256:' + '0' * 64
    elif change == 'network':
        item['HostConfig']['NetworkMode'] = 'bridge'
    elif change == 'writable':
        item['HostConfig']['ReadonlyRootfs'] = False
    elif change == 'mount':
        item['Mounts'][0]['RW'] = True
    elif change == 'command':
        item['Config']['Cmd'] = ['-c', 'pass']
    elif change == 'helper':
        (output / 'helper/scripts/paper-daily.py').write_text('changed')
    elif change == 'result':
        changed = copy.deepcopy(record['result'])
        changed['provider_calls'] = True
        (output / 'result.json').write_text(json.dumps(changed))
    else:
        host.status = lambda _: {'status': 'FAILED'}
    with pytest.raises(ValueError):
        check.verify(output, helper)


def test_smoke_mounts_only_retained_helper_and_contract_readonly(retained):
    output, _, record, _, _ = retained
    args = check.create_args(output, record['contract'], record['resources'])
    mounts = [args[i + 1] for i, value in enumerate(args) if value == '--mount']
    assert len(mounts) == 2 and all(value.endswith(',readonly') for value in mounts)
    assert all('/opt/trade-bot' not in value for value in mounts)
    assert '--network' in args and args[args.index('--network') + 1] == 'none'
    assert not any('/source' in value or '/auth' in value or '/run/secrets' in value for value in mounts)


def test_timed_out_smoke_retains_failure_and_stops_only_its_own_container(tmp_path, monkeypatch):
    runtime = copy_inputs(tmp_path / 'runtime')
    source = tmp_path / 'series'
    source.mkdir()
    evidence = tmp_path / 'evidence'
    evidence.mkdir()
    host = module('paper-soak-host')
    receipt = {'version': 'paper-soak-host-v4', 'artifact_kind': artifact.KIND,
               'profile': 'entry-repeat', 'release': 'a' * 40, 'image_id': 'sha256:' + 'b' * 64,
               'application_manifest_sha256': 'c' * 64, 'artifact_inputs_sha256': artifact.inputs(runtime),
               'resources': host.resources.limits(host.resources.PAPER)}
    (source / 'host.json').write_text(json.dumps(receipt))
    host.EVIDENCE, host.LOCK = evidence, tmp_path / 'host.lock'
    host.status = lambda _: {'status': 'ENTRY_SERIES_PASSED'}
    host.bound_manifest = lambda *a: None
    host.inspect_image = lambda *a: None
    host.idle = lambda *a: None
    host.resources.require_capacity = lambda *a: None
    calls = []
    host.command = lambda args: calls.append(args) or 'f' * 64
    original = check.module
    monkeypatch.setattr(check, 'module', lambda name, *a: host if name == 'paper-soak-host' else original(name, *a))
    monkeypatch.setattr(check.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(check, 'clean_release', lambda p: 'a' * 40 if p == runtime else 'e' * 40)

    def run(args, **kwargs):
        calls.append(args)
        if args[:3] == ['docker', 'start', '--attach']:
            assert kwargs['timeout'] == 90
            raise subprocess.TimeoutExpired(args, 90)
        assert args == ['docker', 'stop', '--time', '5', 'f' * 64]
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(check.subprocess, 'run', run)
    with pytest.raises(subprocess.TimeoutExpired):
        check.start(source, runtime, ROOT)
    saved, = evidence.glob('*/check.json')
    record = json.loads(saved.read_text())
    assert record['status'] == 'FAILED' and record['error_class'] == 'TimeoutExpired'
    assert record['container_id'] == 'f' * 64
    assert calls[-1] == ['docker', 'stop', '--time', '5', 'f' * 64]


def test_actual_isolated_production_imports_and_consumers(tmp_path):
    """A real isolated Python process; this does not claim Docker or host evidence."""
    from test_paper_artifact_imports import package_roots

    env = tmp_path / 'runtime-env'
    venv.EnvBuilder(with_pip=False, symlinks=True).create(env)
    site = env / 'lib/python3.12/site-packages'
    names = {'autonomous-compounding-trader'}
    for lock in ('requirements-runtime.lock', 'requirements-build.lock'):
        names.update(line.split('==')[0] for line in (ROOT / lock).read_text().splitlines()
                     if line and not line.startswith('#'))
    for name in names:
        for path in package_roots(name):
            target = site / path.name
            if not target.exists():
                target.symlink_to(path, target_is_directory=path.is_dir())
    helper = copy_inputs(tmp_path / 'helper')
    runtime = copy_inputs(tmp_path / 'runtime')
    manifest = {str(path.relative_to(runtime / 'app')): check.file_hash(path)
                for path in sorted((runtime / 'app').rglob('*'))
                if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc'}
    import hashlib
    contract = {'artifact_inputs_sha256': artifact.inputs(runtime), 'helper_release': 'e' * 40,
                'helper_binding': check.helper_binding(helper, 'e' * 40),
                'application_manifest_sha256': hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()}
    path = tmp_path / 'contract.json'
    path.write_text(json.dumps(contract))
    result = subprocess.run([str(env / 'bin/python'), '-I', '-W', 'error',
                             str(helper / 'scripts/paper-image-check.py'), 'child',
                             '--contract', str(path), '--helper', str(helper), '--runtime', str(runtime)],
                            capture_output=True, text=True, timeout=60, check=False)
    assert result.returncode == 0, result.stderr
    observed = json.loads(result.stdout)
    assert observed['status'] == 'PRODUCTION_IMPORTS_PASSED'
    assert observed['fixture_dependencies_visible'] is False
    assert observed['native_isolated_child'] is True and observed['cli_checks'] == 7
    assert observed['account_modified'] is False and observed['provider_calls'] is False
