import fcntl
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

spec = importlib.util.spec_from_file_location('review', Path(__file__).parents[1]/'scripts/paper-reader-review.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


@pytest.mark.parametrize('code', [0, 137])
def test_isolated_display_only(monkeypatch, code):
    docker = Mock(return_value=subprocess.CompletedProcess([], code, '{"phase":"READY","private":"hidden"}', 'hidden'))
    monkeypatch.setattr(m.reader, 'docker', docker)
    result = m.probe({})
    args = docker.call_args.args
    assert args.count('--mount') == 1 and 'none' in args and '--pull=never' in args
    assert args[-1] == '/exports/connected-price-options-v1'
    assert f'type=bind,src={m.reader.SNAPSHOT},dst={args[-1]},readonly' in args
    assert '256m' in args and '0.5' in args and m.image in args
    assert m.reader.SECRET not in str(args) and str(m.stage.OWNER) not in str(args)
    assert result['exit'] == code and 'hidden' not in str(result)
    assert ('phase' in result) == (code == 0)


def test_child_suppresses_bad_binding():
    result = subprocess.run([sys.executable, '-IB', '-W', 'error', '-c', m.CHILD, 'hidden'],
                            check=True, capture_output=True, text=True, timeout=55)
    assert json.loads(result.stdout)['phase'] == 'BINDING'
    assert 'hidden' not in result.stdout


def test_both_backups_and_owner(tmp_path, monkeypatch):
    from test_dashboard_snapshot import owner
    source, _ = owner(tmp_path)
    upgrade = m.stage.load(m.ROOT, 'paper-account-upgrade')
    probe = upgrade.rehearsal()
    expected = probe.rehearse(source, tmp_path/'rehearsal', storage_profile=probe.ROW_STORAGE)
    extra = tmp_path/'extra'
    copy = m.stage.cold_copy(upgrade, source, extra, expected['source_identity'])
    plan = {'source':expected['source_identity'], 'backup':str(extra), 'copy':copy}
    directory = tmp_path/'account-upgrade/upgrade'
    directory.parent.mkdir()
    upgrade.upgrade(source, directory, expected)
    monkeypatch.setattr(m, 'folder', tmp_path)
    monkeypatch.setattr(m.stage, 'OWNER', source)
    monkeypatch.setattr(m.daily, 'private', Mock())
    m.verify_account(plan)
    for root in (extra, directory/'backup', source):
        path = root/'runtime.json'
        mode = path.stat().st_mode
        path.chmod(0o644)
        with pytest.raises(ValueError):
            m.verify_account(plan)
        path.chmod(mode)


@pytest.fixture
def handoff(tmp_path, monkeypatch):
    """Real controller, switch, locks and receipts, simulated Docker and systemd."""
    import test_connected_dashboard_host as fixtures

    h, stage, d = m.reader, m.stage, m.daily
    expected = stage.r3.read(m.ROOT / 'docs/PAPER_INTRADAY_HOST_20261228.json')
    helper = expected['gate']['helper_release']
    release = expected['gate']['release']
    settings = {'stock_policy': {'family_priority': ['DEGEN', 'SWING']},
                'limits': {'mode': 'PAPER'}, 'setup': {'symbols': ['SPY', 'QQQ']},
                'swing_policy': {'private': 'suppressed'}}
    binding = fixtures.BINDING | {'destination': h.destination()}
    for name, value in [('BINDING', binding), ('IMAGE', m.image), ('RELEASE', release)]:
        monkeypatch.setattr(fixtures, name, value)
    fake = fixtures.Docker(h)
    old = fixtures.legacy_reader(h, fake)
    old['State'].update(Status='running', ExitCode=0, FinishedAt='prior')
    snapshot = {'status': 'PUBLISHED', 'held_plays': 0, 'source_modified': False,
                'live_enabled': False, 'binding_sha256': h.digest(binding),
                'population_id': binding['population_id'], 'fills': 0,
                'published_at': 'mock-time', 'checkpoint': {'owner_revision': 2}}

    def docker(*args, **kwargs):
        if args[0] == 'ps':
            return subprocess.CompletedProcess(args, 0, '', '')
        if args[:2] == ('image', 'inspect'):
            assert args[2] == m.image
            image = {'Id': m.image, 'Config': {'Env': ['TRADER_RELEASE_SHA=' + release],
                     'User': '10001:10001', 'WorkingDir': '/opt/trade-bot',
                     'Labels': {'trade-bot.runtime-artifact': 'paper-runtime-v1',
                                'org.opencontainers.image.revision': release},
                     'Cmd': ['python', '-m', 'app.robinhood.cli', 'shadow-service']}}
            return subprocess.CompletedProcess(args, 0, json.dumps([image]), '')
        return fake(*args, **kwargs)

    monkeypatch.setattr(h, 'docker', docker)
    monkeypatch.setattr(h, 'binding', lambda: binding)
    monkeypatch.setattr(h, 'handle_interrupts', Mock())
    monkeypatch.setattr(stage, 'HOME', tmp_path)
    monkeypatch.setattr(stage, 'OWNER', tmp_path / 'owner')
    monkeypatch.setattr(stage, 'LOCK', tmp_path / 'release.lock')
    monkeypatch.setattr(h, 'LOCK', tmp_path / 'dashboard.lock')
    monkeypatch.setattr(d.host, 'LOCK', tmp_path / 'session.lock')
    monkeypatch.setattr(d.host, 'STATE', tmp_path)
    monkeypatch.setattr(m, 'folder', tmp_path / 'release')
    monkeypatch.setattr(d, 'HOME', tmp_path / 'daily')
    monkeypatch.setattr(d, 'UNIT_HOME', tmp_path / 'units')
    monkeypatch.setattr(stage.r3, 'CHECKOUT', m.ROOT)
    monkeypatch.setattr(stage.r3, 'require_volume', Mock())
    monkeypatch.setattr(stage.admin, 'source_identity', Mock(return_value=helper))
    monkeypatch.setattr(stage.host, 'command', Mock(return_value='inactive'))
    if os.geteuid():
        root = SimpleNamespace(**vars(os))
        root.geteuid = lambda: 0
        root.fstat = lambda fd: SimpleNamespace(st_mode=os.fstat(fd).st_mode, st_uid=0)
        monkeypatch.setattr(m, 'os', root)
        monkeypatch.setattr(h, 'os', root)
        monkeypatch.setattr(d, 'private', Mock())
        monkeypatch.setattr(stage, 'private', Mock())
    for path in (stage.OWNER, m.folder, d.HOME, d.UNIT_HOME, tmp_path / 'config', tmp_path / 'request'):
        path.mkdir(mode=0o700)
    for path in (d.host.LOCK, d.HOME / 'controller.lock', stage.OWNER / 'options.db.runtime.lock'):
        path.touch(mode=0o600)
    for name, body in d.units(m.ROOT).items():
        (d.UNIT_HOME / name).write_text(body)
    inputs = {}
    for name in ('runtime.json', 'policy.json', 'schemas.json', 'manifest.json'):
        path = tmp_path / 'config' / name
        d.save(path, {})
        inputs[name] = stage.admin.recovery.sha(path)
    d.save(stage.OWNER / 'runtime.json', settings)
    plan = {'admin': expected['admin'], 'offline': stage.host.digest(stage.r3.PIN),
            'installation': {'reader': old['Id'], 'inputs': inputs}}
    d.save(tmp_path / 'ready.json', plan)
    d.save(tmp_path / 'request/approved.json', {'report': expected['gate'], 'plan': stage.host.digest(plan)})
    d.save(tmp_path / 'request/result.json', expected['installation'])
    pair = {'release': release, 'helper_release': helper}
    d.save(d.HOME / 'activation.json', pair | {'reason': 'RELEASE_ACCOUNT_MIGRATION',
                                              'evidence_directory': str(m.folder)})
    d.save(d.HOME / 'paused.json', {'paused': True})
    d.save(d.HOME / 'state.json', {'attention': 'SESSION_STOPPED_REVIEW_REQUIRED'})
    gate = expected['gate']['evidence_directory']
    checker = stage.load(m.ROOT, 'paper-image-check')
    d.save(d.HOME / 'config.json', pair | {'image_id': m.image, 'release_evidence': gate,
                                            'helper_binding': checker.helper_binding(m.ROOT, helper)})
    d.save(m.folder / 'release.json', expected['installation'] | pair | {
        'operation': 'deploy', 'activation_error_class': 'ReleaseStageFailed', 'timer_restored': False,
        'account_reset': False, 'activation_paused': True, 'migration_attempted': True,
        'qualified_artifact': {'image_id': m.image, 'release_gate_evidence': gate},
        'stages': [{'step': 'migrated-snapshot', 'result': snapshot}]})

    def verify(received):
        assert received == plan
        for lock in (stage.LOCK, h.LOCK, d.host.LOCK, d.HOME / 'controller.lock', stage.OWNER / 'options.db.runtime.lock'):
            with lock.open('rb') as fd, pytest.raises(BlockingIOError):
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    monkeypatch.setattr(m, 'verify_account', verify)
    return fake


def test_reader_only_recovery_one_switch_preserves_evidence_and_holds(handoff, tmp_path):
    from test_connected_dashboard_host import mutations

    before = {p: p.read_bytes() for p in tmp_path.rglob('*.json')}
    out = {}
    m.run(out, replace=True)
    assert out['status'] == 'DASHBOARD_READER_UPDATED' and out['activation_hold']
    assert not out['live_enabled'] and not out['scheduler_resumed']
    assert out['enrollment']['families'] == ['DEGEN', 'SWING'] and out['enrollment']['swing_options']
    assert 'suppressed' not in json.dumps(out)
    assert before == {p: p.read_bytes() for p in before}
    assert m.daily.read(tmp_path / 'reader-repair/result.json')['reader'] == 'new-id'
    assert all(c.args[0][:2] == ['systemctl', 'show'] for c in m.stage.host.command.call_args_list)
    changes = mutations(handoff)
    assert [c[0] for c in changes] == ['rename', 'stop', 'run']
    second = {}
    m.run(second, replace=True)
    assert second['status'] == 'ALREADY_CLAIMED' and mutations(handoff) == changes


@pytest.mark.parametrize('damage', ['review', 'hold', 'timer', 'unit', 'input', 'approval', 'snapshot', 'busy'])
def test_recovery_stops_before_reader_switch(handoff, tmp_path, damage):
    from test_connected_dashboard_host import mutations

    d = m.daily
    if damage == 'review':
        d.save(d.HOME / 'state.json', {'attention': None})
    elif damage == 'hold':
        d.save(d.HOME / 'activation.json', {'evidence_directory': 'other'})
    elif damage == 'timer':
        m.stage.host.command.return_value = 'active'
    elif damage == 'unit':
        (d.UNIT_HOME / (d.UNIT + '.service')).write_text('changed')
    elif damage == 'input':
        d.save(tmp_path / 'config/manifest.json', {'new': True})
    elif damage == 'approval':
        d.save(tmp_path / 'request/approved.json', {'plan': 'changed'})
    elif damage == 'snapshot':
        path = m.folder / 'release.json'
        record = d.read(path)
        record['stages'][-1]['result']['fills'] = 1
        d.save(path, record)
    elif damage == 'busy':
        with (d.HOME / 'controller.lock').open('rb') as fd:
            fcntl.flock(fd, fcntl.LOCK_EX)
            with pytest.raises(BlockingIOError):
                m.run({}, replace=True)
        assert not handoff.calls
        return
    with pytest.raises(ValueError):
        m.run({}, replace=True)
    assert not mutations(handoff)


def test_lost_preflight_keeps_original_and_consumes_only_the_reader_claim(handoff, tmp_path, monkeypatch):
    from test_connected_dashboard_host import mutations

    monkeypatch.setattr(m.reader, 'preflight', Mock(side_effect=subprocess.TimeoutExpired(['hidden'], 25)))
    with pytest.raises(ValueError, match='READER_PREFLIGHT_TIMEOUT'):
        m.run({}, replace=True)
    assert not mutations(handoff)
    assert (tmp_path / 'reader-repair/claim.json').is_file()
    assert not (tmp_path / 'reader-repair/result.json').exists()
    result = {}
    m.run(result, replace=True)
    assert result['status'] == 'ALREADY_CLAIMED' and m.reader.preflight.call_count == 1
