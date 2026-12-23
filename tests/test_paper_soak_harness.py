"""Pinned image reuse with a separate, exact diagnostic harness."""

import copy
import hashlib
import importlib.util
import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_paper_soak_host import evidence, host, upgraded_evidence
from test_paper_soak_promotion import v3 as proof_fixture

harness = host.harness_module()


@pytest.fixture
def trees(tmp_path):
    runtime, helper, output = (tmp_path / n for n in ('runtime', 'helper', 'output'))
    for name in host.BUILD_INPUTS:
        path = runtime / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if name in ('app', 'tests', 'scripts', 'examples'):
            path.mkdir()
            (path / 'unchanged.py').write_text('unchanged\n')
        else:
            path.write_text('unchanged\n')
    for name in harness.FILES:
        (runtime / name).write_text('old\n')
    (runtime / 'scripts/paper-soak-harness.py').unlink()  # New file absent from the original image.
    shutil.copytree(runtime, helper)
    for name in harness.FILES:
        (helper / name).write_text('new\n')
    output.mkdir()
    return SimpleNamespace(runtime=runtime, helper=helper, output=output)


def prepared(trees):
    return harness.prepare(trees.runtime, trees.helper, trees.output, 'a' * 40, host.BUILD_INPUTS)


def test_original_image_and_effective_harness_have_distinct_identities(trees):
    original = host.artifact.inputs(trees.runtime)
    descriptor = prepared(trees)
    assert original == host.artifact.inputs(trees.runtime)
    assert descriptor['effective_inputs_sha256'] != original
    for name in harness.FILES:
        assert (trees.output / 'harness' / name).read_bytes() == (trees.helper / name).read_bytes()
        shutil.copyfile(trees.output / 'harness' / name, trees.runtime / name)
    assert descriptor['effective_inputs_sha256'] == host.artifact.inputs(trees.runtime)
    manifest = {'harness': descriptor, 'artifact_inputs_sha256': original}
    harness.verify_runtime(trees.runtime, manifest, host.artifact)
    # Code outside the allowlist still comes from the pinned image and is hashed.
    (trees.runtime / 'tests/unchanged.py').write_text('changed\n')
    with pytest.raises(ValueError, match='QUALIFICATION_HARNESS_CHANGED'):
        harness.verify_runtime(trees.runtime, manifest, host.artifact)


@pytest.mark.parametrize('file', ['app/unchanged.py', 'requirements-runtime.lock',
                                  'requirements-qualification.lock', 'Dockerfile.shadow'])
def test_helper_cannot_assume_a_different_application_or_dependency(trees, file):
    (trees.helper / file).write_text('incompatible\n')
    with pytest.raises(ValueError, match='HARNESS_RUNTIME_OR_DEPENDENCIES_CHANGED'):
        prepared(trees)
    assert not list(trees.output.iterdir())


@pytest.mark.parametrize('damage', ['app-path', 'missing-file', 'extra-key', 'wrong-hash', 'wrong-release'])
def test_untrusted_manifest_cannot_add_mounts(trees, damage):
    value = prepared(trees)
    if damage == 'app-path':
        value['files']['app/execution/engine.py'] = 'a' * 64
    elif damage == 'missing-file':
        del value['files'][harness.FILES[0]]
    elif damage == 'extra-key':
        value['mounts'] = ['/etc']
    elif damage == 'wrong-hash':
        value['effective_inputs_sha256'] = None
    else:
        value['release'] = 'branch-name'
    with pytest.raises(ValueError, match='EXACT_SOAK_HARNESS_REQUIRED'):
        harness.mounts(trees.output, value)


@pytest.mark.parametrize('damage', ['edit', 'symlink', 'large', 'directory'])
def test_bundle_integrity_is_rechecked_without_source_checkout(trees, damage):
    value = prepared(trees)
    shutil.rmtree(trees.helper)
    harness.verify(trees.output / 'harness', value)
    path = trees.output / 'harness' / harness.FILES[0]
    path.unlink()
    if damage == 'edit':
        path.write_text('changed')
    elif damage == 'symlink':
        path.symlink_to(trees.runtime / harness.FILES[0])
    elif damage == 'directory':
        path.mkdir()
    else:
        with path.open('wb') as stream:
            stream.truncate(harness.MAX_FILE_BYTES + 1)
    with pytest.raises((ValueError, OSError)):
        harness.verify(trees.output / 'harness', value)


@pytest.fixture
def overlaid(tmp_path, monkeypatch):
    state = proof_fixture.__wrapped__(tmp_path, monkeypatch, SimpleNamespace(param='paper-soak-host-v4'))
    value = harness.prepare(host.ROOT, host.ROOT, state.output, 'a' * 40, host.BUILD_INPUTS)
    state.receipt['harness'] = state.manifest['harness'] = value
    state.manifest['workload_sha256'] = host.workload(state.manifest)
    state.receipt['manifest_sha256'] = host.digest(state.manifest)
    state.item['Mounts'].extend(harness.mounts(state.output, value))
    host.save(state.output / 'host.json', state.receipt)
    host.save(state.output / 'manifest.json', state.manifest)
    return state


def test_worker_and_independent_verifier_bind_the_identical_readonly_harness(overlaid):
    state = overlaid
    assert host.isolation_matches(state.item, state.receipt)
    assert host.status(state.output)['status'] == 'INCOMPLETE'
    assert host.qualify(state.output)['status'] == 'ENTRY_GATE_PASSED'
    args = next(c for c in state.calls if c[:2] == ['docker', 'create'])
    for bind in harness.mounts(state.output, state.manifest['harness']):
        assert f"type=bind,src={bind['Source']},dst={bind['Destination']},readonly" in args
    assert host.pinned_terminal(state.output, json.loads((state.output / 'host.json').read_text()))
    (state.output / 'harness/tests/soak_worker.py').write_text('changed after qualification')
    assert not host.pinned_terminal(state.output, json.loads((state.output / 'host.json').read_text()))
    with pytest.raises(ValueError, match='SOAK_HARNESS_CHANGED'):
        host.status(state.output)


def test_activity_reporter_requires_two_verified_round_trips(overlaid):
    receipt = overlaid.receipt | {'activity_profile': host.ACTIVITY_PROFILE, 'seconds': 390}
    summary = json.loads((overlaid.root / 'summary.json').read_text())
    progress = json.loads((overlaid.root / 'progress.json').read_text())
    assert host.completion(receipt, summary, progress, terminal_verified=True)[0] == 'INCOMPLETE'
    summary['seconds'] = 390
    progress.update(planned_seconds=390, elapsed_seconds=390.6)
    activity = {'profile': host.ACTIVITY_PROFILE, 'status': 'VERIFIED', 'entry_slots': [0, 1],
                'completed_round_trips': 1, 'storage_profile': 'row-checkpoint-v1'}
    progress['activity_evidence'] = activity
    assert host.completion(receipt, summary, progress, terminal_verified=True)[0] == 'INCOMPLETE'
    activity['completed_round_trips'] = progress['execution']['completed_round_trips'] = 2
    assert host.completion(receipt, summary, progress, terminal_verified=True)[0] == 'INCOMPLETE'
    for margin in (True, 9.999, 90, float('nan')):
        activity['running_report'] = {'exit_margin_seconds': margin}
        assert host.completion(receipt, summary, progress, terminal_verified=True)[0] == 'INCOMPLETE'
    activity['running_report'] = {'exit_margin_seconds': 53}
    for old in (dict(planned_seconds=335), dict(elapsed_seconds=335.613009)):
        assert host.completion(receipt, summary, progress | old, terminal_verified=True)[0] == 'INCOMPLETE'
    assert host.completion(receipt, summary, progress)[0] == 'INCOMPLETE'
    assert host.completion(receipt, summary, progress, terminal_verified=True)[0] == 'ENTRY_GATE_PASSED'


@pytest.mark.parametrize('damage', ['writable', 'destination', 'extra-mount', 'missing-mount', 'image'])
def test_isolation_rejects_overlay_and_runtime_substitution(overlaid, damage):
    item = copy.deepcopy(overlaid.item)
    if damage == 'writable':
        item['Mounts'][-1]['RW'] = True
    elif damage == 'destination':
        item['Mounts'][-1]['Destination'] = '/opt/trade-bot/app/execution/engine.py'
    elif damage == 'extra-mount':
        item['Mounts'].append({'Type': 'bind', 'Source': '/account', 'Destination': '/account', 'RW': False})
    elif damage == 'missing-mount':
        item['Mounts'].pop()
    else:
        item['Image'] = 'sha256:' + '9' * 64
    assert not host.isolation_matches(item, overlaid.receipt)


def test_harness_changes_invalidate_workload_and_cannot_be_dropped_from_receipt(overlaid):
    value = copy.deepcopy(overlaid.manifest)
    value['harness']['files'][harness.FILES[0]] = hashlib.sha256(b'changed').hexdigest()
    with pytest.raises(ValueError, match='QUALIFICATION_WORKLOAD_CHANGED'):
        host.checked_manifest(value)
    receipt = copy.deepcopy(overlaid.receipt)
    del receipt['harness']
    with pytest.raises(ValueError, match='QUALIFICATION_MANIFEST_CHANGED'):
        host.bound_manifest(overlaid.output, receipt)


@pytest.mark.parametrize('runtime,image', [(None, None), (Path('/absent'), None), (None, 'sha256:' + 'a' * 64)])
def test_overlay_cannot_trigger_a_build(tmp_path, monkeypatch, runtime, image):
    monkeypatch.setattr(host, 'command', lambda *a, **k: pytest.fail('No host operation allowed'))
    with pytest.raises(ValueError, match='HARNESS_REQUIRES_EXISTING_RUNTIME_ARTIFACT'):
        host.start(tmp_path, profile='entry', resource_profile=host.resources.PAPER,
                   runtime_checkout=runtime, image_id=image, use_harness=True)


@pytest.mark.parametrize('duration,damage', [(False, None), (False, 'mount'), (False, 'activity'), (True, None),
                                            (True, 'mount'), (True, 'reporter')])
def test_pinned_launch_copies_harness_checks_mounts_and_never_builds(trees, monkeypatch, damage, duration):
    from test_paper_runtime_artifact import runtime_image

    monkeypatch.setattr(host, 'ROOT', trees.helper)
    monkeypatch.setattr(host, 'EVIDENCE', trees.output)
    monkeypatch.setattr(host, 'LOCK', trees.output / 'lock')
    monkeypatch.setattr(host.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(host, 'idle', lambda _: None)
    monkeypatch.setattr(host.resources, 'require_capacity', lambda _: {})
    monkeypatch.setattr(host, 'status', lambda _: {'status': 'RUNNING'})
    monkeypatch.setattr(host.artifact, 'build', lambda *a, **k: pytest.fail('No rebuild allowed'))
    prerequisite_reads = []
    def prerequisites(candidate, reporting, identity):
        prerequisite_reads.append((candidate, reporting, identity))
        release = 'c' * 40 if damage == 'reporter' else 'a' * 40
        descriptor = harness.prepare(trees.runtime, trees.helper, trees.output.parent / 'reporter',
                                     release, host.BUILD_INPUTS)
        return {'identity': identity, 'verified': True, 'reporting_harness_sha256': host.digest(descriptor)}
    monkeypatch.setattr(host, 'duration_prerequisites', prerequisites)
    calls, items = [], {}

    def command(args):
        calls.append(args)
        if 'rev-parse' in args:
            return 'a' * 40
        if 'status' in args or 'merge-base' in args:
            return ''
        if args[:3] == ['docker', 'image', 'inspect']:
            return json.dumps([runtime_image()])
        if args[:2] == ['docker', 'create']:
            item = upgraded_evidence(evidence.__wrapped__())[0]
            item['Config'].update(Entrypoint=['python'],
                Cmd=args[args.index(item['Image']) + 1:],
                Env=['TRADER_LIVE_ENABLED=false', 'TRADER_RELEASE_SHA=' + 'a' * 40])
            item['HostConfig'].update(Init=True, Tmpfs={'/tmp': 'size=128m,mode=1777'})
            item['Name'] = '/' + args[args.index('--name') + 1]
            item['Mounts'] = []
            for index, arg in enumerate(args):
                if arg != '--mount':
                    continue
                fields = dict(p.split('=', 1) for p in args[index + 1].split(',') if '=' in p)
                item['Mounts'].append({'Type': fields['type'], 'Source': fields['src'],
                    'Destination': fields['dst'], 'RW': 'readonly' not in args[index + 1].split(',')})
            if damage == 'mount':
                item['Mounts'][-1]['RW'] = True
            items[item['Id']] = item
            return item['Id']
        if args[:3] == ['docker', 'container', 'inspect']:
            return json.dumps([items[args[-1]]])
        if args[:2] == ['docker', 'start']:
            return args[-1]
        pytest.fail(str(args))

    monkeypatch.setattr(host, 'command', command)
    args = dict(profile='entry', resource_profile=host.resources.PAPER,
                runtime_checkout=trees.runtime, image_id='sha256:' + 'b' * 64, use_harness=True)
    if duration:
        args.update(profile='duration', activity_profile=host.ACTIVITY_PROFILE,
                    candidate_evidence=trees.runtime, reporting_evidence=trees.helper)
    if damage == 'activity':
        args.update(activity_profile=host.ACTIVITY_PROFILE)
    if damage == 'reporter':
        with pytest.raises(ValueError, match='DURATION_REPORTING_HARNESS_MISMATCH'):
            host.start(trees.runtime, **args)
        assert not any(c[:2] in (['docker', 'create'], ['docker', 'start']) for c in calls)
        return
    if damage == 'mount':
        with pytest.raises(ValueError, match='HARNESS_CONTAINER_ISOLATION_MISMATCH'):
            host.start(trees.runtime, **args)
        assert not any(c[:2] == ['docker', 'start'] for c in calls)
    else:
        assert host.start(trees.runtime, **args)['status'] == 'RUNNING'
    output, = [p for p in trees.output.iterdir() if p.is_dir()]
    receipt = json.loads((output / 'host.json').read_text())
    if damage == 'activity':
        assert receipt['seconds'] == 390
        item, = items.values()
        cmd = item['Config']['Cmd']
        assert cmd[cmd.index('--seconds') + 1] == '390'
        assert not host.isolation_matches(item, receipt | {'seconds': 335})
        cmd[cmd.index('--seconds') + 1] = '335'
        assert not host.isolation_matches(item, receipt)
    assert receipt['artifact_selection'] == 'PINNED_EXISTING_IMAGE'
    assert receipt['artifact_inputs_sha256'] == host.artifact.inputs(trees.runtime)
    assert receipt['harness']['effective_inputs_sha256'] != receipt['artifact_inputs_sha256']
    assert (output / 'paper-soak-harness.py').is_file()
    if duration:
        assert len(prerequisite_reads) == 1
        assert receipt['duration_prerequisites']['reporting_harness_sha256'] == host.digest(receipt['harness'])
        assert receipt['prerequisites_sha256'] == host.digest(receipt['duration_prerequisites'])
        assert receipt['activity_profile'] == host.ACTIVITY_PROFILE
        for name in ('paper-soak-host.py', 'paper-candidate-check.py', 'paper-recovery-check.py',
                     'paper-cost-audit.py'):
            assert (output / name).is_file()
    shutil.rmtree(trees.helper)
    host.bound_manifest(output, receipt)
    if duration:
        spec = importlib.util.spec_from_file_location('retained_candidate', output / 'paper-candidate-check.py')
        candidate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(candidate)
        assert Path(candidate.host.__file__).parent == output
        assert Path(candidate.recovery.__file__).parent == output
    assert not any('switch' in c or 'resume' in c or 'build' in c for c in calls)


def test_reporting_proof_pins_the_running_report_through_promotion(overlaid, monkeypatch):
    import io

    f = overlaid
    f.manifest['activity_profile'] = host.ACTIVITY_PROFILE
    f.manifest['workload_sha256'] = host.workload(f.manifest)
    f.receipt.update(activity_profile=host.ACTIVITY_PROFILE, seconds=390, manifest_sha256=host.digest(f.manifest))
    cmd = f.item['Config']['Cmd']
    cmd[cmd.index('--seconds')+1] = '390'
    progress = json.loads((f.root/'progress.json').read_text())
    summary = json.loads((f.root/'summary.json').read_text())
    activity = dict(profile=host.ACTIVITY_PROFILE, status='VERIFIED', entry_slots=[0, 1],
                    completed_round_trips=2, storage_profile='row-checkpoint-v1',
                    running_report=dict(exit_margin_seconds=52))
    progress.update(activity_evidence=activity, planned_seconds=390, elapsed_seconds=391,
                    execution={'completed_round_trips': 2})
    progress['terminal']['window']['end'] = '2026-10-28T14:06:31+00:00'
    host.save(f.root/'latest-report.json', {'source': 'running'})
    host.save(f.root/'summary.json', summary | {'seconds': 390})
    host.save(f.root/'progress.json', progress)
    host.save(f.output/'manifest.json', f.manifest)
    host.save(f.output/'host.json', f.receipt)
    original = host.subprocess.run

    def verifier(args, *, stdout, **kwargs):
        log = io.StringIO()
        result = original(args, stdout=log, **kwargs)
        value = json.loads(log.getvalue())
        value.update(activity_evidence=activity, window=progress['terminal']['window'])
        stdout.write(json.dumps(value))
        return result

    monkeypatch.setattr(host.subprocess, 'run', verifier)
    assert host.qualify(f.output)['status'] == 'ENTRY_GATE_PASSED'
    host.save(f.root/'latest-report.json', {'source': 'different'})
    assert host.status(f.output)['status'] == 'INCOMPLETE'
