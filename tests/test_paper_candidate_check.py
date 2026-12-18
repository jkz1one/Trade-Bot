"""Sequential offline handoff: one build, exact artifact, no retry or deployment."""

import importlib.util
import json
import os
import signal
import subprocess
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location('candidate_check', Path(__file__).resolve().parents[1] /
                                            'scripts/paper-candidate-check.py')
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)
IMAGE = 'sha256:' + 'b' * 64
RELEASE = 'a' * 40


def stage_receipt(name, helper):
    if name == 'history-recovery':
        return {'version': 'paper-continuous-host-v1', 'harness_release': helper,
                'history_profile': check.recovery.HISTORY_PROFILE,
                'financial_history_profile': check.recovery.FINANCIAL_PROFILE,
                'observation_profile': check.recovery.OBSERVATION_PROFILE}
    return {'version': 'paper-soak-host-v4', 'helper_release': helper,
            'profile': name, 'artifact_kind': check.host.artifact.KIND}


@pytest.fixture
def pipeline(tmp_path, monkeypatch):
    output = tmp_path / 'candidate'
    source = output / 'source'
    source.mkdir(parents=True)
    monkeypatch.setattr(check, 'ROOT', source)
    monkeypatch.setattr(check, 'source_identity', lambda _: RELEASE)
    monkeypatch.setattr(check.host, 'LOCK', tmp_path / 'host.lock')
    monkeypatch.setattr(check.host, 'EVIDENCE', tmp_path)
    monkeypatch.setattr(check.host, 'idle', lambda _: None)
    monkeypatch.setattr(check.host.resources, 'require_capacity', lambda _: {})
    calls = []
    monkeypatch.setattr(check.host.artifact, 'build', lambda *a, **k: calls.append('build') or IMAGE)
    record = {'version': 'paper-candidate-check-v1', 'status': 'CREATED', 'stages': [],
              'release': RELEASE, 'harness_release': RELEASE, 'checkout': '/installed', 'unit': 'candidate.service',
              'live_enabled': False, 'daily_paper_resumed': False, 'full_release_qualified': False}
    check.host.save(output / 'candidate.json', record)

    def launched(name, **fields):
        calls.append(name)
        folder = tmp_path / name
        folder.mkdir()
        check.host.save(folder / 'host.json', {'release': RELEASE, 'image_id': IMAGE,
                                              **stage_receipt(name, RELEASE), **fields})
        return {'status': 'STARTED', 'evidence_directory': str(folder)}

    def recovery(evidence, checkout, **kwargs):
        assert evidence is None and checkout == Path('/installed')
        saved = json.loads((output / 'candidate.json').read_text())
        assert kwargs == {'history_profile': check.recovery.HISTORY_PROFILE,
                          'runtime_checkout': source, 'image_id': IMAGE,
                          'storage_profile': saved.get('storage_profile')}
        return launched('history-recovery', storage_profile=kwargs['storage_profile'])

    def entry(checkout, *, profile, resource_profile, **kwargs):
        assert checkout == Path('/installed') and resource_profile == check.host.resources.PAPER
        assert kwargs == ({'runtime_checkout': source, 'image_id': IMAGE} if profile == 'entry'
                          else {'reuse_artifact': tmp_path / 'entry', 'runtime_checkout': source})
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


@pytest.mark.parametrize('profile', [None, check.recovery.STORAGE_PROFILE])
def test_launcher_retains_exact_source_in_a_bounded_detached_service(tmp_path, monkeypatch, profile):
    calls = []
    monkeypatch.setattr(check.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(check, 'source_identity', lambda _: RELEASE)
    monkeypatch.setattr(check.host, 'EVIDENCE', tmp_path / 'evidence')
    monkeypatch.setattr(check.host, 'idle', lambda _: None)
    monkeypatch.setattr(check.host.resources, 'require_capacity', lambda _: {})
    monkeypatch.setattr(check.host, 'command', lambda args: calls.append(args) or '')
    result = check.start(tmp_path, storage_profile=profile)
    source = Path(result['evidence_directory']) / 'source'
    saved = json.loads((source.parent / 'candidate.json').read_text())
    assert result['storage_profile'] == saved['storage_profile'] == profile
    assert calls[-2][-4:] == ['add', '--detach', str(source), RELEASE]
    launch = calls[-1]
    assert launch[0] == 'systemd-run' and '--property=Type=exec' in launch
    assert f'--property=RuntimeMaxSec={check.CONTROLLER_TIMEOUT_SECONDS}' in launch
    assert '--property=KillMode=control-group' in launch
    assert '--property=UMask=0077' in launch and '--expand-environment=no' in launch
    assert str(source / 'scripts/paper-candidate-check.py') in launch
    # Check command arguments, not incidental directory names such as
    # /tmp/recovery-resume-evidence in an otherwise read-only test launch.
    assert not any(arg in {'resume', 'deploy'} for call in calls for arg in call)


def test_interrupted_controller_is_reported_without_restart(pipeline, monkeypatch):
    output, calls = pipeline
    monkeypatch.setattr(check.host, 'command', lambda _: 'inactive')
    assert check.status(output)['status'] == 'INTERRUPTED'
    assert calls == []


@pytest.mark.parametrize('manager', ['inactive', 'active', 'unavailable'])
def test_poll_keeps_failure_published_while_reading_service_state(pipeline, monkeypatch, manager):
    output, calls = pipeline
    path = output / 'candidate.json'
    saved = json.loads(path.read_text())
    check.host.save(path, dict(saved, status='RUNNING'))
    failed = dict(saved, status='FAILED', reason='CONTROLLER_FAILED', error_class='ValueError')
    def state(args):
        assert args == ['systemctl', 'show', '--property=ActiveState', '--value', saved['unit']]
        calls.append('show')
        check.host.save(path, failed)
        if manager == 'unavailable':
            raise ValueError('COMMAND_FAILED:systemctl:show')
        return manager
    monkeypatch.setattr(check.host, 'command', state)
    result = check.summary(check.status(output))
    assert result['status'] == 'FAILED' and result['reason'] == 'CONTROLLER_FAILED'
    assert 'controller_state' not in result and calls == ['show']
    assert json.loads(path.read_text()) == failed


@pytest.mark.parametrize('failure', [FileNotFoundError('private'), ValueError('private'),
    subprocess.TimeoutExpired(['systemctl', 'show'], 30, stderr=b'private'), 'deactivating', ''])
def test_unavailable_manager_never_invents_an_interruption_or_loses_the_stage(pipeline, monkeypatch, failure):
    output, calls = pipeline
    path = output / 'candidate.json'
    saved = json.loads(path.read_text())
    saved.update(status='RUNNING', stages=[{'stage': 'history-recovery', 'status': 'RUNNING',
                                            'evidence_directory': str(output / 'history')}])
    check.host.save(path, saved)
    before = path.read_bytes()
    def state(_):
        calls.append('show')
        if isinstance(failure, Exception):
            raise failure
        return failure
    monkeypatch.setattr(check.host, 'command', state)
    monkeypatch.setattr(check.recovery, 'status', lambda _: {'status': 'RUNNING', 'result': {}})
    result = check.summary(check.status(output))
    assert result['status'] == 'INCOMPLETE' and result['reason'] == 'CONTROLLER_STATE_UNAVAILABLE'
    assert result['last_stage_result']['status'] == 'RUNNING'
    assert calls == ['show'] and path.read_bytes() == before and 'private' not in json.dumps(result)


@pytest.mark.parametrize('change', ['none', 'failed_stage', 'changed_harness', 'changed_image', 'unreadable'])
def test_completion_during_poll_still_requires_same_identity_and_fresh_evidence(
    completed_candidate, monkeypatch, change,
):
    output, _, observed, calls = completed_candidate
    path = output / 'candidate.json'
    finished = json.loads(path.read_text())
    check.host.save(path, dict(finished, status='RUNNING'))
    if change == 'failed_stage':
        observed['entry-repeat']['status'] = 'FAILED'
    def finish(_):
        calls.append('show')
        if change == 'unreadable':
            path.write_text('{')
        elif change == 'changed_harness':
            check.host.save(path, dict(finished, harness_release='d' * 40))
        elif change == 'changed_image':
            check.host.save(path, dict(finished, image_id='sha256:' + 'e' * 64))
        else:
            check.host.save(path, finished)
        return 'inactive'
    monkeypatch.setattr(check.host, 'command', finish)
    result = check.status(output)
    assert result['status'] == ('BOUNDED_CHECKS_PASSED' if change == 'none' else 'INCOMPLETE')
    assert ('verified_stages' in result) == ('history_measurements' in result) == (change == 'none')
    assert calls == (['show', *check.STAGES] if change in ('none', 'failed_stage') else ['show'])


@pytest.mark.parametrize('change', ['next_stage', 'replaced_path', 'dropped_stage'])
def test_poll_allows_append_but_never_redirects_existing_stage_evidence(pipeline, monkeypatch, change):
    output, calls = pipeline
    path = output / 'candidate.json'
    saved = json.loads(path.read_text())
    history = {'stage': 'history-recovery', 'evidence_directory': str(output / 'history')}
    check.host.save(path, dict(saved, status='RUNNING', stages=[dict(history, status='RUNNING')]))
    def state(_):
        stages = [dict(history, status=check.PASSED[0])]
        if change == 'next_stage':
            stages.append({'stage': 'entry', 'status': 'RUNNING', 'evidence_directory': str(output / 'entry')})
        elif change == 'dropped_stage':
            stages.clear()
        else:
            stages[0]['evidence_directory'] = str(output / 'different')
        check.host.save(path, dict(saved, status='RUNNING', stages=stages))
        return 'active'
    monkeypatch.setattr(check.host, 'command', state)
    def observe(folder):
        calls.append(folder)
        return {'status': 'RUNNING'}
    monkeypatch.setattr(check.recovery, 'status', observe)
    monkeypatch.setattr(check.host, 'status', observe)
    result = check.status(output)
    assert result['status'] == ('RUNNING' if change == 'next_stage' else 'INCOMPLETE')
    assert calls == ([output / 'entry'] if change == 'next_stage' else [])


@pytest.mark.parametrize('number', [signal.SIGTERM, signal.SIGINT])
@pytest.mark.parametrize('cleanup_fails', [False, True])
def test_os_signal_retains_cause_before_cleanup_and_cannot_replay(pipeline, monkeypatch, number, cleanup_fails):
    output, calls = pipeline
    previous = {n: signal.getsignal(n) for n in (signal.SIGTERM, signal.SIGINT)}

    def interrupted(*args, **kwargs):
        os.kill(os.getpid(), number)

    def cleanup(*args):
        calls.append('stop-owned')
        record = json.loads((output / 'candidate.json').read_text())
        assert record['status'] == 'INTERRUPTED'
        assert record['reason'] == 'CONTROLLER_SIGNAL:' + number.name
        assert record['interruption']['initiator'] == 'UNDETERMINED'
        assert record['stages'][-1]['status'] == 'INTERRUPTED'
        # A repeated stop cannot discard the first receipt or skip cleanup.
        os.kill(os.getpid(), signal.SIGTERM)
        if cleanup_fails:
            raise subprocess.CalledProcessError(1, ['docker', 'stop'])

    monkeypatch.setattr(check, 'wait_stage', interrupted)
    monkeypatch.setattr(check, 'stop_owned', cleanup)
    with pytest.raises(check.ControllerInterrupted):
        check.worker(output)
    assert {n: signal.getsignal(n) for n in previous} == previous
    before = (output / 'candidate.json').read_bytes()
    record = json.loads(before)
    assert ('cleanup_error_class' in record) == cleanup_fails
    assert calls == ['build', 'history-recovery', 'stop-owned']
    with pytest.raises(ValueError, match='NO_REPLAY'):
        check.worker(output)
    assert (output / 'candidate.json').read_bytes() == before
    assert calls == ['build', 'history-recovery', 'stop-owned']
    monkeypatch.setattr(check.recovery, 'status', lambda _: (_ for _ in ()).throw(
        subprocess.CalledProcessError(1, ['docker', 'inspect'])))
    result = check.status(output)
    assert result['status'] == 'INTERRUPTED' and result['reason'] == record['reason']
    assert result['last_stage_result']['status'] == 'UNAVAILABLE'


def test_lost_launch_response_preserves_worker_checkpoint_and_returns_inspection_path(tmp_path, monkeypatch):
    monkeypatch.setattr(check.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(check, 'source_identity', lambda _: RELEASE)
    monkeypatch.setattr(check.host, 'EVIDENCE', tmp_path / 'evidence')
    monkeypatch.setattr(check.host, 'idle', lambda _: None)
    monkeypatch.setattr(check.host.resources, 'require_capacity', lambda _: {})
    launches = []

    def command(args):
        if args[0] == 'systemd-run':
            launches.append(args)
            assert '--property=Restart=no' in args
            path = Path(args[-1]) / 'candidate.json'
            check.host.save(path, json.loads(path.read_text()) | {'status': 'RUNNING', 'image_id': IMAGE})
            raise subprocess.TimeoutExpired(args, 30)
        return ''

    monkeypatch.setattr(check.host, 'command', command)
    result = check.start(tmp_path)
    assert result['status'] == 'LAUNCH_UNCONFIRMED' and len(launches) == 1
    output = Path(result['evidence_directory'])
    record = json.loads((output / 'candidate.json').read_text())
    assert record['status'] == 'RUNNING' and record['image_id'] == IMAGE
    assert result['check_command'] == (
        f'python3 -IB {output}/source/scripts/paper-candidate-check.py status --summary --evidence {output}')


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


@pytest.fixture
def completed_candidate(tmp_path, monkeypatch):
    from test_paper_recovery_check import attach_financial, history_completed

    output = tmp_path / 'candidate'
    output.mkdir()
    record = {'version': 'paper-candidate-check-v1', 'status': 'BOUNDED_CHECKS_PASSED',
              'release': RELEASE, 'image_id': IMAGE, 'unit': 'candidate.service', 'harness_release': 'f' * 40,
              'stages': [], 'live_enabled': False, 'daily_paper_resumed': False,
              'full_release_qualified': False}
    receipts, observed, calls = {}, {}, []
    for index, name in enumerate(check.STAGES):
        folder = tmp_path / name
        folder.mkdir()
        receipt = {**stage_receipt(name, record['harness_release']),
                   'release': RELEASE, 'image_id': IMAGE,
                   'application_manifest_sha256': 'c' * 64, 'artifact_inputs_sha256': 'd' * 64,
                   'resources': check.host.resources.limits(check.host.resources.PAPER)}
        if index == 2:
            receipt['artifact_source'] = str(tmp_path / 'entry')
        check.host.save(folder / 'host.json', receipt)
        receipts[name] = folder / 'host.json'
        observed[name] = {'status': check.PASSED[index], 'image_id': IMAGE, 'live_enabled': False}
        record['stages'].append({'stage': name, 'status': check.PASSED[index],
                                 'evidence_directory': str(folder)})
    result, _ = history_completed()
    attach_financial(result)
    observed['history-recovery']['result'] = result
    row = {'peak_bytes': 1000000000, 'first_current_report_seconds': 5.5,
           'report_reads': 11, 'remaining_at_spawn_seconds': 2.0, 'transport_seconds': .6}
    observed['entry']['entry_measurements'] = [row]
    observed['entry-repeat']['entry_measurements'] = [dict(row, peak_bytes=900000000+i) for i in range(3)]
    check.host.save(output / 'candidate.json', record)

    def status(folder):
        calls.append(folder.name)
        return observed[folder.name]

    monkeypatch.setattr(check.host, 'status', status)
    monkeypatch.setattr(check.recovery, 'status', status)
    # A read must not launch a verifier, build, restart or rewrite evidence.
    monkeypatch.setattr(check.host, 'qualify', lambda *a: pytest.fail('unexpected qualification'))
    monkeypatch.setattr(check.host, 'command', lambda *a: pytest.fail('unexpected command'))
    return output, receipts, observed, calls


@pytest.mark.parametrize('failed_stage', check.STAGES)
def test_completed_candidate_rejects_a_stage_that_no_longer_passes(completed_candidate, failed_stage):
    output, _receipts, observed, _calls = completed_candidate
    observed[failed_stage]['status'] = 'FAILED'
    result = check.status(output)
    assert result['status'] == 'INCOMPLETE'
    assert result['reason'] == 'CANDIDATE_PREREQUISITES_UNVERIFIED'


@pytest.mark.parametrize('stage', ['entry', 'entry-repeat'])
def test_incomplete_entry_evidence_never_yields_a_candidate_pass(completed_candidate, stage):
    output, _, observed, _ = completed_candidate
    observed[stage]['entry_measurements'].pop()
    result = check.status(output)
    assert result['status'] == 'INCOMPLETE' and 'entry_measurements' not in result


@pytest.mark.parametrize('reason', ['ENTRY_MARGIN_NOT_QUALIFIED', 'MEMORY_HEADROOM_NOT_QUALIFIED',
                                    'LIVE_OBSERVATION_EVIDENCE_REQUIRED', 'private exception'])
def test_candidate_recheck_names_failed_margin_without_exposing_raw_errors(completed_candidate, reason):
    output, _, observed, _ = completed_candidate
    observed['entry'].update(status='INCOMPLETE', reason=reason)
    result = check.summary(check.status(output))
    assert result['status'] == 'INCOMPLETE' and result['unverified_stage'] == 'entry'
    assert result.get('stage_reason') == (None if reason.startswith('private') else reason)
    assert 'private' not in json.dumps(result) and 'entry_measurements' not in result


@pytest.mark.parametrize('reason', ['MEMORY_HEADROOM_NOT_QUALIFIED', 'private exception'])
def test_candidate_recheck_locates_incomplete_repeat_trial(completed_candidate, reason):
    output, _, observed, _ = completed_candidate
    observed['entry-repeat'].update(status='INCOMPLETE', reason='THREE_COMPLETE_ENTRY_TRIALS_REQUIRED',
        trials=[{'trial': 1, 'status': 'ENTRY_GATE_PASSED'},
                {'trial': 2, 'status': 'INCOMPLETE', 'reason': reason},
                {'trial': 3, 'status': 'ENTRY_GATE_PASSED'}])
    result = check.summary(check.status(output))
    assert result['status'] == 'INCOMPLETE' and result['unverified_stage'] == 'entry-repeat'
    assert result['unverified_trial'] == 2
    assert result.get('stage_reason') == (None if reason.startswith('private') else reason)
    assert 'private' not in json.dumps(result) and 'entry_measurements' not in result


def test_completed_status_rechecks_all_stages_without_rewriting_evidence(completed_candidate):
    output, receipts, _observed, calls = completed_candidate
    paths = [output / 'candidate.json', *receipts.values()]
    before = {p: p.read_bytes() for p in paths}
    result = check.status(output)
    assert result['status'] == 'BOUNDED_CHECKS_PASSED'
    assert calls == list(check.STAGES)
    assert [s['status'] for s in result['verified_stages']] == list(check.PASSED)
    assert result['observed_at']
    assert not result['full_release_qualified'] and not result['daily_paper_resumed']
    assert {p: p.read_bytes() for p in paths} == before


def test_completed_status_shows_measured_margins_without_changing_prerequisites(completed_candidate):
    output, _receipts, observed, calls = completed_candidate
    record = json.loads((output / 'candidate.json').read_text())
    descriptor = check.verified_stages(output, record)
    assert all(set(s) == {'stage', 'status', 'evidence_directory', 'receipt_sha256'} for s in descriptor)
    calls.clear()
    history = observed['history-recovery']['result']
    financial = history['financial_history']
    financial['observations'][38].update(read_seconds=.73, publication_seconds=1.25, secret='private')
    financial['observations'][62]['source_capture']['read_seconds'] = .35
    financial['entries'][3].update(remaining_at_spawn_seconds=1.200001, request='private')
    history['cases'][-1]['cgroup_memory']['peak_bytes'] = 1717986918
    for i, case in enumerate(history['cases']):
        case.update(first_current_report_seconds=8.0+i, startup_publication_waits=i)
    view = check.summary(check.status(output))
    assert calls == list(check.STAGES) and view['verified_stages'] == descriptor
    assert view['entry_measurements'] == {k: observed[k]['entry_measurements'] for k in ('entry', 'entry-repeat')}
    detail = view['history_measurements']
    assert detail['max_read_seconds'] == .73 and detail['max_read_observation'] == 39
    assert detail['max_publication_seconds'] == 1.25 and detail['max_capture_seconds'] == .35
    assert detail['min_completed_budget_ratio'] == 1.200001 / .6 and detail['min_completed_budget_slot'] == 5977356
    assert detail['reader_overlapping_steps'] == 80 and detail['completed_round_trips'] == 6
    assert detail['observation_count'] == 90 and detail['final_accounting'] == 'VERIFIED_FLAT'
    assert detail['lifetime_peak_bytes_at_phase']['seed'] == 1100 * 1024**2
    assert detail['lifetime_peak_bytes_at_phase']['PUT'] == 1717986918
    assert detail['memory_limit_bytes'] == 2147483648
    assert detail['first_current_report_seconds'] == {'CALL': 8.0, 'PUT': 9.0}
    assert detail['startup_publication_waits'] == {'CALL': 0, 'PUT': 1}
    assert 'private' not in json.dumps(view) and 'native_steps' not in json.dumps(view)


def test_stale_computed_fields_never_survive_a_failed_recheck(completed_candidate):
    output, _receipts, observed, _calls = completed_candidate
    path = output / 'candidate.json'
    saved = json.loads(path.read_text()) | {'verified_stages': ['stale'], 'history_measurements': {'stale': True}}
    saved['entry_measurements'] = {'stale': True}
    saved['unverified_trial'] = 3
    check.host.save(path, saved)
    observed['entry-repeat']['status'] = 'FAILED'
    result = check.status(output)
    assert result['status'] == 'INCOMPLETE'
    assert 'history_measurements' not in result and 'verified_stages' not in result
    assert 'entry_measurements' not in result
    assert 'unverified_trial' not in result
    assert json.loads(path.read_text()) == saved


@pytest.mark.parametrize(('stage', 'field', 'value'), [
    ('history-recovery', 'release', 'e' * 40),
    ('entry', 'image_id', 'sha256:' + 'e' * 64),
    ('entry-repeat', 'application_manifest_sha256', 'e' * 64),
    ('entry', 'artifact_inputs_sha256', 'e' * 64),
    ('history-recovery', 'resources', check.host.resources.limits(check.host.resources.BASELINE)),
    ('history-recovery', 'history_profile', None),
    ('history-recovery', 'financial_history_profile', None),
    ('history-recovery', 'financial_history_profile', 'six-lifecycle-integrated-history-v4'),
    ('history-recovery', 'observation_profile', None),
    ('history-recovery', 'harness_release', RELEASE),
    ('entry', 'helper_release', RELEASE),
    ('entry-repeat', 'helper_release', None),
    ('entry', 'profile', 'duration'),
    ('entry', 'version', 'paper-soak-host-v3'),
    ('entry-repeat', 'artifact_kind', 'different-image-kind'),
    ('entry-repeat', 'artifact_source', '/unrelated-entry'),
])
def test_completed_candidate_rejects_mixed_artifacts_or_weaker_workloads(completed_candidate, stage, field, value):
    output, receipts, _observed, _calls = completed_candidate
    path = receipts[stage]
    check.host.save(path, json.loads(path.read_text()) | {field: value})
    assert check.status(output)['status'] == 'INCOMPLETE'


@pytest.mark.parametrize('stage', check.STAGES)
def test_missing_stage_receipt_never_reuses_a_controller_pass(completed_candidate, stage):
    output, receipts, _observed, _calls = completed_candidate
    receipts[stage].unlink()
    result = check.status(output)
    assert result['status'] == 'INCOMPLETE'
    assert result['verification_error_class'] == 'FileNotFoundError'


@pytest.mark.parametrize('field', ['image_id', 'live_enabled'])
def test_completed_candidate_binds_fresh_reader_result(completed_candidate, field):
    output, _receipts, observed, _calls = completed_candidate
    observed['history-recovery'][field] = True if field == 'live_enabled' else 'sha256:' + 'e' * 64
    assert check.status(output)['status'] == 'INCOMPLETE'


@pytest.mark.parametrize('change', ['missing-stage', 'stage-failed', 'live', 'resumed', 'qualified'])
def test_completed_candidate_requires_complete_offline_scope(completed_candidate, change):
    output, _receipts, _observed, calls = completed_candidate
    path = output / 'candidate.json'
    record = json.loads(path.read_text())
    if change == 'missing-stage':
        record['stages'].pop(0)
    elif change == 'stage-failed':
        record['stages'][0]['status'] = 'FAILED'
    else:
        record[{'live': 'live_enabled', 'resumed': 'daily_paper_resumed',
                'qualified': 'full_release_qualified'}[change]] = True
    check.host.save(path, record)
    assert check.status(output)['status'] == 'INCOMPLETE'
    assert not calls


@pytest.mark.parametrize('changed', ['candidate', 'history-recovery'])
def test_evidence_changed_during_final_read_cannot_pass(completed_candidate, monkeypatch, changed):
    output, receipts, observed, _calls = completed_candidate
    path = output / 'candidate.json' if changed == 'candidate' else receipts[changed]

    def status(folder):
        if folder.name == 'entry-repeat':
            check.host.save(path, json.loads(path.read_text()) | {'changed_during_read': True})
        return observed[folder.name]

    monkeypatch.setattr(check.host, 'status', status)
    assert check.status(output)['status'] == 'INCOMPLETE'


@pytest.mark.parametrize('damage', ['none', 'missing_image', 'changed_image', 'changed_runtime', 'foreign_runtime',
                                    'relocated_root', *check.STAGES])
def test_pinned_pipeline_uses_retained_runtime_for_every_stage_and_never_rebuilds(pipeline, monkeypatch, damage):
    output, calls = pipeline
    runtime = output / 'runtime'
    runtime.mkdir()
    record = json.loads((output / 'candidate.json').read_text())
    record.update(harness_release='c' * 40, artifact_selection='PINNED_IMAGE',
                  runtime_checkout=str(runtime), image_id=IMAGE)
    if damage == 'relocated_root':
        monkeypatch.setattr(check.host, 'EVIDENCE', output)
    if damage == 'foreign_runtime':
        record['runtime_checkout'] = str(output / 'source')
    check.host.save(output / 'candidate.json', record)
    monkeypatch.setattr(check, 'source_identity',
        lambda root: 'c' * 40 if root == check.ROOT else 'd' * 40 if damage == 'changed_runtime' else RELEASE)
    monkeypatch.setattr(check.host.artifact, 'build', lambda *a, **k: pytest.fail('must not rebuild'))

    def pin(host, root, image):
        assert root == runtime and image == IMAGE
        calls.append('inspect-image')
        if damage == 'missing_image':
            raise ValueError('IMAGE_MISSING')
        return {'release': RELEASE, 'image_id': 'sha256:' + 'd' * 64 if damage == 'changed_image' else IMAGE}

    def launch(name, kwargs):
        assert kwargs['runtime_checkout'] == runtime
        if name == 'entry-repeat':
            assert kwargs['reuse_artifact'] == output / 'entry'
        else:
            assert kwargs['image_id'] == IMAGE
        calls.append(name)
        folder = output / name
        folder.mkdir()
        check.host.save(folder / 'host.json', {'release': RELEASE, 'image_id': IMAGE,
                                              **stage_receipt(name, record['harness_release'])})
        return {'evidence_directory': str(folder)}

    def sample(root, stage):
        assert root == output.parent
        assert calls == ['inspect-image', *check.STAGES[:check.STAGES.index(stage)]]
        return {'stage': stage, 'status': 'INSUFFICIENT_SPACE' if stage == damage else 'SCENARIO_FITS'}

    monkeypatch.setattr(check, 'pinned_storage', sample)
    monkeypatch.setattr(check.recovery, 'pinned_runtime', pin)
    monkeypatch.setattr(check.recovery, 'start', lambda evidence, checkout, **kw: launch('history-recovery', kw))
    monkeypatch.setattr(check.host, 'start', lambda checkout, *, profile, **kw: launch(profile, kw))
    if damage in check.STAGES:
        with pytest.raises(ValueError, match='PINNED_CANDIDATE_STORAGE_REQUIRED'):
            check.worker(output)
        saved = json.loads((output / 'candidate.json').read_text())
        assert saved['status'] == 'FAILED' and saved['active_stage'] == damage
        assert saved['reason'] == 'PINNED_CANDIDATE_STORAGE_REQUIRED'
        assert saved['storage_forecasts'][-1] == {'stage': damage, 'status': 'INSUFFICIENT_SPACE'}
        assert calls == ['inspect-image', *check.STAGES[:check.STAGES.index(damage)]]
        assert [step['status'] for step in saved['stages']] == list(check.PASSED[:check.STAGES.index(damage)])
    elif damage != 'none':
        with pytest.raises(ValueError):
            check.worker(output)
        assert calls == (['inspect-image'] if damage in ('missing_image', 'changed_image', 'relocated_root') else [])
        assert json.loads((output / 'candidate.json').read_text())['status'] == 'FAILED'
    else:
        result = check.worker(output)
        assert result['status'] == 'BOUNDED_CHECKS_PASSED'
        assert calls == ['inspect-image', *check.STAGES]
        assert [s['stage'] for s in result['storage_forecasts']] == list(check.STAGES)
        assert check.summary(result)['storage_forecast'] == result['storage_forecasts'][-1]
        assert 'storage_forecasts' in result and 'storage_forecasts' not in check.summary(result)
        assert result['release'] == RELEASE and result['harness_release'] == 'c' * 40
        assert not result['daily_paper_resumed'] and not result['live_enabled']
        assert not (output / 'build').exists()


@pytest.mark.parametrize('space', ['INSUFFICIENT_SPACE', 'SCENARIO_FITS', 'UNKNOWN'])
def test_pinned_launcher_preserves_helper_and_runtime_before_detaching(tmp_path, monkeypatch, space):
    runtime = tmp_path / 'original-runtime'
    runtime.mkdir()
    calls = []
    monkeypatch.setattr(check.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(check, 'source_identity', lambda _: 'c' * 40)
    monkeypatch.setattr(check.host, 'EVIDENCE', tmp_path / 'evidence')
    monkeypatch.setattr(check.host, 'idle', lambda _: None)
    monkeypatch.setattr(check.host.resources, 'require_capacity', lambda _: {})
    monkeypatch.setattr(check.host, 'command', lambda args: calls.append(args) or '')
    def pin(host, root, image):
        assert root == runtime and image == IMAGE
        return {'release': RELEASE, 'image_id': IMAGE}
    monkeypatch.setattr(check.recovery, 'pinned_runtime', pin)

    def sample(root, stage):
        assert root == check.host.EVIDENCE and stage == 'history-recovery'
        return {'status': space, 'stage': stage}

    monkeypatch.setattr(check, 'pinned_storage', sample)
    if space != 'SCENARIO_FITS':
        with pytest.raises(ValueError, match='PINNED_CANDIDATE_STORAGE_REQUIRED'):
            check.start(tmp_path, runtime_checkout=runtime, image_id=IMAGE)
        assert not list(check.host.EVIDENCE.iterdir())
        assert not any('worktree' in args or 'systemd-run' in args for args in calls)
        return
    result = check.start(tmp_path, runtime_checkout=runtime, image_id=IMAGE)
    output = Path(result['evidence_directory'])
    assert calls[-3][-4:] == ['add', '--detach', str(output / 'source'), 'c' * 40]
    assert calls[-2][-4:] == ['add', '--detach', str(output / 'runtime'), RELEASE]
    assert calls[-1][0] == 'systemd-run'
    saved = json.loads((output / 'candidate.json').read_text())
    assert saved['release'] == RELEASE and saved['harness_release'] == 'c' * 40
    assert saved['image_id'] == IMAGE and saved['artifact_selection'] == 'PINNED_IMAGE'
    assert saved['runtime_checkout'] == str(output / 'runtime')
    assert saved['storage_forecasts'] == [{'status': 'SCENARIO_FITS', 'stage': 'history-recovery'}]


@pytest.mark.parametrize('source,image', [(None, IMAGE), ('runtime', None), ('runtime', 'latest')])
def test_partial_or_tagged_pin_fails_before_launch(tmp_path, monkeypatch, source, image):
    calls = []
    monkeypatch.setattr(check.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(check, 'source_identity', lambda _: RELEASE)
    monkeypatch.setattr(check.host, 'command', lambda args: calls.append(args) or '')
    with pytest.raises(ValueError, match='EXACT_RUNTIME_CHECKOUT_AND_IMAGE_REQUIRED'):
        check.start(tmp_path, runtime_checkout=tmp_path if source else None, image_id=image)
    assert calls == []


def test_row_checkpoint_pipeline_passes_explicit_profile_to_recovery(pipeline):
    output, calls = pipeline
    path = output / 'candidate.json'
    check.host.save(path, json.loads(path.read_text()) | {'storage_profile': check.recovery.STORAGE_PROFILE})
    result = check.worker(output)
    assert result['status'] == 'BOUNDED_CHECKS_PASSED'
    assert result['storage_profile'] == check.recovery.STORAGE_PROFILE
    assert calls == ['build', *check.STAGES]


def test_unknown_storage_profile_stops_before_any_build(pipeline):
    output, calls = pipeline
    path = output / 'candidate.json'
    check.host.save(path, json.loads(path.read_text()) | {'storage_profile': 'unknown'})
    with pytest.raises(ValueError, match='HISTORY_STORAGE_PROFILE_REQUIRED'):
        check.worker(output)
    assert calls == []


@pytest.mark.parametrize(('requested', 'actual', 'passes'), [
    (check.recovery.STORAGE_PROFILE, check.recovery.STORAGE_PROFILE, True),
    (check.recovery.STORAGE_PROFILE, None, False),
    (None, check.recovery.STORAGE_PROFILE, False),
    ('unknown', 'unknown', False),
])
def test_completed_recovery_cannot_substitute_a_different_storage_mode(
    completed_candidate, requested, actual, passes,
):
    output, receipts, _observed, _calls = completed_candidate
    path = output / 'candidate.json'
    check.host.save(path, json.loads(path.read_text()) | {'storage_profile': requested})
    path = receipts['history-recovery']
    check.host.save(path, json.loads(path.read_text()) | {'storage_profile': actual})
    assert check.status(output)['status'] == ('BOUNDED_CHECKS_PASSED' if passes else 'INCOMPLETE')


@pytest.mark.parametrize(('field', 'value'), [
    ('storage_profile', check.recovery.STORAGE_PROFILE), ('financial_history_profile', None),
    ('observation_profile', None), ('harness_release', 'b' * 40)])
def test_wrong_recovery_contract_stops_pipeline_before_entry(pipeline, monkeypatch, field, value):
    output, calls = pipeline
    original = check.recovery.start

    def wrong_mode(*args, **kwargs):
        result = original(*args, **kwargs)
        path = Path(result['evidence_directory']) / 'host.json'
        check.host.save(path, json.loads(path.read_text()) | {field: value})
        return result

    monkeypatch.setattr(check.recovery, 'start', wrong_mode)
    with pytest.raises(ValueError, match='CANDIDATE_STAGE_CONTRACT_CHANGED'):
        check.worker(output)
    assert calls == ['build', 'history-recovery', 'stop-owned']


@pytest.fixture
def observation_clock(monkeypatch):
    clock = [0.0]
    monkeypatch.setattr(check.time, 'monotonic', lambda: clock[0])
    monkeypatch.setattr(check.time, 'sleep', lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    return clock


@pytest.mark.parametrize('index', range(3))
@pytest.mark.parametrize('failure', [ValueError('COMMAND_FAILED:docker:container'),
    subprocess.TimeoutExpired(['docker', 'container', 'inspect', 'worker'], 30)])
def test_transient_docker_read_does_not_relaunch_or_extend_deadline(
        tmp_path, monkeypatch, observation_clock, index, failure, capsys):
    calls = []
    replies = iter([failure, {'status': 'RUNNING'}, {'status': check.PASSED[index]}])

    def status(output):
        assert output == tmp_path
        calls.append('read')
        item = next(replies)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(check.recovery if index == 0 else check.host, 'status', status)
    monkeypatch.setattr(check.host, 'qualify', lambda _: pytest.fail('unexpected qualify'))
    result = check.wait_stage(tmp_path, index=index)
    assert calls == ['read'] * 3
    assert result == {'status': check.PASSED[index], 'status_read_failures': 1}
    assert observation_clock[0] == 20
    event = json.loads(capsys.readouterr().out)
    assert event['event'] == 'CANDIDATE_STATUS_READ_UNAVAILABLE' and event['attempt'] == 1


def test_docker_observation_retries_are_finite_even_when_intermittent(tmp_path, monkeypatch, observation_clock):
    calls = []

    def status(_):
        calls.append('read')
        if len(calls) % 2:
            raise ValueError('COMMAND_FAILED:docker:container')
        return {'status': 'RUNNING'}

    monkeypatch.setattr(check.recovery, 'status', status)
    with pytest.raises(ValueError, match='CANDIDATE_STATUS_UNAVAILABLE:history-recovery'):
        check.wait_stage(tmp_path, index=0)
    assert len(calls) == 5  # Three failed reads total, not three per consecutive burst.
    assert observation_clock[0] == 40


def test_read_failure_cannot_reset_original_stage_deadline(tmp_path, monkeypatch, observation_clock):
    calls = []

    def status(_):
        calls.append('read')
        observation_clock[0] = check.BOUNDS[0] - 1
        raise ValueError('COMMAND_FAILED:docker:container')

    monkeypatch.setattr(check.recovery, 'status', status)
    with pytest.raises(TimeoutError, match='CANDIDATE_STAGE_DEADLINE'):
        check.wait_stage(tmp_path, index=0)
    assert calls == ['read'] and observation_clock[0] == check.BOUNDS[0]


@pytest.mark.parametrize('failure', [ValueError('ISOLATION_MISMATCH'),
    ValueError('COMMAND_FAILED:docker:stop'), subprocess.TimeoutExpired(['systemctl', 'show'], 30)])
def test_non_observation_errors_fail_immediately(tmp_path, monkeypatch, observation_clock, failure):
    calls = []

    def status(_):
        calls.append('read')
        raise failure

    monkeypatch.setattr(check.recovery, 'status', status)
    with pytest.raises(type(failure)) as raised:
        check.wait_stage(tmp_path, index=0)
    assert raised.value is failure and calls == ['read'] and observation_clock[0] == 0


def test_qualification_is_never_retried_and_must_fit_original_stage_budget(
        tmp_path, monkeypatch, observation_clock):
    monkeypatch.setattr(check.host, 'status', lambda _: {'status': 'INCOMPLETE'})
    calls = []

    def qualify(_):
        calls.append('qualify')
        observation_clock[0] = check.BOUNDS[1] + 1
        return {'status': check.PASSED[1]}

    monkeypatch.setattr(check.host, 'qualify', qualify)
    with pytest.raises(TimeoutError, match='CANDIDATE_STAGE_DEADLINE'):
        check.wait_stage(tmp_path, index=1)
    assert calls == ['qualify']


def test_compact_status_preserves_failure_and_margin_without_trace_arrays():
    memory = {'status': 'OBSERVED', 'max_bytes': 2147483648, 'peak_bytes': 1906663424,
              'events': {'max': 0, 'oom': 0, 'oom_kill': 0}}
    record = {'status': 'FAILED', 'reason': 'CONTROLLER_FAILED', 'last_stage_result': {
        'status': 'FAILED', 'worker': {'ExitCode': 1, 'OOMKilled': False},
        'result': {'status': 'FAILED', 'financial_phase': 'verify', 'error_class': 'ValueError',
                   'reason': 'FINANCIAL_HISTORY_MEMORY_MARGIN_REQUIRED', 'cases': [],
                   'financial_history': {'cgroup_memory': memory, 'final_accounting': 'VERIFIED_FLAT'}},
        'active_case_result': {'observations': [{'trace': True}] * 90, 'native_steps': [1] * 90}}}
    compact = check.summary(record)
    assert compact['status'] == 'FAILED' and compact['reason'] == 'CONTROLLER_FAILED'
    stage = compact['last_stage_result']
    assert stage['workload']['reason'] == 'FINANCIAL_HISTORY_MEMORY_MARGIN_REQUIRED'
    assert stage['financial']['final_accounting'] == 'VERIFIED_FLAT'
    assert stage['lifetime_memory']['financial']['headroom_target_met'] is False
    assert stage['active'] == {'observations': 90}
    assert len(record['last_stage_result']['active_case_result']['native_steps']) == 90
    assert check.summary({'status': 'INCOMPLETE'}) == {'status': 'INCOMPLETE'}


def test_compact_status_keeps_entry_trial_verdict():
    record = {'status': 'RUNNING', 'last_stage_result': {'status': 'RUNNING', 'active_trial': 2,
              'trials': [{'trial': 1, 'status': 'ENTRY_GATE_PASSED', 'detail': 'omitted'}]}}
    stage = check.summary(record)['last_stage_result']
    assert stage['active_trial'] == 2 and stage['trials'] == [{'trial': 1, 'status': 'ENTRY_GATE_PASSED'}]


def test_compact_status_distinguishes_seed_and_stopped_migration():
    sample = {'status': 'OBSERVED', 'max_bytes': 2147483648, 'peak_bytes': 1200000000,
              'events': {'max': 0, 'oom': 0, 'oom_kill': 0}}
    stage = check.summary({'status': 'FAILED', 'last_stage_result': {
        'status': 'FAILED', 'worker': {'Status': 'exited'},
        'result': {'status': 'FAILED', 'financial_phase': 'migrate_seeded',
            'seed_memory': sample, 'preparation_memory': dict(sample, peak_bytes=1810714624)},
        'active_case_result': {'status': 'RUNNING', 'phase': 'PREPARED', 'seed_peak_rss_kib': 600000,
                               'migration_peak_rss_kib': 400000, 'sqlite_default_secure_delete': 1,
                               'sqlite_version': '3.40.1', 'error': 'private data'}}})['last_stage_result']
    assert stage['status'] == 'FAILED' and stage['workload']['financial_phase'] == 'migrate_seeded'
    assert 'active' not in stage and stage['last_inner_record']['phase'] == 'PREPARED'
    assert stage['lifetime_memory']['seed']['headroom_target_met'] is True
    assert stage['lifetime_memory']['setup']['headroom_target_met'] is False
    assert stage['preparation'] == {'seed_peak_rss_kib': 600000, 'migration_peak_rss_kib': 400000,
                                    'sqlite_default_secure_delete': 1, 'sqlite_version': '3.40.1'}


def test_compact_recovery_keeps_only_safe_setup_fields_from_earlier_phase():
    stage = check.summary({'last_stage_result': {'status': 'RUNNING',
        'result': {'active_case': 'CALL', 'financial_history': {
            'seed_peak_rss_kib': 602003, 'migration_peak_rss_kib': 'private',
            'sqlite_version': 'unexpected text', 'sqlite_default_secure_delete': False}},
        'active_case_result': {'status': 'RUNNING'}}})['last_stage_result']
    assert stage['preparation'] == {'seed_peak_rss_kib': 602003}
    assert stage['active']['status'] == 'RUNNING'


def test_storage_module_covers_pinned_stages_without_tree_scan(tmp_path, monkeypatch):
    def unexpected_scan(*args, **kwargs):
        pytest.fail('no scan at launch')
    monkeypatch.setattr(check.os, 'scandir', unexpected_scan)
    samples = [check.pinned_storage(tmp_path, name) for name in check.STAGES]
    assert [sample['stage'] for sample in samples] == list(check.STAGES)
    assert [sample['planned_growth_bytes'] // 1024**2 for sample in samples] == [6144, 2560, 2048]
    assert all(sample['status'] in ('INSUFFICIENT_SPACE', 'SCENARIO_FITS') for sample in samples)


def test_failure_summary_shows_unknown_attempt_and_elapsed_margins_without_private_rows():
    active = {'status': 'FAILED', 'phase': 'LIFECYCLE', 'decision_slots': 61,
              'entry_halted_at_stop': 1, 'model_calls': 61,
              'orders': {'UNKNOWN': 1, 'FILLED': 10, 'private': 'hidden'},
              'observations': [{'read_seconds': 1.68321, 'payload': 'hidden'}, {'read_seconds': .4}],
              'entries': [{'slot': 5977356, 'remaining_at_spawn_seconds': 1.561643, 'transport_seconds': .84026,
                           'transport_status': 'COMPLETE'},
                          {'slot': 5977380, 'remaining_at_spawn_seconds': .042443, 'transport_seconds': .055378,
                           'transport_status': 'FAILED', 'request': 'hidden'}]}
    record = {'status': 'FAILED', 'last_stage_result': {'status': 'FAILED',
        'result': {'active_case': 'FINANCIAL_HISTORY', 'status': 'FAILED'},
        'active_case_result': active}}
    view = check.summary(record)['last_stage_result']
    assert view['active']['status'] == 'FAILED' and view['active']['observations'] == 2
    assert 'hidden' not in json.dumps(view)
    assert view['failure_detail'] == {'entry_halted_at_stop': 1, 'decision_slots': 61, 'model_calls': 61,
        'orders': {'UNKNOWN': 1, 'FILLED': 10}, 'max_read_seconds': 1.68321, 'max_read_observation': 1,
        'min_completed_budget_slot': 5977356,
        'entry_attempts': 2, 'min_completed_budget_ratio': 1.561643 / .84026,
        'last_entry': {'slot': 5977380, 'remaining_at_spawn_seconds': .042443, 'transport_seconds': .055378,
                       'transport_status': 'FAILED'}}
    active.update(orders={'UNKNOWN': True}, entries=[None, {'slot': 'hidden', 'transport_status': 'hidden',
        'transport_seconds': 0, 'remaining_at_spawn_seconds': float('inf')}],
        observations=[{'read_seconds': float('nan')}], entry_halted_at_stop='hidden')
    detail = check.summary(record)['last_stage_result']['failure_detail']
    assert detail == {'decision_slots': 61, 'model_calls': 61, 'entry_attempts': 2}
    assert 'hidden' not in json.dumps(detail, allow_nan=False)


def call_summary(active, right='CALL'):
    stage = {'status': 'FAILED', 'worker': {'Status': 'exited', 'ExitCode': 1},
             'result': {'status': 'FAILED', 'active_case': right, 'financial_phase': 'complete',
                        'reason': 'UNEXPECTED_LIFECYCLE_PROCESS_EXIT',
                        'financial_history': {'status': 'INTEGRATED_HISTORY_PASSED'}},
             'active_case_result': {'right': right, **active}}
    return check.summary({'status': 'FAILED', 'last_stage_result': stage})['last_stage_result']


@pytest.mark.parametrize('phase,bound,expected,actual', [
    ('prepare', 900, 0, 1), ('trade', 720, 86, 1), ('recover', 75, 87, -9), ('protect', 90, 0, 86)])
def test_failed_recovery_reports_last_child_separately_from_worker(phase, bound, expected, actual):
    child = {'phase': phase, 'exit_code': actual, 'expected_exit_code': expected,
             'timeout_seconds': bound, 'elapsed_seconds': 4.25}
    earlier = [] if phase == 'prepare' else [{'phase': 'prepare', 'exit_code': 0}]
    active = {'status': 'FAILED', 'phases': [*earlier, dict(child, pid=123, log='private')],
              'phase_failure': {'phase': phase, 'operation': 'LIVE_REPORT', 'error_class': 'ValueError',
                                'reason': 'LIFECYCLE_CURRENT_PUBLICATION_REQUIRED', 'message': 'private',
                                'shutdown_component_failures': [
                                    {'component': 'PUBLISHER', 'error_class': 'TimeoutError',
                                     'frames': [{'file': 'app/mixed/dashboard_reader.py', 'line': 51},
                                                {'file': '/private/data', 'line': 1}], 'error': 'private'}]}}
    view = call_summary(active, 'PUT' if phase == 'recover' else 'CALL')
    assert view['worker']['ExitCode'] == 1 and view['status'] == 'FAILED'
    assert view['financial']['status'] == 'INTEGRATED_HISTORY_PASSED'
    assert view['lifecycle_child'] == child
    failure = view['phase_failure']
    assert failure['operation'] == 'LIVE_REPORT' and failure['reason'] == 'LIFECYCLE_CURRENT_PUBLICATION_REQUIRED'
    assert failure['shutdown_component_failures'][0]['frames'] == [
        {'file': 'app/mixed/dashboard_reader.py', 'line': 51}]
    assert 'private' not in json.dumps(view)


@pytest.mark.parametrize('phases', [None, [], [None], [{'phase': 'private'}], 'private'])
def test_missing_child_does_not_displace_lifecycle_failure(phases):
    view = call_summary({'status': 'FAILED', 'phases': phases, 'phase_failure': {'phase': 'private'}})
    assert view['workload']['reason'] == 'UNEXPECTED_LIFECYCLE_PROCESS_EXIT'
    assert 'lifecycle_child' not in view and 'phase_failure' not in view


def test_recovery_without_phase_detail_preserves_exit_and_rejects_contamination():
    child = {'phase': 'trade', 'expected_exit_code': 86, 'exit_code': -15, 'timed_out': True}
    active = {'status': 'FAILED', 'phases': [child | {'timeout_seconds': True, 'elapsed_seconds': float('nan')}]}
    for value in (None, {'phase': 'prepare', 'reason': 'private'}):
        view = call_summary(dict(active, phase_failure=value))
        assert view['lifecycle_child'] == child and 'phase_failure' not in view
    active['phase_failure'] = {'phase': 'trade', 'operation': 'private', 'reason': 'private',
                               'component_failures': [None, {'component': 'private'}]}
    view = call_summary(active)
    assert 'private' not in json.dumps(view, allow_nan=False)


@pytest.mark.parametrize('right', ['PUT', None])
def test_failed_call_does_not_attribute_an_unmatched_child_to_it(right):
    view = call_summary({'status': 'FAILED', 'right': right, 'phases': [{'phase': 'trade', 'exit_code': 1}],
                         'phase_failure': {'phase': 'trade', 'error_class': 'RuntimeError'}})
    assert 'lifecycle_child' not in view and 'phase_failure' not in view
    assert view['status'] == 'FAILED' and view['workload']['active_case'] == 'CALL'


def test_oversized_capture_timer_does_not_mask_child_exit():
    child = {'phase': 'trade', 'exit_code': 1}
    view = call_summary({'status': 'FAILED', 'phases': [child], 'phase_failure': {
        'phase': 'trade', 'component_failures': [
            {'component': 'PUBLISHER', 'source_capture': {'read_seconds': 10**400, 'attempts': 1}}]}})
    assert view['lifecycle_child'] == child
    assert view['phase_failure']['component_failures'][0]['source_capture'] == {'attempts': 1}


def test_failure_detail_keeps_zero_budget_and_does_not_round_a_subthreshold_ratio_up():
    detail = check.financial_detail({'orders': {'CANCELED': 1}, 'entries': [
        {'slot': 1, 'remaining_at_spawn_seconds': 1.999999, 'transport_seconds': 1,
         'transport_status': 'COMPLETE'},
        {'slot': 2, 'remaining_at_spawn_seconds': 0, 'transport_seconds': .05, 'transport_status': 'FAILED'}]})
    assert detail['orders'] == {'CANCELED': 1}
    assert detail['last_entry']['remaining_at_spawn_seconds'] == 0
    assert detail['min_completed_budget_ratio'] < 2
