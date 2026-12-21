#!/usr/bin/env python3
"""One separately authorized DEGEN input observation on the replayed image.

This administrative helper cannot qualify a release, install it or resume PAPER.
The detached provider worker retains its original limits and session checks.
"""
import argparse
import importlib.util
import json
import os
import re
import stat
import subprocess
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('provider', ROOT / 'scripts/paper-provider-check.py')
provider = importlib.util.module_from_spec(spec)
spec.loader.exec_module(provider)
host = provider.host
load = provider.preflight.module
private = provider.connected.private
PIN = json.loads((ROOT / 'docs/PAPER_SCHEMA_REPLAY_HOST_20261221.json').read_bytes())
CHECKOUT = Path('/opt/trade-bot-dashboard')
STAGE = Path('/root/paper-schema-1221')
JOB = STAGE / 'diagnostic'
NY = ZoneInfo('America/New_York')
DATES = ('2026-12-21', '2026-12-22')


def session():
    now = datetime.now(NY)
    day = now.date().isoformat()
    return day if day in DATES and (10, 5) <= (now.hour, now.minute) < (15, 45) else None


def read(path):
    private(path.parent, True)
    private(path)
    return json.loads(path.read_bytes())


def precheck():
    if os.geteuid() != 0 or Path.cwd() != CHECKOUT:
        return 'OPERATOR_REQUIRED'
    private(STAGE, True)
    receipt = read(STAGE / 'build/check.json')
    if (host.digest(receipt) != host.digest(PIN) or receipt['status'] != 'OFFLINE_SCHEMA_PLAN_VERIFIED'
            or provider.candidate.source_identity(STAGE / 'source') != PIN['release']):
        return 'REPLAY_MISMATCH'
    if load('paper-access-review').review()['status'] != 'LOCAL_CHECKS_MATCHED':
        return 'LOCAL_REVIEW_REQUIRED'
    if provider.candidate.pinned_storage(host.EVIDENCE, 'provider')['status'] != 'SCENARIO_FITS':
        return 'PROVIDER_STORAGE_REQUIRED'
    window = load('paper-follow').upgrade_window()
    if window['next_upgrade_usec'] - window['observed_usec'] <= (provider.CONTROLLER_SECONDS + 120) * 10**6:
        return 'MAINTENANCE_CONFLICT'
    return None


def launch():
    target = session()
    if not target:
        return 'OUTSIDE_DIAGNOSTIC_WINDOW'
    reason = precheck()
    if reason:
        return reason
    # mkdir is exclusive even across simultaneous SSH clients. The claim
    # remains consumed if the caller loses the service acknowledgement.
    try:
        JOB.mkdir(mode=0o700)
    except FileExistsError:
        return None
    fd = os.open(STAGE, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    claim = dict(session=target, helper=provider.candidate.source_identity(ROOT),
                 image_id=PIN['image_id'], release=PIN['release'])
    host.save(JOB / 'claim.json', claim)
    if session() != target:
        return 'OUTSIDE_DIAGNOSTIC_WINDOW'
    started = provider.start(CHECKOUT, target, runtime_checkout=STAGE / 'source', image_id=PIN['image_id'])
    host.save(JOB / 'launch.json', {'directory': started['evidence_directory'], 'status': started['status']})
    return None


def observe(wait):
    private(JOB, True)
    if not (JOB / 'launch.json').exists():
        return {'status': 'HANDOFF_UNCONFIRMED'}
    claim = read(JOB / 'claim.json')
    path = Path(read(JOB / 'launch.json')['directory'])
    if (path.parent != host.EVIDENCE or not re.fullmatch('trade-bot-provider-[a-z0-9_]{8}', path.name)
            or claim['session'] not in DATES or claim['helper'] != provider.candidate.source_identity(ROOT)
            or any(claim[k] != PIN[k] for k in ('image_id', 'release'))):
        raise ValueError('Unexpected provider handoff')
    private(path, True)
    deadline = time.monotonic() + provider.CONTROLLER_SECONDS + 30
    while True:
        data = provider.status(path)
        if (data['harness_release'] != claim['helper'] or data['target_session'] != claim['session']
                or data['checkout'] != str(CHECKOUT) or any(data[k] != PIN[k] for k in ('image_id', 'release'))):
            raise ValueError('Unexpected provider evidence')
        if not wait or data['status'] not in ('CREATED', 'RUNNING') or time.monotonic() >= deadline:
            break
        time.sleep(5)
    result = {k: data[k] for k in (
        'status', 'target_session', 'active_stage', 'metadata_requests', 'model_authentication',
        'model_calls', 'orders_submitted', 'owner_modified', 'live_enabled', 'daily_paper_resumed',
        'structured_response_capability', 'sustained_freshness', 'historical_observation_verified',
        'verification_error_class', 'error_class') if k in data}
    result['evidence_directory'] = str(path)
    if data['status'] == provider.SUCCESS:
        if data.get('historical_observation_verified') is not True:
            raise ValueError('Unverified observation')
        result.update({k: data['proof'][k] for k in ('strategy', 'symbols', 'verified_samples',
                                                    'requested_tool_calls', 'last_checked_at')})
    else:
        # Share only the existing bounded error vocabulary, never raw data.
        result.update(load('paper-r3-provider').failure_details(data))
        if result.get('failure_stage') == 'VALIDATE_PLAN':
            failure = data['last_stage_result']['failure']
            for key in ('schema_sha256', 'schema_contract_sha256'):
                value = failure.get(key)
                if isinstance(value, str) and re.fullmatch('[a-f0-9]{64}', value):
                    result[key] = value
    return result


def storage():
    # Count regular package archives with one hard link on the evidence device.
    # No content reads, account or evidence scans, or credit for possible cleanup.
    f = provider.candidate.pinned_storage(host.EVIDENCE, 'history-recovery')
    result = {'forecast': f['status'], 'available_bytes': f['available_bytes'],
              'shortfall_bytes': max(0, f['reserve_bytes'] - f['projected_available_bytes']),
              'shortfall_inodes': max(0, f['reserve_inodes'] - f['projected_available_inodes'])}
    try:
        device = host.EVIDENCE.stat().st_dev
        total = 0
        with os.scandir('/var/cache/apt/archives') as entries:
            for i, entry in enumerate(entries):
                if i >= 10000:
                    raise ValueError('Scan limit')
                if entry.name.endswith('.deb'):
                    s = entry.stat(follow_symlinks=False)
                    if stat.S_ISREG(s.st_mode) and s.st_nlink == 1 and s.st_dev == device:
                        total += s.st_blocks * 512
        result['apt_archive_bytes'] = total
    except (OSError, ValueError):
        result['apt_archive_bytes'] = None
    result['docker_build_cache'] = None
    try:
        raw = subprocess.run(['docker', 'system', 'df', '--format', '{{.Type}}|{{.Size}}|{{.Reclaimable}}'],
                             capture_output=True, timeout=15, text=True, check=True).stdout
        for line in raw.splitlines():
            if re.fullmatch(r'Build Cache\|[0-9.]+[kKMGT]?B\|[0-9.]+[kKMGT]?B( \(\d+%\))?', line):
                _, size, estimate = line.split('|')
                result['docker_build_cache'] = {'size': size, 'docker_estimate': estimate}
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return result


def run(action):
    if action == 'storage':
        result = {'status': 'STORAGE_ONLY'}
    elif JOB.exists():
        result = observe(action == 'authorize-once')
    elif action == 'status':
        result = {'status': 'NOT_REQUESTED'}
    else:
        reason = launch()
        result = {'status': 'BLOCKED', 'reason': reason} if reason else observe(True)
    if result['status'] not in ('CREATED', 'RUNNING', 'HANDOFF_UNCONFIRMED'):
        try:
            result['candidate_storage'] = storage()
        except (OSError, ValueError):
            result['candidate_storage'] = {'forecast': 'UNAVAILABLE'}
    return result


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('authorize-once', 'status', 'storage'))
    args = parser.parse_args()
    try:
        report = run(args.action)
    except Exception as exc:  # Public output excludes subprocess text, provider data and paths to secrets.
        report = {'status': 'HANDOFF_UNCONFIRMED' if JOB.exists() else 'BLOCKED',
                  'error_class': type(exc).__name__}
    print(json.dumps(dict(report, scope='INPUT_DIAGNOSTIC_ONLY', full_release_qualified=False,
                          installation_started=False, trading_ready=False), indent=2))
    raise SystemExit(0 if report['status'] in (provider.SUCCESS, 'STORAGE_ONLY', 'CREATED', 'RUNNING') else 1)
