"""Exercise the follow controller's launch, polling and proof boundaries without Docker."""

import importlib.util
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

spec = importlib.util.spec_from_file_location('follow_host', Path(__file__).resolve().parents[1]
                                             / 'scripts/paper-follow.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


@pytest.fixture
def queued(tmp_path, monkeypatch):
    run = tmp_path / 'trade-bot-candidate-nkxb6ltu'
    output = tmp_path / 'trade-bot-follow-nkxb6ltu'
    checkout = tmp_path / 'checkout'
    for path in (run / 'source', run / 'runtime', checkout):
        path.mkdir(parents=True)
    record = dict(version='paper-candidate-check-v1', unit=run.name + '.service', status='RUNNING',
                  release='a' * 40, image_id='sha256:' + 'b' * 64, checkout=str(checkout), harness_release='c' * 40,
                  runtime_checkout=str(run / 'runtime'), storage_profile='row-checkpoint-v1',
                  artifact_selection='PINNED_IMAGE', live_enabled=False, daily_paper_resumed=False,
                  full_release_qualified=False)
    m.host.save(run / 'candidate.json', record)
    state = SimpleNamespace(output=output, run=run, checkout=checkout, initial=record, launches=[],
                            lost_ack=False, unit_state='active')

    # Reuse measured reader evidence from the installed reporting fixture.
    sample = m.gate.read(m.ROOT / 'docs/PAPER_READER_CONTENTION_LOCAL_20261218.json')['installed_reporting']['progress']
    state.reader = {k: sample[k] for k in ('reader_process', 'dashboard_reads', 'report_reads')}

    def save_reader(folder):
        (folder / 'data/run').mkdir(parents=True)
        m.host.save(folder / 'data/run/progress.json', state.reader)

    state.save_reader = save_reader
    state.now = 1797566400
    state.next_upgrade = state.now + 86400
    state.last_upgrade = state.now - 72000
    state.upgrade_state = 'inactive'
    state.timer_state = 'waiting'
    state.shutdown = '(st) "" 18446744073709551615'
    monkeypatch.setattr(m.time, 'time_ns', lambda: state.now * 10**9)

    def command(args):
        if args[0] == 'systemd-run':
            state.launches.append(args)
            if state.lost_ack:
                m.host.save(output / 'follow.json', dict(m.gate.read(output / 'follow.json'), status='RUNNING'))
                raise subprocess.TimeoutExpired(args, 10)
        elif args[0] == 'busctl':
            assert args[1:3] == ['--system', 'get-property']
            if args[-1] == 'ScheduledShutdown':
                assert args[3:-1] == ['org.freedesktop.login1', '/org/freedesktop/login1',
                                      'org.freedesktop.login1.Manager']
                return state.shutdown
            assert args[3:-1] == ['org.freedesktop.systemd1',
                                  '/org/freedesktop/systemd1/unit/apt_2ddaily_2dupgrade_2etimer',
                                  'org.freedesktop.systemd1.Timer']
            return 't ' + str(10**6 * {'NextElapseUSecRealtime': state.next_upgrade,
                                      'LastTriggerUSec': state.last_upgrade}[args[-1]])
        elif args[0] == 'systemctl':
            assert args[1] == 'show'
            if args[-1] == 'apt-daily-upgrade.service':
                return state.upgrade_state
            if args[-1].endswith('.timer') and '--property=SubState' in args:
                return state.timer_state
            return state.unit_state
        elif args[0] == 'git' and args[3] == 'worktree':
            assert args[4:] == ['add', '--detach', str(output / 'source'), 'd' * 40]
            (output / 'source').mkdir()
        else:
            assert args[0] == 'git' and args[3] == 'merge-base'

    monkeypatch.setattr(m.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(m.host, 'EVIDENCE', tmp_path)
    monkeypatch.setattr(m.candidate, 'pinned_storage',
                        lambda root, stage: {'stage': stage, 'status': 'SCENARIO_FITS'})
    monkeypatch.setattr(m.host, 'command', command)
    monkeypatch.setattr(m.candidate, 'source_identity', lambda p: 'c' * 40 if p == run / 'source' else 'd' * 40)
    monkeypatch.setattr(m.gate.recovery, 'pinned_runtime', lambda h, path, image: {'release': 'a' * 40})
    state.start = lambda: m.start(checkout, run, record['image_id'])
    state.offline = lambda: m.start(checkout, run, record['image_id'], offline_only=True)
    state.record = lambda: m.gate.read(output / 'follow.json')
    state.save = lambda **changes: m.host.save(run / 'candidate.json', dict(record, **changes))
    return state


def test_upgrade_inside_duration_queues_one_transient_timer(queued, monkeypatch):
    queued.save(status=m.PASS)
    queued.next_upgrade = queued.now + 8580  # 2h23 as in the operator observation.
    result = queued.offline()
    assert result['status'] == 'OFFLINE_SCHEDULED'
    assert result['upgrade_window']['delay_seconds'] == 10380
    command, = queued.launches
    assert '--unit=trade-bot-release-gate-nkxb6ltu' in command
    assert '--on-active=10380s' in command and '--timer-property=RemainAfterElapse=no' in command
    assert command[-3] == 'offline-worker' and '--property=Restart=no' in command
    assert not any('--on-calendar' in key for key in command)
    before = (queued.output / 'follow.json').read_bytes()
    assert queued.offline()['status'] == 'ALREADY_QUEUED' and len(queued.launches) == 1
    monkeypatch.setattr(m, 'ROOT', queued.output / 'source')
    queued.unit_state = 'inactive'
    assert m.status(queued.output)['status'] == 'OFFLINE_SCHEDULED'
    queued.timer_state = 'elapsed'
    assert m.status(queued.output)['status'] == 'INTERRUPTED'
    assert (queued.output / 'follow.json').read_bytes() == before


@pytest.mark.parametrize('distance,delay', [(m.TIMEOUT, m.TIMEOUT + 1800), (m.TIMEOUT + 1, 0)])
def test_upgrade_exact_boundary_and_one_second_clear(queued, distance, delay):
    queued.save(status=m.PASS)
    queued.next_upgrade = queued.now + distance
    result = queued.offline()
    assert result['upgrade_window']['delay_seconds'] == delay
    assert result['status'] == ('OFFLINE_SCHEDULED' if delay else 'STARTED')
    assert any(option.startswith('--on-active') for option in queued.launches[0]) == bool(delay)


def test_delayed_lost_ack_never_reschedules_after_timer_changes(queued):
    queued.save(status=m.PASS)
    queued.next_upgrade = queued.now + 1000
    queued.lost_ack = True
    assert queued.offline()['status'] == 'LAUNCH_UNCONFIRMED'
    before = queued.record()
    queued.next_upgrade = queued.now + 86400
    assert queued.offline()['status'] == 'ALREADY_QUEUED'
    assert queued.record() == before and len(queued.launches) == 1


@pytest.mark.parametrize('wire', ['t 18446744073709551615', 't -1', 's 1797800000000000', '', 't 4.2'])
def test_unknown_or_disabled_upgrade_timer_is_not_a_clear_window(queued, monkeypatch, wire):
    monkeypatch.setattr(m.host, 'command', lambda args: wire)
    with pytest.raises(ValueError, match='UPGRADE_TIMER_UNAVAILABLE'):
        m.upgrade_time('NextElapseUSecRealtime')


@pytest.mark.parametrize('change', [
    {'shutdown': '(st) "reboot" 1797566500000000'}, {'shutdown': 'malformed'},
    {'upgrade_state': 'activating'}, {'upgrade_state': 'failed'}, {'next_upgrade': 0},
    {'next_upgrade': 1797566380}, {'next_upgrade': 10**16}])
def test_unsafe_maintenance_leaves_no_claim(queued, change):
    queued.save(status=m.PASS)
    vars(queued).update(change)
    with pytest.raises(ValueError, match='UPGRADE|SHUTDOWN'):
        queued.offline()
    assert not queued.launches and not queued.output.exists()


@pytest.mark.parametrize('change,allowed', [
    ('clear', ['entry', 'duration']), ('early', []), ('busy', []), ('shutdown', []),
    ('did-not-trigger', []), ('moved', []), ('missing-plan', []), ('null-plan', []), ('changed-delay', []),
    ('moved-before-reporting', []), ('moved-before-duration', ['entry'])])
def test_delayed_worker_rechecks_after_upgrade_and_at_handoffs(queued, monkeypatch, change, allowed):
    queued.save(status=m.PASS)
    queued.next_upgrade = queued.now + 8580
    assert queued.offline()['status'] == 'OFFLINE_SCHEDULED'
    monkeypatch.setattr(m, 'ROOT', queued.output / 'source')
    monkeypatch.setattr(m.candidate, 'source_identity',
                        lambda p: queued.initial['release'] if p == queued.run / 'runtime' else 'd' * 40)
    queued.now += 10390
    if change != 'did-not-trigger':
        queued.last_upgrade = queued.next_upgrade
    queued.next_upgrade += 86400
    if change == 'early':
        queued.now -= 30
    elif change == 'busy':
        queued.upgrade_state = 'activating'
    elif change == 'moved':
        queued.next_upgrade = queued.now + 1800
    elif change == 'shutdown':
        queued.shutdown = '(st) "reboot" 1797590000000000'
    elif change == 'changed-delay':
        record = queued.record()
        record['upgrade_window']['delay_seconds'] = 0
        m.host.save(queued.output / 'follow.json', record)
    elif change in ('missing-plan', 'null-plan'):
        record = queued.record()
        del record['upgrade_window']
        if change == 'null-plan':
            record['upgrade_window'] = None
        m.host.save(queued.output / 'follow.json', record)
    calls = []

    def verified(*args):
        if change == 'moved-before-reporting':
            queued.next_upgrade = queued.now + 999

    def launch(checkout, *, profile, **kwargs):
        calls.append(profile)
        folder = queued.output / profile
        queued.save_reader(folder)
        return {'status': 'STARTED', 'evidence_directory': str(folder)}

    def wait(folder, profile):
        if change == 'moved-before-duration':
            queued.next_upgrade = queued.now + 600
        return {'status': 'ENTRY_GATE_PASSED' if profile == 'entry' else 'PASSED'}

    monkeypatch.setattr(m.candidate, 'verified_stages', verified)
    monkeypatch.setattr(m.host, 'start', launch)
    monkeypatch.setattr(m.candidate, 'wait_soak', wait)
    monkeypatch.setattr(m.gate, 'start', lambda *a, **kw: pytest.fail('release'))
    result = m.worker(queued.output, offline_only=True)
    assert calls == allowed
    assert result['status'] == (m.OFFLINE_PASS if change == 'clear' else 'FAILED')
    assert queued.record() == result and len(queued.launches) == 1
    if change == 'moved-before-duration':
        assert result['stages'][-1]['status'] == 'ENTRY_GATE_PASSED'
    with pytest.raises(ValueError, match='NO_REPLAY'):
        m.worker(queued.output, offline_only=True)


@pytest.mark.parametrize('lost', [False, True])
def test_offline_launch_binds_the_scope_across_lost_reply(queued, lost):
    queued.save(status=m.PASS)
    queued.lost_ack = lost

    def start():
        return m.start(queued.checkout, queued.run, queued.initial['image_id'], offline_only=True)

    receipt = start()
    assert receipt['status'] == ('LAUNCH_UNCONFIRMED' if lost else 'STARTED')
    assert receipt['offline_only'] is True and queued.record()['offline_only'] is True
    assert queued.record()['provider_session'] is None
    assert start()['status'] == 'ALREADY_QUEUED'
    with pytest.raises(ValueError, match='FOLLOW_BINDING_CHANGED'):
        queued.start()
    command, = queued.launches
    assert command[-3:] == ['offline-worker', '--evidence', str(queued.output)]


def test_offline_launch_refuses_provider_or_unfinished_candidate(queued):
    args = queued.checkout, queued.run, queued.initial['image_id']
    with pytest.raises(ValueError, match='OFFLINE'):
        m.start(*args, offline_only=True, provider_session='2026-12-18')
    with pytest.raises(ValueError, match='CANDIDATE_NOT_PASSED'):
        m.start(*args, offline_only=True)
    assert not queued.launches and not queued.output.exists()


@pytest.mark.parametrize('options', [[], ['--offline-only', '--provider-session', '2026-12-18'],
                                     ['--offline-only', '--release-today'], ['--off'], ['--release'],
                                     ['--offline-only', '--after-reporting-failure', '--after-duration-failure']])
def test_start_cli_refuses_missing_mixed_or_abbreviated_scope_before_host_access(tmp_path, options):
    call = [sys.executable, '-IB', m.__file__, 'start', '--checkout', str(tmp_path),
            '--candidate-evidence', str(tmp_path), '--image-id', 'sha256:' + 'a' * 64, *options]
    result = subprocess.run(call, capture_output=True, text=True, timeout=10)
    assert result.returncode == 2 and '--offline-only' in result.stderr
    assert not result.stdout and not list(tmp_path.iterdir())


@pytest.mark.parametrize('damage', [None, 'mode', 'candidate', 'stage', 'provider', 'scope', 'helper',
                                    'duration', 'reporting', 'image', 'unreadable', 'race', 'changed-read',
                                    'execution', 'directory', 'lost-proof', 'source-link', 'candidate-swap',
                                    'wrong-revision', 'follow-link', 'reader-missing', 'reader-mismatch',
                                    'reader-type', 'reader-failed'])
def test_offline_status_requires_fresh_matching_proof_without_qualification(queued, monkeypatch, damage):
    queued.save(status=m.PASS)
    m.start(queued.checkout, queued.run, queued.initial['image_id'], offline_only=True)
    monkeypatch.setattr(m, 'ROOT', queued.output / 'source')
    path = queued.output / 'follow.json'
    record = dict(queued.record(), status='OFFLINE_CHECKS_PASSED',
                  stages=[{'stage': 'candidate', 'status': m.PASS}])
    proof = dict(artifact={k: record[k] for k in ('release', 'image_id')},
                 candidate_evidence=str(queued.run), duration_receipt_sha256='1' * 64,
                 duration_qualification_sha256='2' * 64)
    for stage, suffix, status, seconds in (('reporting', 'abc12345', 'ENTRY_GATE_PASSED', 390),
                                           ('duration', 'def67890', 'PASSED', 21480)):
        folder = m.host.EVIDENCE / ('trade-bot-offline-soak-' + record['release'][:12] + '-' + suffix)
        run = folder / 'data/run'
        run.mkdir(parents=True)
        record[stage + '_evidence'] = proof[stage + '_evidence'] = str(folder)
        execution = {'completed_round_trips': 2}
        record['stages'].append({'stage': stage, 'status': status, 'execution': execution,
                                 'reader_process': dict(queued.reader['reader_process'])})
        m.host.save(folder / 'host.json', dict(helper_release=record['helper_release'], checkout=record['checkout']))
        m.host.save(run / 'progress.json', queued.reader | {'execution': execution, 'elapsed_seconds': seconds,
                                                            'final_accounting': 'VERIFIED_FLAT'})
        m.host.save(run / 'summary.json', {'cgroup_memory': {'peak_bytes': 123}})
    if damage == 'mode':
        del record['offline_only']
    elif damage == 'reader-missing':
        del record['stages'][1]['reader_process']
    elif damage == 'reader-mismatch':
        record['stages'][2]['reader_process']['pid'] += 1
    elif damage == 'reader-type':
        record['stages'][1]['reader_process']['reaped'] = 1
    elif damage == 'reader-failed':
        progress = run / 'progress.json'
        m.host.save(progress, m.gate.read(progress) | {'reader_failure': {'message': 'private detail'}})
    elif damage == 'candidate':
        queued.save(status='FAILED')
    elif damage == 'stage':
        record['stages'].pop()
    elif damage == 'provider':
        record['provider_unit'] = 'other.service'
    elif damage == 'scope':
        record['trading_ready'] = True
    elif damage == 'helper':
        record['helper_release'] = '9' * 40
    elif damage in ('duration', 'reporting'):
        proof[damage + '_evidence'] = '/different'
    elif damage == 'image':
        proof['artifact']['image_id'] = 'sha256:' + '0' * 64
    elif damage == 'execution':
        record['stages'][1]['execution'] = {'completed_round_trips': 97}
    elif damage == 'source-link':
        raw = run / 'summary.json'
        raw.rename(run / 'elsewhere')
        raw.symlink_to(run / 'elsewhere')
    elif damage == 'candidate-swap':
        other = queued.run.with_name('trade-bot-candidate-abcdefgh')
        queued.run.rename(other)
        record['candidate_evidence'] = proof['candidate_evidence'] = str(other)
        record['runtime_checkout'] = str(other / 'runtime')
        m.host.save(other / 'candidate.json', dict(queued.initial, status=m.PASS, unit=other.name+'.service',
                                                   runtime_checkout=record['runtime_checkout']))
    elif damage == 'wrong-revision':
        m.host.save(folder / 'host.json', dict(helper_release='e' * 40, checkout=record['checkout']))
    elif damage == 'follow-link':
        record['unit'] = 'trade-bot-release-gate-abcdefgh.service'
    elif damage == 'directory':
        alias = folder.with_name(folder.name[:-1] + 'x')
        alias.symlink_to(folder)
        record['duration_evidence'] = proof['duration_evidence'] = str(alias)
    m.host.save(path, record)
    before = path.read_bytes()
    calls = []

    def check(evidence, runtime, image, *, allow_qualification):
        assert allow_qualification is False and runtime == Path(record['runtime_checkout'])
        assert evidence == folder and image == record['image_id']
        calls.append('verify')
        if damage == 'unreadable':
            raise OSError('private detail')
        if damage == 'lost-proof':
            raise ValueError('private detail')
        if damage == 'race':
            m.host.save(path, dict(record, status='FAILED'))
        if damage == 'changed-read':
            m.host.save(run / 'summary.json', {'cgroup_memory': {'peak_bytes': 1}})
        return proof

    monkeypatch.setattr(m.gate, 'duration_evidence', check)
    result = m.status(queued.output)
    if damage is None:
        assert calls == ['verify'] and result['status'] == 'OFFLINE_CHECKS_PASSED'
        verified = result['verified_offline']
        assert verified['duration_receipt_sha256'] == '1' * 64
        assert verified['duration_qualification_sha256'] == '2' * 64
        assert verified['reporting']['elapsed_seconds'] == 390
        for stage in ('reporting', 'duration'):
            assert verified[stage]['reader_process'] == queued.reader['reader_process']
        assert verified['duration']['elapsed_seconds'] == 21480
        assert verified['duration']['peak_bytes'] == 123
    else:
        assert result['status'] == 'INCOMPLETE' and result['reason'] == 'OFFLINE_EVIDENCE_UNVERIFIED'
        assert 'private detail' not in str(result) and 'verified_offline' not in result
    assert len(queued.launches) == 1
    if damage != 'race':
        assert path.read_bytes() == before


def test_shortfall_before_follow_leaves_no_claim_or_service(queued, monkeypatch):
    before = (queued.run / 'candidate.json').read_bytes()
    monkeypatch.setattr(m.candidate, 'pinned_storage',
                        lambda root, stage: {'stage': stage, 'status': 'INSUFFICIENT_SPACE'})
    with pytest.raises(ValueError, match='FOLLOW_STORAGE_REQUIRED'):
        queued.start()
    assert not queued.output.exists() and not queued.launches
    assert (queued.run / 'candidate.json').read_bytes() == before


def test_claim_survives_later_storage_loss_without_launch_or_resampling(queued, monkeypatch):
    assert queued.start()['status'] == 'STARTED'
    before = (queued.output / 'follow.json').read_bytes()
    assert queued.record()['storage_forecasts'] == [{'stage': 'reporting', 'status': 'SCENARIO_FITS'}]
    monkeypatch.setattr(m.candidate, 'pinned_storage', lambda *a: pytest.fail('existing claim'))
    assert queued.start()['status'] == 'ALREADY_QUEUED'
    assert len(queued.launches) == 1 and (queued.output / 'follow.json').read_bytes() == before


@pytest.mark.parametrize('lost', [True, False])
def test_one_protected_finite_service_even_on_lost_ack(queued, lost):
    queued.lost_ack = lost
    first = queued.start()
    assert first['status'] == ('LAUNCH_UNCONFIRMED' if lost else 'STARTED')
    assert queued.record()['status'] == ('RUNNING' if lost else 'CREATED')
    assert queued.start()['status'] == 'ALREADY_QUEUED'
    command, = queued.launches
    assert '--unit=trade-bot-release-gate-nkxb6ltu.service' in command
    assert '--property=Restart=no' in command
    assert '--property=RuntimeMaxSec=' + str(m.TIMEOUT) in command
    assert m.TIMEOUT > m.candidate.CONTROLLER_TIMEOUT_SECONDS + m.host.SECONDS + m.candidate.BOUNDS[1]
    assert command[-5:] == ['-I', str(queued.output / 'source/scripts/paper-follow.py'),
                            'worker', '--evidence', str(queued.output)]
    assert str(queued.output) in first['check_command']


@pytest.fixture
def built(queued, monkeypatch):
    # A BUILD candidate retains its qualified application in source, not runtime.
    (queued.run / 'runtime').rmdir()
    queued.initial.update(status=m.PASS, artifact_selection='BUILD',
                          runtime_checkout=str(queued.run / 'source'),
                          harness_release=queued.initial['release'])
    queued.save()
    monkeypatch.setattr(m.candidate, 'source_identity',
                        lambda p: 'a' * 40 if p == queued.run / 'source' else 'd' * 40)
    queued.inspected = []

    def inspect(host, path, image):
        assert host is m.host and path == queued.run / 'source'
        assert image == queued.initial['image_id']
        queued.inspected.append((path, image))
        return {'release': queued.initial['release']}

    monkeypatch.setattr(m.gate.recovery, 'pinned_runtime', inspect)
    return queued


def test_completed_build_reuses_its_retained_source_and_image_once(built):
    before = (built.run / 'candidate.json').read_bytes()
    assert built.start()['status'] == 'STARTED'
    assert built.record()['candidate_artifact_selection'] == 'BUILD'
    assert built.record()['runtime_checkout'] == str(built.run / 'source')
    assert built.record()['image_id'] == built.initial['image_id']
    assert built.start()['status'] == 'ALREADY_QUEUED'
    assert len(built.launches) == 1 and len(built.inspected) == 2
    assert not (built.run / 'runtime').exists()
    assert (built.run / 'candidate.json').read_bytes() == before


@pytest.mark.parametrize('change', [dict(status='CREATED'), dict(status='RUNNING'),
                                    dict(status='FAILED'), dict(status='INTERRUPTED'),
                                    dict(harness_release='c' * 40),
                                    dict(runtime_checkout='/foreign'), dict(artifact_selection='OTHER')])
def test_build_requires_completed_matching_layout_before_launch(built, change):
    built.save(**change)
    with pytest.raises(ValueError, match='CANDIDATE'):
        built.start()
    assert not built.output.exists() and not built.launches


def test_completed_build_source_symlink_is_not_a_runtime_substitute(built):
    source = built.run / 'source'
    target = built.run / 'elsewhere'
    source.rename(target)
    source.symlink_to(target)
    with pytest.raises(ValueError, match='CANONICAL'):
        built.start()
    assert not built.output.exists() and not built.inspected and not built.launches


def test_build_selection_cannot_change_after_follow_reservation(built):
    built.start()
    built.save(artifact_selection='PINNED_IMAGE')
    with pytest.raises(ValueError, match='CANDIDATE'):
        m.await_candidate(built.record())
    assert len(built.launches) == 1


def test_completed_build_advances_without_rebuilding_or_repeating_candidate(built, monkeypatch):
    built.start()
    monkeypatch.setattr(m, 'ROOT', built.output / 'source')
    calls = []

    def verified(path, record):
        assert path == built.run and record == built.initial
        calls.append('verify-candidate')
        return []

    def start(checkout, *, profile, **kwargs):
        assert checkout == built.checkout
        assert kwargs['runtime_checkout'] == built.run / 'source'
        assert kwargs['image_id'] == built.initial['image_id']
        assert kwargs['use_harness'] is True
        if profile == 'duration':
            assert kwargs['candidate_evidence'] == built.run
            assert kwargs['reporting_evidence'] == built.output / 'entry'
        calls.append(profile)
        folder = built.output / profile
        built.save_reader(folder)
        return {'status': 'RUNNING', 'evidence_directory': str(folder)}

    def release(checkout, target, **kwargs):
        assert kwargs == {'duration': built.output / 'duration',
                          'runtime_checkout': built.run / 'source',
                          'image_id': built.initial['image_id']}
        calls.append('release')
        return {'status': 'STARTED', 'evidence_directory': str(built.output / 'release'),
                'check_command': 'inspect-release'}

    monkeypatch.setattr(m.candidate, 'verified_stages', verified)
    monkeypatch.setattr(m.host, 'start', start)
    monkeypatch.setattr(m.candidate, 'wait_soak',
                        lambda p, profile: {'status': 'PASSED' if profile == 'duration' else 'ENTRY_GATE_PASSED'})
    monkeypatch.setattr(m.gate, 'start', release)
    assert m.worker(built.output)['status'] == 'RELEASE_GATE_STARTED'
    assert calls == ['verify-candidate', 'entry', 'duration', 'release']
    assert len(built.launches) == 1


@pytest.mark.parametrize('change', [dict(status='FAILED'), dict(status='INTERRUPTED'),
                                    dict(storage_profile=None), dict(live_enabled=True), dict(release='e' * 40),
                                    dict(artifact_selection='BUILD'), dict(harness_release='e' * 40),
                                    dict(checkout='/another'), dict(runtime_checkout='/other')])
def test_refuses_wrong_or_failed_candidate_before_queuing(queued, change):
    queued.save(**change)
    with pytest.raises(ValueError, match='CANDIDATE'):
        queued.start()
    assert not queued.output.exists() and not queued.launches


def test_path_alias_and_existing_follow_substitution_refused(queued):
    alias = queued.run.with_name('trade-bot-candidate-a1b2c3_4')
    alias.symlink_to(queued.run)
    with pytest.raises(ValueError, match='CANONICAL'):
        m.start(queued.checkout, alias, queued.initial['image_id'])
    queued.start()
    m.host.save(queued.output / 'follow.json', dict(queued.record(), helper_release='f' * 40))
    with pytest.raises(ValueError, match='BINDING'):
        queued.start()
    assert len(queued.launches) == 1


@pytest.mark.parametrize('race', [False, True])
def test_finish_rechecks_terminal_evidence_even_when_systemd_has_collected_unit(queued, monkeypatch, race):
    queued.start()
    checked = []

    def finish(_):
        queued.save(status=m.PASS)

    if race:
        monkeypatch.setattr(m, 'active', finish)
    else:
        monkeypatch.setattr(m.time, 'sleep', finish)
    monkeypatch.setattr(m.candidate, 'verified_stages', lambda p, r: checked.append((p, r['status'])))
    m.await_candidate(queued.record())
    assert checked == [(queued.run, m.PASS)]


def test_tamper_during_wait_cannot_advance(queued, monkeypatch):
    queued.start()
    monkeypatch.setattr(m.time, 'sleep', lambda _: queued.save(status=m.PASS, image_id='sha256:' + 'f' * 64))
    with pytest.raises(ValueError, match='PINNED_CANDIDATE_CHANGED'):
        m.await_candidate(queued.record())


def test_verification_failure_propagates_when_controller_flag_says_pass(queued, monkeypatch):
    queued.save(status=m.PASS)
    queued.start()

    def reject(*_):
        raise ValueError('CANDIDATE_ARTIFACT_CHANGED')

    monkeypatch.setattr(m.candidate, 'verified_stages', reject)
    with pytest.raises(ValueError, match='ARTIFACT_CHANGED'):
        m.await_candidate(queued.record())


def test_dead_service_or_exhausted_budget_stops_without_mutating_candidate(queued, monkeypatch):
    queued.start()
    before = (queued.run / 'candidate.json').read_bytes()
    queued.unit_state = 'inactive'
    with pytest.raises(ValueError, match='CONTROLLER_INTERRUPTED'):
        m.await_candidate(queued.record())
    queued.unit_state = 'active'
    monkeypatch.setattr(m.candidate, 'CONTROLLER_TIMEOUT_SECONDS', 0)
    with pytest.raises(TimeoutError, match='OBSERVATION_DEADLINE'):
        m.await_candidate(queued.record())
    assert (queued.run / 'candidate.json').read_bytes() == before


def test_status_reports_inactive_follow_without_overwriting_it(queued, monkeypatch):
    queued.start()
    monkeypatch.setattr(m, 'ROOT', queued.output / 'source')
    queued.unit_state = 'inactive'
    assert m.status(queued.output)['status'] == 'INTERRUPTED'
    assert queued.record()['status'] == 'CREATED'


def test_release_launch_and_closed_window_are_distinct(queued, monkeypatch):
    queued.start()
    monkeypatch.setattr(m, 'ROOT', queued.output / 'source')
    m.host.save(queued.output / 'follow.json', dict(queued.record(), active_stage='release',
                                                   status='RELEASE_GATE_STARTED', release_evidence='/gate'))
    monkeypatch.setattr(m.gate, 'status', lambda p: {'status': 'BLOCKED', 'reason': 'NOT_TESTED', 'sensitive': 'omit'})
    result = m.status(queued.output)
    assert result['current'] == {'status': 'BLOCKED', 'reason': 'NOT_TESTED'}
    assert result['live_enabled'] is result['trading_ready'] is False


def stopped():
    return {'status': 'INCOMPLETE', 'reason': 'DETACHED_TELEMETRY_TERMINAL_PROOF_REQUIRED',
            'restart_count': 0, 'worker': {'Status': 'exited', 'Running': False, 'ExitCode': 0, 'OOMKilled': False}}


@pytest.mark.parametrize('profile,passed', [('entry', 'ENTRY_GATE_PASSED'), ('duration', 'PASSED')])
def test_wait_qualifies_stopped_worker_once(queued, monkeypatch, profile, passed):
    observed = iter([{'status': 'RUNNING_AWAITING_PROGRESS'}, {'status': 'RUNNING'}, stopped()])
    called = []
    monkeypatch.setattr(m.time, 'sleep', lambda _: None)
    monkeypatch.setattr(m.host, 'status', lambda p: next(observed))
    monkeypatch.setattr(m.host, 'qualify', lambda p: called.append(p) or {'status': passed})
    assert m.candidate.wait_soak(queued.output, profile=profile)['status'] == passed
    assert called == [queued.output]


@pytest.mark.parametrize('key,wrong', [('restart_count', 1), ('worker', None), ('reason', 'OTHER'),
                                       ('Status', 'paused'), ('Running', True), ('OOMKilled', True), ('ExitCode', 1)])
def test_incomplete_unsafe_worker_never_enters_verifier(queued, monkeypatch, key, wrong):
    reading = stopped()
    (reading if key in reading else reading['worker'])[key] = wrong
    monkeypatch.setattr(m.host, 'status', lambda p: reading)
    monkeypatch.setattr(m.host, 'qualify', lambda p: pytest.fail('unexpected verification'))
    with pytest.raises(ValueError, match='STOPPED_SUCCESSFUL_SOAK_REQUIRED'):
        m.candidate.wait_soak(queued.output, profile='duration')


@pytest.fixture
def closed(queued, monkeypatch):
    from datetime import datetime

    class Clock(datetime):
        now_local = '2026-12-12T01:30:00'

        @classmethod
        def now(cls, zone):
            return cls.fromisoformat(cls.now_local).replace(tzinfo=m.NY).astimezone(zone)

    monkeypatch.setattr(m, 'datetime', Clock)
    target = '2026-12-14'
    m.start(queued.checkout, queued.run, queued.initial['image_id'], target)
    monkeypatch.setattr(m, 'ROOT', queued.output / 'source')
    provider = queued.output.parent / 'trade-bot-provider-abc12_34'
    release = queued.output.parent / 'trade-bot-release-gate-xyz12_34'
    provider.mkdir(mode=0o700)
    release.mkdir(mode=0o700)
    record = dict(queued.record(), status='RUNNING', active_stage='release', duration_evidence='/duration',
                  release_evidence=str(release))
    window = dict(status='NOT_TESTED', target_session=target, reason='MARKET_CLOSED')
    m.host.save(provider / 'window.json', window)
    m.host.save(provider / 'provider.json', dict(version='paper-provider-check-v1', unit=provider.name + '.service',
        release=record['release'], image_id=record['image_id'], target_session=target, checkout=str(queued.checkout),
        harness_release=record['helper_release'], source_inputs_sha256='1' * 64, live_enabled=False,
        status='NOT_TESTED', stages=[dict(stage='window', status='NOT_TESTED',
                                         sha256=m.gate.recovery.sha(provider / 'window.json'))]))
    # Exercise the actual provider status reader, simulating only root ownership on non-root test hosts.
    reader = m.gate.module('paper-provider-check')
    if provider.stat().st_uid != 0:
        monkeypatch.setattr(reader.connected, 'private', lambda *a: None)
    monkeypatch.setattr(m.gate, 'module', lambda n: reader)
    stages = [dict(stage=s, status=v) for s, v in zip(
        ('duration', 'production-image', 'migration', 'provider'),
        ('PASSED', 'IMAGE_CHECK_PASSED', 'MIGRATION_REHEARSAL_PASSED', 'NOT_TESTED'), strict=True)]
    stages[-1]['evidence_directory'] = str(provider)
    prior = dict(record, status='BLOCKED', active_stage='provider', target_session=target, stages=stages,
                 image_evidence='/image', migration_evidence='/migration', provider_evidence=str(provider),
                 helper_inputs_sha256='1' * 64)
    m.host.save(release / 'gate.json', prior)
    queued.prior, queued.record_value, queued.clock = prior, record, Clock
    queued.provider, queued.release = provider, release
    queued.reserve = lambda: m.defer_provider(queued.output, record)
    queued.persist = lambda: m.host.save(queued.output / 'follow.json', record)
    return queued


def test_offline_scope_forbids_even_a_due_provider_callback(closed):
    closed.record_value['offline_only'] = True
    with pytest.raises(ValueError, match='OFFLINE_FOLLOW_FORBIDS_PROVIDER'):
        closed.reserve()
    closed.record_value.update(status='PROVIDER_SCHEDULED', provider_at='2026-12-14T10:05:00-05:00')
    closed.persist()
    closed.clock.now_local = '2026-12-14T10:05:01'
    with pytest.raises(ValueError, match='NO_REPLAY'):
        m.provider(closed.output)
    assert len(closed.launches) == 1


@pytest.mark.parametrize('lost', [False, True])
def test_calendar_handoff_only_once_after_offline_passes(closed, monkeypatch, lost):
    closed.lost_ack = lost
    closed.persist()
    closed.reserve()
    closed.persist()
    assert closed.record()['status'] == ('PROVIDER_SCHEDULE_UNCONFIRMED' if lost else 'PROVIDER_SCHEDULED')
    assert len(closed.launches) == 2
    timer = closed.launches[-1]
    assert '--on-calendar=2026-12-14 10:05:00 America/New_York' in timer
    assert '--unit=trade-bot-provider-nkxb6ltu' in timer
    assert timer[-3:] == ['provider', '--evidence', str(closed.output)]
    with pytest.raises(ValueError, match='WRONG_SESSION'):
        m.provider(closed.output)
    called = []

    def launch(checkout, target, **kwargs):
        assert closed.record()['status'] == 'LAUNCH_UNCONFIRMED'
        assert checkout == closed.checkout and target == '2026-12-14'
        assert kwargs == {'duration': Path('/duration'), 'runtime_checkout': closed.run / 'runtime',
                          'image_id': closed.initial['image_id'], 'reuse': closed.release}
        called.append(target)
        return dict(status='LAUNCH_UNCONFIRMED', evidence_directory='/next', check_command='inspect')

    monkeypatch.setattr(m.gate, 'start', launch)
    closed.clock.now_local = '2026-12-14T10:05:01'
    assert m.provider(closed.output)['status'] == 'LAUNCH_UNCONFIRMED'
    assert closed.record()['offline_evidence'] == str(closed.release)
    assert closed.record()['release_evidence'] == '/next'
    with pytest.raises(ValueError, match='NO_REPLAY'):
        m.provider(closed.output)
    assert len(called) == 1


def test_deferred_provider_rechecks_space_after_calendar_wait(closed, monkeypatch):
    closed.reserve()
    closed.persist()
    closed.clock.now_local = '2026-12-14T10:05:01'
    monkeypatch.setattr(m.candidate, 'pinned_storage',
                        lambda root, stage: {'stage': stage, 'status': 'INSUFFICIENT_SPACE'})
    attempts = []
    monkeypatch.setattr(m.gate, 'start', lambda *a, **kw: attempts.append('launch'))
    result = m.provider(closed.output)
    assert not attempts
    assert result['status'] == 'FAILED' and result['reason'] == 'FOLLOW_STORAGE_REQUIRED'
    assert result['storage_forecasts'][-1]['stage'] == 'provider'
    assert result['release_evidence'] == result['offline_evidence']
    with pytest.raises(ValueError, match='NO_REPLAY'):
        m.provider(closed.output)


@pytest.mark.parametrize('damage', ['early', 'image', 'missing', 'different', 'attempted', 'changed', 'foreign', 'unconfirmed'])
def test_failed_ambiguous_or_attempted_provider_never_schedules(closed, damage):
    prior = closed.prior
    path = closed.provider / 'provider.json'
    provider = m.gate.read(path)
    if damage == 'early':
        prior['active_stage'] = 'duration'
    elif damage == 'image':
        prior['stages'][1]['status'] = 'FAILED'
    elif damage == 'missing':
        del prior['migration_evidence']
    elif damage == 'different':
        prior['image_id'] = 'sha256:' + '0' * 64
    elif damage == 'attempted':
        provider['stages'].append(dict(stage='catalog', status='FAILED'))
    elif damage == 'changed':
        (closed.provider / 'window.json').write_text('{}')
    elif damage == 'foreign':
        provider['image_id'] = 'sha256:' + 'f' * 64
    elif damage == 'unconfirmed':
        provider['cleanup_unconfirmed'] = True
    m.host.save(path, provider)
    m.host.save(closed.release / 'gate.json', prior)
    with pytest.raises(ValueError, match='REQUIRED'):
        closed.reserve()
    assert len(closed.launches) == 1


def test_lost_timer_reports_interruption_and_changed_offline_binding_blocks_launch(closed, monkeypatch):
    closed.reserve()
    closed.persist()
    closed.unit_state = 'inactive'
    assert m.status(closed.output)['reason'] == 'PROVIDER_TIMER_INACTIVE'
    closed.clock.now_local = '2026-12-14T10:05:02'
    monkeypatch.setattr(m.gate, 'start', lambda *a, **kw: pytest.fail('unexpected release'))
    m.host.save(closed.release / 'gate.json', dict(closed.prior, migration_evidence='/different'))
    assert m.provider(closed.output)['reason'] == 'OFFLINE_EVIDENCE_CHANGED'


@pytest.mark.parametrize('status', ['FAILED', 'INTERRUPTED', m.gate.PASSED])
def test_no_future_launch_after_failure_or_already_passed(closed, status):
    m.host.save(closed.release / 'gate.json', dict(closed.prior, status=status))
    closed.reserve()
    assert len(closed.launches) == 1


def test_follow_from_candidate_to_deferred_release_reuses_exact_offline_work(closed, monkeypatch):
    closed.save(status=m.PASS)
    identities = {m.ROOT: 'd' * 40, closed.run / 'runtime': 'a' * 40}
    monkeypatch.setattr(m.candidate, 'source_identity', identities.__getitem__)
    monkeypatch.setattr(m.candidate, 'verified_stages', lambda p, r: [])
    smoke = closed.output / 'short'
    duration = closed.output / 'long'
    closed.save_reader(smoke)
    closed.save_reader(duration)
    called = []

    def launch(checkout, *, profile, **kw):
        called.append(profile)
        if profile == 'duration':
            assert kw['reporting_evidence'] == smoke and kw['candidate_evidence'] == closed.run
        return dict(status='RUNNING_AWAITING_PROGRESS', evidence_directory=str(smoke if profile == 'entry' else duration))

    def handoff(checkout, target, **kw):
        assert target == '2026-12-14' and kw['duration'] == duration
        if 'reuse' in kw:
            assert kw['reuse'] == closed.release
            called.append('session')
            return dict(status='STARTED', evidence_directory='/new', check_command='second')
        called.append('offline')
        m.host.save(closed.release / 'gate.json', dict(closed.prior, duration_evidence=str(duration)))
        return dict(status='STARTED', evidence_directory=str(closed.release), check_command='first')

    monkeypatch.setattr(m.host, 'start', launch)
    monkeypatch.setattr(m.host, 'status', lambda p: stopped())
    monkeypatch.setattr(m.host, 'qualify', lambda p: dict(status='PASSED' if p == duration else 'ENTRY_GATE_PASSED'))
    monkeypatch.setattr(m.gate, 'start', handoff)
    monkeypatch.setattr(m.gate, 'status', lambda p: closed.prior if p == closed.release else dict(status=m.gate.PASSED))
    assert m.worker(closed.output)['status'] == 'PROVIDER_SCHEDULED'
    waiting = m.status(closed.output)
    assert waiting['offline_release']['status'] == 'BLOCKED' and 'current' not in waiting
    closed.clock.now_local = '2026-12-14T10:05:01'
    assert m.provider(closed.output)['status'] == 'RELEASE_GATE_STARTED'
    assert m.status(closed.output)['status'] == m.gate.PASSED
    assert called == ['entry', 'duration', 'offline', 'session']
    assert len(closed.launches) == 2


@pytest.fixture
def failed_report(queued, monkeypatch):
    """Reconstruct the retained v1 failure, leaving Docker/systemd simulated."""
    q = queued
    q.save(status=m.PASS)
    q.output.mkdir()
    (q.output / 'controller.lock').touch()
    old = q.output / 'follow.json'
    child = m.host.EVIDENCE / ('trade-bot-offline-soak-' + 'a'*12 + '-12345678')
    root = child / 'data/run'
    root.mkdir(parents=True)
    prior = dict(version=m.VERSION, status='FAILED', active_stage='reporting',
                 unit='trade-bot-release-gate-nkxb6ltu.service',
                 stages=[dict(stage='candidate', status=m.PASS)], offline_only=True,
                 provider_session=None, candidate_evidence=str(q.run), candidate_helper_release='c'*40,
                 candidate_artifact_selection='PINNED_IMAGE', reporting_evidence=str(child),
                 helper_release='f'*40, **m.gate.BOUNDARIES,
                 **{k: q.initial[k] for k in ('release', 'checkout', 'runtime_checkout', 'image_id')})
    m.host.save(old, prior)
    m.host.save(child / 'host.json', dict(version='paper-soak-host-v4', profile='entry', seconds=335,
            activity_profile='same-owner-targets-v1', data=str(child/'data'),
            **{k: prior[k] for k in ('release','image_id','helper_release','checkout')}))
    m.host.save(root / 'progress.json', dict(status='FAILED', failure='ACTIVITY_FLAT_ACCOUNTING_REQUIRED'))
    m.host.save(root / 'summary.json', dict(status='FAILED', child_exit_code=1))
    observed = m.gate.read(m.ROOT / 'docs/PAPER_REPORTING_CUTOFF_HOST_20261218.json')['report']
    m.host.save(root / 'report.json', observed)
    q.prior = old
    q.child = child
    q.next = q.output.with_name(q.output.name + '-r2')
    q.retry = lambda: m.start(q.checkout, q.run, q.initial['image_id'],
                             offline_only=True, after_reporting_failure=True)
    old_command = m.host.command

    def command(args):
        if args[0] == 'git' and args[3] == 'worktree':
            assert args[4:] == ['add', '--detach', str(q.next / 'source'), 'd'*40]
            (q.next / 'source').mkdir()
        elif args[0] == 'systemd-run' and q.lost_ack:
            q.launches.append(args)
            raise subprocess.TimeoutExpired(args, 10)
        else:
            return old_command(args)
    monkeypatch.setattr(m.host, 'command', command)
    return q


@pytest.mark.parametrize('lost', [True, False])
def test_corrected_reporting_preserves_failed_follow_and_claims_once(failed_report, lost):
    f = failed_report
    before = f.prior.read_bytes()
    f.lost_ack = lost
    launch = f.retry()
    assert launch['status'] == ('LAUNCH_UNCONFIRMED' if lost else 'STARTED')
    assert launch['evidence_directory'] == str(f.next)
    assert f.retry()['status'] == 'ALREADY_QUEUED'
    command, = f.launches
    assert '--unit=trade-bot-release-gate-nkxb6ltu-r2.service' in command
    assert command[-3:] == ['offline-worker', '--evidence', str(f.next)]
    assert before == f.prior.read_bytes()
    with pytest.raises(ValueError, match='BINDING'):
        f.offline()


@pytest.mark.parametrize('name,damage', [
    ('follow', {'status': 'RUNNING'}), ('follow', {'status': m.OFFLINE_PASS}),
    ('follow', {'offline_only': False}), ('follow', {'helper_release': 'd'*40}),
    ('follow', {'duration_evidence': '/bad'}), ('follow', {'active_stage': 'duration'}),
    ('follow', {'image_id': 'different'}), ('host', {'seconds': 390}),
    ('host', {'activity_profile': m.host.ACTIVITY_PROFILE}), ('host', {'release': 'e'*40}),
    ('progress', {'failure': 'UNRELATED'}), ('summary', {'child_exit_code': 0}),
    ('report', {'account_total_fills': 4}), ('report', {'run_execution': {}}),
])
def test_no_successor_for_another_outcome(failed_report, name, damage):
    f = failed_report
    path = {'follow': f.prior, 'host': f.child/'host.json'}.get(name, f.child/'data/run'/(name+'.json'))
    m.host.save(path, m.gate.read(path) | damage)
    with pytest.raises(ValueError, match='REPORTING'):
        f.retry()
    assert not f.launches and not f.next.exists()


def test_successor_requires_explicit_offline_scope_and_rechecks_proof(failed_report, monkeypatch):
    f = failed_report
    with pytest.raises(ValueError, match='OFFLINE'):
        m.start(f.checkout, f.run, f.initial['image_id'], after_reporting_failure=True)
    assert not f.next.exists() and not f.launches
    f.retry()
    monkeypatch.setattr(m, 'ROOT', f.next/'source')
    m.host.save(f.prior, f.record() | {'updated_at': 'changed'})
    with pytest.raises(ValueError, match='REPORTING'):
        m.worker(f.next, offline_only=True)
    assert m.gate.read(f.next/'follow.json')['status'] == 'CREATED'


def test_prior_writer_and_changed_claim_cannot_launch(failed_report, monkeypatch):
    f = failed_report
    with (f.output / 'controller.lock').open('rb') as lock:
        m.fcntl.flock(lock, m.fcntl.LOCK_EX)
        with pytest.raises(BlockingIOError):
            f.retry()
    assert not f.next.exists() and not f.launches
    f.retry()
    monkeypatch.setattr(m, 'ROOT', f.next/'source')
    path = f.next/'follow.json'
    rec = m.gate.read(path)
    del rec['prior_reporting_sha256']
    m.host.save(path, rec)
    with pytest.raises(ValueError, match='REPORTING'):
        m.worker(f.next, offline_only=True)


@pytest.mark.parametrize('scenario', ['r2', 'r3', 'failed-entry', 'failed-duration', 'prior-drift', 'handoff-drift'])
def test_corrected_probe_reverifies_candidate_then_duration_and_old_failure(request, monkeypatch, scenario):
    f = request.getfixturevalue('failed_report' if scenario == 'r2' else 'failed_duration')
    f.retry()
    if scenario == 'prior-drift':
        m.host.save(f.duration / 'data/run/summary.json', {'status': 'changed'})
    monkeypatch.setattr(m, 'ROOT', f.next/'source')
    monkeypatch.setattr(m.candidate, 'source_identity',
                        lambda p: f.initial['release'] if p == f.run / 'runtime' else 'd' * 40)
    calls = []
    proof = dict(candidate_evidence=str(f.run), duration_receipt_sha256='1'*64,
                 duration_qualification_sha256='2'*64,
                 artifact={k: f.initial[k] for k in ('release', 'image_id')})

    def observe(path, record):
        assert path == f.run and record['status'] == m.PASS
        calls.append('verify-candidate')

    def start(checkout, *, profile, **kwargs):
        assert checkout == f.checkout and kwargs['image_id'] == f.initial['image_id']
        assert kwargs['activity_profile'] == 'same-owner-targets-v2'
        assert kwargs['runtime_checkout'] == f.run/'runtime' and kwargs['use_harness']
        if profile == 'duration':
            assert kwargs['reporting_evidence'] == Path(proof['reporting_evidence'])
            assert kwargs['candidate_evidence'] == f.run
        calls.append(profile)
        suffix = '00000001' if profile == 'entry' else '00000002'
        folder = m.host.EVIDENCE / ('trade-bot-offline-soak-' + 'a'*12 + '-' + suffix)
        (folder/'data/run').mkdir(parents=True)
        proof[('reporting' if profile == 'entry' else profile) + '_evidence'] = str(folder)
        m.host.save(folder/'host.json', dict(helper_release='d'*40, checkout=str(checkout)))
        return dict(status='STARTED', evidence_directory=str(folder))

    def wait(folder, profile):
        seconds = m.host.workload_seconds(profile, m.host.ACTIVITY_PROFILE)
        progress = dict(execution=dict(completed_round_trips=2 if profile == 'entry' else 6),
                        elapsed_seconds=seconds, final_accounting='VERIFIED_FLAT',
                        activity_evidence={'running_report': {'exit_margin_seconds': 55}})
        progress.update(f.reader)
        if scenario == 'failed-' + profile:
            progress['reader_process']['reaped'] = False
        if scenario == 'handoff-drift':
            m.host.save(f.duration / 'data/run/summary.json', {'status': 'changed'})
        m.host.save(folder/'data/run/progress.json', progress)
        m.host.save(folder/'data/run/summary.json', {'cgroup_memory': {'peak_bytes': 123}})
        return dict(status='ENTRY_GATE_PASSED' if profile == 'entry' else 'PASSED', progress=progress)

    monkeypatch.setattr(m.candidate, 'verified_stages', observe)
    monkeypatch.setattr(m.host, 'start', start)
    monkeypatch.setattr(m.candidate, 'wait_soak', wait)
    monkeypatch.setattr(m.gate, 'start', lambda *a, **kw: pytest.fail('unrequested release'))
    monkeypatch.setattr(m.gate, 'duration_evidence', lambda *a, **kw: proof)
    result = m.worker(f.next, offline_only=True)
    if scenario in ('failed-entry', 'failed-duration', 'prior-drift', 'handoff-drift'):
        assert result['status'] == 'FAILED'
        if scenario.endswith('-drift'):
            assert calls == ([] if scenario == 'prior-drift' else ['verify-candidate', 'entry'])
            assert result['reason'] == 'PRIOR_DURATION_CHANGED'
        else:
            assert result['reason'] == 'SEPARATE_READER_PROOF_REQUIRED'
            assert calls == ['verify-candidate', 'entry'] + (['duration'] if scenario == 'failed-duration' else [])
        assert m.gate.read(f.next / 'follow.json') == result
        return
    assert result['status'] == m.OFFLINE_PASS
    assert calls == ['verify-candidate', 'entry', 'duration']
    measured = m.status(f.next)['verified_offline']
    assert measured['reporting']['elapsed_seconds'] == 390
    assert measured['reporting']['running_report']['exit_margin_seconds'] == 55
    assert measured['duration']['elapsed_seconds'] == 21480
    for stage in ('reporting', 'duration'):
        assert measured[stage]['reader_process'] == f.reader['reader_process']
    if scenario == 'r3':
        assert proof['reporting_evidence'] != str(f.report) and proof['duration_evidence'] != str(f.duration)
        progress = Path(proof['duration_evidence']) / 'data/run/progress.json'
        original = m.gate.read(progress)
        m.host.save(progress, original | {'reader_process': original['reader_process'] | {'pid': 555}})
        assert m.status(f.next)['status'] == 'INCOMPLETE'
        m.host.save(progress, original)
        assert m.status(f.next)['status'] == m.OFFLINE_PASS
    with pytest.raises(ValueError, match='NO_REPLAY'):
        m.worker(f.next, offline_only=True)
    m.host.save(f.prior, f.record() | {'active_stage': 'duration'})
    assert m.status(f.next)['status'] == 'INCOMPLETE'


@pytest.fixture
def failed_duration(failed_report, monkeypatch):
    """Rebuild the retained chain under a temporary root. Keep the real stopped diagnostic."""
    f = failed_report
    f.r2 = f.next
    f.next = f.output.with_name(f.output.name + '-r3')
    f.r2.mkdir()
    (f.r2 / 'controller.lock').touch()
    f.report = m.host.EVIDENCE / ('trade-bot-offline-soak-' + 'a'*12 + '-4fzepdcv')
    f.duration = m.host.EVIDENCE / ('trade-bot-offline-soak-' + 'a'*12 + '-64zo93zh')
    doc = 'docs/PAPER_DURATION_R2_HOST_20261218.json'
    pin = m.gate.read(m.ROOT / doc)
    pin.update(evidence_directory=str(f.r2), candidate_evidence=str(f.run),
               unit='trade-bot-release-gate-nkxb6ltu-r2.service', candidate_helper_release='c'*40,
               reporting_evidence=str(f.report), duration_evidence=str(f.duration),
               release=f.initial['release'], image_id=f.initial['image_id'])
    record = {k: v for k, v in pin.items() if k not in ('source', 'current', 'evidence_directory')}
    record.update(m.gate.BOUNDARIES, checkout=str(f.checkout), runtime_checkout=str(f.run / 'runtime'))
    pin['prior_reporting_sha256'] = record['prior_reporting_sha256'] = m.prior_reporting_failure('nkxb6ltu', record)
    f.helper = m.host.EVIDENCE / 'helper'
    (f.helper / 'docs').mkdir(parents=True)
    m.host.save(f.helper / doc, pin)
    m.host.save(f.r2 / 'follow.json', record)
    for stage, folder in [('entry', f.report), ('duration', f.duration)]:
        root = folder / 'data/run'
        root.mkdir(parents=True)
        receipt = dict(version='paper-soak-host-v4', name=folder.name, data=str(folder / 'data'),
                       profile=stage, activity_profile=m.host.ACTIVITY_PROFILE,
                       resources=m.host.resources.limits(m.host.resources.PAPER),
                       harness={'release': pin['helper_release']}, synthetic=True, live_enabled=False,
                       **{k: record[k] for k in ('release', 'image_id', 'helper_release', 'checkout')})
        if stage == 'entry':
            m.host.save(root / 'progress.json', {'execution': record['stages'][1]['execution']})
            m.host.save(root / 'summary.json', {'status': 'PASSED'})
        else:
            receipt['duration_prerequisites'] = dict(candidate=str(f.run), reporting=str(f.report),
                reporting_sha256=m.host.digest(m.gate.read(f.report / 'host.json')))
            m.host.save(root / 'progress.json', pin['current']['progress'])
            m.host.save(root / 'summary.json', {'status': 'FAILED', 'child_exit_code': 1})
        m.host.save(folder / 'host.json', receipt)

    f.seals = []
    f.worker = dict(Status='exited', Running=False, ExitCode=1, OOMKilled=False)
    def stopped(folder):
        assert folder == f.duration
        return dict(pin['current'], progress=m.gate.read(folder / 'data/run/progress.json'), worker=f.worker,
                    session_report=dict(source='latest-report.json', status='UNAVAILABLE'), restart_count=0,
                    memory_pressure={}, retained_incidents=dict(status='STORED_EVENTS_READ'),
                    worker_resource_window=None, failure_evidence=[])

    def seal(receipt):
        assert receipt == m.gate.read(f.duration / 'host.json')
        f.seals.append(receipt)

    original = m.host.command
    def command(args):
        value = original(args)
        if args[0] == 'git' and args[3] == 'worktree':
            (f.next / 'source/docs').mkdir()
            m.host.save(f.next / 'source' / doc, pin)
        return value

    monkeypatch.setattr(m, 'ROOT', f.helper)
    monkeypatch.setattr(m.host, 'status', stopped)
    monkeypatch.setattr(m.host, 'verify_duration_prerequisites', seal)
    monkeypatch.setattr(m.host, 'command', command)
    f.retry = lambda: m.start(f.checkout, f.run, f.initial['image_id'],
                              offline_only=True, after_duration_failure=True)
    return f


@pytest.mark.parametrize('mode', ['now', 'delayed', 'lost'])
def test_reader_follow_is_one_offline_reservation(failed_duration, mode):
    f = failed_duration
    earlier = {p: p.read_bytes() for d in (f.output, f.r2, f.report, f.duration) for p in d.rglob('*.json')}
    f.lost_ack = mode == 'lost'
    if mode == 'delayed':
        f.next_upgrade = f.now + 900
    launch = f.retry()
    assert launch['status'] == {'lost': 'LAUNCH_UNCONFIRMED', 'now': 'STARTED', 'delayed': 'OFFLINE_SCHEDULED'}[mode]
    assert launch['offline_only'] and launch['provider_session'] is None
    assert f.retry()['status'] == 'ALREADY_QUEUED'
    command, = f.launches
    assert command[-3:] == ['offline-worker', '--evidence', str(f.next)]
    unit = '--unit=trade-bot-release-gate-nkxb6ltu-r3'
    if mode == 'delayed':
        assert unit in command and '--on-active=2700s' in command
    else:
        assert unit + '.service' in command
    assert f.seals and all(p.read_bytes() == data for p, data in earlier.items())


@pytest.mark.parametrize('damage', ['busy', 'running', 'prior', 'scope', 'identity', 'reason', 'elapsed',
                                    'exit', 'oom', 'link', 'execution', 'seal', 'race', 'helper', 'conflict'])
def test_reader_follow_requires_exact_failure_chain(failed_duration, monkeypatch, damage):
    f = failed_duration
    def change(path, **changes):
        m.host.save(path, m.gate.read(path) | changes)

    if damage == 'busy':
        with (f.r2 / 'controller.lock').open('rb') as lock:
            m.fcntl.flock(lock, m.fcntl.LOCK_EX)
            with pytest.raises(BlockingIOError):
                f.retry()
        assert not f.launches and not f.next.exists()
        return
    if damage == 'prior':
        change(f.prior, updated_at='changed')
    elif damage in ('scope', 'identity', 'helper'):
        change(f.r2 / 'follow.json', **{'scope': {'provider_unit': 'x'}, 'identity': {'image_id': 'x'},
                                      'helper': {'helper_release': 'd'*40}}[damage])
    elif damage in ('running', 'exit', 'oom'):
        f.worker.update({'running': {'Running': True}, 'exit': {'ExitCode': 0}, 'oom': {'OOMKilled': True}}[damage])
    elif damage in ('reason', 'elapsed'):
        change(f.duration / 'data/run/progress.json',
               **({'dashboard_failure': {}} if damage == 'reason' else {'elapsed_seconds': 42}))
    elif damage == 'link':
        change(f.report / 'host.json', qualification_sha256='changed')
    elif damage == 'execution':
        change(f.report / 'data/run/progress.json', execution={})
    elif damage in ('seal', 'race'):
        def verify(receipt):
            if damage == 'seal':
                raise ValueError('DURATION_PREREQUISITES_CHANGED')
            change(f.duration / 'data/run/summary.json', status='changed')
        monkeypatch.setattr(m.host, 'verify_duration_prerequisites', verify)
    with pytest.raises(ValueError):
        if damage == 'conflict':
            m.start(f.checkout, f.run, f.initial['image_id'], offline_only=True,
                    after_reporting_failure=True, after_duration_failure=True)
        else:
            f.retry()
    assert not f.launches and not f.next.exists()


@pytest.mark.parametrize('options', [{}, {'provider_session': '2026-12-21'}, {'offline_only': True, 'provider_session': '2026-12-21'}])
def test_reader_follow_forbids_release(queued, options):
    with pytest.raises(ValueError, match='OFFLINE'):
        m.start(queued.checkout, queued.run, queued.initial['image_id'], after_duration_failure=True, **options)
    assert not queued.launches


@pytest.mark.parametrize('damage', ['missing', 'shared', 'pid', 'shutdown', 'zero', 'mismatch',
                                    'startup', 'transport', 'nan', 'failure'])
def test_reader_coverage_requires_complete_measurements(failed_duration, damage):
    progress = failed_duration.reader
    reader = progress['reader_process']
    assert m.verified_reader(progress) == reader
    if damage == 'missing':
        del progress['reader_process']
    elif damage == 'mismatch':
        progress['report_reads'] -= 1
    elif damage == 'failure':
        progress['observer_failure'] = {'error_class': 'ValueError'}
    else:
        reader.update({'shared': {'pid': reader['owner_pid']}, 'pid': {'pid': True}, 'shutdown': {'reaped': 1},
                       'zero': {'pairs': 0}, 'startup': {'startup_seconds': 11}, 'transport': {'max_pair_seconds': 16},
                       'nan': {'max_pair_seconds': float('nan')}}[damage])
    with pytest.raises(ValueError, match='READER_PROOF'):
        m.verified_reader(progress)


@pytest.mark.parametrize('prior', [False, True])
def test_reader_follow_failure_returns_only_safe_frames(request, monkeypatch, prior):
    f = request.getfixturevalue('failed_duration' if prior else 'queued')
    if prior:
        f.retry()
    else:
        f.save(status=m.PASS)
        f.offline()
        f.next = f.output
        f.duration = f.output / 'duration'
        (f.duration / 'data/run').mkdir(parents=True)
    monkeypatch.setattr(m, 'ROOT', f.next / 'source')
    path = f.next / 'follow.json'
    m.host.save(path, m.gate.read(path) | dict(status='FAILED', active_stage='duration', duration_evidence=str(f.duration)))
    raw = f.duration / 'data/run/progress.json'
    frame = {'file': 'app/mixed/dashboard_projection.py', 'line': 94}
    failure = dict(error_class='OperationalError', message='private text', frames=[frame, {'file': '/private', 'line': 3}])
    m.host.save(raw, {'reader_failure': failure, 'observer_failure': failure})
    monkeypatch.setattr(m.host, 'status', lambda p: {'status': 'FAILED', 'progress': {'status': 'FAILED'}})
    current = m.status(f.next)['current']
    assert 'private' not in str(current)
    assert current['progress']['observer_failure']['frames'] == [frame]
    assert current['progress']['reader_failure']['error_class'] == 'OperationalError'
    raw.unlink()
    assert m.status(f.next)['current']['status'] == 'FAILED'
