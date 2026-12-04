"""Sequential offline handoff: one build, exact artifact, no retry or deployment."""

import importlib.util
import json
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location('candidate_check', Path(__file__).resolve().parents[1] /
                                            'scripts/paper-candidate-check.py')
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)
IMAGE = 'sha256:' + 'b' * 64
RELEASE = 'a' * 40


@pytest.fixture
def pipeline(tmp_path, monkeypatch):
    output = tmp_path / 'candidate'
    source = output / 'source'
    source.mkdir(parents=True)
    monkeypatch.setattr(check, 'ROOT', source)
    monkeypatch.setattr(check, 'source_identity', lambda _: RELEASE)
    monkeypatch.setattr(check.host, 'LOCK', tmp_path / 'host.lock')
    monkeypatch.setattr(check.host, 'idle', lambda _: None)
    monkeypatch.setattr(check.host.resources, 'require_capacity', lambda _: {})
    calls = []
    monkeypatch.setattr(check.host.artifact, 'build', lambda *a, **k: calls.append('build') or IMAGE)
    record = {'version': 'paper-candidate-check-v1', 'status': 'CREATED', 'stages': [],
              'release': RELEASE, 'checkout': '/installed', 'unit': 'candidate.service',
              'live_enabled': False, 'daily_paper_resumed': False, 'full_release_qualified': False}
    check.host.save(output / 'candidate.json', record)

    def launched(name):
        calls.append(name)
        folder = tmp_path / name
        folder.mkdir()
        check.host.save(folder / 'host.json', {'release': RELEASE, 'image_id': IMAGE})
        return {'status': 'STARTED', 'evidence_directory': str(folder)}

    def recovery(evidence, checkout, **kwargs):
        assert evidence is None and checkout == Path('/installed')
        assert kwargs == {'history_profile': check.recovery.HISTORY_PROFILE,
                          'runtime_checkout': source, 'image_id': IMAGE}
        return launched('history-recovery')

    def entry(checkout, *, profile, resource_profile, **kwargs):
        assert checkout == Path('/installed') and resource_profile == check.host.resources.PAPER
        assert kwargs == ({'runtime_checkout': source, 'image_id': IMAGE} if profile == 'entry'
                          else {'reuse_artifact': tmp_path / 'entry'})
        return launched(profile)

    monkeypatch.setattr(check.recovery, 'start', recovery)
    monkeypatch.setattr(check.host, 'start', entry)
    monkeypatch.setattr(check, 'wait_stage', lambda folder, *, index: {'status': check.PASSED[index]})
    monkeypatch.setattr(check, 'stop_owned', lambda *a: calls.append('stop-owned'))
    return output, calls


def test_one_build_then_history_and_independently_verified_entries_without_resuming(pipeline):
    output, calls = pipeline
    result = check.worker(output)
    assert calls == ['build', 'history-recovery', 'entry', 'entry-repeat']
    assert result['status'] == 'BOUNDED_CHECKS_PASSED'
    assert [s['status'] for s in result['stages']] == list(check.PASSED)
    assert result['image_id'] == IMAGE
    assert not result['daily_paper_resumed'] and not result['full_release_qualified'] and not result['live_enabled']
    with pytest.raises(ValueError, match='NO_REPLAY'):
        check.worker(output)
    assert calls == ['build', 'history-recovery', 'entry', 'entry-repeat']


@pytest.mark.parametrize('failure', range(3))
def test_failed_or_timed_out_stage_stops_before_later_work_and_keeps_evidence(pipeline, monkeypatch, failure):
    output, calls = pipeline

    def wait(folder, *, index):
        if index == failure:
            raise TimeoutError('stage deadline')
        return {'status': check.PASSED[index]}

    monkeypatch.setattr(check, 'wait_stage', wait)
    with pytest.raises(TimeoutError):
        check.worker(output)
    saved = json.loads((output / 'candidate.json').read_text())
    assert saved['status'] == 'FAILED' and saved['stages'][-1]['status'] == 'FAILED'
    assert saved['active_stage'] == check.STAGES[failure]
    assert calls == ['build', *check.STAGES[:failure + 1], 'stop-owned']
    assert Path(saved['stages'][-1]['evidence_directory']).is_dir()


def test_changed_source_stops_before_build(pipeline, monkeypatch):
    output, calls = pipeline
    monkeypatch.setattr(check, 'source_identity', lambda _: 'c' * 40)
    with pytest.raises(ValueError, match='SOURCE_CHANGED'):
        check.worker(output)
    assert calls == []
    assert json.loads((output / 'candidate.json').read_text())['status'] == 'FAILED'


@pytest.mark.parametrize('index', range(3))
def test_failed_workload_is_never_qualified_or_retried(tmp_path, monkeypatch, index):
    calls = []
    monkeypatch.setattr(check.host, 'status', lambda _: {'status': 'FAILED'})
    monkeypatch.setattr(check.recovery, 'status', lambda _: {'status': 'FAILED'})
    monkeypatch.setattr(check.host, 'qualify', lambda _: calls.append('qualify'))
    with pytest.raises(ValueError, match='CANDIDATE_STAGE_FAILED'):
        check.wait_stage(tmp_path, index=index)
    assert calls == []


@pytest.mark.parametrize('index', [1, 2])
def test_stopped_entry_requires_independent_terminal_verification(tmp_path, monkeypatch, index):
    calls = []
    monkeypatch.setattr(check.host, 'status', lambda _: {'status': 'INCOMPLETE'})
    monkeypatch.setattr(check.host, 'qualify', lambda _: calls.append('verify') or {'status': check.PASSED[index]})
    assert check.wait_stage(tmp_path, index=index)['status'] == check.PASSED[index]
    assert calls == ['verify']


def test_running_worker_has_a_finite_wait_without_automatic_retry(tmp_path, monkeypatch):
    times = iter([0, check.BOUNDS[0] + 1])
    monkeypatch.setattr(check.time, 'monotonic', lambda: next(times))
    monkeypatch.setattr(check.recovery, 'status', lambda _: {'status': 'RUNNING'})
    with pytest.raises(TimeoutError, match='CANDIDATE_STAGE_DEADLINE'):
        check.wait_stage(tmp_path, index=0)


def test_launcher_retains_exact_source_in_a_bounded_detached_service(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(check.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(check, 'source_identity', lambda _: RELEASE)
    monkeypatch.setattr(check.host, 'EVIDENCE', tmp_path / 'evidence')
    monkeypatch.setattr(check.host, 'idle', lambda _: None)
    monkeypatch.setattr(check.host.resources, 'require_capacity', lambda _: {})
    monkeypatch.setattr(check.host, 'command', lambda args: calls.append(args) or '')
    result = check.start(tmp_path)
    source = Path(result['evidence_directory']) / 'source'
    assert calls[-2][-4:] == ['add', '--detach', str(source), RELEASE]
    launch = calls[-1]
    assert launch[0] == 'systemd-run' and '--property=Type=exec' in launch
    assert '--property=RuntimeMaxSec=7200' in launch and '--property=KillMode=control-group' in launch
    assert '--property=UMask=0077' in launch and '--expand-environment=no' in launch
    assert str(source / 'scripts/paper-candidate-check.py') in launch
    assert not any('resume' in arg or arg == 'deploy' for call in calls for arg in call)


def test_interrupted_controller_is_reported_without_restart(pipeline, monkeypatch):
    output, calls = pipeline
    monkeypatch.setattr(check.host, 'command', lambda _: 'inactive')
    assert check.status(output)['status'] == 'INTERRUPTED'
    assert calls == []


@pytest.mark.parametrize('changed', [False, True])
def test_timeout_cleanup_refuses_a_different_image(tmp_path, monkeypatch, changed):
    from test_paper_recovery_check import observed
    _host, receipt, item = observed(tmp_path)
    item['State'] = {'Running': True}
    receipt['version'] = 'paper-continuous-host-v1'
    check.host.save(tmp_path / 'host.json', receipt)
    calls = []

    def command(args):
        calls.append(args)
        if args[:3] == ['docker', 'container', 'inspect']:
            return json.dumps([item])
        assert args == ['docker', 'stop', '--time', '10', receipt['container_id']]
        return receipt['container_id']

    monkeypatch.setattr(check.host, 'command', command)
    expected = 'sha256:' + 'd' * 64 if changed else receipt['image_id']
    if changed:
        with pytest.raises(ValueError, match='OWNED_CANDIDATE_CONTAINER_REQUIRED'):
            check.stop_owned(tmp_path, expected)
        assert len(calls) == 1
    else:
        check.stop_owned(tmp_path, expected)
        assert len(calls) == 2
