"""Paused activation must never roll old code over a possibly migrated account."""
import hashlib
import importlib.util
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

spec = importlib.util.spec_from_file_location('paper_release_test', Path(__file__).parents[1]/'scripts/paper-release.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def setup(tmp_path, monkeypatch, failure=None):
    installed = tmp_path/'installed'
    installed.mkdir()
    home = tmp_path/'daily'
    home.mkdir()
    units = tmp_path/'units'
    units.mkdir()
    config = {'release': 'a'*40, 'image_id': 'old-image', 'max_feed_recoveries': 2}
    (home/'config.json').write_text(json.dumps(config))
    (home/'state.json').write_text('{"attention":"SESSION_STOPPED_REVIEW_REQUIRED","days":{"2026-11-20":{"failures":3}}}')
    for name, body in m.daily.units(installed).items():
        (units/name).write_text(body)
    monkeypatch.setattr(m.daily, 'HOME', home)
    monkeypatch.setattr(m.daily, 'UNIT_HOME', units)
    monkeypatch.setattr(m.daily, 'private', lambda *a: None)
    monkeypatch.setattr(m.daily.host, 'no_active_session', lambda: None)
    calls = []
    heads = {str(installed): 'a'*40, str(m.ROOT): 'b'*40}
    def git(root, *args):
        calls.append(('git', *args))
        if args[:2] == ('status', '--porcelain'):
            return 'dirty' if failure == 'dirty' else ''
        if args[:2] == ('rev-parse', 'HEAD'):
            return heads[str(root)]
        if args[:2] == ('switch', '--detach'):
            heads[str(root)] = args[2]
        return ''
    monkeypatch.setattr(m, 'git', git)
    # Activation/rollback remains testable behind the unfinished real deployment gate.
    monkeypatch.setattr(m, 'qualified_image', lambda *a, **k: {
        'status': 'QUALIFIED_IMAGE_REUSED', 'image_id': 'new-image', 'qualification_sha256': 'd' * 64})
    monkeypatch.setattr(m, 'migration_expectation', lambda *a: {'source': 'reviewed'})
    def migrate(*args):
        calls.append(('migrate-account',))
        assert (home / 'paused.json').exists()
        assert json.loads((home / 'config.json').read_text())['image_id'] == 'new-image'
        if failure == 'migration':
            raise ValueError('COMMIT_OUTCOME_UNKNOWN')
        return {'status': 'ACCOUNT_MIGRATED', 'financial_history': 'UNCHANGED',
                'migration': {'status': 'MIGRATED'}}
    monkeypatch.setattr(m, 'migrate_account', migrate)
    def command(args, **kwargs):
        calls.append(tuple(args))
        if args[:2] == ['systemctl', 'show']:
            return SimpleNamespace(returncode=0, stdout='active' if failure == 'busy' else 'inactive')
        return SimpleNamespace(returncode=0, stdout='')
    monkeypatch.setattr(m, 'command', command)
    ticks = iter(range(0, 1000, 31))
    monkeypatch.setattr(m.time, 'monotonic', lambda: next(ticks))
    monkeypatch.setattr(m.time, 'sleep', lambda s: None)
    owner = {'runtime_status': 'STOPPED', 'halt_reason': 'OPTION_RUNTIME_STOPPED', 'owner_revision': 8765}
    def structured(root, script, args, expected, **kwargs):
        calls.append((script, *args))
        if args[0] == 'build':
            return {'status': 'IMAGE_BUILT', 'image_id': 'new-image'}
        if args[0] == 'daily-info':
            return {'status': 'DAILY_INFO', 'start_blockers': ['BLOCKED'] if failure == 'owner' else [],
                    'owner_state': owner, 'automatic_catalog_blockers': [], 'live_enabled': False, 'target_session': '2026-11-23',
                    'swing_history_enrolled': True, 'swing_expiration': '2026-11-27'}
        if args[0] == 'capture-session':
            if failure == 'capture' or (failure == 'swing' and args[-1] == '2026-11-27'):
                raise m.ReleaseStageFailed({'step': 'capture-session', 'failure': {
                    'stage': 'STRIKE_DISCOVERY' if failure == 'swing' else 'VALIDATE_PLAN',
                    'reason': 'STRIKE_LISTING_EMPTY' if failure == 'swing' else 'SCHEMA_CONTRACT_CHANGED'}})
            return {'status': 'CATALOG_CAPTURED', 'provider_tool_calls': 8}
        if args[0] == 'recover-snapshot':
            return {'status': 'PUBLISHED', 'source_modified': False, 'held_plays': 0}
        if args[0] == 'install':
            assert args == ['install', '--keep-timer-stopped']
            (home/'config.json').write_text(json.dumps(dict(config, release='b'*40, image_id='new-image')))
            if failure in {'install', 'rollback'}:
                raise m.ReleaseStageFailed({'step': 'install'})
            return {'status': 'DAILY_SCHEDULE_INSTALLED', 'release': 'b'*40, 'image_id': 'new-image'}
        if args[0] == 'update-reader':
            if failure in {'reader', 'rollback'} and (heads[str(installed)] == 'b'*40 or failure == 'rollback'):
                raise m.ReleaseStageFailed({'step': 'update-reader'})
            return {'status': 'DASHBOARD_READER_UPDATED'}
        raise AssertionError(args)
    monkeypatch.setattr(m, 'structured', structured)
    return installed, home, calls, heads, config


@pytest.mark.parametrize('deploy', [False, True])
def test_candidate_qualifies_before_install_and_never_resumes_or_changes_daily_state(tmp_path, monkeypatch, deploy):
    checkout, home, calls, heads, _ = setup(tmp_path, monkeypatch)
    before = (home/'state.json').read_bytes()
    result = m.execute(checkout, deploy=deploy, output=tmp_path/'proof')
    assert result['status'] == ('RELEASE_INSTALLED_PAUSED' if deploy else 'CANDIDATE_READ_CHECKED')
    assert not any('build' in c for c in calls)
    assert len([c for c in calls if c[:2] == ('connected-session-host.py', 'capture-session')]) == 2
    assert (home/'state.json').read_bytes() == before
    assert (('systemctl', 'start', m.TIMER) in calls) is not deploy
    assert (home / 'paused.json').exists() is deploy
    assert not any('resume' in c or 'run' in c or 'enroll-session' in c for c in calls)
    if deploy:
        assert calls.index(('git', 'switch', '--detach', 'b'*40)) > calls.index(('connected-session-host.py', 'recover-snapshot'))
        assert json.loads((tmp_path / 'proof/release.json').read_text())['account_source_modified'] is True
    else:
        assert heads[str(checkout)] == 'a'*40


@pytest.mark.parametrize('failure', ['capture', 'swing', 'owner', 'busy', 'install', 'rollback'])
def test_failed_handoff_stops_before_install_or_rolls_back_before_timer_restart(tmp_path, monkeypatch, failure):
    checkout, home, calls, heads, config = setup(tmp_path, monkeypatch, failure)
    before = (home/'state.json').read_bytes()
    result = m.execute(checkout, deploy=True, output=tmp_path/'proof')
    expected = 'ROLLBACK_FAILED' if failure == 'rollback' else 'ROLLED_BACK' if failure == 'install' else 'FAILED'
    assert result['status'] == expected
    assert heads[str(checkout)] == 'a'*40
    assert json.loads((home/'config.json').read_text()) == config
    assert (home/'state.json').read_bytes() == before
    if failure in {'rollback', 'install'}:
        assert ('systemctl', 'start', m.TIMER) not in calls
        assert (home / 'paused.json').exists()
    else:
        assert calls[-1] == ('systemctl', 'start', m.TIMER)
    if failure == 'capture':
        assert result['last_failure']['failure']['stage'] == 'VALIDATE_PLAN'
    if failure == 'swing':
        assert result['last_failure']['failure']['reason'] == 'STRIKE_LISTING_EMPTY'
        assert len([c for c in calls if c[:2] == ('connected-session-host.py', 'capture-session')]) == 2
    if failure in {'capture', 'swing', 'owner', 'busy'}:
        assert not any(c[:2] == ('git', 'switch') for c in calls)


@pytest.mark.parametrize('failure', ['migration', 'reader'])
def test_migration_or_later_failure_keeps_new_code_paused_without_account_restore(tmp_path, monkeypatch, failure):
    checkout, home, calls, heads, _ = setup(tmp_path, monkeypatch, failure)
    prior_state = (home / 'state.json').read_bytes()
    result = m.execute(checkout, deploy=True, output=tmp_path / 'proof')
    assert result['status'] == 'MIGRATION_REVIEW_REQUIRED'
    assert heads[str(checkout)] == 'b' * 40
    assert json.loads((home / 'config.json').read_text())['image_id'] == 'new-image'
    assert (home / 'paused.json').exists() and (home / 'state.json').read_bytes() == prior_state
    assert ('systemctl', 'start', m.TIMER) not in calls
    assert ('git', 'switch', '--detach', 'a' * 40) not in calls
    saved = json.loads((tmp_path / 'proof/release.json').read_text())
    assert saved['migration_attempted'] and saved['activation_paused'] and not saved['timer_restored']
    assert saved['account_source_modified'] is (None if failure == 'migration' else True)
    assert (tmp_path / 'proof/previous-installation.json').is_file()


def test_external_helper_installs_only_the_qualified_runtime_revision(tmp_path, monkeypatch):
    checkout, _, calls, heads, _ = setup(tmp_path, monkeypatch)
    runtime_root = tmp_path / 'runtime-source'
    runtime_root.mkdir()
    heads[str(runtime_root)] = 'b' * 40
    heads[str(m.ROOT)] = 'c' * 40
    checked = []
    real = m.structured
    def structured(root, *args, **kwargs):
        checked.append(root)
        return real(root, *args, **kwargs)
    monkeypatch.setattr(m, 'structured', structured)
    result = m.execute(checkout, deploy=True, output=tmp_path / 'proof', runtime_root=runtime_root)
    assert result['status'] == 'RELEASE_INSTALLED_PAUSED' and result['release'] == 'b' * 40
    assert heads[str(checkout)] == 'b' * 40
    assert m.ROOT not in checked
    assert ('git', 'switch', '--detach', 'c' * 40) not in calls


@pytest.mark.parametrize('additional_failure', [False, True])
def test_retained_timeout_preflight_uses_exact_existing_review_without_clearing_hold(tmp_path, monkeypatch, additional_failure):
    checkout, home, calls, _, _ = setup(tmp_path, monkeypatch)
    run = 'daily-20261123'
    state = {'attention': 'SESSION_STOPPED_REVIEW_REQUIRED', 'days': {'2026-11-23': {
        'run_id': run, 'done': True, 'launch_attempted': True, 'container_id': 'old-worker', 'image_id': 'old-image'}}}
    (home / 'state.json').write_text(json.dumps(state))
    before = (home / 'state.json').read_bytes()
    failures = [{'component': 'RUNTIME', 'error_class': 'FixtureProcessTimeout'}]
    if additional_failure:
        failures.append({'component': 'COLLECTOR', 'error_class': 'TimeoutError'})
    report = {'status': 'SAVED_SESSION_REPORT', 'run_id': run, 'live_enabled': False,
        'worker_exit': {'exit_code': 2, 'failures': failures},
        'window_start': '2026-11-23T15:00:00+00:00', 'window_end': '2026-11-23T18:00:00+00:00'}
    def read_report(run_id, *, expected_container, expected_image):
        assert (run_id, expected_container, expected_image) == (run, 'old-worker', 'old-image')
        return report
    monkeypatch.setattr(m.daily, 'Backend', lambda *a, **k: SimpleNamespace(
        container=lambda run_id, image_id: {'Id': 'old-worker', 'State': {
            'Status': 'exited', 'ExitCode': 2, 'OOMKilled': False}}, report=read_report))
    real = m.structured
    def structured(root, script, args, expected, **kwargs):
        result = real(root, script, args, expected, **kwargs)
        if args[0] == 'daily-info':
            result.update(start_blockers=['OWNER_NOT_NORMALLY_STOPPED', 'OWNER_HALT_REQUIRES_REVIEW'],
                          failed_snapshot_read=True, last_runtime_started_at='2026-11-23T15:00:01+00:00',
                          owner_state={'runtime_status': 'FAILED', 'halt_reason': 'OPTION_RUNTIME_FAILED',
                                       'entry_halted': True, 'owner_revision': 9412})
        return result
    monkeypatch.setattr(m, 'structured', structured)
    result = m.execute(checkout, output=tmp_path / 'proof', after_read_timeout=run)
    assert result['status'] == ('FAILED' if additional_failure else 'CANDIDATE_READ_CHECKED')
    assert (home / 'state.json').read_bytes() == before
    assert not (home / 'paused.json').exists()
    assert not any('resume' in c or 'migrate-account' in c or 'install' in c for c in calls)
    if additional_failure:
        assert not any('capture-session' in c for c in calls)


@pytest.mark.parametrize('change', [None, 'image', 'source', 'probe', 'worker', 'account'])
def test_migration_receipt_is_bound_to_same_image_series_and_unchanged_account(tmp_path, change):
    probe = tmp_path / 'probe.py'
    probe.write_text('pinned rehearsal')
    artifact = {'image_id': 'sha256:' + 'a' * 64, 'evidence_directory': str(tmp_path / 'series')}
    record = {'version': 'paper-migration-check-host-v1', 'status': 'MIGRATION_REHEARSAL_PASSED',
        'image_id': artifact['image_id'], 'source_qualification': artifact['evidence_directory'],
        'source_mount': 'READ_ONLY', 'resource_contract': m.soak.resources.limits(m.soak.resources.PAPER),
        'restart_count': 0, 'worker': {'Status': 'exited', 'ExitCode': 0, 'OOMKilled': False},
        'probe_sha256': hashlib.sha256(probe.read_bytes()).hexdigest(),
        'result': {'status': 'MIGRATION_REHEARSAL_PASSED', 'source_modified': False,
                   'financial_history': 'UNCHANGED', 'runtime_configuration': 'UNCHANGED',
                   'publication': {'status': 'PUBLISHED'}, 'source_identity': {'bound': True},
                   'history': {'bound': True}, 'migration': {'bound': True}}}
    if change == 'image':
        record['image_id'] = 'sha256:' + 'b' * 64
    elif change == 'source':
        record['source_qualification'] = str(tmp_path / 'different-series')
    elif change == 'probe':
        probe.write_text('changed')
    elif change == 'worker':
        record['worker']['ExitCode'] = 1
    elif change == 'account':
        record['result']['source_modified'] = True
    (tmp_path / 'check.json').write_text(json.dumps(record))
    if change is None:
        assert m.migration_expectation(tmp_path, artifact) == {
            k: record['result'][k] for k in ('source_identity', 'history', 'migration')}
    else:
        with pytest.raises(ValueError, match='MATCHING_MIGRATION_REHEARSAL_REQUIRED'):
            m.migration_expectation(tmp_path, artifact)


@pytest.mark.parametrize('times_out', [False, True])
def test_migration_container_has_only_owner_backup_and_pinned_code_mounts(tmp_path, monkeypatch, times_out):
    qualification = tmp_path / 'qualification'
    qualification.mkdir()
    (qualification / 'host.json').write_text(json.dumps({'release': 'a' * 40}))
    artifact = {'image_id': 'sha256:' + 'b' * 64, 'evidence_directory': str(qualification)}
    folder = tmp_path / 'release'
    folder.mkdir()
    monkeypatch.setattr(m.daily, 'private', lambda *a: None)
    monkeypatch.setattr(m.daily.host, 'STATE', tmp_path / 'state')
    calls = []
    def command(args, **kwargs):
        calls.append(args)
        if args[:3] == ['docker', 'container', 'inspect']:
            return SimpleNamespace(stdout=json.dumps([{'Id': 'c' * 64, 'Image': artifact['image_id'],
                'State': {'Status': 'exited', 'ExitCode': 0, 'OOMKilled': False}, 'RestartCount': 0}]))
        return SimpleNamespace(stdout='c' * 64)
    monkeypatch.setattr(m, 'command', command)
    def start(args, **kwargs):
        if times_out:
            raise subprocess.TimeoutExpired(args, kwargs['timeout'])
        result = folder / 'account-upgrade/upgrade/result.json'
        result.parent.mkdir()
        result.write_text(json.dumps({'status': 'ACCOUNT_MIGRATED'}))
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(m.subprocess, 'run', start)
    if times_out:
        with pytest.raises(subprocess.TimeoutExpired):
            m.migrate_account(folder, artifact, {'bound': True})
    else:
        result = m.migrate_account(folder, artifact, {'bound': True})
        assert result['host_backup_directory'] == str(folder / 'account-upgrade/upgrade/backup')
    args = calls[0]
    assert args[args.index('--network') + 1] == 'none'
    assert args[args.index('--entrypoint') + 1] == 'python'
    assert args[args.index('--cpus') + 1] == '2'
    assert args[args.index('--memory') + 1] == args[args.index('--memory-swap') + 1] == '2147483648'
    assert '--read-only' in args and args[args.index('--cap-drop') + 1] == 'ALL'
    mounts = [args[n + 1] for n, arg in enumerate(args) if arg == '--mount']
    data = folder / 'account-upgrade'
    assert mounts == [f'type=bind,src={data},dst=/evidence',
        f'type=bind,src={tmp_path}/state/owner,dst=/owner',
        f'type=bind,src={data}/paper-account-upgrade.py,dst=/paper-account-upgrade.py,readonly',
        f'type=bind,src={data}/paper-migration-check.py,dst=/paper-migration-check.py,readonly',
        f'type=bind,src={data}/expected.json,dst=/expected.json,readonly']
    assert calls[-1] == ['docker', 'stop', '--time', '5', 'c' * 64]
    assert (data / 'container.json').is_file()


def test_dirty_checkout_never_stops_timer(tmp_path, monkeypatch):
    checkout, _, calls, _, _ = setup(tmp_path, monkeypatch, 'dirty')
    with pytest.raises(ValueError, match='CLEAN_RELEASE'):
        m.execute(checkout, deploy=True, output=tmp_path/'proof')
    assert not any(c[0] == 'systemctl' for c in calls)


def test_zero_exit_controller_busy_is_not_success(monkeypatch):
    monkeypatch.setattr(m, 'command', lambda *a, **k: SimpleNamespace(returncode=0,
        stdout='{"status":"CONTROLLER_BUSY"}', stderr=''))
    with pytest.raises(m.ReleaseStageFailed):
        m.structured(m.ROOT, 'paper-daily.py', ['install'], {'DAILY_SCHEDULE_INSTALLED'})


def test_structured_failure_on_stderr_retains_capture_cause_without_raw_errors(monkeypatch):
    failure = {'status': 'CAPTURE_FAILED', 'exit_code': 1,
               'failure': {'stage': 'VALIDATE_PLAN', 'error_classes': ['SchemaContractChanged'],
                           'completed_reads': 0, 'private': 'DO_NOT_EXPORT'}}
    monkeypatch.setattr(m, 'command', lambda *a, **k: SimpleNamespace(returncode=1,
        stdout='', stderr='PRIVATE STDERR\n' + json.dumps(failure)))
    with pytest.raises(m.ReleaseStageFailed) as caught:
        m.structured(m.ROOT, 'connected-session-host.py', ['capture-session'], {'CATALOG_CAPTURED'})
    assert caught.value.detail['failure']['error_classes'] == ['SchemaContractChanged']
    assert 'PRIVATE' not in str(caught.value.detail) and 'DO_NOT_EXPORT' not in str(caught.value.detail)
