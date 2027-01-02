#!/usr/bin/env python3
"""Build a fresh PAPER image and validate the stopped December 21 plan offline.

No provider access, account mounts, installation or qualification. The host
passes only the saved schemas and the read plan through stdin.
"""
import hashlib
import importlib.util
import json
import os
import re
import signal
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGE = Path('/root/paper-schema-1221')
GATE = 'trade-bot-release-gate-n6tauiu8'
PRIOR = '0126433ae39f4e960718caf771af5f3d63afe969'
RAW = '02bd3894fe1fd865506236ac60cdaa5c5864f392623a627527e770ed43c22430'
CONTRACT = '14fcc6a7745ee3920709df5ad5f48d539ff4c47b4ccc54f2dcff503b7898524e'
PASSED = 'OFFLINE_SCHEMA_PLAN_VERIFIED'


def replay(payload):
    # This path runs inside the new image, with its installed app and no client.
    from app.options import read_gateway as gateway
    from app.options.read_mapping import reviewed_schemas

    actual = reviewed_schemas(gateway.ReadSchemas.model_validate(payload['schemas']))
    if actual.sha256 != RAW or gateway.schema_contract_digest(actual.tools) != CONTRACT:
        raise ValueError('Unexpected schema identity')
    plan = gateway.CapturePlan.model_validate(payload['plan'])
    if (plan.symbols != ('SPY', 'QQQ') or plan.instrument_ids
            or [(c.label, c.tool, c.arguments) for c in plan.calls] != [
                ('equities', 'get_equity_quotes', {'symbols': ['SPY', 'QQQ']}),
                ('spy-chains', 'get_option_chains', {'underlying_symbol': 'SPY'}),
                ('qqq-chains', 'get_option_chains', {'underlying_symbol': 'QQQ'})]):
        raise ValueError('Unexpected context plan')
    # Exercise cross-revision pinning, never the same-digest shortcut.
    tools = json.loads(Path(gateway.__file__).with_name('read_contract.json').read_bytes())
    baseline = actual.model_copy(update={'tools': tools, 'sha256': gateway.REVIEWED_SCHEMA_SHA256})
    reader = gateway.OptionReadGateway(None)
    reader.schemas = actual
    reader.validate_plan(plan, baseline)
    return PASSED


def retained(preflight):
    def read(path):
        preflight.connected.private(path.parent, True)
        preflight.connected.private(path)
        if path.stat().st_size > 1024 * 1024:
            raise ValueError('Oversized receipt')
        return path.read_bytes()

    evidence = preflight.host.EVIDENCE
    gate = json.loads(read(evidence / GATE / 'gate.json'))
    directory = Path(gate['provider_evidence'])
    if (gate['status'] != 'BLOCKED' or gate['release'] != PRIOR or directory.parent != evidence
            or not re.fullmatch('trade-bot-provider-[a-z0-9_]{8}', directory.name)):
        raise ValueError('Unexpected gate')
    provider = json.loads(read(directory / 'provider.json'))
    blob = read(directory / 'catalog.json')
    last = provider['stages'][-1]
    if (provider['status'] != 'BLOCKED' or provider['release'] != PRIOR
            or provider['target_session'] != '2026-12-21' or last['stage'] != 'catalog'
            or hashlib.sha256(blob).hexdigest() != last['sha256']):
        raise ValueError('Unverified catalog')
    catalog = json.loads(blob)
    failure = catalog['failure']
    path = Path(catalog['evidence_directory'])
    if (not re.fullmatch('/root/trade-bot-options-proof-[a-z0-9_]{8}', str(path))
            or failure['stage'] != 'VALIDATE_PLAN' or failure['completed_reads'] != 0
            or failure['schema_sha256'] != RAW or failure['schema_contract_sha256'] != CONTRACT):
        raise ValueError('Unexpected failure')
    result = json.loads(read(path / 'context.json'))['result']
    if (result['status'] != 'FAILED' or result['observations'] or result['schemas']['sha256'] != RAW
            or result['failure']['stage'] != 'VALIDATE_PLAN'
            or not any(c['error_class'] == 'SchemaContractChanged' for c in result['failure']['causes'])):
        raise ValueError('Unexpected context')
    return {'schemas': result['schemas'], 'plan': result['plan']}


def isolated(image, payload):
    args = ['docker', 'run', '--rm', '--pull=never', '-i', '--network=none', '--read-only',
            '--cap-drop=ALL', '--security-opt=no-new-privileges:true', '--cpus=1', '--memory=512m',
            '--memory-swap=512m', '--pids-limit=64', '--user=10001:10001', image, 'python', '-IB',
            '/opt/trade-bot/scripts/paper-schema-check.py', 'replay']
    result = subprocess.run(args, input=json.dumps(payload), capture_output=True, text=True, timeout=45)
    if result.returncode or result.stdout.strip() != PASSED:
        raise ValueError('Offline plan verification failed')


def build_capacity(storage, path):
    # Build space is distinct from the later candidate forecast.
    fs = os.statvfs(path)
    free = fs.f_frsize * fs.f_bavail
    needed = (2048 + storage.RESERVE_MIB) * storage.MIB
    ok = (0 <= fs.f_bavail <= fs.f_bfree <= fs.f_blocks and free >= needed
          and storage.JOB_INODES + storage.RESERVE_INODES <= fs.f_favail <= fs.f_ffree <= fs.f_files)
    return {'available_bytes': free, 'minimum_bytes': needed, 'available_inodes': fs.f_favail,
            'status': 'SCENARIO_FITS' if ok else 'INSUFFICIENT_SPACE'}


def prepare(preflight, record):
    host = preflight.host
    preflight.connected.private(STAGE, True)
    if (ROOT != STAGE / 'source' or os.geteuid() != 0
            or host.artifact.PIN_ENV in os.environ or host.artifact.RUNTIME_ENV in os.environ):
        raise ValueError('Dedicated unpinned source required')
    release = preflight.candidate.source_identity(ROOT)
    record.update(release=release, step='RETAINED_CATALOG')
    payload = retained(preflight)
    record.update(schema_sha256=RAW, schema_contract_sha256=CONTRACT)
    record['step'] = 'CAPACITY'
    checkout = Path('/opt/trade-bot-dashboard')
    host.command(['git', '-C', str(ROOT), 'merge-base', '--is-ancestor',
                  preflight.candidate.source_identity(checkout), release])
    host.idle(checkout)
    host.resources.require_capacity(host.resources.PAPER)
    docker = Path(host.command(['docker', 'info', '--format', '{{.DockerRootDir}}']))
    storage = preflight.module('paper-storage')
    if not docker.is_absolute():
        raise ValueError('Unknown Docker storage')
    for name, path in [('stage', STAGE), ('docker', docker)]:
        space = build_capacity(storage, path)
        record[name + '_space'] = space
        if space['status'] != 'SCENARIO_FITS':
            raise ValueError('Insufficient build space')
    record['step'] = 'BUILD_ONCE'
    output = STAGE / 'build'
    output.mkdir(mode=0o700)
    try:
        host.save(output / 'check.json', record)
        image = host.artifact.build(ROOT, output, release, command=host.command)
        record.update(image_id=image, step='IMAGE_IDENTITY')
        runtime = preflight.recovery.pinned_runtime(host, ROOT, image)
        if runtime['release'] != release or runtime['image_id'] != image:
            raise ValueError('Unexpected application image')
        record['step'] = 'VALIDATE_PLAN'
        isolated(image, payload)
        record.update(step='STORAGE_FORECAST', plan=PASSED)
        record['candidate_forecast'] = storage.forecast(host.EVIDENCE)
        record.update(status=PASSED, step='COMPLETE')
    finally:
        host.save(output / 'check.json', record)


def main():
    record = dict(scope='OFFLINE_SAVED_SCHEMA_ONLY', status='BLOCKED', step='PREFLIGHT',
                  provider_calls=0, orders_submitted=0, qualified=False, installation_started=False,
                  daily_paper_resumed=False, live_enabled=False)
    try:
        spec = importlib.util.spec_from_file_location('preflight', ROOT / 'scripts/paper-preflight.py')
        preflight = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(preflight)
        with preflight.locked(preflight.LOCK), preflight.locked(preflight.host.LOCK):
            prepare(preflight, record)
    except (OSError, ValueError, KeyError, IndexError, TypeError, RuntimeError, subprocess.SubprocessError) as exc:
        record.update(status='BLOCKED', error_class=type(exc).__name__)
        if str(exc) in {'HOST_MEMORY_HEADROOM_REQUIRED', 'REQUESTED_HOST_CPUS_UNAVAILABLE',
                        'CLEAN_PINNED_CANDIDATE_REQUIRED', 'SCHEDULER_NOT_PAUSED_OR_REVIEW_HELD',
                        'WORKER_ALREADY_RUNNING', 'IMAGE_BUILD_FAILED', 'Insufficient build space',
                        'Unexpected gate', 'Unverified catalog', 'Unexpected failure', 'Unexpected context'}:
            record['reason'] = str(exc)
    print(json.dumps(record, indent=2))
    return 0 if record['status'] == PASSED else 1


if __name__ == '__main__':
    if sys.argv[1:] == ['replay']:
        signal.alarm(30)
        print(replay(json.load(sys.stdin)))
    elif sys.argv[1:] == ['prepare']:
        raise SystemExit(main())
    else:
        raise SystemExit('Use prepare')
