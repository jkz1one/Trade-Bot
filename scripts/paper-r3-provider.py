#!/usr/bin/env python3
"""One operator-authorized provider diagnostic. Never resume, install or repeat a dispatch."""

import argparse
import importlib.util
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
NY = ZoneInfo('America/New_York')
START = datetime(2026, 12, 21, 10, 5, tzinfo=NY)
END = START.replace(hour=15, minute=25)
SESSION = START.date().isoformat()
UNIT = 'trade-bot-provider-r3-20261221'
OPEN = START.replace(hour=0, minute=0)
CLOSE = END - timedelta(minutes=1)
FOLLOW = False
INTRADAY = False


def load(root, name):
    spec = importlib.util.spec_from_file_location(name, root / 'scripts' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def now():
    return datetime.now(NY)


def read(path):
    return json.loads(path.read_text())


admin = load(ROOT, 'paper-candidate-check')
access = load(ROOT, 'paper-access-review')
host = admin.host
PIN = read(ROOT / 'docs/PAPER_OFFLINE_RELEASE_HOST_20261221.json')
R3 = read(ROOT / 'docs/PAPER_DURATION_R3_HOST_20261219.json')
PRIOR = Path(PIN['evidence_directory'])
JOB = PRIOR / 'provider-20261221'
CHECKOUT = Path(R3['checkout'])
SOURCE = JOB / 'source'


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def follow_session(*, intraday=False):
    """A separate scheduler instance keeps the historical R3 install and receipts isolated."""
    job = load(ROOT, 'paper-r3-provider')
    follow = read(ROOT / 'docs/PAPER_FOLLOW_HOST_20261224.json')
    pin = read(ROOT / 'docs/PAPER_OFFLINE_RELEASE_HOST_20261225.json')
    duration = host.EVIDENCE / follow['duration']
    require(pin['release'] == follow['release'] and pin['stages'][0]['evidence_directory'] == str(duration)
            and all(pin['offline_receipts'][k] == follow['verified_offline'][k]
                    for k in ('duration_receipt_sha256', 'duration_qualification_sha256')),
            'FOLLOW_PIN_REQUIRED')
    job.FOLLOW = True
    job.PIN = pin
    job.R3 = dict(follow, duration_evidence=str(duration), checkout=str(CHECKOUT))
    job.PRIOR = Path(pin['evidence_directory'])
    job.JOB = job.PRIOR / 'provider-20261228'
    job.SOURCE = job.JOB / 'source'
    job.UNIT = 'trade-bot-provider-20261228'
    job.START = datetime(2026, 12, 28, 10, 5, tzinfo=NY)
    job.SESSION = job.START.date().isoformat()
    job.OPEN = datetime(2026, 12, 25, tzinfo=NY)
    job.CLOSE = job.START - timedelta(minutes=1)
    job.END = job.START + timedelta(minutes=5)
    if intraday:
        # Only an unclaimed date can use the late-operator path. Keep the
        # original directory and unit so a missed wake cannot be rescheduled.
        job.INTRADAY = True
        job.OPEN = job.START = job.END
        job.END = job.START.replace(hour=15, minute=25)
        job.CLOSE = job.END - timedelta(minutes=1)
    return job


def require_volume():
    volume = Path('/mnt/trade_bot_storage')
    device = Path('/dev/disk/by-id/scsi-0DO_Volume_trade-bot-storage')
    require(volume.is_mount() and host.EVIDENCE.is_mount()
            and volume.stat().st_dev == device.stat().st_rdev
            and host.EVIDENCE.samefile(volume / 'paper-soak-1223'), 'FOLLOW_VOLUME_REQUIRED')


def pinned():
    # Verify the retained worktree before importing anything from it.
    source = PRIOR / 'source'
    require(source.resolve(strict=True) == source and admin.source_identity(source) == PIN['helper_release'],
            'RETAINED_HELPER_REQUIRED')
    return load(source, 'paper-release-gate')


def verify_prior(gate):
    old = gate.status(PRIOR, offline_only=True)
    require(old.get('offline_verified') is True and {k: old.get(k) for k in PIN} == PIN
            and old['runtime_checkout'] == str(PRIOR / 'runtime')
            and all(old[k] == R3[k] for k in ('duration_evidence', 'release', 'image_id', 'checkout')),
            'OFFLINE_R3_PIN_MISMATCH')


def schedule():
    require(Path.cwd() == CHECKOUT, 'OPERATOR_CHECKOUT_REQUIRED')
    require(OPEN <= now() < CLOSE,
            'OUTSIDE_RESERVATION_WINDOW')
    require(access.review()['status'] == 'LOCAL_CHECKS_MATCHED', 'LOCAL_REVIEW_REQUIRED')
    revision = admin.source_identity(ROOT)
    gate = pinned()
    verify_prior(gate)
    host.command(['git', '-C', str(PRIOR / 'source'), 'merge-base', '--is-ancestor',
                  admin.source_identity(CHECKOUT), PIN['helper_release']])
    host.idle(CHECKOUT)
    require(admin.pinned_storage(host.EVIDENCE, 'provider')['status'] == 'SCENARIO_FITS',
            'PROVIDER_STORAGE_REQUIRED')
    if INTRADAY:
        gate.offline_capacity()
    if FOLLOW:
        require_volume()
        require(OPEN <= now() < CLOSE, 'OUTSIDE_RESERVATION_WINDOW')
    # Parallel SSH invocations cannot both create this directory.
    JOB.mkdir(mode=0o700)
    host.command(['git', '-C', str(ROOT), 'worktree', 'add', '--detach', str(SOURCE), revision])
    current = now()
    fixed = FOLLOW and not INTRADAY
    when = START if fixed else max(START, (current + timedelta(seconds=30)).replace(microsecond=0))
    require(when < END and (not fixed or current < START)
            and (not INTRADAY or OPEN <= current < CLOSE), 'OUTSIDE_RESERVATION_WINDOW')
    reservation = {'admin': revision, 'session': SESSION, 'at': when.isoformat(),
                   'offline_result': host.digest(PIN), 'scope': 'ONE_PROVIDER_CHECK'}
    host.save(JOB / 'reservation.json', reservation)
    # Flush the new job entry in its parent before starting the transient timer.
    fd = os.open(PRIOR, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    command = ['systemd-run', '--quiet', '--collect', '--unit=' + UNIT,
               '--on-calendar=' + when.strftime('%Y-%m-%d %H:%M:%S America/New_York'),
               '--timer-property=AccuracySec=1s', '--property=Type=exec',
               '--property=Restart=no', '--property=RuntimeMaxSec=300', '--property=UMask=0077',
               '--property=LimitCORE=0', '--expand-environment=no', sys.executable, '-IB',
               str(SOURCE / 'scripts/paper-r3-provider.py'), 'dispatch']
    if INTRADAY:
        command.extend(['--follow-at', when.isoformat()])
    elif FOLLOW:
        command.append('--follow')
    try:
        host.command(command)
    except (ValueError, OSError, subprocess.SubprocessError):
        # A missing acknowledgement is not permission to repeat a launch.
        return {'status': 'SCHEDULE_UNCONFIRMED', 'at': when.isoformat()}
    return {'status': 'PROVIDER_SCHEDULED', 'at': when.isoformat()}


def reservation():
    access.connected.private(JOB, True)
    access.connected.private(JOB / 'reservation.json')
    value = read(JOB / 'reservation.json')
    at = datetime.fromisoformat(value['at'])
    require(value['session'] == SESSION and value['scope'] == 'ONE_PROVIDER_CHECK'
            and value['admin'] == admin.source_identity(ROOT) and value['offline_result'] == host.digest(PIN)
            and START <= at < END and (not FOLLOW or INTRADAY or at == START), 'RESERVATION_MISMATCH')
    return at


def dispatch(expected_at=None):
    require(ROOT == SOURCE, 'OUTSIDE_DISPATCH_WINDOW')
    at = reservation()
    if INTRADAY:
        require(expected_at == at.isoformat(), 'RESERVATION_MISMATCH')
    deadline = min(END, at + timedelta(minutes=5)) if INTRADAY else END
    require(at <= now() < deadline, 'OUTSIDE_DISPATCH_WINDOW')
    (JOB / 'attempt').mkdir(mode=0o700)
    path = JOB / 'handoff.json'
    host.save(path, {'status': 'HANDOFF_UNCONFIRMED'})
    step = 'access'
    try:
        # There is no SSH connection inside systemd. Recheck the local package,
        # password lock and staged paths without reconstructing any SSH address.
        current = access.review()
        expected = read(ROOT / 'docs/PAPER_ACCESS_REVIEW_HOST_20261221.json')
        require(current.get('ssh_connection') in ('ADDRESS_POLICY_MATCHED', 'CONNECTION_CONTEXT_MISSING')
                and all(current.get(k) == expected[k] for k in
                        ('cloud_init', 'root_password', 'market_read', 'model', 'configuration')),
                'LOCAL_REVIEW_REQUIRED')
        step = 'offline'
        gate = pinned()
        verify_prior(gate)
        step = 'maintenance_and_storage'
        gate.offline_capacity()
        if FOLLOW:
            require_volume()
        require(at <= now() < deadline, 'OUTSIDE_DISPATCH_WINDOW')
        step = 'release'
        launch = gate.start(CHECKOUT, SESSION, duration=Path(R3['duration_evidence']),
                            runtime_checkout=PRIOR / 'runtime', image_id=R3['image_id'], reuse=PRIOR)
        result = {'status': launch['status'], 'evidence_directory': launch['evidence_directory']}
    except Exception as exc:
        result = {'status': 'HANDOFF_UNCONFIRMED' if step == 'release' else 'HANDOFF_STOPPED',
                  'step': step, 'error_class': type(exc).__name__}
    host.save(path, result)
    return result


MAPPING_TOOLS = ('get_equity_historicals', 'get_equity_quotes', 'get_option_quotes')
MAPPING_ERRORS = ('ValueError', 'TypeError', 'KeyError', 'ArithmeticError', 'SchemaError',
                  'ValidationError', 'InvalidOperation', 'ZeroDivisionError', 'OverflowError')


def mapping_failures(samples):
    failures = []
    for index, sample in enumerate(samples[:3], 1):
        reads = sample.get('reads')
        if not isinstance(reads, list):
            continue
        for read in reads[:3]:
            if isinstance(read, dict) and read.get('reason') == 'NATIVE_MAPPING_REJECTED':
                tool, error = read.get('tool'), read.get('error_class')
                failures.append({'sample': index, 'tool': tool if tool in MAPPING_TOOLS else 'OTHER',
                                 'error': error if error in MAPPING_ERRORS else 'OTHER'})
    return failures


def failure_details(provider):
    # Do not forward provider text, raw plans, credentials, configuration or logs.
    last = provider.get('last_stage_result') or {}
    detail = {}
    for field in ('planned_samples', 'attempted_samples', 'usable_samples', 'http_status'):
        if type(last.get(field)) is int and 0 <= last[field] <= 599:
            detail[field] = last[field]
    if last.get('reason') in {'MARKET_CLOSED', 'TARGET_SESSION_MISMATCH', 'FIRST_COMPLETED_BAR_PENDING',
                              'READ_BUDGET_TOO_LOW', 'HOST_CATALOG_TIMEOUT', 'HOST_READINESS_TIMEOUT',
                              'READINESS_REPORT_UNAVAILABLE', 'HOST_MODEL_METADATA_TIMEOUT',
                              'MODEL_METADATA_CHECK_REJECTED'}:
        detail['reason'] = last['reason']
    known = {'CAPTURE_FAILED', 'READ_COVERAGE_INCOMPLETE', 'ORIGINAL_READ_INCOMPLETE',
             'INCOMPLETE_OR_INTERPOLATED_BARS', 'QUOTE_AGE_EXCEEDS_DIAGNOSTIC_TARGET',
             'NATIVE_MAPPING_REJECTED', 'CAPTURE_FINISHED_OUTSIDE_SESSION', 'CAPTURE_OR_VALIDATION_FAILED'}
    issues = {i.split(':')[-1] for s in last.get('samples', [])[:3] for i in s.get('issues', [])
              if isinstance(i, str) and i.split(':')[-1] in known}
    if issues:
        detail['issues'] = sorted(issues)
    failures = mapping_failures(last.get('samples', []))
    if failures:
        detail['mapping_failures'] = failures
    failure = last.get('failure') or {}
    if failure.get('stage') in ('PRIVATE_AUTH', 'CONNECT', 'SDK_IMPORTS', 'OAUTH_SETUP', 'MCP_INITIALIZE',
                                'DISCOVER', 'VALIDATE_PLAN', 'MARKET_READ', 'CLOSE', 'PARENT', 'SESSION_SETUP',
                                'CONTEXT_REVIEW', 'CONTRACT_PROBE', 'STRIKE_DISCOVERY', 'CONTRACT_REVIEW',
                                'QUOTE_REVIEW', 'CAPTURE_ARTIFACT_WRITE'):
        detail['failure_stage'] = failure['stage']
        detail['error_classes'] = [k for k in failure.get('error_classes', [])[:16]
                                   if k in access.connected.PUBLIC_ERROR_CLASSES]
        detail['http_statuses'] = [s for s in failure.get('http_statuses', [])[:16]
                                   if type(s) is int and 100 <= s <= 599]
    return detail


def observe():
    if not (JOB / 'reservation.json').is_file():
        return {'status': 'RESERVATION_INCOMPLETE' if JOB.exists() else 'NOT_SCHEDULED'}
    when = reservation()
    path = JOB / 'handoff.json'
    if not path.is_file():
        state = host.command(['systemctl', 'show', '--property=ActiveState', '--value', UNIT + '.timer'])
        if not path.is_file():
            pending = state in ('active', 'activating') and now() <= when + timedelta(seconds=60)
            return {'status': 'PROVIDER_SCHEDULED' if pending else 'HANDOFF_UNCONFIRMED', 'at': when.isoformat()}
    access.connected.private(path)
    result = read(path)
    if result.get('status') == 'HANDOFF_UNCONFIRMED' and 'step' not in result:
        state = host.command(['systemctl', 'show', '--property=ActiveState', '--value', UNIT + '.service'])
        if state in ('active', 'activating'):
            return {'status': 'HANDOFF_RUNNING', 'at': when.isoformat()}
        result = read(path)
    if 'evidence_directory' not in result:
        return {k: result[k] for k in ('status', 'step', 'error_class') if k in result}
    output = Path(result['evidence_directory'])
    require(output.parent == host.EVIDENCE and re.fullmatch('trade-bot-release-gate-[a-z0-9_]{8}', output.name),
            'RELEASE_DIRECTORY_REQUIRED')
    access.connected.private(output, True)
    access.connected.private(output / 'gate.json')
    gate = pinned()
    record = gate.status(output)
    require(record['evidence_directory'] == str(output) and record['target_session'] == SESSION
            and record['reused_offline_evidence'] == str(PRIOR) and record['helper_release'] == PIN['helper_release']
            and record['runtime_checkout'] == str(output / 'runtime')
            and all(record[k] == R3[k] for k in ('checkout', 'duration_evidence', 'release', 'image_id'))
            and all(record[k] == v for k, v in gate.BOUNDARIES.items())
            and [record[k] for k in ('duration_evidence', 'image_evidence', 'migration_evidence')]
            == [s['evidence_directory'] for s in PIN['stages']], 'R3_RELEASE_MISMATCH')
    report = {k: record[k] for k in ('status', 'active_stage', 'evidence_directory', 'release', 'helper_release',
                                    'target_session', 'live_enabled', 'daily_paper_resumed', 'trading_ready',
                                    'connected_health', 'full_release_qualified', 'error_class',
                                    'verification_error_class') if k in record}
    if record['status'] == gate.PASSED:
        bundle = record['bundle']
        require(record.get('historical_gate_verified') is True
                and all(bundle[k] == v for k, v in PIN['offline_receipts'].items()), 'R3_BUNDLE_MISMATCH')
        for k in ('historical_gate_verified', 'provider_receipt_freshness', 'paused_installation_current'):
            report[k] = record[k]
    if record['status'] in ('FAILED', 'INCOMPLETE', 'INTERRUPTED') and record.get('reason') in (
            'CONTROLLER_FAILED', 'CONTROLLER_INTERRUPTED', 'RELEASE_GATE_EVIDENCE_UNVERIFIED',
            'CURRENT_SESSION_PROVIDER_DIAGNOSTIC_REQUIRED', 'PROVIDER_STAGE_REQUIRED',
            'RELEASE_GATE_HELPER_CHANGED', 'VERIFIED_DURATION_REQUIRED', 'WORKER_ALREADY_RUNNING',
            'SCHEDULER_NOT_PAUSED_OR_REVIEW_HELD'):
        report['reason'] = record['reason']
    if 'provider_evidence' in record:
        checker = gate.module('paper-provider-check')
        data = checker.status(Path(record['provider_evidence']))
        require(all(data[k] == record[k] for k in ('target_session', 'release', 'image_id', 'checkout'))
                and data['harness_release'] == PIN['helper_release'], 'R3_PROVIDER_MISMATCH')
        summary = {k: data[k] for k in ('status', 'active_stage', 'metadata_requests', 'model_authentication',
                                      'model_calls', 'orders_submitted', 'owner_modified',
                                      'structured_response_capability', 'sustained_freshness', 'error_class') if k in data}
        if data.get('historical_observation_verified') is True:
            if record['status'] == gate.PASSED:
                # The second verification may cross the diagnostic age boundary.
                report['provider_receipt_freshness'] = data['receipt_freshness']
                report['paused_installation_current'] &= data['receipt_freshness'] == 'CURRENT_SESSION_DIAGNOSTIC'
            summary.update({k: data['proof'][k] for k in ('strategy', 'symbols', 'verified_samples',
                                                          'requested_tool_calls', 'last_checked_at')})
            summary['receipt_age_seconds'] = data['receipt_age_seconds']
        else:
            require(record['status'] != gate.PASSED, 'PROVIDER_VERIFICATION_REQUIRED')
            summary.update(failure_details(data))
        report['provider'] = summary
    return report


def main(action, *, expected_at=None):
    require(os.geteuid() == 0, 'ROOT_REQUIRED')
    if FOLLOW:
        require_volume()
    access.connected.private(host.EVIDENCE, True)
    access.connected.private(PRIOR, True)
    if action == 'dispatch':
        return dispatch(expected_at)
    if action == 'authorize-once' and not JOB.exists():
        return schedule()
    return observe()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('authorize-once', 'dispatch', 'status'))
    profile = parser.add_mutually_exclusive_group()
    profile.add_argument('--follow-at', help=argparse.SUPPRESS)
    profile.add_argument('--follow', action='store_true', help='Use the December 24 offline release for December 28.')
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if args.follow_at is not None:
            require(args.action == 'dispatch', 'DISPATCH_ONLY')
            outcome = follow_session(intraday=True).main('dispatch', expected_at=args.follow_at)
        else:
            outcome = follow_session().main(args.action) if args.follow else main(args.action)
    except Exception as error:
        outcome = admin.controller_failure(error, allow_reason=True)
    print(json.dumps(outcome, indent=2))
    raise SystemExit(0 if outcome['status'] in ('PROVIDER_SCHEDULED', 'STARTED', 'HANDOFF_RUNNING', 'RUNNING', 'CREATED',
                                              'PAPER_RELEASE_GATES_PASSED') else 1)
