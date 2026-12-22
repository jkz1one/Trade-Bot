#!/usr/bin/env python3
"""One guarded handoff to the existing pinned offline candidate. Never resume PAPER."""

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('schema', ROOT / 'scripts/paper-schema-provider.py')
schema = importlib.util.module_from_spec(spec)
spec.loader.exec_module(schema)
host, candidate = schema.host, schema.provider.candidate
locked = schema.provider.preflight.locked
JOB = schema.STAGE / 'bounded-1222'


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


def start():
    result = {'status': 'BLOCKED', 'step': 'OPERATOR', 'scope': 'BOUNDED_OFFLINE_ONLY',
              'daily_paper_resumed': False, 'live_enabled': False, 'full_release_qualified': False}
    if os.geteuid() != 0 or Path.cwd() != schema.CHECKOUT:
        return result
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
                return result
            reserve(result)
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
    if sys.argv[1:] != ['start']:
        raise SystemExit('EXPLICIT_START_REQUIRED')
    report = start()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report['status'] == 'STARTED' else 1)
