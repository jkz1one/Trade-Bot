"""Offline R3 staging with real SQLite, durable copies and simulated host controls."""

import importlib.util
import json
import os
import sqlite3
from contextlib import closing, nullcontext
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('install_r3', ROOT / 'scripts/paper-r3-install.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
upgrade = m.load(ROOT, 'paper-account-upgrade')
probe = upgrade.rehearsal()


def owner(source):
    source.mkdir(mode=0o700)
    for name in probe.FILES:
        p = source / name
        p.touch(mode=0o600)
        if name.endswith('.db'):
            with closing(sqlite3.connect(p)) as db:
                db.execute('create table journal(value text)')
                db.execute("insert into journal values ('preserve')")
                db.commit()
        else:
            p.write_text('{}')
    return probe.identity(source)


@pytest.fixture
def staged(tmp_path, monkeypatch):
    base = tmp_path / 'staging'
    base.mkdir()
    source = tmp_path / 'owner'
    before = owner(source)
    old = tmp_path / 'prior'
    old.mkdir()
    series = tmp_path / 'series'
    output = tmp_path / 'current'
    output.mkdir()
    m.host.save(old / 'gate.json', dict(series_evidence=str(series), migration_evidence='copy'))
    m.host.save(output / 'gate.json', dict(series_evidence=str(series), bundle={'migration_source_identity': before}))
    time = [m.r3.START + timedelta(seconds=60)]
    current = dict(status=m.PASSED, historical_gate_verified=True, paused_installation_current=True,
                   provider_receipt_freshness='CURRENT_SESSION_DIAGNOSTIC', target_session=m.r3.SESSION,
                   release=m.r3.PIN['release'], helper_release=m.r3.PIN['helper_release'],
                   live_enabled=False, daily_paper_resumed=False, trading_ready=False, full_release_qualified=False,
                   evidence_directory=str(output), provider=dict(last_checked_at=m.r3.START.isoformat(),
                   model_authentication='METADATA_AUTHENTICATED', metadata_requests=1, verified_samples=3,
                   strategy='DEGEN', symbols=['SPY', 'QQQ'], model_calls=0, orders_submitted=0, owner_modified=False))
    provider = SimpleNamespace(main=Mock(return_value=current))
    gate = SimpleNamespace(locked=nullcontext, offline_capacity=Mock())
    release = Mock()
    release.qualified_image.return_value = {'image_id': m.r3.R3['image_id']}
    release.migration_expectation.return_value = {'source_identity': before}
    release.execute.return_value = {'status': 'MIGRATION_REVIEW_REQUIRED', 'stage': 'migrate-account'}
    modules = {'paper-release': release, 'paper-account-upgrade': upgrade, 'paper-migration-check': probe}
    for obj, key, value in (
        (m, 'ROOT', base / 'source'), (m, 'HOME', base), (m, 'OWNER', source), (m, 'LOCK', tmp_path / 'lock'),
        (m, 'private', Mock()), (m, 'load', lambda root, name: modules[name]),
        (m, 'reservation', lambda: provider), (m, 'configuration', Mock(return_value={'prior': 'a'*40})),
        (m, 'review', Mock(return_value=False)), (m.r3.access, 'review', Mock(return_value={'status':'LOCAL_CHECKS_MATCHED'})),
        (m.r3, 'now', lambda: time[0]), (m.r3, 'PRIOR', old), (m.r3, 'pinned', lambda: gate),
        (m.r3, 'verify_prior', Mock()), (m.admin, 'source_identity', Mock(return_value='b'*40)),
        (m.admin, 'pinned_storage', Mock(return_value=dict(status='SCENARIO_FITS',
             projected_available_bytes=10**9, reserve_bytes=10**6))),
        (m.host, 'idle', Mock()), (m.host, 'command', Mock(return_value='active')),
    ):
        monkeypatch.setattr(obj, key, value)
    return SimpleNamespace(source=source, before=before, provider=provider, report=current, clock=time,
                           release=release, series=series, output=output, base=base)


def test_prepare_copies_only_without_calling_provider_or_installer(staged, monkeypatch):
    with monkeypatch.context() as context:
        context.setattr(os, 'geteuid', lambda: 0)
        # Only control flow uses a simulated root. Actual copy tests run as the file owner.
        context.setattr(m, 'prepare', Mock(return_value={'status': 'READY'}))
        assert m.main('prepare') == {'status': 'READY'}
    result = m.prepare()
    plan = m.plan_for_install()
    assert result['status'] == 'R3_INSTALL_PREPARED' and result['provider_calls'] == 0
    assert m.status() == result
    assert result['watch_command'] == f'python3 -IB {m.ROOT}/scripts/paper-r3-install.py watch'
    assert probe.identity(staged.source) == staged.before
    for name in staged.before:
        f = Path(plan['backup']) / name
        assert f.read_bytes() == (staged.source / name).read_bytes()
        assert f.stat().st_mode & 0o777 == 0o600 and not f.samefile(staged.source / name)
    staged.provider.main.assert_not_called()
    staged.release.execute.assert_not_called()
    staged.release.qualified_image.assert_called_once_with(
        staged.series, m.r3.PIN['release'], deploy=False, runtime_root=m.RUNTIME)
    m.host.command.assert_not_called()


@pytest.mark.parametrize('failure', ['source','lease','journal','copy','disk','reserve','sync','review'])
def test_failed_preparation_never_issues_ready(staged, monkeypatch, failure):
    if failure == 'source':
        (staged.source / 'runtime.json').write_text('changed')
    if failure == 'journal':
        (staged.source / 'options.db-wal').touch()
    if failure == 'copy':
        monkeypatch.setattr(m.shutil, 'copyfileobj', lambda src, dst, size: dst.write(b'wrong'))
    if failure == 'disk':
        m.admin.pinned_storage.return_value = {'status': 'INSUFFICIENT_SPACE'}
    if failure == 'reserve':
        m.admin.pinned_storage.return_value['projected_available_bytes'] = 10**6
    if failure == 'sync':
        monkeypatch.setattr(upgrade, 'sync', Mock(side_effect=OSError('fsync failed')))
    if failure == 'review':
        m.review.side_effect = ValueError('SAVED_DAILY_READ_TIMEOUT_REQUIRED')
    with upgrade.lease(staged.source) if failure == 'lease' else nullcontext():
        with pytest.raises((OSError, ValueError, sqlite3.Error)):
            m.prepare()
    assert not (staged.base / 'ready.json').exists()
    assert not (staged.base / 'request').exists()
    staged.release.execute.assert_not_called()


def test_waits_and_decline_leaves_no_request(staged, monkeypatch):
    staged.provider.main.side_effect = [{'status': 'PROVIDER_SCHEDULED'}, {'status':'HANDOFF_RUNNING'},
                                        {'status':'RUNNING'}, staged.report]
    monkeypatch.setattr(m.time, 'sleep', Mock())
    monkeypatch.setattr(m, 'approval', Mock(return_value=False))
    assert m.watch({})['status'] == 'NO_INSTALL_REQUESTED'
    assert [c.args for c in staged.provider.main.call_args_list] == [('status',)]*4
    assert not (staged.base / 'request').exists()
    m.host.command.assert_not_called()


@pytest.mark.parametrize('status', ['BLOCKED', 'FAILED', 'HANDOFF_UNCONFIRMED', 'INCOMPLETE', 'STALE'])
def test_no_prompt_if_not_current(staged, monkeypatch, status):
    if status == 'STALE':
        staged.report['paused_installation_current'] = False
    else:
        staged.report['status'] = status
    monkeypatch.setattr(m, 'approval', Mock())
    assert m.watch({}) == staged.report
    m.approval.assert_not_called()
    m.host.command.assert_not_called()


@pytest.mark.parametrize('change', ['date','metadata','sample','live','expired','future','historical','release'])
def test_reject_invalid_reports_before_claim(staged, change):
    r = staged.report
    if change == 'date': r['target_session'] = '2026-12-22'
    if change == 'metadata': r['provider']['model_authentication'] = 'UNVERIFIED'
    if change == 'sample': r['provider']['verified_samples'] = 2
    if change == 'live': r['live_enabled'] = True
    if change == 'expired': staged.clock[0] = m.r3.START + timedelta(seconds=300, microseconds=1)
    if change == 'future': staged.clock[0] = m.r3.START - timedelta(seconds=1)
    if change == 'historical': r['historical_gate_verified'] = False
    if change == 'release': r['release'] = 'c'*40
    with pytest.raises(ValueError):
        m.request_install(r, {})
    assert not (staged.base / 'request').exists()
    m.host.command.assert_not_called()


@pytest.mark.parametrize('answer,ok', [('INSTALL\n', True), ('install\n', False), ('',False), ('yes\n', False)])
def test_interactive_only(staged, monkeypatch, answer, ok):
    terminal = Mock()
    terminal.readline.return_value = answer
    monkeypatch.setattr(m.sys, 'stdin', terminal)
    monkeypatch.setattr(m.sys.stdout, 'isatty', lambda: True)
    monkeypatch.setattr(m.termios, 'tcflush', Mock())
    monkeypatch.setattr(m.select, 'select', Mock(return_value=([terminal],[],[])))
    terminal.isatty.return_value = False
    assert not m.approval(staged.report, {'swing_catalog':True})
    terminal.isatty.return_value = True
    assert m.approval(staged.report, {'swing_catalog':True}) is ok
    m.termios.tcflush.assert_called_once()


def test_lost_acknowledgement_and_reconnect(staged):
    m.prepare()
    plan = m.plan_for_install()
    m.host.command.side_effect = ValueError('UNCONFIRMED')
    with pytest.raises(ValueError):
        m.request_install(staged.report, plan)
    with pytest.raises(FileExistsError):
        m.request_install(staged.report, plan)
    m.host.command.assert_called_once()
    command = m.host.command.call_args.args[0]
    assert command[0] == 'systemd-run' and '--property=Restart=no' in command and command[-1] == 'worker'
    m.host.command.side_effect = None
    assert m.status()['status'] == 'INSTALL_RUNNING'
    m.host.command.return_value = 'inactive'
    assert m.status()['status'] == 'INSTALL_UNCONFIRMED'
    staged.release.execute.assert_not_called()


@pytest.mark.parametrize('drift', ['none','copy','source','current','admin','series','config','expires'])
def test_detached_worker_and_changed_evidence(staged, drift):
    m.prepare()
    plan = m.plan_for_install()
    m.request_install(staged.report, plan)
    if drift == 'copy': (Path(plan['backup'])/'runtime.json').write_text('changed')
    if drift == 'source': (staged.source/'runtime.json').write_text('changed')
    if drift == 'current': staged.report['paused_installation_current'] = False
    if drift == 'admin': m.admin.source_identity.return_value = 'f'*40
    if drift == 'series': m.host.save(staged.output/'gate.json', {'series_evidence':'other'})
    if drift == 'config': m.configuration.return_value = {'prior':'other'}
    if drift == 'expires': staged.clock[0] = m.r3.START + timedelta(seconds=301)
    result = m.worker()
    if drift == 'none':
        assert result['status'] == 'MIGRATION_REVIEW_REQUIRED'
        staged.release.execute.assert_called_once_with(m.r3.CHECKOUT, deploy=True,
            output=staged.base/'trade-bot-release-r3-20261221', runtime_root=staged.output/'runtime',
            qualification=staged.series, release_evidence=staged.output, after_read_timeout='daily-20261123')
    else:
        assert result['status'] == 'FAILED'
        staged.release.execute.assert_not_called()
    assert m.status() == result
    with pytest.raises(FileExistsError):
        m.worker()
    assert staged.release.execute.call_count <= 1



def test_retained_timeout_precheck_uses_private_scratch_and_keeps_hold(tmp_path, monkeypatch):
    release = m.load(ROOT, 'paper-release')
    daily = release.daily
    monkeypatch.setattr(m, 'HOME', tmp_path)
    monkeypatch.setattr(daily, 'HOME', tmp_path / 'scheduler')
    daily.HOME.mkdir()
    monkeypatch.setattr(daily, 'private', lambda *a: None)
    prior = {'attention': 'SESSION_STOPPED_REVIEW_REQUIRED', 'days': {'2026-11-23': {
        'run_id': m.TIMEOUT_RUN, 'launch_attempted': True, 'done': True,
        'container_id': 'saved', 'image_id': 'original'}}}
    daily.save(daily.HOME / 'state.json', prior)
    info = dict(target_session=m.r3.SESSION, swing_history_enrolled=True, automatic_catalog_blockers=[],
                provider_calls=False, state_modified=False, live_enabled=False, failed_snapshot_read=True,
                owner_state=dict(runtime_status='FAILED', halt_reason='OPTION_RUNTIME_FAILED', entry_halted=True),
                start_blockers=['OWNER_NOT_NORMALLY_STOPPED', 'OWNER_HALT_REQUIRES_REVIEW'],
                last_runtime_started_at='2026-11-23T15:01:00+00:00')
    monkeypatch.setattr(release, 'structured', Mock(return_value=info))
    monkeypatch.setattr(daily.Backend, 'container', Mock(return_value={
        'Id': 'saved', 'State': {'Status': 'exited', 'ExitCode': 2, 'OOMKilled': False}}))
    report = dict(run_id=m.TIMEOUT_RUN, status='SAVED_SESSION_REPORT', live_enabled=False,
                  window_start='2026-11-23T15:00:00+00:00', window_end='2026-11-23T15:13:22+00:00',
                  container_id='saved', image_id='original', worker_exit={'exit_code': 2, 'failures': [
                      {'component': 'RUNTIME', 'error_class': 'FixtureProcessTimeout'}]})
    monkeypatch.setattr(daily.subprocess, 'run', Mock(return_value=SimpleNamespace(stdout=json.dumps(report))))
    assert m.review(release) is True
    release.structured.assert_called_once_with(m.RUNTIME, 'connected-session-host.py', ['daily-info'],
        {'DAILY_INFO'}, runtime_release=m.r3.PIN['release'], image_id=m.r3.R3['image_id'])
    assert list(daily.HOME.iterdir()) == [daily.HOME / 'state.json']
    assert daily.read(daily.HOME / 'state.json') == prior
    info['last_runtime_started_at'] = '2026-11-24T15:01:00+00:00'
    with pytest.raises(ValueError, match='SAVED_DAILY_READ_TIMEOUT_REQUIRED'):
        m.review(release)


def test_reconcile_native_backup_migration_and_pause(tmp_path, monkeypatch):
    from test_dashboard_snapshot import owner as native_owner
    source, _ = native_owner(tmp_path)
    expected = probe.rehearse(source, tmp_path / 'rehearsal', storage_profile=probe.ROW_STORAGE)
    plan = {'source': expected['source_identity']}
    m.cold_copy(upgrade, source, tmp_path / 'extra', plan['source'])
    output = tmp_path / 'release'
    folder = output / 'account-upgrade/upgrade'
    folder.parent.mkdir(parents=True)
    upgrade.upgrade(source, folder, expected)
    release = m.load(ROOT, 'paper-release')
    daily = release.daily
    monkeypatch.setattr(m, 'OWNER', source)
    monkeypatch.setattr(m, 'HELPER', ROOT)
    monkeypatch.setattr(m.admin, 'source_identity', Mock(return_value=m.r3.PIN['helper_release']))
    monkeypatch.setattr(daily, 'private', lambda *a: None)
    monkeypatch.setattr(daily, 'HOME', tmp_path / 'scheduler')
    daily.HOME.mkdir()
    versions = dict(release=m.r3.PIN['release'], helper_release=m.r3.PIN['helper_release'])
    daily.save(daily.HOME / 'config.json', dict(versions, image_id=m.r3.R3['image_id']))
    daily.save(daily.HOME / 'paused.json', {'reason': 'RELEASE_ACCOUNT_MIGRATION'})
    daily.save(daily.HOME / 'state.json', {'attention': 'SESSION_STOPPED_REVIEW_REQUIRED'})
    daily.save(output / 'release.json', dict(versions, status=m.INSTALLED, activation_paused=True,
               live_enabled=False, scheduler_resumed=False, account_reset=False))
    assert m.receipt(release, output, plan)['status'] == 'RELEASE_INSTALLED_PAUSED'
    daily.save(daily.HOME / 'activation.json', {'reason': 'pending'})
    with pytest.raises(ValueError, match='DURABLE_PAUSE_AND_REVIEW_REQUIRED'):
        m.receipt(release, output, plan)
    (daily.HOME / 'activation.json').unlink()
    (folder / 'backup/runtime.json').write_text('changed')
    with pytest.raises(ValueError, match='MIGRATION_EVIDENCE_REQUIRED'):
        m.receipt(release, output, plan)


def test_watch_dispatches_once_and_reads_result_after_operator_yes(staged, monkeypatch):
    m.prepare()
    plan = m.plan_for_install()
    monkeypatch.setattr(m, 'approval', Mock(return_value=True))
    monkeypatch.setattr(m.time, 'sleep', Mock())
    monkeypatch.setattr(m, 'status', Mock(side_effect=[{'status': 'INSTALL_RUNNING'}, {'status': m.INSTALLED}]))
    assert m.watch(plan)['status'] == m.INSTALLED
    assert m.status.call_count == 2
    m.host.command.assert_called_once()
    assert m.host.command.call_args.args[0][-1] == 'worker'
    assert m.r3.read(staged.base / 'request/approved.json')['plan'] == m.host.digest(plan)
    with pytest.raises(FileExistsError):
        m.request_install(staged.report, plan)


def test_installation_binding_detects_changed_enrollment(tmp_path, monkeypatch):
    release = m.load(ROOT, 'paper-release')
    daily = release.daily
    monkeypatch.setattr(m, 'private', Mock())
    monkeypatch.setattr(daily, 'private', Mock())
    monkeypatch.setattr(daily, 'HOME', tmp_path)
    monkeypatch.setattr(daily, 'UNIT_HOME', tmp_path)
    monkeypatch.setattr(daily.host, 'STATE', tmp_path)
    monkeypatch.setattr(m.admin, 'source_identity', Mock(return_value='a'*40))
    monkeypatch.setattr(m, 'reader_identity', Mock(return_value='reader'))
    (tmp_path / 'config').mkdir()
    for name in ('policy.json', 'manifest.json', 'schemas.json', 'runtime.json'):
        (tmp_path / 'config' / name).write_text('{}')
    daily.save(tmp_path / 'config.json', {'release': 'a'*40})
    for name, body in daily.units(m.r3.CHECKOUT).items():
        (tmp_path / name).write_text(body)
    before = m.configuration(release)
    (tmp_path / 'config/policy.json').write_text('{"updated":true}')
    assert before != m.configuration(release)
    daily.save(tmp_path / 'activation.json', {'pending': True})
    with pytest.raises(ValueError, match='INSTALLED_CONFIG_OR_HOLD_CHANGED'):
        m.configuration(release)


@pytest.fixture
def phone(request, monkeypatch):
    stage = m.follow_install()
    assert stage.HOME == Path('/root/paper-follow-1228') and stage.HOME != m.HOME
    assert stage.HELPER == stage.r3.PRIOR / 'source' and stage.RUNTIME == stage.r3.PRIOR / 'runtime'
    assert stage.r3.JOB == m.r3.follow_session().JOB
    assert stage.r3.PIN['helper_release'].startswith('93b315c') and stage.r3.PIN['release'].startswith('8c2890c')
    real_reservation = stage.reservation
    monkeypatch.setitem(globals(), 'm', stage)
    data = request.getfixturevalue('staged')
    monkeypatch.setattr(m, 'reservation', real_reservation)
    # Only the CLI entry checks root. SQLite and file ownership checks run as the real test user.
    cli = SimpleNamespace(**vars(os))
    cli.geteuid = lambda: 0
    monkeypatch.setattr(m, 'os', cli)
    monkeypatch.setattr(m.r3, 'os', cli)
    monkeypatch.setattr(m.sys, 'stdin', Mock(isatty=lambda: True))
    monkeypatch.setattr(m.sys.stdout, 'isatty', lambda: True)
    monkeypatch.setattr(m.r3, 'require_volume', Mock())
    monkeypatch.setattr(m.r3, 'CHECKOUT', Path.cwd())
    monkeypatch.setattr(m.r3, 'JOB', m.r3.PRIOR / 'provider-20261228')
    monkeypatch.setattr(m.r3, 'SOURCE', m.r3.JOB / 'source')
    monkeypatch.setattr(m.r3.access.connected, 'private', m.private)
    monkeypatch.setattr(m, 'approval', Mock(return_value=False))
    monkeypatch.setattr(m.time, 'sleep', Mock())
    data.clock[0] = m.r3.START.replace(hour=12, minute=53, second=20)

    def command(args):
        if args[0] == 'git' and 'worktree' in args:
            m.r3.SOURCE.mkdir()
        if args[0] == 'systemd-run' and 'dispatch' in args:
            # The private backup and durable receipt must already exist at this point.
            m.verify_copy(m.plan_for_install(), upgrade)
            assert args[-2:] == ['--follow-at', '2026-12-28T12:53:50-05:00']
        return 'active'

    def observation():
        data.clock[0] += timedelta(seconds=60)
        data.report['provider']['last_checked_at'] = data.clock[0].isoformat()
        return data.report

    m.host.command.side_effect = command
    monkeypatch.setattr(m.r3, 'observe', Mock(side_effect=observation))
    return data


def test_phone_decline_and_no_replay(phone):
    assert m.main('authorize-once') == {'status': 'NO_INSTALL_REQUESTED'}
    assert m.main('status') == phone.report
    assert m.passed(phone.report) == 300
    assert m.prepared(m.plan_for_install())['watch_command'].endswith('watch --follow-now')
    m.approval.assert_called_once()
    assert not (m.HOME / 'request').exists()
    with pytest.raises(ValueError, match='PRIOR_ATTEMPT'):
        m.main('authorize-once')
    assert probe.identity(phone.source) == phone.before
    phone.release.execute.assert_not_called()
    assert sum(c.args[0][0] == 'systemd-run' for c in m.host.command.call_args_list) == 1


@pytest.mark.parametrize('stop', ['tty', 'access', 'volume', 'claimed', 'cutoff', 'backup', 'clock'])
def test_phone_preparation_stops_before_scheduling(phone, stop):
    if stop == 'tty':
        m.sys.stdin.isatty = lambda: False
    if stop == 'access':
        m.r3.access.review.return_value = {'status': 'REVIEW_REQUIRED'}
    if stop == 'volume':
        m.r3.require_volume.side_effect = ValueError('MOUNT')
    if stop == 'claimed':
        m.r3.JOB.mkdir()
    if stop == 'cutoff':
        phone.clock[0] = m.r3.CLOSE
    if stop == 'backup':
        (phone.source / 'runtime.json').write_text('changed')
    if stop == 'clock':
        m.review.side_effect = lambda _: phone.clock.__setitem__(0, m.r3.CLOSE)
    with pytest.raises(ValueError):
        m.main('authorize-once')
    assert not (m.r3.JOB / 'reservation.json').exists()
    m.host.command.assert_not_called()
    m.approval.assert_not_called()
    phone.release.execute.assert_not_called()


@pytest.mark.parametrize('change', ['time', 'source', 'report', 'lost'])
def test_phone_receipt_mismatch_blocks_install(phone, change):
    if change == 'lost':
        command = m.host.command.side_effect

        def lose_ack(args):
            if args[0] == 'systemd-run':
                raise OSError('unconfirmed')
            return command(args)

        m.host.command.side_effect = lose_ack
        assert m.main('authorize-once')['status'] == 'SCHEDULE_UNCONFIRMED'
        assert not (m.HOME / 'scheduled.json').exists()
        with pytest.raises(ValueError, match='PRIOR_ATTEMPT'):
            m.main('authorize-once')
        m.approval.assert_not_called()
    else:
        assert m.main('authorize-once')['status'] == 'NO_INSTALL_REQUESTED'
        if change == 'time':
            m.host.save(m.HOME / 'scheduled.json', {'status': 'PROVIDER_SCHEDULED', 'at': 'wrong'})
        if change == 'source':
            m.admin.source_identity.side_effect = lambda p: 'a'*40 if p == m.r3.SOURCE else 'b'*40
        if change == 'report':
            phone.report['provider']['last_checked_at'] = (phone.clock[0] - timedelta(seconds=35)).isoformat()
            with pytest.raises(ValueError, match='PREDATES'):
                m.request_install(phone.report, m.plan_for_install())
        else:
            with pytest.raises(ValueError, match='RESERVATION_CHANGED'):
                m.main('watch')
    assert not (m.HOME / 'request').exists()
    phone.release.execute.assert_not_called()


def test_phone_worker_uses_new_profile_and_rechecks_approval(phone, monkeypatch):
    m.approval.return_value = True
    monkeypatch.setattr(m, 'status', Mock(return_value={'status': 'INSTALL_UNCONFIRMED'}))
    assert m.main('authorize-once')['status'] == 'INSTALL_UNCONFIRMED'
    command = m.host.command.call_args.args[0]
    assert command[-2:] == ['worker', '--follow-now'] and '--unit=trade-bot-paused-20261228' in command
    monkeypatch.setenv('INVOCATION_ID', 'test')
    m.r3.observe.side_effect = None
    m.r3.observe.return_value = phone.report
    assert m.main('worker')['status'] == 'MIGRATION_REVIEW_REQUIRED'
    phone.release.execute.assert_called_once_with(m.r3.CHECKOUT, deploy=True,
        output=m.HOME/'trade-bot-release-r3-20261228', runtime_root=phone.output/'runtime',
        qualification=phone.series, release_evidence=phone.output, after_read_timeout='daily-20261123')
    with pytest.raises(FileExistsError):
        m.main('worker')
