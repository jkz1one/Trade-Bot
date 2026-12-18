#!/usr/bin/env python3
"""Read-only Linux inventory. Only the constant-time space forecast is used at launch."""

import argparse
import json
import os
import re
import stat
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

EVIDENCE = Path('/var/lib/trade-bot-paper-soak')
MIB = 1024**2
# Planning allowances for the pinned offline candidate, independent of capital,
# not reservations or observed upper bounds. See PAPER_STORAGE_20261217.md.
GROWTH_MIB = {'history-recovery': 3584, 'entry': 512, 'entry-repeat': 1536}
# The separate follow controller can retain a report, full soak, copied
# migration and deferred provider evidence. Never add these to a candidate.
FOLLOW_MIB = {'reporting': 512, 'duration': 3072, 'release': 1536, 'provider': 512}
OVERHEAD_MIB = 512
RESERVE_MIB = 2048
JOB_INODES = 8192
RESERVE_INODES = 16384


def forecast(directory, stage='history-recovery'):
    """Assume no reclaimed space. Exclude root-reserved blocks and inodes."""
    plan = FOLLOW_MIB if stage in FOLLOW_MIB else GROWTH_MIB
    stages = list(plan)
    remaining = stages[stages.index(stage):]
    growth = (sum(plan[name] for name in remaining) + OVERHEAD_MIB) * MIB
    reserve = RESERVE_MIB * MIB
    fs = os.statvfs(directory)
    if (fs.f_frsize <= 0 or fs.f_blocks <= 0 or fs.f_files <= 0
            or not 0 <= fs.f_bavail <= fs.f_bfree <= fs.f_blocks
            or not 0 <= fs.f_favail <= fs.f_ffree <= fs.f_files):
        raise ValueError('PAPER_STORAGE_COUNTERS_UNAVAILABLE')
    free = fs.f_bavail * fs.f_frsize
    fits = free >= growth + reserve and fs.f_favail >= JOB_INODES + RESERVE_INODES
    return {'observed_at': datetime.now(UTC).isoformat(), 'stage': stage,
            'status': 'SCENARIO_FITS' if fits else 'INSUFFICIENT_SPACE',
            'available_bytes': free, 'available_inodes': fs.f_favail,
            'planned_growth_bytes': growth, 'planned_inodes': JOB_INODES,
            'projected_available_bytes': free - growth,
            'projected_available_inodes': fs.f_favail - JOB_INODES,
            'reserve_bytes': reserve, 'reserve_inodes': RESERVE_INODES}


# Only read known top-level JSON receipts. Never open accounts, databases,
# credential files, logs, working trees or Docker internals to find references.
PRIMARY = {'candidate': 'candidate.json', 'follow': 'follow.json', 'release-gate': 'gate.json',
           'recovery-check': 'host.json', 'offline-soak': 'host.json', 'provider': 'provider.json',
           'preflight': 'preflight.json', 'publisher-replay': 'replay.json', 'image-check': 'check.json',
           'maintenance-check': 'check.json', 'migration-check': 'check.json'}
JOB = re.compile(r'trade-bot-([a-z-]+)-(?:[a-f0-9]{12}-)?[a-z0-9_]{8}')
CANDIDATE = re.compile(r'trade-bot-candidate-[a-z0-9_]{8}')
BYTECODE = re.compile(r'source/scripts/__pycache__/(paper-[a-z0-9-]+)\.cpython-[0-9]{2,3}\.pyc')
MAX_ENTRIES = 250_000
MAX_DEPTH = 24
MAX_RECEIPT = 512 * 1024
SCAN_SECONDS = 30
DIR_FLAGS = os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW


def _mount(fd):
    for line in Path(f'/proc/self/fdinfo/{fd}').read_text().splitlines():
        if line.startswith('mnt_id:'):
            return int(line.split()[1])
    raise ValueError('MOUNT_ID_UNAVAILABLE')


def _identity(info):
    return info.st_dev, info.st_ino, info.st_mtime_ns, info.st_ctime_ns


def _unique_object(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError('DUPLICATE_METADATA_KEY')
    return value


def _receipt(parent, name, info, mount):
    if (info.st_size > MAX_RECEIPT or info.st_nlink != 1
            or info.st_uid != os.geteuid() or info.st_mode & 0o022):
        raise ValueError('UNSAFE_RECEIPT')
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    with os.fdopen(fd, 'rb') as stream:
        if _mount(fd) != mount or _identity(os.fstat(fd)) != _identity(info):
            raise ValueError('RECEIPT_CHANGED')
        raw = stream.read(MAX_RECEIPT + 1)
        if len(raw) != info.st_size or _identity(os.fstat(fd)) != _identity(info):
            raise ValueError('RECEIPT_CHANGED')
    value = json.loads(raw, object_pairs_hook=_unique_object)
    if not isinstance(value, dict):
        raise ValueError('INVALID_RECEIPT')
    return value


def inventory(root, *, details=False):
    """Identify *review* candidates only. Never authorize removal based on this scan."""
    root = Path(root)
    if not root.is_absolute() or root.resolve(strict=True) != root:
        raise ValueError('CANONICAL_EVIDENCE_DIRECTORY_REQUIRED')
    start = time.monotonic()
    jobs = {}
    refs = set()
    path_refs = set()
    reference = re.compile(re.escape(str(root)) + r'/(trade-bot-[a-z0-9_-]{1,96})(?=[/"])')
    seen = set()
    sources = set()
    caches = []
    issues = Counter()
    scanned = 0

    def visit(fd, depth, job, rel):
        nonlocal scanned
        before = os.fstat(fd)
        if _mount(fd) != mount:
            issues['mount_boundary'] += 1
            return
        with os.scandir(fd) as entries:
            for entry in entries:
                scanned += 1
                if scanned > MAX_ENTRIES or time.monotonic() - start > SCAN_SECONDS:
                    raise TimeoutError('STORAGE_SCAN_BOUND')
                name = entry.name
                key = name if depth == 0 else job
                child = '' if depth == 0 else (rel + '/' if rel else '') + name
                item = jobs.setdefault(key, {'allocated_bytes': 0, 'inodes': 0, 'log_bytes': 0,
                                              'hold': 'UNCLASSIFIED'})
                try:
                    info = entry.stat(follow_symlinks=False)
                    if (info.st_dev != device or stat.S_ISLNK(info.st_mode)
                            or not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode))):
                        issues['skipped_link_mount_or_special'] += 1
                        continue
                    identity = (info.st_dev, info.st_ino)
                    if identity in seen:
                        issues['shared_inode'] += 1
                        continue
                    seen.add(identity)
                    item['allocated_bytes'] += info.st_blocks * 512
                    item['inodes'] += 1
                    if stat.S_ISDIR(info.st_mode):
                        if depth >= MAX_DEPTH:
                            issues['depth_limit'] += 1
                            continue
                        nested = os.open(name, DIR_FLAGS, dir_fd=fd)
                        try:
                            if _identity(os.fstat(nested)) != _identity(info):
                                raise ValueError('DIRECTORY_CHANGED')
                            visit(nested, depth + 1, key, child)
                        finally:
                            os.close(nested)
                        continue
                    if info.st_nlink != 1:
                        issues['shared_inode'] += 1
                    if name.endswith('.log'):
                        item['log_bytes'] += info.st_blocks * 512
                    job_match = JOB.fullmatch(key) if depth == 1 else None
                    primary = PRIMARY.get(job_match[1]) if job_match else None
                    if primary and name in (primary, 'manifest.json'):
                        receipt = _receipt(fd, name, info, mount)
                        encoded = json.dumps(receipt)
                        refs.update(m[0] for m in JOB.finditer(encoded) if m[0] != key)
                        path_refs.update(reference.findall(encoded))
                        if name == primary:
                            item['hold'] = 'RETAINED_EVIDENCE'
                        if name == 'candidate.json' and CANDIDATE.fullmatch(key):
                            if (receipt.get('version') == 'paper-candidate-check-v1'
                                    and receipt.get('unit') == key + '.service'
                                    and receipt.get('status') == 'BOUNDED_CHECKS_PASSED'):
                                item['finished_candidate'] = True
                            else:
                                item['hold'] = 'ACTIVE_FAILED_OR_UNVERIFIED'
                    if depth == 3 and rel == 'source/scripts' and name.endswith('.py'):
                        sources.add((key, name))
                    match = BYTECODE.fullmatch(child)
                    if match and info.st_nlink == 1 and info.st_uid == os.geteuid():
                        caches.append((key, match[1] + '.py', child, info.st_blocks * 512))
                except TimeoutError:
                    raise
                except (OSError, ValueError, RecursionError):
                    issues['unreadable_or_changed'] += 1
        if _identity(os.fstat(fd)) != _identity(before):
            issues['directory_changed'] += 1

    fd = os.open(root, DIR_FLAGS)
    try:
        top = os.fstat(fd)
        if top.st_uid != os.geteuid() or top.st_mode & 0o077:
            raise ValueError('PRIVATE_EVIDENCE_DIRECTORY_REQUIRED')
        device, mount = top.st_dev, _mount(fd)
        visit(fd, 0, None, '')
    finally:
        os.close(fd)
    if path_refs.difference(jobs):
        issues['missing_reference'] += len(path_refs.difference(jobs))
    for key, item in jobs.items():
        if key in refs and item['hold'] != 'UNCLASSIFIED':
            item['hold'] = 'REFERENCED'
    # A missing receipt or unrecognized directory could hide another reference.
    if any(item['hold'] == 'UNCLASSIFIED' for item in jobs.values()):
        issues['unknown_root_item'] += 1
    review = [] if issues else [
        {'path': key + '/' + path, 'allocated_bytes': size}
        for key, source, path, size in caches
        if jobs[key].get('finished_candidate') and key not in refs and (key, source) in sources]
    result = {'mode': 'DRY_RUN', 'status': 'INCOMPLETE' if issues else 'SCANNED',
              'entries': scanned, 'issues': dict(issues),
              'allocated_bytes': sum(item['allocated_bytes'] for item in jobs.values()),
              'log_bytes': sum(item['log_bytes'] for item in jobs.values()),
              'unique_inodes': len(seen), 'holds': dict(Counter(v['hold'] for v in jobs.values())),
              'derived_cache_review_count': len(review), 'reclaimable_bytes': 0,
              'docker_layers': 'EXCLUDED', 'forecast': forecast(root)}
    if details:
        result['jobs'] = {key: value for key, value in jobs.items() if JOB.fullmatch(key)}
        result['review_only'] = review
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--details', action='store_true')
    mode.add_argument('--forecast', choices=(*GROWTH_MIB, *FOLLOW_MIB),
                      help='Only sample available space and inodes for this stage and remaining work')
    args = parser.parse_args()
    if args.forecast:
        try:
            value = forecast(EVIDENCE, args.forecast)
        except (OSError, ValueError) as exc:
            value = {'stage': args.forecast, 'observed_at': datetime.now(UTC).isoformat(),
                     'status': 'UNAVAILABLE', 'error_class': type(exc).__name__}
        print(json.dumps(value, sort_keys=True))
        return 0 if value['status'] == 'SCENARIO_FITS' else 1
    try:
        os.nice(10)
        value = inventory(EVIDENCE, details=args.details)
    except (OSError, ValueError, RecursionError) as exc:
        value = {'status': 'INCOMPLETE', 'mode': 'DRY_RUN', 'error_class': type(exc).__name__,
                 'reclaimable_bytes': 0}
    print(json.dumps(value, sort_keys=True))
    return 0 if value['status'] == 'SCANNED' and value['forecast']['status'] == 'SCENARIO_FITS' else 1


if __name__ == '__main__':
    raise SystemExit(main())
