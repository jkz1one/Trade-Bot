"""Offline daily operation, at-most-once launch, and failure/restart boundaries."""
import copy
import importlib.util
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.mixed.daily_plan import inspect, schedule
from test_connected_runtime import digest, enrolled
from test_robinhood_read_mapping import AT
from test_robinhood_read_mapping import schemas as schemas  # noqa: F401

spec = importlib.util.spec_from_file_location('paper_daily_test', Path(__file__).parents[1] / 'scripts/paper-daily.py')
daily = importlib.util.module_from_spec(spec)
spec.loader.exec_module(daily)


def dt(text):
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


@pytest.mark.parametrize('now,target,start,close,expiry', [
    ('2026-11-06T22:00:00', '2026-11-09', '2026-11-09T15:00:00+00:00', '2026-11-09T21:00:00+00:00', '2026-11-20'),
    ('2026-11-07T16:00:00', '2026-11-09', '2026-11-09T15:00:00+00:00', '2026-11-09T21:00:00+00:00', '2026-11-20'),
    ('2026-11-26T14:00:00', '2026-11-27', '2026-11-27T15:00:00+00:00', '2026-11-27T18:00:00+00:00', '2026-12-04'),
    ('2026-10-30T13:00:00', '2026-10-30', '2026-10-30T14:00:00+00:00', '2026-10-30T20:00:00+00:00', '2026-11-06'),
])
def test_calendar(now, target, start, close, expiry):
    result = schedule(dt(now))
    assert (result['target_session'], result['start_at'], result['close_at'], result['swing_expiration']) == (target, start, close, expiry)


def test_info_has_no_credentials_or_mutations(tmp_path, schemas, monkeypatch):
    args, _, _ = enrolled(tmp_path, schemas)
    before = digest(tmp_path)
    monkeypatch.setattr('app.mixed.connected_runtime.existing_runtime', lambda *a, **k: pytest.fail('owner write'))
    result = inspect(*args, now=AT)
    assert result['status'] == 'DAILY_INFO'
    assert result['live_enabled'] is False and result['provider_calls'] is False
    assert result['receipt'] is None
    assert 'DAILY_PROFILE_MISMATCH' in result['start_blockers']  # Replay fixture is never enabled.
    assert digest(tmp_path) == before


def test_verified_rollover_reconstructs_receipt_without_reenrollment(tmp_path, schemas):
    from test_feed_rollover import prepared, review, apply
    from app.options.engine import fingerprint

    args, _, _, policy = prepared(tmp_path, schemas)
    reviewed = review(args)
    apply(args, reviewed)
    before = digest(tmp_path)
    result = inspect(*args[:4], now=dt('2026-10-26T13:00:00'))
    assert result['receipt']['policy_sha256'] == fingerprint(policy)
    assert result['receipt']['session_review_sha256'] == reviewed['review_sha256']
    assert result['receipt']['target_session'] == '2026-10-26'
    assert digest(tmp_path) == before


class Fake:
    def __init__(self):
        self.config = {'image_id': 'pinned'}
        self.plan = {**schedule(dt('2026-11-09T14:00:00')),
                     'start_blockers': [], 'automatic_catalog_blockers': [],
                     'owner_state': {'owner_configuration_sha256': 'e' * 64},
                     'swing_history_enrolled': True, 'receipt': None, 'last_runtime_started_at': None}
        self.on = True
        self.calls = []
        self.item = None
        self.running = []
        self.error = None
        self.reported = {'operation': {'state': 'WAITING_FOR_SETUP', 'reasons': ['NO_CONFIRMED_SETUP']},
                         'account_total_fills': 0}

    def enabled(self):
        return self.on

    def verify(self):
        self.calls.append('verify')
        if self.error == 'verify':
            raise ValueError('SCHEDULE_RELEASE_CHANGED_REINSTALL_REQUIRED')

    def active(self):
        return self.running

    def info(self):
        self.calls.append('info')
        return self.plan

    def invoke(self, args):
        self.calls.append(args)
        if self.error == 'capture':
            raise RuntimeError('capture failed')
        return {'evidence_directory': '/original/' + args[-1]}

    def prepare(self, day, info, persist):
        self.calls.append('prepare')
        day['degen_review'] = reviewed_day(self.plan)['degen_review']
        persist()
        if self.error == 'after_enroll':
            raise RuntimeError('receipt save interrupted')

    def preopen(self, target):
        self.calls.append('preopen')
        return {'status': 'PREOPEN_INPUTS_BLOCKED', 'reason': 'INTERPOLATED_BAR'}

    def launch(self, day, info, now, before_run):
        if self.error == 'before_review':
            raise RuntimeError('review unavailable')
        before_run()
        self.calls.append('launch')
        self.item = {'Id': 'b' * 64, 'State': {'Status': 'running', 'ExitCode': 0}}
        if self.error == 'after_launch':
            raise RuntimeError('connection lost')
        return {'container_id': self.item['Id']}

    def container(self, run_id, *, image_id=None):
        return self.item

    def stop(self, run_id, identity, *, image_id=None):
        assert identity == self.item['Id']
        self.calls.append(('stop', run_id, identity))
        self.item['State']['Status'] = 'exited'

    def report(self, run_id, *, expected_container, expected_image):
        assert expected_container == self.item['Id']
        self.calls.append('report')
        return self.reported


def advance(state, backend, now='2026-11-09T14:00:00'):
    saved = []
    daily.tick(state, backend, lambda s: saved.append(copy.deepcopy(s)), dt(now))
    return saved


def ready(backend, state):
    day = reviewed_day(backend.plan)
    state['days'] = {'2026-11-09': dict(day, failures=0)}


@pytest.mark.parametrize('hour', ['14', '15'])
def test_foreign_rollover_never_signals_ready_or_spends_a_launch_attempt(hour):
    backend, state = Fake(), {}
    reviewed_day(backend.plan)
    advance(state, backend, '2026-11-09T' + hour + ':00:00')
    assert state['status'] == 'MISSING_INPUTS' and state['reasons'] == ['DAILY_DEGEN_RECEIPT_REQUIRED']
    assert backend.calls == ['verify', 'info']
    assert 'review_attempts' not in state['days']['2026-11-09']


def test_full_daily_preparation_start_monitor_finish_and_next_session():
    f, state = Fake(), {}
    for _ in range(2):
        saved = advance(state, f)
        assert saved[0]['days']['2026-11-09']['failures'] == 1
    assert [c[-1] for c in f.calls if isinstance(c, list)] == ['2026-11-09']
    assert f.calls.count('prepare') == 1
    advance(state, f)
    assert 'preopen' not in f.calls
    assert state['status'] == 'READY'
    saved = advance(state, f, '2026-11-09T15:00:00')
    assert saved[-1]['days']['2026-11-09']['launch_attempted'] is True
    advance(state, f, '2026-11-09T15:01:00')
    assert state['status'] == 'WAITING_FOR_SETUP'
    assert f.calls.count('launch') == 1
    f.item['State']['Status'] = 'exited'
    f.reported['operation'] = {'state': 'STOPPED', 'reasons': ['BOUNDED_SESSION_ENDED']}
    advance(state, f, '2026-11-09T20:59:00')
    assert state['days']['2026-11-09']['done']
    f.plan.update(schedule(dt('2026-11-09T22:00:00')), receipt=None)
    advance(state, f, '2026-11-09T22:00:00')
    assert state['status'] == 'WAITING_NEXT_SESSION'
    assert state['schedule']['target_session'] == '2026-11-10'


def test_existing_monday_enrollment_reused_without_capture_or_enroll():
    f, state = Fake(), {}
    ready(f, state)
    advance(state, f, '2026-11-09T15:00:00')
    assert f.calls == ['verify', 'info', 'launch']


@pytest.mark.parametrize('error', ['after_enroll', 'after_launch'])
def test_lost_response_adopts_durable_enrollment_or_container(error):
    f, state = Fake(), {}
    f.error = error
    if error == 'after_enroll':
        advance(state, f)
        with pytest.raises(RuntimeError):
            advance(state, f)
        f.error = None
        advance(state, f, '2026-11-09T15:00:00')
        assert f.calls.count('prepare') == 1
    else:
        ready(f, state)
        with pytest.raises(RuntimeError):
            advance(state, f, '2026-11-09T15:00:00')
        f.error = None
        advance(state, f, '2026-11-09T15:01:00')
    assert f.calls.count('launch') == 1


def test_retry_reservations_survive_restart_and_bound_capture_failure():
    f, state = Fake(), {}
    f.error = 'capture'
    for count in range(1, 4):
        with pytest.raises(RuntimeError):
            advance(state, f)
        state = copy.deepcopy(state)
        assert state['days']['2026-11-09']['failures'] == count
    advance(state, f)
    assert state['reasons'][0] == 'PREPARATION_RETRY_LIMIT'
    assert len([c for c in f.calls if isinstance(c, list)]) == 3


@pytest.mark.parametrize('blocker', ['EXISTING_HOLDINGS_OR_UNRESOLVED_ORDERS', 'MODEL_COST_OR_EVIDENCE_UNRESOLVED',
    'MODEL_TOTAL_BUDGET_EXHAUSTED', 'OWNER_NOT_NORMALLY_STOPPED', 'OWNER_HALT_REQUIRES_REVIEW'])
def test_owner_blockers_prevent_mutation(blocker):
    f, state = Fake(), {}
    f.plan['start_blockers'] = [blocker]
    advance(state, f)
    assert state['status'] == 'MISSING_INPUTS' and state['reasons'] == [blocker]
    assert f.calls == ['verify', 'info']


def test_scope_or_carry_requires_exact_binding_without_silent_drop():
    f, state = Fake(), {}
    f.plan['automatic_catalog_blockers'] = ['EXACT_SESSION_BINDINGS_REQUIRED']
    advance(state, f)
    assert state['reasons'] == ['EXACT_SESSION_BINDINGS_REQUIRED']
    ready(f, state)
    advance(state, f, '2026-11-09T15:00:00')
    assert 'launch' not in f.calls and state['reasons'] == ['EXACT_SESSION_BINDINGS_REQUIRED']


def test_no_manual_worker_interference_or_second_run_after_manual_session():
    f, state = Fake(), {}
    f.running = ['trade-bot-connected-manual']
    advance(state, f)
    assert f.calls == ['verify']
    assert state['reasons'] == ['EXISTING_MANUAL_WORKER']
    f.running = []
    f.plan['last_runtime_started_at'] = '2026-11-09T15:00:00+00:00'
    advance(state, f, '2026-11-09T16:00:00')
    assert state['reasons'] == ['SESSION_ALREADY_RUN_TODAY']
    assert 'launch' not in f.calls


@pytest.mark.parametrize('when,reason', [('2026-11-09T20:46:00', 'TOO_LATE_TO_START')])
def test_no_late_launch(when, reason):
    f, state = Fake(), {}
    ready(f, state)
    advance(state, f, when)
    assert state['reasons'] == [reason]


def test_no_after_hours_preparation_and_cached_wait():
    f, state = Fake(), {}
    f.plan.update(schedule(dt('2026-11-06T22:00:00')))
    advance(state, f, '2026-11-06T22:00:00')
    advance(state, f, '2026-11-07T22:00:00')
    assert state['status'] == 'WAITING_NEXT_SESSION'
    assert f.calls.count('info') == 1
    assert 'launch' not in f.calls


@pytest.mark.parametrize('kind', ['pause', 'close'])
def test_exact_identity_stop_and_no_restart(kind):
    f, state = Fake(), {}
    ready(f, state)
    advance(state, f, '2026-11-09T15:00:00')
    f.on = kind != 'pause'
    advance(state, f, '2026-11-09T21:00:00' if kind == 'close' else '2026-11-09T15:01:00')
    assert f.calls[-1] == ('stop', 'daily-20261109', 'b' * 64)
    advance(state, f, '2026-11-09T21:01:00')
    advance(state, f, '2026-11-09T21:02:00')
    assert f.calls.count('launch') == 1
    assert state['status'] == ('PAUSED' if kind == 'pause' else 'FAILED')


def test_uncertain_launch_never_retried_even_on_next_date():
    f, state = Fake(), {}
    ready(f, state)
    advance(state, f, '2026-11-09T15:00:00')
    f.item = None
    advance(state, f, '2026-11-09T15:01:00')
    assert state['status'] == 'FAILED'
    f.plan.update(schedule(dt('2026-11-10T15:00:00')))
    advance(state, f, '2026-11-10T15:00:00')
    assert state['reasons'] == ['LAUNCH_OUTCOME_UNKNOWN_NO_AUTOMATIC_RETRY']
    assert f.calls.count('launch') == 1


def test_replaced_container_never_stopped():
    f, state = Fake(), {}
    ready(f, state)
    advance(state, f, '2026-11-09T15:00:00')
    f.item['Id'] = 'c' * 64
    f.on = False
    with pytest.raises(ValueError, match='IDENTITY_CHANGED'):
        advance(state, f, '2026-11-09T15:01:00')
    assert not any(isinstance(c, tuple) for c in f.calls)


def test_release_change_blocks_all_preparation():
    f, state = Fake(), {}
    f.error = 'verify'
    with pytest.raises(ValueError, match='RELEASE_CHANGED'):
        advance(state, f)
    assert f.calls == ['verify']


def test_units_survive_disconnect_use_calendar_and_have_no_worker_restart():
    units = daily.units(Path('/opt/trade-bot-dashboard'))
    assert 'OnCalendar=*-*-* *:*:00' in units[daily.UNIT + '.timer']
    assert 'Persistent=true' in units[daily.UNIT + '.timer']
    assert 'Type=oneshot' in units[daily.UNIT + '.service']
    assert 'Restart=' not in units[daily.UNIT + '.service']
    with pytest.raises(ValueError):
        daily.units(Path('/opt/inject\nUnit=bad'))


def reviewed_day(info, image='pinned'):
    info['owner_state']['owner_configuration_sha256'] = 'e' * 64
    receipt = info['receipt'] = {'version': 'paper-session-preparation-v1', 'target_session': '2026-11-09',
                                 'policy_sha256': 'a' * 64, 'session_review_sha256': 'd' * 64, 'live_enabled': False}
    return {'run_id': 'daily-20261109', 'receipt': receipt,
            'degen_review': daily.degen_binding(info, image, dict(receipt))}


def test_backend_launch_has_close_bound_and_same_prepared_policy(monkeypatch, tmp_path):
    calls = []
    backend = daily.Backend({'image_id':'pinned', 'max_feed_recoveries': 2}, tmp_path)
    monkeypatch.setattr(daily, 'stamp', lambda: dt('2026-11-09T15:00:02'))
    owner = {'runtime_status':'STOPPED', 'halt_reason':'OPTION_RUNTIME_STOPPED', 'owner_revision':555}
    info = {**schedule(dt('2026-11-09T15:00:00')), 'owner_state':owner}
    def invoke(args):
        calls.append(args)
        if args[0] == 'review-run':
            return {'degen_option_configuration_ready': True, 'live_enabled': False,
                    'image_id':'pinned', 'entry_blockers': sorted(daily.REQUIRED_FAMILY_BLOCKERS), 'binding': {'owner_state':owner, 'policy_sha256': 'a' * 64, 'max_feed_recoveries': 2},
                    'review_sha256': 'd' * 64}
        return {'container_id': 'b' * 64}
    monkeypatch.setattr(backend, 'invoke', invoke)
    day = reviewed_day(info)
    result = backend.launch(day,
        info, dt('2026-11-09T15:00:00'), lambda: calls.append(['attempted']))
    assert result['container_id'] == 'b' * 64
    assert calls[-1] == ['run', '--run-id', 'daily-20261109', '--seconds', '21480',
                         '--resume-flat', '--max-feed-recoveries', '2', '--expected-review', 'd' * 64]
    monkeypatch.setattr(daily, 'stamp', lambda: dt('2026-11-09T15:02:01'))
    with pytest.raises(ValueError, match='WINDOW_EXPIRED'):
        backend.launch(day,
            info, dt('2026-11-09T15:00:00'), lambda: calls.append(['attempted']))


def test_atomic_state_retains_pause_across_install(monkeypatch, tmp_path):
    tmp_path.chmod(0o700)
    monkeypatch.setattr(daily, 'HOME', tmp_path)
    unit_home = tmp_path / 'units'
    unit_home.mkdir()
    monkeypatch.setattr(daily, 'UNIT_HOME', unit_home)
    monkeypatch.setattr(daily.host, 'no_active_session', lambda: None)
    monkeypatch.setattr(daily.host, 'image', lambda release: 'sha256:' + 'b' * 64)
    monkeypatch.setattr(daily.host.h, 'command', lambda args: SimpleNamespace(stdout='a' * 40 if args[1] == 'rev-parse' else ''))
    monkeypatch.setattr(daily.Backend, 'info', lambda self: {**Fake().plan, 'start_blockers': []})
    monkeypatch.setattr(daily.Backend, 'enabled', lambda self: not (tmp_path / 'paused.json').exists())
    commands = []
    monkeypatch.setattr(daily.subprocess, 'run', lambda args, **k: commands.append(args))
    daily.save(tmp_path / 'paused.json', {'requested_at': 'before upgrade'})
    daily.save(tmp_path / 'config.json', {'version': 'paper-daily-v1', 'release': 'a' * 40,
                                        'image_id': 'sha256:' + 'b' * 64, 'max_feed_recoveries': 2})
    first = daily.install()
    second = daily.install()
    assert first['paused'] and second['paused'] and second['updated']
    assert daily.read(tmp_path / 'paused.json')['requested_at'] == 'before upgrade'
    assert commands[-1] == ['systemctl', 'enable', '--now', daily.UNIT + '.timer']
    daily.install(start_timer=False)
    assert commands[-1] == ['systemctl', 'enable', daily.UNIT + '.timer']
    (unit_home / (daily.UNIT + '.timer')).write_text('foreign unit')
    with pytest.raises(ValueError, match='UNMANAGED'):
        daily.install()


@pytest.mark.parametrize('changed', ['missing', 'release', 'image'])
def test_legacy_install_cannot_bypass_release_gates(monkeypatch, tmp_path, changed):
    monkeypatch.setattr(daily, 'HOME', tmp_path)
    monkeypatch.setattr(daily, 'UNIT_HOME', tmp_path / 'units')
    monkeypatch.setattr(daily.host, 'no_active_session', lambda: None)
    monkeypatch.setattr(daily, 'private', lambda *a: None)
    monkeypatch.setattr(daily.host.h, 'command', lambda args: SimpleNamespace(
        stdout='a' * 40 if args[1] == 'rev-parse' else ''))
    config = {'release': 'a' * 40, 'image_id': 'sha256:' + 'b' * 64}
    if changed == 'release':
        config['release'] = 'c' * 40
    if changed != 'missing':
        daily.save(tmp_path / 'config.json', config)
    monkeypatch.setattr(daily.host, 'image', lambda _: 'sha256:' + 'c' * 64)
    monkeypatch.setattr(daily, 'save', lambda *a: pytest.fail('configuration changed'))
    monkeypatch.setattr(daily.subprocess, 'run', lambda *a, **k: pytest.fail('build or systemd action'))
    with pytest.raises(ValueError, match='PAPER_RELEASE_GATES_REQUIRED'):
        daily.install()


def test_separate_helper_install_preserves_runtime_image_and_pause(monkeypatch, tmp_path):
    import json

    monkeypatch.setattr(daily, 'HOME', tmp_path)
    units = tmp_path / 'units'
    units.mkdir()
    monkeypatch.setattr(daily, 'UNIT_HOME', units)
    monkeypatch.setattr(daily.host, 'no_active_session', lambda: None)
    monkeypatch.setattr(daily.host.h, 'command', lambda args: SimpleNamespace(
        stdout='c' * 40 if args[1] == 'rev-parse' else ''))
    monkeypatch.setattr(daily.host, 'image', lambda _: pytest.fail('tag resolution or rebuild'))
    monkeypatch.setattr(daily.Backend, 'info', lambda _: {**Fake().plan, 'start_blockers': []})
    monkeypatch.setattr(daily.Backend, 'enabled', lambda _: False)
    receipt = {'release': 'a' * 40, 'helper_release': 'c' * 40,
               'image_id': 'sha256:' + 'b' * 64, 'helper_binding': {'files': 'bound'}}
    monkeypatch.setattr(daily, 'module', lambda *a: SimpleNamespace(verify=lambda *a, **k: receipt))
    calls = []
    monkeypatch.setattr(daily.subprocess, 'run', lambda args, **k: calls.append(args))
    evidence = tmp_path / 'image-evidence'
    evidence.mkdir()
    receipt['image_evidence'] = str(evidence)
    (tmp_path / 'paused.json').write_text('{"requested_at":"before install"}')
    # Existing private host checks remain in the other real root-user tests.
    monkeypatch.setattr(daily, 'private', lambda *a: None)
    result = daily.install(start_timer=False, runtime_release=receipt['release'],
                           image_id=receipt['image_id'], image_evidence=evidence, release_evidence=evidence)
    config = json.loads((tmp_path / 'config.json').read_text())
    assert config['release'] == 'a' * 40 and config['helper_release'] == 'c' * 40
    assert config['helper_binding'] == receipt['helper_binding']
    assert result['image_id'] == receipt['image_id'] and result['paused']
    assert calls == [['systemctl', 'daemon-reload'], ['systemctl', 'enable', daily.UNIT + '.timer']]
    assert 'before install' in (tmp_path / 'paused.json').read_text()
    for kwargs in ({'start_timer': True}, {'image_evidence': None}, {'release_evidence': None}):
        args = dict(start_timer=False, runtime_release=receipt['release'],
                    image_id=receipt['image_id'], image_evidence=evidence, release_evidence=evidence) | kwargs
        with pytest.raises(ValueError, match='PAUSED_IMAGE_BOUND_INSTALL_REQUIRED'):
            daily.install(**args)


def test_split_helper_backend_pins_original_runtime_and_rejects_changed_helpers(monkeypatch):
    config = {'release': 'a' * 40, 'helper_release': 'c' * 40,
              'image_id': 'sha256:' + 'b' * 64, 'helper_binding': {'files': 'bound'}}
    backend = daily.Backend(config)
    monkeypatch.setenv(daily.host.h.artifact.PIN_ENV, 'sha256:' + '0' * 64)
    monkeypatch.setenv(daily.host.h.artifact.RUNTIME_ENV, '0' * 40)
    monkeypatch.setattr(daily.host.h, 'command', lambda args: SimpleNamespace(
        stdout='c' * 40 if args[1] == 'rev-parse' else ''))
    monkeypatch.setattr(daily, 'module', lambda *a: SimpleNamespace(helper_binding=lambda *a: config['helper_binding']))
    seen = []
    monkeypatch.setattr(daily.subprocess, 'run', lambda command, **kwargs:
                        seen.append(kwargs['env']) or SimpleNamespace(returncode=0, stdout='{"status":"DAILY_INFO"}', stderr=''))
    assert backend.invoke(['daily-info'])['status'] == 'DAILY_INFO'
    assert seen[0][daily.host.h.artifact.RUNTIME_ENV] == config['release']
    assert seen[0][daily.host.h.artifact.PIN_ENV] == config['image_id']
    monkeypatch.setattr(daily, 'module', lambda *a: SimpleNamespace(helper_binding=lambda *a: {'changed': True}))
    with pytest.raises(ValueError, match='SCHEDULE_HELPER_BINDING_CHANGED'):
        backend.invoke(['daily-info'])
    assert len(seen) == 1


def test_daily_info_host_uses_installed_image_readonly_without_auth(monkeypatch):
    seen = []
    monkeypatch.setattr(daily.host, 'image', lambda release: 'pinned-image')
    monkeypatch.setattr(daily.host, 'bundle', lambda image: seen.append(('bundle', image)))
    monkeypatch.setattr(daily.host, 'config_mounts', lambda **k: ['readonly-state'])
    monkeypatch.setattr(daily.host, 'execute', lambda *args: seen.append(args) or {'status': 'DAILY_INFO'})
    result = daily.host.run(SimpleNamespace(operation='daily-info'), 'a' * 40)
    assert result['status'] == 'DAILY_INFO'
    assert seen[-1] == ('pinned-image', 'app.mixed.daily_plan', [
        '--directory', '/state/owner', '--feed-directory', '/state/collector',
        '--policy', '/state/config/policy.json', '--schemas', '/state/config/schemas.json'], ['readonly-state'])


def test_explicit_resume_preserves_same_day_launch_guard(monkeypatch, tmp_path):
    tmp_path.chmod(0o700)
    monkeypatch.setattr(daily, 'HOME', tmp_path)
    daily.save(tmp_path / 'config.json', {'release': 'a' * 40})
    daily.save(tmp_path / 'paused.json', {'requested_at': 'earlier'})
    daily.save(tmp_path / 'state.json', {'attention': 'SESSION_STOPPED_REVIEW_REQUIRED',
               'days': {'2026-11-09': {'launch_attempted': True, 'done': True}}})
    monkeypatch.setattr(daily.Backend, 'verify', lambda self: None)
    monkeypatch.setattr(daily.Backend, 'active', lambda self: [])
    monkeypatch.setattr(daily.Backend, 'info', lambda self: {'start_blockers': ['OWNER_HALT_REQUIRES_REVIEW']})
    with pytest.raises(ValueError, match='NORMALLY_STOPPED'):
        daily.main(['resume'])
    assert (tmp_path / 'paused.json').exists()
    monkeypatch.setattr(daily.Backend, 'info', lambda self: {'start_blockers': []})
    assert daily.main(['resume'])['automatic_failure_retry'] is False
    saved = daily.read(tmp_path / 'state.json')
    assert 'attention' not in saved and saved['days']['2026-11-09']['done']
    assert not (tmp_path / 'paused.json').exists()


@pytest.mark.parametrize('paused', [True, False])
def test_activation_hold_refuses_resume_without_clearing_original_review(monkeypatch, tmp_path, paused):
    tmp_path.chmod(0o700)
    monkeypatch.setattr(daily, 'HOME', tmp_path)
    daily.save(tmp_path / 'config.json', {'release': 'a' * 40})
    daily.save(tmp_path / 'activation.json', {'stage': 'MIGRATION_STARTED'})
    if paused:
        daily.save(tmp_path / 'paused.json', {'requested_at': 'before activation'})
    state = {'attention': 'SESSION_STOPPED_REVIEW_REQUIRED', 'timeout_review': {'run_id': 'retained'},
             'days': {'2026-11-09': {'launch_attempted': True, 'done': True}}}
    daily.save(tmp_path / 'state.json', state)
    monkeypatch.setattr(daily.Backend, 'verify', lambda _: None)
    monkeypatch.setattr(daily.Backend, 'active', lambda _: [])
    monkeypatch.setattr(daily.Backend, 'info', lambda _: {'start_blockers': []})
    with pytest.raises(ValueError, match='RELEASE_ACTIVATION_REVIEW_REQUIRED'):
        daily.main(['resume'])
    assert daily.read(tmp_path / 'state.json') == state
    assert (tmp_path / 'paused.json').exists() is paused
    assert daily.read(tmp_path / 'activation.json')['stage'] == 'MIGRATION_STARTED'
    inspected = daily.main(['status'])
    assert inspected['paused'] and inspected['activation_pending']


def test_activation_hold_blocks_new_tick_even_if_pause_file_is_missing(tmp_path, monkeypatch):
    (tmp_path / 'activation.json').write_text('{"stage":"MIGRATION_STARTED"}')
    backend = daily.Backend({'release': 'a' * 40, 'image_id': 'pinned'}, home=tmp_path)
    monkeypatch.setattr(backend, 'verify', lambda: pytest.fail('preparation during activation'))
    monkeypatch.setattr(backend, 'info', lambda: pytest.fail('owner read during activation'))
    state = {}
    daily.tick(state, backend, lambda _: None, dt('2026-11-09T15:00:00'))
    assert state['status'] == 'PAUSED' and not backend.enabled()
    assert not (tmp_path / 'paused.json').exists()


def test_pause_during_launch_stops_exact_worker_before_lock_release(monkeypatch, tmp_path):
    tmp_path.chmod(0o700)
    monkeypatch.setattr(daily, 'HOME', tmp_path)
    daily.save(tmp_path / 'config.json', {'release': 'a' * 40})
    fake = Fake()
    monkeypatch.setattr(daily, 'Backend', lambda config: fake)
    def launching(state, backend, persist, now):
        state['days'] = {'2026-11-09': {'run_id': 'daily-20261109', 'launch_attempted': True, 'container_id': 'b' * 64}}
        fake.item = {'Id': 'b' * 64, 'State': {'Status': 'running'}}
        fake.on = False
        daily.status(state, 'RUNNING')
    monkeypatch.setattr(daily, 'tick', launching)
    daily.main(['tick'])
    assert fake.calls[-1] == ('stop', 'daily-20261109', 'b' * 64)


def test_stop_remains_available_with_changed_checkout_and_rejects_replaced_worker(monkeypatch, tmp_path):
    backend = daily.Backend({'image_id': 'pinned'}, tmp_path)
    (tmp_path / 'activation.json').write_text('{"stage":"MIGRATION_STARTED"}')
    item = {'Id': 'b' * 64, 'Image': 'pinned', 'Config': {'Labels': {daily.host.LABEL: 'true'}}}
    monkeypatch.setattr(daily.host.h, 'container', lambda *a, **k: item)
    calls = []
    monkeypatch.setattr(daily.host.h, 'docker', lambda *a, **k: calls.append((a, k)))
    monkeypatch.setattr(backend, 'verify', lambda: pytest.fail('stop must not require unchanged checkout'))
    backend.stop('daily-20261109', 'b' * 64)
    assert calls == [(('stop', '--time', '45', 'b' * 64), {'timeout': 55})]
    item['Id'] = 'c' * 64
    with pytest.raises(ValueError, match='IDENTITY_CHANGED'):
        backend.stop('daily-20261109', 'b' * 64)
    item.update(Id='b' * 64, Image='different-image')
    with pytest.raises(ValueError, match='IDENTITY_CHANGED'):
        backend.stop('daily-20261109', 'b' * 64)
    assert len(calls) == 1


def test_real_production_profile_daily_check_keeps_owner_and_budgets(tmp_path, schemas):
    from app.mixed.simulation_profile import configuration
    from app.mixed.continuous_feed import ContinuousFeed
    from app.options.runtime_cli import initialize

    settings, policy = configuration()
    feed, owner = tmp_path / 'feed', tmp_path / 'owner'
    key = tmp_path / 'synthetic-model-key'
    key.write_text('offline-not-transmitted')
    key.chmod(0o600)
    settings = type(settings).model_validate(settings.model_dump() | {
        'key_file': str(key),
        'runtime': settings.runtime.model_dump() | {'feed_file': str(feed / 'feed.json')}})
    initialize(owner, settings, clock=lambda: AT)
    ContinuousFeed(feed, policy, schemas, create=True).close()
    policy_file, schemas_file = tmp_path / 'policy.json', tmp_path / 'schemas.json'
    for path, value in ((policy_file, policy), (schemas_file, schemas)):
        path.write_text(value.model_dump_json())
        path.chmod(0o600)
    before = digest(tmp_path)
    result = inspect(owner, feed, policy_file, schemas_file, now=AT)
    assert 'DAILY_PROFILE_MISMATCH' not in result['start_blockers']
    assert 'EXISTING_HOLDINGS_OR_UNRESOLVED_ORDERS' not in result['start_blockers']
    assert 'MODEL_COST_OR_EVIDENCE_UNRESOLVED' not in result['start_blockers']
    assert result['swing_history_enrolled']
    assert result['automatic_catalog_blockers'] == []
    assert digest(tmp_path) == before


def test_previous_run_image_binding_survives_schedule_upgrade(monkeypatch, tmp_path):
    backend = daily.Backend({'image_id': 'new-image'}, tmp_path)
    item = {'Id': 'b' * 64, 'Image': 'previous-image', 'Config': {'Labels': {daily.host.LABEL: 'true'}},
            'State': {'Status': 'exited', 'ExitCode': 0}}
    monkeypatch.setattr(daily.host.h, 'container', lambda *a, **k: item)
    def report(run_id, *, expected_container, expected_image):
        assert expected_container == item['Id'] and expected_image == 'previous-image'
        return {'operation': {'state': 'STOPPED', 'reasons': ['BOUNDED_SESSION_ENDED']}, 'account_total_fills': 2}
    monkeypatch.setattr(backend, 'report', report)
    state = {'days': {'2026-11-09': {'run_id': 'daily-20261109', 'launch_attempted': True,
                                    'image_id': 'previous-image', 'container_id': 'b' * 64}}}
    advance(state, backend, '2026-11-09T21:00:00')
    assert state['days']['2026-11-09']['done']
    assert state['days']['2026-11-09']['fills'] == 2
    assert state['status'] == 'STOPPED'


def test_unsent_launch_can_be_rereviewed_but_read_failure_budget_survives_restart():
    backend, state = Fake(), {}
    ready(backend, state)
    backend.error = 'before_review'
    for attempt in range(1, 4):
        with pytest.raises(RuntimeError):
            advance(state, backend, '2026-11-09T15:01:00')
        state = copy.deepcopy(state)
        assert state['days']['2026-11-09']['review_attempts'] == attempt
        assert not state['days']['2026-11-09'].get('launch_attempted')
    advance(state, backend, '2026-11-09T15:02:00')
    assert state['reasons'] == ['LAUNCH_REVIEW_RETRY_LIMIT']
    assert 'launch' not in backend.calls


@pytest.mark.parametrize('change', ['revision','failure','image','broader_scope'])
def test_changed_run_review_cannot_launch_or_consume_dispatch_intent(tmp_path, monkeypatch, change):
    backend = daily.Backend({'max_feed_recoveries':2, 'image_id':'pinned'}, tmp_path)
    expected = {'runtime_status':'STOPPED','halt_reason':'OPTION_RUNTIME_STOPPED','owner_revision':12}
    expected['owner_configuration_sha256'] = 'e' * 64
    actual = dict(expected)
    if change == 'revision':
        actual['owner_revision'] += 1
    elif change == 'failure':
        actual.update(runtime_status='FAILED', halt_reason='OPTION_RUNTIME_FAILED')
    def invoke(args):
        if args[0] == 'snapshot':
            return {}
        assert args[0] == 'review-run'
        return {'binding':{'owner_state':actual}, 'image_id':'changed' if change=='image' else 'pinned',
                'entry_blockers': [] if change == 'broader_scope' else sorted(daily.REQUIRED_FAMILY_BLOCKERS)}
    monkeypatch.setattr(backend, 'invoke', invoke)
    info = {**schedule(dt('2026-11-09T15:00:00')), 'owner_state':expected}
    day = reviewed_day(info)
    with pytest.raises(ValueError, match='DAILY_REVIEW_BINDING_CHANGED'):
        backend.launch(day, info, dt('2026-11-09T15:00:00'), lambda: pytest.fail('dispatch marked'))


def test_transient_docker_inspection_error_keeps_run_under_supervision(monkeypatch, tmp_path):
    backend = daily.Backend({'image_id':'pinned'}, tmp_path)
    state = {'days':{'2026-11-09':{'run_id':'daily-20261109','launch_attempted':True}}}
    monkeypatch.setattr(daily.host.h, 'container', lambda *a, **k: None)
    def unavailable(*args, **kwargs):
        raise RuntimeError('Docker unavailable')
    monkeypatch.setattr(daily.host.h, 'docker', unavailable)
    with pytest.raises(RuntimeError):
        advance(state, backend)
    assert not state['days']['2026-11-09'].get('done') and 'attention' not in state


def test_late_docker_response_is_adopted_after_first_empty_listing():
    backend, state = Fake(), {}
    ready(backend, state)
    advance(state, backend, '2026-11-09T15:00:00')
    item, backend.item = backend.item, None
    advance(state, backend, '2026-11-09T15:01:00')
    assert state['days']['2026-11-09']['awaiting_container']
    backend.item = item
    advance(state, backend, '2026-11-09T15:02:00')
    assert state['status'] == 'WAITING_FOR_SETUP' and 'attention' not in state
    assert backend.calls.count('launch') == 1


@pytest.mark.parametrize('docker_state', ['created', 'restarting', 'paused', 'removing', 'unknown'])
def test_transitional_worker_remains_supervised_across_timer_restart(docker_state):
    backend, state = Fake(), {}
    ready(backend, state)
    backend.error = 'after_launch'
    with pytest.raises(RuntimeError):
        advance(state, backend, '2026-11-09T15:00:00')
    backend.item['State']['Status'] = docker_state
    saved = advance(state, backend, '2026-11-09T15:01:00')
    day = state['days']['2026-11-09']
    assert not day.get('done')
    assert saved[0]['days']['2026-11-09']['container_id'] == backend.item['Id']
    assert state['reasons'] == ['WORKER_' + docker_state.upper()]
    assert 'report' not in backend.calls
    backend.item['State']['Status'] = 'running'
    recovered = copy.deepcopy(state)
    advance(recovered, backend, '2026-11-09T15:02:00')
    assert recovered['status'] == 'WAITING_FOR_SETUP'
    assert backend.calls.count('launch') == 1


@pytest.mark.parametrize('docker_state', ['restarting', 'paused'])
def test_stop_policy_still_applies_during_worker_transition(docker_state):
    backend, state = Fake(), {}
    ready(backend, state)
    advance(state, backend, '2026-11-09T15:00:00')
    backend.item['State']['Status'] = docker_state
    backend.on = False
    advance(state, backend, '2026-11-09T15:01:00')
    assert backend.calls[-1] == ('stop', 'daily-20261109', backend.item['Id'])
    assert state['status'] == 'STOPPING'


@pytest.mark.parametrize('docker_state,exit_code', [('dead', 0), ('exited', 1)])
def test_abnormal_worker_reports_failure_on_the_final_tick(docker_state, exit_code):
    backend, state = Fake(), {}
    ready(backend, state)
    advance(state, backend, '2026-11-09T15:00:00')
    backend.item['State'].update(Status=docker_state, ExitCode=exit_code)
    backend.reported['operation'] = {'state': 'STOPPED', 'reasons': ['BOUNDED_SESSION_ENDED']}
    advance(state, backend, '2026-11-09T16:00:00')
    assert state['status'] == 'FAILED'
    assert state['days']['2026-11-09']['done']
    assert state['reasons'] == ['SESSION_STOPPED_REVIEW_REQUIRED']


def test_controller_saves_real_report_for_dead_worker_without_session_clocks(tmp_path, monkeypatch):
    import json
    import os

    backend = daily.Backend({'image_id': 'sha256:' + 'c' * 64}, tmp_path)
    item = {'Id': 'b' * 64, 'State': {'Status': 'dead', 'ExitCode': 0,
            'StartedAt': '0001-01-01T00:00:00Z', 'FinishedAt': '0001-01-01T00:00:00Z'}}
    run_id = 'daily-20261109'
    docker = tmp_path / 'docker'
    docker.write_text('#!/bin/sh\n[ "$1" = inspect ] || exit 1\ncat "$(dirname "$0")/inspection.json"\n')
    docker.chmod(0o700)
    (tmp_path / 'inspection.json').write_text(json.dumps({'state': item['State'], 'label': 'bound',
        'id': item['Id'], 'image': backend.config['image_id'], 'cmd': []}))
    monkeypatch.setenv('PATH', str(tmp_path) + os.pathsep + os.environ['PATH'])
    monkeypatch.setattr(backend, 'container', lambda *a, **kw: item)
    state = {'days': {'2026-11-09': {'run_id': run_id, 'launch_attempted': True, 'container_id': item['Id']}}}
    advance(state, backend, '2026-11-09T16:01:00')
    day = state['days']['2026-11-09']
    assert state['status'] == 'FAILED' and day['done']
    assert day['operation']['reasons'] == ['CONTAINER_DEAD']
    saved = json.loads((tmp_path / (run_id + '-report.json')).read_text())
    assert saved['run_execution']['status'] == 'UNAVAILABLE'
    assert saved['run_issues'] == ['SESSION_WINDOW_UNAVAILABLE']


def test_failed_snapshot_review_is_bound_to_one_saved_container_and_owner():
    from app.mixed.daily_plan import failed_snapshot_read
    import json, sqlite3
    owner = {"runtime_status": "FAILED", "halt_reason": "OPTION_RUNTIME_FAILED", "entry_halted": True,
             "runtime_generation": 2, "owner_revision": 4}
    with sqlite3.connect(":memory:") as db:
        db.row_factory = sqlite3.Row
        db.execute("CREATE TABLE execution_events(sequence INTEGER PRIMARY KEY,kind,payload)")
        def add(kind, payload):
            db.execute("INSERT INTO execution_events(kind,payload) VALUES(?,?)", (kind, json.dumps(payload)))
        add("OPTION_RUNTIME_STARTED", {"generation": 2})
        add("FIXTURE_READ_FAILED", {"operation": "snapshot", "error_class": "FixtureProcessTimeout"})
        add("MANUAL_HALT", {"reason": "OPTION_RUNTIME_FAILED"})
        add("OPTION_RUNTIME_STOPPED", {"failed": True})
        assert failed_snapshot_read(db, owner)
        db.execute("UPDATE execution_events SET payload=? WHERE sequence=3", (json.dumps({"reason": "OPERATOR_HALT"}),))
        assert not failed_snapshot_read(db, owner)
    info = {"owner_state": owner, "failed_snapshot_read": True,
            "start_blockers": ["OWNER_NOT_NORMALLY_STOPPED", "OWNER_HALT_REQUIRES_REVIEW"],
            "last_runtime_started_at": "2026-11-10T15:01:00+00:00"}
    day = {"run_id": "daily-20261110", "launch_attempted": True, "done": True,
           "container_id": "saved", "image_id": "original"}
    state = {"days": {"2026-11-10": day}, "attention": "SESSION_STOPPED_REVIEW_REQUIRED"}
    report = {"run_id": day["run_id"], "status": "SAVED_SESSION_REPORT", "live_enabled": False,
              "window_start": "2026-11-10T15:00:00+00:00", "window_end": "2026-11-10T15:13:22+00:00",
              "worker_exit": {"exit_code": 2, "failures": [{"component": "RUNTIME", "error_class": "FixtureProcessTimeout"}]}}
    backend = SimpleNamespace(container=lambda run, image_id: {"Id": "saved", "State": {
        "Status": "exited", "ExitCode": 2, "OOMKilled": False}}, report=lambda run, **kwargs: report)
    assert daily.review_timeout(state, backend, info, day["run_id"]) == owner
    report["worker_exit"]["failures"].append({"component": "COLLECTOR"})
    with pytest.raises(ValueError, match="SAVED_DAILY_READ_TIMEOUT_REQUIRED"):
        daily.review_timeout(state, backend, info, day["run_id"])
    assert not daily.timeout_owner(dict(info, start_blockers=info["start_blockers"]+["EXISTING_HOLDINGS_OR_UNRESOLVED_ORDERS"]))


def test_publish_status_exports_only_bounded_evidence_from_saved_worker(tmp_path, monkeypatch):
    import json
    from app.options.engine import fingerprint
    exports = tmp_path / 'exports'
    exports.mkdir(mode=0o700)
    folder = exports / 'connected-price-options-v1'
    folder.mkdir()
    folder.chmod(0o711)
    monkeypatch.setattr(daily.host, 'EXPORTS', exports)
    monkeypatch.setattr(daily, 'HOME', tmp_path)
    binding = {'destination': '/exports/'+folder.name, 'publisher_uid': 0, 'population_id':'connected-simulation-1000-v1'}
    daily.save(folder / 'binding.json', binding)
    run = 'daily-20261110'
    report = {'run_id':run, 'operation':{'state':'FAILED'}, 'session_timing':{'elapsed_seconds':802.3},
              'worker_exit':{'failures':[{'component':'RUNTIME','error_class':'FixtureProcessTimeout','private':'DO_NOT_EXPORT'}]},
              'runtime_evidence':{'feed':'STALE','heartbeat':'STALE'}, 'run_execution':{'entry_fills':0,'exit_fills':0}}
    daily.save(tmp_path/(run+'-report.json'), report)
    daily.publish_status({'status':'FAILED', 'days':{'2026-11-10':{'run_id':run, 'launch_attempted':True}}})
    raw = (folder/'paper-status.json').read_text()
    assert 'DO_NOT_EXPORT' not in raw and json.loads(raw)['binding_sha256'] == fingerprint(binding)
    result = daily.desk_health.display(folder, fingerprint(binding), 0, daily.stamp())
    assert result['title'] == 'Failed' and '13m 22s' in result['session']
    assert result['exit_fills'] == 0 and result['failure'] == 'Local simulation subprocess timed out.'


@pytest.mark.parametrize('changed', [False, True])
def test_timeout_approval_is_single_use_and_changes_cannot_pass_daily_gate(changed):
    f, state = Fake(), {}
    ready(f, state)
    owner = {'runtime_status':'FAILED', 'entry_halted':True, 'halt_reason':'OPTION_RUNTIME_FAILED',
             'owner_revision':1432, 'runtime_generation':15, 'owner_configuration_sha256': 'e' * 64}
    f.plan.update(owner_state=owner, failed_snapshot_read=True,
                  start_blockers=['OWNER_NOT_NORMALLY_STOPPED','OWNER_HALT_REQUIRES_REVIEW'])
    state['timeout_review'] = dict(owner)
    if changed:
        owner['owner_revision'] += 1
    advance(state, f, '2026-11-09T15:00:00')
    if changed:
        assert state['status'] == 'MISSING_INPUTS' and 'launch' not in f.calls
    else:
        assert state['status'] == 'RUNNING' and 'timeout_review' not in state
        assert f.calls.count('launch') == 1


@pytest.mark.parametrize('kind', [ValueError, OSError, RuntimeError])
def test_daily_info_cli_reports_failure_location_without_private_message(kind, monkeypatch, capsys):
    import json
    import sys
    from app.mixed import daily_plan

    def fail(*args):
        raise kind('PRIVATE_ACCOUNT_DETAILS')

    monkeypatch.setattr(daily_plan, 'inspect', fail)
    monkeypatch.setattr(sys, 'argv', ['daily-info', '--directory', '/unused',
        '--feed-directory', '/unused', '--policy', '/unused', '--schemas', '/unused'])
    with pytest.raises(SystemExit) as stopped:
        daily_plan.main()
    assert stopped.value.code == 2
    output = capsys.readouterr()
    report = json.loads(output.out)
    assert report['reason'] == 'DAILY_INFO_UNAVAILABLE'
    assert report['failure']['error_class'] == kind.__name__
    assert report['failure']['frames'][-1]['file'] == 'app/mixed/daily_plan.py'
    assert report['provider_calls'] is report['state_modified'] is False
    assert 'PRIVATE' not in output.out + output.err


def test_original_capture_failure_is_retained_without_provider_text():
    report = {'status': 'CAPTURE_FAILED', 'evidence_directory': '/root/trade-bot-options-proof-example',
              'exit_code': 1, 'failure': {'stage': 'VALIDATE_PLAN',
              'error_classes': ['ExceptionGroup', 'SchemaContractChanged'],
              'schema_sha256': 'a'*64, 'completed_reads': 0,
              'schema_changes': {'compatible': False, 'limit_reached': False, 'changes': [
                  {'path': ['get_equity_historicals', 'outputSchema', 'required'], 'change': 'CHANGED'}]},
              'private': 'DO_NOT_EXPORT'}}
    item = daily.step_failure(daily.starter.StepFailed('private', step='capture-session', report=report))
    assert item['failure']['error_classes'] == ['ExceptionGroup', 'SchemaContractChanged']
    assert item['failure']['schema_changes']['changes'][0]['path'][-1] == 'required'
    assert item['evidence_directory'] == report['evidence_directory']
    assert 'DO_NOT_EXPORT' not in str(item) and 'private' not in str(item)


def test_controller_retains_original_stage_across_three_failures_and_retry_limit(tmp_path, monkeypatch):
    tmp_path.chmod(0o700)
    monkeypatch.setattr(daily, 'HOME', tmp_path)
    daily.save(tmp_path/'config.json', {'release': 'a'*40})
    daily.save(tmp_path/'state.json', {'days': {'2026-11-18': {'done': True, 'run_id': 'daily-20261118'}}})
    fake = Fake()
    fake.plan.update(schedule(dt('2026-11-20T14:00:00')))
    def fail(args):
        raise daily.starter.StepFailed('private provider text', step='capture-session', report={
            'status': 'CAPTURE_FAILED', 'evidence_directory': '/root/trade-bot-options-proof-example',
            'failure': {'stage': 'VALIDATE_PLAN', 'error_classes': ['SchemaContractChanged'], 'completed_reads': 0}})
    fake.invoke = fail
    monkeypatch.setattr(daily, 'Backend', lambda config: fake)
    monkeypatch.setattr(daily, 'stamp', lambda: dt('2026-11-20T14:00:00'))
    monkeypatch.setattr(daily, 'publish_status', lambda state: None)
    for _ in range(4):
        daily.main(['tick'])
    state = daily.read(tmp_path/'state.json')
    assert state['status'] == 'MISSING_INPUTS' and state['reasons'][0] == 'PREPARATION_RETRY_LIMIT'
    today = state['days']['2026-11-20']
    assert today['failures'] == 3 and today['last_failure']['failure']['stage'] == 'VALIDATE_PLAN'
    assert today['last_failure']['failure']['error_classes'] == ['SchemaContractChanged']
    assert 'private' not in str(state)
    assert state['days']['2026-11-18'] == {'done': True, 'run_id': 'daily-20261118'}


def test_non_capture_host_error_retains_module_class_and_frames_only():
    report = {'module': 'app.mixed.daily_plan', 'exit_code': 2,
              'failure': {'error_class': 'OperationalError', 'private': 'DO_NOT_EXPORT',
                          'frames': [{'file': 'app/mixed/daily_plan.py', 'line': 123}]}}
    result = daily.step_failure(daily.starter.StepFailed('private', step='daily-info', report=report))
    assert result['module'] == 'app.mixed.daily_plan'
    assert result['failure'] == {'error_class': 'OperationalError', 'frames': [{'file': 'app/mixed/daily_plan.py', 'line': 123}]}
    assert 'DO_NOT_EXPORT' not in str(result)


def test_local_capture_reason_survives_host_controller_and_release_sanitizers():
    import json
    raw = {'status': 'FAILED', 'reason': 'STRIKE_LISTING_EMPTY',
           'failure': {'stage': 'STRIKE_DISCOVERY', 'causes': [{'error_class': 'ValueError'}]},
           'private': 'DO_NOT_EXPORT'}
    safe = daily.host.capture_failure(json.dumps(raw))
    item = daily.step_failure(daily.starter.StepFailed('private', step='capture-session',
        report={'status': 'CAPTURE_FAILED', 'failure': safe, 'exit_code': 1}))
    assert item['failure']['reason'] == 'STRIKE_LISTING_EMPTY'
    assert item['failure']['stage'] == 'STRIKE_DISCOVERY'
    assert item['failure']['error_classes'] == ['ValueError']
    assert 'DO_NOT_EXPORT' not in str(item)
    raw['reason'] = 'PRIVATE_VALUE'
    assert 'reason' not in daily.host.capture_failure(json.dumps(raw))
