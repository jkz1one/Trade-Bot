"""A reviewed schedule start must preserve the failed session and all subsequent stop requests."""
import fcntl
import importlib.util
import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.mixed.daily_plan import schedule

ROOT = Path(__file__).parents[1]
NOW = datetime(2026, 12, 28, 21, 2, tzinfo=UTC)


def helper():
    spec = importlib.util.spec_from_file_location('resume', ROOT/'scripts/paper-daily-resume.py')
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.fixture
def installed(tmp_path, monkeypatch):
    """Real metadata files, leases, daily review, activation, tick and dashboard. No system manager or Docker."""
    m = helper()
    h, stage, d = m.h, m.stage, m.daily
    m.JOB, h.JOB, h.REVIEW = tmp_path/'resume', tmp_path/'handoff', tmp_path/'review'
    stage.HOME, stage.OWNER, stage.LOCK = tmp_path, tmp_path/'owner', tmp_path/'release.lock'
    h.CHECKOUT, h.m.folder = ROOT, tmp_path/'release'
    d.HOME, d.UNIT_HOME = tmp_path/'daily', tmp_path/'units'
    m.PAUSE, m.ACTIVATION = d.HOME/'paused.json', d.HOME/'activation.json'
    d.host.EXPORTS, d.host.LOCK, h.reader.LOCK = tmp_path/'export', tmp_path/'host.lock', tmp_path/'reader.lock'
    output = d.host.EXPORTS/'connected-price-options-v1'
    for path in (h.JOB, h.REVIEW, stage.OWNER, h.m.folder, d.HOME, d.UNIT_HOME, d.host.EXPORTS):
        path.mkdir(mode=0o700)
    output.mkdir()
    output.chmod(0o711)
    lock = stage.OWNER/'options.db.runtime.lock'
    for path in (d.HOME/'controller.lock', d.host.LOCK, lock):
        path.touch(mode=0o600)
    if os.geteuid():
        d.private = Mock()
        h.reader.os = SimpleNamespace(**(vars(os) | {'geteuid': lambda: 0, 'fstat': lambda fd:
                                       SimpleNamespace(st_mode=os.fstat(fd).st_mode, st_uid=0)}))
        d.os = SimpleNamespace(**(vars(os) | {'geteuid': lambda: 0}))
        m.display = lambda before: {'state': d.read(d.HOME/'state.json')['status']}
    monkeypatch.chdir(ROOT)
    for key in (h.reader.artifact.PIN_ENV, h.reader.artifact.RUNTIME_ENV):
        monkeypatch.setenv(key, 'parent')
    h.access = Mock()
    stage.r3.require_volume = stage.capacity = stage.host.idle = stage.host.resources.require_capacity = Mock()
    d.host.no_active_session = Mock()
    stage.admin.source_identity = lambda path: m.INSTALL['admin'] if path.name == 'handoff-source' else h.TARGET
    d.stamp = lambda: NOW
    d.save(h.JOB/'result.json', m.EXPECTED)
    d.save(h.JOB/'reservation.json', {'action': 'INSTALL_PAUSED', 'admin': m.INSTALL['admin'],
           'helper': h.TARGET, 'session': m.EXPECTED['session']})
    d.save(m.ACTIVATION, {'reason': 'RELEASE_ACCOUNT_MIGRATION', 'evidence_directory': str(h.m.folder),
           'release': stage.r3.PIN['release'], 'helper_release': stage.r3.PIN['helper_release']})
    d.save(m.PAUSE, {'requested_at': 'original'})
    run_id = stage.TIMEOUT_RUN
    original = {'run_id': run_id, 'done': True, 'launch_attempted': True, 'image_id': 'old', 'container_id': 'saved'}
    state = {'attention': 'SESSION_STOPPED_REVIEW_REQUIRED', 'days': {'2026-11-23': original},
             'status': 'FAILED', 'reasons': ['SESSION_STOPPED_REVIEW_REQUIRED']}
    d.save(d.HOME/'state.json', state)
    d.save(d.HOME/(run_id+'-report.json'), {'run_id': run_id, 'original': True})
    review = {'summary': h.EXPECTED, 'image_evidence': '/receipt', 'image_receipt_sha256': 'reviewed'}
    d.save(h.REVIEW/'result.json', review)
    owner = {'runtime_status': 'FAILED', 'entry_halted': True, 'halt_reason': 'OPTION_RUNTIME_FAILED',
             'owner_revision': 9412, 'runtime_generation': 3, 'owner_configuration_sha256': 'test'}
    d.save(h.m.folder/'release.json', {'retained_timeout_review': owner})
    plan = {'installation': {'inputs': {}}}
    d.save(stage.HOME/'ready.json', plan)
    prior = {'image_id': h.m.image, 'release': stage.r3.PIN['release'], 'max_feed_recoveries': 2}
    check = m.load(ROOT, 'paper-image-check')
    config = dict(prior, helper_release=h.TARGET, helper_binding=check.helper_binding(ROOT, h.TARGET),
                  image_evidence='/receipt', release_evidence=m.EXPECTED['evidence_directory'])
    d.save(d.HOME/'config.json', config)
    binding = {'destination': '/exports/'+output.name, 'publisher_uid': 0, 'population_id': 'connected-simulation-1000-v1'}
    d.save(output/'binding.json', binding)
    for unit, body in d.units(ROOT).items():
        (d.UNIT_HOME/unit).write_text(body)
    before = {'review': review, 'plan': plan, 'holds': h.holds(), 'config': prior, 'owner': {'native': 'matched'},
              'units': d.units(ROOT), 'workers': {'unchanged': True}, 'reader': h.reader.digest('reader'),
              'snapshot': {'binding_sha256': h.reader.digest(binding)}}
    d.save(h.JOB/'previous-installation.json', before)
    h.reader.workers = Mock(return_value=before['workers'])
    h.reader.identity = lambda value: value
    h.reader.container = lambda *args: 'reader'
    h.reader.wait_ready = Mock()
    def verify_account(plan):
        for path in (stage.LOCK, h.reader.LOCK, d.HOME/'controller.lock', d.host.LOCK, lock):
            with path.open('rb') as f, pytest.raises(BlockingIOError):
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    h.m.verify_account = verify_account
    gate = m.load(ROOT, 'paper-release-gate')
    gate.LOCK = tmp_path/'gate.lock'
    gate.verify = Mock(return_value=stage.r3.PIN['offline_receipts'] | config | {
        'target_session': m.EXPECTED['session'], 'image_receipt_sha256': 'reviewed',
        'migration_source_identity': before['owner']})
    release = m.load(ROOT, 'paper-release')
    release.daily = d
    maintenance = {'next_upgrade_usec': 3600_000_000, 'observed_usec': 1}
    modules = {'paper-follow': SimpleNamespace(upgrade_window=lambda: maintenance), 'paper-daily': d, 'paper-release': release, 'paper-release-gate': gate,
               'paper-session-report': SimpleNamespace(verify_stopped_display=lambda *args: h.EXPECTED['reporter'])}
    m.load = lambda root, name: modules[name]
    prior_load = h.load
    h.load = lambda root, name: modules[name] if name in modules else prior_load(root, name)
    session = schedule(NOW)
    info = dict(session, status='DAILY_INFO', owner_state=owner, receipt=None,
                last_runtime_started_at='2026-11-23T15:00:00+00:00', automatic_catalog_blockers=[],
                start_blockers=['OWNER_NOT_NORMALLY_STOPPED', 'OWNER_HALT_REQUIRES_REVIEW'],
                failed_snapshot_read=True, provider_calls=False, state_modified=False, live_enabled=False,
                trading_ready=False)
    report = {'run_id': run_id, 'container_id': 'saved', 'image_id': 'old', 'status': 'SAVED_SESSION_REPORT',
              'window_start': info['last_runtime_started_at'], 'window_end': '2026-11-23T15:13:22+00:00',
              'live_enabled': False, 'worker_exit': {'exit_code': 2, 'failures': [
                  {'component': 'RUNTIME', 'error_class': 'FixtureProcessTimeout'}]}}
    def run(args, release):
        assert args.operation == 'daily-info' and release == prior['release']
        return info
    d.host.run = run
    h.reader.command = lambda argv: SimpleNamespace(stdout=h.TARGET if argv[1] == 'rev-parse' else '')
    d.Backend.verify = d.Backend.verify_helper
    d.Backend.info = lambda self: info
    d.Backend.active = lambda self: []
    d.Backend.container = lambda *a, **kw: {'Id': 'saved', 'State': {'Status': 'exited', 'ExitCode': 2, 'OOMKilled': False}}
    def reporter(argv, **kwargs):
        assert argv[-4:] == ['--expected-container', 'saved', '--expected-image', 'old']
        with h.m.existing_lock(lock):
            return SimpleNamespace(stdout=json.dumps(report))
    d.subprocess = SimpleNamespace(run=reporter)
    service = SimpleNamespace(enabled=False, active=False, starts=0, elapsed=0, fail=False, no_tick=False)
    def command(argv):
        assert argv[0] == 'systemctl'
        if argv[1] == 'is-enabled':
            return 'enabled'
        if argv[1] == 'start':
            assert argv[2:] == [m.TIMER] and m.PAUSE.exists() and m.ACTIVATION.exists()
            service.starts += 1
            if service.fail:
                raise OSError('private detail')
            service.active = True
            with pytest.raises(BlockingIOError), h.m.existing_lock(d.HOME/'controller.lock'):
                pytest.fail('catch-up entered the controller')
            return ''
        assert argv[1] == 'show'
        return 'active' if argv[-1] == m.TIMER and service.active else 'inactive'
    stage.host.command = command
    def advance(seconds):
        service.elapsed += seconds
        if service.no_tick:
            return
        with h.m.existing_lock(d.HOME/'controller.lock'):
            current = d.read(d.HOME/'state.json')
            backend = d.Backend(config, home=d.HOME)
            d.tick(current, backend, lambda state: d.save(d.HOME/'state.json', state), NOW)
            d.save(d.HOME/'state.json', current)
            d.publish_status(current)
    m.time = SimpleNamespace(sleep=advance, monotonic=lambda: service.elapsed)
    req = {'admin': h.TARGET, 'action': 'RESUME_DAILY_PAPER', 'at': NOW.isoformat(), 'installed': m.EXPECTED,
           'before_sha256': stage.host.digest(before), 'schedule': {k: info[k] for k in ('target_session', *m.TIMES)}}
    return SimpleNamespace(m=m, d=d, request=req, service=service, info=info, report=report, gate=gate,
                           before=before, release=release, maintenance=maintenance)


def execute(ctx):
    m = ctx.m
    m.JOB.mkdir(mode=0o700)
    ctx.d.save(m.JOB/'request.json', ctx.request)
    return m.worker()


def test_timer_catchup_excluded_then_real_tick_and_display_observed(installed):
    c = installed
    m, d = c.m, c.d
    original = d.HOME/'daily-20261123-report.json'
    report = original.read_bytes()
    result = execute(c)
    assert result['status'] == 'PAPER_SCHEDULE_RESUMED', result
    assert result['prepare_at'] == '2026-12-29T09:00:00-05:00' and result['start_at'] == '2026-12-29T10:00:00-05:00'
    assert result['live_enabled'] is result['trading_ready'] is False
    assert not m.PAUSE.exists() and not m.ACTIVATION.exists()
    state = d.read(d.HOME/'state.json')
    assert state['days'] == c.before['holds']['state.json']['days'] and not state.get('attention')
    assert state['timeout_review'] == c.info['owner_state'] and state['status'] == 'WAITING_NEXT_SESSION'
    assert original.read_bytes() == report and d.read(m.JOB/original.name) == c.report
    assert d.read(m.JOB/'review.json')['original_holds'] == c.before['holds']
    assert d.read(m.JOB/'paused.json') == {'requested_at': 'original'}
    c.gate.verify.assert_called_once_with(Path(m.EXPECTED['evidence_directory']), helper_root=ROOT,
                                           require_current_provider=False)
    snapshot = m.reserve()
    assert snapshot['dashboard']['state'] == 'WAITING_NEXT_SESSION' and c.service.starts == 1
    assert 'failure' not in snapshot['dashboard'] and snapshot['owner_available_bytes'] > 0
    with pytest.raises(FileExistsError):
        m.worker()
    d.save(m.PAUSE, {'requested_at': 'subsequent'})
    assert m.reserve()['status'] == 'SCHEDULE_NOW_HELD' and c.service.starts == 1


@pytest.mark.parametrize('fault, step', [
    ('new-pause', 'REQUEST'), ('late', 'REQUEST'), ('evidence', 'REQUEST'), ('image', 'INSTALLATION'),
    ('account', 'INSTALLATION'), ('units', 'INSTALLATION'), ('maintenance', 'INSTALLATION'), ('space', 'INSTALLATION'), ('budget', 'TIMEOUT_REVIEW'),
    ('holding', 'TIMEOUT_REVIEW'), ('failure', 'TIMEOUT_REVIEW'), ('owner', 'TIMEOUT_REVIEW'),
    ('unknown', 'TIMEOUT_REVIEW'), ('before-commit', 'RECHECK'), ('timer', 'TIMER'),
    ('lost-clear', 'TIMER'), ('no-tick', 'FIRST_TICK'),
])
def test_failed_preconditions_keep_paper_held(installed, fault, step):
    c = installed
    m, d = c.m, c.d
    if fault == 'new-pause':
        d.save(m.PAUSE, {'reason': 'manual'})
    elif fault == 'late':
        c.request['at'] = (NOW - timedelta(minutes=5)).isoformat()
    elif fault == 'evidence':
        d.save(m.h.JOB/'result.json', dict(m.EXPECTED, scheduler_resumed=True))
    elif fault == 'image':
        c.gate.verify.return_value['image_id'] = 'other'
    elif fault == 'account':
        m.h.m.verify_account = Mock(side_effect=ValueError('ACCOUNT_REVIEW_REQUIRED'))
    elif fault == 'space':
        m.stage.capacity = Mock(side_effect=ValueError('INSTALL_STORAGE_REQUIRED'))
    elif fault == 'maintenance':
        c.maintenance['next_upgrade_usec'] = 500_000_000
    elif fault == 'units':
        (d.UNIT_HOME/m.TIMER).write_text('unexpected')
    elif fault in ('holding', 'budget'):
        c.info['start_blockers'].append('EXISTING_HOLDINGS_OR_UNRESOLVED_ORDERS' if fault == 'holding'
                                        else 'MODEL_TOTAL_BUDGET_EXHAUSTED')
    elif fault == 'failure':
        c.report['worker_exit']['failures'].append({'component': 'COLLECTOR'})
    elif fault == 'owner':
        c.info['owner_state']['owner_revision'] += 1
    elif fault == 'unknown':
        c.before['holds']['state.json']['days']['2026-11-24'] = {'launch_attempted': True}
        d.save(m.h.JOB/'previous-installation.json', c.before)
        d.save(d.HOME/'state.json', c.before['holds']['state.json'])
        c.request['before_sha256'] = m.stage.host.digest(c.before)
    elif fault == 'before-commit':
        d.host.run = Mock(side_effect=[c.info, dict(c.info, receipt={'foreign': True})])
    elif fault == 'timer':
        c.service.fail = True
    elif fault == 'lost-clear':
        c.release.clear_activation_hold = Mock(side_effect=OSError('private detail'))
    elif fault == 'no-tick':
        c.service.no_tick = True
    result = execute(c)
    assert result['status'] == 'REVIEW_REQUIRED' and result['step'] == step, result
    assert 'private detail' not in str(result)
    assert c.service.starts == int(step in ('TIMER', 'FIRST_TICK'))
    assert d.read(m.PAUSE) == ({'reason': 'manual'} if fault == 'new-pause' else {'requested_at': 'original'})
    assert m.ACTIVATION.exists() == (fault != 'no-tick')
    assert d.read(d.HOME/'daily-20261123-report.json')['original']
    assert m.reserve().items() >= result.items()


@pytest.mark.parametrize('which', ['before-move', 'after-move'])
def test_racing_operator_pause_wins(installed, monkeypatch, which):
    c = installed
    m, d = c.m, c.d
    original = Path.rename
    def race(self, path):
        if self == m.PAUSE and which == 'before-move':
            d.save(m.PAUSE, {'reason': 'newer pause'})
        result = original(self, path)
        if self == m.PAUSE and which == 'after-move':
            d.save(m.PAUSE, {'reason': 'newer pause'})
        return result
    monkeypatch.setattr(Path, 'rename', race)
    result = execute(c)
    assert result['status'] == 'REVIEW_REQUIRED' and result['reason'] == 'PAUSE_CHANGED'
    assert d.read(m.PAUSE) == {'reason': 'newer pause'} and m.ACTIVATION.exists()
    assert d.read(d.HOME/'state.json') == c.before['holds']['state.json']


@pytest.mark.parametrize('now,scheduled', [
    (datetime(2026, 12, 28, 20, 18, tzinfo=UTC), True), (NOW, False),
])
def test_operator_authorization_is_one_shot_and_uses_image_calendar(installed, now, scheduled):
    c = installed
    m, d = c.m, c.d
    d.stamp = lambda: now
    def calendar(*args, **kwargs):
        assert args[-7] == m.h.m.image and '--mount' not in args and 'none' in args
        code = args[-1].replace('datetime.now(UTC)', 'datetime.fromisoformat(' + repr(now.isoformat()) + ')')
        return subprocess.run([sys.executable, '-B', '-W', 'error', '-c', code],
                              capture_output=True, text=True, check=True, timeout=45)
    m.h.reader.docker = calendar
    calls = []
    def systemd(cmd, **kw):
        calls.append(cmd)
        assert cmd[0] == 'systemd-run' and cmd[-1] == '--worker'
        assert '--property=Restart=no' in cmd and ('--wait' in cmd) != scheduled
        req = d.read(m.JOB/'request.json')
        assert req['schedule'] == c.request['schedule'] and d.parsed(req['at']) == NOW
        if scheduled:
            assert '--on-calendar=2026-12-28 16:02:00 America/New_York' in cmd
        else:
            raise subprocess.TimeoutExpired('systemd-run', 660)
    m.subprocess = SimpleNamespace(run=systemd)
    if scheduled:
        prev = m.system
        m.system = lambda *args: 'active' if args[-1] == m.UNIT+'.timer' else prev(*args)
        assert m.reserve()['status'] == 'SCHEDULED'
    else:
        with pytest.raises(subprocess.TimeoutExpired):
            m.reserve()
    assert m.reserve()['status'] == ('SCHEDULED' if scheduled else 'RESUME_UNCONFIRMED')
    assert len(calls) == 1 and m.h.holds() == c.before['holds']


def test_next_session_consumes_exact_approval_once_and_future_failure_is_visible(installed):
    from test_paper_daily import Fake

    c = installed
    m, d = c.m, c.d
    execute(c)
    state = d.read(d.HOME/'state.json')
    backend = Fake()
    backend.plan = dict(c.info)
    def prepare(day, info, persist):
        receipt = {'version': 'paper-session-preparation-v1', 'target_session': info['target_session'],
                   'policy_sha256': 'a' * 64, 'session_review_sha256': 'd' * 64, 'live_enabled': False}
        day['degen_review'] = d.degen_binding(info, backend.config['image_id'], receipt)
        persist()
        backend.plan['receipt'] = receipt
    backend.prepare = prepare
    def tick(at):
        d.tick(state, backend, lambda value: d.save(d.HOME/'state.json', value), at)
    prep = d.parsed(c.info['prepare_at'])
    start = d.parsed(c.info['start_at'])
    tick(prep - timedelta(seconds=1))
    assert not any(isinstance(call, list) for call in backend.calls)
    tick(prep)
    tick(prep + timedelta(minutes=1))
    tick(start - timedelta(seconds=1))
    assert state['status'] == 'READY' and 'launch' not in backend.calls
    tick(start)
    tick(start + timedelta(minutes=1))
    assert state['status'] == 'WAITING_FOR_SETUP' and backend.calls.count('launch') == 1
    assert 'timeout_review' not in state and 'preopen' not in backend.calls
    assert [call for call in backend.calls if isinstance(call, list)] == [['capture-session', '--target-session', '2026-12-29']]
    backend.item['State'].update(Status='exited', ExitCode=2)
    tick(start + timedelta(minutes=2))
    tick(start + timedelta(minutes=3))
    assert state['attention'] == 'SESSION_STOPPED_REVIEW_REQUIRED'
    d.save(d.HOME/'state.json', state)
    assert m.reserve()['status'] == 'SCHEDULE_NOW_HELD'
    assert c.service.starts == 1 and backend.calls.count('launch') == 1
