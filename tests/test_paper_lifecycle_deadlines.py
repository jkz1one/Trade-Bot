"""Exercise subprocess deadlines with a virtual monotonic clock, not performance claims."""

import importlib.util
import hashlib
import json
import signal
from pathlib import Path
from types import SimpleNamespace

import pytest
import soak_worker


@pytest.fixture
def lifecycle(tmp_path, monkeypatch):
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location('lifecycle_deadlines', root / 'scripts/paper-lifecycle-check.py')
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    clock = [0.0]
    children, killed = [], []
    output = tmp_path / 'case'
    durations = {'prepare': 620, 'trade': 1, 'recover': 1, 'protect': 1}
    exits = {'prepare': 0, 'trade': 86, 'recover': 87, 'protect': 0}
    evidence = {'prepare': 'HISTORY_PREPARED', 'trade': 'EXPECTED_OWNER_CRASH_READY',
                'recover': 'EXPECTED_HELD_OWNER_CRASH_READY', 'protect': 'RECOVERY_WORKLOAD_PASSED'}
    modules = {'paper-soak': SimpleNamespace(validate=lambda *a: {'application_manifest_sha256': 'a' * 64}),
               'paper-soak-proof': SimpleNamespace(fixture_imports=lambda: None),
               'paper-soak-host': SimpleNamespace(artifact_inputs=lambda _: 'b' * 64)}
    monkeypatch.setattr(runner, 'module', modules.__getitem__)
    monkeypatch.setattr(runner.os, 'sched_getaffinity', lambda _: {0, 1})
    monkeypatch.setattr(runner.time, 'monotonic', lambda: clock[0])
    monkeypatch.setattr(runner.time, 'sleep', lambda _: clock.__setitem__(0, clock[0] + 1))
    monkeypatch.setattr(soak_worker, 'tree_sample', lambda _: {'rss_bytes': 100})

    class Child:
        def __init__(self, args, **kwargs):
            self.phase = next(p for p in durations if repr(p) + ',right=' in args[-1])
            self.pid = 1000 + len(children)
            self.until = clock[0] + durations[self.phase]
            self.returncode = None
            children.append(self)
            # Records alone cannot bypass the process exit/deadline check.
            value = {'status': evidence[self.phase], 'observation_profile': runner.OBSERVATION_PROFILE,
                     'report_source': 'PUBLISHED_DASHBOARD', 'report_reads': 3}
            if self.phase == 'trade':
                value.update(first_current_report_seconds=8.5, startup_publication_waits=12)
            if self.phase == 'protect':
                report = output / 'terminal-report.json'
                report.write_text('{}')
                value['terminal_audit'] = {'status': 'TERMINAL_AUDIT_PASSED',
                                          'report_sha256': hashlib.sha256(report.read_bytes()).hexdigest()}
            (output / (self.phase + '.json')).write_text(json.dumps(value))
            if self.phase == 'prepare':
                (output / 'history-seed.json').write_text('{"profile":"retained-flat-history-v1"}')
        def poll(self):
            if self.returncode is None and clock[0] >= self.until:
                self.returncode = exits[self.phase]
            return self.returncode
        def wait(self, timeout=None):
            assert self.poll() is not None
            return self.returncode

    def kill(pid, sig):
        assert sig == signal.SIGTERM
        killed.append(pid)
        next(c for c in children if c.pid == pid).returncode = -sig

    monkeypatch.setattr(runner.subprocess, 'Popen', Child)
    monkeypatch.setattr(runner.os, 'killpg', kill)
    return runner, output, durations, evidence, children, killed


def run(runner, output):
    return runner.run(output, right='CALL', fault='CRASH_AFTER_ACCEPT', continuous=True,
                      history_profile='retained-flat-history-v1')


def test_setup_can_finish_after_old_cutoff_before_active_trading(lifecycle):
    runner, output, _durations, _evidence, children, killed = lifecycle
    result = run(runner, output)
    assert result['status'] == 'LOCAL_CONTINUOUS_RECOVERY_PASSED'
    assert result['phases'][0]['elapsed_seconds'] == 620
    assert [p['timeout_seconds'] for p in result['phases']] == [900, 720, 75, 90]
    assert [c.phase for c in children] == ['prepare', 'trade', 'recover', 'protect']
    assert not killed


def test_checkpoint_profile_keeps_original_active_phase_budgets(lifecycle):
    runner, output, _, _, _, _ = lifecycle
    result = runner.run(output, right='CALL', fault='CRASH_AFTER_ACCEPT', continuous=True,
                        history_profile='retained-flat-history-v1', storage_profile='row-checkpoint-v1')
    assert result['storage_profile'] == 'row-checkpoint-v1'
    assert result['first_current_report_seconds'] == 8.5 and result['startup_publication_waits'] == 12
    assert [p['timeout_seconds'] for p in result['phases']] == [900, 720, 75, 90]


@pytest.mark.parametrize('damage', ['live', 'audit', 'changed_report', 'missing_first', 'late_first', 'bad_waits'])
def test_phase_exits_alone_cannot_bypass_live_and_terminal_evidence(lifecycle, monkeypatch, damage):
    runner, output, *_ = lifecycle
    launch = runner.subprocess.Popen
    def corrupt(*args, **kwargs):
        child = launch(*args, **kwargs)
        if child.phase == 'trade':
            path = output / 'trade.json'
            value = json.loads(path.read_text())
            if damage == 'missing_first': value.pop('first_current_report_seconds')
            if damage == 'late_first': value['first_current_report_seconds'] = 30
            if damage == 'bad_waits': value['startup_publication_waits'] = True
            path.write_text(json.dumps(value))
        if child.phase == 'protect':
            path = output / 'protect.json'
            value = json.loads(path.read_text())
            if damage == 'live': value.pop('observation_profile')
            elif damage == 'audit': value.pop('terminal_audit')
            elif damage == 'changed_report': (output / 'terminal-report.json').write_text('{"changed":true}')
            path.write_text(json.dumps(value))
        return child
    monkeypatch.setattr(runner.subprocess, 'Popen', corrupt)
    with pytest.raises(ValueError, match='EVIDENCE_REQUIRED|REPORTS_REQUIRED|REPORT_CHANGED'):
        run(runner, output)
    assert json.loads((output / 'result.json').read_text())['status'] == 'FAILED'


def test_audit_failure_status_keeps_fixed_operation_and_reason(lifecycle):
    from test_paper_soak_host import host
    runner, output, *_ = lifecycle
    runner.module('paper-soak-host').failure_detail = host.failure_detail
    output.mkdir()
    (output / 'protect.json').write_text(json.dumps({
        'status': 'FAILED', 'error_class': 'TimeoutError', 'error': 'REPORT_SOURCE_COPY_DEADLINE',
        'active_operation': 'TERMINAL_AUDIT', 'secret': 'DO_NOT_PUBLISH'}))
    detail = runner.phase_failure(output, 'protect')
    assert detail['operation'] == 'TERMINAL_AUDIT' and detail['reason'] == 'REPORT_SOURCE_COPY_DEADLINE'
    assert 'DO_NOT_PUBLISH' not in json.dumps(detail)


def test_first_publication_failure_reaches_candidate_without_messages(lifecycle):
    from test_paper_candidate_check import call_summary
    from test_paper_soak_host import host
    runner, output, *_ = lifecycle
    runner.module('paper-soak-host').failure_detail = host.failure_detail
    output.mkdir()
    (output / 'trade.json').write_text(json.dumps({
        'status': 'FAILED', 'error': 'SOAK_FIRST_PUBLICATION_DEADLINE', 'active_operation': 'LIVE_REPORT',
        'startup_publication_waits': 98, 'report_reads': 0, 'publications': 2, 'capture_attempts': 1,
        'private': 'DO_NOT_PUBLISH'}))
    detail = runner.phase_failure(output, 'trade')
    view = call_summary({'status': 'FAILED', 'phases': [{'phase': 'trade', 'exit_code': 1}],
                         'phase_failure': {**detail, 'private': 'DO_NOT_PUBLISH'}})
    assert view['phase_failure'] == detail
    assert detail['reason'] == 'SOAK_FIRST_PUBLICATION_DEADLINE' and detail['startup_publication_waits'] == 98
    assert (detail['report_reads'], detail['publications'], detail['capture_attempts']) == (0, 2, 1)
    assert 'DO_NOT_PUBLISH' not in json.dumps(view)


@pytest.mark.parametrize('phase,ceiling', [('prepare', 900), ('trade', 720), ('recover', 75), ('protect', 90)])
def test_expired_phase_kills_child_and_never_runs_later_phases(lifecycle, phase, ceiling):
    runner, output, durations, _evidence, children, killed = lifecycle
    durations[phase] = ceiling + 1
    with pytest.raises(TimeoutError, match='LIFECYCLE_PHASE_DEADLINE'):
        run(runner, output)
    saved = json.loads((output / 'result.json').read_text())
    assert saved['status'] == 'FAILED' and saved['error_class'] == 'TimeoutError'
    last = saved['phases'][-1]
    assert last['phase'] == phase and last['timed_out'] and last['exit_code'] == -signal.SIGTERM
    assert last['elapsed_seconds'] == ceiling
    assert children[-1].phase == phase and killed == [children[-1].pid]


def test_old_setup_cutoff_reproduces_failure_before_trade(lifecycle, monkeypatch):
    runner, output, _durations, _evidence, children, killed = lifecycle
    monkeypatch.setattr(runner, 'HISTORY_PREPARE_SECONDS', 600)
    with pytest.raises(TimeoutError, match='LIFECYCLE_PHASE_DEADLINE'):
        run(runner, output)
    assert [c.phase for c in children] == ['prepare'] and killed


def test_missing_preparation_proof_cannot_advance_to_trade(lifecycle):
    runner, output, _durations, evidence, children, killed = lifecycle
    evidence['prepare'] = 'PREPARING'
    with pytest.raises(ValueError, match='LIFECYCLE_PHASE_EVIDENCE_MISSING'):
        run(runner, output)
    assert [c.phase for c in children] == ['prepare'] and not killed


def test_outer_budgets_cover_both_cases_and_finite_build_cleanup(lifecycle):
    runner = lifecycle[0]
    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location('candidate_bounds', root / 'scripts/paper-candidate-check.py')
    candidate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(candidate)
    assert candidate.recovery.WORKER_TIMEOUT_SECONDS >= 2 * (runner.HISTORY_PREPARE_SECONDS + 720 + 75 + 90) + 300
    assert candidate.BOUNDS[0] > candidate.recovery.WORKER_TIMEOUT_SECONDS
    assert candidate.CONTROLLER_TIMEOUT_SECONDS >= sum(candidate.BOUNDS) + 1200 + 45


def test_failed_phase_exposes_safe_component_cause_in_status(lifecycle, monkeypatch):
    from test_paper_soak_host import host
    runner, output, _durations, _evidence, children, _killed = lifecycle
    runner.module('paper-soak-host').failure_detail = host.failure_detail
    launch = runner.subprocess.Popen

    def fail(*args, **kwargs):
        child = launch(*args, **kwargs)
        if child.phase == 'trade':
            child.returncode = 1
            (output / 'trade.json').write_text(json.dumps({
                'status': 'FAILED', 'error_class': 'ComponentFailure', 'error': 'PRIVATE_MESSAGE',
                'component_failures': [{'component': 'RUNTIME', 'error_class': 'AssertionError',
                    'message': 'PRIVATE_MESSAGE', 'frames': [
                        {'file': 'app/options/runtime.py', 'line': 123},
                        {'file': '/private/credentials', 'line': 1}]}],
            }))
        return child

    monkeypatch.setattr(runner.subprocess, 'Popen', fail)
    with pytest.raises(ValueError, match='UNEXPECTED_LIFECYCLE_PROCESS_EXIT'):
        run(runner, output)
    saved = json.loads((output / 'result.json').read_text())
    failure = saved['phase_failure']
    assert failure['phase'] == 'trade' and failure['error_class'] == 'ComponentFailure'
    assert failure['component_failures'] == [{
        'component': 'RUNTIME', 'evidence_available': True, 'error_class': 'AssertionError',
        'frames': [{'file': 'app/options/runtime.py', 'line': 123}],
    }]
    assert 'PRIVATE_MESSAGE' not in json.dumps(saved) and '/private/' not in json.dumps(saved)
    assert [c.phase for c in children] == ['prepare', 'trade']


@pytest.mark.parametrize('value', [None, b'broken', b'[]', b'{}',
                                  b'x' * (512 * 1024 + 1), b'[' * 2000 + b']' * 2000])
def test_invalid_or_missing_phase_detail_cannot_mask_original_failure(lifecycle, value):
    runner, output, *_ = lifecycle
    output.mkdir()
    if value is not None:
        (output / 'trade.json').write_bytes(value)
    assert runner.phase_failure(output, 'trade') is None
