"""Release readiness requires the complete, current, matching evidence graph."""
import copy
import importlib.util
import json
import os
import signal
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest

spec = importlib.util.spec_from_file_location('release_gate_test',
                                             Path(__file__).parents[1] / 'scripts/paper-release-gate.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def write(path, value):
    path.write_text(json.dumps(value))


@pytest.fixture
def duration(tmp_path, monkeypatch):
    output, series, runtime = [tmp_path / name for name in ('duration', 'series', 'runtime')]
    for path in (output, series, runtime): path.mkdir()
    artifact = {'version': 'paper-soak-host-v4', 'artifact_kind': m.host.artifact.KIND,
                'release': 'a' * 40, 'image_id': 'sha256:' + 'b' * 64,
                'application_manifest_sha256': 'c' * 64, 'artifact_inputs_sha256': 'd' * 64,
                'resources': m.host.resources.limits(m.host.resources.PAPER)}
    receipt = artifact | {'profile': 'duration', 'activity_profile': m.host.ACTIVITY_PROFILE,
                         'qualification_sha256': 'e' * 64,
                         'duration_prerequisites': {'candidate': '/candidate', 'reporting': '/reporting',
                             'stages': [{'stage': 'entry-repeat', 'status': 'ENTRY_SERIES_PASSED',
                                         'evidence_directory': str(series)}]}}
    write(output / 'host.json', receipt)
    result = {'status': 'PASSED', 'worker': {'Status': 'exited', 'Running': False,
               'ExitCode': 0, 'OOMKilled': False}, 'restart_count': 0}
    calls = []
    monkeypatch.setattr(m.recovery, 'pinned_runtime', lambda *a: artifact)
    monkeypatch.setattr(m.host, 'status', lambda *a: result)
    monkeypatch.setattr(m.host, 'bound_manifest', lambda *a: calls.append('manifest'))
    monkeypatch.setattr(m.host, 'verify_duration_prerequisites', lambda *a: calls.append('prerequisites'))
    monkeypatch.setattr(m.host, 'pinned_terminal', lambda *a: calls.append('terminal') or True)
    monkeypatch.setattr(m.host, 'qualify', lambda *a: calls.append('qualify') or dict(result, status='PASSED'))
    return SimpleNamespace(output=output, series=series, runtime=runtime, artifact=artifact,
                           receipt=receipt, result=result, calls=calls)


def test_duration_uses_exact_passed_history_reporting_and_terminal_evidence(duration):
    d = duration
    value = m.duration_evidence(d.output, d.runtime, d.artifact['image_id'], allow_qualification=True)
    assert value['series_evidence'] == str(d.series)
    assert value['artifact'] == d.artifact
    assert d.calls == ['manifest', 'prerequisites', 'terminal']


@pytest.mark.parametrize('field,value', [('profile', 'entry'), ('activity_profile', None),
    ('image_id', 'sha256:' + '9' * 64), ('artifact_inputs_sha256', '9' * 64),
    ('application_manifest_sha256', '9' * 64), ('release', '9' * 40), ('resources', {})])
def test_duration_cannot_transfer_a_weaker_or_foreign_pass(duration, field, value):
    d = duration
    write(d.output / 'host.json', d.receipt | {field: value})
    with pytest.raises(ValueError, match='MATCHING_ACTIVITY_DURATION_REQUIRED'):
        m.duration_evidence(d.output, d.runtime, d.artifact['image_id'], allow_qualification=True)
    assert not d.calls


@pytest.mark.parametrize('change', ['running', 'exit', 'oom', 'restart', 'failed'])
def test_running_or_failed_duration_never_restarts_or_enters_qualification(duration, change):
    d = duration
    if change == 'running': d.result['worker'].update(Status='running', Running=True)
    elif change == 'exit': d.result['worker']['ExitCode'] = 1
    elif change == 'oom': d.result['worker']['OOMKilled'] = True
    elif change == 'restart': d.result['restart_count'] = 1
    else: d.result['status'] = 'FAILED'
    with pytest.raises(ValueError):
        m.duration_evidence(d.output, d.runtime, d.artifact['image_id'], allow_qualification=True)
    assert 'qualify' not in d.calls


def test_only_stopped_incomplete_duration_can_be_sealed(duration):
    d = duration
    d.result['status'] = 'INCOMPLETE'
    m.duration_evidence(d.output, d.runtime, d.artifact['image_id'], allow_qualification=True)
    assert d.calls == ['qualify', 'manifest', 'prerequisites', 'terminal']
    d.calls.clear()
    with pytest.raises(ValueError, match='VERIFIED_DURATION_REQUIRED'):
        m.duration_evidence(d.output, d.runtime, d.artifact['image_id'])
    assert not d.calls


def test_duration_without_current_terminal_file_binding_is_rejected(duration, monkeypatch):
    monkeypatch.setattr(m.host, 'pinned_terminal', lambda *a: False)
    with pytest.raises(ValueError, match='DURATION_TERMINAL_PROOF_REQUIRED'):
        m.duration_evidence(duration.output, duration.runtime, duration.artifact['image_id'])


@pytest.fixture
def graph(tmp_path, monkeypatch):
    paths = {name: tmp_path / name for name in ('gate', 'helper', 'runtime', 'duration', 'series', 'image', 'migration', 'provider')}
    for path in paths.values(): path.mkdir()
    artifact = {'release': 'a' * 40, 'image_id': 'sha256:' + 'b' * 64,
                'application_manifest_sha256': 'c' * 64, 'artifact_inputs_sha256': 'd' * 64,
                'resources': m.host.resources.limits(m.host.resources.PAPER)}
    duration = {'artifact': artifact, 'duration_evidence': str(paths['duration']),
                'duration_receipt_sha256': 'e' * 64, 'duration_qualification_sha256': 'f' * 64,
                'series_evidence': str(paths['series']), 'candidate_evidence': '/candidate',
                'reporting_evidence': '/reporter'}
    image = artifact | {'status': 'IMAGE_CHECK_PASSED', 'helper_release': '1' * 40,
                        'source_qualification': str(paths['series']), 'helper_binding': {'exact': True}}
    migration = artifact | {'status': 'MIGRATION_REHEARSAL_PASSED',
                            'result': {'source_identity': {'original': 'unchanged'}}}
    provider = artifact | {'status': 'PROVIDER_INPUTS_OBSERVED', 'target_session': '2026-12-08',
                           'configuration_sha256': {'policy.json': '2' * 64},
                           'model_authentication': 'METADATA_AUTHENTICATED',
                           'structured_response_capability': 'UNVERIFIED'}
    record = {'version': m.VERSION, 'status': m.PASSED, **m.BOUNDARIES,
              'release': artifact['release'], 'image_id': artifact['image_id'],
              'helper_release': '1' * 40, 'helper_inputs_sha256': '3' * 64,
              'target_session': '2026-12-08', 'duration_evidence': str(paths['duration']),
              'image_evidence': str(paths['image']), 'migration_evidence': str(paths['migration']),
              'provider_evidence': str(paths['provider']), 'runtime_checkout': str(paths['runtime']),
              'unit': paths['gate'].name + '.service'}
    calls = []
    monkeypatch.setattr(m, 'duration_evidence', lambda *a, **k: calls.append('duration') or copy.deepcopy(duration))
    monkeypatch.setattr(m.candidate, 'source_identity', lambda *a: '1' * 40)
    monkeypatch.setattr(m.host.artifact, 'inputs', lambda *a: '3' * 64)
    def image_verify(path, *, helper_root, runtime_root):
        assert path == paths['image']
        calls.append('image')
        return copy.deepcopy(image)
    def migration_verify(path, *, image_id, series_evidence, storage_profile):
        assert (path, image_id, series_evidence, storage_profile) == (
            paths['migration'], artifact['image_id'], paths['series'], 'row-checkpoint-v1')
        calls.append('migration')
        return copy.deepcopy(migration)
    modules = {'paper-image-check': SimpleNamespace(verify=image_verify),
               'paper-migration-check': SimpleNamespace(verify=migration_verify)}
    monkeypatch.setattr(m, 'module', modules.__getitem__)
    monkeypatch.setattr(m, 'verified_provider', lambda *a, **k: calls.append(('provider', k['require_current'])) or copy.deepcopy(provider))
    bundle = m.assemble(record, helper_root=paths['helper'], runtime_root=paths['runtime'])
    record.update(bundle=bundle, bundle_sha256=m.host.digest(bundle))
    write(paths['gate'] / 'gate.json', record)
    calls.clear()
    return SimpleNamespace(paths=paths, artifact=artifact, duration=duration, image=image,
                           migration=migration, provider=provider, record=record, calls=calls, modules=modules)


def test_complete_graph_binds_paused_installation_without_connected_or_live_claims(graph):
    g = graph
    value = m.verify(g.paths['gate'], helper_root=g.paths['helper'], runtime_root=g.paths['runtime'])
    assert value['target_session'] == '2026-12-08'
    assert value['series_evidence'] == str(g.paths['series'])
    assert value['supported_strategy'] == 'DEGEN' and value['supported_universe'] == ['SPY', 'QQQ']
    assert value['paused_installation_only'] and value['full_release_qualified'] is False
    assert value['live_enabled'] is False and value['connected_health'] == 'UNVERIFIED'
    assert value['model_authentication'] == 'METADATA_AUTHENTICATED'
    assert value['structured_response_capability'] == 'UNVERIFIED'
    assert g.calls == ['duration', 'image', 'migration', ('provider', True)]


@pytest.mark.parametrize('change', ['image', 'helper', 'manifest', 'series', 'migration', 'provider', 'session', 'configuration', 'source', 'duration'])
def test_every_foreign_or_changed_gate_source_invalidates_release(graph, change):
    g = graph
    if change == 'image': g.image['image_id'] = 'sha256:' + '9' * 64
    elif change == 'helper': g.image['helper_release'] = '9' * 40
    elif change == 'manifest': g.image['application_manifest_sha256'] = '9' * 64
    elif change == 'series': g.image['source_qualification'] = '/another-series'
    elif change == 'migration': g.migration['image_id'] = 'sha256:' + '9' * 64
    elif change == 'provider': g.provider['image_id'] = 'sha256:' + '9' * 64
    elif change == 'session': g.provider['target_session'] = '2026-12-07'
    elif change == 'configuration': g.provider['configuration_sha256']['policy.json'] = '9' * 64
    elif change == 'source': g.migration['result']['source_identity']['original'] = 'changed'
    else: g.duration['duration_receipt_sha256'] = '9' * 64
    with pytest.raises(ValueError):
        m.verify(g.paths['gate'], helper_root=g.paths['helper'], runtime_root=g.paths['runtime'])


@pytest.mark.parametrize('field,value', [('status', 'RUNNING'), ('live_enabled', True),
    ('full_release_qualified', True), ('connected_health', 'VERIFIED'), ('paused_installation_only', False),
    ('supported_strategy', 'ALL'), ('enrollment_modified', True)])
def test_a_pass_flag_cannot_expand_the_declared_release_scope(graph, field, value):
    g = graph
    write(g.paths['gate'] / 'gate.json', g.record | {field: value})
    with pytest.raises(ValueError, match='PASSED_PAPER_RELEASE_GATE_REQUIRED'):
        m.verify(g.paths['gate'], helper_root=g.paths['helper'], runtime_root=g.paths['runtime'])
    assert not g.calls


def test_bundle_tampering_and_new_helper_bytes_are_rejected(graph, monkeypatch):
    g = graph
    write(g.paths['gate'] / 'gate.json', g.record | {'bundle_sha256': '0' * 64})
    with pytest.raises(ValueError, match='RELEASE_GATE_EVIDENCE_CHANGED'):
        m.verify(g.paths['gate'], helper_root=g.paths['helper'], runtime_root=g.paths['runtime'])
    write(g.paths['gate'] / 'gate.json', g.record)
    monkeypatch.setattr(m.host.artifact, 'inputs', lambda *a: '9' * 64)
    with pytest.raises(ValueError, match='RELEASE_GATE_HELPER_CHANGED'):
        m.verify(g.paths['gate'], helper_root=g.paths['helper'], runtime_root=g.paths['runtime'])


def test_historical_reverification_does_not_silently_renew_provider_recency(graph):
    g = graph
    m.verify(g.paths['gate'], helper_root=g.paths['helper'], runtime_root=g.paths['runtime'],
             require_current_provider=False)
    assert g.calls[-1] == ('provider', False)


def test_provider_adapter_checks_helper_runtime_and_current_session(tmp_path, monkeypatch):
    artifact = {'release': 'a' * 40, 'image_id': 'sha256:' + 'b' * 64}
    record = {'artifact': artifact, 'harness_release': 'c' * 40, 'image_id': artifact['image_id'],
              'source_inputs_sha256': 'd' * 64}
    write(tmp_path / 'provider.json', record)
    state = {'receipt_freshness': 'CURRENT_SESSION_DIAGNOSTIC'}
    proof = {'strategy': 'DEGEN', 'symbols': ['SPY', 'QQQ']}
    provider = SimpleNamespace(verify=lambda *a: proof, freshness=lambda *a: state)
    monkeypatch.setattr(m, 'module', lambda *a: provider)
    monkeypatch.setattr(m.recovery, 'pinned_runtime', lambda *a: artifact)
    monkeypatch.setattr(m.candidate, 'source_identity', lambda *a: 'c' * 40)
    monkeypatch.setattr(m.host.artifact, 'inputs', lambda *a: 'd' * 64)
    kwargs = dict(helper_root=tmp_path, runtime_root=tmp_path)
    assert m.verified_provider(tmp_path, require_current=True, **kwargs) == record
    state['receipt_freshness'] = 'STALE'
    with pytest.raises(ValueError, match='CURRENT_SESSION_PROVIDER_DIAGNOSTIC_REQUIRED'):
        m.verified_provider(tmp_path, require_current=True, **kwargs)
    assert m.verified_provider(tmp_path, require_current=False, **kwargs) == record
    proof['symbols'] = ['SPY']
    with pytest.raises(ValueError, match='MATCHING_PROVIDER_STRATEGY_SCOPE_REQUIRED'):
        m.verified_provider(tmp_path, require_current=False, **kwargs)
    proof['symbols'] = ['SPY', 'QQQ']
    monkeypatch.setattr(m.candidate, 'source_identity', lambda *a: '9' * 40)
    with pytest.raises(ValueError, match='MATCHING_PROVIDER_HELPER_AND_RUNTIME_REQUIRED'):
        m.verified_provider(tmp_path, require_current=False, **kwargs)


@pytest.mark.parametrize('provider_status', ['PROVIDER_INPUTS_OBSERVED', 'NOT_TESTED', 'FAILED'])
def test_worker_is_sequential_retains_offline_receipts_and_never_installs(graph, monkeypatch, provider_status):
    g = graph
    source = g.paths['gate'] / 'source'
    source.mkdir()
    monkeypatch.setattr(m, 'ROOT', source)
    record = {k: v for k, v in g.record.items() if k not in ('bundle', 'bundle_sha256', 'image_evidence', 'migration_evidence', 'provider_evidence')}
    record.update(status='CREATED', stages=[], checkout=str(g.paths['helper']))
    write(g.paths['gate'] / 'gate.json', record)
    monkeypatch.setattr(m, 'locked', nullcontext)
    monkeypatch.setattr(m.host, 'idle', lambda *a: None)
    operations = []
    g.modules['paper-image-check'].start = lambda *a: operations.append('image') or {'evidence_directory': str(g.paths['image'])}
    g.modules['paper-migration-check'].start = lambda *a, **k: operations.append('migration') or {'evidence_directory': str(g.paths['migration'])}
    monkeypatch.setattr(m, 'run_provider', lambda *a: operations.append('provider') or {
        'status': provider_status, 'reason': 'WINDOW_CLOSED' if provider_status == 'NOT_TESTED' else None,
        'evidence_directory': str(g.paths['provider'])})
    result = m.worker(g.paths['gate'])
    assert operations == ['image', 'migration', 'provider']
    assert result['image_evidence'] == str(g.paths['image']) and result['migration_evidence'] == str(g.paths['migration'])
    assert result['status'] == (m.PASSED if provider_status == 'PROVIDER_INPUTS_OBSERVED' else 'BLOCKED')
    assert result['live_enabled'] is False and result['enrollment_modified'] is False
    assert [s['stage'] for s in result['stages']] == ['duration', 'production-image', 'migration', 'provider']
    with pytest.raises(ValueError, match='NEW_RELEASE_GATE_ONLY_NO_REPLAY'):
        m.worker(g.paths['gate'])


def test_worker_fails_before_provider_when_migration_cannot_be_verified(graph, monkeypatch):
    g = graph
    source = g.paths['gate'] / 'source'; source.mkdir()
    monkeypatch.setattr(m, 'ROOT', source)
    write(g.paths['gate'] / 'gate.json', g.record | {'status': 'CREATED', 'stages': [], 'checkout': str(g.paths['helper'])})
    monkeypatch.setattr(m, 'locked', nullcontext)
    monkeypatch.setattr(m.host, 'idle', lambda *a: None)
    def failed(*a, **k): raise ValueError('ORIGINAL_OWNER_CHANGED')
    g.modules['paper-migration-check'].verify = failed
    monkeypatch.setattr(m, 'run_provider', lambda *a: pytest.fail('Provider called after migration failure'))
    result = m.worker(g.paths['gate'])
    assert result['status'] == 'FAILED' and result['reason'] == 'ORIGINAL_OWNER_CHANGED'


def test_release_gate_retains_signal_without_advancing_or_replaying(graph, monkeypatch):
    g = graph
    source = g.paths['gate'] / 'source'
    source.mkdir()
    monkeypatch.setattr(m, 'ROOT', source)
    write(g.paths['gate'] / 'gate.json', g.record | {'status': 'CREATED', 'stages': [],
                                                  'checkout': str(g.paths['helper'])})
    monkeypatch.setattr(m, 'locked', nullcontext)
    monkeypatch.setattr(m.host, 'idle', lambda *a: None)
    def terminate(*args, **kwargs):
        os.kill(os.getpid(), signal.SIGTERM)
    monkeypatch.setattr(m, 'duration_evidence', terminate)
    previous = signal.getsignal(signal.SIGTERM)
    result = m.worker(g.paths['gate'])
    assert result['status'] == 'INTERRUPTED'
    assert result['reason'] == 'CONTROLLER_SIGNAL:SIGTERM'
    assert result['stages'] == [] and result['active_stage'] == 'duration'
    assert signal.getsignal(signal.SIGTERM) == previous
    before = (g.paths['gate'] / 'gate.json').read_bytes()
    with pytest.raises(ValueError, match='NO_REPLAY'):
        m.worker(g.paths['gate'])
    assert (g.paths['gate'] / 'gate.json').read_bytes() == before


def test_start_refuses_to_overlap_running_duration_before_creating_any_work(tmp_path, monkeypatch):
    monkeypatch.setattr(m.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(m.candidate, 'source_identity', lambda *a: 'a' * 40)
    monkeypatch.setattr(m.recovery, 'pinned_runtime', lambda *a: {'release': 'a' * 40})
    calls = []
    monkeypatch.setattr(m.host, 'command', lambda args: calls.append(args) or '')
    monkeypatch.setattr(m.host, 'status', lambda *a: {'status': 'RUNNING', 'worker': {'Status': 'running', 'Running': True}})
    with pytest.raises(ValueError, match='DURATION_STILL_RUNNING_OR_UNAVAILABLE'):
        m.start(tmp_path, '2026-12-08', duration=tmp_path, runtime_checkout=tmp_path,
                image_id='sha256:' + 'b' * 64)
    assert len(calls) == 2 and all(c[-4:-2] == ['merge-base', '--is-ancestor'] for c in calls)
    assert not list(tmp_path.iterdir())


def test_release_controller_uses_its_own_lock_without_nesting_host_lock(graph, monkeypatch):
    g = graph
    source = g.paths['gate'] / 'source'; source.mkdir()
    monkeypatch.setattr(m, 'ROOT', source)
    write(g.paths['gate'] / 'gate.json', g.record | {'status': 'CREATED', 'stages': [], 'checkout': str(g.paths['helper'])})
    from contextlib import contextmanager
    held = []
    @contextmanager
    def controller_lock():
        held.append(m.LOCK)
        try: yield
        finally: held.pop()
    monkeypatch.setattr(m, 'locked', controller_lock)
    monkeypatch.setattr(m.host, 'idle', lambda *a: None)
    def provider(*a):
        assert held == [m.LOCK] and m.LOCK != m.host.LOCK
        return {'status': 'NOT_TESTED', 'reason': 'WINDOW_CLOSED', 'evidence_directory': str(g.paths['provider'])}
    monkeypatch.setattr(m, 'run_provider', provider)
    result = m.worker(g.paths['gate'])
    assert result['status'] == 'BLOCKED' and not held


def test_worker_reuses_verified_offline_gates_and_only_repeats_provider(graph, monkeypatch):
    g = graph
    source = g.paths['gate'] / 'source'; source.mkdir()
    monkeypatch.setattr(m, 'ROOT', source)
    write(g.paths['gate'] / 'gate.json', g.record | {'status': 'CREATED', 'stages': [], 'checkout': str(g.paths['helper'])})
    monkeypatch.setattr(m, 'locked', nullcontext)
    monkeypatch.setattr(m.host, 'idle', lambda *a: None)
    for name in ('paper-image-check', 'paper-migration-check'):
        g.modules[name].start = lambda *a, **k: pytest.fail('Existing offline result rerun')
    monkeypatch.setattr(m, 'run_provider', lambda *a: {'status': 'PROVIDER_INPUTS_OBSERVED',
                         'evidence_directory': str(g.paths['provider'])})
    result = m.worker(g.paths['gate'])
    assert result['status'] == m.PASSED
    assert 'image' in g.calls and 'migration' in g.calls


def test_historical_gate_status_does_not_misreport_expired_provider_as_installable(graph, monkeypatch):
    g = graph
    g.modules['paper-provider-check'] = SimpleNamespace(status=lambda *a: {'receipt_freshness': 'STALE'})
    value = m.status(g.paths['gate'])
    assert value['status'] == m.PASSED and value['historical_gate_verified'] is True
    assert value['paused_installation_current'] is False
    assert value['provider_receipt_freshness'] == 'STALE'
    assert g.calls[-1] == ('provider', False)


@pytest.mark.parametrize('missing', [False, True])
def test_failed_duration_status_exposes_cause_without_replaying_or_relabeling(graph, monkeypatch, missing):
    g = graph
    record = g.record | {'status': 'FAILED', 'active_stage': 'duration',
                         'reason': 'STOPPED_SUCCESSFUL_DURATION_REQUIRED'}
    write(g.paths['gate'] / 'gate.json', record)
    before = (g.paths['gate'] / 'gate.json').read_bytes()
    def observed(path):
        assert path == g.paths['duration']
        if missing:
            raise ValueError('PRIVATE_PROVIDER_MESSAGE_MUST_NOT_ESCAPE')
        return {'status': 'FAILED', 'reason': 'SOAK_EXIT_OR_ASSERTION_FAILURE',
                'worker': {'ExitCode': 1}, 'progress': {'failure': 'ACTIVITY_SCHEDULED_ROUND_TRIP_MISSING'}}
    monkeypatch.setattr(m.host, 'status', observed)
    monkeypatch.setattr(m.host, 'qualify', lambda *a: pytest.fail('Qualification on status'))
    monkeypatch.setattr(m, 'worker', lambda *a: pytest.fail('Replayed workload'))
    result = m.status(g.paths['gate'])
    assert result['status'] == 'FAILED' and result['reason'] == record['reason']
    assert (g.paths['gate'] / 'gate.json').read_bytes() == before
    if missing:
        assert result['duration_result'] == {'status': 'UNAVAILABLE', 'error_class': 'ValueError'}
    else:
        assert result['duration_result']['progress']['failure'] == 'ACTIVITY_SCHEDULED_ROUND_TRIP_MISSING'


def test_completed_gate_uses_retained_runtime_if_installer_has_no_runtime_worktree(graph):
    g = graph
    value = m.verify(g.paths['gate'], helper_root=g.paths['helper'])
    assert value == g.record['bundle']


@pytest.fixture
def offline(graph, monkeypatch):
    g = graph
    output = g.paths['gate']
    for child in ('source', 'runtime'):
        (output / child).mkdir()
    monkeypatch.setattr(m, 'ROOT', output / 'source')
    g.migration['result'].update(credentials_opened=False, execution_authority=False)
    g.record = {k: v for k, v in g.record.items() if k not in
                ('bundle', 'bundle_sha256', 'provider_evidence', 'image_evidence', 'migration_evidence')}
    g.record.update(status='CREATED', offline_only=True, target_session=None, stages=[],
                    offline_pin=g.duration['duration_qualification_sha256'], evidence_directory=str(output),
                    runtime_checkout=str(output / 'runtime'), checkout=str(g.paths['helper']))
    write(output / 'gate.json', g.record)
    g.operations = []
    monkeypatch.setattr(m, 'locked', nullcontext)
    monkeypatch.setattr(m.host, 'idle', lambda *a: None)
    monkeypatch.setattr(m, 'offline_capacity', lambda: g.calls.append('capacity'))
    def provider(*args, **kwargs):
        g.operations.append('provider')
        raise AssertionError('Provider stage reached')
    monkeypatch.setattr(m, 'run_provider', provider)
    monkeypatch.setattr(m, 'verified_provider', provider)
    g.modules['paper-image-check'].start = lambda *a: g.operations.append('image') or {
        'evidence_directory': str(g.paths['image'])}
    def migrate(series, checkout, **kwargs):
        assert series == g.paths['series'] and checkout == g.paths['helper']
        assert kwargs == {'read_auth': False, 'storage_profile': 'row-checkpoint-v1'}
        g.operations.append('copy')
        return {'evidence_directory': str(g.paths['migration'])}
    g.modules['paper-migration-check'].start = migrate
    duration = m.duration_evidence
    def existing_only(*a, **kwargs):
        assert kwargs.get('allow_qualification', False) is False
        return duration(*a, **kwargs)
    monkeypatch.setattr(m, 'duration_evidence', existing_only)
    return g


def test_offline_stops_after_copy_and_cannot_install_or_replay(offline):
    g = offline
    output = g.paths['gate']
    with pytest.raises(ValueError, match='RELEASE_WORKER_MODE_MISMATCH'):
        m.worker(output)
    result = m.worker(output, offline_only=True)
    assert result['status'] == m.OFFLINE_PASSED
    assert result['offline_receipts']['duration_qualification_sha256'] == g.record['offline_pin']
    assert result['offline_receipts']['migration_receipt_sha256'] == m.host.digest(g.migration)
    assert 'provider_evidence' not in result and 'bundle' not in result
    assert g.calls.count('capacity') == 3
    assert all(result[k] == v for k, v in m.BOUNDARIES.items())
    assert m.status(output)['offline_verified'] is True
    with pytest.raises(ValueError, match='PASSED_PAPER_RELEASE_GATE_REQUIRED'):
        m.verify(output, helper_root=m.ROOT)
    with pytest.raises(ValueError, match='PROVIDER_STAGE_REQUIRED'):
        m.assemble(result, helper_root=m.ROOT, runtime_root=output / 'runtime')
    with pytest.raises(ValueError, match='NO_REPLAY'):
        m.worker(output, offline_only=True)
    assert g.operations == ['image', 'copy']


@pytest.mark.parametrize('defect', ['target', 'runtime', 'live', 'provider', 'pin', 'image', 'helper',
                                    'credentials', 'authority', 'auth'])
def test_offline_stops_at_first_invalid_stage(offline, defect):
    g = offline
    output = g.paths['gate']
    changes = {'target': {'target_session': '2026-12-21'}, 'runtime': {'runtime_checkout': '/other'},
               'live': {'live_enabled': True}, 'provider': {'provider_evidence': '/other'}}
    if defect in changes:
        write(output / 'gate.json', g.record | changes[defect])
        with pytest.raises(ValueError, match='RELEASE_WORKER_MODE_MISMATCH'):
            m.worker(output, offline_only=True)
        assert not g.operations
        return
    if defect == 'pin':
        g.duration['duration_qualification_sha256'] = '0' * 64
    elif defect == 'image':
        g.image['image_id'] = 'sha256:' + '0' * 64
    elif defect == 'helper':
        g.image['helper_release'] = '0' * 40
    elif defect == 'credentials':
        g.migration['result']['credentials_opened'] = True
    elif defect == 'authority':
        g.migration['result'].pop('execution_authority')
    else:
        g.migration['read_auth'] = {}
    result = m.worker(output, offline_only=True)
    assert result['status'] == 'FAILED' and 'offline_receipts' not in result
    assert g.operations == {'pin': [], 'image': ['image'], 'helper': ['image']}.get(defect, ['image', 'copy'])


@pytest.mark.parametrize('defect', ['owner', 'pin', 'receipt', 'stages', 'runtime', 'provider'])
def test_offline_status_rebuilds_proof_without_launch(offline, defect):
    g = offline
    output = g.paths['gate']
    result = m.worker(output, offline_only=True)
    assert result['status'] == m.OFFLINE_PASSED
    if defect == 'owner':
        g.migration['result']['source_identity'] = {'original': 'changed'}
    elif defect == 'pin':
        g.duration['duration_qualification_sha256'] = '9' * 64
    elif defect == 'receipt':
        result['offline_receipts']['image_receipt_sha256'] = '9' * 64
    elif defect == 'stages':
        result['stages'].reverse()
    elif defect == 'runtime':
        result['runtime_checkout'] = str(g.paths['runtime'])
    else:
        result['provider_evidence'] = '/other'
    write(output / 'gate.json', result)
    assert m.status(output)['status'] == 'INCOMPLETE'
    assert g.operations == ['image', 'copy']


def test_offline_capacity_uses_controller_limit_and_release_forecast(graph, monkeypatch):
    window = {'observed_usec': 10, 'next_upgrade_usec': 10 + m.CONTROLLER_SECONDS * 1_000_000}
    graph.modules['paper-follow'] = SimpleNamespace(upgrade_window=lambda: window)
    forecast = {}
    def space(root, stage):
        assert root == m.host.EVIDENCE and stage == 'release'
        return forecast
    monkeypatch.setattr(m.candidate, 'pinned_storage', space)
    with pytest.raises(ValueError, match='UPGRADE_OVERLAPS'):
        m.offline_capacity()
    window['next_upgrade_usec'] += 1
    with pytest.raises(ValueError, match='STORAGE_REQUIRED'):
        m.offline_capacity()
    forecast['status'] = 'SCENARIO_FITS'
    m.offline_capacity()


def test_offline_terminal_receipt_arriving_during_status_wins(offline, monkeypatch):
    output = offline.paths['gate']
    def command(args):
        assert args[0] == 'systemctl'
        m.worker(output, offline_only=True)
        return 'inactive'
    monkeypatch.setattr(m.host, 'command', command)
    assert m.status(output)['offline_verified'] is True


def test_offline_r3_launch_poll_and_reconnect_once(offline, monkeypatch, tmp_path):
    g = offline
    helper = m.ROOT
    docs = helper / 'docs'
    docs.mkdir()
    prior = tmp_path / 'prior'
    audit = prior / 'stopped-cost-audit-v1'
    audit.mkdir(parents=True)
    duration, checkout = g.paths['duration'], g.paths['helper']
    original = dict(g.record, evidence_directory=str(prior), runtime_checkout=str(g.paths['runtime']))
    write(docs / 'PAPER_DURATION_R3_HOST_20261219.json', original)
    qualification = {'status': 'STOPPED_TIMING_VERIFIED'}
    pin = g.duration['duration_qualification_sha256'] = m.host.digest(qualification)
    proof = {'duration': 'DURATION_VERIFIED', 'standard_verifier': 'PASSED', 'duration_qualification_sha256': pin}
    write(docs / 'PAPER_COST_AUDIT_HOST_20261220.json', proof)
    monkeypatch.setattr(m.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(m.host, 'EVIDENCE', tmp_path)
    monkeypatch.setattr(m.recovery, 'pinned_runtime', lambda *a: g.artifact)
    monkeypatch.setattr(m.host.resources, 'require_capacity', lambda *a: None)
    monkeypatch.setattr(m.host, 'status', lambda _: {'worker': {'Status': 'exited', 'Running': False}})
    # An immediately starting systemd worker must see the launcher's lock released.
    from contextlib import contextmanager
    held = []
    @contextmanager
    def controller_lock():
        assert not held
        held.append(True)
        try:
            yield
        finally:
            held.pop()
    monkeypatch.setattr(m, 'locked', controller_lock)
    launches = []
    def command(args):
        if args[0] == 'git':
            if 'worktree' in args:
                Path(args[-2]).mkdir()
        elif args[0] == 'systemd-run':
            assert not held and (duration / 'offline-release.json').is_file()
            assert args[-3:-1] == ['offline-worker', '--evidence']
            assert '--property=RuntimeMaxSec=1800' in args and '--property=Restart=no' in args
            launches.append(Path(args[-1]))
        else:
            assert args[0] == 'systemctl'
            return 'active'
    monkeypatch.setattr(m.host, 'command', command)
    def tick(seconds):
        assert seconds == 4
        with monkeypatch.context() as child:
            child.setattr(m, 'ROOT', launches[0] / 'source')
            assert m.worker(launches[0], offline_only=True)['status'] == m.OFFLINE_PASSED
    monkeypatch.setattr(m.time, 'sleep', tick)
    write(audit / 'result.json', dict(proof, duration='UNVERIFIED'))
    with pytest.raises(ValueError, match='R3_VERIFIED_DURATION_REQUIRED'):
        m.offline_r3(checkout)
    write(audit / 'result.json', proof)
    write(duration / 'qualification.json', {})
    with pytest.raises(ValueError, match='R3_VERIFIED_DURATION_REQUIRED'):
        m.offline_r3(checkout)
    assert not launches
    write(duration / 'qualification.json', qualification)
    result = m.offline_r3(checkout)
    assert result['status'] == m.OFFLINE_PASSED and result['offline_verified'] is True
    assert m.offline_r3(checkout) == result
    with pytest.raises(ValueError, match='ALREADY_CLAIMED'):
        m.start(checkout, None, duration=duration, runtime_checkout=g.paths['runtime'],
                image_id=g.record['image_id'], offline_pin=pin)
    assert len(launches) == 1 and g.operations == ['image', 'copy']


def test_offline_status_rejects_a_connected_job_before_any_provider_read(graph):
    with pytest.raises(ValueError, match='OFFLINE_R3_JOB_MISMATCH'):
        m.status(graph.paths['gate'], offline_only=True)
    assert not graph.calls


@pytest.mark.parametrize('change', ['none', 'mount', 'receipt', 'proof', 'image', 'stage', 'session', 'helper'])
def test_offline_follow_requires_december_proof(tmp_path, monkeypatch, change):
    from unittest.mock import Mock

    pin = m.read(m.ROOT / 'docs/PAPER_FOLLOW_HOST_20261224.json')
    checkout = tmp_path / 'checkout'
    checkout.mkdir()
    monkeypatch.setattr(m, 'FOLLOW_CHECKOUT', checkout)
    monkeypatch.setattr(m.host, 'EVIDENCE', tmp_path)
    monkeypatch.setattr(m, 'FOLLOW_VOLUME', tmp_path)
    monkeypatch.setattr(Path, 'is_mount', lambda p: change != 'mount')
    paths = {k: tmp_path / pin[k] for k in ('follow', 'candidate', 'reporting', 'duration')}
    for path in paths.values():
        path.mkdir()
    runtime = paths['candidate'] / 'runtime'
    runtime.mkdir()
    record = pin | m.BOUNDARIES | {'checkout': str(checkout), 'runtime_checkout': str(runtime),
        'active_stage': None, **{k + '_evidence': str(v) for k, v in paths.items()}}
    if change == 'image':
        record['image_id'] = 'other'
    if change == 'stage':
        record['stages'][-1]['reader_process']['pairs'] -= 1
    if change == 'session':
        record['provider_session'] = '2026-12-28'
    write(paths['follow'] / 'follow.json', record)
    proof = pin['verified_offline']
    monkeypatch.setattr(m.candidate, 'source_identity', lambda _: '' if change == 'helper' else pin['helper_release'])
    monkeypatch.setattr(m.recovery, 'sha', lambda _: '' if change == 'receipt' else proof['duration_receipt_sha256'])
    write(paths['duration'] / 'qualification.json', {})
    digest = m.host.digest
    monkeypatch.setattr(m.host, 'digest', lambda obj: proof['duration_qualification_sha256']
                        if obj == {} and change != 'proof' else digest(obj))
    handoff = Mock()
    monkeypatch.setattr(m, 'offline_handoff', handoff)
    if change == 'none':
        m.offline_follow(checkout)
        handoff.assert_called_once_with(checkout, record, paths['duration'], proof['duration_qualification_sha256'])
    else:
        with pytest.raises(ValueError):
            m.offline_follow(checkout)
        handoff.assert_not_called()
