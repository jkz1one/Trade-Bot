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


def cache_row(letter, parents='', **fields):
    return {'ID': letter * 25, 'Parents': [p * 25 for p in parents] or None, 'Type': 'regular',
            'Size': '1MB', 'Shared': False, 'Reclaimable': True, 'Mutable': False,
            'LastUsedAt': '2 weeks ago', 'Description': 'private control sentinel'} | fields


def dependencies(rows):
    return m.cache_dependencies('\n'.join(map(json.dumps, rows)), 'a' * 25)


def test_reclaimable_parent_needs_all_descendants_with_merge_and_branch():
    rows = [cache_row('d', 'cb'), cache_row('c', 'a'), cache_row('b', 'a'),
            cache_row('a', Size='437.6MB'), cache_row('x', Size='25MB')]
    result = dependencies(rows)
    assert result == dependencies(reversed(rows))
    assert result['direct_dependents'] == 2 and result['total_dependents'] == 3
    assert result['group_estimate_bytes'] == 440600000 and result['outside_policy'] == 0
    assert result['independent_leaf_max_bytes'] == 25000000 and result['independent_leaf_total_bytes'] == 25000000
    assert not any(k in json.dumps(result) for k in ('private control sentinel', 'b' * 25, 'a' * 25))
    assert dependencies([*rows, cache_row('f', 'c')])['group_sha256'] != result['group_sha256']


@pytest.mark.parametrize('change', [{'Shared': True}, {'Reclaimable': False}, {'Mutable': True},
                                    {'Type': 'internal'}, {'LastUsedAt': '2 days ago'}])
def test_filtered_children_still_hold_the_parent(change):
    result = dependencies([cache_row('a'), cache_row('b', 'a', **change), cache_row('c', 'b')])
    assert result['total_dependents'] == 2 and result['outside_policy'] == 1
    assert 'group_sha256' not in result and 'group_estimate_bytes' not in result


def test_independent_and_missing_record():
    result = dependencies([cache_row('a')])
    assert result['direct_dependents'] == result['total_dependents'] == 0
    assert result['group_estimate_bytes'] == 1000000
    result = dependencies([cache_row('x')])
    assert result['target_present'] is False and 'group_sha256' not in result


@pytest.mark.parametrize('rows', [[], [cache_row('a'), cache_row('a')], [cache_row('a', 'a')],
                                  [cache_row('a', 'b'), cache_row('b', 'a')],
                                  [cache_row('a', 'z')], [cache_row('a', Parents='not a list')]])
def test_ambiguous_cache_graph_is_unavailable(rows):
    with pytest.raises(ValueError):
        dependencies(rows)


@pytest.mark.parametrize('damage', ['none', 'driver', 'receipt', 'launch', 'unknown', 'bad-data'])
def test_inspection_never_prunes_or_launches_and_preserves_receipts(approved, monkeypatch, damage):
    record = json.loads((m.ROOT / 'docs/PAPER_MAPPING_HOST_20261222.json').read_bytes())['storage_stop']
    m.JOB.mkdir()
    if damage == 'receipt':
        record['cache'] = 'REMOVED'
    host.save(m.JOB / 'storage.json', record)
    if damage == 'launch':
        host.save(m.JOB / 'launch.json', {})
    originals = {p: p.read_bytes() for p in m.JOB.iterdir()}
    commands = []

    def command(args):
        commands.append(args)
        if args == [*m.BUILDX, 'inspect']:
            driver = 'docker-container' if damage == 'driver' else 'docker'
            return f'Name: default\nDriver:  {driver}\nNodes:\nBuildKit version: v0.32.1\nEndpoint: private control sentinel'
        if args == ['docker', '--context', 'default', 'info', '--format', '{{.DockerRootDir}}']:
            return str(host.EVIDENCE)
        assert args == [*m.BUILDX, 'du', '--format=json']
        return 'private control sentinel' if damage == 'bad-data' else json.dumps(cache_row('r'))

    monkeypatch.setattr(host, 'command', command)
    result = m.inspect_cache('z' * 25 if damage == 'unknown' else approved.target)
    if damage == 'none':
        assert result['status'] == 'INSPECTED' and result['buildkit'] == '0.32.1'
        assert result['cache']['target_present'] and len(commands) == 3
    else:
        assert result['status'] == 'INSPECTION_UNVERIFIED'
    assert 'private control sentinel' not in json.dumps(result)
    assert originals == {p: p.read_bytes() for p in m.JOB.iterdir()}
    assert not list(host.EVIDENCE.iterdir()) and not approved.calls
