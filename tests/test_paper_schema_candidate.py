"""No Docker, broker, account, system service or network in these handoff tests."""

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from test_paper_provider_check import load

m = load('paper-schema-candidate')
schema, candidate, host = m.schema, m.candidate, m.host
GIB = 1024**3
FIT = 8 * GIB
SHORT = 8367058944


@pytest.fixture
def server(tmp_path, monkeypatch):
    stage, evidence = tmp_path / 'stage', tmp_path / 'evidence'
    (stage / 'build').mkdir(parents=True)
    evidence.mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(m.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(m, 'JOB', stage / 'bounded-1222')
    monkeypatch.setattr(schema, 'STAGE', stage)
    monkeypatch.setattr(schema, 'CHECKOUT', tmp_path)
    monkeypatch.setattr(schema, 'private', Mock())
    monkeypatch.setattr(schema.provider.connected, 'private', Mock())
    monkeypatch.setattr(schema.provider, 'LOCK', tmp_path / 'provider.lock')
    monkeypatch.setattr(host, 'LOCK', tmp_path / 'offline.lock')
    monkeypatch.setattr(host, 'EVIDENCE', evidence)
    monkeypatch.setattr(host, 'idle', Mock())
    monkeypatch.setattr(host.resources, 'require_capacity', Mock())
    host.save(stage / 'build/check.json', schema.PIN)
    pin = {k: schema.PIN[k] for k in ('release', 'image_id')}
    monkeypatch.setattr(candidate.recovery, 'pinned_runtime', Mock(return_value=pin))
    monkeypatch.setattr(candidate, 'source_identity', Mock(return_value='a' * 40))
    state = SimpleNamespace(space=SHORT, inodes=24576, seconds=30000, calls=[])

    def command(args, **kwargs):
        state.calls.append(args)
        if args[0] == 'git':
            assert args[3] in ('worktree', 'merge-base')
        else:
            assert args[0] == 'systemd-run'
            assert '--property=RuntimeMaxSec=9000' in args
            assert '--property=Restart=no' in args
            with m.locked(host.LOCK):
                assert schema.read(m.JOB / 'claim.json')['status'] == 'CLAIMED'
        return ''

    def storage(root, stage):
        assert root == evidence and stage == 'history-recovery'
        return {'available_bytes': state.space, 'projected_available_bytes': state.space - 6 * GIB,
                'reserve_bytes': 2 * GIB, 'projected_available_inodes': state.inodes - 8192,
                'reserve_inodes': 16384, 'status': 'SCENARIO_FITS' if
                state.space >= FIT and state.inodes >= 24576 else 'INSUFFICIENT_SPACE'}

    def upgrade_window():
        return {'next_upgrade_usec': (1 + state.seconds) * 10**6, 'observed_usec': 10**6}

    monkeypatch.setattr(host, 'command', command)
    monkeypatch.setattr(candidate, 'pinned_storage', storage)
    monkeypatch.setattr(schema, 'load', lambda name: SimpleNamespace(upgrade_window=upgrade_window))
    monkeypatch.setattr(schema.provider, 'start', Mock(side_effect=AssertionError('provider access')))
    return state


def test_shortfall_never_starts_or_claims_without_capacity(server):
    result = m.start()
    assert result['status'] == 'BLOCKED' and result['step'] == 'STORAGE'
    assert result['before']['shortfall_bytes'] == 222875648
    assert not m.JOB.exists() and not list(host.EVIDENCE.iterdir())


def test_exact_fit_hands_off_one_pinned_candidate(server):
    server.space = FIT
    result = m.start()
    assert result['status'] == 'STARTED' and result['artifact_selection'] == 'PINNED_IMAGE'
    assert result['live_enabled'] is result['daily_paper_resumed'] is result['full_release_qualified'] is False
    record = json.loads((Path(result['evidence_directory']) / 'candidate.json').read_bytes())
    assert record['image_id'] == schema.PIN['image_id'] and record['release'] == schema.PIN['release']
    assert record['storage_profile'] == 'row-checkpoint-v1'
    assert schema.read(m.JOB / 'launch.json') == result
    assert m.start()['status'] == 'ALREADY_CLAIMED'
    assert sum(cmd[0] == 'systemd-run' for cmd in server.calls) == 1


@pytest.mark.parametrize('fault', ['image', 'receipt', 'worker', 'maintenance', 'lock', 'inodes', 'bytes', 'user'])
def test_blockers_prevent_handoff_and_keep_details_local(server, fault, monkeypatch):
    server.space = FIT
    if fault == 'image':
        candidate.recovery.pinned_runtime.return_value['release'] = 'f' * 40
    if fault == 'receipt':
        host.save(schema.STAGE / 'build/check.json', schema.PIN | {'unexpected': 'private'})
    if fault == 'worker':
        host.idle.side_effect = ValueError('private')
    if fault == 'maintenance':
        server.seconds = 9120
    if fault == 'lock':
        with m.locked(host.LOCK):
            assert m.start()['status'] == 'BLOCKED'
        assert not m.JOB.exists()
        return
    if fault == 'inodes':
        server.inodes -= 1
    if fault == 'bytes':
        server.space -= 1
    if fault == 'user':
        monkeypatch.setattr(m.os, 'geteuid', lambda: 1234)
    result = m.start()
    assert result['status'] == 'BLOCKED' and 'private' not in json.dumps(result)
    assert not m.JOB.exists() and not list(host.EVIDENCE.iterdir())


def test_lost_reply_does_not_dispatch_again(server, monkeypatch):
    server.space = FIT
    start = Mock(side_effect=subprocess.TimeoutExpired('private', 30))
    monkeypatch.setattr(candidate, 'start', start)
    result = m.start()
    assert result['status'] == 'HANDOFF_UNCONFIRMED'
    assert 'private' not in json.dumps(result)
    assert m.start()['status'] == 'ALREADY_CLAIMED'
    start.assert_called_once()
