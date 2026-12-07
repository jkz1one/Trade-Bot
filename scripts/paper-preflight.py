#!/usr/bin/env python3
"""Build once, observe authentic inputs, then check disposable loaded recovery.

No deployment, owner mount, model access, daily resume or release approval.
Every attempt is retained; unavailable inputs stop before the expensive lifecycle.
"""

import argparse
import fcntl
import importlib.util
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
LOCK = Path('/run/lock/trade-bot-paper-preflight.lock')
CONTROLLER_SECONDS = 6300  # Existing stage budgets, build, launch and cleanup.
STAGES = ('window', 'catalog', 'inputs', 'history-recovery')
OUTCOMES = ('WINDOW_OPEN', 'CATALOG_CAPTURED', 'INPUTS_OBSERVED', 'HISTORY_RECOVERY_PASSED')
WINDOW_CODE = '''import json,sys
from datetime import UTC,date,datetime
from app.mixed.feed_readiness import XNYSCalendar,window_reason
now=datetime.now(UTC)
target=date.fromisoformat(sys.argv[1])
reason=window_reason(now,XNYSCalendar().current_window(now),target)
print(json.dumps(dict(status='NOT_TESTED' if reason else 'WINDOW_OPEN',reason=reason,
                     target_session=target.isoformat(),observed_at=now.isoformat())))
'''


def module(name):
    spec = importlib.util.spec_from_file_location(name.replace('-', '_'), ROOT / 'scripts' / (name + '.py'))
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


candidate = module('paper-candidate-check')
host, recovery = candidate.host, candidate.recovery
connected = module('connected-session-host')


@contextmanager
def locked(path):
    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        connected.private(path)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def start(checkout, target, *, image_id=None):
    target = date.fromisoformat(target).isoformat()
    if os.geteuid() != 0:
        raise ValueError('ROOT_HOST_OPERATOR_REQUIRED')
    if image_id is not None and not re.fullmatch('sha256:[0-9a-f]{64}', image_id):
        raise ValueError('IMMUTABLE_IMAGE_REQUIRED')
    inherited = os.environ.get(host.artifact.PIN_ENV)
    if inherited is not None and inherited != image_id:
        raise ValueError('EXPLICIT_PREFLIGHT_IMAGE_SELECTION_REQUIRED')
    checkout = checkout.resolve(strict=True)
    release = candidate.source_identity(ROOT)
    host.command(['git', '-C', str(ROOT), 'merge-base', '--is-ancestor',
                  candidate.source_identity(checkout), release])
    # This lock check is advisory at launch; the worker holds it across all stages.
    with locked(LOCK):
        host.idle(checkout)
        host.resources.require_capacity(host.resources.PAPER)
    host.EVIDENCE.mkdir(mode=0o700, parents=True, exist_ok=True)
    connected.private(host.EVIDENCE, True)
    output = Path(tempfile.mkdtemp(prefix='trade-bot-preflight-', dir=host.EVIDENCE))
    source = output / 'source'
    host.command(['git', '-C', str(ROOT), 'worktree', 'add', '--detach', str(source), release])
    record = {'version': 'paper-preflight-v1', 'status': 'CREATED', 'release': release,
              'checkout': str(checkout), 'target_session': target, 'unit': output.name + '.service',
              'image_id': image_id, 'stages': [], 'active_stage': None,
              'source_inputs_sha256': host.artifact.inputs(ROOT),
              'created_at': datetime.now(UTC).isoformat(), 'controller_timeout_seconds': CONTROLLER_SECONDS,
              'live_enabled': False, 'daily_paper_resumed': False, 'full_release_qualified': False,
              'trading_ready': False, 'connected_health': 'UNVERIFIED'}
    host.save(output / 'preflight.json', record)
    command = ['systemd-run', '--quiet', '--collect', '--unit=' + record['unit'],
                  '--property=Type=exec', f'--property=RuntimeMaxSec={CONTROLLER_SECONDS}',
                  '--property=KillMode=mixed', '--property=TimeoutStopSec=60', '--property=UMask=0077',
                  '--property=StandardOutput=append:' + str(output / 'controller.log'),
                  '--property=StandardError=inherit', '--expand-environment=no',
                  sys.executable, '-I', str(source / 'scripts/paper-preflight.py'),
                  'worker', '--evidence', str(output)]
    observed = 'STARTED'
    try:
        host.command(command)
    except (OSError, ValueError, subprocess.SubprocessError):
        # A lost acknowledgement may hide an executing service. Preserve the
        # worker's checkpoint and expose its exact status command; never retry.
        observed = 'LAUNCH_UNCONFIRMED'
    return {'status': observed, 'release': release, 'target_session': target,
            'evidence_directory': str(output),
            'check_command': f'python3 {source}/scripts/paper-preflight.py status --evidence {output}',
            'scope': 'Current inputs then disposable row-checkpoint recovery; no deployment or resume',
            'live_enabled': False}


def market_window(output, image_id, target):
    name = output.name + '-window'
    try:
        result = connected.h.docker('run', '--rm', '--name', name, '--network', 'none',
            *connected.isolation(), image_id, 'python', '-I', '-W', 'error', '-c', WINDOW_CODE,
            target, timeout=45, allow_failure=True)
    finally:
        connected.h.docker('rm', '--force', name, timeout=30, allow_failure=True)
    if result.returncode or len(result.stdout) > 4096:
        raise ValueError('MARKET_WINDOW_CHECK_FAILED')
    value = json.loads(result.stdout)
    if value.get('status') not in OUTCOMES[:1] + ('NOT_TESTED',) or value.get('target_session') != target:
        raise ValueError('MARKET_WINDOW_REPORT_INVALID')
    return value


def provider(operation, target, image_id, release, *, catalog=None):
    previous = os.environ.get(host.artifact.PIN_ENV)
    try:
        os.environ[host.artifact.PIN_ENV] = image_id
        with locked(connected.LOCK):
            return connected.run(SimpleNamespace(operation=operation, target_session=target,
                                 capture_directory=str(catalog) if catalog else None), release)
    finally:
        if previous is None:
            os.environ.pop(host.artifact.PIN_ENV, None)
        else:
            os.environ[host.artifact.PIN_ENV] = previous


def source_receipts(catalog, inputs):
    paths = [Path(catalog) / name for name in
             ('report.json', 'contracts.json', 'quotes-1.json', 'quotes-2.json', 'quotes-3.json')]
    paths.append(Path(inputs) / 'report.json')
    result = {}
    for path in paths:
        connected.private(path)
        result[str(path)] = recovery.sha(path)
    return result


def configuration():
    paths = (connected.STATE / 'config/policy.json', connected.STATE / 'config/schemas.json',
             connected.AUTH / 'discovery.json')
    for path in paths:
        connected.private(path)
    return {str(path): recovery.sha(path) for path in paths}


def worker(output):
    output = output.resolve(strict=True)
    if ROOT != output / 'source':
        raise ValueError('RETAINED_PREFLIGHT_SOURCE_REQUIRED')
    record = json.loads((output / 'preflight.json').read_text())
    if record['status'] != 'CREATED' or record['stages']:
        raise ValueError('NEW_PREFLIGHT_ONLY_NO_REPLAY')
    current = None
    def persist():
        record['updated_at'] = datetime.now(UTC).isoformat()
        host.save(output / 'preflight.json', record)
    def interrupted(_signal, _frame):
        raise KeyboardInterrupt
    def stage(name, value):
        host.save(output / (name + '.json'), value)
        record['stages'].append({'stage': name, 'status': value['status'],
                                'sha256': recovery.sha(output / (name + '.json'))})
        persist()
        if value['status'] != OUTCOMES[STAGES.index(name)]:
            record.update(status='NOT_TESTED' if value['status'] == 'NOT_TESTED' else 'BLOCKED')
            return False
        return True
    previous = signal.signal(signal.SIGTERM, interrupted)
    try:
        with locked(LOCK):
            if (candidate.source_identity(ROOT) != record['release']
                    or host.artifact.inputs(ROOT) != record['source_inputs_sha256']):
                raise ValueError('PREFLIGHT_SOURCE_CHANGED')
            record.update(status='RUNNING', active_stage='build' if not record['image_id'] else 'verify-image')
            persist()
            with locked(host.LOCK):
                host.idle(Path(record['checkout']))
                host.resources.require_capacity(host.resources.PAPER)
                if not record['image_id']:
                    build = output / 'build'
                    build.mkdir(mode=0o700)
                    record['image_id'] = host.artifact.build(ROOT, build, record['release'], command=host.command)
                record['artifact'] = recovery.pinned_runtime(host, ROOT, record['image_id'])
            persist()
            record['configuration_sha256'] = configuration()
            for name in STAGES:
                if (candidate.source_identity(ROOT) != record['release']
                        or host.artifact.inputs(ROOT) != record['source_inputs_sha256']):
                    raise ValueError('PREFLIGHT_SOURCE_CHANGED')
                if configuration() != record['configuration_sha256']:
                    raise ValueError('PREFLIGHT_CONFIGURATION_CHANGED')
                host.idle(Path(record['checkout']))
                record['active_stage'] = name
                persist()
                if name == 'window':
                    value = market_window(output, record['image_id'], record['target_session'])
                elif name == 'catalog':
                    value = provider('capture-session', record['target_session'], record['image_id'], record['release'])
                    record['catalog'] = value.get('evidence_directory')
                elif name == 'inputs':
                    value = provider('check-degen-inputs', record['target_session'], record['image_id'],
                                     record['release'], catalog=record['catalog'])
                    record['inputs'] = value.get('evidence_directory')
                    if value['status'] == 'INPUTS_OBSERVED':
                        record['source_receipts'] = source_receipts(record['catalog'], record['inputs'])
                else:
                    launched = recovery.start(None, Path(record['checkout']),
                        history_profile=recovery.HISTORY_PROFILE, storage_profile=recovery.STORAGE_PROFILE,
                        runtime_checkout=ROOT, image_id=record['image_id'])
                    current = Path(launched['evidence_directory']).resolve(strict=True)
                    record['recovery'] = str(current)
                    persist()
                    value = candidate.wait_stage(current, index=0)
                if not stage(name, value):
                    return record
                current = None
            record.update(status='PREFLIGHT_PASSED', active_stage=None)
            verify(output, record)
    except BaseException as exc:
        record.update(status='FAILED', error_class=type(exc).__name__)
        if current is not None:
            try:
                candidate.stop_owned(current, record['image_id'])
            except BaseException as cleanup:
                record['cleanup_error_class'] = type(cleanup).__name__
        raise
    finally:
        signal.signal(signal.SIGTERM, previous)
        persist()
    return record


def verify(output, record):
    """A controller success flag never substitutes for its current source evidence."""
    if (record['status'] != 'PREFLIGHT_PASSED'
            or [s['stage'] for s in record['stages']] != list(STAGES)
            or [s['status'] for s in record['stages']] != list(OUTCOMES)
            or any(record.get(k) is not False for k in
                   ('live_enabled', 'daily_paper_resumed', 'full_release_qualified', 'trading_ready'))
            or candidate.source_identity(ROOT) != record['release']
            or host.artifact.inputs(ROOT) != record['source_inputs_sha256']
            or recovery.pinned_runtime(host, ROOT, record['image_id']) != record['artifact']
            or configuration() != record['configuration_sha256']
            or any(recovery.sha(output / (s['stage'] + '.json')) != s['sha256'] for s in record['stages'])
            or source_receipts(record['catalog'], record['inputs']) != record['source_receipts']):
        raise ValueError('MATCHING_PREFLIGHT_EVIDENCE_REQUIRED')
    path = Path(record['recovery'])
    receipt = json.loads((path / 'host.json').read_text())
    if (receipt['image_id'] != record['image_id'] or receipt['release'] != record['release']
            or receipt.get('storage_profile') != recovery.STORAGE_PROFILE
            or receipt.get('history_profile') != recovery.HISTORY_PROFILE
            or any(receipt[k] != record['artifact'][k] for k in
                   ('application_manifest_sha256', 'artifact_inputs_sha256', 'resources'))
            or recovery.status(path)['status'] != OUTCOMES[-1]):
        raise ValueError('MATCHING_CHECKPOINT_RECOVERY_REQUIRED')


def status(output):
    output = output.resolve(strict=True)
    connected.private(output, True)
    connected.private(output / 'preflight.json')
    record = json.loads((output / 'preflight.json').read_text())
    if record['version'] != 'paper-preflight-v1' or record['unit'] != output.name + '.service':
        raise ValueError('PREFLIGHT_RECEIPT_REQUIRED')
    result = dict(record, observed_at=datetime.now(UTC).isoformat())
    if record['status'] == 'PREFLIGHT_PASSED':
        try:
            verify(output, record)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            result.update(status='INCOMPLETE', reason='PREFLIGHT_EVIDENCE_UNVERIFIED',
                          verification_error_class=type(exc).__name__)
    elif record['status'] in ('CREATED', 'RUNNING'):
        state = host.command(['systemctl', 'show', '--property=ActiveState', '--value', record['unit']])
        if state not in ('active', 'activating'):
            result.update(status='INTERRUPTED', controller_state=state)
    if record.get('recovery'):
        try:
            result['last_recovery_result'] = recovery.status(Path(record['recovery']))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            result['last_recovery_result'] = {'status': 'UNAVAILABLE', 'error_class': type(exc).__name__}
    return result


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    launch = sub.add_parser('start')
    launch.add_argument('--checkout', type=Path, required=True)
    launch.add_argument('--target-session', required=True)
    launch.add_argument('--image-id')
    for name in ('worker', 'status'):
        sub.add_parser(name).add_argument('--evidence', type=Path, required=True)
    args = parser.parse_args()
    result = (start(args.checkout, args.target_session, image_id=args.image_id) if args.operation == 'start'
              else worker(args.evidence) if args.operation == 'worker' else status(args.evidence))
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['status'] in ('STARTED', 'RUNNING', 'CREATED', 'PREFLIGHT_PASSED') else 1)
