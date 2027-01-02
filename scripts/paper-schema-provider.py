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
import sys
import time
from datetime import datetime, timedelta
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
OPEN = datetime(2026, 12, 21, 15, 45, tzinfo=NY)
START = datetime(2026, 12, 22, 10, 5, tzinfo=NY)
END = START + timedelta(minutes=5)
UNIT = 'trade-bot-schema-observe-20261222'
ACCESS = json.loads((ROOT / 'docs/PAPER_ACCESS_REVIEW_HOST_20261221.json').read_bytes())


def now():
    return datetime.now(NY)


def session():
    current = now()
    day = current.date().isoformat()
    return day if day in DATES and (10, 5) <= (current.hour, current.minute) < (15, 45) else None


def read(path):
    private(path.parent, True)
    private(path)
    return json.loads(path.read_bytes())


def precheck(*, timer=False):
    if os.geteuid() != 0 or Path.cwd() != CHECKOUT:
        return 'OPERATOR_REQUIRED'
    private(STAGE, True)
    receipt = read(STAGE / 'build/check.json')
    if (host.digest(receipt) != host.digest(PIN) or receipt['status'] != 'OFFLINE_SCHEMA_PLAN_VERIFIED'
            or provider.candidate.source_identity(STAGE / 'source') != PIN['release']):
        return 'REPLAY_MISMATCH'
    access = load('paper-access-review').review()
    if timer:
        # Only the original SSH reservation has a peer. Never save or fabricate it.
        fields = ('cloud_init', 'root_password', 'market_read', 'model', 'configuration')
        if (access.get('ssh_connection') not in ('ADDRESS_POLICY_MATCHED', 'CONNECTION_CONTEXT_MISSING')
                or any(access.get(k) != ACCESS[k] for k in fields)):
            return 'LOCAL_REVIEW_REQUIRED'
    elif access['status'] != 'LOCAL_CHECKS_MATCHED':
        return 'LOCAL_REVIEW_REQUIRED'
    if provider.candidate.pinned_storage(host.EVIDENCE, 'provider')['status'] != 'SCENARIO_FITS':
        return 'PROVIDER_STORAGE_REQUIRED'
    window = load('paper-follow').upgrade_window()
    if window['next_upgrade_usec'] - window['observed_usec'] <= (provider.CONTROLLER_SECONDS + 120) * 10**6:
        return 'MAINTENANCE_CONFLICT'
    return None


def identity(target):
    return dict(session=target, helper=provider.candidate.source_identity(ROOT),
                image_id=PIN['image_id'], release=PIN['release'])


def reserve(claim):
    # Manual and scheduled requests share the same exclusive, durable claim.
    try:
        JOB.mkdir(mode=0o700)
    except FileExistsError:
        return False
    fd = os.open(STAGE, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    host.save(JOB / 'claim.json', claim)
    return True


def handoff(target):
    started = provider.start(CHECKOUT, target, runtime_checkout=STAGE / 'source', image_id=PIN['image_id'])
    host.save(JOB / 'launch.json', {'directory': started['evidence_directory'], 'status': started['status']})


def launch():
    target = session()
    if not target:
        return 'OUTSIDE_DIAGNOSTIC_WINDOW'
    reason = precheck()
    if reason:
        return reason
    if reserve(identity(target)):
        if session() != target:
            return 'OUTSIDE_DIAGNOSTIC_WINDOW'
        handoff(target)
    return None


def reservation():
    return dict(identity(DATES[1]), at=START.isoformat(), scope='ONE_INPUT_DIAGNOSTIC')


def can_schedule():
    return OPEN <= now() < START - timedelta(seconds=30)


def schedule():
    if not can_schedule():
        return 'OUTSIDE_RESERVATION_WINDOW'
    reason = precheck()
    if reason:
        return reason
    host.idle(CHECKOUT)
    provider.recovery.pinned_runtime(host, STAGE / 'source', PIN['image_id'])
    claim = reservation()
    if not can_schedule():
        return 'OUTSIDE_RESERVATION_WINDOW'
    if not reserve(claim):
        return None
    source = JOB / 'source'
    host.command(['git', '-C', str(ROOT), 'worktree', 'add', '--detach', str(source), claim['helper']])
    if provider.candidate.source_identity(source) != claim['helper'] or now() >= START:
        return 'RESERVATION_STOPPED'
    host.command(['systemd-run', '--quiet', '--collect', '--unit=' + UNIT,
                  '--on-calendar=' + START.strftime('%Y-%m-%d %H:%M:%S America/New_York'),
                  '--timer-property=AccuracySec=1s', '--property=Type=exec',
                  '--property=WorkingDirectory=' + str(CHECKOUT), '--property=Restart=no',
                  '--property=RuntimeMaxSec=300', '--property=UMask=0077', '--property=LimitCORE=0',
                  '--expand-environment=no', sys.executable, '-IB',
                  str(source / 'scripts/paper-schema-provider.py'), 'dispatch'])
    return None


def dispatch():
    # This entry point is only for the retained timer, never a second authorization.
    if ROOT != JOB / 'source' or os.geteuid() != 0 or Path.cwd() != CHECKOUT:
        return {'status': 'BLOCKED', 'reason': 'RETAINED_TIMER_REQUIRED'}
    if read(JOB / 'claim.json') != reservation():
        return {'status': 'BLOCKED', 'reason': 'RESERVATION_MISMATCH'}
    if not START <= now() < END:
        return {'status': 'BLOCKED', 'reason': 'OUTSIDE_DISPATCH_WINDOW'}
    try:
        (JOB / 'attempt').mkdir(mode=0o700)
    except FileExistsError:
        return {'status': 'ATTEMPT_ALREADY_CLAIMED'}
    # save() flushes the parent including the exclusive attempt marker.
    host.save(JOB / 'attempt.json', {'started_at': now().isoformat()})
    try:
        reason = precheck(timer=True)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        reason = 'LOCAL_PRECHECK_FAILED'
    if not START <= now() < END or session() != DATES[1]:
        reason = 'OUTSIDE_DISPATCH_WINDOW'
    if reason:
        host.save(JOB / 'stopped.json', {'reason': reason})
        return {'status': 'BLOCKED', 'reason': reason}
    handoff(DATES[1])
    return {'status': 'HANDOFF_RECORDED'}


def pending():
    if not (JOB / 'claim.json').exists() or read(JOB / 'claim.json') != reservation():
        return {'status': 'HANDOFF_UNCONFIRMED'}
    if (JOB / 'stopped.json').exists():
        reason = read(JOB / 'stopped.json')['reason']
        if reason in ('OUTSIDE_DISPATCH_WINDOW', 'LOCAL_REVIEW_REQUIRED', 'LOCAL_PRECHECK_FAILED',
                      'MAINTENANCE_CONFLICT', 'OPERATOR_REQUIRED', 'REPLAY_MISMATCH', 'PROVIDER_STORAGE_REQUIRED'):
            return {'status': 'BLOCKED', 'reason': reason}
    if (JOB / 'attempt').exists() or now() >= START:
        state = host.command(['systemctl', 'show', '--property=ActiveState', '--value', UNIT + '.service'])
        if state in ('activating', 'active'):
            return {'status': 'HANDOFF_RUNNING', 'at': START.isoformat()}
        return {'status': 'HANDOFF_UNCONFIRMED'}
    # A reboot can remove a transient timer while leaving the reservation intact.
    state = host.command(['systemctl', 'show', '--property=SubState', '--value', UNIT + '.timer'])
    if state != 'waiting':
        return {'status': 'SCHEDULE_UNCONFIRMED'}
    return {'status': 'PROVIDER_SCHEDULED', 'at': START.isoformat(),
            'check_command': f'python3 -IB {JOB}/source/scripts/paper-schema-provider.py status'}


def observe(wait):
    private(JOB, True)
    if not (JOB / 'launch.json').exists():
        return pending()
    claim = read(JOB / 'claim.json')
    path = Path(read(JOB / 'launch.json')['directory'])
    if ('at' in claim or 'scope' in claim) and claim != reservation():
        raise ValueError('Unexpected provider reservation')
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


def cache_age_ok(row, cutoff):
    """HumanDuration rounds to the nearest hour before displaying whole days."""
    last = row.get('LastUsedAt')
    if last and last.endswith(' ago'):
        relative = re.fullmatch(r'([1-9][0-9]{0,4}) (day|week|month|year)s? ago', last)
        if relative:
            count, unit = relative.groups()
            return int(count) * {'day': 1, 'week': 7, 'month': 30, 'year': 365}[unit] >= 8
        return False
    when = last or row['CreatedAt']
    # Go time.Time.String() on the default local UTC builder.
    if when.endswith(' +0000 UTC'):
        when = when.removesuffix(' +0000 UTC') + '+00:00'
    stamp = datetime.fromisoformat(when)
    if stamp.tzinfo is None or stamp.year < 2000:
        return False
    return stamp.timestamp() <= cutoff


def cache_size(value):
    from decimal import Decimal

    raw = str(value)
    if re.fullmatch('[0-9]{1,18}', raw):
        return int(raw)
    display = re.fullmatch(r'([0-9]{1,4}(?:\.[0-9]{1,6})?)([kKMGT]?)B', raw)
    if not display:
        raise ValueError('Invalid cache size')
    number, unit = display.groups()
    return int(Decimal(number) * 1000 ** ('', 'K', 'M', 'G', 'T').index(unit.upper()))


def cache_filters(record_id):
    if not re.fullmatch('[a-z0-9]{25}', record_id):
        raise ValueError('Invalid cache ID')
    return ['--filter', f'id~=^{record_id}$', '--filter', 'type=regular']


def cache_preview(record_id=None):
    # Only advisory totals from the local default builder. Never credit these
    # sizes to a forecast or expose cache descriptions, paths or record IDs.
    def docker(*args):
        return subprocess.run(['docker', '--context', 'default', *args], capture_output=True,
                              timeout=15, text=True, check=True).stdout.strip()

    stage = 'DEVICE'
    try:
        filters = cache_filters(record_id) if record_id is not None else []
        root = Path(docker('info', '--format', '{{.DockerRootDir}}'))
        if not root.is_absolute() or root.stat().st_dev != host.EVIDENCE.stat().st_dev:
            return {'status': 'DEVICE_UNCONFIRMED'}
        stage = 'BUILDX_DU'
        raw = docker('buildx', '--builder', 'default', 'du', '--format=json', *filters)
        stage = 'RECORD'
        rows = raw.splitlines()
        if filters and len(rows) > 1:
            raise ValueError('Ambiguous filter')
        cutoff = now().timestamp() - 7 * 86400
        sizes = {}
        result = {'status': 'ESTIMATE_ONLY'}
        for line in rows:
            row = json.loads(line)
            if not isinstance(row, dict) or (filters and row['ID'] != record_id):
                raise ValueError('Unexpected cache record')
            if (row['Type'] != 'regular' or row['Shared'] is not False
                    or row['Mutable'] is not False or row['Reclaimable'] is not True):
                continue
            stage = 'AGE'
            if not cache_age_ok(row, cutoff):
                continue
            stage = 'SIZE'
            if not row['ID'] or row['ID'] in sizes:
                raise ValueError('Invalid cache record')
            sizes[row['ID']] = cache_size(row['Size'])
            if filters:
                result['size_format'] = 'BYTES' if str(row['Size']).isdigit() else 'DISPLAY'
                result['age_format'] = 'RELATIVE' if (row.get('LastUsedAt') or '').endswith(' ago') else 'DATE'
        if filters:
            result['selected_private_regular_7d_bytes'] = sizes.get(record_id)
        else:
            result.update(private_regular_7d_records=len(sizes), private_regular_7d_bytes=sum(sizes.values()))
        return result
    except (OSError, KeyError, TypeError, ValueError, AttributeError, OverflowError, subprocess.SubprocessError):
        return {'status': 'UNAVAILABLE', 'stage': stage}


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
    if action == 'dispatch':
        return dispatch()
    if action == 'storage':
        result = {'status': 'STORAGE_ONLY'}
    elif JOB.exists():
        result = observe(action == 'authorize-once')
    elif action == 'status':
        result = {'status': 'NOT_REQUESTED'}
    elif action == 'schedule-once':
        reason = schedule()
        result = {'status': 'BLOCKED', 'reason': reason} if reason else observe(False)
    elif action == 'authorize-once':
        reason = launch()
        result = {'status': 'BLOCKED', 'reason': reason} if reason else observe(True)
    else:
        raise ValueError('Unknown action')
    if result['status'] not in ('CREATED', 'RUNNING', 'HANDOFF_RUNNING', 'HANDOFF_UNCONFIRMED'):
        try:
            result['candidate_storage'] = storage()
        except (OSError, ValueError):
            result['candidate_storage'] = {'forecast': 'UNAVAILABLE'}
        if action == 'storage' or result['status'] == 'PROVIDER_SCHEDULED':
            result['build_cache_preview'] = cache_preview()
    return result


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('authorize-once', 'schedule-once', 'dispatch', 'status', 'storage'))
    args = parser.parse_args()
    try:
        report = run(args.action)
    except Exception as exc:  # Public output excludes subprocess text, provider data and paths to secrets.
        report = {'status': 'HANDOFF_UNCONFIRMED' if JOB.exists() else 'BLOCKED',
                  'error_class': type(exc).__name__}
    print(json.dumps(dict(report, scope='INPUT_DIAGNOSTIC_ONLY', full_release_qualified=False,
                          installation_started=False, trading_ready=False), indent=2))
    ok = (provider.SUCCESS, 'STORAGE_ONLY', 'CREATED', 'RUNNING', 'PROVIDER_SCHEDULED',
          'HANDOFF_RUNNING', 'HANDOFF_RECORDED')
    raise SystemExit(0 if report['status'] in ok else 1)
