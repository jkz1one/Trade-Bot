"""A passive candidate observer hands off each qualified artifact exactly once."""
import importlib.util
import json
import signal
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

spec = importlib.util.spec_from_file_location('paper_follow_test',
                                             Path(__file__).resolve().parents[1] / 'scripts/paper-follow.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

ORDER = ['candidate', 'start-entry', 'wait-entry', 'start-duration', 'wait-duration', 'release']


@pytest.fixture
def flow(tmp_path, monkeypatch):
    output = tmp_path / 'follow'
    source = output / 'source'
    checkout = tmp_path / 'checkout'
    candidate = tmp_path / 'candidate'
    runtime = candidate / 'runtime'
    for path in (source, checkout, runtime):
        path.mkdir(parents=True)
    record = {'version': m.VERSION, 'status': 'CREATED', 'checkout': str(checkout),
              'candidate_evidence': str(candidate), 'runtime_checkout': str(runtime),
              'release': 'a' * 40, 'image_id': 'sha256:' + 'b' * 64, 'helper_release': 'c' * 40,
              'stages': [], 'active_stage': None, 'unit': 'trade-bot-release-gate-a1b2c3_4.service',
              'live_enabled': False}
    receipt = output / 'follow.json'
    m.host.save(receipt, record)
    state = SimpleNamespace(output=output, receipt=receipt, calls=[], fail_at=None, terminate_at=None,
                            stops=[], ack='STARTED', identities={source: record['helper_release'], runtime: record['release']},
                            proofs={'entry': 'ENTRY_GATE_PASSED', 'duration': 'PASSED'})
    state.progress = {
        profile: {'reader_process': {'pid': 12, 'owner_pid': 7, 'pairs': 13, 'reaped': True,
                                     'startup_seconds': 2.5, 'max_pair_seconds': 1.1},
                  'dashboard_reads': 13, 'report_reads': 13}
        for profile in ('entry', 'duration')
    }
    pinned = {'runtime_checkout': runtime, 'image_id': record['image_id']}

    class Clock(datetime):
        @classmethod
        def now(cls, tz):
            return datetime(2026, 12, 12, 1, tzinfo=UTC).astimezone(tz)

    def step(name):
        state.calls.append(name)
        if name == state.fail_at:
            raise ValueError(name.upper().replace('-', '_') + '_FAILED')
        if name == state.terminate_at:
            signal.getsignal(signal.SIGTERM)(signal.SIGTERM, None)

    def observe(value):
        for key in ('candidate_evidence', 'runtime_checkout', 'release', 'image_id', 'helper_release'):
            assert value[key] == record[key]
        step('candidate')

    def start(path, *, profile, **kwargs):
        step('start-' + profile)
        assert path == checkout
        stage = 'reporting' if profile == 'entry' else 'duration'
        assert json.loads(receipt.read_bytes())['storage_forecasts'][-1]['stage'] == stage
        expected = dict(pinned, resource_profile=m.host.resources.PAPER, use_harness=True,
                        activity_profile=m.host.ACTIVITY_PROFILE)
        if profile == 'duration':
            expected.update(candidate_evidence=candidate, reporting_evidence=tmp_path / 'entry')
        assert kwargs == expected
        folder = tmp_path / profile
        folder.mkdir()
        return {'status': 'RUNNING', 'evidence_directory': str(folder)}

    def wait(folder, *, profile):
        assert folder == tmp_path / profile
        saved = json.loads(receipt.read_text())
        stage = 'reporting' if profile == 'entry' else profile
        assert saved['active_stage'] == stage and saved[stage + '_evidence'] == str(folder)
        step('wait-' + profile)
        (folder / 'data/run').mkdir(parents=True)
        m.host.save(folder / 'data/run/progress.json', state.progress[profile])
        return {'status': state.proofs[profile]}

    def release(path, target, **kwargs):
        step('release')
        assert json.loads(receipt.read_bytes())['storage_forecasts'][-1]['stage'] == 'release'
        assert path == checkout and target == '2026-12-11'  # Still Friday evening in New York.
        assert kwargs == dict(pinned, duration=tmp_path / 'duration')
        folder = tmp_path / 'release'
        folder.mkdir()
        return {'status': state.ack, 'evidence_directory': str(folder), 'check_command': 'inspect-release'}

    monkeypatch.setattr(m, 'ROOT', source)
    monkeypatch.setattr(m.host, 'EVIDENCE', tmp_path)
    monkeypatch.setattr(m.candidate, 'pinned_storage',
                        lambda root, stage: {'stage': stage, 'status': 'SCENARIO_FITS'})
    monkeypatch.setattr(m, 'datetime', Clock)
    monkeypatch.setattr(m, 'await_candidate', observe)
    monkeypatch.setattr(m.candidate, 'source_identity', state.identities.__getitem__)
    monkeypatch.setattr(m.candidate, 'stop_owned', lambda folder, image: state.stops.append((folder, image)))
    monkeypatch.setattr(m.host, 'command', lambda *a, **kw: pytest.fail('Unexpected host command'))
    monkeypatch.setattr(m.host, 'start', start)
    monkeypatch.setattr(m.candidate, 'wait_soak', wait)
    monkeypatch.setattr(m.gate, 'start', release)
    return state


def assert_no_replay(flow):
    before = flow.receipt.read_bytes()
    calls = list(flow.calls)
    with pytest.raises(ValueError, match='NO_REPLAY'):
        m.worker(flow.output)
    assert flow.receipt.read_bytes() == before and flow.calls == calls


@pytest.mark.parametrize('profile', ['entry', 'duration'])
@pytest.mark.parametrize('damage', ['missing', 'same_process', 'not_reaped', 'mismatched_counts'])
def test_first_offline_follow_requires_independent_reader_before_advancing(flow, monkeypatch, profile, damage):
    m.host.save(flow.receipt, dict(m.gate.read(flow.receipt), offline_only=True, upgrade_window={'delay_seconds': 0}))
    monkeypatch.setattr(m, 'upgrade_window', lambda *, plan: plan)
    progress = flow.progress[profile]
    if damage == 'missing':
        del progress['reader_process']
    elif damage == 'same_process':
        progress['reader_process']['pid'] = progress['reader_process']['owner_pid']
    elif damage == 'not_reaped':
        progress['reader_process']['reaped'] = False
    else:
        progress['report_reads'] -= 1
    result = m.worker(flow.output, offline_only=True)
    assert result['status'] == 'FAILED' and result['reason'] == 'SEPARATE_READER_PROOF_REQUIRED'
    assert flow.calls == ORDER[:ORDER.index('wait-' + profile) + 1]
    assert result == m.gate.read(flow.receipt) and not flow.stops


def test_offline_reservation_cannot_fall_through_to_release(flow):
    m.host.save(flow.receipt, dict(m.gate.read(flow.receipt), offline_only=True))
    with pytest.raises(ValueError, match='FOLLOW_NO_REPLAY'):
        m.worker(flow.output)
    assert flow.calls == []


@pytest.mark.parametrize('change', [{}, {'offline_only': False}, {'offline_only': 1},
                                    {'offline_only': True, 'provider_session': '2026-12-18'}])
def test_offline_worker_refuses_missing_or_changed_scope(flow, change):
    m.host.save(flow.receipt, dict(m.gate.read(flow.receipt), **change))
    before = flow.receipt.read_bytes()
    with pytest.raises(ValueError, match='FOLLOW_NO_REPLAY'):
        m.worker(flow.output, offline_only=True)
    assert flow.calls == [] and flow.receipt.read_bytes() == before


@pytest.mark.parametrize('failure', [None, 'wait-entry', 'wait-duration'])
def test_offline_worker_stops_at_duration_or_first_failure(flow, failure, monkeypatch):
    m.host.save(flow.receipt, dict(m.gate.read(flow.receipt), offline_only=True, upgrade_window={'delay_seconds': 0}))
    monkeypatch.setattr(m, 'upgrade_window', lambda *, plan: plan)
    flow.fail_at = failure
    result = m.worker(flow.output, offline_only=True)
    assert flow.calls == (ORDER[:-1] if failure is None else ORDER[:ORDER.index(failure)+1])
    assert result['status'] == ('OFFLINE_CHECKS_PASSED' if failure is None else 'FAILED')
    assert result == json.loads(flow.receipt.read_bytes())
    assert 'release_evidence' not in result and 'provider_unit' not in result
    if failure is None:
        assert result['active_stage'] is None
        assert [s['stage'] for s in result['stages']] == ['candidate', 'reporting', 'duration']
    with pytest.raises(ValueError, match='FOLLOW_NO_REPLAY'):
        m.worker(flow.output, offline_only=True)


@pytest.mark.parametrize('stage,stop', [('reporting', 'start-entry'), ('duration', 'start-duration'),
                                       ('release', 'release')])
def test_storage_loss_before_each_handoff_preserves_completed_work(flow, monkeypatch, stage, stop):
    def sample(root, name):
        assert root == flow.output.parent
        return {'stage': name, 'status': 'INSUFFICIENT_SPACE' if name == stage else 'SCENARIO_FITS'}

    monkeypatch.setattr(m.candidate, 'pinned_storage', sample)
    result = m.worker(flow.output)
    assert flow.calls == ORDER[:ORDER.index(stop)] and not flow.stops
    assert result['status'] == 'FAILED' and result['reason'] == 'FOLLOW_STORAGE_REQUIRED'
    assert result['active_stage'] == stage and stage + '_evidence' not in result
    assert result['storage_forecasts'][-1] == sample(flow.output.parent, stage)
    count = len(result['storage_forecasts'])
    assert [s['stage'] for s in result['stages']] == ['candidate', 'reporting', 'duration'][:count]
    assert result == json.loads(flow.receipt.read_bytes())
    assert_no_replay(flow)


@pytest.mark.parametrize('error', [OSError, ValueError])
def test_unreadable_storage_at_handoff_stays_unavailable(flow, monkeypatch, error):
    def unavailable(root, name):
        raise error('private')

    monkeypatch.setattr(m.candidate, 'pinned_storage', unavailable)
    result = m.worker(flow.output)
    assert result['status'] == 'FAILED' and result['reason'] == 'FOLLOW_STORAGE_REQUIRED'
    sample, = result['storage_forecasts']
    assert sample['stage'] == 'reporting' and sample['status'] == 'UNAVAILABLE'
    assert sample['error_class'] == error.__name__ and 'private' not in flow.receipt.read_text()
    assert flow.calls == ['candidate'] and not flow.stops
    assert_no_replay(flow)


def test_storage_rechecks_are_persisted_before_each_launch(flow, monkeypatch):
    saved = json.loads(flow.receipt.read_text())
    saved['storage_forecasts'] = [{'stage': 'reporting', 'status': 'SCENARIO_FITS', 'available_bytes': 1 << 34}]
    m.host.save(flow.receipt, saved)
    calls = []

    def sample(root, name):
        receipt = json.loads(flow.receipt.read_text())
        assert receipt['active_stage'] == name and len(receipt['storage_forecasts']) == 1 + len(calls)
        calls.append(name)
        return {'stage': name, 'status': 'SCENARIO_FITS', 'available_bytes': (1 << 34) - len(calls)}

    monkeypatch.setattr(m.candidate, 'pinned_storage', sample)
    result = m.worker(flow.output)
    assert calls == ['reporting', 'duration', 'release']
    assert [s['available_bytes'] for s in result['storage_forecasts']] == [(1 << 34) - i for i in range(4)]
    assert flow.calls == ORDER and not flow.stops
    assert_no_replay(flow)


@pytest.mark.parametrize('ack,expected', [('STARTED', 'RELEASE_GATE_STARTED'),
                                          ('LAUNCH_UNCONFIRMED', 'LAUNCH_UNCONFIRMED')])
def test_handoff_keeps_one_image_and_never_relaunches_after_lost_ack(flow, ack, expected):
    flow.ack = ack
    result = m.worker(flow.output)
    assert flow.calls == ORDER and not flow.stops
    assert result == json.loads(flow.receipt.read_text())
    assert result['status'] == expected and result['live_enabled'] is False
    assert result['release_check_command'] == 'inspect-release'
    assert [(stage['stage'], stage['status']) for stage in result['stages']] == [
        ('candidate', 'BOUNDED_CHECKS_PASSED'), ('reporting', 'ENTRY_GATE_PASSED'), ('duration', 'PASSED')]
    for key, folder in [('reporting', 'entry'), ('duration', 'duration'), ('release', 'release')]:
        assert result[key + '_evidence'] == str(flow.output.parent / folder)
    assert_no_replay(flow)


@pytest.mark.parametrize('failure', ORDER)
def test_failed_prerequisite_or_launch_stops_the_chain(flow, failure):
    flow.fail_at = failure
    result = m.worker(flow.output)
    assert flow.calls == ORDER[:ORDER.index(failure) + 1]
    assert flow.stops == ([(flow.output.parent / failure[5:], 'sha256:' + 'b' * 64)]
                          if failure.startswith('wait-') else [])
    assert result['status'] == 'FAILED'
    assert result['reason'] == failure.upper().replace('-', '_') + '_FAILED'
    assert result == json.loads(flow.receipt.read_text())
    assert_no_replay(flow)


@pytest.mark.parametrize('profile,wrong', [('entry', 'PASSED'), ('duration', 'ENTRY_GATE_PASSED')])
def test_wrong_terminal_pass_never_qualifies_a_different_profile(flow, profile, wrong):
    flow.proofs[profile] = wrong
    result = m.worker(flow.output)
    assert flow.calls == ORDER[:ORDER.index('wait-' + profile) + 1]
    assert result['status'] == 'FAILED' and result['reason'] == 'SOAK_PROOF_REQUIRED'


@pytest.mark.parametrize('phase', ['candidate', 'wait-entry', 'wait-duration'])
def test_term_records_interruption_and_leaves_other_workers_alone(flow, phase):
    flow.terminate_at = phase
    previous = signal.getsignal(signal.SIGTERM)
    result = m.worker(flow.output)
    assert signal.getsignal(signal.SIGTERM) == previous
    assert flow.calls == ORDER[:ORDER.index(phase) + 1]
    assert flow.stops == ([(flow.output.parent / phase[5:], 'sha256:' + 'b' * 64)]
                          if phase.startswith('wait-') else [])
    assert result['status'] == 'INTERRUPTED' and result['reason'] == 'CONTROLLER_SIGNAL:SIGTERM'
    assert result['interruption']['signal'] == 'SIGTERM'
    assert result == json.loads(flow.receipt.read_text())
    assert_no_replay(flow)


@pytest.mark.parametrize('which', ['source', 'runtime'])
def test_changed_source_cannot_launch_work(flow, which):
    changed = next(path for path in flow.identities if path.name == which)
    flow.identities[changed] = 'd' * 40
    result = m.worker(flow.output)
    assert result['status'] == 'FAILED' and result['reason'] == 'FOLLOW_SOURCE_CHANGED'
    assert not flow.calls


@pytest.mark.parametrize('change', [{'live_enabled': True}, {'stages': [{'stage': 'candidate'}]},
                                    {'active_stage': 'duration'}, {'status': 'RUNNING'}])
def test_worker_requires_a_fresh_offline_receipt_before_observing(flow, change):
    m.host.save(flow.receipt, json.loads(flow.receipt.read_text()) | change)
    assert_no_replay(flow)


def test_failed_owned_cleanup_preserves_primary_cause(flow, monkeypatch):
    flow.fail_at = 'wait-duration'

    def cleanup(folder, image):
        assert json.loads(flow.receipt.read_text())['reason'] == 'WAIT_DURATION_FAILED'
        raise OSError('daemon unavailable')

    monkeypatch.setattr(m.candidate, 'stop_owned', cleanup)
    result = m.worker(flow.output)
    assert result['reason'] == 'WAIT_DURATION_FAILED' and result['cleanup_error_class'] == 'OSError'
    assert_no_replay(flow)
