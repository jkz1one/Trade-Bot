"""Live publication-only monitoring and stopped audit stay distinct and bound."""
import fcntl
import json
import os
import shutil
import sqlite3
import subprocess
from contextlib import closing
from datetime import timedelta
from types import SimpleNamespace

import pytest
from test_lifecycle_observation import published as published  # noqa: PLC0414
from test_paper_session_report import module as reports
from test_paper_soak_promotion import initialized as initialized  # noqa: PLC0414
from soak_worker import BASE


def live(output, *, start=None, now=None, binding=None):
    folder = output / 'dashboard'
    return reports.published_report(folder, binding or json.loads((folder / 'binding.json').read_text()),
        (start or BASE).isoformat(), expected_source=str(output / 'owner/options.db'),
        expected_destination=str(folder), clock_source=lambda: now or BASE + timedelta(seconds=1))


def forbidden(*a, **k):
    pytest.fail('Native report/backup/telemetry read attempted by live monitoring')


def test_live_projection_succeeds_with_all_owner_sources_locked(published, monkeypatch):
    before = {p: p.read_bytes() for p in (published / 'owner').iterdir() if p.is_file()}
    monkeypatch.setattr(reports, 'connection', forbidden)
    monkeypatch.setattr(reports, 'report', forbidden)
    monkeypatch.setattr(reports, 'stored_runtime_timing_evidence', forbidden)
    with closing(sqlite3.connect(published / 'owner/options.db', timeout=0)) as db:
        db.execute('BEGIN EXCLUSIVE')
        result = live(published)
        db.rollback()
    assert result['accounting'] == 'VERIFIED' and result['account_total_fills'] == 0
    assert result['report_source'] == 'PUBLISHED_DASHBOARD'
    assert result['runtime_timing']['status'] == 'DEFERRED'
    assert 'collection' not in result and 'collector_failures' not in result
    assert result['collector_evidence'] == 'DEFERRED_UNTIL_STOPPED_AUDIT'
    assert not result['qualification_ready'] and not result['provider_calls'] and not result['live_enabled']
    assert all(p.read_bytes() == raw for p, raw in before.items())
    text = reports.short_report(result)
    assert 'Complete capture and timing audit follows shutdown' in text
    assert 'delivered 0' not in text


def test_live_accounting_does_not_render_dashboard_history(published, monkeypatch):
    from app.mixed import observer, runtime

    monkeypatch.setattr(observer, 'history_chart', forbidden)
    monkeypatch.setattr(observer, 'stored_stream', forbidden)
    monkeypatch.setattr(runtime, 'stored_company_earnings', forbidden)
    result = live(published)
    assert result['accounting'] == 'VERIFIED' and result['account_total_fills'] == 0


@pytest.mark.parametrize('damage', ['cash', 'settled_cash', 'account', 'future', 'incomplete', 'issues'])
def test_live_financial_reader_preserves_receipt_reconciliation(published, monkeypatch, damage):
    monkeypatch.setattr(reports, 'connection', forbidden)
    monkeypatch.setattr(reports, 'report', forbidden)
    with sqlite3.connect(published / 'dashboard/options.db') as db:
        row = db.execute('SELECT snapshot_json FROM execution_portfolio_control').fetchone()
        snapshot = json.loads(row[0])
        if damage in ('cash', 'settled_cash'):
            snapshot[damage] = str(int(snapshot[damage]) + 1)
        elif damage == 'account': snapshot['account_id'] = 'foreign'
        elif damage == 'future': snapshot['captured_at'] = (BASE + timedelta(seconds=10)).isoformat()
        elif damage == 'incomplete': snapshot['complete'] = False
        else: db.execute("UPDATE execution_control SET issues_json='[\"UNRECONCILED\"]'")
        db.execute('UPDATE execution_portfolio_control SET snapshot_json=?', (json.dumps(snapshot),))
    with pytest.raises(ValueError, match='LIVE_REPORT_ACCOUNTING_UNAVAILABLE'):
        live(published)


@pytest.mark.parametrize('damage', ['stale', 'prior_run', 'source', 'destination', 'terminal', 'accounting', 'missing'])
def test_missing_stale_foreign_or_invalid_publication_never_falls_back_to_owner(published, monkeypatch, damage):
    monkeypatch.setattr(reports, 'report', forbidden)
    monkeypatch.setattr(reports, 'connection', forbidden)
    binding = json.loads((published / 'dashboard/binding.json').read_text())
    start, now = BASE, BASE + timedelta(seconds=1)
    if damage == 'stale': now += timedelta(seconds=31)
    elif damage == 'prior_run': start = now
    elif damage in ('source', 'destination'):
        binding['source_journal' if damage == 'source' else 'destination'] = '/foreign'
    elif damage == 'missing': (published / 'dashboard/options.db').unlink()
    else:
        with sqlite3.connect(published / 'dashboard/options.db') as db:
            if damage == 'terminal':
                db.execute("UPDATE execution_option_runtime SET status='STOPPED'")
                db.execute('UPDATE execution_control SET halted=1')
            else: db.execute("UPDATE execution_portfolio_control SET snapshot_json='{}'")
    with pytest.raises((ValueError, OSError)):
        live(published, start=start, now=now, binding=binding)


@pytest.mark.parametrize('always', [False, True])
def test_replaced_publication_restarts_only_the_bounded_reader(published, monkeypatch, always):
    original = reports.owner_report
    calls = []
    def replaced(*args, **kwargs):
        value = original(*args, **kwargs); calls.append(1)
        if always or len(calls) == 1:
            source = published / 'dashboard/options.db'; temporary = source.with_suffix('.replacement')
            shutil.copy2(source, temporary); os.replace(temporary, source)
        return value
    monkeypatch.setattr(reports, 'owner_report', replaced)
    if always:
        with pytest.raises(ValueError, match='replaced'):
            live(published)
    else: assert live(published)['accounting'] == 'VERIFIED'
    assert len(calls) == 2


def test_stopped_report_holds_owner_lease_and_refuses_active_owner(initialized, monkeypatch):
    output, _ = initialized; lock = output / 'owner/options.db.runtime.lock'
    monkeypatch.setattr(reports, 'report', forbidden)
    with lock.open('rb') as owner:
        fcntl.flock(owner, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(ValueError, match='STOPPED_REPORT_OWNER_ACTIVE'):
            reports.stopped_report(output, BASE.isoformat(), BASE.isoformat())
    def audit(*args, **kwargs):
        with lock.open('rb') as entrant, pytest.raises(BlockingIOError):
            fcntl.flock(entrant, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return {'full_audit': True}
    monkeypatch.setattr(reports, 'report', audit)
    assert reports.stopped_report(output, BASE.isoformat(), BASE.isoformat()) == {'full_audit': True}


@pytest.mark.parametrize('elapsed', [0, 14.7, 29.9, 30, 31, -1])
def test_prepared_snapshot_wait_is_bounded_and_never_a_live_report(published, elapsed):
    from soak_worker import awaiting_initial_publication, file_identity
    directory = published / 'dashboard'
    binding = json.loads((directory / 'binding.json').read_text())
    initial = file_identity(directory / 'options.db', os.getuid(), os.getgid())
    if 0 <= elapsed < 30:
        assert awaiting_initial_publication(directory, binding, initial, elapsed)
    else:
        with pytest.raises(ValueError, match='SOAK_FIRST_PUBLICATION_DEADLINE'):
            awaiting_initial_publication(directory, binding, initial, elapsed)
    source = directory / 'options.db'; replacement = source.with_suffix('.replacement')
    shutil.copy2(source, replacement); os.replace(replacement, source)
    # Any replacement goes through all live accounting/freshness/terminal checks.
    assert not awaiting_initial_publication(directory, binding, initial, elapsed)


@pytest.fixture
def host_publication(tmp_path, monkeypatch):
    monkeypatch.setattr(reports, 'EXPORTS', tmp_path)
    folder = tmp_path / 'connected-price-options-v1'; folder.mkdir(mode=0o711)
    binding = {'version': 'native-dashboard-snapshot-v1', 'source_journal': '/source/options.db',
               'destination': '/exports/' + folder.name, 'publisher_uid': 0, 'reader_uid': 10001,
               'reader_gid': 10001, 'population_id': 'paper', 'owner_configuration_sha256': 'c' * 64}
    (folder / 'binding.json').write_text(json.dumps(binding)); (folder / 'binding.json').chmod(0o600)
    item = {'image': 'sha256:' + 'a' * 64, 'cmd': ['python', '-I', '-W', 'error', '-m',
            'app.mixed.connected_runtime', 'run', '--snapshot-directory', binding['destination']]}
    good = {'observation_profile': reports.LIVE_REPORT_PROFILE, 'report_source': 'PUBLISHED_DASHBOARD',
            'accounting': 'VERIFIED', 'live_enabled': False, 'provider_calls': False}
    return folder, item, good


def test_host_reader_uses_exact_image_with_only_readonly_publication_and_reporter(host_publication, monkeypatch):
    folder, item, good = host_publication; calls = []
    def run(args, **kwargs):
        calls.append((args, kwargs)); return SimpleNamespace(stdout=json.dumps(good), returncode=0)
    monkeypatch.setattr(reports.subprocess, 'run', run)
    assert reports.host_live_report(item, BASE.isoformat()) == good
    args, options = calls[0]
    assert args[:3] == ['docker', 'run', '--rm'] and options['timeout'] == 20
    for flag, value in [('--network','none'), ('--user','10001:10001'), ('--memory','256m'),
                        ('--memory-swap','256m'), ('--cpus','0.5'), ('--pids-limit','32')]:
        assert args[args.index(flag)+1] == value
    assert '--read-only' in args and item['image'] in args
    mounts = [args[i+1] for i,v in enumerate(args) if v == '--mount']
    assert len(mounts) == 2 and all(v.endswith(',readonly') for v in mounts)
    destination = item['cmd'][-1]
    assert mounts[0] == f'type=bind,src={folder},dst={destination},readonly'
    assert args[-1] == destination and '--pull=never' in args
    assert 'm.published_report(Path(sys.argv[3])' in args[args.index('-c') + 1]
    assert 'paper-session-report.py' in mounts[1]
    assert len(calls) == 1


@pytest.mark.parametrize('cleanup_fails', [False, True])
def test_lost_reader_reply_cleans_up_only_its_own_helper(host_publication, monkeypatch, cleanup_fails):
    _, item, _ = host_publication; calls = []
    def run(args, **kwargs):
        calls.append(args)
        if args[1] == 'run': raise subprocess.TimeoutExpired(args, 20)
        if cleanup_fails: raise OSError('daemon unavailable')
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(reports.subprocess, 'run', run)
    with pytest.raises(subprocess.TimeoutExpired): reports.host_live_report(item, BASE.isoformat())
    name = calls[0][calls[0].index('--name')+1]
    assert name.startswith('trade-bot-paper-report-')
    assert calls[1] == ['docker', 'rm', '--force', name]


@pytest.mark.parametrize('error', [subprocess.CalledProcessError(1, ['private-command']),
                                 subprocess.TimeoutExpired(['private-command'], 5)])
def test_cli_sanitizes_docker_failures(monkeypatch, capsys, error):
    import runpy
    def run(*args, **kwargs): raise error
    monkeypatch.setattr(reports.subprocess, 'run', run)
    monkeypatch.setattr('sys.argv', ['report', '--run-id', 'daily-20261028'])
    with pytest.raises(SystemExit) as stopped:
        runpy.run_path(reports.__file__, run_name='__main__')
    assert stopped.value.code == 2
    output = capsys.readouterr()
    assert not output.err and 'private-command' not in output.out
    assert json.loads(output.out)['status'] == 'UNAVAILABLE'


@pytest.mark.parametrize('change', ['image', 'snapshot', 'duplicate_snapshot', 'binding', 'unverified'])
def test_host_reader_refuses_unbound_inputs_or_unverified_output(host_publication, monkeypatch, change):
    folder, item, good = host_publication; calls = []
    if change == 'image': item['image'] = 'latest'
    elif change == 'snapshot': item['cmd'][-1] = '/state/owner'
    elif change == 'duplicate_snapshot': item['cmd'] += ['--snapshot-directory', item['cmd'][-1]]
    elif change == 'binding': (folder/'binding.json').chmod(0o644)
    else: good['accounting'] = 'UNAVAILABLE'
    def run(args, **kwargs):
        calls.append(args); return SimpleNamespace(stdout=json.dumps(good), returncode=0)
    monkeypatch.setattr(reports.subprocess, 'run', run)
    with pytest.raises(ValueError): reports.host_live_report(item, BASE.isoformat())
    assert len(calls) == (1 if change == 'unverified' else 0)


@pytest.mark.parametrize('change', ['id', 'image', 'restart', 'stop'])
def test_session_transition_during_read_never_gets_a_current_report(monkeypatch, change):
    import copy
    initial = {'id': 'a' * 64, 'image': 'sha256:' + 'b' * 64, 'cmd': [], 'label': 'bound',
               'state': {'Status': 'running', 'StartedAt': BASE.isoformat()}}
    later = copy.deepcopy(initial)
    if change == 'id': later['id'] = 'c' * 64
    elif change == 'image': later['image'] = 'sha256:' + 'c' * 64
    elif change == 'restart': later['state']['StartedAt'] = (BASE + timedelta(seconds=1)).isoformat()
    else: later['state']['Status'] = 'exited'
    items = iter([initial, later])
    monkeypatch.setattr(reports, 'inspect_session', lambda _: next(items))
    monkeypatch.setattr(reports, 'host_live_report', lambda *a: {'window_end': (BASE+timedelta(seconds=10)).isoformat()})
    monkeypatch.setattr('sys.argv', ['report', '--run-id', 'daily-20261028'])
    with pytest.raises(ValueError, match='SESSION_CHANGED_DURING_REPORT'):
        reports.main()


@pytest.mark.parametrize('field', ['container', 'image'])
def test_daily_expected_identity_is_checked_before_any_report(monkeypatch, field):
    monkeypatch.setattr(reports, 'inspect_session', lambda _: {'id': 'a' * 64, 'image': 'sha256:' + 'b' * 64})
    monkeypatch.setattr(reports, 'host_live_report', forbidden)
    monkeypatch.setattr(reports, 'stopped_report', forbidden)
    monkeypatch.setattr('sys.argv', ['report', '--run-id', 'daily-20261028', '--expected-' + field, 'changed'])
    with pytest.raises(ValueError, match='SESSION_IDENTITY_CHANGED'):
        reports.main()


@pytest.mark.parametrize('damage', [None, 'run_id', 'container_id', 'image_id', 'status', 'live_enabled'])
def test_daily_backend_saves_only_a_report_bound_to_the_inspected_worker(tmp_path, monkeypatch, damage):
    from test_paper_daily import daily
    item = {'run_id': 'daily-20261028', 'container_id': 'a' * 64, 'image_id': 'sha256:' + 'b' * 64,
            'status': 'CURRENT_SESSION_REPORT', 'live_enabled': False}
    original = dict(item)
    if damage: item[damage] = True if damage == 'live_enabled' else 'changed'
    def run(args, **kwargs):
        assert args[args.index('--expected-container')+1] == original['container_id']
        assert args[args.index('--expected-image')+1] == original['image_id']
        return SimpleNamespace(stdout=json.dumps(item), returncode=0)
    monkeypatch.setattr(daily.subprocess, 'run', run)
    backend = daily.Backend({'image_id': original['image_id']}, tmp_path)
    def read():return backend.report(original['run_id'], expected_container=original['container_id'],
                                     expected_image=original['image_id'])
    target = tmp_path / (original['run_id'] + '-report.json')
    if damage:
        with pytest.raises(ValueError, match='DAILY_REPORT_IDENTITY_OR_EVIDENCE_CHANGED'):read()
        assert not target.exists()
    else:
        assert read() == original and json.loads(target.read_text()) == original


@pytest.mark.parametrize('field', ['source_journal', 'destination'])
def test_host_report_rejects_changed_binding_before_run(host_publication, monkeypatch, field):
    folder, item, _ = host_publication
    path = folder / 'binding.json'
    path.write_text(json.dumps(json.loads(path.read_text()) | {field: '/foreign'}))
    monkeypatch.setattr(reports.subprocess, 'run', forbidden)
    with pytest.raises(ValueError, match='LIVE_REPORT_BINDING_CHANGED'):
        reports.host_live_report(item, BASE.isoformat())


def test_stopped_projection_uses_verified_accounting_without_current_session(initialized):
    from test_dashboard_snapshot import publisher

    published, _ = initialized
    folder = published / 'dashboard'
    with closing(sqlite3.connect(published / 'owner/options.db')) as db:
        db.execute("UPDATE execution_option_runtime SET status='FAILED'")
        db.execute("UPDATE execution_control SET halted=1,halt_reason='OPTION_RUNTIME_FAILED'")
        db.commit()
    with closing(publisher(published / 'owner', folder, at=BASE)) as writer:
        receipt = writer.publish()
    binding = json.loads((folder / 'binding.json').read_text())
    kwargs = {'expected_source': str(published / 'owner/options.db'), 'expected_destination': str(folder)}
    result = reports.stopped_projection(folder, binding, receipt['published_at'], **kwargs)
    assert result == {'status': 'STOPPED_PROJECTION_VERIFIED', 'accounting': 'VERIFIED', 'fills': 0,
                      'binding_sha256': receipt['binding_sha256'], 'checkpoint': receipt['checkpoint'],
                      'provider_calls': False, 'live_enabled': False}
    with pytest.raises(ValueError, match='CURRENT_SESSION_REQUIRED'):
        live(published)
    with pytest.raises(ValueError, match='MATCHING_STOPPED_PUBLICATION_REQUIRED'):
        reports.stopped_projection(folder, binding, '2000-01-01T00:00:00+00:00', **kwargs)
    with closing(sqlite3.connect(folder / 'options.db')) as db:
        db.execute("UPDATE execution_option_runtime SET status='STOPPED'")
        db.commit()
    with pytest.raises(ValueError, match='ACCOUNTING_UNAVAILABLE'):
        reports.stopped_projection(folder, binding, receipt['published_at'], **kwargs)


@pytest.mark.parametrize('change', [None, 'status', 'binding_sha256', 'checkpoint', 'fills', 'accounting'])
def test_stopped_reporter_must_match_migrated_snapshot(host_publication, monkeypatch, change):
    folder, item, _ = host_publication
    snapshot = {'binding_sha256': 'f' * 64, 'checkpoint': {'owner_revision': 42}, 'fills': 8,
                'published_at': BASE.isoformat()}
    value = dict(snapshot, status='STOPPED_PROJECTION_VERIFIED', accounting='VERIFIED',
                 provider_calls=False, live_enabled=False)
    if change:
        value[change] = 'different'

    def run(args, **kwargs):
        assert 'm.stopped_projection(' in args[args.index('-c') + 1]
        assert args[args.index('--network') + 1] == 'none'
        assert args[args.index('--user') + 1] == '10001:10001'
        mounts = [args[i+1] for i,v in enumerate(args) if v == '--mount']
        assert len(mounts) == 2 and all(m.endswith(',readonly') for m in mounts)
        assert mounts[0] == f'type=bind,src={folder},dst={item["cmd"][-1]},readonly'
        return SimpleNamespace(stdout=json.dumps(value), returncode=0)

    monkeypatch.setattr(reports.subprocess, 'run', run)
    if change:
        with pytest.raises(ValueError):
            reports.verify_stopped_display(item['image'], item['cmd'][-1], snapshot)
    else:
        assert reports.verify_stopped_display(item['image'], item['cmd'][-1], snapshot) == 'STOPPED_PROJECTION_VERIFIED'
