"""Runtime image identity, no-rebuild release boundaries and real archive inputs."""

import copy
import importlib.util
import json
import subprocess
import tarfile
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).parents[1]


def module(name):
    spec = importlib.util.spec_from_file_location(name.replace('-', '_'), ROOT / 'scripts' / (name + '.py'))
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


artifact = module('paper-artifact')


def runtime_image():
    return {'Id': 'sha256:' + 'b' * 64, 'Config': {
        'Env': ['TRADER_RELEASE_SHA=' + 'a' * 40], 'User': '10001:10001',
        'WorkingDir': '/opt/trade-bot', 'Entrypoint': None,
        'Cmd': ['python', '-m', 'app.robinhood.cli', 'shadow-service'],
        'Labels': {'trade-bot.runtime-artifact': artifact.KIND,
                   'org.opencontainers.image.revision': 'a' * 40}}}


@pytest.mark.parametrize('changed', ['id', 'release', 'kind', 'revision', 'entrypoint', 'command', 'user', 'workdir', 'volume'])
def test_production_identity_rejects_lookalike_or_changed_image(changed):
    image = runtime_image()
    assert artifact.check(image, 'a' * 40, expected=image['Id'], qualification=True) == image['Id']
    config = image['Config']
    if changed == 'id':
        image['Id'] = 'sha256:' + 'c' * 64
    elif changed == 'release':
        config['Env'] = []
    elif changed in ('kind', 'revision'):
        config['Labels']['trade-bot.runtime-artifact' if changed == 'kind' else 'org.opencontainers.image.revision'] = 'wrong'
    else:
        field = {'entrypoint': 'Entrypoint', 'command': 'Cmd', 'user': 'User',
                 'workdir': 'WorkingDir', 'volume': 'Volumes'}[changed]
        config[field] = {'/state': {}} if changed == 'volume' else ['wrong']
    with pytest.raises(ValueError):
        artifact.check(image, 'a' * 40, expected='sha256:' + 'b' * 64, qualification=True)


def test_pinned_reference_does_not_resolve_a_mutable_tag(monkeypatch):
    h = module('connected-dashboard-host')
    calls = []
    monkeypatch.setenv(artifact.PIN_ENV, runtime_image()['Id'])
    monkeypatch.setattr(h, 'docker', lambda *a, **k: (
        calls.append(a) or SimpleNamespace(stdout=json.dumps([runtime_image()]))))
    assert h.release_image('a' * 40)['Id'] == runtime_image()['Id']
    assert calls == [('image', 'inspect', runtime_image()['Id'])]
    monkeypatch.setenv(artifact.PIN_ENV, 'trade-bot-dashboard:latest')
    with pytest.raises(ValueError, match='IMMUTABLE_IMAGE_REQUIRED'):
        h.release_image('a' * 40)
    assert len(calls) == 1


def test_build_consumes_committed_allowlist_not_working_directory(tmp_path, monkeypatch):
    root, output = tmp_path / 'candidate', tmp_path / 'proof'
    root.mkdir()
    output.mkdir()
    for name in artifact.BUILD_INPUTS:
        if name in ('app', 'tests', 'scripts', 'examples'):
            (root / name).mkdir()
            (root / name / 'kept.py').write_text('')
        else:
            (root / name).write_text('')
    # Even a committed unrelated file must not enter this context.
    (root / 'unrelated.txt').write_text('not a runtime input')
    real_run = subprocess.run

    def command(args):
        return real_run(args, check=True, text=True, capture_output=True).stdout.strip()

    command(['git', 'init', '-q', str(root)])
    command(['git', '-C', str(root), 'add', '.'])
    command(['git', '-C', str(root), '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
             'commit', '-qm', 'disposable fixture'])
    release = command(['git', '-C', str(root), 'rev-parse', 'HEAD'])
    builds = []

    def build(args, **kwargs):
        builds.append(args)
        assert args[args.index('-f') + 1] == 'Dockerfile.shadow' and args[-1] == '-'
        with tarfile.open(fileobj=kwargs['stdin']) as archive:
            names = archive.getnames()
            assert 'unrelated.txt' not in names
            assert 'Dockerfile.shadow' in names and 'tests/kept.py' in names
        (output / 'image-id').write_text(runtime_image()['Id'])
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(artifact.subprocess, 'run', build)
    assert artifact.build(root, output, release, command=command) == runtime_image()['Id']
    assert len(builds) == 1
    (root / 'app/kept.py').write_text('changed')
    with pytest.raises(ValueError, match='CLEAN_PINNED_BUILD_REQUIRED'):
        artifact.build(root, output, release, command=command)
    assert len(builds) == 1


def test_runtime_inputs_include_build_recipe_and_qualification_lock(tmp_path):
    for name in artifact.BUILD_INPUTS:
        if name in ('app', 'tests', 'scripts', 'examples'):
            (tmp_path / name).mkdir()
        else:
            (tmp_path / name).write_text('original')
    original = artifact.inputs(tmp_path)
    for name in ('Dockerfile.shadow', '.dockerignore', 'requirements-qualification.lock'):
        path = tmp_path / name
        path.write_text('changed')
        assert artifact.inputs(tmp_path) != original
        path.write_text('original')
    (tmp_path / 'app/foreign').symlink_to(tmp_path / 'README.md')
    with pytest.raises(ValueError, match='SYMLINK'):
        artifact.inputs(tmp_path)


def test_missing_pinned_image_cannot_trigger_installer_rebuild(tmp_path, monkeypatch):
    daily = module('paper-daily')
    monkeypatch.setattr(daily, 'HOME', tmp_path / 'daily')
    monkeypatch.setattr(daily, 'UNIT_HOME', tmp_path / 'units')
    monkeypatch.setenv(artifact.PIN_ENV, runtime_image()['Id'])
    monkeypatch.setattr(daily.host, 'no_active_session', lambda: None)
    monkeypatch.setattr(daily.host.h, 'command', lambda a: SimpleNamespace(
        stdout='a' * 40 if 'rev-parse' in a else ''))
    monkeypatch.setattr(daily.host, 'image', lambda release: (_ for _ in ()).throw(ValueError('missing')))
    monkeypatch.setattr(daily.subprocess, 'run', lambda *a, **k: pytest.fail('rebuild attempted'))
    with pytest.raises(ValueError, match='QUALIFIED_IMAGE_UNAVAILABLE_NO_REBUILD'):
        daily.install()


@pytest.fixture
def release_evidence(tmp_path, monkeypatch):
    release = module('paper-release')
    receipt = {'version': 'paper-soak-host-v4', 'release': 'a' * 40,
               'artifact_kind': artifact.KIND, 'image_id': runtime_image()['Id'],
               'artifact_inputs_sha256': release.soak.artifact_inputs(ROOT, kind=artifact.KIND),
               'profile': 'entry-repeat', 'qualification_sha256': 'd' * 64,
               'resources': release.soak.resources.limits(release.soak.resources.PAPER)}
    (tmp_path / 'host.json').write_text(json.dumps(receipt))
    calls = []
    monkeypatch.setattr(release.soak, 'status', lambda p: calls.append('verify-terminal-and-container') or {'status': 'ENTRY_SERIES_PASSED'})
    monkeypatch.setattr(release.soak, 'bound_manifest', lambda *a: calls.append('verify-manifest'))
    monkeypatch.setattr(release.soak, 'inspect_image', lambda *a: calls.append('inspect-image'))
    monkeypatch.setattr(release, 'command', lambda *a, **k: pytest.fail('host mutation or build'))
    return release, receipt, calls, tmp_path


def test_release_reuses_image_and_keeps_full_deployment_blocked(release_evidence):
    release, receipt, calls, output = release_evidence
    assert release.qualified_image(output, 'a' * 40, deploy=False)['image_id'] == receipt['image_id']
    assert calls == ['verify-terminal-and-container', 'verify-manifest', 'inspect-image']
    with pytest.raises(ValueError, match='FULL_RELEASE_QUALIFICATION_NOT_IMPLEMENTED'):
        release.qualified_image(output, 'a' * 40, deploy=True)


@pytest.mark.parametrize('field,value', [('version', 'paper-soak-host-v3'), ('release', 'c' * 40),
    ('artifact_kind', 'test-only'), ('profile', 'entry'), ('artifact_inputs_sha256', '0' * 64), ('resources', {})])
def test_release_rejects_wrong_or_unqualified_predecessor(release_evidence, field, value):
    release, receipt, calls, output = release_evidence
    wrong = copy.deepcopy(receipt)
    wrong[field] = value
    (output / 'host.json').write_text(json.dumps(wrong))
    with pytest.raises(ValueError, match='VERIFIED_MATCHING_RUNTIME_SERIES_REQUIRED'):
        release.qualified_image(output, 'a' * 40, deploy=False)
    assert not calls


def test_release_subprocess_receives_image_pin_not_inherited_other_pin(monkeypatch):
    release = module('paper-release')
    monkeypatch.setenv(artifact.PIN_ENV, 'sha256:' + '0' * 64)
    calls = []
    monkeypatch.setattr(release, 'command', lambda a, **k: (
        calls.append(k['env']) or SimpleNamespace(stdout='{"status":"OK"}', stderr='', returncode=0)))
    release.structured(ROOT, 'connected-session-host.py', ['daily-info'], {'OK'}, image_id=runtime_image()['Id'])
    assert calls[0][artifact.PIN_ENV] == runtime_image()['Id']


def test_missing_release_evidence_fails_before_any_host_mutation(tmp_path, monkeypatch):
    release = module('paper-release')
    monkeypatch.setattr(release, 'git', lambda root, *a: (
        'a' * 40 if a == ('rev-parse', 'HEAD') else ''))
    monkeypatch.setattr(release, 'command', lambda *a, **k: pytest.fail('host action before qualification'))
    with pytest.raises(ValueError, match='QUALIFIED_RUNTIME_EVIDENCE_REQUIRED'):
        release.execute(tmp_path, deploy=True)
    assert not list(tmp_path.iterdir())
