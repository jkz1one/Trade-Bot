"""No Docker, broker, account, system service or network in these handoff tests."""

import hashlib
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

    state.command, state.dispatch = host.command, command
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

@pytest.fixture
def approved(server, monkeypatch):
    # Only synthetic identities. Exercise the real filter/preview and command construction.
    token = 'r' * 25
    monkeypatch.setattr(m, 'CACHE_SHA256', hashlib.sha256(token.encode()).hexdigest())
    server.target = token
    server.version = 'github.com/docker/buildx v0.37.1 fixture'
    server.cache = [{'ID': token, 'Size': '437.6MB', 'LastUsedAt': '2 weeks ago', 'Type': 'regular',
                     'Shared': False, 'Mutable': False, 'Reclaimable': True, 'Description': 'private'}]
    server.reclaimed = 430000000
    server.action = 'normal'
    server.prunes = 0
    server.lookups = 0
    server.filters = ['--filter', 'id~=^' + token + '$', '--filter', 'type=regular']

    def docker(args, **kwargs):
        assert args[:3] == ['docker', '--context', 'default']
        assert kwargs['capture_output'] and kwargs['text'] and kwargs['timeout'] in (15, 30)
        if args[3] == 'info':
            return SimpleNamespace(stdout=str(host.EVIDENCE), returncode=0)
        if args[3:] == ['buildx', 'version']:
            return SimpleNamespace(stdout=server.version, returncode=0)
        assert args[3:6] == ['buildx', '--builder', 'default']
        if args[6] == 'du':
            assert args[7:] == ['--format=json', *server.filters]
            server.lookups += 1
            if server.action == 'fit_during_preview':
                server.space = FIT
            return SimpleNamespace(stdout='\n'.join(map(json.dumps, server.cache)), returncode=0)
        assert args[6:] == ['prune', '--force', *server.filters, '--filter', 'until=168h']
        assert schema.read(m.JOB / 'claim.json')['status'] == 'CLAIMED'
        server.prunes += 1
        if server.action == 'timeout':
            raise subprocess.TimeoutExpired('private', 30)
        if server.action == 'error':
            return SimpleNamespace(returncode=1, stdout='private')
        if server.action == 'maintenance':
            server.seconds = 1
        if server.action == 'inodes':
            server.inodes -= 1
        if server.action != 'still_present':
            server.cache.clear()
        server.space += server.reclaimed
        return SimpleNamespace(stdout='private', returncode=0)

    # The real command wrapper captures stderr and raises on nonzero exit.
    original = server.command
    monkeypatch.setattr(host, 'command', lambda args: original(args) if args[0] == 'docker'
                        else server.dispatch(args))
    monkeypatch.setattr(m.subprocess, 'run', docker)
    return server


def test_one_approved_reclaim_then_actual_capacity_and_pinned_start(approved):
    result = m.start(approved.target)
    assert result['status'] == 'STARTED' and result['cache'] == 'REMOVED'
    assert result['before']['shortfall_bytes'] == 222875648
    assert result['after']['available_bytes'] == SHORT + approved.reclaimed
    assert result['space_change_bytes'] == approved.reclaimed
    assert schema.read(m.JOB / 'storage.json')['after'] == result['after']
    assert m.start(approved.target)['status'] == 'ALREADY_CLAIMED'
    assert approved.lookups == 2 and approved.prunes == 1
    assert sum(cmd[0] == 'systemd-run' for cmd in approved.calls) == 1
    assert 'private' not in json.dumps(result) and approved.target not in json.dumps(result)


@pytest.mark.parametrize('change', ['other_id', 'pattern', 'missing', 'different', 'many', 'shared',
                                    'mutable', 'active', 'young', 'size', 'type', 'version',
                                    'larger_gap', 'inodes', 'upgrade', 'image', 'receipt'])
def test_changed_scope_or_unusable_host_leaves_cache_untouched(approved, change):
    record_id = approved.target
    changes = {'different': ('ID', 'y' * 25), 'shared': ('Shared', True), 'mutable': ('Mutable', True),
               'active': ('Reclaimable', False), 'young': ('LastUsedAt', '3 hours ago'),
               'size': ('Size', '501MB'), 'type': ('Type', 'source.local')}
    if change in changes:
        field, value = changes[change]
        approved.cache[0][field] = value
    elif change == 'other_id':
        record_id = 'b' * 25
    elif change == 'pattern':
        record_id = '.*'
    elif change == 'missing':
        approved.cache.clear()
    elif change == 'many':
        approved.cache *= 2
    elif change == 'version':
        approved.version = 'github.com/docker/buildx v0.37.10 fixture'
    elif change == 'larger_gap':
        approved.space = FIT - 437600001
    elif change == 'inodes':
        approved.inodes -= 1
    elif change == 'upgrade':
        approved.seconds = 10
    elif change == 'image':
        candidate.recovery.pinned_runtime.return_value['image_id'] = 'other'
    elif change == 'receipt':
        host.save(schema.STAGE / 'build/check.json', {})
    result = m.start(record_id)
    assert result['status'] == 'BLOCKED' and result['cache'] == 'SKIPPED'
    assert not approved.prunes and not m.JOB.exists() and not list(host.EVIDENCE.iterdir())
    if change in ('other_id', 'pattern'):
        assert result['step'] == 'UNAPPROVED_RECORD' and not approved.lookups


@pytest.mark.parametrize('when', ['before', 'fit_during_preview'])
def test_adequate_space_skips_even_approved_cleanup(approved, when):
    if when == 'before':
        approved.space = FIT
    approved.action = when
    result = m.start(approved.target)
    assert result['status'] == 'STARTED' and result['cache'] == 'SKIPPED'
    assert not approved.prunes and approved.lookups == int(when == 'fit_during_preview')


@pytest.mark.parametrize('failure,expected', [
    ('short', 'REMOVED'), ('inodes', 'REMOVED'), ('maintenance', 'REMOVED'),
    ('still_present', 'STILL_PRESENT'), ('timeout', 'UNCONFIRMED'), ('error', 'UNCONFIRMED'),
])
def test_failed_or_uncertain_storage_handoff_preserves_receipt_and_never_retries(approved, failure, expected):
    approved.action = failure
    if failure == 'short':
        approved.reclaimed = FIT - SHORT - 1
    result = m.start(approved.target)
    assert result['status'] == 'BLOCKED' and result['cache'] == expected
    assert result['after']['available_bytes'] == approved.space
    assert schema.read(m.JOB / 'storage.json')['cache'] == expected
    assert not list(host.EVIDENCE.iterdir())
    assert 'private' not in json.dumps(result)
    assert m.start(approved.target)['status'] == 'ALREADY_CLAIMED' and approved.prunes == 1
    assert not any(cmd[0] == 'systemd-run' for cmd in approved.calls)
