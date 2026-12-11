"""Offline native replay and host orchestration doubles; no authentic-provider claim."""

import copy
import importlib.util
import json
import os
import signal
import subprocess
from datetime import timedelta
from pathlib import Path

import pytest
from test_contract_catalog import captures as captures  # noqa: PLC0414
from test_feed_readiness import AT, TARGET, run, setup
from test_robinhood_read_mapping import schemas as schemas  # noqa: PLC0414

from app.mixed import feed_readiness as native
from app.mixed.simulation_profile import configuration

ROOT = Path(__file__).resolve().parents[1]
RELEASE, HELPER, IMAGE = 'a' * 40, 'd' * 40, 'sha256:' + 'b' * 64


def load(name):
    spec = importlib.util.spec_from_file_location(name.replace('-', '_'), ROOT / 'scripts' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


proof = load('paper-provider-proof')
checker = load('paper-provider-check')


def replace(path, value):
    path.write_text(json.dumps(value))
    path.chmod(0o600)


@pytest.fixture
def sample_evidence(tmp_path, captures, schemas):
    catalog, inputs = tmp_path / 'catalog', tmp_path / 'inputs'
    for directory in (tmp_path, catalog, inputs):
        directory.chmod(0o700) if directory.exists() else directory.mkdir(mode=0o700)
    policy, hashes = setup(captures)
    request_ids = iter(('1' * 32, '2' * 32, '3' * 32))
    report, _, _ = run(inputs, policy, schemas,
                       change=lambda result: result.model_copy(update={'request_id': next(request_ids)}))
    base = configuration()[1]
    for name, value in zip(('contracts.json', 'quotes-1.json', 'quotes-2.json', 'quotes-3.json'), captures, strict=True):
        native.save(catalog / name, value)
    native.save(catalog / 'report.json', {'status': 'CATALOG_CAPTURED', 'target_session': TARGET.isoformat(),
                'capture_hashes': hashes, 'live_enabled': False, 'trading_ready': False})
    report.update(catalog_capture_hashes=hashes, base_policy_sha256=native.digest(base.model_dump(mode='json')))
    native.save(inputs / 'report.json', report)
    native.save(tmp_path / 'policy.json', base.model_dump(mode='json'))
    native.save(tmp_path / 'schemas.json', schemas.model_dump(mode='json'))
    return catalog, inputs, tmp_path / 'policy.json', tmp_path / 'schemas.json', TARGET.isoformat()


def test_native_raw_replay_is_read_only_and_preserves_original_clocks(sample_evidence):
    root = sample_evidence[0].parent
    before = {p: p.read_bytes() for p in root.rglob('*.json')}
    result = proof.verify(*sample_evidence)
    assert result['status'] == 'RAW_INPUTS_REPLAY_VERIFIED'
    assert result['verified_samples'] == 3
    assert result['first_checked_at'] == (AT + timedelta(seconds=1)).isoformat()
    assert result['last_checked_at'] > result['first_checked_at']
    assert result['provider_calls'] is result['live_enabled'] is result['trading_ready'] is False
    assert result['model_calls'] == result['orders_submitted'] == 0
    assert {p: p.read_bytes() for p in before} == before


@pytest.mark.parametrize('damage', [
    'missing_capture', 'raw_quote', 'raw_identity', 'raw_clock', 'plan', 'sample_result',
    'summary', 'schema', 'catalog', 'policy', 'duplicate_request', 'spacing', 'unsafe_flag',
])
def test_success_summary_cannot_hide_changed_original_evidence(sample_evidence, damage):
    catalog, inputs, policy, schema, target = sample_evidence
    if damage == 'missing_capture':
        (inputs / 'sample-2-capture.json').unlink()
    elif damage.startswith('raw_') or damage == 'duplicate_request':
        path = inputs / ('sample-2-capture.json' if damage == 'duplicate_request' else 'sample-1-capture.json')
        value = json.loads(path.read_text())
        quote = value['observations'][2]['raw']['structuredContent']['data']['results'][0]['quote']
        if damage == 'raw_quote':
            quote['updated_at'] = (AT - timedelta(minutes=1)).isoformat()
        elif damage == 'raw_identity':
            quote['instrument_id'] = 'different-contract'
        elif damage == 'raw_clock':
            value['observations'][2]['received_at'] = (AT - timedelta(seconds=1)).isoformat()
        else:
            value['request_id'] = json.loads((inputs / 'sample-1-capture.json').read_text())['request_id']
        replace(path, value)
    elif damage == 'plan':
        path = inputs / 'sample-1-plan.json'
        value = json.loads(path.read_text())
        value['calls'][0]['arguments']['end_time'] = (AT - timedelta(minutes=10)).isoformat()
        replace(path, value)
    elif damage in ('sample_result', 'summary', 'unsafe_flag'):
        path = inputs / ('sample-1-result.json' if damage == 'sample_result' else 'report.json')
        value = json.loads(path.read_text())
        if damage == 'sample_result':
            value['checked_at'] = (AT + timedelta(seconds=2)).isoformat()
        elif damage == 'summary':
            value['usable_samples'] = 2
        else:
            value['model_calls'] = True  # bool must not count as an integer zero.
        replace(path, value)
    elif damage == 'schema':
        replace(schema, {})
    elif damage == 'catalog':
        path = catalog / 'report.json'
        value = json.loads(path.read_text())
        value['target_session'] = '2026-10-29'
        replace(path, value)
    elif damage in ('policy', 'spacing'):
        value = json.loads(policy.read_text())
        value['poll_seconds'] = 30 if damage == 'spacing' else 11
        replace(policy, value)
        if damage == 'spacing':
            # Even updating the summary cannot hide samples captured too closely.
            base = native.FeedPolicy.model_validate(value)
            artifacts = [json.loads((catalog / n).read_text()) for n in
                         ('contracts.json', 'quotes-1.json', 'quotes-2.json', 'quotes-3.json')]
            revised, _ = native.diagnostic_policy(base, artifacts[0], artifacts[1:], TARGET, native.XNYSCalendar())
            path = inputs / 'report.json'
            value = json.loads(path.read_text())
            value.update(base_policy_sha256=native.digest(base.model_dump(mode='json')),
                         policy_sha256=native.digest(revised.model_dump(mode='json')))
            replace(path, value)
    with pytest.raises((ValueError, KeyError, OSError)):
        proof.verify(catalog, inputs, policy, schema, target)


def test_proof_cli_redacts_raw_exception_text(sample_evidence, monkeypatch, capsys):
    def fail(*args):
        raise ValueError('private-token-provider-body')
    monkeypatch.setattr(proof, 'verify', fail)
    args = [item for name, value in zip(('catalog', 'inputs', 'policy', 'schemas', 'target-session'),
                                      sample_evidence, strict=True) for item in ('--' + name, str(value))]
    assert proof.main(args) == 1
    assert 'private-token' not in capsys.readouterr().out


@pytest.fixture
def handoff(tmp_path, monkeypatch):
    output = tmp_path / 'trade-bot-provider-test'
    source, runtime, checkout = output / 'source', output / 'runtime', tmp_path / 'installed'
    for path in (source, runtime, checkout):
        path.mkdir(parents=True)
    (checkout / 'account').write_bytes(b'original account unchanged')
    monkeypatch.setattr(checker, 'ROOT', source)
    monkeypatch.setattr(checker, 'LOCK', tmp_path / 'provider.lock')
    monkeypatch.setattr(checker.host, 'LOCK', tmp_path / 'host.lock')
    monkeypatch.setattr(checker.connected, 'private', lambda *args: None)
    monkeypatch.setattr(checker.candidate, 'source_identity', lambda p: HELPER if p == source else RELEASE)
    monkeypatch.setattr(checker.host.artifact, 'inputs', lambda p: 'c' * 64)
    artifact = {'release': RELEASE, 'image_id': IMAGE, 'application_manifest_sha256': 'e' * 64,
                'artifact_inputs_sha256': 'f' * 64, 'resources': checker.host.resources.limits(checker.host.resources.PAPER)}
    monkeypatch.setattr(checker.recovery, 'pinned_runtime', lambda *a: copy.deepcopy(artifact))
    monkeypatch.setattr(checker.host, 'idle', lambda p: None)
    monkeypatch.setattr(checker.host.resources, 'require_capacity', lambda p: None)
    calls, cleanup = [], []
    def config():
        calls.append('config')
        return {'/config/policy.json': 'f' * 64}
    monkeypatch.setattr(checker, 'configuration', config)
    monkeypatch.setattr(checker, 'credential_identity', lambda: {'path': '/enrolled/model_key', 'inode': 1})
    monkeypatch.setattr(checker.connected.h, 'docker', lambda *a, **k: cleanup.append(a))
    catalog, inputs = tmp_path / 'catalog', tmp_path / 'inputs'
    for directory in (catalog, inputs):
        directory.mkdir()
    for name in ('report.json', 'contracts.json', 'quotes-1.json', 'quotes-2.json', 'quotes-3.json'):
        (catalog / name).write_text('{}')
    for name in ['report.json', *[f'sample-{i}-{s}.json' for i in range(1, 4) for s in ('plan', 'capture', 'result')]]:
        (inputs / name).write_text('{}')
    values = {'window': {'status': 'WINDOW_OPEN', 'target_session': '2026-10-28'},
              'catalog': {'status': 'CATALOG_CAPTURED', 'evidence_directory': str(catalog)},
              'inputs': {'status': 'INPUTS_OBSERVED', 'evidence_directory': str(inputs)},
              'model': {'version': 'paper-model-metadata-v1', 'status': 'MODEL_METADATA_AUTHENTICATED',
                        'authentication': 'METADATA_AUTHENTICATED', 'metadata_requests': 1,
                        'structured_response_capability': 'UNVERIFIED'},
              'proof': {'version': 'paper-provider-proof-v1', 'status': 'RAW_INPUTS_REPLAY_VERIFIED',
                  'target_session': '2026-10-28', 'report_sha256': checker.recovery.sha(inputs / 'report.json'),
                  'last_checked_at': AT.isoformat(), 'session_open': AT.replace(hour=13, minute=30).isoformat(),
                  'session_close': AT.replace(hour=20, minute=0).isoformat(), 'verified_samples': 3,
                  'provider_calls': False, 'live_enabled': False, 'trading_ready': False}}
    def window(*args):
        calls.append('window')
        return values['window']
    def provider(operation, target, image, release, **kwargs):
        assert (target, image, release) == ('2026-10-28', IMAGE, RELEASE)
        stage = 'catalog' if operation == 'capture-session' else 'inputs'
        calls.append(stage)
        return values[stage]
    def replay(*args):
        calls.append('proof')
        return values['proof']
    def model_check(output, record):
        calls.append('model')
        record['model_credential_identity'] = checker.credential_identity()
        return values['model']
    monkeypatch.setattr(checker.preflight, 'market_window', window)
    monkeypatch.setattr(checker.preflight, 'provider', provider)
    monkeypatch.setattr(checker, 'replay', replay)
    monkeypatch.setattr(checker, 'model_check', model_check)
    record = {'version': 'paper-provider-check-v1', 'status': 'CREATED', 'release': RELEASE,
              'harness_release': HELPER, 'image_id': IMAGE, 'artifact': artifact,
              'runtime_checkout': str(runtime), 'source_inputs_sha256': 'c' * 64,
              'checkout': str(checkout), 'target_session': '2026-10-28', 'unit': output.name + '.service',
              'stages': [], 'active_stage': None, 'live_enabled': False, 'daily_paper_resumed': False,
              'full_release_qualified': False, 'trading_ready': False, 'owner_modified': False,
              'model_calls': 0, 'orders_submitted': 0, 'model_authentication': 'UNVERIFIED',
              'structured_response_capability': 'UNVERIFIED', 'metadata_requests': 0,
              'sustained_freshness': 'UNVERIFIED', 'entitlement': 'UNKNOWN', 'connected_health': 'UNVERIFIED'}
    checker.host.save(output / 'provider.json', record)
    return output, values, calls, cleanup, checkout


@pytest.mark.parametrize('failure', [None, 'window', 'catalog', 'inputs', 'model'])
def test_bounded_provider_stages_stop_before_following_work(handoff, failure):
    output, values, calls, cleanup, checkout = handoff
    if failure:
        values[failure]['status'] = 'NOT_TESTED' if failure == 'window' else 'INPUTS_UNAVAILABLE'
    result = checker.worker(output)
    assert result['status'] == (checker.SUCCESS if failure is None else 'NOT_TESTED' if failure == 'window' else 'BLOCKED')
    expected = ['window', 'catalog', 'inputs', 'proof', 'model']
    assert [c for c in calls if c != 'config'] == (expected if failure is None else expected[:expected.index(failure) + 1])
    if failure == 'window':
        assert calls == ['window']  # No config/auth read when target session is closed.
    assert (checkout / 'account').read_bytes() == b'original account unchanged'
    assert result['connected_health'] == 'UNVERIFIED'
    assert cleanup == [('rm', '--force', output.name + suffix) for suffix in ('-window', '-proof', '-model')]
    with pytest.raises(ValueError, match='NO_REPLAY'):
        checker.worker(output)
    if failure is None:
        checked = checker.status(output)
        assert checked['status'] == checker.SUCCESS and checked['historical_observation_verified']


@pytest.mark.parametrize('damage', ['raw', 'missing_raw', 'extra_raw', 'proof', 'stage', 'config', 'image', 'source', 'model'])
def test_completed_receipt_revalidates_every_bound_input(handoff, monkeypatch, damage):
    output, _, _, _, _ = handoff
    result = checker.worker(output)
    if damage in ('raw', 'missing_raw', 'extra_raw'):
        path = Path(result['inputs']) / ('other.json' if damage == 'extra_raw' else 'sample-1-capture.json')
        path.unlink() if damage == 'missing_raw' else path.write_text('{"changed": true}')
    elif damage in ('proof', 'stage'):
        (output / ('proof.json' if damage == 'proof' else 'catalog.json')).write_text('{}')
    elif damage == 'config':
        monkeypatch.setattr(checker, 'configuration', dict)
    elif damage == 'image':
        monkeypatch.setattr(checker.recovery, 'pinned_runtime', lambda *a: {})
    elif damage == 'source':
        monkeypatch.setattr(checker.host.artifact, 'inputs', lambda *a: 'changed')
    else:
        result['model_authentication'] = 'VERIFIED'
        checker.host.save(output / 'provider.json', result)
    assert checker.status(output)['status'] == 'INCOMPLETE'


@pytest.mark.parametrize('seconds,expected', [(0, 'CURRENT_SESSION_DIAGNOSTIC'), (300, 'CURRENT_SESSION_DIAGNOSTIC'),
                                           (-1, 'STALE'), (301, 'STALE'), (86400, 'STALE')])
def test_historical_observation_is_separate_from_current_diagnostic_recency(seconds, expected):
    value = {'last_checked_at': AT.isoformat(), 'session_open': (AT - timedelta(hours=1)).isoformat(),
             'session_close': (AT + timedelta(hours=5)).isoformat()}
    assert checker.freshness(value, AT + timedelta(seconds=seconds))['receipt_freshness'] == expected


@pytest.mark.parametrize('failure', [None, 'timeout', 'bad_report'])
def test_same_image_raw_replay_has_no_network_or_auth_owner_model_mount(tmp_path, monkeypatch, failure):
    output = tmp_path / 'trade-bot-provider-test'
    record = {'catalog': '/catalog-source', 'inputs': '/inputs-source',
              'image_id': IMAGE, 'target_session': '2026-10-28'}
    calls = []
    def docker(*args, **kwargs):
        calls.append((args, kwargs))
        if args[0] == 'run':
            if failure == 'timeout':
                raise subprocess.TimeoutExpired('docker', 60)
            value = {'version': 'paper-provider-proof-v1', 'status': 'RAW_INPUTS_REPLAY_VERIFIED',
                     'target_session': '2026-10-28', 'verified_samples': 3, 'live_enabled': False,
                     'provider_calls': failure == 'bad_report', 'trading_ready': False}
            return subprocess.CompletedProcess(args, 0, json.dumps(value), '')
        return subprocess.CompletedProcess(args, 0, '', '')
    monkeypatch.setattr(checker.connected.h, 'docker', docker)
    if failure:
        with pytest.raises((subprocess.TimeoutExpired, ValueError)):
            checker.replay(output, record)
    else:
        assert checker.replay(output, record)['status'] == 'RAW_INPUTS_REPLAY_VERIFIED'
    args, kwargs = calls[0]
    assert args[args.index('--network') + 1] == 'none' and kwargs['timeout'] == 60
    assert IMAGE in args and 'python' in args and '-I' in args
    mounts = [a for a in args if a.startswith('type=bind')]
    assert len(mounts) == 5 and all(a.endswith(',readonly') for a in mounts)
    assert all('/auth' not in a and '/owner' not in a and 'model_key' not in a for a in mounts)
    assert calls[-1][0] == ('rm', '--force', output.name + '-proof')


@pytest.mark.parametrize('lost_response', [False, True])
@pytest.mark.parametrize('installed_helper', [False, True])
def test_start_retains_exact_runtime_and_helper_without_build_or_checkout_mutation(tmp_path, monkeypatch, lost_response, installed_helper):
    module = load('paper-provider-check')
    source, runtime, installed, evidence = [tmp_path / n for n in ('helper', 'runtime', 'installed', 'evidence')]
    for directory in (source, runtime, installed):
        directory.mkdir()
    (installed / 'account').write_bytes(b'original')
    monkeypatch.setattr(module, 'ROOT', source)
    monkeypatch.setattr(module, 'LOCK', tmp_path / 'provider.lock')
    monkeypatch.setattr(module.host, 'LOCK', tmp_path / 'host.lock')
    monkeypatch.setattr(module.host, 'EVIDENCE', evidence)
    monkeypatch.setattr(module.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(module.connected, 'private', lambda *a: None)
    monkeypatch.setattr(module.candidate, 'source_identity',
                        lambda p: HELPER if p == source or (installed_helper and p == installed) else RELEASE)
    monkeypatch.setattr(module.host.artifact, 'inputs', lambda p: 'e' * 64)
    monkeypatch.setattr(module.recovery, 'pinned_runtime', lambda *a: {'release': RELEASE, 'image_id': IMAGE})
    monkeypatch.setattr(module.host, 'idle', lambda p: None)
    monkeypatch.setattr(module.host.resources, 'require_capacity', lambda p: None)
    monkeypatch.delenv(module.host.artifact.PIN_ENV, raising=False)
    calls = []
    def command(args):
        calls.append(args)
        if args[0] == 'systemd-run' and lost_response:
            raise ValueError('lost acknowledgement')
        return ''
    monkeypatch.setattr(module.host, 'command', command)
    result = module.start(installed, '2026-10-28', runtime_checkout=runtime, image_id=IMAGE)
    assert result['status'] == ('LAUNCH_UNCONFIRMED' if lost_response else 'STARTED')
    output = Path(result['evidence_directory'])
    record = json.loads((output / 'provider.json').read_text())
    assert record['image_id'] == IMAGE and record['harness_release'] == HELPER and record['release'] == RELEASE
    assert record['status'] == 'CREATED'
    assert calls[0][-2:] == [HELPER if installed_helper else RELEASE, HELPER]
    worktrees = [c for c in calls if 'worktree' in c]
    assert [c[-1] for c in worktrees] == [HELPER, RELEASE]
    assert str(output / 'source') in worktrees[0] and str(output / 'runtime') in worktrees[1]
    assert '--property=RuntimeMaxSec=780' in calls[-1]
    assert '--property=KillMode=mixed' in calls[-1]
    assert not any('build' in c or 'switch' in c for c in calls)
    assert (installed / 'account').read_bytes() == b'original'


def test_explicit_image_conflict_stops_before_any_host_work(tmp_path, monkeypatch):
    monkeypatch.setattr(checker.os, 'geteuid', lambda: 0)
    monkeypatch.setenv(checker.host.artifact.PIN_ENV, 'sha256:' + 'c' * 64)
    monkeypatch.setattr(checker.host, 'command', lambda *a: pytest.fail('Unexpected host command'))
    with pytest.raises(ValueError, match='IMAGE_SELECTION'):
        checker.start(tmp_path, '2026-10-28', runtime_checkout=tmp_path, image_id=IMAGE)


def test_execute_uses_synchronous_retained_worker_without_nested_systemd(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(checker, 'start', lambda *a, **k: calls.append((a, k)) or {'status': 'NOT_TESTED'})
    assert checker.execute(tmp_path, '2026-10-28', runtime_checkout=tmp_path, image_id=IMAGE)['status'] == 'NOT_TESTED'
    assert calls == [((tmp_path, '2026-10-28'), {'runtime_checkout': tmp_path, 'image_id': IMAGE, 'detached': False})]


@pytest.mark.parametrize('outcome', ['success', 'unavailable', 'timeout', 'unsafe_report', 'rotated_key'])
def test_model_host_stage_only_mounts_frozen_config_and_existing_key(tmp_path, monkeypatch, outcome):
    output, record = tmp_path / 'trade-bot-provider-test', {'image_id': IMAGE}
    identity = {'path': '/etc/trade-bot-connected/model_key', 'inode': 7}
    identity_calls = []
    def credential():
        identity_calls.append(1)
        return identity | {'inode': 8 if outcome == 'rotated_key' and len(identity_calls) > 1 else 7}
    monkeypatch.setattr(checker, 'credential_identity', credential)
    calls = []
    def docker(*args, **kwargs):
        calls.append((args, kwargs))
        if args[0] == 'run':
            if outcome == 'timeout':
                raise subprocess.TimeoutExpired('docker', 45, output='PRIVATE_PROVIDER_OUTPUT')
            unavailable = outcome == 'unavailable'
            value = {'version': 'paper-model-metadata-v1', 'status': 'MODEL_METADATA_UNAVAILABLE' if unavailable
                     else 'MODEL_METADATA_AUTHENTICATED', 'authentication': 'UNVERIFIED' if unavailable
                     else 'METADATA_AUTHENTICATED', 'structured_response_capability': 'UNVERIFIED',
                     'metadata_requests': 1, 'model_calls': 0, 'orders_submitted': 0, 'generated_tokens': 0,
                     'owner_modified': False, 'live_enabled': outcome == 'unsafe_report', 'trading_ready': False}
            return subprocess.CompletedProcess(args, 1 if unavailable else 0, json.dumps(value), '')
        return subprocess.CompletedProcess(args, 0, '', '')
    monkeypatch.setattr(checker.connected.h, 'docker', docker)
    if outcome in ('unsafe_report', 'rotated_key'):
        with pytest.raises(ValueError):
            checker.model_check(output, record)
    else:
        result = checker.model_check(output, record)
        assert result['status'] == ('MODEL_METADATA_AUTHENTICATED' if outcome == 'success' else 'MODEL_METADATA_UNAVAILABLE')
        assert 'PRIVATE_PROVIDER_OUTPUT' not in json.dumps(result)
    args, kwargs = calls[0]
    assert args[args.index('--network') + 1] == 'bridge' and kwargs['timeout'] == 45
    mounts = [v for v in args if v.startswith('type=bind')]
    assert len(mounts) == 3 and all(v.endswith(',readonly') for v in mounts)
    assert any('dst=/run/secrets/model,readonly' in v for v in mounts)
    assert all('/owner' not in v and '/auth' not in v and 'operator' not in v for v in mounts)
    assert record['model_credential_identity'] == identity
    assert calls[-1][0] == ('rm', '--force', output.name + '-model')


def test_provider_signal_retains_receipt_and_performs_only_owned_cleanup(handoff, monkeypatch):
    output, _, calls, cleanup, _ = handoff
    def terminate(*args, **kwargs):
        os.kill(os.getpid(), signal.SIGTERM)
    monkeypatch.setattr(checker.preflight, 'market_window', terminate)
    previous = signal.getsignal(signal.SIGTERM)
    with pytest.raises(KeyboardInterrupt):
        checker.worker(output)
    record = json.loads((output / 'provider.json').read_text())
    assert record['status'] == 'INTERRUPTED'
    assert record['reason'] == 'CONTROLLER_SIGNAL:SIGTERM'
    assert record['stages'] == [] and calls == []
    assert [args[:3] for args in cleanup] == [
        ('rm', '--force', output.name + suffix) for suffix in ('-window', '-proof', '-model')]
    assert signal.getsignal(signal.SIGTERM) == previous
    before = (output / 'provider.json').read_bytes()
    with pytest.raises(ValueError, match='NO_REPLAY'):
        checker.worker(output)
    assert (output / 'provider.json').read_bytes() == before


def test_credential_rotation_invalidates_completed_provider_receipt(handoff, monkeypatch):
    output, _, _, _, _ = handoff
    assert checker.worker(output)['status'] == checker.SUCCESS
    monkeypatch.setattr(checker, 'credential_identity', lambda: {'path': '/enrolled/model_key', 'inode': 2})
    assert checker.status(output)['status'] == 'INCOMPLETE'
