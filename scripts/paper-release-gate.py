#!/usr/bin/env python3
"""Reverify completed PAPER evidence and prepare a paused installation handoff.

This controller never builds an image, reruns a lifecycle, changes the original
account or installs/resumes a release. Authentic inputs are a bounded DEGEN
diagnostic, not sustained connected acceptance or approval to change enrollment.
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

ROOT = Path(__file__).resolve().parents[1]
LOCK = Path('/run/lock/trade-bot-paper-release-gate.lock')
VERSION = 'paper-release-gate-v1'
PASSED = 'PAPER_RELEASE_GATES_PASSED'
CONTROLLER_SECONDS = 1800
IDENTITY = ('release', 'image_id', 'application_manifest_sha256', 'artifact_inputs_sha256', 'resources')
BOUNDARIES = {'live_enabled': False, 'daily_paper_resumed': False,
              'full_release_qualified': False, 'trading_ready': False,
              'connected_health': 'UNVERIFIED', 'paused_installation_only': True,
              'supported_strategy': 'DEGEN', 'supported_universe': ['SPY', 'QQQ'],
              'enrollment_modified': False}


def module(name):
    spec = importlib.util.spec_from_file_location(name.replace('-', '_'),
                                                Path(__file__).with_name(name + '.py'))
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


candidate = module('paper-candidate-check')
host, recovery = candidate.host, candidate.recovery


def read(path):
    return json.loads(path.read_text())


@contextmanager
def locked():
    fd = os.open(LOCK, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def duration_evidence(evidence, runtime_root, image_id, *, allow_qualification=False):
    """A stopped duration is reused; a running or failed workload is never retried."""
    evidence = Path(evidence).resolve(strict=True)
    receipt = read(evidence / 'host.json')
    artifact = recovery.pinned_runtime(host, Path(runtime_root), image_id)
    if (receipt.get('version') != 'paper-soak-host-v4'
            or receipt.get('artifact_kind') != host.artifact.KIND
            or receipt.get('profile') != 'duration'
            or receipt.get('activity_profile') != host.ACTIVITY_PROFILE
            or any(receipt.get(key) != artifact[key] for key in IDENTITY)):
        raise ValueError('MATCHING_ACTIVITY_DURATION_REQUIRED')
    result = host.status(evidence)
    if (result.get('worker', {}).get('Running') is not False
            or result['worker'].get('Status') != 'exited'
            or result['worker'].get('ExitCode') != 0
            or result['worker'].get('OOMKilled') is not False
            or result.get('restart_count') != 0):
        raise ValueError('STOPPED_SUCCESSFUL_DURATION_REQUIRED')
    if allow_qualification and result.get('status') == 'INCOMPLETE':
        result = host.qualify(evidence)
        receipt = read(evidence / 'host.json')
    if result.get('status') != 'PASSED':
        raise ValueError('VERIFIED_DURATION_REQUIRED')
    host.bound_manifest(evidence, receipt)
    host.verify_duration_prerequisites(receipt)
    if not host.pinned_terminal(evidence, receipt):
        raise ValueError('DURATION_TERMINAL_PROOF_REQUIRED')
    stages = receipt['duration_prerequisites']['stages']
    series, = [item for item in stages if item.get('stage') == 'entry-repeat'
               and item.get('status') == 'ENTRY_SERIES_PASSED']
    return {'artifact': artifact, 'duration_evidence': str(evidence),
            'duration_receipt_sha256': recovery.sha(evidence / 'host.json'),
            'duration_qualification_sha256': receipt['qualification_sha256'],
            'series_evidence': str(Path(series['evidence_directory']).resolve(strict=True)),
            'candidate_evidence': receipt['duration_prerequisites']['candidate'],
            'reporting_evidence': receipt['duration_prerequisites']['reporting']}


def matching(record, artifact):
    if any(record.get(key) != artifact[key] for key in ('release', 'image_id')):
        raise ValueError('RELEASE_GATE_ARTIFACT_MISMATCH')


def assemble(record, *, helper_root, runtime_root, require_current_provider=True):
    """Rebuild the handoff from verified sources, never from stored pass flags."""
    checked = duration_evidence(record['duration_evidence'], runtime_root, record['image_id'])
    artifact = checked['artifact']
    matching(record, artifact)
    helper_release = candidate.source_identity(Path(helper_root))
    if (record['helper_release'] != helper_release
            or host.artifact.inputs(Path(helper_root)) != record['helper_inputs_sha256']):
        raise ValueError('RELEASE_GATE_HELPER_CHANGED')
    image = module('paper-image-check').verify(Path(record['image_evidence']),
                helper_root=Path(helper_root), runtime_root=Path(runtime_root))
    matching(image, artifact)
    if (image.get('status') != 'IMAGE_CHECK_PASSED'
            or image.get('helper_release') != helper_release
            or image.get('application_manifest_sha256') != artifact['application_manifest_sha256']
            or image.get('artifact_inputs_sha256') != artifact['artifact_inputs_sha256']
            or Path(image['source_qualification']).resolve() != Path(checked['series_evidence'])):
        raise ValueError('MATCHING_PRODUCTION_IMAGE_CHECK_REQUIRED')
    migration = module('paper-migration-check').verify(Path(record['migration_evidence']),
                image_id=artifact['image_id'], series_evidence=Path(checked['series_evidence']),
                storage_profile='row-checkpoint-v1')
    matching(migration, artifact)
    provider = verified_provider(Path(record['provider_evidence']), helper_root=Path(helper_root),
                runtime_root=Path(runtime_root), require_current=require_current_provider)
    matching(provider, artifact)
    if provider.get('target_session') != record['target_session']:
        raise ValueError('MATCHING_PROVIDER_SESSION_REQUIRED')
    return {**checked, 'version': 'paper-release-bundle-v1', **BOUNDARIES,
            'release': artifact['release'], 'image_id': artifact['image_id'],
            'helper_release': helper_release, 'helper_binding': image['helper_binding'],
            'helper_inputs_sha256': record['helper_inputs_sha256'],
            'target_session': record['target_session'],
            'image_evidence': str(Path(record['image_evidence']).resolve(strict=True)),
            'migration_evidence': str(Path(record['migration_evidence']).resolve(strict=True)),
            'provider_evidence': str(Path(record['provider_evidence']).resolve(strict=True)),
            'configuration_sha256': provider['configuration_sha256'],
            'model_authentication': provider['model_authentication'],
            'structured_response_capability': provider['structured_response_capability'],
            'migration_source_identity': migration['result']['source_identity'],
            'image_receipt_sha256': host.digest(image),
            'migration_receipt_sha256': host.digest(migration),
            'provider_receipt_sha256': host.digest(provider)}


def verify(evidence, *, helper_root, runtime_root=None, require_current_provider=True):
    evidence = Path(evidence).resolve(strict=True)
    record = read(evidence / 'gate.json')
    if (record.get('version') != VERSION or record.get('status') != PASSED
            or any(record.get(key) != value for key, value in BOUNDARIES.items())):
        raise ValueError('PASSED_PAPER_RELEASE_GATE_REQUIRED')
    runtime_root = Path(record['runtime_checkout']) if runtime_root is None else Path(runtime_root)
    bundle = assemble(record, helper_root=helper_root, runtime_root=runtime_root,
                      require_current_provider=require_current_provider)
    if record.get('bundle') != bundle or record.get('bundle_sha256') != host.digest(bundle):
        raise ValueError('RELEASE_GATE_EVIDENCE_CHANGED')
    return bundle


def verified_provider(evidence, *, helper_root, runtime_root, require_current):
    # Kept in one adapter because provider observation and current eligibility
    # are distinct; the latter may expire without altering historical evidence.
    provider = module('paper-provider-check')
    evidence = Path(evidence).resolve(strict=True)
    record = read(evidence / 'provider.json')
    proof = provider.verify(evidence, record)
    if (proof.get('strategy') != 'DEGEN' or not isinstance(proof.get('symbols'), list)
            or len(proof['symbols']) != 2 or set(proof['symbols']) != {'SPY', 'QQQ'}):
        raise ValueError('MATCHING_PROVIDER_STRATEGY_SCOPE_REQUIRED')
    artifact = recovery.pinned_runtime(host, Path(runtime_root), record['image_id'])
    if (record['artifact'] != artifact
            or record['harness_release'] != candidate.source_identity(Path(helper_root))
            or record['source_inputs_sha256'] != host.artifact.inputs(Path(helper_root))):
        raise ValueError('MATCHING_PROVIDER_HELPER_AND_RUNTIME_REQUIRED')
    if (require_current and provider.freshness(proof, datetime.now(UTC))['receipt_freshness']
            != 'CURRENT_SESSION_DIAGNOSTIC'):
        raise ValueError('CURRENT_SESSION_PROVIDER_DIAGNOSTIC_REQUIRED')
    return record


def start(checkout, target, *, duration, runtime_checkout, image_id, reuse=None):
    if os.geteuid() != 0:
        raise ValueError('ROOT_HOST_OPERATOR_REQUIRED')
    target = date.fromisoformat(target).isoformat()
    checkout, runtime_checkout, duration = (Path(p).resolve(strict=True)
                                            for p in (checkout, runtime_checkout, duration))
    helper_release = candidate.source_identity(ROOT)
    artifact = recovery.pinned_runtime(host, runtime_checkout, image_id)
    host.command(['git', '-C', str(ROOT), 'merge-base', '--is-ancestor',
                  candidate.source_identity(checkout), helper_release])
    host.command(['git', '-C', str(ROOT), 'merge-base', '--is-ancestor', artifact['release'], helper_release])
    # Do not even queue a second qualification worker alongside the duration.
    observed = host.status(duration)
    if (observed.get('worker', {}).get('Running') is not False
            or observed['worker'].get('Status') != 'exited'):
        raise ValueError('DURATION_STILL_RUNNING_OR_UNAVAILABLE')
    with locked():
        host.idle(checkout)
        host.resources.require_capacity(host.resources.PAPER)
        host.EVIDENCE.mkdir(mode=0o700, parents=True, exist_ok=True)
        output = Path(tempfile.mkdtemp(prefix='trade-bot-release-gate-', dir=host.EVIDENCE))
        source, runtime = output / 'source', output / 'runtime'
        for path, release in ((source, helper_release), (runtime, artifact['release'])):
            host.command(['git', '-C', str(ROOT), 'worktree', 'add', '--detach', str(path), release])
        record = {'version': VERSION, 'status': 'CREATED', **BOUNDARIES,
                  'release': artifact['release'], 'image_id': image_id,
                  'helper_release': helper_release, 'helper_inputs_sha256': host.artifact.inputs(ROOT),
                  'checkout': str(checkout), 'runtime_checkout': str(runtime),
                  'duration_evidence': str(duration), 'target_session': target,
                  'evidence_directory': str(output), 'unit': output.name + '.service',
                  'created_at': datetime.now(UTC).isoformat(), 'stages': [], 'active_stage': None,
                  'controller_timeout_seconds': CONTROLLER_SECONDS}
        if reuse is not None:
            old = read(Path(reuse).resolve(strict=True) / 'gate.json')
            if any(old.get(k) != record[k] for k in
                   ('version', 'release', 'image_id', 'helper_release', 'helper_inputs_sha256', 'duration_evidence')):
                raise ValueError('MATCHING_OFFLINE_REUSE_REQUIRED')
            # Historical provider observations are never silently reused for a
            # new session; independently verified offline receipts can be reused.
            for key in ('image_evidence', 'migration_evidence'):
                if old.get(key): record[key] = old[key]
            record['reused_offline_evidence'] = str(Path(reuse).resolve(strict=True))
        host.save(output / 'gate.json', record)
        launch = ['systemd-run', '--quiet', '--collect', '--unit=' + record['unit'],
                  '--property=Type=exec', f'--property=RuntimeMaxSec={CONTROLLER_SECONDS}',
                  '--property=KillMode=mixed', '--property=TimeoutStopSec=60', '--property=UMask=0077',
                  '--property=StandardOutput=append:' + str(output / 'controller.log'),
                  '--property=StandardError=inherit', '--expand-environment=no',
                  sys.executable, '-I', str(source / 'scripts/paper-release-gate.py'),
                  'worker', '--evidence', str(output)]
        status = 'STARTED'
        try:
            host.command(launch)
        except (OSError, ValueError, subprocess.SubprocessError):
            status = 'LAUNCH_UNCONFIRMED'
    return {'status': status, 'evidence_directory': str(output), 'live_enabled': False,
            'scope': 'Duration verification, production image, copy migration and authentic DEGEN inputs; no install or resume',
            'check_command': f'python3 {source}/scripts/paper-release-gate.py status --evidence {output}'}


def worker(output):
    output = Path(output).resolve(strict=True)
    if ROOT != output / 'source':
        raise ValueError('RETAINED_RELEASE_GATE_HELPER_REQUIRED')
    record = read(output / 'gate.json')
    if record.get('status') != 'CREATED' or record.get('stages'):
        raise ValueError('NEW_RELEASE_GATE_ONLY_NO_REPLAY')
    runtime, checkout = Path(record['runtime_checkout']), Path(record['checkout'])
    def persist():
        record['updated_at'] = datetime.now(UTC).isoformat()
        host.save(output / 'gate.json', record)
    def stage(name):
        record.update(status='RUNNING', active_stage=name)
        persist()
        if (candidate.source_identity(ROOT) != record['helper_release']
                or host.artifact.inputs(ROOT) != record['helper_inputs_sha256']):
            raise ValueError('RELEASE_GATE_HELPER_CHANGED')
        host.idle(checkout)
    def completed(name, value, path=None):
        record['stages'].append({'stage': name, 'status': value['status'],
                                 'evidence_directory': str(path) if path else None})
        persist()
    def interrupted(_signal, _frame):
        raise KeyboardInterrupt
    previous = signal.signal(signal.SIGTERM, interrupted)
    try:
        with locked():
            stage('duration')
            checked = duration_evidence(record['duration_evidence'], runtime, record['image_id'],
                                        allow_qualification=True)
            record['series_evidence'] = checked['series_evidence']
            completed('duration', {'status': 'PASSED'}, record['duration_evidence'])
            series = Path(checked['series_evidence'])
            stage('production-image')
            image_check = module('paper-image-check')
            if not record.get('image_evidence'):
                value = image_check.start(series, runtime, checkout)
                record['image_evidence'] = value['evidence_directory']
                persist()
            value = image_check.verify(Path(record['image_evidence']), helper_root=ROOT, runtime_root=runtime)
            completed('production-image', value, record['image_evidence'])
            stage('migration')
            migration = module('paper-migration-check')
            if not record.get('migration_evidence'):
                value = migration.start(series, checkout, storage_profile='row-checkpoint-v1')
                record['migration_evidence'] = value['evidence_directory']
                persist()
            value = migration.verify(Path(record['migration_evidence']), image_id=record['image_id'],
                                     series_evidence=series, storage_profile='row-checkpoint-v1')
            completed('migration', value, record['migration_evidence'])
            stage('provider')
            value = run_provider(checkout, record['target_session'], runtime, record['image_id'])
            record['provider_evidence'] = value['evidence_directory']
            persist()
            if value['status'] != 'PROVIDER_INPUTS_OBSERVED':
                record.update(status='BLOCKED', reason=value.get('reason') or value['status'])
                completed('provider', value, record['provider_evidence'])
                return record
            completed('provider', value, record['provider_evidence'])
            record['bundle'] = assemble(record, helper_root=ROOT, runtime_root=runtime)
            record['bundle_sha256'] = host.digest(record['bundle'])
            record.update(status=PASSED, active_stage=None)
            persist()
    except BaseException as exc:
        record.update(status='FAILED', error_class=type(exc).__name__)
        # Error messages are internal finite reason tokens; never echo provider
        # output, auth material or subprocess command lines into the receipt.
        if isinstance(exc, ValueError) and re.fullmatch('[A-Z0-9_:]+', str(exc)):
            record['reason'] = str(exc)
    finally:
        signal.signal(signal.SIGTERM, previous)
        persist()
    return record


def run_provider(checkout, target, runtime, image_id):
    return module('paper-provider-check').execute(checkout, target,
                runtime_checkout=runtime, image_id=image_id)


def status(output):
    output = Path(output).resolve(strict=True)
    record = read(output / 'gate.json')
    if record.get('version') != VERSION or record.get('unit') != output.name + '.service':
        raise ValueError('RELEASE_GATE_RECEIPT_REQUIRED')
    result = dict(record, observed_at=datetime.now(UTC).isoformat())
    if record['status'] == PASSED:
        try:
            verify(output, helper_root=output / 'source', runtime_root=Path(record['runtime_checkout']),
                   require_current_provider=False)
            result['historical_gate_verified'] = True
            provider = module('paper-provider-check').status(Path(record['provider_evidence']))
            result['provider_receipt_freshness'] = provider.get('receipt_freshness')
            result['paused_installation_current'] = provider.get('receipt_freshness') == 'CURRENT_SESSION_DIAGNOSTIC'
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
            result.update(status='INCOMPLETE', reason='RELEASE_GATE_EVIDENCE_UNVERIFIED',
                          verification_error_class=type(exc).__name__, paused_installation_current=False)
    elif record['status'] in ('CREATED', 'RUNNING'):
        observed = host.command(['systemctl', 'show', '--property=ActiveState', '--value', record['unit']])
        if observed not in ('active', 'activating'):
            result.update(status='INTERRUPTED', controller_state=observed)
    elif record['status'] == 'FAILED' and record.get('active_stage') == 'duration':
        # Surface the prerequisite's cause without qualifying, rerunning or
        # changing either retained result. Missing evidence must stay explicit.
        try:
            duration = host.status(Path(record['duration_evidence']))
            result['duration_result'] = {key: duration.get(key) for key in (
                'status', 'reason', 'worker', 'restart_count', 'memory_pressure',
                'failure_evidence', 'progress', 'activity_input_check')}
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
            result['duration_result'] = {'status': 'UNAVAILABLE', 'error_class': type(exc).__name__}
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    launch = sub.add_parser('start')
    launch.add_argument('--checkout', type=Path, required=True)
    launch.add_argument('--runtime-checkout', type=Path, required=True)
    launch.add_argument('--image-id', required=True)
    launch.add_argument('--duration-evidence', type=Path, required=True)
    launch.add_argument('--target-session', required=True)
    launch.add_argument('--reuse-offline-evidence', type=Path)
    for operation in ('worker', 'status'):
        sub.add_parser(operation).add_argument('--evidence', type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    result = (start(args.checkout, args.target_session, duration=args.duration_evidence,
                    runtime_checkout=args.runtime_checkout, image_id=args.image_id,
                    reuse=args.reuse_offline_evidence) if args.operation == 'start'
              else worker(args.evidence) if args.operation == 'worker' else status(args.evidence))
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['status'] in (PASSED, 'STARTED', 'RUNNING', 'CREATED') else 1)
