"""No Docker, broker, account, system service or network in these handoff tests."""

import hashlib
import json
import re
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
SHORT = 8366514176


@pytest.fixture
def server(tmp_path, monkeypatch):
    stage, evidence = tmp_path / 'stage', tmp_path / 'evidence'
    (stage / 'build').mkdir(parents=True)
    evidence.mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(m.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(m, 'PRIOR_JOB', stage / 'bounded-1222')
    monkeypatch.setattr(m, 'JOB', stage / 'bounded-1222-group')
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
    prior = json.loads((m.ROOT / 'docs/PAPER_MAPPING_HOST_20261222.json').read_bytes())['storage_stop']
    m.PRIOR_JOB.mkdir(mode=0o700)
    claim = {key: prior[key] for key in ('before', 'helper', 'daily_paper_resumed', 'live_enabled',
                                         'scope', 'full_release_qualified')}
    host.save(m.PRIOR_JOB / 'claim.json', dict(claim, status='CLAIMED', step='CACHE_CHECK', cache='SKIPPED'))
    host.save(m.PRIOR_JOB / 'storage.json', prior)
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
    assert result['before']['shortfall_bytes'] == 223420416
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
    server.builder = 'v0.33.1'
    server.cache = [cache_row('r', 'w', Size='437.6MB'), cache_row('b', 'r', Size='4.671MB'),
                    cache_row('c', 'b', Size='2MB'), cache_row('d', 'b', Size='600kB'),
                    cache_row('e', 'cd', Size='12.31kB'), cache_row('x'), cache_row('w', Shared=True)]
    selected = sorted((r['ID'], sorted(r['Parents']), schema.cache_size(r['Size'])) for r in server.cache[:5])
    server.ids = [row[0] for row in selected]
    monkeypatch.setattr(m, 'GROUP_SHA256', host.digest(selected))
    server.reclaimed = 430000000
    server.action = 'normal'
    server.sleep = Mock()
    monkeypatch.setattr(m, 'time', SimpleNamespace(sleep=server.sleep))
    server.prunes = 0
    server.lookups = 0
    server.selector = 'id~=^(' + '|'.join(server.ids) + ')$'
    server.filters = ['--filter', server.selector, '--filter', 'type=regular']

    def docker(args, **kwargs):
        assert args[:3] == ['docker', '--context', 'default']
        assert kwargs['capture_output'] and kwargs['text'] and kwargs['timeout'] in (15, 30)
        if args[3] == 'info':
            return SimpleNamespace(stdout=str(host.EVIDENCE), returncode=0)
        if args[3:] == ['buildx', 'version']:
            return SimpleNamespace(stdout=server.version, returncode=0)
        assert args[3:6] == ['buildx', '--builder', 'default']
        if args[6] == 'inspect':
            return SimpleNamespace(stdout=f'Driver: docker\nBuildKit version: {server.builder}', returncode=0)
        if args[6] == 'du':
            server.lookups += 1
            rows = server.cache
            if server.lookups == 1:
                assert args[7:] == ['--format=json']
            else:
                expected = server.filters[:2] if server.prunes else server.filters
                assert args[7:] == ['--format=json', *expected]
                rows = [r for r in rows if re.search(args[9][4:], r['ID'])]
                if server.action == 'read_lost' and server.prunes:
                    raise subprocess.TimeoutExpired('private', 30)
                if server.action == 'maintenance_during_preview':
                    server.seconds = 9000
                if server.action == 'fit_during_preview':
                    server.space = FIT
                if server.action == 'extra':
                    rows.append(cache_row('j'))
                if server.action == 'changed':
                    rows[0] = rows[0] | {'Reclaimable': False}
                if server.action == 'missing':
                    rows.pop()
            return SimpleNamespace(stdout='\n'.join(map(json.dumps, reversed(rows))), returncode=0)
        assert args[6:] == ['prune', '--force', *server.filters, '--filter', 'until=168h']
        assert schema.read(getattr(server, 'job', m.JOB) / 'claim.json')['status'] == 'CLAIMED'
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
            server.cache = [r for r in server.cache if not re.search(args[9][4:], r['ID'])]
        if server.action == 'partial':
            server.cache.append(cache_row('r', ID=server.ids[0], Type='internal'))
        server.space += server.reclaimed
        return SimpleNamespace(stdout='private', returncode=0)

    # The real command wrapper captures stderr and raises on nonzero exit.
    original = server.command
    monkeypatch.setattr(host, 'command', lambda args: original(args) if args[0] == 'docker'
                        else server.dispatch(args))
    monkeypatch.setattr(m.subprocess, 'run', docker)
    return server


def test_only_inspected_group_then_actual_capacity_and_pinned_start(approved):
    prior = {p: p.read_bytes() for p in m.PRIOR_JOB.iterdir()}
    result = m.start(approved.target)
    assert result['status'] == 'STARTED' and result['cache'] == 'REMOVED'
    assert {r['ID'] for r in approved.cache} == {'w' * 25, 'x' * 25}
    assert prior == {p: p.read_bytes() for p in m.PRIOR_JOB.iterdir()}
    assert schema.read(m.JOB / 'claim.json')['group_sha256'] == m.GROUP_SHA256
    assert result['before']['shortfall_bytes'] == 223420416
    assert result['after']['available_bytes'] == SHORT + approved.reclaimed
    assert result['space_change_bytes'] == approved.reclaimed
    assert schema.read(m.JOB / 'storage.json')['after'] == result['after']
    assert m.start(approved.target)['status'] == 'ALREADY_CLAIMED'
    assert approved.lookups == 3 and approved.prunes == 1
    assert sum(cmd[0] == 'systemd-run' for cmd in approved.calls) == 1
    assert all(value not in json.dumps(result) for value in ['private', *approved.ids])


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
        approved.space = FIT - 444883311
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
    assert not approved.prunes and approved.lookups == 2 * int(when == 'fit_during_preview')


@pytest.mark.parametrize('failure,expected', [
    ('short', 'REMOVED'), ('inodes', 'REMOVED'), ('maintenance', 'REMOVED'),
    ('still_present', 'STILL_PRESENT'), ('partial', 'STILL_PRESENT'),
    ('timeout', 'UNCONFIRMED'), ('error', 'UNCONFIRMED'), ('read_lost', 'UNCONFIRMED'),
])
def test_failed_or_uncertain_storage_handoff_preserves_receipt_and_never_retries(approved, failure, expected):
    approved.action = failure
    if failure == 'short':
        approved.reclaimed = FIT - SHORT - 1
    result = m.start(approved.target)
    assert result['status'] == 'BLOCKED' and result['cache'] == expected
    assert result['after']['available_bytes'] == approved.space
    assert approved.sleep.call_count == int(failure in ('short', 'inodes'))
    if failure == 'partial':
        assert result['remaining_records'] == 1
    assert schema.read(m.JOB / 'storage.json')['cache'] == expected
    assert not list(host.EVIDENCE.iterdir())
    assert 'private' not in json.dumps(result)
    assert m.start(approved.target)['status'] == 'ALREADY_CLAIMED' and approved.prunes == 1
    assert not any(cmd[0] == 'systemd-run' for cmd in approved.calls)


@pytest.mark.parametrize('fault', ['prior_claim', 'prior_stop', 'prior_launch', 'builder', 'digest',
                                   'new_child', 'moved_child', 'young_child', 'replaced_child',
                                   'changed', 'missing', 'extra', 'maintenance_during_preview'])
def test_group_must_match_before_reserving(approved, fault, monkeypatch):
    if fault.startswith('prior_'):
        path = {'prior_claim': 'claim', 'prior_stop': 'storage', 'prior_launch': 'launch'}[fault]
        host.save(m.PRIOR_JOB / (path + '.json'), {})
    elif fault == 'builder':
        approved.builder = 'v0.33.10'
    elif fault == 'digest':
        monkeypatch.setattr(m, 'GROUP_SHA256', '0' * 64)
    elif fault == 'new_child':
        approved.cache.append(cache_row('j', 'e'))
    elif fault == 'moved_child':
        approved.cache[4]['Parents'] = ['c' * 25]
    elif fault == 'young_child':
        approved.cache[4]['LastUsedAt'] = '7 days ago'
    elif fault == 'replaced_child':
        approved.cache[4]['ID'] = 'j' * 25
    else:
        approved.action = fault
    result = m.start(approved.target)
    assert result['status'] == 'BLOCKED' and result['cache'] == 'SKIPPED'
    assert not approved.prunes and not m.JOB.exists() and not list(host.EVIDENCE.iterdir())
    if fault.startswith('prior_'):
        assert result['step'] == 'PRIOR_RECEIPT' and not approved.lookups
    assert all(value not in json.dumps(result) for value in ['private', *approved.ids])


def test_delayed_free_blocks_only_remeasure_never_repeat_cleanup(approved):
    approved.reclaimed = 0
    approved.sleep.side_effect = lambda delay: setattr(approved, 'space', FIT)
    result = m.start(approved.target)
    assert result['status'] == 'STARTED' and result['after']['available_bytes'] == FIT
    approved.sleep.assert_called_once_with(3)
    assert approved.prunes == 1 and approved.lookups == 3


def cache_row(letter, parents='', **fields):
    return {'ID': letter * 25, 'Parents': [p * 25 for p in parents] or None, 'Type': 'regular',
            'Size': '1MB', 'Shared': False, 'Reclaimable': True, 'Mutable': False,
            'LastUsedAt': '2 weeks ago', 'Description': 'private control sentinel'} | fields


def dependencies(rows):
    return m.cache_dependencies('\n'.join(map(json.dumps, rows)), 'a' * 25)[0]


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
    if damage == 'receipt':
        record['cache'] = 'REMOVED'
    host.save(m.PRIOR_JOB / 'storage.json', record)
    if damage == 'launch':
        host.save(m.PRIOR_JOB / 'launch.json', {})
    originals = {p: p.read_bytes() for p in m.PRIOR_JOB.iterdir()}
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
    assert originals == {p: p.read_bytes() for p in m.PRIOR_JOB.iterdir()}
    assert not list(host.EVIDENCE.iterdir()) and not approved.calls


def test_reporting_cache_excludes_ancestor_of_protected_merge():
    rows = [cache_row('a', Size='1GB'), cache_row('b', 'a'), cache_row('c'),
            cache_row('d', 'bc', Shared=True), cache_row('e', 'a'), cache_row('f', 'e')]
    raw = '\n'.join(map(json.dumps, rows))
    # Of the five old private records, only the e-f branch can stand alone.
    preview = m.reporting_cache(raw)
    assert preview['private_7d_bytes'] == 1004000000
    assert preview['blocked_records'] == 3
    assert preview['reviewable_records'] == 2 and preview['reviewable_estimate_bytes'] == 2000000
    assert preview == m.reporting_cache('\n'.join(reversed(raw.splitlines())))
    assert preview['reviewable_sha256'] == host.digest([
        ('e' * 25, ['a' * 25], 1000000), ('f' * 25, ['e' * 25], 1000000)])
    assert 'private control sentinel' not in json.dumps(preview) and 'a' * 25 not in json.dumps(preview)


@pytest.mark.parametrize('damage', [{'Mutable': True}, {'Shared': True}, {'LastUsedAt': '7 days ago'},
                                    {'Reclaimable': False}, {'Type': 'internal'}])
def test_retained_leaf_blocks_chain_without_a_review_group(damage):
    rows = [cache_row('a'), cache_row('b', 'a'), cache_row('c', 'b', **damage)]
    result = m.reporting_cache('\n'.join(map(json.dumps, rows)))
    assert result['blocked_records'] == 2 and result['reviewable_estimate_bytes'] == 0
    assert 'reviewable_sha256' not in result


@pytest.mark.parametrize('case', ['short', 'fit', 'inodes', 'unknown-parent', 'builder', 'disk', 'wrong-stage',
                                  'image_id', 'created_at', 'harness_release', 'release', 'runtime_checkout',
                                  'storage_profile', 'artifact_selection', 'checkout'])
def test_reporting_fresh_sample_only_for_bound_pass(approved, monkeypatch, case):
    launch = m.OBSERVATIONS['candidate_launch']
    output = host.EVIDENCE / launch['candidate']
    running = m.OBSERVATIONS['candidate_running']
    current = {key: running[key] for key in ('release', 'image_id', 'harness_release', 'created_at',
                                              'artifact_selection', 'storage_profile')}
    current.update(status='BOUNDED_CHECKS_PASSED', checkout=str(schema.CHECKOUT),
                   runtime_checkout=str(output / 'runtime'))
    changed = case in current
    if changed:
        current[case] = 'private control sentinel'
    monkeypatch.setattr(candidate, 'status', Mock(return_value=current))
    if case == 'builder':
        approved.builder = 'v0.32.1'
    if case == 'unknown-parent':
        approved.cache.append(cache_row('v', 'z'))
    if case == 'fit':
        approved.space = FIT
    if case == 'inodes':
        approved.inodes -= 1

    storage = candidate.module('paper-storage')

    def forecast(root, stage):
        assert root == host.EVIDENCE and stage == 'reporting'
        if case == 'disk':
            raise OSError('private control sentinel')
        return storage.forecast(root, 'entry' if case == 'wrong-stage' else stage)

    counters = SimpleNamespace(f_bavail=approved.space // 4096, f_frsize=4096, f_bfree=FIT, f_blocks=FIT,
                               f_favail=approved.inodes, f_ffree=50000, f_files=50000)
    monkeypatch.setattr(storage, 'os', SimpleNamespace(statvfs=lambda path: counters))
    monkeypatch.setattr(candidate, 'pinned_storage', Mock(side_effect=forecast))
    result = m.reporting_preview()
    candidate.status.assert_called_once_with(output)
    assert candidate.pinned_storage.call_count == int(not changed)
    assert approved.lookups == int(case in ('short', 'unknown-parent'))
    assert not approved.prunes and not approved.calls and not m.JOB.exists() and not list(host.EVIDENCE.iterdir())
    assert 'private control sentinel' not in json.dumps(result)
    if case == 'short':
        assert result['status'] == 'INSUFFICIENT_SPACE'
        assert result['reporting']['shortfall_bytes'] == FIT - SHORT
        assert result['cache']['reviewable_estimate_bytes'] > FIT - SHORT
        assert result['cache']['status'] == 'ESTIMATE_ONLY'
    elif case == 'fit':
        assert result['status'] == 'SCENARIO_FITS' and 'cache' not in result
    elif case == 'inodes':
        assert result['reporting']['shortfall_inodes'] == 1 and 'cache' not in result
    else:
        assert result['status'] == 'INSPECTION_UNVERIFIED' and 'cache' not in result


@pytest.mark.parametrize('state', ['RUNNING', 'FAILED', 'INTERRUPTED', 'BOUNDED_CHECKS_PASSED'])
def test_reporting_reader_never_previews_on_partial_evidence(server, monkeypatch, state):
    path = host.EVIDENCE / m.OBSERVATIONS['candidate_launch']['candidate']
    path.mkdir(mode=0o700)
    receipt = path / 'candidate.json'
    host.save(receipt, {'status': state, 'version': 'paper-candidate-check-v1', 'unit': path.name + '.service',
                        'stages': [], 'release': schema.PIN['release'], 'verified_stages': ['stale']})
    old = receipt.read_bytes()
    monkeypatch.setattr(candidate.host, 'command', lambda args: 'active' if args[0] == 'systemctl' else pytest.fail())
    monkeypatch.setattr(candidate, 'pinned_storage', Mock(side_effect=AssertionError('unexpected measurement')))
    result = m.reporting_preview()
    assert result['candidate']['status'] == ('INCOMPLETE' if state == 'BOUNDED_CHECKS_PASSED' else state)
    assert 'verified_stages' not in result['candidate']
    assert 'cache' not in result and 'reporting' not in result
    assert receipt.read_bytes() == old and not server.calls


def test_unapproved_reporting_cache_never_dispatches(server):
    assert m.follow_offline('0' * 64)['status'] == 'BLOCKED'
    assert not server.calls and not list(host.EVIDENCE.iterdir())


@pytest.fixture
def reporting(approved, monkeypatch):
    state = approved
    state.job = schema.STAGE / 'reporting-1222'
    state.space = m.PASSED['reporting']['available_bytes']
    state.reclaimed = FIT - state.space
    state.run = host.EVIDENCE / m.PASSED['candidate']['candidate']
    (state.run / 'source').mkdir(parents=True)
    (state.run / 'runtime').mkdir()
    m.JOB.mkdir()
    host.save(m.JOB / 'launch.json', {'status': 'STARTED', 'evidence_directory': str(state.run)})
    state.receipt = json.loads(json.dumps(m.PASSED['candidate']))
    state.receipt.update(checkout=str(schema.CHECKOUT), runtime_checkout=str(state.run / 'runtime'))
    for row in state.receipt['verified_stages']:
        row['evidence_directory'] = str(host.EVIDENCE / row['evidence_directory'])
    monkeypatch.setattr(candidate, 'status', Mock(return_value=state.receipt))
    monkeypatch.setattr(candidate, 'source_identity', lambda path: state.receipt['harness_release'])
    monkeypatch.setattr(candidate, 'start', Mock(side_effect=AssertionError('duplicate candidate')))
    original = candidate.pinned_storage

    def storage(root, stage):
        assert stage == 'reporting'
        return original(root, 'history-recovery') | {'stage': stage}

    monkeypatch.setattr(candidate, 'pinned_storage', storage)
    state.follow = schema.load('paper-follow')
    state.follow.start = Mock(return_value={'status': 'OFFLINE_SCHEDULED'})
    monkeypatch.setattr(schema, 'load', lambda name: state.follow)
    state.ids = [f'{n:025d}' for n in range(55)]
    state.cache = [cache_row('a', ID=key, Parents=state.ids[max(0, n-1):n], Size='60MB')
                   for n, key in enumerate(state.ids)]
    state.cache.append(cache_row('z', Shared=True))
    state.filters = ['--filter', 'id~=^(' + '|'.join(state.ids) + ')$', '--filter', 'type=regular']
    scope = m.reporting_cache('\n'.join(map(json.dumps, state.cache)))
    monkeypatch.setitem(m.PASSED, 'cache', scope)
    state.approval = scope['reviewable_sha256']
    return state


@pytest.mark.parametrize('case', ['exact', 'fit', 'fit_during_preview', 'timeout', 'partial', 'read_lost',
                                  'under', 'inodes', 'lost_launch'])
def test_follow_uses_only_measured_space_and_never_replays(reporting, case):
    s = reporting
    s.action = case
    if case == 'fit':
        s.space = FIT
    if case == 'under':
        s.reclaimed -= 1
    if case == 'lost_launch':
        s.follow.start.side_effect = subprocess.TimeoutExpired('private control sentinel', 30)
    prior = (m.JOB / 'launch.json').read_bytes()
    result = m.follow_offline(s.approval)
    assert (m.JOB / 'launch.json').read_bytes() == prior
    assert m.follow_offline(s.approval)['status'] == 'ALREADY_CLAIMED'
    assert s.prunes == int(case not in ('fit', 'fit_during_preview'))
    assert 'private control sentinel' not in json.dumps(result) and s.ids[0] not in json.dumps(result)
    assert result['live_enabled'] is result['daily_paper_resumed'] is result['full_release_qualified'] is False
    if case in ('exact', 'fit', 'fit_during_preview', 'lost_launch'):
        s.follow.start.assert_called_once_with(schema.CHECKOUT, s.run, schema.PIN['image_id'], offline_only=True)
        assert result['status'] == ('HANDOFF_UNCONFIRMED' if case == 'lost_launch' else 'OFFLINE_SCHEDULED')
    else:
        assert result['status'] == 'BLOCKED'
        s.follow.start.assert_not_called()
        assert not (s.job / 'launch.json').exists()
    if case == 'exact':
        assert result['after']['available_bytes'] == FIT and result['remaining_records'] == 0
        assert [r['ID'] for r in s.cache] == ['z' * 25]
    if case == 'under':
        assert result['after']['shortfall_bytes'] == 1
        s.sleep.assert_called_once_with(3)


@pytest.mark.parametrize('fault', ['proof', 'source', 'prior', 'existing', 'added', 'edge', 'mutable', 'changed',
                                   'missing', 'extra', 'maintenance', 'inodes', 'too_far', 'lock'])
def test_follow_stops_before_cleanup_on_changed_scope(reporting, fault):
    s = reporting
    if fault == 'proof':
        s.receipt['verified_stages'][2]['receipt_sha256'] = '0' * 64
    elif fault == 'source':
        s.receipt['harness_release'] = 'a' * 40
    elif fault == 'prior':
        host.save(m.JOB / 'launch.json', {'status': 'HANDOFF_UNCONFIRMED'})
    elif fault == 'existing':
        (host.EVIDENCE / s.run.name.replace('candidate', 'follow')).mkdir()
    elif fault == 'added':
        s.cache.append(cache_row('x', Parents=[s.ids[-1]], Shared=True))
    elif fault == 'edge':
        s.cache[5]['Parents'] = None
    elif fault == 'mutable':
        s.cache[10]['Mutable'] = True
    elif fault == 'maintenance':
        s.seconds = 120
    elif fault == 'inodes':
        s.inodes -= 1
    elif fault == 'too_far':
        s.space = FIT - 3300000001
    elif fault == 'lock':
        with m.locked(host.LOCK):
            assert m.follow_offline(s.approval)['status'] == 'BLOCKED'
        assert not s.job.exists() and not s.prunes
        return
    else:
        s.action = fault
    assert m.follow_offline(s.approval)['status'] == ('ALREADY_CLAIMED' if fault == 'existing' else 'BLOCKED')
    assert not s.job.exists() and not s.prunes
    s.follow.start.assert_not_called()


@pytest.fixture
def partial_stop(reporting, monkeypatch):
    s = reporting
    s.action = 'partial'
    s.reclaimed = m.PASSED['reporting_stop']['space_change_bytes']
    result = m.follow_offline(s.approval)
    assert result['cache'] == 'STILL_PRESENT' and result['remaining_records'] == 1
    assert result == schema.read(s.job / 'storage.json')
    monkeypatch.setitem(m.PASSED, 'reporting_stop', result)
    candidate.status.reset_mock()
    monkeypatch.setattr(m, 'reclaim', Mock(side_effect=AssertionError('second cleanup')))
    monkeypatch.setattr(m, 'disk_usage', Mock(side_effect=AssertionError('cache scan')))
    return s


@pytest.mark.parametrize('case', ['short', 'fit', 'inodes', 'lost_space', 'launch', 'output', 'claim',
                                  'receipt', 'no_claim', 'stage_hash', 'lost_ack', 'unknown_forecast'])
def test_post_cleanup_only_advances_on_fresh_fit_without_prune(partial_stop, monkeypatch, case):
    s = partial_stop
    if case != 'short':
        s.space = FIT
    if case == 'inodes':
        s.inodes -= 1
    if case == 'lost_space':
        def status(path):
            s.space -= 1
            return s.receipt
        candidate.status.side_effect = status
    if case == 'launch':
        host.save(s.job / 'launch.json', {})
    if case == 'output':
        (host.EVIDENCE / s.run.name.replace('candidate', 'follow')).mkdir()
    if case == 'claim':
        host.save(s.job / 'claim.json', schema.read(s.job / 'claim.json') | {'helper': 'x' * 40})
    if case == 'receipt':
        host.save(s.job / 'storage.json', schema.read(s.job / 'storage.json') | {'remaining_records': 0})
    if case == 'no_claim':
        (s.job / 'claim.json').unlink()
    if case == 'stage_hash':
        s.receipt['verified_stages'][0]['receipt_sha256'] = '1' * 64
    if case == 'lost_ack':
        def lose(*args, **kwargs):
            (host.EVIDENCE / s.run.name.replace('candidate', 'follow')).mkdir()
            raise subprocess.TimeoutExpired('private control sentinel', 30)
        s.follow.start.side_effect = lose
    if case == 'unknown_forecast':
        monkeypatch.setattr(candidate, 'pinned_storage', Mock(side_effect=OSError('private control sentinel')))
    saved = {f: f.read_bytes() for f in s.job.iterdir()}
    result = m.advance_offline()
    assert result['cache'] == 'SKIPPED' and s.prunes == 1 and s.lookups == 3
    assert 'private control sentinel' not in json.dumps(result)
    assert {f: f.read_bytes() for f in s.job.iterdir()} == saved
    if case in ('fit', 'lost_ack'):
        assert result['status'] == ('OFFLINE_SCHEDULED' if case == 'fit' else 'HANDOFF_UNCONFIRMED')
        if case == 'lost_ack':
            assert m.advance_offline()['status'] == 'ALREADY_CLAIMED'
        s.follow.start.assert_called_once_with(schema.CHECKOUT, s.run, schema.PIN['image_id'], offline_only=True)
    else:
        assert result['status'] == ('ALREADY_CLAIMED' if case in ('launch', 'output') else 'BLOCKED')
        s.follow.start.assert_not_called()
    if case in ('short', 'inodes'):
        candidate.status.assert_not_called()
    if case == 'lost_space':
        assert result['reporting']['shortfall_bytes'] == 1
