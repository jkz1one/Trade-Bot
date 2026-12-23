"""Exercise the copy boundary without Docker, systemd or a real host device."""

import json
import stat
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from test_paper_provider_check import load

m = load('paper-volume-stage')


@pytest.fixture
def server(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    src, vol = tmp_path / 'evidence', tmp_path / 'volume'
    (src / m.CANDIDATE).mkdir(parents=True)
    (src / m.CANDIDATE / 'candidate.json').write_bytes(b'original')
    vol.mkdir()
    monkeypatch.setattr(m.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(m.schema, 'CHECKOUT', tmp_path)
    monkeypatch.setattr(m.schema, 'private', Mock())
    monkeypatch.setattr(m.schema.provider.connected, 'private', Mock())
    monkeypatch.setattr(m.schema.provider, 'LOCK', tmp_path / 'provider.lock')
    monkeypatch.setattr(m.host, 'LOCK', tmp_path / 'offline.lock')
    monkeypatch.setattr(m.host, 'EVIDENCE', src)
    monkeypatch.setattr(m, 'VOLUME', vol)
    state = SimpleNamespace(src=src, vol=vol, busy=False, held=True, checks=[], units='',
                            fits=True, diff=False, failed=False, dev=12345, mounted=True)
    monkeypatch.setattr(m, 'DEVICE', Mock())
    m.DEVICE.stat.side_effect = lambda: SimpleNamespace(st_mode=stat.S_IFBLK, st_rdev=state.dev)
    real_stat, real_mount = Path.stat, Path.is_mount

    def fake_stat(path, **options):
        if path == src and not options:
            return SimpleNamespace(st_dev=real_stat(Path('/')).st_dev)
        if path == vol:
            return SimpleNamespace(st_dev=12345, st_uid=0, st_mode=stat.S_IFDIR | 0o755,
                                   st_ino=real_stat(path).st_ino)
        return real_stat(path, **options)

    monkeypatch.setattr(Path, 'stat', fake_stat)
    monkeypatch.setattr(Path, 'is_mount', lambda p: state.mounted if p == vol else real_mount(p))
    real_same = Path.samefile
    monkeypatch.setattr(Path, 'samefile', lambda p, q: Path.cwd() == vol if p == vol else real_same(p, q))

    def command(args):
        if args[0] == 'docker':
            return 'busy' if state.busy else ''
        if args[-1] == 'status':
            return json.dumps({'paused': state.held})
        if args[0] == 'du':
            return '1234 evidence'
        if args[0] == 'findmnt':
            return 'ext4 /'
        if args[0] == 'sync':
            return ''
        assert args[0] == 'systemctl'
        return {'list-units': state.units, 'is-active': 'active',
                'show': '/etc/systemd/system/' + m.UNIT}[args[1]]

    def forecast(root, stage):
        assert root in (vol, vol / m.COPY) and stage == 'reporting'
        return {'available_bytes': 50 << 30, 'status': 'SCENARIO_FITS',
                'projected_available_bytes': (44 << 30) if state.fits else (2 << 30) + 1233,
                'reserve_bytes': 2 << 30}

    def rsync(args, **options):
        assert args[0] == '/usr/bin/rsync' and '-aHAXSx' in args and '--numeric-ids' in args
        assert args[-2:] == [str(src) + '/', str(m.COPY) + '/'] and Path.cwd() == vol
        assert options['check'] and options['capture_output'] and options['timeout'] == 2700
        state.checks.append(args)
        if state.failed:
            raise subprocess.CalledProcessError(23, args, stderr=b'private')
        if len(state.checks) == 1:
            assert '--delete' not in args and '--dry-run' not in args
            (m.COPY / 'marker').write_text('staged')
        else:
            assert {'--dry-run', '--checksum', '--itemize-changes', '--delete'} <= set(args)
        return SimpleNamespace(stdout=b'private' if state.diff and len(state.checks) == 2 else b'', stderr=b'')

    monkeypatch.setattr(m.host, 'command', command)
    monkeypatch.setattr(m.schema.provider.candidate, 'pinned_storage', forecast)
    monkeypatch.setattr(m.subprocess, 'run', rsync)
    return state


@pytest.mark.parametrize('case', ['fit', 'duplicate', 'wrong_disk', 'unmounted', 'follow', 'busy',
                                  'unheld', 'scheduled', 'one_short', 'failed', 'diff'])
def test_copy_only(server, case):
    s = server
    s.dev = 67890 if case == 'wrong_disk' else s.dev
    s.mounted = case != 'unmounted'
    s.fits = case != 'one_short'
    s.held = case != 'unheld'
    s.busy = case == 'busy'
    s.diff = case == 'diff'
    s.failed = case == 'failed'
    s.units = 'trade-bot-paper-daily.timer loaded active waiting'
    if case == 'scheduled':
        s.units += '\ntrade-bot-release-gate-test.timer loaded active waiting'
    if case == 'duplicate':
        (s.vol / m.COPY).mkdir()
    if case == 'follow':
        (s.src / m.FOLLOW).mkdir()
    result = m.stage()
    assert result['status'] == ('COPY_VERIFIED' if case == 'fit' else 'BLOCKED'), result
    assert not any(result[k] for k in ('live_enabled', 'daily_paper_resumed', 'switched'))
    assert len(s.checks) == {'fit': 2, 'failed': 1, 'diff': 2}.get(case, 0)
    if case == 'diff':
        assert result['reason'] == 'COPY_DIFFERENCE'
    if case == 'failed':
        assert result['exit_code'] == 23
    if case in ('wrong_disk', 'unmounted'):
        assert result['reason'] == 'WRONG_VOLUME'
    assert 'private' not in json.dumps(result)
    assert (s.src / m.CANDIDATE / 'candidate.json').read_bytes() == b'original'
    if case in ('fit', 'diff'):
        assert (s.vol / m.COPY / 'marker').read_text() == 'staged'


@pytest.mark.parametrize('case', ['fit', 'different', 'busy', 'old', 'unit', 'guard', 'uncertain',
                                  'wrong_bind', 'disabled', 'no_mount', 'changed', 'no_space'])
def test_switch(tmp_path, monkeypatch, case):
    switch = load('paper-volume-switch')
    stage = switch.stage
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(switch.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(switch.shutil, 'which', lambda name: '/usr/bin/chattr')
    monkeypatch.setattr(switch, 'SYSTEM', tmp_path)
    monkeypatch.setattr(switch.schema, 'CHECKOUT', tmp_path)
    monkeypatch.setattr(switch.schema, 'private', Mock())
    monkeypatch.setattr(switch.schema.provider.connected, 'private', Mock())
    monkeypatch.setattr(switch.schema.provider, 'LOCK', tmp_path / 'provider.lock')
    monkeypatch.setattr(switch.host, 'LOCK', tmp_path / 'offline.lock')
    monkeypatch.setattr(stage, 'VOLUME', tmp_path / 'volume')
    monkeypatch.setattr(stage, 'volume', lambda: case != 'no_mount')
    monkeypatch.setattr(stage, 'DEVICE', SimpleNamespace(stat=lambda: SimpleNamespace(st_rdev=tmp_path.stat().st_dev)))
    monkeypatch.setattr(switch.schema.provider.candidate, 'pinned_storage',
                        lambda *_: {'status': 'SHORT' if case == 'no_space' else 'SCENARIO_FITS'})
    src = tmp_path / 'evidence'
    old = tmp_path / 'evidence.root-1223'
    clone = stage.VOLUME / stage.COPY
    src.mkdir()
    clone.mkdir(parents=True)
    for folder in (clone, src):
        (folder / 'data').write_text('original')
    monkeypatch.setattr(switch.host, 'EVIDENCE', src)
    monkeypatch.setattr(switch.host, 'idle', Mock())
    monkeypatch.setattr(stage, 'stopped', Mock(side_effect=ValueError if case == 'busy' else None))
    if case == 'old':
        old.mkdir()
    if case == 'unit':
        (tmp_path / switch.BIND).write_text('existing')

    def compare(verify):
        assert verify is True and src.is_dir() and not old.exists()
        if case == 'different':
            raise ValueError('COPY_DIFFERENCE')
        if case == 'changed':
            clone.rename(tmp_path / 'displaced')
            clone.mkdir()

    monkeypatch.setattr(stage, 'transfer', compare)
    calls = []

    def command(args):
        calls.append(args[1])
        if args[0] == 'chattr':
            if case == 'guard' and args[1] == '+i':
                raise ValueError('guard')
            return ''
        if args[1] == 'show':
            return 'not-found' if args[3] == 'LoadState' else str(tmp_path / switch.BIND)
        if args[1] == 'start':
            assert not any(src.iterdir()) and '+i' in calls
            if case == 'uncertain':
                raise subprocess.TimeoutExpired(args, 30)
            if case != 'wrong_bind':
                # Stand in for a mount with the same device and inode as the clone.
                src.rmdir()
                src.symlink_to(clone)
            monkeypatch.setattr(Path, 'is_mount', lambda path: path == src)
        if args[1] == 'is-enabled':
            return 'disabled' if case == 'disabled' else 'enabled'
        return ''

    monkeypatch.setattr(switch.host, 'command', command)
    advance = Mock(return_value={'status': 'STARTED'})
    monkeypatch.setattr(switch.schema, 'load', lambda name: SimpleNamespace(advance_offline=advance))
    result = switch.switch()
    assert result['status'] == ('STARTED' if case == 'fit' else 'BLOCKED'), result
    assert advance.call_count == int(case == 'fit')
    assert not result['live_enabled'] and not result['daily_paper_resumed']
    if case in ('fit', 'uncertain', 'wrong_bind', 'disabled'):
        assert (old / 'data').read_text() == 'original'
        assert (tmp_path / switch.BIND).read_text() == switch.unit_text()
    else:
        assert (src / 'data').read_text() == 'original'
        assert 'start' not in calls
    if case == 'guard':
        assert result['restored'] and not old.exists()
