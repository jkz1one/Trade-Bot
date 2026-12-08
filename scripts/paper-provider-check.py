#!/usr/bin/env python3
"""Bounded authentic DEGEN input check on an existing immutable PAPER image.

No build, recovery rerun, owner mount, generation, deployment or daily resume.
The receipt proves three original observations and model metadata authentication,
never sustained health or structured-response capability.
"""

import argparse
import importlib.util
import json
import os
import signal
import subprocess
import sys
import tempfile
from datetime import UTC, date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCK = Path('/run/lock/trade-bot-paper-provider.lock')
CONTROLLER_SECONDS = 780  # window 45 + capture 210 + inputs 240 + replay 60 + metadata 45 + cleanup.
RECEIPT_FRESHNESS_SECONDS = 300  # Diagnostic age only; never a quote/admission lease.
STAGES = ('window', 'catalog', 'inputs', 'proof', 'model')
OUTCOMES = ('WINDOW_OPEN', 'CATALOG_CAPTURED', 'INPUTS_OBSERVED', 'RAW_INPUTS_REPLAY_VERIFIED',
            'MODEL_METADATA_AUTHENTICATED')
SUCCESS = 'PROVIDER_INPUTS_OBSERVED'

spec = importlib.util.spec_from_file_location('provider_preflight', ROOT / 'scripts/paper-preflight.py')
preflight = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preflight)
host, candidate, recovery, connected = preflight.host, preflight.candidate, preflight.recovery, preflight.connected


def start(checkout, target_session, *, runtime_checkout, image_id, detached=True):
    target_session = date.fromisoformat(target_session).isoformat()
    if os.geteuid() != 0:
        raise ValueError('ROOT_HOST_OPERATOR_REQUIRED')
    inherited = os.environ.get(host.artifact.PIN_ENV)
    if inherited is not None and inherited != image_id:
        raise ValueError('EXPLICIT_PROVIDER_IMAGE_SELECTION_REQUIRED')
    checkout = checkout.resolve(strict=True)
    helper = candidate.source_identity(ROOT)
    artifact = recovery.pinned_runtime(host, runtime_checkout, image_id)
    # The installed host helper may already be newer than the qualified runtime.
    # Both must belong to this reviewed helper history; they need not be equal.
    host.command(['git', '-C', str(ROOT), 'merge-base', '--is-ancestor',
                  candidate.source_identity(checkout), helper])
    with preflight.locked(LOCK), preflight.locked(host.LOCK):
        host.idle(checkout)
        host.resources.require_capacity(host.resources.PAPER)
    host.EVIDENCE.mkdir(mode=0o700, parents=True, exist_ok=True)
    connected.private(host.EVIDENCE, True)
    output = Path(tempfile.mkdtemp(prefix='trade-bot-provider-', dir=host.EVIDENCE))
    for name, release in (('source', helper), ('runtime', artifact['release'])):
        host.command(['git', '-C', str(ROOT), 'worktree', 'add', '--detach', str(output / name), release])
    record = {'version': 'paper-provider-check-v1', 'status': 'CREATED',
              'release': artifact['release'], 'harness_release': helper, 'image_id': image_id,
              'artifact': artifact, 'checkout': str(checkout), 'runtime_checkout': str(output / 'runtime'),
              'source_inputs_sha256': host.artifact.inputs(ROOT), 'target_session': target_session,
              'unit': output.name + '.service', 'created_at': datetime.now(UTC).isoformat(),
              'controller_timeout_seconds': CONTROLLER_SECONDS, 'stages': [], 'active_stage': None,
              'live_enabled': False, 'daily_paper_resumed': False, 'full_release_qualified': False,
              'trading_ready': False, 'connected_health': 'UNVERIFIED',
              'owner_modified': False, 'model_calls': 0, 'orders_submitted': 0,
              'model_authentication': 'UNVERIFIED', 'sustained_freshness': 'UNVERIFIED',
              'structured_response_capability': 'UNVERIFIED', 'metadata_requests': 0, 'entitlement': 'UNKNOWN'}
    host.save(output / 'provider.json', record)
    if not detached:
        retained_spec = importlib.util.spec_from_file_location('retained_provider_check',
            output / 'source/scripts/paper-provider-check.py')
        retained = importlib.util.module_from_spec(retained_spec)
        retained_spec.loader.exec_module(retained)
        retained.worker(output)
        return retained.status(output)
    command = ['systemd-run', '--quiet', '--collect', '--unit=' + record['unit'],
        '--property=Type=exec', f'--property=RuntimeMaxSec={CONTROLLER_SECONDS}',
        '--property=KillMode=mixed', '--property=TimeoutStopSec=60', '--property=UMask=0077',
        '--property=StandardOutput=append:' + str(output / 'controller.log'),
        '--property=StandardError=inherit', '--expand-environment=no', sys.executable, '-I',
        str(output / 'source/scripts/paper-provider-check.py'), 'worker', '--evidence', str(output)]
    observed = 'STARTED'
    try:
        host.command(command)
    except (OSError, ValueError, subprocess.SubprocessError):
        observed = 'LAUNCH_UNCONFIRMED'
    return {'status': observed, 'release': record['release'], 'image_id': image_id,
            'evidence_directory': str(output),
            'check_command': f'python3 {output}/source/scripts/paper-provider-check.py status --evidence {output}',
            'scope': 'Three DEGEN input samples, offline replay and enrolled-model metadata only', 'live_enabled': False}


def execute(checkout, target_session, *, runtime_checkout, image_id):
    """Synchronous stage for an already detached, deadline-bounded release worker."""
    return start(checkout, target_session, runtime_checkout=runtime_checkout,
                 image_id=image_id, detached=False)


def source_receipts(catalog, inputs):
    result = {}
    for kind, directory in (('catalog', Path(catalog)), ('inputs', Path(inputs))):
        connected.private(directory, True)
        paths = sorted(directory.iterdir())
        required = ({'report.json', 'contracts.json', 'quotes-1.json', 'quotes-2.json', 'quotes-3.json'}
                    if kind == 'catalog' else {'report.json'} |
                    {f'sample-{i}-{suffix}.json' for i in range(1, 4) for suffix in ('plan', 'capture', 'result')})
        if not required <= {p.name for p in paths} or len(paths) > 96:
            raise ValueError('COMPLETE_PROVIDER_ARTIFACTS_REQUIRED')
        for path in paths:
            connected.private(path)
            if path.suffix != '.json' or path.stat().st_size > 8 * 1024 * 1024:
                raise ValueError('BOUNDED_PROVIDER_ARTIFACT_REQUIRED')
            result[kind + '/' + path.name] = recovery.sha(path)
    return result


def configuration():
    result = preflight.configuration()
    for name in ('runtime.json', 'manifest.json'):
        path = connected.STATE / 'config' / name
        connected.private(path)
        result[str(path)] = recovery.sha(path)
    return result


def credential_identity():
    path = connected.PROFILE_HOME / 'model_key'
    connected.private(path)
    info = path.stat()
    return {'path': str(path), 'device': info.st_dev, 'inode': info.st_ino,
            'mtime_ns': info.st_mtime_ns, 'ctime_ns': info.st_ctime_ns,
            'boundary': 'FILE_METADATA_ONLY_NO_KEY_CONTENT_OR_HASH'}


def model_check(output, record):
    name = output.name + '-model'
    identity = credential_identity()
    record['model_credential_identity'] = identity
    try:
        result = connected.h.docker('run', '--rm', '--name', name, '--network', 'bridge',
            *connected.isolation(), *connected.mount(ROOT / 'scripts/paper-model-check.py', '/model-check.py'),
            *connected.mount(connected.STATE / 'config', '/config'),
            *connected.mount(identity['path'], '/run/secrets/model'), record['image_id'],
            'python', '-I', '-W', 'error', '/model-check.py', '--config', '/config',
            '--key-file', '/run/secrets/model', '--expected-host-key', identity['path'],
            timeout=45, allow_failure=True)
    except subprocess.TimeoutExpired:
        return {'status': 'MODEL_METADATA_UNAVAILABLE', 'reason': 'HOST_MODEL_METADATA_TIMEOUT',
                'authentication': 'UNVERIFIED', 'structured_response_capability': 'UNVERIFIED',
                'model_calls': 0, 'live_enabled': False}
    finally:
        connected.h.docker('rm', '--force', name, timeout=30, allow_failure=True)
    if credential_identity() != identity:
        raise ValueError('MODEL_CREDENTIAL_CHANGED_DURING_CHECK')
    if len(result.stdout) > 16384:
        raise ValueError('MODEL_METADATA_REPORT_INVALID')
    value = json.loads(result.stdout)
    if (value.get('version') != 'paper-model-metadata-v1'
            or value.get('status') not in ('MODEL_METADATA_AUTHENTICATED', 'MODEL_METADATA_UNAVAILABLE')
            or (result.returncode == 0) != (value['status'] == 'MODEL_METADATA_AUTHENTICATED')
            or any(value.get(k) is not False for k in ('owner_modified', 'live_enabled', 'trading_ready'))
            or any(type(value.get(k)) is not int or value[k] != 0 for k in
                   ('model_calls', 'orders_submitted', 'generated_tokens'))
            or value.get('structured_response_capability') != 'UNVERIFIED'):
        raise ValueError('MODEL_METADATA_REPORT_INVALID')
    return value


def replay(output, record):
    name = output.name + '-proof'
    proof = ROOT / 'scripts/paper-provider-proof.py'
    config = connected.STATE / 'config'
    try:
        result = connected.h.docker('run', '--rm', '--name', name, '--network', 'none',
            *connected.isolation(), *connected.mount(proof, '/proof.py'),
            *connected.mount(record['catalog'], '/catalog'), *connected.mount(record['inputs'], '/inputs'),
            *connected.mount(config / 'policy.json', '/config/policy.json'),
            *connected.mount(config / 'schemas.json', '/config/schemas.json'),
            record['image_id'], 'python', '-I', '-W', 'error', '/proof.py',
            '--catalog', '/catalog', '--inputs', '/inputs', '--policy', '/config/policy.json',
            '--schemas', '/config/schemas.json', '--target-session', record['target_session'],
            timeout=60, allow_failure=True)
    finally:
        connected.h.docker('rm', '--force', name, timeout=30, allow_failure=True)
    if result.returncode or len(result.stdout) > 65536:
        raise ValueError('PROVIDER_RAW_REPLAY_FAILED')
    value = json.loads(result.stdout)
    if (value.get('version') != 'paper-provider-proof-v1' or value.get('status') != OUTCOMES[3]
            or value.get('target_session') != record['target_session']
            or value.get('verified_samples') != 3 or value.get('live_enabled') is not False
            or value.get('provider_calls') is not False or value.get('trading_ready') is not False):
        raise ValueError('PROVIDER_RAW_REPLAY_REPORT_INVALID')
    return value


def identities(output, record):
    source = output / 'source'
    if (candidate.source_identity(source) != record['harness_release']
            or host.artifact.inputs(source) != record['source_inputs_sha256']
            or Path(record['runtime_checkout']) != output / 'runtime'
            or recovery.pinned_runtime(host, output / 'runtime', record['image_id']) != record['artifact']
            or record['release'] != record['artifact']['release']):
        raise ValueError('PROVIDER_SOURCE_OR_IMAGE_CHANGED')


def worker(output):
    output = output.resolve(strict=True)
    if ROOT != output / 'source':
        raise ValueError('RETAINED_PROVIDER_SOURCE_REQUIRED')
    connected.private(output, True)
    connected.private(output / 'provider.json')
    record = json.loads((output / 'provider.json').read_text())
    if record['status'] != 'CREATED' or record['stages']:
        raise ValueError('NEW_PROVIDER_CHECK_ONLY_NO_REPLAY')

    def persist():
        record['updated_at'] = datetime.now(UTC).isoformat()
        host.save(output / 'provider.json', record)

    def interrupted(_signal, _frame):
        raise KeyboardInterrupt

    previous = signal.signal(signal.SIGTERM, interrupted)
    try:
        with preflight.locked(LOCK), preflight.locked(host.LOCK):
            identities(output, record)
            host.idle(Path(record['checkout']))
            host.resources.require_capacity(host.resources.PAPER)
            record.update(status='RUNNING', active_stage='window')
            persist()
            # A closed target session spends no provider calls or credential reads.
            for stage, expected in zip(STAGES, OUTCOMES, strict=True):
                record['active_stage'] = stage
                persist()
                identities(output, record)
                host.idle(Path(record['checkout']))
                if stage == 'window':
                    value = preflight.market_window(output, record['image_id'], record['target_session'])
                else:
                    if stage == 'catalog':
                        record['configuration_sha256'] = configuration()
                    elif configuration() != record['configuration_sha256']:
                        raise ValueError('PROVIDER_CONFIGURATION_CHANGED')
                    if stage == 'model':
                        value = model_check(output, record)
                        record.update(model_authentication=value.get('authentication', 'UNVERIFIED'),
                                      metadata_requests=value.get('metadata_requests'))
                    elif stage == 'proof':
                        record['source_receipts'] = source_receipts(record['catalog'], record['inputs'])
                        value = replay(output, record)
                        if source_receipts(record['catalog'], record['inputs']) != record['source_receipts']:
                            raise ValueError('PROVIDER_EVIDENCE_CHANGED_DURING_REPLAY')
                    else:
                        value = preflight.provider('capture-session' if stage == 'catalog' else 'check-degen-inputs',
                            record['target_session'], record['image_id'], record['release'],
                            catalog=record.get('catalog'))
                        if value.get('evidence_directory'):
                            record[stage] = value['evidence_directory']
                    if configuration() != record['configuration_sha256']:
                        raise ValueError('PROVIDER_CONFIGURATION_CHANGED')
                host.save(output / (stage + '.json'), value)
                record['stages'].append({'stage': stage, 'status': value['status'],
                                         'sha256': recovery.sha(output / (stage + '.json'))})
                persist()
                if value['status'] != expected:
                    record.update(status='NOT_TESTED' if value['status'] == 'NOT_TESTED' else 'BLOCKED')
                    return record
            record.update(status=SUCCESS, active_stage=None)
            verify(output, record)
    except BaseException as exc:
        record.update(status='INTERRUPTED' if isinstance(exc, (KeyboardInterrupt, SystemExit)) else 'FAILED',
                      error_class=type(exc).__name__, reason='PROVIDER_CHECK_DID_NOT_COMPLETE')
        if isinstance(exc, (KeyboardInterrupt, SystemExit)):
            raise
    finally:
        # Only this helper's offline proof/window names can remain after signal interruption.
        for suffix in ('-window', '-proof', '-model'):
            try:
                connected.h.docker('rm', '--force', output.name + suffix, timeout=30, allow_failure=True)
            except (OSError, ValueError, subprocess.SubprocessError):
                record['cleanup_unconfirmed'] = True
        signal.signal(signal.SIGTERM, previous)
        if record.get('cleanup_unconfirmed') and record['status'] == SUCCESS:
            record.update(status='INCOMPLETE', reason='PROVIDER_CLEANUP_UNCONFIRMED')
        persist()
    return record


def verify(output, record):
    identities(output, record)
    if (record.get('version') != 'paper-provider-check-v1' or record.get('status') != SUCCESS
            or record.get('unit') != output.name + '.service'
            or [s['stage'] for s in record['stages']] != list(STAGES)
            or [s['status'] for s in record['stages']] != list(OUTCOMES)
            or any(record.get(k) is not False for k in
                   ('live_enabled', 'daily_paper_resumed', 'full_release_qualified', 'trading_ready', 'owner_modified'))
            or record.get('model_calls') != 0 or record.get('orders_submitted') != 0
            or record.get('connected_health') != 'UNVERIFIED'
            or record.get('model_authentication') != 'METADATA_AUTHENTICATED'
            or record.get('metadata_requests') != 1
            or record.get('structured_response_capability') != 'UNVERIFIED'
            or record.get('sustained_freshness') != 'UNVERIFIED'
            or record.get('entitlement') != 'UNKNOWN'
            or record.get('cleanup_unconfirmed')
            or configuration() != record['configuration_sha256']
            or credential_identity() != record['model_credential_identity']
            or source_receipts(record['catalog'], record['inputs']) != record['source_receipts']
            or any(recovery.sha(output / (s['stage'] + '.json')) != s['sha256'] for s in record['stages'])):
        raise ValueError('MATCHING_PROVIDER_EVIDENCE_REQUIRED')
    proof = json.loads((output / 'proof.json').read_text())
    model = json.loads((output / 'model.json').read_text())
    if (proof.get('status') != OUTCOMES[3] or proof.get('target_session') != record['target_session']
            or proof.get('report_sha256') != record['source_receipts']['inputs/report.json']):
        raise ValueError('PROVIDER_PROOF_BINDING_CHANGED')
    if (model.get('status') != OUTCOMES[-1] or model.get('authentication') != 'METADATA_AUTHENTICATED'
            or model.get('metadata_requests') != 1
            or model.get('structured_response_capability') != 'UNVERIFIED'):
        raise ValueError('MODEL_METADATA_PROOF_REQUIRED')
    return proof


def freshness(proof, now):
    checked = datetime.fromisoformat(proof['last_checked_at'])
    opened, closed = (datetime.fromisoformat(proof[k]) for k in ('session_open', 'session_close'))
    age = (now - checked).total_seconds()
    return {'receipt_freshness': 'CURRENT_SESSION_DIAGNOSTIC' if
            opened <= checked <= now < closed and 0 <= age <= RECEIPT_FRESHNESS_SECONDS else 'STALE',
            'receipt_age_seconds': age, 'maximum_receipt_age_seconds': RECEIPT_FRESHNESS_SECONDS,
            'boundary': 'DIAGNOSTIC_RECENCY_NOT_TRADING_QUOTE_FRESHNESS'}


def status(output):
    output = output.resolve(strict=True)
    connected.private(output, True)
    connected.private(output / 'provider.json')
    record = json.loads((output / 'provider.json').read_text())
    if record.get('version') != 'paper-provider-check-v1' or record.get('unit') != output.name + '.service':
        raise ValueError('PROVIDER_RECEIPT_REQUIRED')
    now = datetime.now(UTC)
    result = dict(record, evidence_directory=str(output), observed_at=now.isoformat(),
                  historical_observation_verified=False)
    if record['status'] == SUCCESS:
        try:
            proof = verify(output, record)
            result.update(historical_observation_verified=True, proof=proof, **freshness(proof, now))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            result.update(status='INCOMPLETE', reason='PROVIDER_EVIDENCE_UNVERIFIED',
                          verification_error_class=type(exc).__name__)
    elif record['status'] in ('CREATED', 'RUNNING'):
        state = host.command(['systemctl', 'show', '--property=ActiveState', '--value', record['unit']])
        if state not in ('active', 'activating'):
            result.update(status='INTERRUPTED', controller_state=state)
    if record['stages'] and record['status'] != SUCCESS:
        last = record['stages'][-1]
        try:
            path = output / (last['stage'] + '.json')
            if last['stage'] in STAGES and recovery.sha(path) == last['sha256']:
                result['last_stage_result'] = json.loads(path.read_text())
        except (OSError, ValueError, KeyError, TypeError):
            result['last_stage_result'] = {'status': 'UNAVAILABLE'}
    return result


def main(argv=None):
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    launch = sub.add_parser('start')
    for name in ('checkout', 'runtime-checkout'):
        launch.add_argument('--' + name, type=Path, required=True)
    for name in ('image-id', 'target-session'):
        launch.add_argument('--' + name, required=True)
    for name in ('worker', 'status'):
        sub.add_parser(name).add_argument('--evidence', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = (start(args.checkout, args.target_session, runtime_checkout=args.runtime_checkout,
                        image_id=args.image_id) if args.operation == 'start' else
                  worker(args.evidence) if args.operation == 'worker' else status(args.evidence))
    except Exception as exc:  # noqa: BLE001 -- Public boundary never emits provider/credential text.
        result = {'status': 'FAILED', 'error_class': type(exc).__name__,
                  'reason': 'PROVIDER_CHECK_REJECTED', 'live_enabled': False}
    print(json.dumps(result, indent=2))
    return 0 if result['status'] in ('STARTED', 'CREATED', 'RUNNING', SUCCESS) else 1


if __name__ == '__main__':
    raise SystemExit(main())
