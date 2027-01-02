"""One immutable host handoff; early input failure cannot launch recovery."""
import copy
import importlib.util
import json
import os
import signal
import subprocess
from pathlib import Path

import pytest

RELEASE, IMAGE = 'a' * 40, 'sha256:' + 'b' * 64
SPEC = importlib.util.spec_from_file_location('paper_preflight', Path(__file__).parents[1] / 'scripts/paper-preflight.py')
probe = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(probe)


@pytest.fixture
def handoff(tmp_path, monkeypatch):
    output = tmp_path / 'trade-bot-preflight-test'
    source = output / 'source'
    source.mkdir(parents=True)
    checkout = tmp_path / 'installed'
    checkout.mkdir()
    (checkout / 'account').write_bytes(b'original account')
    monkeypatch.setattr(probe, 'ROOT', source)
    monkeypatch.setattr(probe, 'LOCK', tmp_path / 'preflight.lock')
    monkeypatch.setattr(probe.host, 'LOCK', tmp_path / 'build.lock')
    monkeypatch.setattr(probe.connected, 'LOCK', tmp_path / 'provider.lock')
    monkeypatch.setattr(probe.connected, 'private', lambda *a: None)
    monkeypatch.setattr(probe.candidate, 'source_identity', lambda p: RELEASE)
    monkeypatch.setattr(probe.host.artifact, 'inputs', lambda p: 'c' * 64)
    monkeypatch.setattr(probe, 'configuration', lambda: {'/config/policy.json': 'f' * 64})
    monkeypatch.setattr(probe.host, 'idle', lambda p: None)
    monkeypatch.setattr(probe.host.resources, 'require_capacity', lambda _: None)
    calls = []
    def build(*args, **kwargs):
        calls.append('build')
        return IMAGE
    monkeypatch.setattr(probe.host.artifact, 'build', build)
    artifact = {'release': RELEASE, 'image_id': IMAGE, 'application_manifest_sha256': 'd' * 64,
                'artifact_inputs_sha256': 'c' * 64, 'resources': probe.host.resources.limits(probe.host.resources.PAPER)}
    monkeypatch.setattr(probe.recovery, 'pinned_runtime', lambda h, root, image: copy.deepcopy(artifact))
    catalog, inputs, recovery = [tmp_path / n for n in ('catalog', 'inputs', 'recovery')]
    for directory in (catalog, inputs, recovery):
        directory.mkdir()
    for name in ('report.json', 'contracts.json', 'quotes-1.json', 'quotes-2.json', 'quotes-3.json'):
        (catalog / name).write_text('{}')
    (inputs / 'report.json').write_text('{}')
    (recovery / 'host.json').write_text(json.dumps(artifact | {
        'version': 'paper-continuous-host-v1', 'harness_release': RELEASE,
        'observation_profile': probe.recovery.OBSERVATION_PROFILE,
        'financial_history_profile': probe.recovery.FINANCIAL_PROFILE,
        'storage_profile': probe.recovery.STORAGE_PROFILE, 'history_profile': probe.recovery.HISTORY_PROFILE}))
    values = {'window': {'status': 'WINDOW_OPEN', 'target_session': '2026-12-07'},
              'catalog': {'status': 'CATALOG_CAPTURED', 'evidence_directory': str(catalog)},
              'inputs': {'status': 'INPUTS_OBSERVED', 'evidence_directory': str(inputs)},
              'history-recovery': {'status': 'HISTORY_RECOVERY_PASSED', 'image_id': IMAGE, 'live_enabled': False}}
    def window(*args):
        calls.append('window')
        return values['window']
    def provider(operation, target, image_id, release, **kwargs):
        assert (target, image_id, release) == ('2026-12-07', IMAGE, RELEASE)
        name = 'catalog' if operation == 'capture-session' else 'inputs'
        calls.append(name)
        return values[name]
    def launch(evidence, installed, **kwargs):
        calls.append('history-recovery')
        assert evidence is None and installed == checkout
        assert kwargs == {'history_profile': probe.recovery.HISTORY_PROFILE,
                          'storage_profile': probe.recovery.STORAGE_PROFILE,
                          'runtime_checkout': source, 'image_id': IMAGE}
        return {'evidence_directory': str(recovery)}
    monkeypatch.setattr(probe, 'market_window', window)
    monkeypatch.setattr(probe, 'provider', provider)
    monkeypatch.setattr(probe.recovery, 'start', launch)
    monkeypatch.setattr(probe.candidate, 'wait_stage', lambda p, index: values['history-recovery'])
    monkeypatch.setattr(probe.recovery, 'status', lambda p: values['history-recovery'])
    monkeypatch.setattr(probe.candidate, 'stop_owned', lambda p, image: calls.append(('stop', p, image)))
    record = {'version': 'paper-preflight-v1', 'status': 'CREATED', 'release': RELEASE,
              'checkout': str(checkout), 'unit': output.name + '.service', 'target_session': '2026-12-07',
              'source_inputs_sha256': 'c' * 64, 'image_id': None, 'stages': [], 'active_stage': None,
              'live_enabled': False, 'daily_paper_resumed': False, 'full_release_qualified': False,
              'trading_ready': False, 'connected_health': 'UNVERIFIED'}
    probe.host.save(output / 'preflight.json', record)
    return output, values, calls, record, checkout


@pytest.mark.parametrize('failure', [None, 'window', 'catalog', 'inputs'])
def test_build_once_and_stop_before_expensive_work_on_missing_inputs(handoff, failure):
    output, values, calls, _, checkout = handoff
    if failure:
        values[failure]['status'] = 'NOT_TESTED' if failure == 'window' else 'INPUTS_UNAVAILABLE'
    result = probe.worker(output)
    assert result['status'] == ('PREFLIGHT_PASSED' if failure is None else 'NOT_TESTED' if failure == 'window' else 'BLOCKED')
    expected = ['build', 'window', 'catalog', 'inputs', 'history-recovery']
    assert calls == (expected if failure is None else expected[:expected.index(failure) + 1])
    assert not result['full_release_qualified'] and not result['live_enabled'] and not result['daily_paper_resumed']
    assert (checkout / 'account').read_bytes() == b'original account'
    if failure is None:
        assert probe.status(output)['status'] == 'PREFLIGHT_PASSED'


def test_explicit_image_reuse_does_not_rebuild_or_replay(handoff):
    output, _, calls, record, _ = handoff
    record['image_id'] = IMAGE
    probe.host.save(output / 'preflight.json', record)
    assert probe.worker(output)['status'] == 'PREFLIGHT_PASSED'
    assert 'build' not in calls
    with pytest.raises(ValueError, match='NO_REPLAY'):
        probe.worker(output)


@pytest.mark.parametrize('damage', ['source', 'config', 'input', 'catalog', 'image', 'storage', 'history',
                                    'failed_recovery', 'stage', 'flags', 'financial', 'observation', 'helper'])
def test_old_success_cannot_mask_changed_or_incomplete_evidence(handoff, monkeypatch, damage):
    output, values, _, _, _ = handoff
    record = probe.worker(output)
    if damage == 'source':
        monkeypatch.setattr(probe.host.artifact, 'inputs', lambda p: 'f' * 64)
    elif damage == 'config':
        monkeypatch.setattr(probe, 'configuration', lambda: {'/config/policy.json': '0' * 64})
    elif damage in ('input', 'catalog'):
        path = Path(record['inputs' if damage == 'input' else 'catalog']) / 'report.json'
        path.write_text('{"changed":true}')
    elif damage in ('image', 'storage', 'history', 'financial', 'observation', 'helper'):
        path = Path(record['recovery']) / 'host.json'
        receipt = json.loads(path.read_text())
        receipt[{'image': 'image_id', 'storage': 'storage_profile', 'history': 'history_profile',
                 'financial': 'financial_history_profile', 'observation': 'observation_profile',
                 'helper': 'harness_release'}[damage]] = None
        path.write_text(json.dumps(receipt))
    elif damage == 'failed_recovery':
        values['history-recovery']['status'] = 'FAILED'
    elif damage == 'stage':
        (output / 'inputs.json').write_text('{}')
    elif damage == 'flags':
        record['full_release_qualified'] = True
        probe.host.save(output / 'preflight.json', record)
    assert probe.status(output)['status'] == 'INCOMPLETE'


@pytest.mark.parametrize('interrupted', [False, True])
def test_recovery_failure_stops_only_the_owned_worker_and_retains_error(handoff, monkeypatch, interrupted):
    output, _, calls, _, _ = handoff
    def fail(*args, **kwargs):
        raise KeyboardInterrupt if interrupted else ValueError('PRIVATE_PROVIDER_TEXT')
    monkeypatch.setattr(probe.candidate, 'wait_stage', fail)
    with pytest.raises((KeyboardInterrupt, ValueError)):
        probe.worker(output)
    record = json.loads((output / 'preflight.json').read_text())
    assert record['status'] == ('INTERRUPTED' if interrupted else 'FAILED')
    assert record['active_stage'] == 'history-recovery'
    assert calls[-1] == ('stop', Path(record['recovery']), IMAGE)
    assert 'PRIVATE_PROVIDER_TEXT' not in json.dumps(record)


def test_preflight_sigterm_is_persisted_before_owned_cleanup(handoff, monkeypatch):
    output, _, calls, _, _ = handoff
    previous = signal.getsignal(signal.SIGTERM)
    def terminate(*args, **kwargs):
        os.kill(os.getpid(), signal.SIGTERM)
    monkeypatch.setattr(probe.candidate, 'wait_stage', terminate)
    with pytest.raises(KeyboardInterrupt):
        probe.worker(output)
    record = json.loads((output / 'preflight.json').read_text())
    assert record['status'] == 'INTERRUPTED'
    assert record['interruption']['signal'] == 'SIGTERM'
    assert calls[-1] == ('stop', Path(record['recovery']), IMAGE)
    assert signal.getsignal(signal.SIGTERM) == previous
    def unavailable(*args):
        raise subprocess.CalledProcessError(1, ['docker', 'inspect'])
    monkeypatch.setattr(probe.recovery, 'status', unavailable)
    result = probe.status(output)
    assert result['status'] == 'INTERRUPTED'
    assert result['last_recovery_result']['status'] == 'UNAVAILABLE'


def test_provider_pin_and_lock_are_restored_after_failure(tmp_path, monkeypatch):
    monkeypatch.setattr(probe.connected, 'LOCK', tmp_path / 'provider.lock')
    monkeypatch.setattr(probe.connected, 'private', lambda *a: None)
    monkeypatch.setenv(probe.host.artifact.PIN_ENV, 'old-pin')
    def run(args, release):
        assert os.environ[probe.host.artifact.PIN_ENV] == IMAGE
        assert args.operation == 'capture-session' and release == RELEASE
        raise ValueError('fixture')
    monkeypatch.setattr(probe.connected, 'run', run)
    with pytest.raises(ValueError, match='fixture'):
        probe.provider('capture-session', '2026-12-07', IMAGE, RELEASE)
    assert os.environ[probe.host.artifact.PIN_ENV] == 'old-pin'
    with probe.locked(probe.connected.LOCK):
        pass


@pytest.mark.parametrize('failure', [False, True])
def test_calendar_probe_is_offline_without_mounts_and_cleans_up(tmp_path, monkeypatch, failure):
    calls = []
    def docker(*args, **kwargs):
        calls.append(args)
        if args[0] == 'run' and failure:
            raise subprocess.TimeoutExpired('docker', 45)
        return subprocess.CompletedProcess(args, 0, json.dumps({'status': 'WINDOW_OPEN', 'target_session': '2026-12-07'}), '')
    monkeypatch.setattr(probe.connected.h, 'docker', docker)
    if failure:
        with pytest.raises(subprocess.TimeoutExpired):
            probe.market_window(tmp_path, IMAGE, '2026-12-07')
    else:
        assert probe.market_window(tmp_path, IMAGE, '2026-12-07')['status'] == 'WINDOW_OPEN'
    assert calls[-1] == ('rm', '--force', tmp_path.name + '-window')
    assert '--mount' not in calls[0] and calls[0][calls[0].index('--network') + 1] == 'none'


@pytest.mark.parametrize('lost_response', [False, True])
def test_launch_retains_source_detaches_and_preserves_existing_checkout(tmp_path, monkeypatch, lost_response):
    source, installed, evidence = [tmp_path / name for name in ('source', 'installed', 'evidence')]
    for path in (source, installed, evidence):
        path.mkdir()
    (installed / 'account').write_bytes(b'retained')
    monkeypatch.setattr(probe, 'ROOT', source)
    monkeypatch.setattr(probe, 'LOCK', tmp_path / 'preflight.lock')
    monkeypatch.setattr(probe.host, 'EVIDENCE', evidence)
    monkeypatch.setattr(probe.connected, 'private', lambda *a: None)
    monkeypatch.setattr(probe.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(probe.candidate, 'source_identity', lambda p: RELEASE)
    monkeypatch.setattr(probe.host.artifact, 'inputs', lambda p: 'c' * 64)
    monkeypatch.setattr(probe.host, 'idle', lambda p: None)
    monkeypatch.setattr(probe.host.resources, 'require_capacity', lambda p: None)
    monkeypatch.delenv(probe.host.artifact.PIN_ENV, raising=False)
    calls = []
    def command(args):
        calls.append(args)
        if args[0] == 'systemd-run' and lost_response:
            raise subprocess.TimeoutExpired('systemd-run', 30)
        return ''
    monkeypatch.setattr(probe.host, 'command', command)
    result = probe.start(installed, '2026-12-07')
    output = Path(result['evidence_directory'])
    record = json.loads((output / 'preflight.json').read_text())
    assert result['status'] == ('LAUNCH_UNCONFIRMED' if lost_response else 'STARTED')
    assert record['status'] == 'CREATED' and 'status --evidence' in result['check_command']
    assert record['image_id'] is None and record['target_session'] == '2026-12-07'
    assert calls[1] == ['git', '-C', str(source), 'worktree', 'add', '--detach', str(output / 'source'), RELEASE]
    launch = calls[-1]
    assert launch[0] == 'systemd-run' and '--property=Type=exec' in launch
    assert '--property=KillMode=mixed' in launch and '--expand-environment=no' in launch
    assert '--property=RuntimeMaxSec=6300' in launch
    assert str(output / 'source/scripts/paper-preflight.py') in launch
    assert (installed / 'account').read_bytes() == b'retained'
    assert not any('reset' in c or 'resume' in c or 'tag' in c for c in calls)


def test_inherited_pin_cannot_be_silently_rebuilt(tmp_path, monkeypatch):
    monkeypatch.setattr(probe.os, 'geteuid', lambda: 0)
    monkeypatch.setenv(probe.host.artifact.PIN_ENV, IMAGE)
    with pytest.raises(ValueError, match='EXPLICIT_PREFLIGHT_IMAGE_SELECTION_REQUIRED'):
        probe.start(tmp_path, '2026-12-07')


def test_changed_recovery_harness_returns_incomplete_without_crashing_status(handoff, monkeypatch):
    output, _, _, _, _ = handoff
    probe.worker(output)
    def unavailable(path):
        raise ValueError('RECOVERY_HARNESS_CHANGED')
    monkeypatch.setattr(probe.recovery, 'status', unavailable)
    result = probe.status(output)
    assert result['status'] == 'INCOMPLETE'
    assert result['last_recovery_result']['status'] == 'UNAVAILABLE'
