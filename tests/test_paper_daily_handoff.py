"""No authority from a historical gate, a staged image alone or an interrupted install."""
import importlib.util
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from test_paper_reader_review import handoff as handoff  # noqa: PLC0414
from test_paper_reader_review import repaired as repaired  # noqa: PLC0414
from test_paper_release_gate import graph as graph  # noqa: PLC0414

ROOT = Path(__file__).parents[1]


def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / (name + '.py'))
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def test_repair_path_cannot_bind_changed_helper_or_reuse_expired_diagnostic(tmp_path, monkeypatch):
    d = module('paper-daily')
    monkeypatch.setattr(d, 'HOME', tmp_path)
    monkeypatch.setattr(d, 'UNIT_HOME', tmp_path)
    monkeypatch.setattr(d, 'private', Mock())
    monkeypatch.setattr(d.host, 'no_active_session', Mock())
    old = {'release': '1'*40, 'helper_release': '2'*40, 'image_id': 'sha256:' + '3'*64}
    d.save(tmp_path/'config.json', old)
    d.save(tmp_path/'paused.json', {'paused': True})
    d.save(tmp_path/'activation.json', {'reason': 'RELEASE_ACCOUNT_MIGRATION'})
    monkeypatch.setattr(d.host.h, 'command', lambda args: SimpleNamespace(
        stdout='4'*40 if args[1] == 'rev-parse' else ''))
    with pytest.raises(ValueError, match='PAPER_RELEASE_GATES_REQUIRED'):
        d.install(start_timer=False)

    def expired(*args, **kwargs):
        assert kwargs['require_current_provider'] is True
        raise ValueError('CURRENT_SESSION_PROVIDER_DIAGNOSTIC_REQUIRED')

    monkeypatch.setattr(d, 'module', lambda *args: SimpleNamespace(verify=expired))
    with pytest.raises(ValueError, match='CURRENT_SESSION_PROVIDER_DIAGNOSTIC_REQUIRED'):
        d.install(start_timer=False, runtime_release=old['release'], image_id=old['image_id'],
                  image_evidence=tmp_path, release_evidence=tmp_path)
    assert d.read(tmp_path/'config.json') == old and d.activation_pending(tmp_path)


@pytest.fixture
def job(tmp_path, monkeypatch):
    h = module('paper-daily-handoff')
    monkeypatch.setattr(h.stage, 'HOME', tmp_path)
    monkeypatch.setattr(h, 'JOB', tmp_path/'handoff')
    monkeypatch.setattr(h, 'REVIEW', tmp_path/'daily-review')
    monkeypatch.setattr(h, 'SOURCE', tmp_path/'daily-source')
    h.SOURCE.mkdir()
    h.REVIEW.mkdir()
    if os.geteuid():
        monkeypatch.setattr(h.daily, 'private', Mock())
    monkeypatch.setattr(h.stage.r3, 'require_volume', Mock())
    monkeypatch.setattr(h.stage, 'capacity', Mock())
    monkeypatch.setattr(h, 'access', Mock())
    monkeypatch.setattr(h, 'sources', Mock(return_value='9'*40))
    monkeypatch.setattr(h.m, 'held', Mock())
    h.daily.save(h.REVIEW/'result.json', {'summary': h.EXPECTED})
    return h


@pytest.mark.parametrize('clock, session, before', [
    ('2026-12-28T20:23:00+00:00', '2026-12-28', False),
    ('2026-12-28T20:23:30+00:00', '2026-12-29', True),
    ('2026-12-24T17:25:00+00:00', '2026-12-28', True),
    ('2026-12-26T13:00:00+00:00', '2026-12-28', True),
])
def test_calendar_selects_one_session_on_early_close_holiday_or_cutoff(job, monkeypatch, clock, session, before):
    h = job
    now = datetime.fromisoformat(clock)
    monkeypatch.setattr(h.daily, 'stamp', lambda: now)
    monkeypatch.setattr(h.stage.host, 'command', lambda args: 'active')
    def calendar(*args, **kwargs):
        assert '--network' in args and 'none' in args and '--mount' not in args and args[-8] == h.m.image
        code = args[-2].replace('datetime.now(UTC)', 'datetime.fromisoformat(' + repr(clock) + ')')
        return subprocess.run([sys.executable, '-B', '-W', 'error', '-c', code, args[-1]],
                              capture_output=True, text=True, check=True, timeout=45)
    monkeypatch.setattr(h.reader, 'docker', calendar)
    run = Mock()
    def systemd(cmd, **kwargs):
        assert cmd[0] == 'systemd-run' and cmd[-1] == 'worker'
        assert '--property=Restart=no' in cmd and ('--wait' in cmd) != before
        plan = h.daily.read(h.JOB/'reservation.json')
        assert plan['session'] == session and plan['helper'] == h.TARGET
        if before:
            assert '--on-calendar=' + session + ' 10:05:00 America/New_York' in cmd
        else:
            assert datetime.fromisoformat(plan['deadline']).hour == 20
            h.daily.save(h.JOB/'result.json', {'status': 'COMPLETE'})
        run()
    monkeypatch.setattr(h, 'subprocess', SimpleNamespace(run=systemd))
    result = h.request()
    assert result['status'] == ('SCHEDULED' if before else 'COMPLETE')
    assert h.request() == result
    run.assert_called_once()


def test_lost_dispatch_and_duplicate_worker_cannot_rearm(job, monkeypatch):
    h = job
    now = datetime(2026, 12, 28, 17, tzinfo=UTC)
    monkeypatch.setattr(h.daily, 'stamp', lambda: now)
    h.window = lambda lead=0: ('2026-12-28', now.replace(hour=15), now.replace(hour=20))
    h.stage.host.command = lambda args: 'inactive'
    run = Mock(side_effect=subprocess.TimeoutExpired('dispatch', 10))
    monkeypatch.setattr(h, 'subprocess', SimpleNamespace(run=run))
    with pytest.raises(subprocess.TimeoutExpired):
        h.request()
    assert h.request()['status'] == 'HANDOFF_UNCONFIRMED'
    run.assert_called_once()
    h.daily.stamp = lambda: now.replace(minute=5)
    first = h.worker()
    assert first['status'] == 'REVIEW_REQUIRED' and first['reason'] == 'RESERVATION_MISMATCH'
    with pytest.raises(FileExistsError):
        h.worker()
    assert h.request() == first


def test_git_switch_is_detached_and_only_exposes_the_reporter(job, tmp_path, monkeypatch):
    h = job
    checkout = tmp_path / 'installed'
    checkout.mkdir()
    monkeypatch.setattr(h, 'CHECKOUT', checkout)
    release = module('paper-release')
    def git(*args):
        return release.git(checkout, *args)
    git('init', '--initial-branch=working')
    git('config', 'user.name', 'Test')
    git('config', 'user.email', 'test@localhost')
    script = checkout / 'scripts/paper-session-report.py'
    script.parent.mkdir()
    script.write_text('old')
    git('add', '.')
    git('commit', '-qm', 'old')
    original = git('rev-parse', 'HEAD')
    script.write_text('checked')
    (script.parent / 'private.py').write_text('private')
    git('add', '.')
    git('commit', '-qm', 'checked')
    h.TARGET = git('rev-parse', 'HEAD')
    git('switch', '--detach', original)
    git('branch', '-f', 'working', original)
    git('switch', 'working')
    (h.SOURCE / 'scripts').mkdir()
    (h.SOURCE / 'scripts' / script.name).write_text('checked')
    prior = os.umask(0o077)
    try:
        h.switch(release)
    finally:
        os.umask(prior)
    assert git('rev-parse', 'working') == original and git('branch', '--show-current') == ''
    assert h.stage.admin.source_identity(checkout) == h.TARGET
    assert script.stat().st_mode & 0o777 == 0o644
    assert (script.parent / 'private.py').stat().st_mode & 0o777 == 0o600


@pytest.mark.parametrize('fault', [None, 'receipt', 'hold', 'migration', 'expiry', 'installer', 'worker'])
def test_repaired_owner_through_paused_install(repaired, tmp_path, monkeypatch, fault):
    """Real repair, claims, locks, daily installer and postchecks with simulated service and gate evidence."""
    from test_paper_reader_review import m

    h = module('paper-daily-handoff')
    h.m, h.reader, h.daily, h.stage = m, m.reader, m.daily, m.stage
    d, stage = h.daily, h.stage
    h.CHECKOUT = h.SOURCE = m.ROOT
    h.REVIEW, h.JOB = tmp_path/'daily-review', tmp_path/'handoff'
    h.REVIEW.mkdir(mode=0o700)
    h.JOB.mkdir(mode=0o700)
    monkeypatch.chdir(m.ROOT)
    for key in (h.reader.artifact.PIN_ENV, h.reader.artifact.RUNTIME_ENV):
        monkeypatch.setenv(key, 'untrusted-parent-value')
    stage.host.command.side_effect = lambda argv: 'enabled' if argv[1] == 'is-enabled' else 'inactive'
    monkeypatch.setattr(stage, 'capacity', Mock())
    h.access = Mock()
    h.sources = lambda: 'admin'
    now = datetime(2026, 12, 28, 17, tzinfo=UTC)
    h.window = lambda lead=0: ('2026-12-28', now.replace(hour=15), now.replace(hour=20))
    monkeypatch.setattr(d, 'stamp', lambda: now)
    d.save(h.JOB/'reservation.json', {'admin': 'admin', 'at': now.isoformat(), 'action': 'INSTALL_PAUSED',
           'deadline': now.replace(minute=5).isoformat(), 'session': '2026-12-28', 'helper': h.TARGET})
    plan = d.read(tmp_path/'ready.json')
    original = d.read(d.HOME/'config.json')
    old = dict(original, version='paper-daily-v1', max_feed_recoveries=2, image_evidence='/old')
    d.save(d.HOME/'config.json', old)
    path = m.folder/'account-upgrade/upgrade'
    path.mkdir(parents=True)
    d.save(path/'result.json', {'source_identity_after': {'new': 1}})
    release = d.read(m.folder/'release.json')
    owner = dict(release['retained_timeout_review'], runtime_status='FAILED',
                 halt_reason='OPTION_RUNTIME_FAILED', entry_halted=True)
    release['retained_timeout_review'] = owner
    d.save(m.folder/'release.json', release)
    claim_path = tmp_path/'reader-repair/claim.json'
    claim = dict(d.read(claim_path), release_sha256=h.reader.digest(release))
    d.save(claim_path, claim)
    d.save(h.REVIEW/'claim.json', {'helper': h.TARGET, 'repair': claim, 'config': stage.host.digest(old)})
    info = {'status': 'DAILY_INFO', 'target_session': '2026-12-28', 'receipt': None,
            'start_blockers': ['OWNER_HALT_REQUIRES_REVIEW', 'OWNER_NOT_NORMALLY_STOPPED'],
            'failed_snapshot_read': True, 'owner_state': owner, 'automatic_catalog_blockers': [],
            'state_modified': False, 'provider_calls': False, 'live_enabled': False,
            'prepare_at': None, 'start_at': None, 'close_at': None}
    monkeypatch.setattr(d.host, 'run', lambda *args: info)
    image = {'source_qualification': plan['series'], 'release': old['release'], 'image_id': m.image,
             'helper_binding': {'checked': True}, 'helper_release': h.TARGET}
    image_path = tmp_path/'image'
    image_path.mkdir()
    d.save(h.REVIEW/'result.json', {'summary': h.EXPECTED, 'image_evidence': str(image_path),
           'image_receipt_sha256': 'wrong' if fault == 'receipt' else stage.host.digest(image)})
    audit = {'result': {'migrations': {k: {'status': 'ALREADY_MIGRATED'}
             for k in ('telemetry', 'packets', 'row_checkpoint')}}}
    if fault == 'migration':
        audit['result']['migrations']['packets']['status'] = 'MIGRATED'
    evidence = tmp_path/'gate'
    evidence.mkdir()
    gate = module('paper-release-gate')
    gate.LOCK = tmp_path/'gate.lock'
    gate.offline_capacity = Mock()
    gate.host.save(tmp_path/'check.json', audit)
    checker = SimpleNamespace(verify=Mock(return_value=image))
    proof = dict(stage.r3.PIN['offline_receipts'], **image, migration_source_identity={'new': 1},
                 target_session=info['target_session'], series_evidence=plan['series'],
                 paused_installation_only=True, image_evidence=str(image_path), migration_evidence=str(tmp_path))
    proof.update(image_receipt_sha256=stage.host.digest(image), migration_receipt_sha256=stage.host.digest(audit))
    checks = []
    def start(root, session, **kwargs):
        assert root == m.ROOT and session == info['target_session']
        ref = gate.read(kwargs['reuse']/'gate.json')
        assert ref['status'] == 'IMAGE_ONLY' and ref['image_evidence'] == str(image_path)
        assert not set(ref) & {'provider_evidence', 'migration_evidence', 'bundle'}
        assert ref['duration_evidence'] == str(kwargs['duration'])
        if fault == 'hold':
            d.save(d.HOME/'paused.json', {'other': True})
        gate.host.save(evidence/'gate.json', {'status': gate.PASSED, 'unit': 'fixture.service'})
        return {'status': 'STARTED', 'evidence_directory': str(evidence)}
    gate.start = Mock(side_effect=start)
    def verify(path, *, helper_root, require_current_provider):
        assert Path(path) == evidence and helper_root == m.ROOT and require_current_provider
        with m.existing_lock(stage.OWNER/'options.db.runtime.lock'):
            checks.append(True)
            if fault == 'expiry':
                raise ValueError('CURRENT_SESSION_PROVIDER_DIAGNOSTIC_REQUIRED')
            return proof
    gate.verify = verify
    reporter = SimpleNamespace(verify_stopped_display=Mock(return_value='STOPPED_PROJECTION_VERIFIED'))
    calls = []
    def systemctl(cmd, **kwargs):
        calls.append(cmd)
        if fault == 'installer':
            raise subprocess.TimeoutExpired('private context', 30)
    monkeypatch.setattr(d, 'subprocess', SimpleNamespace(run=systemctl))
    monkeypatch.setattr(d, 'module', lambda name, filename: gate if 'gate' in name else checker)
    monkeypatch.setattr(d.Backend, 'info', lambda self: info)
    monkeypatch.setattr(d.Backend, '__init__', lambda self, cfg: vars(self).update(config=cfg, home=d.HOME))
    monkeypatch.setattr(h.reader, 'command', lambda argv: SimpleNamespace(
        stdout=h.TARGET if argv[1] == 'rev-parse' else ''))
    def bind(root, script, argv, expected):
        assert root == h.CHECKOUT and script == 'paper-daily.py' and argv[:2] == ['install', '--keep-timer-stopped']
        with m.existing_lock(d.host.LOCK), m.existing_lock(d.HOME/'controller.lock'):
            result = d.install(start_timer=False, runtime_release=argv[3], image_id=argv[5],
                               image_evidence=Path(argv[7]), release_evidence=Path(argv[9]))
        if fault == 'worker':
            repaired.items[h.reader.WORKERS[0]]['RestartCount'] += 1
        return result
    modules = {'paper-image-check': checker, 'paper-release-gate': gate, 'paper-session-report': reporter,
               'paper-release': SimpleNamespace(structured=bind)}
    h.load = lambda root, name: modules[name] if name in modules else module(name)
    h.switch = Mock(side_effect=lambda release: setattr(stage.admin.source_identity, 'return_value', h.TARGET))
    holds = h.holds()
    result = h.worker()
    assert h.request() == result and 'private context' not in str(result)
    assert gate.start.call_count == int(fault != 'receipt')
    if fault in ('hold', 'expiry', 'migration', 'receipt'):
        assert result['step'] == {'hold': 'VERIFY', 'receipt': 'QUALIFY'}.get(fault, 'VERIFY')
        assert result['status'] == 'REVIEW_REQUIRED' and d.read(d.HOME/'config.json') == old
        assert not calls and not h.switch.called
        return
    h.switch.assert_called_once()
    assert h.holds() == holds and len(checks) == 2
    if fault in ('installer', 'worker'):
        assert result['status'] == 'REVIEW_REQUIRED'
        assert result['step'] == ('INSTALL' if fault == 'installer' else 'RECHECK')
        assert d.read(h.JOB/'previous-installation.json')['config'] == old
        return
    assert result['status'] == 'DAILY_HELPER_INSTALLED_PAUSED' and not result['scheduler_resumed']
    assert not result['live_enabled'] and not result['trading_ready'] and result['activation_hold']
    assert calls == [['systemctl', 'daemon-reload'], ['systemctl', 'enable', d.UNIT+'.timer']]
    assert d.read(d.HOME/'config.json')['helper_release'] == h.TARGET
    reporter.verify_stopped_display.assert_called_once()


def test_standard_gate_accepts_only_image_reference_and_repeats_copy_then_provider(job, graph, monkeypatch):
    from test_paper_release_gate import m as gate

    h, g = job, graph
    h.JOB.mkdir(mode=0o700)
    h.SOURCE, h.TARGET = g.paths['helper'], g.image['helper_release']
    h.m.image = g.image['image_id']
    h.stage.RUNTIME = g.paths['runtime']
    h.stage.r3.R3 = g.duration
    h.stage.host.artifact.inputs = lambda root: g.record['helper_inputs_sha256']
    h.load = lambda root, name: SimpleNamespace(verify=Mock(return_value=g.image))
    before = {'config': g.artifact, 'plan': {'series': g.duration['series_evidence']},
              'review': {'image_evidence': str(g.paths['image']), 'image_receipt_sha256': gate.host.digest(g.image)}}
    ref = h.reuse_image(gate, before)
    monkeypatch.setattr(gate, 'os', SimpleNamespace(**(vars(os) | {'geteuid': lambda: 0})))
    monkeypatch.setattr(gate, 'LOCK', h.JOB/'gate.lock')
    monkeypatch.setattr(gate.host, 'EVIDENCE', h.JOB)
    monkeypatch.setattr(gate.host, 'command', Mock())
    monkeypatch.setattr(gate.host, 'idle', Mock())
    monkeypatch.setattr(gate.host, 'status', lambda *args: {'worker': {'Running': False, 'Status': 'exited'}})
    monkeypatch.setattr(gate.host.resources, 'require_capacity', Mock())
    monkeypatch.setattr(gate.recovery, 'pinned_runtime', lambda *args: g.artifact)
    launch = gate.start(g.paths['helper'], g.provider['target_session'], duration=g.paths['duration'],
                        runtime_checkout=g.paths['runtime'], image_id=h.m.image, reuse=ref)
    output = Path(launch['evidence_directory'])
    monkeypatch.setattr(gate, 'ROOT', output/'source')
    steps = []
    def migration(*args, **kw):
        assert kw == {'read_auth': False, 'storage_profile': 'row-checkpoint-v1'}
        steps.append('copy')
        return {'evidence_directory': str(g.paths['migration'])}
    def provider(*args):
        steps.append('provider')
        return g.provider | {'evidence_directory': str(g.paths['provider'])}
    monkeypatch.setattr(gate, 'run_provider', provider)
    g.modules['paper-migration-check'].start = migration
    result = gate.worker(output)
    assert result['status'] == gate.PASSED and steps == ['copy', 'provider']
    assert result['bundle']['image_receipt_sha256'] == before['review']['image_receipt_sha256']
    assert ('provider', True) in g.calls and 'image' in g.calls
