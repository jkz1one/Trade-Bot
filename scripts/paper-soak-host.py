#!/usr/bin/env python3
"""Detached, credential-free offline qualification; never install or resume PAPER."""

import argparse
import fcntl
import hashlib
import importlib.util
import json
import os
import re
import shutil
import signal
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
import uuid
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = Path('/var/lib/trade-bot-paper-soak')
LOCK = Path('/run/lock/trade-bot-paper-soak.lock')
LABEL = 'trade-bot.offline-soak-v1'
SECONDS = 21480
PROFILES = {'entry': 335, 'entry-repeat': 1005, 'duration': SECONDS}
ACTIVITY_PROFILE = 'same-owner-targets-v2'
REPORTING_SECONDS = 390  # Two slots, with a fixed 90 seconds after the second opens.


def workload_seconds(profile, activity_profile=None):
    if activity_profile is not None:
        if activity_profile != ACTIVITY_PROFILE:
            raise ValueError('BOUND_ACTIVITY_HARNESS_REQUIRED')
        activity_slots(profile)
        if profile == 'entry':
            return REPORTING_SECONDS
    return PROFILES[profile]


def activity_slots(profile):
    """A short two-cycle probe or six entries spread across the full session."""
    if profile not in ('entry', 'duration'):
        raise ValueError('ACTIVITY_PROFILE_REQUIRES_ENTRY_OR_DURATION')
    return (0, 1) if profile == 'entry' else (0, 12, 24, 36, 48, 60)


MEMORY = 1024**3
_resource_spec = importlib.util.spec_from_file_location(
    'paper_resources', Path(__file__).with_name('paper-resources.py'))
resources = importlib.util.module_from_spec(_resource_spec)
_resource_spec.loader.exec_module(resources)
_artifact_spec = importlib.util.spec_from_file_location(
    'paper_artifact', Path(__file__).with_name('paper-artifact.py'))
artifact = importlib.util.module_from_spec(_artifact_spec)
_artifact_spec.loader.exec_module(artifact)
BUILD_INPUTS = artifact.BUILD_INPUTS
PINNED_VERSIONS = ('paper-soak-host-v3', 'paper-soak-host-v4')
RUN_ARGS = ['--output', '/evidence/run', '--seconds', str(SECONDS), '--seed-mib', '112',
            '--cpus', '1', '--profile-opening-restore']


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     allow_nan=False).encode()).hexdigest()


def artifact_inputs(root, *, kind=None):
    """Identity of the in-image application, fixtures, scripts and pinned dependencies."""
    if kind is not None:
        if kind != artifact.KIND:
            raise ValueError('PRODUCTION_RUNTIME_IMAGE_REQUIRED')
        return artifact.inputs(root)
    files = {}
    for name in ('app', 'tests', 'scripts', 'examples', 'requirements-runtime.lock',
                 'requirements-build.lock', 'requirements-dev.lock', 'pyproject.toml', 'README.md'):
        path = root / name
        for item in sorted(path.rglob('*')) if path.is_dir() else [path]:
            if item.is_file() and '__pycache__' not in item.parts and item.suffix != '.pyc':
                files[str(item.relative_to(root))] = hashlib.sha256(item.read_bytes()).hexdigest()
    return digest(files)


def workload(manifest):
    return digest({k: manifest[k] for k in ('artifact_inputs_sha256', 'profile', 'resources')}
                  | ({'artifact_kind': manifest['artifact_kind']} if 'artifact_kind' in manifest else {})
                  | ({'harness': manifest['harness']} if 'harness' in manifest else {})
                  | ({'activity_profile': manifest['activity_profile'],
                      'entry_slots': activity_slots(manifest['profile']), 'storage_profile': 'row-checkpoint-v1'}
                     if 'activity_profile' in manifest else {})
                  | ({'prerequisites_sha256': manifest['prerequisites_sha256']}
                     if 'prerequisites_sha256' in manifest else {})
                  | {'seconds': workload_seconds(manifest['profile'], manifest.get('activity_profile')), 'seed_mib': 112,
                     'storage': 'DETACHED', 'feed_recoveries': 0, 'opening_profile': True})


def checked_manifest(value):
    keys = {'run_id', 'profile', 'release', 'image_id', 'application_manifest_sha256',
            'artifact_inputs_sha256', 'workload_sha256', 'resources'}
    if isinstance(value, dict) and 'artifact_kind' in value:
        if value['artifact_kind'] != artifact.KIND:
            raise ValueError('PRODUCTION_RUNTIME_IMAGE_REQUIRED')
        keys.add('artifact_kind')
    if isinstance(value, dict) and 'harness' in value:
        harness_module().checked(value['harness'])
        if value.get('artifact_kind') != artifact.KIND:
            raise ValueError('PRODUCTION_RUNTIME_IMAGE_REQUIRED')
        keys.add('harness')
    if isinstance(value, dict) and 'activity_profile' in value:
        if value['activity_profile'] != ACTIVITY_PROFILE or 'harness' not in value:
            raise ValueError('BOUND_ACTIVITY_HARNESS_REQUIRED')
        activity_slots(value.get('profile'))
        keys.add('activity_profile')
    if isinstance(value, dict) and 'prerequisites_sha256' in value:
        if value.get('profile') != 'duration' or 'activity_profile' not in value:
            raise ValueError('DURATION_PREREQUISITES_CONTRACT_REQUIRED')
        keys.add('prerequisites_sha256')
    if not isinstance(value, dict) or set(value) != keys or value.get('profile') not in PROFILES:
        raise ValueError('QUALIFICATION_MANIFEST_REQUIRED')
    patterns = {'run_id': r'[a-zA-Z0-9_-]{1,80}', 'release': r'[0-9a-f]{40}',
                'image_id': r'sha256:[0-9a-f]{64}'}
    patterns.update({k: r'[0-9a-f]{64}' for k in keys if k.endswith('_sha256')})
    if any(not isinstance(value[k], str) or not re.fullmatch(p, value[k]) for k, p in patterns.items()):
        raise ValueError('QUALIFICATION_MANIFEST_INVALID')
    resources.checked(value['resources'])
    if value['workload_sha256'] != workload(value):
        raise ValueError('QUALIFICATION_WORKLOAD_CHANGED')
    return value


def harness_module():
    # Lazy for old retained checker bundles, which intentionally have no overlay.
    spec = importlib.util.spec_from_file_location('soak_harness', Path(__file__).with_name('paper-soak-harness.py'))
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def verify_runtime_inputs(root, manifest):
    if 'harness' in manifest:
        harness_module().verify_runtime(root, manifest, artifact)
    elif artifact_inputs(root, kind=manifest.get('artifact_kind')) != manifest['artifact_inputs_sha256']:
        raise ValueError('QUALIFICATION_HARNESS_CHANGED')


def duration_prerequisites(candidate_path, reporting_path, identity):
    """Reverify existing stopped evidence; never launch or relabel a prerequisite."""
    candidate_path, reporting_path = (Path(p).resolve(strict=True) for p in (candidate_path, reporting_path))
    spec = importlib.util.spec_from_file_location('duration_candidate', Path(__file__).with_name('paper-candidate-check.py'))
    candidate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(candidate)
    record = json.loads((candidate_path / 'candidate.json').read_text())
    if record.get('storage_profile') != 'row-checkpoint-v1':
        raise ValueError('LOADED_ROW_CHECKPOINT_RECOVERY_REQUIRED')
    stages = candidate.verified_stages(candidate_path, record)
    source = json.loads((Path(stages[0]['evidence_directory']) / 'host.json').read_text())
    reporter = json.loads((reporting_path / 'host.json').read_text())
    if (any(source.get(k) != v or reporter.get(k) != v for k, v in identity.items())
            or reporter.get('version') != 'paper-soak-host-v4'
            or reporter.get('profile') != 'entry' or not reporter.get('harness')
            or reporter.get('activity_profile') != ACTIVITY_PROFILE
            or status(reporting_path)['status'] != 'ENTRY_GATE_PASSED'):
        raise ValueError('MATCHING_PASSED_RUNTIME_AND_REPORTER_REQUIRED')
    bound_manifest(reporting_path, reporter)
    if json.loads((reporting_path / 'host.json').read_text()) != reporter:
        raise ValueError('REPORTING_EVIDENCE_CHANGED_DURING_READ')
    return {'version': 'paper-duration-prerequisites-v1', 'candidate': str(candidate_path),
            'reporting': str(reporting_path), 'identity': identity, 'candidate_sha256': digest(record),
            'stages': stages, 'reporting_sha256': digest(reporter),
            'reporting_harness_sha256': digest(reporter['harness']),
            'reporting_qualification_sha256': reporter['qualification_sha256']}


def verify_duration_prerequisites(receipt):
    expected = receipt.get('duration_prerequisites')
    if (not isinstance(expected, dict) or digest(expected) != receipt.get('prerequisites_sha256')
            or expected.get('reporting_harness_sha256') != digest(receipt.get('harness'))
            or expected.get('identity') != {k: receipt[k] for k in
                ('release', 'image_id', 'application_manifest_sha256', 'artifact_inputs_sha256', 'resources')}
            or duration_prerequisites(expected['candidate'], expected['reporting'], expected['identity']) != expected):
        raise ValueError('DURATION_PREREQUISITES_CHANGED')


def inspect_image(receipt):
    image, = json.loads(command(['docker', 'image', 'inspect', receipt['image_id']]))
    if receipt.get('version') == 'paper-soak-host-v4':
        return artifact.check(image, receipt['release'], expected=receipt['image_id'], qualification=True)
    if (image['Id'] != receipt['image_id'] or
            (image['Config'].get('Labels') or {}).get('trade-bot.offline-soak.release') != receipt['release']):
        raise ValueError('ARTIFACT_IMAGE_IDENTITY_MISMATCH')


def reusable_artifact(output, release, inputs, resource_profile):
    output = output.resolve(strict=True)
    previous = json.loads((output / 'host.json').read_text())
    if (previous.get('version') != 'paper-soak-host-v4' or previous.get('release') != release
            or previous.get('artifact_kind') != artifact.KIND
            or previous.get('artifact_inputs_sha256') != inputs or previous.get('profile') != 'entry'
            or previous.get('resources') != resources.limits(resource_profile)
            or status(output)['status'] != 'ENTRY_GATE_PASSED'):
        raise ValueError('VERIFIED_MATCHING_ENTRY_ARTIFACT_REQUIRED')
    inspect_image(previous)
    return previous


def run_args(profile, resource_profile=resources.BASELINE, *, activity_profile=None):
    if profile not in PROFILES:
        raise ValueError('KNOWN_QUALIFICATION_PROFILE_REQUIRED')
    args = list(RUN_ARGS)
    contract = resources.limits(resource_profile)
    args[args.index('--cpus') + 1] = str(contract['cpus'])
    if resource_profile != resources.BASELINE:
        args.extend(['--memory-mib', str(contract['memory_bytes'] // 1024**2)])
    seconds = workload_seconds(profile, activity_profile)
    args[args.index('--seconds') + 1] = str(335 if profile == 'entry-repeat' else seconds)
    if profile == 'entry-repeat':
        args.append('--repeat-entry')
    return args


def command(args, **kwargs):
    result = subprocess.run(args, capture_output=True, text=True, timeout=30, **kwargs)
    if result.returncode:
        raise ValueError('COMMAND_FAILED:' + ':'.join(args[:2]))
    return result.stdout.strip()


def save(path, value):
    temporary = path.with_suffix('.pending')
    with temporary.open('w') as stream:
        json.dump(value, stream, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    temporary.chmod(0o600)
    os.replace(temporary, path)
    fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def idle(checkout):
    """Refuse contention; never stop a worker or change a controller hold."""
    for label in ('trade-bot.connected-session-v1', LABEL):
        if command(['docker', 'ps', '--filter', 'label=' + label, '--format', '{{.ID}}']):
            raise ValueError('WORKER_ALREADY_RUNNING')
    value = json.loads(command([sys.executable, str(checkout / 'scripts/paper-daily.py'), 'status']))
    operation = value.get('operation') or {}
    held = operation.get('status') == 'FAILED' and (
        'SESSION_STOPPED_REVIEW_REQUIRED' in (operation.get('reasons') or [])
    )
    if value.get('paused') is not True and not held:
        raise ValueError('SCHEDULER_NOT_PAUSED_OR_REVIEW_HELD')


def create_args(name, release, image, data, *, profile='duration', resource_profile=resources.BASELINE,
                manifest=None, artifact_kind=None, harness=None, activity_profile=None):
    contract = resources.limits(resource_profile)
    args = ['docker', 'create', '--name', name, '--label', LABEL + '=true',
            '--label', 'trade-bot.offline-soak.release=' + release,
            '--network', 'none', '--read-only', '--cap-drop', 'ALL',
            '--security-opt', 'no-new-privileges', '--user', '0:0', '--init',
            '--cpus', str(contract['cpus']), '--memory', str(contract['memory_bytes']),
            '--memory-swap', str(contract['memory_swap_bytes']),
            '--pids-limit', str(contract['pids_limit']), '--restart', 'no',
            '--log-driver', 'local', '--log-opt', 'max-size=10m', '--log-opt', 'max-file=2',
            '--tmpfs', '/tmp:rw,nosuid,nodev,noexec,size=268435456',
            '--mount', f'type=bind,src={data},dst=/evidence']
    if manifest is not None:
        args += ['--mount', f'type=bind,src={manifest},dst=/qualification.json,readonly']
    if harness is not None:
        if artifact_kind != artifact.KIND or manifest is None:
            raise ValueError('PINNED_RUNTIME_HARNESS_REQUIRED')
        harness_module().verify(data.parent / 'harness', harness)
        for bind in harness_module().mounts(data.parent, harness):
            args += ['--mount', f"type=bind,src={bind['Source']},dst={bind['Destination']},readonly"]
    launch = []
    if artifact_kind is not None:
        if artifact_kind != artifact.KIND:
            raise ValueError('PRODUCTION_RUNTIME_IMAGE_REQUIRED')
        args[args.index('--tmpfs') + 1] = '/tmp:size=128m,mode=1777'
        args += ['-e', 'TRADER_LIVE_ENABLED=false']
        args += ['--entrypoint', 'python']
        launch = ['-I', '-W', 'error', '/opt/trade-bot/scripts/paper-soak.py']
    return args + [image, *launch, *run_args(profile, resource_profile, activity_profile=activity_profile)] + (
        ['--qualification-contract', '/qualification.json'] if manifest is not None else [])


def stop_failed_launch(receipt, *, output=None):
    """Clean up only the diagnostic created by this invocation, after inspection."""
    # A lost create acknowledgement leaves only the unique generated name.
    # Resolve it and validate every isolation field before accepting its ID.
    lookup = receipt.get('container_id', receipt['name'])
    item, = json.loads(command(['docker', 'container', 'inspect', lookup]))
    resolved = receipt | {'container_id': item.get('Id')}
    if (not isinstance(resolved['container_id'], str)
            or not re.fullmatch('[a-f0-9]{64}', resolved['container_id'])
            or (receipt.get('container_id') is not None and item['Id'] != receipt['container_id'])
            or not isolation_matches(item, resolved)):
        raise ValueError('OWNED_LAUNCH_CONTAINER_REQUIRED')
    receipt['container_id'] = resolved['container_id']
    if output is not None:
        save(output / 'host.json', receipt)
    if item['State']['Running']:
        command(['docker', 'stop', '--time', '5', receipt['container_id']])


def start(checkout, *, profile, resource_profile, reuse_artifact=None, runtime_checkout=None, image_id=None,
          use_harness=False, activity_profile=None, candidate_evidence=None, reporting_evidence=None):
    run_args(profile, resource_profile)  # Reject unknown profiles before any mutation.
    if use_harness and (runtime_checkout is None or (image_id is None and reuse_artifact is None)):
        raise ValueError('HARNESS_REQUIRES_EXISTING_RUNTIME_ARTIFACT')
    if image_id is not None and (profile not in ('entry', 'duration') or reuse_artifact is not None
                                or not re.fullmatch(r'sha256:[0-9a-f]{64}', image_id)):
            raise ValueError('PINNED_IMAGE_FOR_ENTRY_OR_DURATION_ONLY')
    if runtime_checkout is not None and image_id is None and reuse_artifact is None:
        raise ValueError('SEPARATE_RUNTIME_REQUIRES_EXISTING_ARTIFACT')
    if activity_profile is not None:
        if activity_profile != ACTIVITY_PROFILE or not use_harness:
            raise ValueError('BOUND_ACTIVITY_HARNESS_REQUIRED')
        activity_slots(profile)
    if profile == 'duration' and (not candidate_evidence or not reporting_evidence or not image_id
                                 or runtime_checkout is None or activity_profile != ACTIVITY_PROFILE):
        raise ValueError('DURATION_PREREQUISITES_REQUIRED')
    if profile != 'duration' and (candidate_evidence is not None or reporting_evidence is not None):
        raise ValueError('DURATION_PREREQUISITES_ONLY')
    if profile == 'entry-repeat' and reuse_artifact is None:
        raise ValueError('VERIFIED_ENTRY_ARTIFACT_REQUIRED')
    if os.geteuid() != 0:
        raise ValueError('ROOT_HOST_OPERATOR_REQUIRED')
    checkout = checkout.resolve(strict=True)
    runtime_root = runtime_checkout.resolve(strict=True) if runtime_checkout is not None else ROOT
    with LOCK.open('w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        release = command(['git', '-C', str(runtime_root), 'rev-parse', 'HEAD'])
        if not re.fullmatch(r'[0-9a-f]{40}', release):
            raise ValueError('COMMIT_ID_REQUIRED')
        if (command(['git', '-C', str(ROOT), 'status', '--porcelain'])
                or command(['git', '-C', str(runtime_root), 'status', '--porcelain'])):
            raise ValueError('CLEAN_CANDIDATE_REQUIRED')
        helper_release = command(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'])
        if runtime_root != ROOT:
            command(['git', '-C', str(ROOT), 'merge-base', '--is-ancestor', release, helper_release])
        inputs = artifact_inputs(runtime_root, kind=artifact.KIND)
        prior_artifact = reusable_artifact(reuse_artifact, release, inputs, resource_profile) if reuse_artifact else None
        if image_id is not None:
            inspect_image({'version': 'paper-soak-host-v4', 'release': release, 'image_id': image_id})
        app_files = {str(p.relative_to(runtime_root / 'app')): hashlib.sha256(p.read_bytes()).hexdigest()
                     for p in sorted((runtime_root / 'app').rglob('*'))
                     if p.is_file() and '__pycache__' not in p.parts}
        application_sha = hashlib.sha256(json.dumps(app_files, sort_keys=True).encode()).hexdigest()
        prerequisites = None
        if profile == 'duration':
            prerequisites = duration_prerequisites(candidate_evidence, reporting_evidence,
                {'release': release, 'image_id': image_id, 'application_manifest_sha256': application_sha,
                 'artifact_inputs_sha256': inputs, 'resources': resources.limits(resource_profile)})
        idle(checkout)
        capacity = resources.require_capacity(resource_profile)
        EVIDENCE.mkdir(mode=0o700, parents=True, exist_ok=True)
        if EVIDENCE.is_symlink() or EVIDENCE.resolve() != EVIDENCE:
            raise ValueError('CANONICAL_EVIDENCE_DIRECTORY_REQUIRED')
        output = Path(tempfile.mkdtemp(prefix='trade-bot-offline-soak-' + release[:12] + '-',
                                       dir=EVIDENCE))
        name = output.name  # Each attempt retains its own proof, even after a failed build.
        data = output / 'data'
        data.mkdir(mode=0o700)
        shutil.copyfile(__file__, output / 'check.py')
        shutil.copyfile(resources.__file__, output / 'paper-resources.py')
        shutil.copyfile(artifact.__file__, output / 'paper-artifact.py')
        receipt = {'version': 'paper-soak-host-v4', 'artifact_kind': artifact.KIND,
                   'release': release, 'name': name,
                   'status': 'BUILDING', 'created_at': datetime.now(UTC).isoformat(),
                   'profile': profile, 'seconds': workload_seconds(profile, activity_profile), 'seed_mib': 112, 'data': str(data),
                   'resources': resources.limits(resource_profile), 'host_capacity_at_build': capacity,
                   'application_manifest_sha256': application_sha,
                   'artifact_inputs_sha256': inputs,
                   'artifact_source': str(reuse_artifact) if reuse_artifact else None,
                   'artifact_selection': 'PINNED_EXISTING_IMAGE' if image_id else 'QUALIFIED_REUSE' if prior_artifact else 'BUILD',
                   'helper_release': helper_release,
                   'checkout': str(checkout),
                   'connected_health': 'UNVERIFIED', 'synthetic': True,
                   'provider_calls': False, 'model_service_calls': False, 'live_enabled': False}
        if activity_profile is not None:
            receipt['activity_profile'] = activity_profile
        if prerequisites is not None:
            receipt.update(duration_prerequisites=prerequisites, prerequisites_sha256=digest(prerequisites))
            # Keep the dependency readers beside the retained checker. They can
            # reverify prerequisites after the temporary checkout is removed.
            for reader_name in ('paper-soak-host.py', 'paper-candidate-check.py', 'paper-recovery-check.py',
                                'paper-cost-audit.py'):
                shutil.copyfile(Path(__file__).with_name(reader_name), output / reader_name)
        save(output / 'host.json', receipt)
        creation_requested = False
        try:
            if use_harness:
                shutil.copyfile(harness_module().__file__, output / 'paper-soak-harness.py')
                receipt['harness'] = harness_module().prepare(runtime_root, ROOT, output, helper_release, BUILD_INPUTS)
            if prerequisites is not None and prerequisites['reporting_harness_sha256'] != digest(receipt['harness']):
                raise ValueError('DURATION_REPORTING_HARNESS_MISMATCH')
            if prior_artifact and prior_artifact.get('harness') != receipt.get('harness'):
                raise ValueError('REUSED_ENTRY_HARNESS_MISMATCH')
            # Only committed files enter the build. No working-directory secrets.
            if prior_artifact:
                image = prior_artifact['image_id']
            elif image_id is not None:
                image = image_id
            else:
                image = artifact.build(runtime_root, output, release, command=command)
            if not re.fullmatch(r'sha256:[0-9a-f]{64}', image):
                raise ValueError('IMMUTABLE_IMAGE_REQUIRED')
            receipt['image_id'] = image
            inspect_image(receipt)
            manifest = {k: receipt[k] for k in ('profile', 'release', 'image_id', 'artifact_kind',
                        'application_manifest_sha256', 'artifact_inputs_sha256', 'resources')}
            if 'harness' in receipt:
                manifest['harness'] = receipt['harness']
            for key in ('activity_profile', 'prerequisites_sha256'):
                if key in receipt:
                    manifest[key] = receipt[key]
            manifest['run_id'] = name
            manifest['workload_sha256'] = workload(manifest)
            checked_manifest(manifest)
            save(output / 'manifest.json', manifest)
            receipt['manifest_sha256'] = digest(manifest)
            idle(checkout)  # Building must not conceal a newly launched worker.
            receipt['host_capacity_at_launch'] = resources.require_capacity(resource_profile)
            arguments = create_args(name, release, image, data, profile=profile,
                                    resource_profile=resource_profile, activity_profile=activity_profile,
                                    manifest=output / 'manifest.json', artifact_kind=artifact.KIND,
                                    **({'harness': receipt['harness']} if 'harness' in receipt else {}))
            creation_requested = True
            container = command(arguments)
            if not re.fullmatch(r'[0-9a-f]{64}', container):
                raise ValueError('CONTAINER_ID_REQUIRED')
            receipt.update(status='CREATED', container_id=container)
            save(output / 'host.json', receipt)
            if 'harness' in receipt:
                inspected, = json.loads(command(['docker', 'container', 'inspect', container]))
                if not isolation_matches(inspected, receipt):
                    raise ValueError('HARNESS_CONTAINER_ISOLATION_MISMATCH')
            command(['docker', 'start', container])
            receipt['status'] = 'STARTED'
            save(output / 'host.json', receipt)
            try:
                observed = status(output)
            except (ValueError, subprocess.TimeoutExpired) as exc:
                unavailable = (isinstance(exc, ValueError)
                               and str(exc) == 'COMMAND_FAILED:docker:container')
                if isinstance(exc, subprocess.TimeoutExpired):
                    unavailable = isinstance(exc.cmd, (list, tuple)) and list(exc.cmd[:3]) == [
                        'docker', 'container', 'inspect']
                if not unavailable:
                    raise
                # Launch is already recorded. Give the controller its evidence
                # path so it can own and bound subsequent observation/cleanup.
                # Never retry create/start or present unavailable state as a pass.
                receipt['initial_observation_error_class'] = type(exc).__name__
                observed = {'status': 'STARTED', 'observation': 'UNAVAILABLE',
                            'error_class': type(exc).__name__, 'evidence_directory': str(output),
                            'image_id': image, 'live_enabled': False}
        except BaseException as exc:
            interrupted = isinstance(exc, (KeyboardInterrupt, SystemExit))
            receipt.update(status='INTERRUPTED' if interrupted else 'START_FAILED',
                           failure_class=type(exc).__name__)
            number = getattr(exc, 'signal_number', None)
            if interrupted and number in (signal.SIGTERM, signal.SIGINT):
                receipt['reason'] = 'CONTROLLER_SIGNAL:' + signal.Signals(number).name
                receipt['interruption'] = {'signal': signal.Signals(number).name,
                                          'received_at': exc.received_at,
                                          'initiator': 'UNDETERMINED'}
            save(output / 'host.json', receipt)
            if creation_requested:
                try:
                    stop_failed_launch(receipt, output=output)
                except BaseException as cleanup:
                    receipt['cleanup_error_class'] = type(cleanup).__name__
            raise
        finally:
            save(output / 'host.json', receipt)
            print(json.dumps({'evidence_directory': str(output), 'launch_status': receipt['status'],
                              'check_command': f'python3 {output}/check.py status --evidence {output}'}))
        return observed


def load_optional(path):
    try:
        value = json.loads(path.read_text())
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def source_pins(output, receipt):
    """Bounded read-only pins; paths are fixed by the workload, never a receipt list."""
    root = output / 'data/run'
    directories = [root / f'trial-{i}' for i in range(1, 4)] if receipt['profile'] == 'entry-repeat' else [root]
    names = ('summary.json', 'progress.json', 'report.json', 'entry-diagnostic.json',
             'terminal.json', 'policy.json', 'schemas.json', 'owner/runtime.json',
             'owner/options.db', 'owner/options.db.authority.db', 'owner/options.db.timings.db', 'owner/venue.db')
    paths = [d / n for d in directories for n in names]
    if receipt.get('activity_profile') == ACTIVITY_PROFILE and receipt['profile'] == 'entry':
        paths.append(root / 'latest-report.json')
    if receipt['profile'] == 'entry-repeat':
        paths.append(root / 'series.json')
    pins, deadline = {}, time.monotonic() + 30
    for path in paths:
        if path.resolve() != path.absolute():
            raise ValueError('QUALIFICATION_SOURCE_SYMLINK_REFUSED')
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > 512 * 1024**2:
                raise ValueError('QUALIFICATION_SOURCE_SIZE_OR_TYPE')
            value, size = hashlib.sha256(), 0
            while block := stream.read(65536):
                size += len(block)
                if time.monotonic() > deadline or size > 512 * 1024**2:
                    raise ValueError('QUALIFICATION_PIN_LIMIT')
                value.update(block)
            pins[str(path.relative_to(output))] = {'sha256': value.hexdigest(), 'bytes': size}
    return pins


def bound_manifest(output, receipt):
    manifest = checked_manifest(json.loads((output / 'manifest.json').read_text()))
    expected = {k: receipt[k] for k in ('profile', 'release', 'image_id',
                'application_manifest_sha256', 'artifact_inputs_sha256', 'resources')}
    expected['run_id'] = receipt['name']
    if 'harness' in receipt:
        expected['harness'] = receipt['harness']
        harness_module().verify(output / 'harness', receipt['harness'])
    for key in ('activity_profile', 'prerequisites_sha256'):
        if key in receipt:
            expected[key] = receipt[key]
    if receipt.get('version') == 'paper-soak-host-v4':
        expected['artifact_kind'] = artifact.KIND
        if receipt.get('artifact_kind') != artifact.KIND:
            raise ValueError('PRODUCTION_RUNTIME_IMAGE_REQUIRED')
    if (set(manifest) != set(expected) | {'workload_sha256'}
            or digest(manifest) != receipt.get('manifest_sha256')
            or receipt['data'] != str(output / 'data')
            or any(manifest[k] != v for k, v in expected.items())):
        raise ValueError('QUALIFICATION_MANIFEST_CHANGED')
    return manifest


def worker_identity(item):
    return {k: item['State'].get(k) for k in
            ('Status', 'Running', 'StartedAt', 'FinishedAt', 'ExitCode', 'OOMKilled')} | {
                'container_id': item['Id'], 'image_id': item['Image'], 'restart_count': item['RestartCount']}


def pinned_terminal(output, receipt, *, item=None):
    """A worker cannot write this pin: it lives outside the RW evidence bind."""
    if receipt.get('version') not in PINNED_VERSIONS or not receipt.get('qualification_sha256'):
        return False
    try:
        proof = json.loads((output / 'qualification.json').read_text())
        manifest = bound_manifest(output, receipt)
        if item is None:
            item, = json.loads(command(['docker', 'container', 'inspect', receipt['container_id']]))
        return (digest(proof) == receipt['qualification_sha256']
                and proof['manifest'] == manifest and proof['container_id'] == receipt['container_id']
                and proof['worker'] == worker_identity(item)
                and proof['status'] == 'STOPPED_TIMING_VERIFIED'
                and proof['sources'] == source_pins(output, receipt))
    except (OSError, ValueError, KeyError, TypeError):
        return False


def checked_cost_audit(audit, activity, program):
    """Bind a fresh native-cost pass to the exact verified call population."""
    count = (activity.get('counts') or {}).get('execution_model_calls')
    if (not isinstance(audit, dict) or set(audit) != {'status', 'calls', 'audit_seconds', 'report_seconds'}
            or audit['status'] != 'MATCHED' or type(count) is not int or not 0 < count <= 2000
            or type(audit['calls']) is not int or audit['calls'] != count
            or any(type(audit[k]) not in (int, float) or not 0 < audit[k] <= limit
                   for k, limit in (('audit_seconds', 15), ('report_seconds', 2)))):
        raise ValueError('INDEPENDENT_COST_AUDIT_REQUIRED')
    return dict(audit, verifier_sha256=hashlib.sha256(program).hexdigest())


def qualify(output, *, stopped_inputs=None):
    """Verify stopped evidence using the exact image; never install, resume or restart."""
    output = output.resolve(strict=True)
    with LOCK.open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        receipt = json.loads((output / 'host.json').read_text())
        if receipt.get('version') not in PINNED_VERSIONS:
            raise ValueError('NEW_PINNED_ARTIFACT_REQUIRED')
        manifest = bound_manifest(output, receipt)
        if stopped_inputs is not None and (receipt != stopped_inputs[0] or (output / 'qualification.json').exists()):
            raise ValueError('STOPPED_RECEIPT_CHANGED')
        if pinned_terminal(output, receipt):
            return status(output)
        # This private precheck does not publish a pass. The public status needs
        # successful independent verification plus unchanged source pins below.
        precheck = status(output, _terminal_verified=True)
        if precheck['status'] not in ('ENTRY_GATE_PASSED', 'ENTRY_SERIES_PASSED', 'PASSED'):
            raise ValueError('STOPPED_COMPLETE_LIFECYCLE_REQUIRED')
        original_item, = json.loads(command(['docker', 'container', 'inspect', receipt['container_id']]))
        if original_item['State']['Running'] or original_item['State']['Status'] != 'exited':
            raise ValueError('STOPPED_COMPLETE_LIFECYCLE_REQUIRED')
        idle(Path(receipt['checkout']))
        resources.require_capacity(receipt['resources']['profile'])
        inspect_image(receipt)
        before = source_pins(output, receipt)
        if stopped_inputs is not None and stopped_inputs != (receipt, worker_identity(original_item), before):
            raise ValueError('STOPPED_VERIFIER_INPUTS_CHANGED')
        checked = []
        for trial in (range(1, 4) if receipt['profile'] == 'entry-repeat' else [None]):
            relative = 'run' + (f'/trial-{trial}' if trial else '')
            directory = output / 'data' / relative
            progress = json.loads((directory / 'progress.json').read_text())
            terminal = progress.get('terminal') or {}
            pin, window = terminal.get('receipt_sha256'), terminal.get('window') or {}
            if not isinstance(pin, str) or not re.fullmatch(r'[0-9a-f]{64}', pin):
                raise ValueError('WORKER_TERMINAL_PIN_REQUIRED')
            cli = ['-I', '-W', 'error', '/opt/trade-bot/scripts/paper-soak-proof.py',
                   '--output', '/evidence/' + relative, '--manifest', '/qualification.json',
                   '--pin', pin, '--start', window['start'], '--end', window['end']]
            program = None
            if (receipt['version'] == 'paper-soak-host-v4' and receipt['profile'] == 'duration'
                    and receipt.get('harness') and manifest.get('activity_profile') == ACTIVITY_PROFILE):
                # Preserve the effective worker tree and all six mounts, even
                # for older workers. The new host program calls the mounted proof.
                program = harness_module().read(Path(__file__).with_name('paper-cost-audit.py'))
                cli = ['-I', '-W', 'error', '-c', program.decode(), pin, window['start'], window['end']]
            if trial:
                cli += ['--trial', str(trial)]
            name = receipt['name'] + '-verify-' + uuid.uuid4().hex[:8]
            args = create_args(name, receipt['release'], receipt['image_id'], Path(receipt['data']),
                               profile=receipt['profile'], resource_profile=receipt['resources']['profile'],
                               activity_profile=receipt.get('activity_profile'),
                               manifest=output / 'manifest.json', artifact_kind=receipt.get('artifact_kind'),
                               **({'harness': receipt['harness']} if 'harness' in receipt else {}))
            index = args.index(receipt['image_id'])
            if '--entrypoint' in args[:index]:
                entry_index = args.index('--entrypoint')
                del args[entry_index:entry_index + 2]
                index -= 2
            args = [a + ',readonly' if a == f"type=bind,src={receipt['data']},dst=/evidence" else a
                    for a in args[:index]] + ['--entrypoint', 'python', receipt['image_id'], *cli]
            container = command(args)
            check_receipt = receipt | {'name': name, 'container_id': container}
            inspected, = json.loads(command(['docker', 'container', 'inspect', container]))
            if not isolation_matches(inspected, check_receipt, verification=cli):
                raise ValueError('VERIFIER_ISOLATION_MISMATCH')
            log_path = output / (name + '.log')
            try:
                with log_path.open('w') as log:
                    result = subprocess.run(['docker', 'start', '-a', container], stdout=log,
                                            stderr=subprocess.STDOUT, text=True, timeout=60, check=False)
            except (OSError, subprocess.SubprocessError, KeyboardInterrupt):
                # A client timeout does not stop a Docker container. Stop only
                # the verifier we just created, retaining its log and identity.
                command(['docker', 'stop', '--time', '1', container])
                raise
            inspected, = json.loads(command(['docker', 'container', 'inspect', container]))
            state = inspected['State']
            if (result.returncode or state['Status'] != 'exited' or state['ExitCode'] != 0
                    or state['Running'] or state['OOMKilled'] or inspected['RestartCount']
                    or not isolation_matches(inspected, check_receipt, verification=cli)):
                raise ValueError('TERMINAL_VERIFIER_FAILED')
            value = json.loads(log_path.read_text())
            expected_fields = {k: manifest[k] for k in ('profile', 'release', 'image_id',
                                'application_manifest_sha256', 'workload_sha256', 'resources')}
            expected_fields['run_id'] = manifest['run_id'] + (f'-trial-{trial}' if trial else '')
            if (value.get('status') != 'TERMINAL_TIMING_VERIFIED' or value.get('receipt_sha256') != pin
                    or value.get('source_modified') is not False or value.get('window') != window
                    or any((value.get('contract') or {}).get(k) != v for k, v in expected_fields.items())):
                raise ValueError('TERMINAL_VERIFIER_RECEIPT_INVALID')
            if (manifest.get('activity_profile') and
                    (value.get('activity_evidence') or {}).get('status') != 'VERIFIED'):
                raise ValueError('INDEPENDENT_ACTIVITY_PROOF_REQUIRED')
            if manifest.get('activity_profile') and value['activity_evidence'] != progress.get('activity_evidence'):
                raise ValueError('INDEPENDENT_ACTIVITY_PROOF_MISMATCH')
            checked.append({'trial': trial, 'verifier_container_id': container,
                            'receipt_sha256': pin, 'contract': value['contract'], 'window': value['window'],
                            **({'activity_evidence': value['activity_evidence']} if manifest.get('activity_profile') else {})})
            if program is not None:
                checked[-1]['cost_audit'] = checked_cost_audit(
                    value.get('cost_audit'), value['activity_evidence'], program)
        if before != source_pins(output, receipt) or json.loads((output / 'host.json').read_text()) != receipt:
            raise ValueError('QUALIFICATION_SOURCE_CHANGED_DURING_VERIFICATION')
        final_item, = json.loads(command(['docker', 'container', 'inspect', receipt['container_id']]))
        if worker_identity(final_item) != worker_identity(original_item):
            raise ValueError('SOURCE_WORKER_CHANGED_DURING_VERIFICATION')
        proof = {'status': 'STOPPED_TIMING_VERIFIED', 'manifest': manifest,
                 'container_id': receipt['container_id'], 'trials': checked, 'sources': before,
                 'worker': worker_identity(final_item),
                 'duration_promotion': 'DURATION_VERIFIED' if receipt['profile'] == 'duration'
                    else 'BOUNDED_PROFILE_ONLY', 'connected_health': 'UNVERIFIED'}
        save(output / 'qualification.json', proof)
        receipt['qualification_sha256'] = digest(proof)
        save(output / 'host.json', receipt)
        return status(output)


def session_report(directory, observed_at=None, *, finished):
    """Read retained test evidence; its synthetic clocks never imply current host health."""
    path = directory / 'report.json'
    if not finished or not path.exists():
        path = directory / 'latest-report.json'
    try:
        with path.open() as stream:
            # The atomic file's own mtime belongs to these exact bytes, even if
            # the running worker replaces the path during this read.
            saved_at = os.fstat(stream.fileno()).st_mtime
            raw = stream.read(16 * 1024 * 1024 + 1)
        if len(raw) > 16 * 1024 * 1024:
            raise ValueError('REPORT_TOO_LARGE')
        report = json.loads(raw)
        start = datetime.fromisoformat(report['window_start'])
        end = datetime.fromisoformat(report['window_end'])
        if start.utcoffset() is None or end.utcoffset() is None or end < start:
            raise ValueError('REPORT_WINDOW_REQUIRED')
        timing = report.get('runtime_timing') or {}
        if not isinstance(timing, dict):
            raise ValueError('REPORT_TIMING_OBJECT_REQUIRED')
    except (OSError, ValueError, KeyError, TypeError):
        return {'status': 'UNAVAILABLE', 'source': path.name}
    observed_at = observed_at or datetime.now(UTC)
    age = observed_at.timestamp() - saved_at
    return {'status': 'RECORDED', 'source': path.name,
            'observed_at': observed_at.isoformat(),
            'saved_at': datetime.fromtimestamp(saved_at, UTC).isoformat(),
            'receipt_age_seconds': age,
            'receipt_freshness': 'FUTURE' if age < 0 else 'STALE' if age > 90 else 'CURRENT',
            'evidence_clock': 'SYNTHETIC_REPORT_WINDOW',
            'runtime_evidence_at_cutoff': report.get('runtime_evidence'),
            'timing_coverage': timing.get('coverage'),
            'timing_storage': timing.get('storage'),
            **{k: report.get(k) for k in (
                'window_start', 'window_end', 'current_runtime', 'accepted_packet',
                'cycle_count', 'cycle_outcomes', 'decision_count', 'decision_reason_counts',
                'run_execution', 'collection', 'run_issues', 'runtime_failures',
                'publication_failures')}}


def failure_detail(value):
    """Project stored application diagnostics, never messages or arbitrary paths."""
    if not isinstance(value, dict):
        return {'evidence_available': False}
    result = {'evidence_available': True, 'frames': []}
    error = value.get('error_class')
    if isinstance(error, str) and error in {
        'ValueError', 'TypeError', 'KeyError', 'RuntimeError', 'TimeoutError',
        'OSError', 'PermissionError', 'FileNotFoundError', 'MemoryError',
        'FixtureProcessTimeout', 'FixtureProcessFailed', 'FixtureProcessProtocolError',
        'OperationalError', 'DatabaseError', 'IntegrityError', 'ProgrammingError',
        'CancelledError', 'ExecutionBlocked', 'AssertionError', 'ComponentFailure', 'OTHER_ERROR',
    }:
        result['error_class'] = value['error_class']
    code, name = value.get('sqlite_errorcode'), value.get('sqlite_errorname')
    if (error in ('OperationalError', 'DatabaseError', 'IntegrityError', 'ProgrammingError')
            and type(code) is int and 0 < code <= 65535 and isinstance(name, str)
            and name.startswith('SQLITE_') and len(name) <= 80 and getattr(sqlite3, name, None) == code):
        result.update(sqlite_errorcode=code, sqlite_errorname=name)
    if isinstance(value.get('stage'), str) and value['stage'] in {'STARTUP', 'RUNNING'}:
        result['stage'] = value['stage']
    if isinstance(value.get('publication_stage'), str) and value['publication_stage'] in {
        'VERIFY_BINDING', 'COPY_SOURCE', 'PROJECT_DISPLAY', 'VERIFY_ACCOUNTING',
        'INSTALL_DISPLAY', 'OPEN_PUBLISHER', 'INSPECT_PENDING', 'RETAIN_PENDING', 'UNAVAILABLE',
    }:
        result['publication_stage'] = value['publication_stage']
    capture = value.get('source_capture')
    if isinstance(capture, dict):
        public = {}
        if isinstance(capture.get('phase'), str) and capture['phase'] in {'READ_SOURCE', 'BUILD_CAPTURE', 'COMPLETE'}:
            public['phase'] = capture['phase']
        table = capture.get('table')
        if isinstance(table, str) and re.fullmatch(r'execution_[a-z0-9_]{1,100}', table):
            public['table'] = table
        for key, limit in {'attempts': 3, 'retries': 2, 'selected_bytes': 64 * 1024**2,
                           'selected_rows': 10**7}.items():
            if type(capture.get(key)) is int and 0 <= capture[key] <= limit:
                public[key] = capture[key]
        for key in ('read_seconds', 'materialize_seconds'):
            if type(capture.get(key)) in (int, float) and 0 <= capture[key] <= 60:
                public[key] = capture[key]
        result['source_capture'] = public
    frames = value.get('frames')
    for frame in frames[-8:] if isinstance(frames, list) else []:
        if not isinstance(frame, dict):
            continue
        path, line = frame.get('file'), frame.get('line')
        if (isinstance(path, str) and len(path) <= 240
                and re.fullmatch(r'app/(?:[A-Za-z0-9_]+/)*[A-Za-z0-9_]+\.py', path)
                and type(line) is int and 0 < line <= 1000000):
            result['frames'].append({'file': path, 'line': line})
    return result


def retained_publication_failures(output, item, receipt, *, trial=None):
    """Read a stopped disposable journal even when its final report was not saved."""
    unavailable = {'status': 'UNAVAILABLE', 'accounting_reverified': False}
    if item['State']['Running'] or item['State']['Status'] != 'exited':
        return {**unavailable, 'reason': 'WORKER_NOT_STOPPED'}
    if not isolation_matches(item, receipt):
        return {**unavailable, 'reason': 'CONTAINER_IDENTITY_OR_ISOLATION_MISMATCH'}
    relative = f'data/run/trial-{trial}/owner/options.db' if trial in (1, 2, 3) else 'data/run/owner/options.db'
    path = output / relative
    try:
        if (Path(receipt['data']) != output / 'data' or path.resolve(strict=True) != path
                or not path.is_file() or not 100 <= path.stat().st_size <= 1024**3):
            raise ValueError('DEDICATED_RETAINED_JOURNAL_REQUIRED')
        # This is a stopped rollback-journal database, never a live WAL view.
        # Immutable read mode cannot create sidecars, acquire writer locks or recover it.
        if any(Path(str(path) + suffix).exists() for suffix in ('-wal', '-shm', '-journal')):
            raise ValueError('RETAINED_SQLITE_SIDECARS_REQUIRE_REVIEW')
        with path.open('rb') as stream:
            header = stream.read(20)
        if header[:16] != b'SQLite format 3\x00' or header[18:20] != b'\x01\x01':
            raise ValueError('STOPPED_ROLLBACK_JOURNAL_REQUIRED')
        deadline = time.monotonic() + 2
        with closing(sqlite3.connect(path.as_uri() + '?mode=ro&immutable=1', uri=True, timeout=0)) as db:
            db.execute('PRAGMA query_only=ON')
            db.execute('PRAGMA trusted_schema=OFF')
            db.set_progress_handler(lambda: int(time.monotonic() >= deadline), 1000)
            rows = db.execute(
                "SELECT occurred_at,CASE WHEN length(CAST(payload AS BLOB))<=16384 THEN payload END "
                "FROM execution_events WHERE kind='CONNECTED_PUBLICATION_FAILED' "
                "ORDER BY sequence DESC LIMIT 10").fetchall()
        failures = []
        for at, raw in rows:
            try:
                value = json.loads(raw) if raw else None
            except (TypeError, ValueError):
                value = None
            # Timestamps are original synthetic evidence, not current server health.
            try:
                stamp = datetime.fromisoformat(at) if isinstance(at, str) and len(at) <= 64 else None
                at = stamp.isoformat() if stamp is not None and stamp.utcoffset() is not None else None
            except ValueError:
                at = None
            failures.append({'at': at, **failure_detail(value)})
        return {'status': 'STORED_EVENTS_READ', 'source': relative,
                'evidence_clock': 'ORIGINAL_SYNTHETIC_CLOCKS', 'accounting_reverified': False,
                'publication_failures': failures}
    except (OSError, ValueError, sqlite3.Error) as exc:
        return {**unavailable, 'reason': 'RETAINED_JOURNAL_UNREADABLE', 'error_class': type(exc).__name__}


def memory_pressure(memory):
    """Separate a recorded limit event from OOM and from post-exit usage."""
    if not isinstance(memory, dict) or memory.get('status') != 'OBSERVED':
        return {'status': 'UNAVAILABLE'}
    events = memory.get('events')
    limit, peak = memory.get('max_bytes'), memory.get('peak_bytes')
    if (not isinstance(events, dict) or type(limit) is not int or limit <= 0
            or type(peak) is not int or peak < 0
            or any(type(events.get(k)) is not int or events[k] < 0 for k in ('max', 'oom', 'oom_kill'))):
        return {'status': 'UNAVAILABLE'}
    status = ('OOM_KILL_RECORDED' if events['oom_kill'] else 'OOM_RECORDED' if events['oom']
              else 'LIMIT_REACHED' if events['max'] or peak >= limit else 'NO_LIMIT_EVENT_RECORDED')
    return {'status': status, 'scope': 'container lifetime; not failure-phase attribution',
            'limit_bytes': limit, 'peak_bytes': peak,
            'peak_headroom_bytes': max(0, limit - peak),
            'minimum_headroom_percent': 20,
            'headroom_target_met': (status == 'NO_LIMIT_EVENT_RECORDED'
                                    and 0 < peak * 5 <= limit * 4),
            'events': {k: events[k] for k in ('max', 'oom', 'oom_kill')},
            'failure_causality': 'UNDETERMINED'}


def receipt_resources(receipt):
    if receipt.get('version') in (None, 'paper-soak-host-v1') and 'resources' not in receipt:
        return resources.limits(resources.BASELINE)
    if receipt.get('version') not in ('paper-soak-host-v2', *PINNED_VERSIONS):
        raise ValueError('RESOURCE_RECEIPT_VERSION_REQUIRED')
    return resources.checked(receipt.get('resources'))


def isolation_matches(item, receipt, *, verification=None):
    try:
        contract = receipt_resources(receipt)
    except ValueError:
        return False
    profile = receipt.get('profile', 'duration')  # Older retained receipts were duration only.
    activity = receipt.get('activity_profile')
    try:
        seconds = workload_seconds(profile, activity)
    except (KeyError, TypeError, ValueError):
        return False
    if receipt.get('seconds', None if activity else seconds) != seconds:
        return False
    host, config = item['HostConfig'], item['Config']
    binds = [m for m in item['Mounts'] if m['Type'] != 'tmpfs']
    labels = config.get('Labels') or {}
    expected_args = run_args(profile, contract['profile'], activity_profile=activity)
    expected_entry = ['python', '-I', '-W', 'error', '/opt/trade-bot/scripts/paper-soak.py']
    modern = receipt.get('version') in PINNED_VERSIONS
    if modern:
        expected_args += ['--qualification-contract', '/qualification.json']
    if receipt.get('version') == 'paper-soak-host-v4':
        if receipt.get('artifact_kind') != artifact.KIND:
            return False
        if (host.get('Init') is not True
                or host.get('Tmpfs') != {'/tmp': 'size=128m,mode=1777'}
                or 'TRADER_LIVE_ENABLED=false' not in config.get('Env', [])
                or 'TRADER_RELEASE_SHA=' + receipt['release'] not in config.get('Env', [])):
            return False
        expected_args = ['-I', '-W', 'error', '/opt/trade-bot/scripts/paper-soak.py', *expected_args]
        expected_entry = ['python']
    if verification is not None:
        expected_args, expected_entry = verification, ['python']
    expected_binds = [{'Type': 'bind', 'RW': verification is None, 'Source': receipt['data'], 'Destination': '/evidence'}]
    if modern:
        expected_binds.append({'Type': 'bind', 'RW': False, 'Source': str(Path(receipt['data']).parent / 'manifest.json'),
                               'Destination': '/qualification.json'})
    if 'harness' in receipt:
        try:
            if receipt.get('version') != 'paper-soak-host-v4':
                return False
            expected_binds.extend(harness_module().mounts(Path(receipt['data']).parent, receipt['harness']))
        except (ValueError, TypeError, KeyError):
            return False
    binds_match = len(binds) == len(expected_binds) and all(
        any(all(m.get(k) == v for k, v in expected.items()) for m in binds) for expected in expected_binds)
    return (item['Id'] == receipt['container_id'] and item['Name'] == '/' + receipt['name']
            and item['Image'] == receipt['image_id'] and config['Image'] == receipt['image_id']
            and config['User'] == '0:0' and config['Cmd'] == expected_args
            and config['Entrypoint'] == expected_entry
            and labels.get(LABEL) == 'true'
            and labels.get('trade-bot.offline-soak.release') == receipt['release']
            and host['NetworkMode'] == 'none' and host['ReadonlyRootfs']
            and host['NanoCpus'] == contract['cpus'] * 1000000000
            and host['Memory'] == contract['memory_bytes']
            and host['MemorySwap'] == contract['memory_swap_bytes']
            and host['PidsLimit'] == contract['pids_limit']
            and host['RestartPolicy']['Name'] == 'no'
            and not host['Privileged'] and not host.get('CapAdd') and host['CapDrop'] == ['ALL']
            and any(x in ('no-new-privileges', 'no-new-privileges:true')
                    for x in host['SecurityOpt'])
            and binds_match)


def classify(item, receipt, summary, progress, *, terminal_verified=False):
    if not isolation_matches(item, receipt):
        return 'UNVERIFIED', 'CONTAINER_IDENTITY_OR_ISOLATION_MISMATCH'
    state = item['State']
    if state['OOMKilled']:
        return 'FAILED', 'CONTAINER_OOM'
    if item['RestartCount']:
        return 'FAILED', 'CONTAINER_RESTARTED'
    if state['Running']:
        return 'RUNNING', None
    if state['Status'] != 'exited':
        return 'INCOMPLETE', 'CONTAINER_NOT_COMPLETED'
    if state['ExitCode'] != 0 or 'FAILED' in (summary.get('status'), progress.get('status')):
        return 'FAILED', 'SOAK_EXIT_OR_ASSERTION_FAILURE'
    return completion(receipt, summary, progress, terminal_verified=terminal_verified)


def observation_issue(summary, progress, limit, previous_peak):
    """Check the stopped worker and then its launcher in the same cgroup."""
    for record in (progress, summary):
        memory = memory_pressure(record.get('cgroup_memory'))
        if (memory.get('headroom_target_met') is not True or memory.get('limit_bytes') != limit
                or memory['peak_bytes'] < previous_peak):
            return 'MEMORY_HEADROOM_NOT_QUALIFIED'
        previous_peak = memory['peak_bytes']
    # soak_worker checks at 5s, waits at least 1s for each prepared-file
    # retry and spaces successful pairs at least 30s apart. A wait is no read.
    first = progress.get('first_current_report_seconds')
    reads, dashboard = progress.get('report_reads'), progress.get('dashboard_reads')
    waits = progress.get('startup_publication_waits')
    if (type(first) not in (int, float) or not 5 <= first < 30
            or type(waits) is not int or waits < 0 or first < 5 + waits
            or type(reads) is not int or type(dashboard) is not int
            or reads != dashboard or reads < 2
            or 5 + waits + 30 * (reads - 1) > progress['elapsed_seconds']):
        return 'LIVE_OBSERVATION_EVIDENCE_REQUIRED'
    return None


def completion(receipt, summary, progress, *, terminal_verified=False, previous_peak=0):
    """Evidence checks shared by single runs and each independently retained trial."""
    timing = progress.get('runtime_timing') or {}
    elapsed = progress.get('elapsed_seconds')
    contract = receipt_resources(receipt)
    profile = receipt.get('profile', 'duration')
    seconds = workload_seconds(profile, receipt.get('activity_profile'))
    duration = 'OBSERVED' if profile == 'duration' else 'NOT_RUN'
    valid = (summary.get('status') == progress.get('status') == 'PASSED'
             and summary.get('child_exit_code') == 0 and summary.get('seconds') == seconds
             and summary.get('seed_mib') == 112
             and summary.get('application_manifest_sha256') == receipt['application_manifest_sha256']
             and summary.get('wall_clock_soak') == progress.get('wall_clock_full_duration') == duration
             and type(elapsed) in (int, float) and seconds <= elapsed <= sys.float_info.max
             and progress.get('planned_seconds') == seconds
             and progress.get('logical_cpus') == contract['cpus']
             and (receipt.get('version') not in ('paper-soak-host-v2', *PINNED_VERSIONS) or (
                 summary.get('memory_limit_bytes') == progress.get('memory_limit_bytes') == contract['memory_bytes']
                 and summary.get('logical_cpus') == contract['cpus']))
             and progress.get('final_accounting') == 'VERIFIED_FLAT'
             and progress.get('children_reaped') is True
             and progress.get('native_snapshot_failures') == 0
             and progress.get('native_headroom_target_met') is True
             and (progress.get('decision_coverage') or {}).get('target_met') is True
             and (progress.get('execution') or {}).get('completed_round_trips', 0) >= 1)
    if receipt.get('activity_profile') is not None:
        activity = progress.get('activity_evidence') or {}
        slots = activity_slots(profile)
        valid = (valid and activity.get('profile') == ACTIVITY_PROFILE
                 and activity.get('status') == 'VERIFIED' and activity.get('entry_slots') == list(slots)
                 and activity.get('completed_round_trips') == len(slots)
                 and activity.get('storage_profile') == 'row-checkpoint-v1'
                 and (progress.get('execution') or {}).get('completed_round_trips') == len(slots))
        if profile == 'entry':
            margin = (activity.get('running_report') or {}).get('exit_margin_seconds')
            valid = valid and type(margin) in (int, float) and 10 <= margin < seconds - 300
    if profile == 'duration' and receipt.get('version') in PINNED_VERSIONS:
        valid = valid and receipt.get('activity_profile') == ACTIVITY_PROFILE and bool(receipt.get('prerequisites_sha256'))
    if valid and receipt.get('version') == 'paper-soak-host-v4':
        issue = observation_issue(summary, progress, contract['memory_bytes'], previous_peak)
        if issue:
            return 'INCOMPLETE', issue
    elif valid and profile == 'duration' and receipt.get('version') in PINNED_VERSIONS:
        memory = memory_pressure(summary.get('cgroup_memory') or progress.get('cgroup_memory'))
        if (memory.get('headroom_target_met') is not True
                or memory.get('limit_bytes') != contract['memory_bytes']):
            return 'INCOMPLETE', 'MEMORY_HEADROOM_NOT_QUALIFIED'
    if not terminal_verified and (receipt.get('version') in PINNED_VERSIONS
            or (timing.get('storage') or {}).get('kind') == 'DETACHED'
            or 'DETACHED' in (timing.get('trace_storage') or {})):
        return 'INCOMPLETE', 'DETACHED_TELEMETRY_TERMINAL_PROOF_REQUIRED'
    return (('PASSED' if profile == 'duration' else 'ENTRY_GATE_PASSED'), None) if valid else (
        'INCOMPLETE', 'COMPLETE_DURATION_EVIDENCE_REQUIRED' if profile == 'duration'
        else 'COMPLETE_ENTRY_GATE_EVIDENCE_REQUIRED')


def original_entry(diagnostic):
    return (isinstance(diagnostic, dict) and isinstance(diagnostic.get('cycle_timing'), dict)
            and diagnostic.get('status') == 'RECORDED' and diagnostic.get('decision_status') == 'OPEN'
            and diagnostic.get('stored_status') == 'COMPLETE'
            and isinstance(diagnostic.get('clocks'), dict) and bool(diagnostic['clocks'])
            and diagnostic['cycle_timing'].get('status') == 'COMPLETE')


def entry_margin(diagnostic):
    """Compare original budget at spawn against measured acceptance transport."""
    if not original_entry(diagnostic):
        return {'status': 'UNVERIFIED'}
    spans = diagnostic['cycle_timing'].get('spans')
    if not isinstance(spans, list) or any(not isinstance(s, dict) for s in spans):
        return {'status': 'UNVERIFIED'}
    spawn = [s for s in spans if s.get('phase') == 'NATIVE_ACCEPT_SPAWN']
    transport = [s for s in spans if s.get('phase') == 'NATIVE_ACCEPT_TRANSPORT']
    if len(spawn) != 1 or len(transport) != 1 or any(s.get('status') != 'COMPLETE' for s in spawn + transport):
        return {'status': 'UNVERIFIED'}
    budget, elapsed = spawn[0].get('remaining_at_start_seconds'), transport[0].get('elapsed_seconds')
    if any(type(v) not in (int, float) or not 0 < v <= sys.float_info.max for v in (budget, elapsed)):
        return {'status': 'UNVERIFIED'}
    return {'status': 'MET' if budget >= 2 * elapsed else 'INSUFFICIENT',
            'remaining_at_spawn_seconds': budget, 'transport_seconds': elapsed,
            'margin_seconds': budget - elapsed, 'minimum_budget_to_transport_ratio': 2}


def entry_measurement(summary, progress, margin):
    """Project only already validated values from a stopped v4 trial."""
    return {'peak_bytes': summary['cgroup_memory']['peak_bytes'],
            'first_current_report_seconds': progress['first_current_report_seconds'],
            'report_reads': progress['report_reads'],
            'remaining_at_spawn_seconds': margin['remaining_at_spawn_seconds'],
            'transport_seconds': margin['transport_seconds']}


def repeat_status(output, item, receipt, *, terminal_verified=False):
    root = output / 'data/run'
    series = load_optional(root / 'series.json')
    trials = []
    previous_peak = 0
    measurements = []
    for index in range(1, 4):
        directory = root / f'trial-{index}'
        summary = load_optional(directory / 'summary.json')
        progress = load_optional(directory / 'progress.json')
        diagnostic = load_optional(directory / 'entry-diagnostic.json')
        if not summary:
            trials.append({'trial': index, 'status': 'NOT_STARTED'})
            continue
        phase, reason = completion(receipt | {'profile': 'entry'}, summary, progress,
                                   terminal_verified=terminal_verified, previous_peak=previous_peak)
        margin = entry_margin(diagnostic)
        if phase == 'ENTRY_GATE_PASSED' and margin['status'] != 'MET':
            phase, reason = 'INCOMPLETE', 'ENTRY_MARGIN_NOT_QUALIFIED'
        memory = memory_pressure(summary.get('cgroup_memory') or progress.get('cgroup_memory'))
        if phase == 'ENTRY_GATE_PASSED' and receipt.get('version') == 'paper-soak-host-v4':
            previous_peak = memory['peak_bytes']
            measurements.append(entry_measurement(summary, progress, margin))
        if phase == 'ENTRY_GATE_PASSED' and (memory['status'] != 'NO_LIMIT_EVENT_RECORDED'
                                           or memory.get('headroom_target_met') is not True):
            phase, reason = 'INCOMPLETE', 'MEMORY_HEADROOM_NOT_QUALIFIED'
        if 'FAILED' in (summary.get('status'), progress.get('status')):
            phase, reason = 'FAILED', progress.get('failure') or 'TRIAL_FAILED'
        elif progress.get('status') == 'RUNNING':
            phase, reason = 'RUNNING', None
        incidents = retained_publication_failures(output, item, receipt, trial=index)
        if incidents.get('publication_failures'):
            phase, reason = 'FAILED', 'RETAINED_PUBLICATION_FAILURE'
        report = session_report(directory, finished=summary.get('status') != 'RUNNING')
        trials.append({'trial': index, 'status': phase, 'reason': reason,
                       'elapsed_seconds': progress.get('elapsed_seconds'),
                       'execution': progress.get('execution'), 'final_accounting': progress.get('final_accounting'),
                       'runtime_evidence_at_cutoff': report.get('runtime_evidence_at_cutoff'),
                       'decision_count': report.get('decision_count'), 'collection': report.get('collection'),
                       'entry_margin': margin, 'memory_pressure': memory,
                       'failure_evidence': progress.get('failure_evidence'),
                       'publication_failures': incidents.get('publication_failures'),
                       'entry_diagnostic': diagnostic if phase in ('FAILED', 'INCOMPLETE') else None})
    state = item['State']
    active = series.get('active_trial')
    current = root / f'trial-{active}/progress.json' if type(active) is int and 1 <= active <= 3 else root / 'series.json'
    age = max(0, time.time() - current.stat().st_mtime) if current.exists() else None
    outcome, reason = 'INCOMPLETE', 'THREE_COMPLETE_ENTRY_TRIALS_REQUIRED'
    if not isolation_matches(item, receipt):
        outcome, reason = 'UNVERIFIED', 'CONTAINER_IDENTITY_OR_ISOLATION_MISMATCH'
    elif state['OOMKilled'] or item['RestartCount']:
        outcome, reason = 'FAILED', 'CONTAINER_RESTART_OR_OOM'
    elif state['Running']:
        outcome, reason = (('RUNNING_STALE_PROGRESS', 'LAST_PROGRESS_OVER_90_SECONDS_OLD') if age is not None and age > 90
                           else ('RUNNING', None) if age is not None
                           else ('RUNNING_AWAITING_PROGRESS', 'NO_PROGRESS_RECEIPT_YET'))
    elif state['ExitCode'] != 0 or series.get('status') == 'FAILED':
        outcome, reason = 'FAILED', 'ENTRY_SERIES_FAILED'
    elif (state['Status'] == 'exited' and series.get('status') == 'PASSED'
          and series.get('repetitions') == 3 and series.get('seconds_each') == 335
          and series.get('application_manifest_sha256') == receipt['application_manifest_sha256']
          and all(t['status'] == 'ENTRY_GATE_PASSED' for t in trials)):
        outcome, reason = 'ENTRY_SERIES_PASSED', None
    return {'status': outcome, 'reason': reason, 'observed_at': datetime.now(UTC).isoformat(),
            'qualification_profile': 'entry-repeat', 'planned_seconds': 1005,
            'resource_contract': receipt.get('resources', resources.limits(resources.BASELINE)),
            'evidence_directory': str(output), 'release': receipt['release'], 'image_id': receipt['image_id'],
            'worker': {k: state.get(k) for k in ('Status', 'Running', 'StartedAt', 'FinishedAt', 'ExitCode', 'OOMKilled')},
            'restart_count': item['RestartCount'], 'active_trial': active, 'progress_age_seconds': age, 'trials': trials,
            'entry_measurements': measurements if outcome == 'ENTRY_SERIES_PASSED' else [],
            'connected_health': 'UNVERIFIED', 'live_enabled': False, 'state_modified': False}


def status(output, *, _terminal_verified=False):
    receipt = json.loads((output / 'host.json').read_text())
    if 'harness' in receipt and 'container_id' in receipt:
        bound_manifest(output, receipt)
    if 'container_id' not in receipt:
        return {'status': 'INCOMPLETE', 'launch_status': receipt['status'], 'evidence_directory': str(output)}
    items = json.loads(command(['docker', 'container', 'inspect', receipt['container_id']]))
    if len(items) != 1:
        raise ValueError('EXACT_CONTAINER_REQUIRED')
    item = items[0]
    verified = _terminal_verified or pinned_terminal(output, receipt, item=item)
    if receipt.get('profile') == 'entry-repeat':
        return repeat_status(output, item, receipt, terminal_verified=verified)
    progress_path = Path(receipt['data']) / 'run/progress.json'
    summary = load_optional(progress_path.with_name('summary.json'))
    progress = load_optional(progress_path)
    diagnostic = load_optional(progress_path.with_name('entry-diagnostic.json'))
    outcome, reason = classify(item, receipt, summary, progress, terminal_verified=verified)
    if outcome == 'PASSED' and receipt.get('version') in PINNED_VERSIONS:
        verify_duration_prerequisites(receipt)
    if outcome == 'ENTRY_GATE_PASSED' and not original_entry(diagnostic):
        outcome, reason = 'INCOMPLETE', 'ORIGINAL_ENTRY_DIAGNOSTIC_REQUIRED'
    measurements = []
    if (receipt.get('version') == 'paper-soak-host-v4' and receipt.get('profile') == 'entry'
            and (outcome == 'ENTRY_GATE_PASSED' or reason == 'DETACHED_TELEMETRY_TERMINAL_PROOF_REQUIRED')):
        margin = entry_margin(diagnostic)
        if margin['status'] != 'MET':
            outcome, reason = 'INCOMPLETE', 'ENTRY_MARGIN_NOT_QUALIFIED'
        elif outcome == 'ENTRY_GATE_PASSED':
            measurements.append(entry_measurement(summary, progress, margin))
    observed_at = datetime.now(UTC)
    age = max(0, observed_at.timestamp() - progress_path.stat().st_mtime) if progress_path.exists() else None
    if outcome == 'RUNNING' and age is not None and age > 90:
        outcome, reason = 'RUNNING_STALE_PROGRESS', 'LAST_PROGRESS_OVER_90_SECONDS_OLD'
    elif outcome == 'RUNNING' and not progress:
        outcome, reason = 'RUNNING_AWAITING_PROGRESS', 'NO_PROGRESS_RECEIPT_YET'
    memory = summary.get('cgroup_memory') or progress.get('cgroup_memory')
    incidents = retained_publication_failures(output, item, receipt)
    activity_check = load_optional(progress_path.with_name('activity-input-check.json'))
    activity_summary = ({'status': activity_check.get('status'),
                         'scope': activity_check.get('scope'),
                         'samples_checked': len(activity_check.get('samples', [])),
                         'failure_sample': (activity_check.get('samples') or [None])[-1]
                         if activity_check.get('status') == 'FAILED' else None}
                        if activity_check else None)
    if incidents.get('publication_failures') and outcome in {'PASSED', 'ENTRY_GATE_PASSED'}:
        outcome, reason = 'FAILED', 'RETAINED_PUBLICATION_FAILURE'
    return {'status': outcome, 'reason': reason, 'observed_at': observed_at.isoformat(),
            'qualification_profile': receipt.get('profile', 'duration'),
            'resource_contract': receipt.get('resources', resources.limits(resources.BASELINE)),
            'planned_seconds': receipt.get('seconds', SECONDS),
            'evidence_directory': str(output), 'release': receipt['release'], 'image_id': receipt['image_id'],
            'worker': {k: item['State'].get(k) for k in
                       ('Status', 'Running', 'StartedAt', 'FinishedAt', 'ExitCode', 'OOMKilled', 'Error')},
            'restart_count': item['RestartCount'], 'progress_age_seconds': age,
            'last_cgroup_memory': memory,
            'memory_pressure': memory_pressure(memory),
            'entry_measurements': measurements if outcome == 'ENTRY_GATE_PASSED' else [],
            'failure_evidence': progress.get('failure_evidence'),
            'activity_input_check': activity_summary,
            'retained_incidents': incidents,
            'entry_diagnostic': diagnostic,
            'worker_resource_window': progress.get('worker_resource_window'),
            'session_report': session_report(progress_path.parent,
                                             finished=item['State']['Status'] == 'exited'),
            'progress': {k: progress.get(k) for k in
                         ('status', 'elapsed_seconds', 'native_snapshot_calls', 'native_snapshot_failures',
                          'native_snapshot_max_seconds', 'capture_attempts', 'peak_tree_rss_bytes',
                          'source_database_bytes', 'report_copy_storage', 'decision_coverage', 'execution', 'final_accounting',
                          'activity_evidence', 'fixture_entry_failure', 'dashboard_failure', 'failure_class', 'failure')},
            'connected_health': 'UNVERIFIED', 'live_enabled': False, 'state_modified': False}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    launch = sub.add_parser('start')
    launch.add_argument('--checkout', type=Path, required=True)
    launch.add_argument('--profile', choices=tuple(PROFILES), required=True,
                        help='entry: 335 seconds (390 with activity); entry-repeat: three fresh trials; duration: 21480 seconds with verified prerequisites')
    launch.add_argument('--resource-profile', choices=resources.PROFILES, required=True)
    launch.add_argument('--reuse-artifact', type=Path,
                        help='Verified entry evidence; reuse its immutable image without rebuilding (required for entry-repeat)')
    launch.add_argument('--runtime-checkout', type=Path,
                        help='Clean ancestor checkout matching the existing runtime image')
    launch.add_argument('--image-id', help='Existing production image for entry or duration; verified against runtime checkout')
    launch.add_argument('--use-harness', action='store_true',
                        help='Bind six hashed diagnostic files read-only; preserve installed application and original image')
    launch.add_argument('--activity-profile', choices=(ACTIVITY_PROFILE,),
                        help='Same-owner target exits, row checkpoints and scheduled repeated entries')
    launch.add_argument('--candidate-evidence', type=Path, help='Completed loaded recovery/entry/series candidate')
    launch.add_argument('--reporting-evidence', type=Path, help='Separately qualified reporting harness on the same image')
    sub.add_parser('status').add_argument('--evidence', type=Path, required=True)
    sub.add_parser('qualify').add_argument('--evidence', type=Path, required=True,
                                         help='Independently recheck a stopped v3/v4 run inside its exact image')
    args = parser.parse_args()
    try:
        os.umask(0o077)
        result = (start(args.checkout, profile=args.profile, resource_profile=args.resource_profile,
                        reuse_artifact=args.reuse_artifact, runtime_checkout=args.runtime_checkout,
                        image_id=args.image_id, use_harness=args.use_harness, activity_profile=args.activity_profile,
                        candidate_evidence=args.candidate_evidence, reporting_evidence=args.reporting_evidence) if args.operation == 'start'
                  else qualify(args.evidence) if args.operation == 'qualify' else status(args.evidence))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        result = {'status': 'UNAVAILABLE', 'error_class': type(exc).__name__,
                  'reason': str(exc)[:160], 'live_enabled': False}
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['status'] in (
        'RUNNING', 'RUNNING_STALE_PROGRESS', 'RUNNING_AWAITING_PROGRESS', 'PASSED', 'ENTRY_GATE_PASSED', 'ENTRY_SERIES_PASSED') else 1)
