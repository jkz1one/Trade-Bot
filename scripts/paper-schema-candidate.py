#!/usr/bin/env python3
"""One guarded handoff to the existing pinned offline candidate. Never resume PAPER."""

import argparse
import hashlib
import importlib.util
import json
import os
import re
import subprocess
from graphlib import TopologicalSorter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('schema', ROOT / 'scripts/paper-schema-provider.py')
schema = importlib.util.module_from_spec(spec)
spec.loader.exec_module(schema)
host, candidate = schema.host, schema.provider.candidate
locked = schema.provider.preflight.locked
JOB = schema.STAGE / 'bounded-1222'
CACHE_SHA256 = '56484cb3c9c20410eeb918bc8cec95815bb53bb05f772d0737ccdbdb570bfd97'
CACHE_ESTIMATE = 437600000
BUILDX = ('docker', '--context', 'default', 'buildx', '--builder', 'default')


def maintenance_clear():
    window = schema.load('paper-follow').upgrade_window()
    remaining = window['next_upgrade_usec'] - window['observed_usec']
    return remaining > (candidate.CONTROLLER_TIMEOUT_SECONDS + 120) * 1_000_000


def forecast():
    space = candidate.pinned_storage(host.EVIDENCE, 'history-recovery')
    return {'status': space['status'], 'available_bytes': space['available_bytes'],
            'shortfall_bytes': max(0, space['reserve_bytes'] - space['projected_available_bytes']),
            'shortfall_inodes': max(0, space['reserve_inodes'] - space['projected_available_inodes'])}


def check_host():
    schema.private(host.EVIDENCE, True)
    receipt = schema.read(schema.STAGE / 'build/check.json')
    if host.digest(receipt) != host.digest(schema.PIN) or receipt['status'] != 'OFFLINE_SCHEMA_PLAN_VERIFIED':
        raise ValueError('REPLAY_RECEIPT_CHANGED')
    artifact = candidate.recovery.pinned_runtime(host, schema.STAGE / 'source', schema.PIN['image_id'])
    if any(artifact[k] != schema.PIN[k] for k in ('release', 'image_id')):
        raise ValueError('RUNTIME_CHANGED')
    host.command(['git', '-C', str(ROOT), 'merge-base', '--is-ancestor',
                  candidate.source_identity(schema.CHECKOUT), artifact['release']])
    host.idle(schema.CHECKOUT)
    host.resources.require_capacity(host.resources.PAPER)


def reserve(record):
    # Persist the one-off reservation before the first irreversible action.
    JOB.mkdir(mode=0o700)
    fd = os.open(JOB.parent, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    host.save(JOB / 'claim.json', {**record, 'status': 'CLAIMED'})


def cache_dependencies(raw, record_id):
    """Count all descendants, including ones a regular/private filter would hide."""
    rows, parents = {}, {}
    for line in raw.splitlines():
        row = json.loads(line)
        key, links = row['ID'], row['Parents']
        if links is None:
            links = []
        if (not isinstance(key, str) or not key or key in rows or not isinstance(links, list)
                or any(not isinstance(p, str) or not p for p in links)):
            raise ValueError('Invalid cache graph')
        rows[key], parents[key] = row, set(links)
    if not rows:
        raise ValueError('Empty cache graph')

    # Parent-first order lets us follow fan-out and merge edges in one pass.
    group, referenced, eligible = set(), set(), {}
    cutoff = schema.now().timestamp() - 7 * 86400
    for key in TopologicalSorter(parents).static_order():
        if key not in rows:
            raise ValueError('Unknown cache parent')
        row = rows[key]
        referenced.update(parents[key])
        if key == record_id or not parents[key].isdisjoint(group):
            group.add(key)
        if (re.fullmatch('[a-z0-9]{25}', key) and row['Type'] == 'regular' and row['Shared'] is False
                and row['Mutable'] is False and row['Reclaimable'] is True and schema.cache_age_ok(row, cutoff)):
            eligible[key] = schema.cache_size(row['Size'])
    leaves = [size for key, size in eligible.items() if key not in referenced and key not in group]
    summary = {'target_present': record_id in rows, 'target_estimate_bytes': eligible.get(record_id),
               'direct_dependents': sum(record_id in links for links in parents.values()),
               'total_dependents': len(group - {record_id}),
               'outside_policy': len(group - eligible.keys()),
               'independent_leaf_max_bytes': max(leaves, default=0),
               'independent_leaf_total_bytes': sum(leaves), 'private_7d_bytes': sum(eligible.values())}
    if group and not summary['outside_policy']:
        selected = [(key, sorted(parents[key]), eligible[key]) for key in sorted(group)]
        summary.update(group_estimate_bytes=sum(eligible[k] for k in group),
                       group_sha256=host.digest(selected))
    return summary


def inspect_cache(record_id):
    """Read the stopped receipt and Docker metadata only. Never reserve or launch."""
    result = {'status': 'INSPECTION_UNVERIFIED', 'step': 'RECEIPT', 'live_enabled': False}
    if os.geteuid() != 0 or Path.cwd() != schema.CHECKOUT or not approved_id(record_id):
        return result
    try:
        schema.private(schema.STAGE, True)
        observed = json.loads((ROOT / 'docs/PAPER_MAPPING_HOST_20261222.json').read_bytes())['storage_stop']
        if (host.digest(schema.read(JOB / 'storage.json')) != host.digest(observed)
                or (JOB / 'launch.json').exists()):
            return result
        result['step'] = 'BUILDER'
        info = host.command([*BUILDX, 'inspect'])
        driver = re.findall(r'^Driver:\s*(\S+)', info, re.MULTILINE)
        versions = re.findall(r'^BuildKit version:\s*v?(\d+\.\d+\.\d+)\b', info, re.MULTILINE)
        result['buildkit'] = versions[0] if len(versions) == 1 else None
        if driver != ['docker']:
            return result
        root = Path(host.command(['docker', '--context', 'default', 'info', '--format', '{{.DockerRootDir}}']))
        if not root.is_absolute() or root.stat().st_dev != host.EVIDENCE.stat().st_dev:
            return result
        result['step'] = 'DEPENDENCIES'
        result['cache'] = cache_dependencies(host.command([*BUILDX, 'du', '--format=json']), record_id)
        result['storage'] = forecast()
        result.update(status='INSPECTED', step='COMPLETE')
    except (OSError, ValueError, KeyError, AttributeError, TypeError, OverflowError, subprocess.SubprocessError) as exc:
        result['error_class'] = type(exc).__name__
    return result


def approved_id(record_id):
    return (isinstance(record_id, str) and re.fullmatch('[a-z0-9]{25}', record_id)
            and hashlib.sha256(record_id.encode()).hexdigest() == CACHE_SHA256)


def check_cache(record_id):
    # Pin the inspected client and the one reviewed ID. No prefix matches or alternate builders.
    version = host.command(['docker', '--context', 'default', 'buildx', 'version'])
    if not re.search(r'\bv0\.37\.1\b', version):
        return False
    preview = schema.cache_preview(record_id)
    return (preview['status'] == 'ESTIMATE_ONLY'
            and preview.get('selected_private_regular_7d_bytes') == CACHE_ESTIMATE)


def reclaim(record_id, result):
    filters = schema.cache_filters(record_id)
    result.update(step='CACHE', cache='UNCONFIRMED')
    try:
        host.command([*BUILDX, 'prune', '--force', *filters, '--filter', 'until=168h'])
        remaining = host.command([*BUILDX, 'du', '--format=json', *filters])
        result['cache'] = 'STILL_PRESENT' if remaining else 'REMOVED'
    finally:
        # Even a lost client reply can follow a completed deletion. Never retry.
        after = result['after'] = forecast()
        result['space_change_bytes'] = after['available_bytes'] - result['before']['available_bytes']
        host.save(JOB / 'storage.json', result)


def can_reclaim(space):
    return (space['status'] == 'INSUFFICIENT_SPACE' and space['shortfall_inodes'] == 0
            and 0 < space['shortfall_bytes'] <= CACHE_ESTIMATE)


def start(record_id=None):
    result = {'status': 'BLOCKED', 'step': 'OPERATOR', 'cache': 'SKIPPED', 'scope': 'BOUNDED_OFFLINE_ONLY',
              'daily_paper_resumed': False, 'live_enabled': False, 'full_release_qualified': False}
    if os.geteuid() != 0 or Path.cwd() != schema.CHECKOUT:
        return result
    if record_id is not None and not approved_id(record_id):
        return dict(result, step='UNAPPROVED_RECORD')
    try:
        schema.private(schema.STAGE, True)
        if JOB.exists():
            return dict(result, status='ALREADY_CLAIMED', step='INSPECT_SAVED_HANDOFF')
        result['step'] = 'PREFLIGHT'
        result['helper'] = candidate.source_identity(ROOT)
        with locked(schema.provider.LOCK), locked(host.LOCK):
            check_host()
            result['step'] = 'MAINTENANCE'
            if not maintenance_clear():
                return result
            result['step'] = 'STORAGE'
            before = result['before'] = forecast()
            if before['status'] != 'SCENARIO_FITS':
                if not record_id or not can_reclaim(before):
                    return result
                result['step'] = 'CACHE_CHECK'
                if not check_cache(record_id):
                    return result
                # Space can change while the builder is answering.
                before = result['before'] = forecast()
                if before['status'] != 'SCENARIO_FITS' and not can_reclaim(before):
                    return result
            reserve(result)
            if before['status'] != 'SCENARIO_FITS':
                reclaim(record_id, result)
                if result['cache'] != 'REMOVED':
                    return result
                result['step'] = 'STORAGE_AFTER_CACHE'
                if result['after']['status'] != 'SCENARIO_FITS':
                    return result
                result['step'] = 'MAINTENANCE'
                if not maintenance_clear():
                    return result
        # The worker acquires its own nonblocking lock and checks the forecast
        # again before every stage. Do not launch while holding its lock.
        result['step'] = 'CANDIDATE'
        launch = candidate.start(schema.CHECKOUT, runtime_checkout=schema.STAGE / 'source',
                                 image_id=schema.PIN['image_id'], storage_profile='row-checkpoint-v1')
        result.update(launch)
        host.save(JOB / 'launch.json', result)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        result['error_class'] = type(exc).__name__
        if result['step'] == 'CANDIDATE':
            result['status'] = 'HANDOFF_UNCONFIRMED'
    return result


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    actions = parser.add_subparsers(dest='action', required=True)
    actions.add_parser('start', allow_abbrev=False).add_argument('--approved-cache-record')
    actions.add_parser('inspect-cache', allow_abbrev=False).add_argument('record')
    args = parser.parse_args()
    report = inspect_cache(args.record) if args.action == 'inspect-cache' else start(args.approved_cache_record)
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report['status'] in ('STARTED', 'INSPECTED') else 1)
