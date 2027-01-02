#!/usr/bin/env python3
"""Guard the pinned offline handoff and inspect its results. Never resume PAPER."""

import argparse
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import time
from graphlib import TopologicalSorter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('schema', ROOT / 'scripts/paper-schema-provider.py')
schema = importlib.util.module_from_spec(spec)
spec.loader.exec_module(schema)
host, candidate = schema.host, schema.provider.candidate
locked = schema.provider.preflight.locked
PRIOR_JOB = schema.STAGE / 'bounded-1222'
JOB = schema.STAGE / 'bounded-1222-group'
OBSERVATIONS = json.loads((ROOT / 'docs/PAPER_MAPPING_HOST_20261222.json').read_bytes())
PASSED = json.loads((ROOT / 'docs/PAPER_SCHEMA_PASSED_HOST_20261222.json').read_bytes())
INSPECTED = OBSERVATIONS['cache_inspection']
GROUP_SHA256 = INSPECTED['cache']['group_sha256']
CACHE_SHA256 = '56484cb3c9c20410eeb918bc8cec95815bb53bb05f772d0737ccdbdb570bfd97'
CACHE_ESTIMATE = INSPECTED['cache']['group_estimate_bytes']
BUILDX = ('docker', '--context', 'default', 'buildx', '--builder', 'default')


def maintenance_clear():
    window = schema.load('paper-follow').upgrade_window()
    remaining = window['next_upgrade_usec'] - window['observed_usec']
    return remaining > (candidate.CONTROLLER_TIMEOUT_SECONDS + 120) * 1_000_000


def forecast(stage='history-recovery'):
    return shortfall(candidate.pinned_storage(host.EVIDENCE, stage))


def shortfall(space):
    return {'status': space['status'], 'available_bytes': space['available_bytes'],
            'shortfall_bytes': max(0, space['reserve_bytes'] - space['projected_available_bytes']),
            'shortfall_inodes': max(0, space['reserve_inodes'] - space['projected_available_inodes'])}


def check_host(runtime=None):
    schema.private(host.EVIDENCE, True)
    receipt = schema.read(schema.STAGE / 'build/check.json')
    if host.digest(receipt) != host.digest(schema.PIN) or receipt['status'] != 'OFFLINE_SCHEMA_PLAN_VERIFIED':
        raise ValueError('REPLAY_RECEIPT_CHANGED')
    artifact = candidate.recovery.pinned_runtime(host, runtime or schema.STAGE / 'source', schema.PIN['image_id'])
    if any(artifact[k] != schema.PIN[k] for k in ('release', 'image_id')):
        raise ValueError('RUNTIME_CHANGED')
    host.command(['git', '-C', str(ROOT), 'merge-base', '--is-ancestor',
                  candidate.source_identity(schema.CHECKOUT), artifact['release']])
    host.idle(schema.CHECKOUT)
    host.resources.require_capacity(host.resources.PAPER)


def reserve(record, job):
    # Persist the one-off reservation before the first irreversible action.
    job.mkdir(mode=0o700)
    fd = os.open(job.parent, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    host.save(job / 'claim.json', {**record, 'status': 'CLAIMED'})


def stopped_before_launch():
    prior = OBSERVATIONS['storage_stop']
    claim = {k: prior[k] for k in ('before', 'helper', 'scope', 'daily_paper_resumed',
                                   'live_enabled', 'full_release_qualified')}
    claim.update(status='CLAIMED', step='CACHE_CHECK', cache='SKIPPED')
    return (host.digest(schema.read(PRIOR_JOB / 'storage.json')) == host.digest(prior)
            and host.digest(schema.read(PRIOR_JOB / 'claim.json')) == host.digest(claim)
            and not os.path.lexists(PRIOR_JOB / 'launch.json'))


def cache_records(raw):
    parents, eligible = {}, {}
    cutoff = schema.now().timestamp() - 7 * 86400
    for line in raw.splitlines():
        row = json.loads(line)
        key, links = row['ID'], row['Parents']
        if links is None:
            links = []
        if (not isinstance(key, str) or not key or key in parents or not isinstance(links, list)
                or any(not isinstance(p, str) or not p for p in links)):
            raise ValueError('Invalid cache graph')
        parents[key] = set(links)
        if (re.fullmatch('[a-z0-9]{25}', key) and row['Type'] == 'regular' and row['Shared'] is False
                and row['Mutable'] is False and row['Reclaimable'] is True and schema.cache_age_ok(row, cutoff)):
            eligible[key] = schema.cache_size(row['Size'])
    if not parents:
        raise ValueError('Empty cache graph')
    return parents, eligible


def fingerprint(group, parents, eligible):
    return host.digest([(key, sorted(parents[key]), eligible[key]) for key in sorted(group)])


def cache_graph(raw):
    parents, eligible = cache_records(raw)
    order = list(TopologicalSorter(parents).static_order())
    # graphlib automatically creates nodes for unknown parents.
    if len(order) != len(parents):
        raise ValueError('Unknown cache parent')
    return parents, eligible, order


def cache_dependencies(raw, record_id):
    """Keep every edge in the full listing. Only the summary is safe to print."""
    parents, eligible, order = cache_graph(raw)
    group, referenced = set(), set()
    # Parent-first order lets us follow fan-out and merge edges in one pass.
    for key in order:
        referenced.update(parents[key])
        if key == record_id or not parents[key].isdisjoint(group):
            group.add(key)
    leaves = [size for key, size in eligible.items() if key not in referenced and key not in group]
    summary = {'target_present': record_id in parents, 'target_estimate_bytes': eligible.get(record_id),
               'direct_dependents': sum(record_id in links for links in parents.values()),
               'total_dependents': len(group - {record_id}),
               'outside_policy': len(group - eligible.keys()),
               'independent_leaf_max_bytes': max(leaves, default=0),
               'independent_leaf_total_bytes': sum(leaves), 'private_7d_bytes': sum(eligible.values())}
    if group and not summary['outside_policy']:
        summary.update(group_estimate_bytes=sum(eligible[k] for k in group),
                       group_sha256=fingerprint(group, parents, eligible))
    return summary, sorted(group)


def reporting_group(raw):
    """Exclude every ancestor of a retained record. No credit to available storage."""
    parents, eligible, order = cache_graph(raw)
    retained = parents.keys() - eligible.keys()
    for key in reversed(order):
        if key in retained:
            retained.update(parents[key])
    group = eligible.keys() - retained
    result = {'status': 'ESTIMATE_ONLY', 'private_7d_bytes': sum(eligible.values()),
              'blocked_records': len(eligible) - len(group), 'reviewable_records': len(group),
              'reviewable_estimate_bytes': sum(eligible[key] for key in group)}
    if group:
        result['reviewable_sha256'] = fingerprint(group, parents, eligible)
    return result, sorted(group)


def reporting_cache(raw):
    return reporting_group(raw)[0]


def local_builder():
    info = host.command([*BUILDX, 'inspect'])
    driver = re.findall(r'^Driver:\s*(\S+)', info, re.MULTILINE)
    versions = re.findall(r'^BuildKit version:\s*v?(\d+\.\d+\.\d+)\b', info, re.MULTILINE)
    if driver != ['docker'] or len(versions) != 1:
        raise ValueError('Unexpected local builder')
    root = Path(host.command(['docker', '--context', 'default', 'info', '--format', '{{.DockerRootDir}}']))
    if not root.is_absolute() or root.stat().st_dev != host.EVIDENCE.stat().st_dev:
        raise ValueError('Different storage device')
    return versions[0]


def disk_usage(*filters):
    return host.command([*BUILDX, 'du', '--format=json', *filters])


def inspect_cache(record_id):
    """Read the stopped receipt and Docker metadata only. Never reserve or launch."""
    result = {'status': 'INSPECTION_UNVERIFIED', 'step': 'RECEIPT', 'live_enabled': False}
    if os.geteuid() != 0 or Path.cwd() != schema.CHECKOUT or not approved_id(record_id):
        return result
    try:
        schema.private(schema.STAGE, True)
        if not stopped_before_launch():
            return result
        result['step'] = 'BUILDER'
        result['buildkit'] = local_builder()
        result['step'] = 'DEPENDENCIES'
        result['cache'], _ = cache_dependencies(disk_usage(), record_id)
        result['storage'] = forecast()
        result.update(status='INSPECTED', step='COMPLETE')
    except (OSError, ValueError, KeyError, AttributeError, TypeError, OverflowError, subprocess.SubprocessError) as exc:
        result['error_class'] = type(exc).__name__
    return result


def reporting_preview(*, inspect=True):
    """Reverify the retained candidate before measuring the next stage. Read only."""
    result = {'status': 'INSPECTION_UNVERIFIED', 'step': 'CANDIDATE'}
    if os.geteuid() != 0 or Path.cwd() != schema.CHECKOUT:
        return result
    try:
        launch = OBSERVATIONS['candidate_launch']
        output = host.EVIDENCE / launch['candidate']
        schema.private(host.EVIDENCE, True)
        schema.private(output, True)
        schema.private(output / 'candidate.json')
        current = candidate.summary(candidate.status(output))
        if current['status'] != 'BOUNDED_CHECKS_PASSED':
            state = 'CANDIDATE_PENDING' if current['status'] in ('CREATED', 'RUNNING') else 'CANDIDATE_NOT_PASSED'
            return dict(result, status=state, candidate=current)
        expected = {'release': schema.PIN['release'], 'image_id': schema.PIN['image_id'],
                    'created_at': OBSERVATIONS['candidate_running']['created_at'],
                    'harness_release': launch['harness_release'], 'checkout': str(schema.CHECKOUT),
                    'runtime_checkout': str(output / 'runtime'), 'artifact_selection': 'PINNED_IMAGE',
                    'storage_profile': 'row-checkpoint-v1'}
        if any(current.get(k) != v for k, v in expected.items()):
            return dict(result, reason='CANDIDATE_BINDING_CHANGED')
        result.update(candidate=current, step='STORAGE')
        sample = candidate.pinned_storage(host.EVIDENCE, 'reporting')
        if sample['stage'] != 'reporting':
            raise ValueError('Wrong forecast')
        space = result['reporting'] = sample | shortfall(sample)
        if (inspect and space['status'] == 'INSUFFICIENT_SPACE' and space['shortfall_bytes']
                and not space['shortfall_inodes']):
            result['step'] = 'DEPENDENCIES'
            require_builder()
            result['cache'] = reporting_cache(disk_usage())
        result.update(status=space['status'], step='COMPLETE')
    except (OSError, ValueError, KeyError, AttributeError, TypeError, OverflowError, subprocess.SubprocessError) as exc:
        result['error_class'] = type(exc).__name__
    return result


def approved_id(record_id):
    return (isinstance(record_id, str) and re.fullmatch('[a-z0-9]{25}', record_id)
            and hashlib.sha256(record_id.encode()).hexdigest() == CACHE_SHA256)


def require_builder():
    version = host.command(['docker', '--context', 'default', 'buildx', 'version'])
    if not re.search(r'\bv0\.37\.1\b', version) or local_builder() != INSPECTED['buildkit']:
        raise ValueError('Builder changed')


def checked_selector(record_id):
    require_builder()
    summary, ids = cache_dependencies(disk_usage(), record_id)
    if (len(ids) != 5 or summary.get('group_sha256') != GROUP_SHA256
            or summary.get('group_estimate_bytes') != CACHE_ESTIMATE):
        raise ValueError('Group changed')
    return exact_selector(ids, GROUP_SHA256)


def exact_selector(ids, expected):
    # Only eligible 25-character alphanumeric IDs can contribute to the digest.
    selector = 'id~=^(' + '|'.join(ids) + ')$'
    # Filtered rows may point outside the selection. Match their original edges
    # without treating this second listing as a self-contained graph.
    parents, eligible = cache_records(disk_usage('--filter', selector, '--filter', 'type=regular'))
    if sorted(parents) != ids or sorted(eligible) != ids or fingerprint(ids, parents, eligible) != expected:
        raise ValueError('Selector mismatch')
    return selector


def reclaim(selector, result, job, stage):
    result.update(step='CACHE', cache='UNCONFIRMED')
    try:
        host.command([*BUILDX, 'prune', '--force', '--filter', selector,
                      '--filter', 'type=regular', '--filter', 'until=168h'])
        # Never hide survivors behind an age, type or eligibility filter.
        remaining = disk_usage('--filter', selector)
        result['remaining_records'] = len(remaining.splitlines())
        result['cache'] = 'STILL_PRESENT' if remaining else 'REMOVED'
    finally:
        # Even a lost client reply can follow a completed deletion. Never retry.
        after = forecast(stage)
        if result['cache'] == 'REMOVED' and after['status'] == 'INSUFFICIENT_SPACE':
            # A snapshot can disappear before its blocks are released.
            time.sleep(3)
            after = forecast(stage)
        result['after'] = after
        result['space_change_bytes'] = after['available_bytes'] - result['before']['available_bytes']
        host.save(job / 'storage.json', result)


def can_reclaim(space, estimate):
    return (space['status'] == 'INSUFFICIENT_SPACE' and space['shortfall_inodes'] == 0
            and 0 < space['shortfall_bytes'] <= estimate)


def start(record_id=None):
    result = {'status': 'BLOCKED', 'step': 'OPERATOR', 'cache': 'SKIPPED', 'scope': 'BOUNDED_OFFLINE_ONLY',
              'daily_paper_resumed': False, 'live_enabled': False, 'full_release_qualified': False}
    if os.geteuid() != 0 or Path.cwd() != schema.CHECKOUT:
        return result
    if record_id is not None and not approved_id(record_id):
        return dict(result, step='UNAPPROVED_RECORD')
    try:
        schema.private(schema.STAGE, True)
        if os.path.lexists(JOB):
            return dict(result, status='ALREADY_CLAIMED', step='INSPECT_SAVED_HANDOFF')
        result['step'] = 'PREFLIGHT'
        result['helper'] = candidate.source_identity(ROOT)
        with locked(schema.provider.LOCK), locked(host.LOCK):
            result['step'] = 'PRIOR_RECEIPT'
            if not stopped_before_launch():
                return result
            result['step'] = 'PREFLIGHT'
            check_host()
            result['step'] = 'MAINTENANCE'
            if not maintenance_clear():
                return result
            result['step'] = 'STORAGE'
            before = result['before'] = forecast()
            if before['status'] != 'SCENARIO_FITS':
                if not record_id or not can_reclaim(before, CACHE_ESTIMATE):
                    return result
                result['step'] = 'CACHE_CHECK'
                selector = checked_selector(record_id)
                result['group_sha256'] = GROUP_SHA256
                result['step'] = 'MAINTENANCE'
                if not maintenance_clear():
                    return result
                result['step'] = 'STORAGE'
                # Space can change while the builder is answering.
                before = result['before'] = forecast()
                if before['status'] != 'SCENARIO_FITS' and not can_reclaim(before, CACHE_ESTIMATE):
                    return result
            reserve(result, JOB)
            if before['status'] != 'SCENARIO_FITS':
                reclaim(selector, result, JOB, 'history-recovery')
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
    except (OSError, ValueError, KeyError, AttributeError, TypeError, OverflowError, subprocess.SubprocessError) as exc:
        result['error_class'] = type(exc).__name__
        if result['step'] == 'CANDIDATE':
            result['status'] = 'HANDOFF_UNCONFIRMED'
    return result


def verified_reporting_space(run):
    expected = PASSED['candidate']
    schema.private(run, True)
    launch = schema.read(JOB / 'launch.json')
    if (launch['status'] != 'STARTED' or launch['evidence_directory'] != str(run)
            or any((run / name).resolve(strict=True) != run / name for name in ('source', 'runtime'))
            or candidate.source_identity(run / 'source') != expected['harness_release']):
        raise ValueError('CANDIDATE_CHANGED')
    check_host(run / 'runtime')
    preview = reporting_preview(inspect=False)
    stages = [dict(row, evidence_directory=str(host.EVIDENCE / row['evidence_directory']))
              for row in expected['verified_stages']]
    if (preview['step'] != 'COMPLETE' or preview['candidate']['status'] != 'BOUNDED_CHECKS_PASSED'
            or preview['candidate']['verified_stages'] != stages):
        raise ValueError('CANDIDATE_CHANGED')
    return preview['reporting']


def advance_offline():
    """After the recorded partial cleanup, use measured capacity only. Never prune."""
    result = {'status': 'BLOCKED', 'step': 'OPERATOR', 'offline_only': True, 'cache': 'SKIPPED',
              'daily_paper_resumed': False, 'live_enabled': False, 'full_release_qualified': False}
    if os.geteuid() != 0 or Path.cwd() != schema.CHECKOUT:
        return result
    job = schema.STAGE / 'reporting-1222'
    expected = PASSED['candidate']
    run = host.EVIDENCE / expected['candidate']
    output = host.EVIDENCE / run.name.replace('trade-bot-candidate-', 'trade-bot-follow-', 1)
    try:
        result['step'] = 'PRIOR_RECEIPTS'
        schema.private(schema.STAGE, True)
        schema.private(host.EVIDENCE, True)
        with locked(schema.provider.LOCK), locked(host.LOCK):
            if os.path.lexists(job / 'launch.json') or os.path.lexists(output):
                return dict(result, status='ALREADY_CLAIMED', step='INSPECT_SAVED_HANDOFF')
            stop = PASSED['reporting_stop']
            claim = {k: v for k, v in stop.items() if k not in ('remaining_records', 'after', 'space_change_bytes')}
            claim.update(status='CLAIMED', step='STORAGE', cache='SKIPPED')
            if (host.digest(schema.read(job / 'claim.json')) != host.digest(claim)
                    or host.digest(schema.read(job / 'storage.json')) != host.digest(stop)):
                return result
            result['step'] = 'STORAGE'
            sample = candidate.pinned_storage(host.EVIDENCE, 'reporting')
            if sample['stage'] == 'reporting' and sample['status'] == 'SCENARIO_FITS':
                result['step'] = 'CANDIDATE_PROOF'
                sample = verified_reporting_space(run)
            result.update(step='STORAGE', reporting=sample | shortfall(sample),
                          change_since_cleanup_bytes=sample['available_bytes'] - stop['after']['available_bytes'])
            if sample['stage'] != 'reporting' or sample['status'] != 'SCENARIO_FITS':
                result['shares_root_filesystem'] = host.EVIDENCE.stat().st_dev == Path('/').stat().st_dev
                return result
        # The existing controller remeasures before its exclusive claim and each worker.
        follow = schema.load('paper-follow')
        result['step'] = 'OFFLINE_FOLLOW'
        result.update(follow.start(schema.CHECKOUT, run, expected['image_id'], offline_only=True))
    except (OSError, ValueError, KeyError, AttributeError, TypeError, OverflowError, subprocess.SubprocessError) as exc:
        result['error_class'] = type(exc).__name__
        if result['step'] == 'OFFLINE_FOLLOW':
            result['status'] = 'HANDOFF_UNCONFIRMED'
    return result


def follow_offline(approval):
    """One exact cache request at most, followed only by the existing offline controller."""
    result = {'status': 'BLOCKED', 'step': 'OPERATOR', 'cache': 'SKIPPED', 'offline_only': True,
              'daily_paper_resumed': False, 'live_enabled': False, 'full_release_qualified': False}
    cache = PASSED['cache']
    if os.geteuid() != 0 or Path.cwd() != schema.CHECKOUT or approval != cache['reviewable_sha256']:
        return result
    job = schema.STAGE / 'reporting-1222'
    expected = PASSED['candidate']
    run = host.EVIDENCE / expected['candidate']
    output = host.EVIDENCE / run.name.replace('trade-bot-candidate-', 'trade-bot-follow-', 1)
    try:
        schema.private(schema.STAGE, True)
        follow = schema.load('paper-follow')
        result['helper'] = candidate.source_identity(ROOT)
        with locked(schema.provider.LOCK), locked(host.LOCK):
            if os.path.lexists(job) or os.path.lexists(output):
                return dict(result, status='ALREADY_CLAIMED', step='INSPECT_SAVED_HANDOFF')
            result['step'] = 'CANDIDATE_PROOF'
            space = verified_reporting_space(run)
            result['step'] = 'STORAGE'
            before = result['before'] = shortfall(space)
            selector = None
            estimate = cache['reviewable_estimate_bytes']
            if before['status'] != 'SCENARIO_FITS':
                if not can_reclaim(before, estimate):
                    return result
                result['step'] = 'CACHE_CHECK'
                require_builder()
                observed, ids = reporting_group(disk_usage())
                if observed != cache or len(ids) != 55:
                    return result
                selector = exact_selector(ids, approval)
                result['group_sha256'] = approval
            result['step'] = 'MAINTENANCE'
            window = follow.upgrade_window()
            if window['next_upgrade_usec'] - window['observed_usec'] <= 120_000_000:
                return result
            result['step'] = 'STORAGE'
            before = result['before'] = forecast('reporting')
            if before['status'] != 'SCENARIO_FITS' and (not selector or not can_reclaim(before, estimate)):
                return result
            reserve(result, job)
            if before['status'] != 'SCENARIO_FITS':
                reclaim(selector, result, job, 'reporting')
                if result['cache'] != 'REMOVED' or result['after']['status'] != 'SCENARIO_FITS':
                    return result
        # The existing follow owns its service, fresh forecasts and possible APT delay.
        result['step'] = 'OFFLINE_FOLLOW'
        result.update(follow.start(schema.CHECKOUT, run, expected['image_id'], offline_only=True))
        host.save(job / 'launch.json', result)
    except (OSError, ValueError, KeyError, AttributeError, TypeError, OverflowError, subprocess.SubprocessError) as exc:
        result['error_class'] = type(exc).__name__
        if result['step'] == 'OFFLINE_FOLLOW':
            result['status'] = 'HANDOFF_UNCONFIRMED'
    return result


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    actions = parser.add_subparsers(dest='action', required=True)
    actions.add_parser('start', allow_abbrev=False).add_argument('--approved-cache-group')
    actions.add_parser('inspect-cache', allow_abbrev=False).add_argument('record')
    actions.add_parser('reporting-preview', allow_abbrev=False)
    actions.add_parser('follow-offline', allow_abbrev=False).add_argument('--approved-cache-sha256', required=True)
    actions.add_parser('advance-offline', allow_abbrev=False)
    args = parser.parse_args()
    if args.action == 'start':
        report = start(args.approved_cache_group)
    elif args.action == 'inspect-cache':
        report = inspect_cache(args.record)
    elif args.action == 'advance-offline':
        report = advance_offline()
    elif args.action == 'follow-offline':
        report = follow_offline(args.approved_cache_sha256)
    else:
        report = reporting_preview()
    print(json.dumps(report, indent=2))
    success = ('STARTED', 'OFFLINE_SCHEDULED', 'INSPECTED', 'SCENARIO_FITS', 'CANDIDATE_PENDING')
    raise SystemExit(0 if report['status'] in success else 1)
