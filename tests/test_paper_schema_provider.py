"""No actual service, credential access, cleanup, Docker or network operations."""
import importlib.util
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location('schema_provider', ROOT / 'scripts/paper-schema-provider.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


@pytest.mark.parametrize('day,hour,minute,eligible', [
    (21, 10, 4, False), (21, 10, 5, True), (21, 15, 44, True),
    (21, 15, 45, False), (22, 10, 5, True), (23, 10, 5, False),
])
def test_bound_session(monkeypatch, day, hour, minute, eligible):
    clock = datetime(2026, 12, day, hour, minute, tzinfo=m.NY)
    monkeypatch.setattr(m, 'datetime', SimpleNamespace(now=lambda tz: clock.astimezone(tz)))
    assert m.session() == (clock.date().isoformat() if eligible else None)


@pytest.fixture
def unit(tmp_path, monkeypatch):
    # Exercise the real provider start, private receipt and detached status paths.
    p, h = m.provider, m.host
    evidence = tmp_path / 'evidence'
    (tmp_path / 'build').mkdir()
    (tmp_path / 'source').mkdir()
    h.save(tmp_path / 'build/check.json', m.PIN)
    monkeypatch.setattr(m, 'STAGE', tmp_path)
    monkeypatch.setattr(m, 'JOB', tmp_path / 'diagnostic')
    monkeypatch.setattr(m, 'CHECKOUT', Path.cwd())
    monkeypatch.setattr(m, 'session', lambda: m.DATES[0])
    monkeypatch.setattr(m.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(m, 'private', Mock())
    monkeypatch.setattr(p.connected, 'private', Mock())
    monkeypatch.setattr(h, 'EVIDENCE', evidence)
    monkeypatch.setattr(h, 'LOCK', tmp_path / 'worker.lock')
    monkeypatch.setattr(p, 'LOCK', tmp_path / 'provider.lock')
    monkeypatch.setattr(h, 'idle', Mock())
    monkeypatch.setattr(h.resources, 'require_capacity', Mock())
    monkeypatch.setattr(p.candidate, 'source_identity',
                        lambda r: m.PIN['release'] if r == tmp_path / 'source' else 'a' * 40)
    monkeypatch.setattr(p.candidate, 'pinned_storage', Mock(return_value={'status': 'SCENARIO_FITS'}))
    monkeypatch.setattr(h.artifact, 'inputs', lambda path: 'f' * 64)
    monkeypatch.delenv(h.artifact.PIN_ENV, raising=False)
    monkeypatch.setattr(p.recovery, 'pinned_runtime', Mock(return_value={'release': m.PIN['release']}))
    state = SimpleNamespace(access='LOCAL_CHECKS_MATCHED', due=10**12, launches=[], lost=False)
    loader = m.load

    def load(name):
        if name == 'paper-access-review':
            return SimpleNamespace(review=lambda: dict(status=state.access))
        if name == 'paper-follow':
            return SimpleNamespace(upgrade_window=lambda: dict(next_upgrade_usec=state.due, observed_usec=1))
        return loader(name)

    def command(args):
        if args[0] == 'git':
            return ''
        assert args[0] == 'systemd-run' and '--property=Restart=no' in args
        assert '--property=RuntimeMaxSec=780' in args
        path = Path(args[-1])
        state.launches.append(path)
        if state.lost:
            raise subprocess.TimeoutExpired('secret', 1)
        rec = json.loads((path / 'provider.json').read_bytes())
        detail = dict(stage='VALIDATE_PLAN', error_classes=['SchemaContractChanged', 'never print'],
                      schema_sha256='c'*64, schema_contract_sha256='bad value', arbitrary='private detail')
        h.save(path / 'catalog.json', dict(status='CAPTURE_FAILED', failure=detail))
        rec.update(status='BLOCKED', active_stage='catalog', stages=[
            dict(stage='catalog', status='CAPTURE_FAILED', sha256=p.recovery.sha(path / 'catalog.json'))])
        h.save(path / 'provider.json', rec)
        return ''

    monkeypatch.setattr(m, 'load', load)
    monkeypatch.setattr(h, 'command', command)
    monkeypatch.setattr(m, 'storage', Mock(return_value={'forecast': 'INSUFFICIENT_SPACE'}))
    monkeypatch.setattr(m, 'cache_preview', Mock(return_value={'status': 'ESTIMATE_ONLY'}))
    return state


def test_provider_capacity_separate_from_history_and_safe_failure(unit):
    report = m.run('authorize-once')
    assert len(unit.launches) == 1 and report['status'] == 'BLOCKED'
    assert report['failure_stage'] == 'VALIDATE_PLAN'
    assert report['error_classes'] == ['SchemaContractChanged'] and report['schema_sha256'] == 'c'*64
    assert not any(s in json.dumps(report) for s in ('never print', 'private detail', 'bad value'))
    assert report['orders_submitted'] == report['model_calls'] == 0
    assert report['candidate_storage']['forecast'] == 'INSUFFICIENT_SPACE'
    m.provider.candidate.pinned_storage.assert_called_once_with(m.host.EVIDENCE, 'provider')
    m.provider.recovery.pinned_runtime.assert_called_once_with(m.host, m.STAGE / 'source', m.PIN['image_id'])
    assert m.run('authorize-once') == m.run('status') == report and len(unit.launches) == 1


def test_duplicate_callers_get_only_one_attempt(unit):
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: m.run('authorize-once'), range(2)))
    assert len(unit.launches) == 1
    assert {r['status'] for r in results} <= {'BLOCKED', 'HANDOFF_UNCONFIRMED'}


def test_interrupted_handoff_never_restarts(unit):
    m.JOB.mkdir()
    assert m.run('authorize-once')['status'] == 'HANDOFF_UNCONFIRMED'
    assert not unit.launches


def test_lost_service_acknowledgement_never_restarts(unit, monkeypatch):
    unit.lost = True
    m.launch()
    monkeypatch.setattr(m.host, 'command', lambda _: 'inactive')
    assert m.run('authorize-once')['status'] == 'INTERRUPTED'
    assert len(unit.launches) == 1


@pytest.mark.parametrize('problem', ['clock', 'access', 'space', 'upgrades', 'wrong-image', 'unverified'])
def test_preconditions(unit, monkeypatch, problem):
    if problem == 'clock':
        monkeypatch.setattr(m, 'session', lambda: None)
    elif problem == 'access':
        unit.access = 'REVIEW_REQUIRED'
    elif problem == 'space':
        m.provider.candidate.pinned_storage.return_value = {'status': 'INSUFFICIENT_SPACE'}
    elif problem == 'upgrades':
        unit.due = 900_000_001
    else:
        change = {'image_id': 'other'} if problem == 'wrong-image' else {'qualified': True}
        m.host.save(m.STAGE / 'build/check.json', dict(m.PIN, **change))
    assert m.run('authorize-once')['status'] == 'BLOCKED'
    assert not unit.launches and not m.JOB.exists()


def test_read_only_actions_never_dispatch(unit):
    assert m.run('status')['status'] == 'NOT_REQUESTED'
    assert m.run('storage')['candidate_storage']['forecast'] == 'INSUFFICIENT_SPACE'
    assert not unit.launches and not m.JOB.exists()


def test_success_requires_receipt_reverification(unit, monkeypatch):
    m.launch()
    path = unit.launches[0]
    rec = json.loads((path / 'provider.json').read_bytes())
    rec.update(status=m.provider.SUCCESS, active_stage=None, metadata_requests=1)
    m.host.save(path / 'provider.json', rec)
    monkeypatch.setattr(m.provider, 'verify', Mock(side_effect=ValueError('secret')))
    assert m.run('status')['status'] == 'INCOMPLETE'
    proof = dict(last_checked_at='2026-12-21T20:22:00+00:00', strategy='DEGEN', symbols=['SPY', 'QQQ'],
                 verified_samples=3, requested_tool_calls=9, session_open='2026-12-21T14:30:00+00:00',
                 session_close='2026-12-21T21:00:00+00:00')
    monkeypatch.setattr(m.provider, 'verify', lambda *args: proof)
    report = m.run('status')
    assert report['verified_samples'] == 3 and report['historical_observation_verified'] is True
    m.host.save(path / 'provider.json', dict(rec, image_id='unexpected'))
    with pytest.raises(ValueError):
        m.run('status')
    assert len(unit.launches) == 1


@pytest.mark.parametrize('error', [False, True])
def test_disk_estimate_never_changes_forecast(tmp_path, monkeypatch, error):
    monkeypatch.setattr(m.host, 'EVIDENCE', tmp_path)
    monkeypatch.setattr(m.provider.candidate, 'pinned_storage', lambda *args: m.PIN['candidate_forecast'])
    original = m.os.scandir
    (tmp_path / 'a.deb').write_text('x')
    (tmp_path / 'b.deb').symlink_to(tmp_path / 'a.deb')
    (tmp_path / 'c.log').write_text('xx')
    monkeypatch.setattr(m.os, 'scandir', lambda path: original(tmp_path))
    def command(argv, **kwargs):
        assert argv[:3] == ['docker', 'system', 'df'] and kwargs['timeout'] == 15
        if error:
            raise subprocess.TimeoutExpired('docker', 15)
        return SimpleNamespace(stdout='Images|secret|secret\nBuild Cache|2.01GB|310.2MB (15%)\n')
    monkeypatch.setattr(m.subprocess, 'run', command)
    data = m.storage()
    assert data['shortfall_bytes'] == 116879360 and data['shortfall_inodes'] == 0
    assert data['apt_archive_bytes'] == (tmp_path / 'a.deb').stat().st_blocks * 512
    assert 'secret' not in json.dumps(data)
    assert data['docker_build_cache'] == (None if error else {'size': '2.01GB', 'docker_estimate': '310.2MB (15%)'})


original_session = m.session


@pytest.fixture
def timer(unit, monkeypatch):
    unit.clock = m.OPEN.replace(minute=56)
    unit.timers = []
    unit.state = 'waiting'
    unit.service = 'inactive'
    unit.change = {}
    monkeypatch.setattr(m, 'now', lambda: unit.clock)
    monkeypatch.setattr(m, 'session', original_session)
    prior_load = m.load
    prior_command = m.host.command

    def load(name):
        if name == 'paper-access-review' and m.ROOT == m.JOB / 'source':
            current = dict(m.ACCESS, status='REVIEW_REQUIRED', ssh_connection='CONNECTION_CONTEXT_MISSING')
            current.update(unit.change)
            return SimpleNamespace(review=lambda: current)
        return prior_load(name)

    def command(args):
        if args[0] == 'systemctl':
            if args[-1] == m.UNIT + '.timer':
                assert '--property=SubState' in args
                return unit.state
            assert args[-1] == m.UNIT + '.service'
            return unit.service
        if args[0] == 'systemd-run' and args[-1] == 'dispatch':
            assert '--property=WorkingDirectory=' + str(m.CHECKOUT) in args
            assert '--on-calendar=2026-12-22 10:05:00 America/New_York' in args
            assert '--property=RuntimeMaxSec=300' in args and '--property=Restart=no' in args
            assert args[-3:-1] == ['-IB', str(m.JOB / 'source/scripts/paper-schema-provider.py')]
            assert '--timer-property=AccuracySec=1s' in args
            unit.timers.append(args)
            if unit.lost:
                raise subprocess.TimeoutExpired('never include this', 30)
            return ''
        return prior_command(args)

    monkeypatch.setattr(m.host, 'command', command)
    monkeypatch.setattr(m, 'load', load)
    return unit


def test_1556_can_reserve_then_disconnect(timer, monkeypatch):
    result = m.run('authorize-once')
    assert result['reason'] == 'OUTSIDE_DIAGNOSTIC_WINDOW' and not m.JOB.exists()
    schedule = m.run('schedule-once')
    assert schedule['status'] == 'PROVIDER_SCHEDULED'
    assert schedule['at'] == '2026-12-22T10:05:00-05:00' and schedule['check_command'].endswith(' status')
    assert schedule['build_cache_preview']['status'] == 'ESTIMATE_ONLY'
    assert m.run('status') == m.run('schedule-once') == schedule
    assert not timer.launches and len(timer.timers) == 1
    assert m.read(m.JOB / 'claim.json') == m.reservation()
    assert m.run('dispatch')['reason'] == 'RETAINED_TIMER_REQUIRED'
    monkeypatch.setattr(m, 'ROOT', m.JOB / 'source')
    assert m.run('dispatch')['reason'] == 'OUTSIDE_DISPATCH_WINDOW'
    timer.clock = m.START
    timer.service = 'active'
    assert m.run('authorize-once')['status'] == 'HANDOFF_RUNNING' and not timer.launches
    assert m.run('dispatch')['status'] == 'HANDOFF_RECORDED'
    assert m.run('dispatch')['status'] == 'ATTEMPT_ALREADY_CLAIMED'
    assert len(timer.timers) == len(timer.launches) == 1
    result = m.run('status')
    assert result['target_session'] == '2026-12-22' and result['orders_submitted'] == 0
    assert result['failure_stage'] == 'VALIDATE_PLAN' and 'private detail' not in json.dumps(result)
    assert m.run('schedule-once') == m.run('authorize-once') == result
    assert m.provider.recovery.pinned_runtime.call_count == 2
    m.host.save(m.JOB / 'claim.json', dict(m.reservation(), scope='changed'))
    with pytest.raises(ValueError, match='Unexpected provider reservation'):
        m.run('status')


def test_simultaneous_reservations_and_dispatches(timer, monkeypatch):
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _: m.run('schedule-once'), range(2)))
        assert len(timer.timers) == 1 and not timer.launches
        monkeypatch.setattr(m, 'ROOT', m.JOB / 'source')
        timer.clock = m.START
        reports = list(pool.map(lambda _: m.run('dispatch'), range(2)))
    assert {r['status'] for r in reports} == {'ATTEMPT_ALREADY_CLAIMED', 'HANDOFF_RECORDED'}
    assert len(timer.launches) == 1


@pytest.mark.parametrize('clock', [m.OPEN - m.timedelta(seconds=1), m.START - m.timedelta(seconds=30),
                                   m.START, m.END, m.START + m.timedelta(days=1)])
def test_reservation_clock(timer, clock):
    timer.clock = clock
    assert m.run('schedule-once')['reason'] == 'OUTSIDE_RESERVATION_WINDOW'
    assert not timer.timers and not timer.launches and not m.JOB.exists()


def test_reservation_still_needs_ssh(timer):
    timer.access = 'REVIEW_REQUIRED'
    assert m.run('schedule-once')['reason'] == 'LOCAL_REVIEW_REQUIRED'
    assert not timer.timers and not m.JOB.exists()


def test_lost_scheduling_ack_and_reboot_never_requeue(timer):
    timer.lost = True
    with pytest.raises(subprocess.TimeoutExpired):
        m.run('schedule-once')
    assert m.run('status')['status'] == 'PROVIDER_SCHEDULED'
    timer.state = 'dead'
    assert m.run('schedule-once')['status'] == 'SCHEDULE_UNCONFIRMED'
    timer.clock = m.START
    assert m.run('authorize-once')['status'] == 'HANDOFF_UNCONFIRMED'
    assert len(timer.timers) == 1 and not timer.launches


@pytest.mark.parametrize('case,reason', [
    ('late', 'OUTSIDE_DISPATCH_WINDOW'), ('slow', 'OUTSIDE_DISPATCH_WINDOW'),
    ('precheck', 'LOCAL_PRECHECK_FAILED'),
    ('changed', 'RESERVATION_MISMATCH'), ('disk', 'PROVIDER_STORAGE_REQUIRED'),
    ('upgrade', 'MAINTENANCE_CONFLICT'), ('receipt', 'REPLAY_MISMATCH'),
    *[(key, 'LOCAL_REVIEW_REQUIRED') for key in (
        'cloud_init', 'root_password', 'market_read', 'model', 'configuration', 'ssh_connection')],
])
def test_dispatch_rechecks_without_renewal(timer, monkeypatch, case, reason):
    assert m.run('schedule-once')['status'] == 'PROVIDER_SCHEDULED'
    monkeypatch.setattr(m, 'ROOT', m.JOB / 'source')
    timer.clock = m.START
    if case == 'late':
        timer.clock = m.END
    elif case == 'slow':
        def slow(*args):
            timer.clock = m.END
            return {'status': 'SCENARIO_FITS'}
        m.provider.candidate.pinned_storage.side_effect = slow
    elif case == 'changed':
        m.host.save(m.JOB / 'claim.json', dict(m.reservation(), image_id='other'))
    elif case == 'receipt':
        m.host.save(m.STAGE / 'build/check.json', dict(m.PIN, release='other'))
    elif case == 'upgrade':
        timer.due = 900000001
    elif case == 'precheck':
        m.provider.candidate.pinned_storage.side_effect = ValueError('private detail')
    elif case == 'disk':
        m.provider.candidate.pinned_storage.return_value = {'status': 'INSUFFICIENT_SPACE'}
    else:
        timer.change[case] = 'private detail'
    result = m.run('dispatch')
    assert result == {'status': 'BLOCKED', 'reason': reason}
    if case not in ('late', 'changed'):
        assert m.run('status')['reason'] == reason
        # Even a clock correction back inside the window cannot authorize a retry.
        timer.clock = m.START
        assert m.run('dispatch')['status'] == 'ATTEMPT_ALREADY_CLAIMED'
    m.run('authorize-once')
    assert len(timer.timers) == 1 and not timer.launches


def test_dispatch_interruption_leaves_durable_attempt(timer, monkeypatch):
    m.run('schedule-once')
    monkeypatch.setattr(m, 'ROOT', m.JOB / 'source')
    timer.clock = m.START
    monkeypatch.setattr(m.provider, 'start', Mock(side_effect=OSError('private error')))
    with pytest.raises(OSError):
        m.run('dispatch')
    assert m.run('dispatch')['status'] == 'ATTEMPT_ALREADY_CLAIMED'
    assert m.run('schedule-once')['status'] == 'HANDOFF_UNCONFIRMED'
    m.provider.start.assert_called_once()


@pytest.mark.parametrize('failure', ['none', 'timeout', 'malformed', 'duplicate', 'device', 'size'])
def test_cache_preview_is_read_only_and_aggregated(tmp_path, monkeypatch, failure):
    monkeypatch.setattr(m.host, 'EVIDENCE', tmp_path)
    monkeypatch.setattr(m, 'now', lambda: m.OPEN)
    old = dict(ID='cache id', LastUsedAt='2026-12-01T00:00:00Z', Size='140095488',
               Mutable=False, Shared=False, Reclaimable=True, Type='regular', Description='private detail')
    rows = [old, dict(old, Shared=True), dict(old, Mutable=True), dict(old, Reclaimable=False),
            dict(old, Type='source.local'), dict(old, LastUsedAt='2026-12-20T00:00:00Z')]
    if failure == 'duplicate':
        rows.append(old)
    if failure == 'size':
        old['Size'] = 'unknown'

    def command(args, **kwargs):
        assert args[:3] == ['docker', '--context', 'default']
        assert kwargs == dict(timeout=15, capture_output=True, check=True, text=True)
        if args[3] == 'info':
            return SimpleNamespace(stdout='relative' if failure == 'device' else str(tmp_path))
        assert args[3:] == ['buildx', '--builder', 'default', 'du', '--format=json']
        if failure == 'timeout':
            raise subprocess.TimeoutExpired('private timeout', 15)
        raw = 'invalid' if failure == 'malformed' else '\n'.join(map(json.dumps, rows))
        return SimpleNamespace(stdout=raw)

    monkeypatch.setattr(m.subprocess, 'run', command)
    result = m.cache_preview()
    if failure == 'none':
        assert result == dict(status='ESTIMATE_ONLY', private_regular_7d_bytes=140095488,
                              private_regular_7d_records=1)
    else:
        assert result['status'] == ('DEVICE_UNCONFIRMED' if failure == 'device' else 'UNAVAILABLE')
    assert not any(s in json.dumps(result) for s in ('private detail', 'private timeout', 'cache id', str(tmp_path)))


@pytest.mark.parametrize('field,value', [('Shared', True), ('Mutable', True), ('Reclaimable', False),
                                        ('Type', 'internal'), ('ID', 'different'), ('Size', 437600000)])
def test_selected_cache_record_is_advisory_only(tmp_path, monkeypatch, field, value):
    monkeypatch.setattr(m.host, 'EVIDENCE', tmp_path)
    monkeypatch.setattr(m, 'now', lambda: m.OPEN)
    target = 'x' * 25
    row = {'ID': target, 'LastUsedAt': '2026-12-03T12:00:00Z', 'Size': '437600000',
           'Type': 'regular', 'Shared': False, 'Mutable': False, 'Reclaimable': True}
    row[field] = value
    def command(args, **kwargs):
        assert args[3] == 'info' or args[3:] == ['buildx', '--builder', 'default', 'du', '--format=json',
                                               '--filter', 'id~=^' + target + '$', '--filter', 'type=regular']
        return SimpleNamespace(stdout=str(tmp_path) if args[3] == 'info' else json.dumps(row))
    monkeypatch.setattr(m.subprocess, 'run', command)
    result = m.cache_preview(target)
    if field == 'ID':
        assert result == {'status': 'UNAVAILABLE', 'stage': 'RECORD'}
    else:
        assert result['selected_private_regular_7d_bytes'] == (437600000 if field == 'Size' else None)
    assert target not in json.dumps(result)

@pytest.mark.parametrize('size,last,expected', [
    ('437.6MB', '2 weeks ago', 437600000),
    ('437.6MB', '8 days ago', 437600000),
    ('1.234GB', '2 months ago', 1234000000),
    ('437.6MB', '7 days ago', None),  # HumanDuration rounds to nearest hour first.
    ('437.6MB', 'About an hour ago', None),
    ('437.6MB', 'Less than a second ago', None),
    ('437.6MB', '', 437600000),
    ('437600000', '2026-12-03T00:00:00Z', 437600000),
])
def test_buildx_display_preview(tmp_path, monkeypatch, size, last, expected):
    monkeypatch.setattr(m.host, 'EVIDENCE', tmp_path)
    monkeypatch.setattr(m, 'now', lambda: m.OPEN)
    target = 'x' * 25
    row = {'ID': target, 'LastUsedAt': last, 'Size': size, 'CreatedAt': '2026-12-03 00:00:00.123456789 +0000 UTC',
           'Type': 'regular', 'Mutable': False, 'Reclaimable': True, 'Shared': False, 'Description': 'private detail'}
    commands = []

    def command(args, **kwargs):
        commands.append(args)
        assert args[:3] == ['docker', '--context', 'default']
        return SimpleNamespace(stdout=str(tmp_path) if args[3] == 'info' else json.dumps(row))

    monkeypatch.setattr(m.subprocess, 'run', command)
    result = m.cache_preview(target)
    assert result['status'] == 'ESTIMATE_ONLY'
    assert result['selected_private_regular_7d_bytes'] == expected
    assert not any(s in json.dumps(result) for s in (target, 'private detail', str(tmp_path)))
    assert [args[3] for args in commands] == ['info', 'buildx']
    assert commands[-1][4:] == ['--builder', 'default', 'du', '--format=json',
                                '--filter', 'id~=^' + target + '$', '--filter', 'type=regular']


@pytest.mark.parametrize('fault,stage', [('multiple', 'RECORD'), ('id', 'DEVICE'),
                                         ('bad-row', 'RECORD'), ('invalid_time', 'AGE')])
def test_selected_filter_refuses_ambiguous_output(tmp_path, monkeypatch, fault, stage):
    monkeypatch.setattr(m.host, 'EVIDENCE', tmp_path)
    target = 'x' * 25
    row = {'ID': target, 'LastUsedAt': 'private', 'Size': '437.6MB', 'Type': 'regular',
           'Mutable': False, 'Reclaimable': True, 'Shared': False}
    output = {'multiple': '{}\n{}', 'bad-row': '[]'}.get(fault, json.dumps(row))
    command = Mock(side_effect=[SimpleNamespace(stdout=str(tmp_path)), SimpleNamespace(stdout=output)])
    monkeypatch.setattr(m.subprocess, 'run', command)
    assert m.cache_preview('.*' if fault == 'id' else target) == {'status': 'UNAVAILABLE', 'stage': stage}
    assert command.call_count == (0 if fault == 'id' else 2)
