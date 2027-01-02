#!/usr/bin/env python3
"""Run the existing bounded offline gates sequentially on one immutable image.

Build once or explicitly reuse a pinned image, check history/recovery, then verify entry and the entry
series. Stop on the first failure. No deployment, provider reads, account
mount, retry, resume or full-duration qualification is authorized by this helper.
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
import time
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGES = ('history-recovery', 'entry', 'entry-repeat')
PASSED = ('HISTORY_RECOVERY_PASSED', 'ENTRY_GATE_PASSED', 'ENTRY_SERIES_PASSED')
RUNNING = {'RUNNING', 'RUNNING_AWAITING_PROGRESS', 'RUNNING_STALE_PROGRESS'}


def module(name):
    spec = importlib.util.spec_from_file_location(name.replace('-', '_'), Path(__file__).with_name(name + '.py'))
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


host = module('paper-soak-host')
recovery = module('paper-recovery-check')
BOUNDS = (recovery.WORKER_TIMEOUT_SECONDS + 150, 600, 1500)
CONTROLLER_TIMEOUT_SECONDS = 7800 + recovery.FINANCIAL_TIMEOUT_SECONDS  # Separate accumulation phase; existing entry deadlines unchanged.
MAX_STATUS_READ_FAILURES = 3


class ControllerInterrupted(KeyboardInterrupt):
    """A stop request, not evidence that the trading workload failed."""

    def __init__(self, number):
        self.signal_number = int(number)
        self.received_at = datetime.now(UTC).isoformat()
        super().__init__('CONTROLLER_SIGNAL:' + signal.Signals(number).name)


def install_signal_handlers():
    def interrupted(number, _frame):
        # Preserve the first cause and allow bounded cleanup to finish if the
        # service manager sends another TERM/INT. SIGKILL remains effective.
        for signum in (signal.SIGTERM, signal.SIGINT):
            signal.signal(signum, signal.SIG_IGN)
        raise ControllerInterrupted(number)

    return {number: signal.signal(number, interrupted)
            for number in (signal.SIGTERM, signal.SIGINT)}


def restore_signal_handlers(previous):
    for number, handler in previous.items():
        signal.signal(number, handler)


def controller_failure(exc, *, allow_reason=False):
    interrupted = isinstance(exc, (KeyboardInterrupt, SystemExit))
    result = {'status': 'INTERRUPTED' if interrupted else 'FAILED',
              'error_class': type(exc).__name__,
              'reason': 'CONTROLLER_INTERRUPTED' if interrupted else 'CONTROLLER_FAILED'}
    # Child helpers load this module separately. Use the standard exception
    # hierarchy and validated fields rather than cross-module class identity.
    number = getattr(exc, 'signal_number', None)
    if interrupted and number in (signal.SIGTERM, signal.SIGINT):
        result['reason'] = 'CONTROLLER_SIGNAL:' + signal.Signals(number).name
        result['interruption'] = {'signal': signal.Signals(number).name,
                                  'received_at': exc.received_at,
                                  'initiator': 'UNDETERMINED'}
    elif allow_reason and not interrupted and isinstance(exc, (ValueError, TimeoutError)):
        if re.fullmatch('[A-Z0-9_:.-]{1,200}', str(exc)):
            result['reason'] = str(exc)
    return result


def source_identity(root):
    release = host.command(['git', '-C', str(root), 'rev-parse', 'HEAD'])
    if (not re.fullmatch('[a-f0-9]{40}', release)
            or host.command(['git', '-C', str(root), 'status', '--porcelain'])):
        raise ValueError('CLEAN_PINNED_CANDIDATE_REQUIRED')
    return release


def pinned_storage(root, stage):
    # The standalone inventory is never on the launch or trading path.
    return module('paper-storage').forecast(root, stage)


def start(checkout, *, runtime_checkout=None, image_id=None, storage_profile=None):
    if os.geteuid() != 0:
        raise ValueError('ROOT_HOST_OPERATOR_REQUIRED')
    recovery.profiles(recovery.HISTORY_PROFILE, storage_profile)
    checkout = checkout.resolve(strict=True)
    harness_release = source_identity(ROOT)
    pinned = runtime_checkout is not None or image_id is not None
    prior = recovery.pinned_runtime(host, runtime_checkout, image_id) if pinned else None
    release = prior['release'] if pinned else harness_release
    host.command(['git', '-C', str(ROOT), 'merge-base', '--is-ancestor',
                  source_identity(checkout), release])
    host.idle(checkout)
    host.resources.require_capacity(host.resources.PAPER)
    host.EVIDENCE.mkdir(mode=0o700, parents=True, exist_ok=True)
    if host.EVIDENCE.resolve() != host.EVIDENCE:
        raise ValueError('CANONICAL_EVIDENCE_DIRECTORY_REQUIRED')
    if pinned:
        initial = pinned_storage(host.EVIDENCE, STAGES[0])
        if initial.get('status') != 'SCENARIO_FITS':
            raise ValueError('PINNED_CANDIDATE_STORAGE_REQUIRED')
    output = Path(tempfile.mkdtemp(prefix='trade-bot-candidate-', dir=host.EVIDENCE))
    source = output / 'source'
    # The caller can remove its temporary checkout after start returns. Keep
    # this exact source and every result independently of that shell session.
    host.command(['git', '-C', str(ROOT), 'worktree', 'add', '--detach', str(source), harness_release])
    runtime = output / 'runtime' if pinned else source
    if pinned:
        host.command(['git', '-C', str(ROOT), 'worktree', 'add', '--detach', str(runtime), release])
    unit = output.name + '.service'
    record = {'version': 'paper-candidate-check-v1', 'status': 'CREATED',
              'release': release, 'checkout': str(checkout), 'unit': unit, 'stages': [],
              'harness_release': harness_release, 'runtime_checkout': str(runtime),
              'artifact_selection': 'PINNED_IMAGE' if pinned else 'BUILD',
              'storage_profile': storage_profile,
              'controller_timeout_seconds': CONTROLLER_TIMEOUT_SECONDS,
              'created_at': datetime.now(UTC).isoformat(),
              'live_enabled': False, 'daily_paper_resumed': False, 'full_release_qualified': False}
    if pinned:
        record['storage_forecasts'] = [initial]
        record['image_id'] = image_id
    host.save(output / 'candidate.json', record)
    # A lost launcher response can hide an executing service. Leave the receipt
    # for inspection; do not overwrite a worker checkpoint or automatically retry.
    launch_status = 'STARTED'
    try:
        host.command(['systemd-run', '--quiet', '--collect', '--unit=' + unit,
            '--property=Type=exec', f'--property=RuntimeMaxSec={CONTROLLER_TIMEOUT_SECONDS}',
            '--property=Restart=no',
            '--property=KillMode=control-group', '--property=TimeoutStopSec=45',
            '--property=UMask=0077', '--property=StandardOutput=append:' + str(output / 'controller.log'),
            '--property=StandardError=inherit', '--expand-environment=no',
            sys.executable, '-I', str(source / 'scripts/paper-candidate-check.py'),
            'worker', '--evidence', str(output)])
    except (OSError, ValueError, subprocess.SubprocessError):
        launch_status = 'LAUNCH_UNCONFIRMED'
    return {'status': launch_status, 'release': release, 'harness_release': harness_release,
            'artifact_selection': record['artifact_selection'], 'evidence_directory': str(output),
            'storage_profile': storage_profile,
            'check_command': f'python3 -IB {source}/scripts/paper-candidate-check.py status --summary --evidence {output}',
            'scope': 'Entry, entry-series and history/recovery only; no deployment or daily resume',
            'live_enabled': False}


def wait_stage(output, *, index):
    return _wait(output, STAGES[index], BOUNDS[index], PASSED[index])


def wait_soak(output, *, profile):
    bound, expected = {'entry': (BOUNDS[1], 'ENTRY_GATE_PASSED'),
                       'duration': (host.SECONDS + 480, 'PASSED')}[profile]
    return _wait(output, profile, bound, expected, strict=True)


def ready_for_proof(result):
    worker = result.get('worker') or {}
    return (result.get('reason') == 'DETACHED_TELEMETRY_TERMINAL_PROOF_REQUIRED'
            and worker.get('Status') == 'exited' and worker.get('Running') is False
            and worker.get('ExitCode') == 0 and worker.get('OOMKilled') is False
            and result.get('restart_count') == 0)


def _wait(output, stage, bound, expected, *, strict=False):
    is_recovery = stage == 'history-recovery'
    status = recovery.status if is_recovery else host.status
    deadline = time.monotonic() + bound
    read_failures = 0
    while True:
        if time.monotonic() >= deadline:
            raise TimeoutError('CANDIDATE_STAGE_DEADLINE:' + stage)
        try:
            result = status(output)
        except (ValueError, subprocess.TimeoutExpired) as exc:
            # Retry only a read-only Docker observation, never a launch,
            # qualification, identity failure or trading action. A brief daemon
            # restart must not itself kill an otherwise surviving worker.
            docker_read = (isinstance(exc, ValueError)
                           and str(exc) == 'COMMAND_FAILED:docker:container')
            if isinstance(exc, subprocess.TimeoutExpired):
                docker_read = isinstance(exc.cmd, (list, tuple)) and list(exc.cmd[:3]) == [
                    'docker', 'container', 'inspect']
            if not docker_read:
                raise
            read_failures += 1
            print(json.dumps({'event': 'CANDIDATE_STATUS_READ_UNAVAILABLE',
                              'stage': stage, 'attempt': read_failures,
                              'error_class': type(exc).__name__}), flush=True)
            if read_failures >= MAX_STATUS_READ_FAILURES:
                raise ValueError('CANDIDATE_STATUS_UNAVAILABLE:' + stage) from exc
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError('CANDIDATE_STAGE_DEADLINE:' + stage) from exc
            time.sleep(min(10, remaining))
            continue
        if time.monotonic() >= deadline:
            raise TimeoutError('CANDIDATE_STAGE_DEADLINE:' + stage)
        if result['status'] not in RUNNING:
            # Only the documented stopped-but-unsealed state can enter the
            # independent verifier. A failed workload is never retried.
            if not is_recovery and result['status'] == 'INCOMPLETE':
                if strict and not ready_for_proof(result):
                    raise ValueError('STOPPED_SUCCESSFUL_SOAK_REQUIRED')
                result = host.qualify(output)
            if time.monotonic() >= deadline:
                raise TimeoutError('CANDIDATE_STAGE_DEADLINE:' + stage)
            if result['status'] != expected:
                raise ValueError('CANDIDATE_STAGE_FAILED:' + stage + ':' + result['status'])
            if read_failures:
                result = dict(result, status_read_failures=read_failures)
            return result
        time.sleep(min(10, max(0, deadline - time.monotonic())))


def stop_owned(output, expected_image):
    """Stop only this controller's exact worker, after checking its isolation."""
    receipt = json.loads((output / 'host.json').read_text())
    item, = json.loads(host.command(['docker', 'container', 'inspect', receipt['container_id']]))
    valid = (recovery.isolation(host, item, receipt, output)
             if receipt.get('version') == 'paper-continuous-host-v1'
             else host.isolation_matches(item, receipt))
    if not valid or item['Image'] != expected_image:
        raise ValueError('OWNED_CANDIDATE_CONTAINER_REQUIRED')
    if item['State']['Running']:
        host.command(['docker', 'stop', '--time', '10', receipt['container_id']])


def require_stage(receipt, record, index):
    """Check the same contract on launch and when re-reading stopped evidence."""
    helper = record.get('harness_release')
    if index == 0:
        valid = recovery.full_history_contract(receipt, helper, record.get('storage_profile'))
    else:
        valid = (receipt.get('version') == 'paper-soak-host-v4'
                 and receipt.get('helper_release') == helper
                 and receipt.get('artifact_kind') == host.artifact.KIND
                 and receipt.get('profile') == STAGES[index])
    if not valid or not isinstance(helper, str) or not re.fullmatch('[0-9a-f]{40}', helper):
        raise ValueError('CANDIDATE_STAGE_CONTRACT_CHANGED')


def worker(output):
    output = output.resolve(strict=True)
    if ROOT != output / 'source':
        raise ValueError('RETAINED_CANDIDATE_SOURCE_REQUIRED')
    with (output / 'controller.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        record = json.loads((output / 'candidate.json').read_text())
        if record['status'] != 'CREATED' or record['stages']:
            raise ValueError('NEW_CANDIDATE_ONLY_NO_REPLAY')
        current, image_id = None, None

        def persist():
            record['updated_at'] = datetime.now(UTC).isoformat()
            host.save(output / 'candidate.json', record)

        previous = install_signal_handlers()
        try:
            storage_profile = record.get('storage_profile')
            recovery.profiles(recovery.HISTORY_PROFILE, storage_profile)
            selection = record.get('artifact_selection', 'BUILD')
            if selection not in ('BUILD', 'PINNED_IMAGE'):
                raise ValueError('EXPLICIT_CANDIDATE_ARTIFACT_REQUIRED')
            runtime = Path(record.get('runtime_checkout', str(ROOT)))
            expected_runtime = output / 'runtime' if selection == 'PINNED_IMAGE' else ROOT
            if runtime != expected_runtime or runtime.resolve(strict=True) != runtime:
                raise ValueError('RETAINED_RUNTIME_SOURCE_REQUIRED')
            harness_release = record.get('harness_release', record['release'])
            record['status'] = 'RUNNING'
            record['active_stage'] = 'verify-image' if selection == 'PINNED_IMAGE' else 'build'
            persist()
            if source_identity(ROOT) != harness_release or source_identity(runtime) != record['release']:
                raise ValueError('CANDIDATE_SOURCE_CHANGED')
            checkout = Path(record['checkout'])
            with host.LOCK.open('a') as build_lock:
                fcntl.flock(build_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                host.idle(checkout)
                host.resources.require_capacity(host.resources.PAPER)
                if selection == 'PINNED_IMAGE':
                    prior = recovery.pinned_runtime(host, runtime, record['image_id'])
                    if prior['release'] != record['release'] or prior['image_id'] != record['image_id']:
                        raise ValueError('CANDIDATE_ARTIFACT_CHANGED')
                    image_id = prior['image_id']
                else:
                    build = output / 'build'
                    build.mkdir(mode=0o700)
                    image_id = host.artifact.build(runtime, build, record['release'], command=host.command)
            record['image_id'] = image_id
            persist()
            entry = None
            for index, name in enumerate(STAGES):
                current = None
                if source_identity(ROOT) != harness_release or source_identity(runtime) != record['release']:
                    raise ValueError('CANDIDATE_SOURCE_CHANGED')
                record['active_stage'] = name
                if selection == 'PINNED_IMAGE':
                    if output.parent != host.EVIDENCE or host.EVIDENCE.resolve(strict=True) != host.EVIDENCE:
                        raise ValueError('CANONICAL_EVIDENCE_DIRECTORY_REQUIRED')
                    sample = pinned_storage(host.EVIDENCE, name)
                    record.setdefault('storage_forecasts', []).append(sample)
                    if sample.get('status') != 'SCENARIO_FITS':
                        raise ValueError('PINNED_CANDIDATE_STORAGE_REQUIRED')
                persist()
                if name == 'history-recovery':
                    result = recovery.start(None, checkout, history_profile=recovery.HISTORY_PROFILE,
                                            runtime_checkout=runtime, image_id=image_id,
                                            storage_profile=storage_profile)
                elif name == 'entry':
                    result = host.start(checkout, profile=name, resource_profile=host.resources.PAPER,
                                        runtime_checkout=runtime, image_id=image_id)
                else:
                    result = host.start(checkout, profile=name, resource_profile=host.resources.PAPER,
                                        reuse_artifact=entry, runtime_checkout=runtime)
                current = Path(result['evidence_directory']).resolve(strict=True)
                receipt = json.loads((current / 'host.json').read_text())
                if (receipt['release'] != record['release']
                        or (image_id is not None and receipt['image_id'] != image_id)):
                    raise ValueError('CANDIDATE_ARTIFACT_CHANGED')
                require_stage(receipt, record, index)
                image_id = receipt['image_id']
                record['image_id'] = image_id
                stage = {'stage': name, 'status': 'RUNNING', 'evidence_directory': str(current)}
                record['stages'].append(stage)
                persist()
                result = wait_stage(current, index=index)
                stage['status'] = result['status']
                if result.get('status_read_failures'):
                    stage['status_read_failures'] = result['status_read_failures']
                persist()
                if name == 'entry':
                    entry = current
                current = None
            record.update(status='BOUNDED_CHECKS_PASSED', active_stage=None)
        except BaseException as exc:
            record.update(controller_failure(exc, allow_reason=True))
            if record['stages'] and record['stages'][-1]['status'] == 'RUNNING':
                record['stages'][-1]['status'] = record['status']
            # Record the original cause before Docker cleanup, which can itself
            # fail when the container daemon is being restarted.
            persist()
            if current is not None and image_id is not None:
                try:
                    stop_owned(current, image_id)
                except BaseException as cleanup:  # noqa: BLE001 -- retain cleanup evidence and re-raise the primary failure
                    record['cleanup_error_class'] = type(cleanup).__name__
            raise
        finally:
            restore_signal_handlers(previous)
            persist()
    return record


class StageUnverified(ValueError):
    def __init__(self, stage, reason=None, trial=None):
        super().__init__('CANDIDATE_STAGE_NO_LONGER_PASSES:' + stage)
        self.stage = stage
        self.trial = trial
        self.reason = reason if reason in ('MEMORY_HEADROOM_NOT_QUALIFIED', 'ENTRY_MARGIN_NOT_QUALIFIED',
                                           'LIVE_OBSERVATION_EVIDENCE_REQUIRED',
                                           'ENTRY_MEASUREMENTS_REQUIRED') else None


def verified_stages(output, record):
    """Keep the exact receipt descriptors used in existing duration prerequisites."""
    stages, _, _ = _verified_candidate(output, record)
    return stages


def _verified_candidate(output, record):
    """Recheck completed prerequisites; an old controller flag grants no pass.

    Existing readers verify the recovery harness and stopped entry proof. This
    adds the cross-stage identity/link checks without launching new verification
    containers, changing retained evidence or authorizing duration/deployment.
    """
    recovery.profiles(recovery.HISTORY_PROFILE, record.get('storage_profile'))
    if (record['status'] != 'BOUNDED_CHECKS_PASSED'
            or not re.fullmatch('[0-9a-f]{40}', record['release'])
            or not re.fullmatch('sha256:[0-9a-f]{64}', record['image_id'])
            or any(record.get(key) is not False for key in
                   ('live_enabled', 'daily_paper_resumed', 'full_release_qualified'))
            or [s['stage'] for s in record['stages']] != list(STAGES)
            or [s['status'] for s in record['stages']] != list(PASSED)):
        raise ValueError('COMPLETE_BOUNDED_CANDIDATE_REQUIRED')
    checked, sources, folders = [], {}, []
    identity, history = None, None
    entries = {}
    for index, stage in enumerate(record['stages']):
        folder = Path(stage['evidence_directory'])
        if not folder.is_absolute() or folder.resolve(strict=True) != folder or folder in folders:
            raise ValueError('DISTINCT_CANONICAL_STAGE_EVIDENCE_REQUIRED')
        folders.append(folder)
        source = folder / 'host.json'
        sources[source] = source.read_bytes()
        receipt = json.loads(sources[source])
        actual = {key: receipt[key] for key in ('release', 'image_id', 'application_manifest_sha256',
                                              'artifact_inputs_sha256', 'resources')}
        if (actual['release'] != record['release'] or actual['image_id'] != record['image_id']
                or actual['resources'] != host.resources.limits(host.resources.PAPER)
                or any(not re.fullmatch('[0-9a-f]{64}', actual[key]) for key in
                       ('application_manifest_sha256', 'artifact_inputs_sha256'))
                or (identity is not None and actual != identity)):
            raise ValueError('CANDIDATE_ARTIFACT_CHANGED')
        identity = actual
        require_stage(receipt, record, index)
        if index == 2 and receipt.get('artifact_source') != str(folders[1]):
            raise ValueError('CANDIDATE_ENTRY_SERIES_LINK_CHANGED')
        fresh = recovery.status(folder) if index == 0 else host.status(folder)
        if (fresh['status'] != PASSED[index] or fresh.get('image_id') != record['image_id']
                or fresh.get('live_enabled') is not False):
            if index == 2 and fresh.get('reason') == 'THREE_COMPLETE_ENTRY_TRIALS_REQUIRED':
                for number, trial in enumerate(fresh.get('trials', [])[:3], 1):
                    if trial.get('status') != 'ENTRY_GATE_PASSED':
                        raise StageUnverified(STAGES[index], trial.get('reason'), number)
            raise StageUnverified(STAGES[index], fresh.get('reason'))
        if index == 0:
            history = fresh['result']
        else:
            rows = fresh.get('entry_measurements')
            if not isinstance(rows, list) or len(rows) != (1 if index == 1 else 3):
                raise StageUnverified(STAGES[index], 'ENTRY_MEASUREMENTS_REQUIRED')
            entries[STAGES[index]] = rows
        checked.append({'stage': STAGES[index], 'status': fresh['status'],
                        'evidence_directory': str(folder), 'receipt_sha256': host.digest(receipt)})
    if (json.loads((output / 'candidate.json').read_bytes()) != record
            or any(path.read_bytes() != contents for path, contents in sources.items())):
        raise ValueError('CANDIDATE_EVIDENCE_CHANGED_DURING_READ')
    return checked, history, entries


def same_launch(before, after):
    """A build can acquire an image ID and the controller can append stages."""
    keys = ('version', 'unit', 'created_at', 'release', 'harness_release', 'checkout', 'runtime_checkout',
            'storage_profile', 'artifact_selection', 'controller_timeout_seconds',
            'live_enabled', 'daily_paper_resumed', 'full_release_qualified')
    if 'image_id' in before or before.get('artifact_selection') == 'PINNED_IMAGE':
        keys += ('image_id',)
    if any(before.get(k) != after.get(k) for k in keys):
        return False
    old, new = before.get('stages'), after.get('stages')
    if not isinstance(old, list) or not isinstance(new, list) or not len(old) <= len(new) <= len(STAGES):
        return False
    for index, stage in enumerate(new):
        if (not isinstance(stage, dict) or stage.get('stage') != STAGES[index]
                or not isinstance(stage.get('evidence_directory'), str)):
            return False
        if index < len(old) and (not isinstance(old[index], dict) or any(
                old[index].get(k) != stage[k] for k in ('stage', 'evidence_directory'))):
            return False
    return True


def status(output):
    output = output.resolve(strict=True)
    path = output / 'candidate.json'
    record = json.loads(path.read_text())
    if record['version'] != 'paper-candidate-check-v1' or record['unit'] != output.name + '.service':
        raise ValueError('CANDIDATE_RECEIPT_REQUIRED')
    pending = ('CREATED', 'RUNNING')
    state = None
    if record['status'] in pending:
        try:
            state = host.command(['systemctl', 'show', '--property=ActiveState', '--value', record['unit']])
        except (OSError, ValueError, subprocess.SubprocessError):
            state = None
        # The controller atomically saves its terminal receipt before systemd
        # can collect the service. Sample once more, even if show failed.
        latest = host.load_optional(path)
        if (not same_launch(record, latest)
                or latest.get('status') not in (*pending, 'INTERRUPTED', 'FAILED', 'BOUNDED_CHECKS_PASSED')):
            return {'status': 'INCOMPLETE', 'reason': 'CANDIDATE_RECEIPT_UNVERIFIED',
                    'unit': record['unit'], 'observed_at': datetime.now(UTC).isoformat()}
        record = latest
    result = dict(record, observed_at=datetime.now(UTC).isoformat())
    # Derived fields belong only to this read, even if someone saved an old response.
    for key in ('verified_stages', 'history_measurements', 'entry_measurements',
                'verification_error_class', 'unverified_stage', 'unverified_trial', 'stage_reason'):
        result.pop(key, None)
    if record['status'] == 'BOUNDED_CHECKS_PASSED':
        try:
            stages, history, entries = _verified_candidate(output, record)
            result.update(verified_stages=stages, history_measurements=history_measurements(history),
                          entry_measurements=entries)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
            result.update(status='INCOMPLETE', reason='CANDIDATE_PREREQUISITES_UNVERIFIED',
                          verification_error_class=type(exc).__name__)
            if isinstance(exc, StageUnverified):
                result['unverified_stage'] = exc.stage
                if exc.trial is not None:
                    result['unverified_trial'] = exc.trial
                if exc.reason:
                    result['stage_reason'] = exc.reason
        return result
    if record['status'] in pending:
        if state in ('inactive', 'failed'):
            result.update(status='INTERRUPTED', controller_state=state)
        elif state not in ('active', 'activating'):
            result.update(status='INCOMPLETE', reason='CONTROLLER_STATE_UNAVAILABLE')
    if record['stages']:
        stage = record['stages'][-1]
        source = Path(stage['evidence_directory'])
        try:
            value = recovery.status(source) if stage['stage'] == 'history-recovery' else host.status(source)
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
            # A Docker outage must not hide the already recorded controller
            # stop reason or turn an interrupted run into an apparent pass.
            value = {'status': 'UNAVAILABLE', 'error_class': type(exc).__name__}
        result['last_stage_result'] = value
    return result


def history_measurements(history):
    """Summarize the same reverified history, without another Docker or database read."""
    financial = history['financial_history']
    samples = {'seed': history['seed_memory'], 'setup': history['preparation_memory'],
               'financial': financial['cgroup_memory']}
    samples.update((case['right'], case['cgroup_memory']) for case in history['cases'])
    startup = {}
    if all(recovery.startup_measured(case) for case in history['cases']):
        for key in ('first_current_report_seconds', 'startup_publication_waits'):
            startup[key] = {case['right']: case[key] for case in history['cases']}
    return dict(financial_detail(financial), final_accounting=financial['final_accounting'],
                **startup,
                observation_count=len(financial['observations']),
                memory_limit_bytes=financial['cgroup_memory']['max_bytes'],
                lifetime_peak_bytes_at_phase={name: sample['peak_bytes'] for name, sample in samples.items()})


def financial_detail(active):
    """Summarize retained counters only. Never decide a gate from a partial run."""
    def counters(row, keys):
        return {k: row[k] for k in keys if isinstance(row, dict) and type(row.get(k)) is int
                and 0 <= row[k] <= 2**63 - 1}

    def seconds(row, key, *, minimum=0):
        value = row.get(key) if isinstance(row, dict) else None
        return value if type(value) in (int, float) and minimum < value <= CONTROLLER_TIMEOUT_SECONDS else None

    detail = counters(active, ('entry_halted_at_stop', 'decision_slots', 'model_calls',
                               'completed_round_trips', 'overlapping_steps', 'reader_overlapping_steps'))
    orders = counters(active.get('orders'), ('SUBMITTING', 'UNKNOWN', 'PREPARED', 'OPEN', 'PARTIAL',
                                            'FILLED', 'REJECTED', 'CANCELED', 'EXPIRED'))
    if orders:
        detail['orders'] = orders
    rows = active.get('observations')
    if isinstance(rows, list):
        for number, row in enumerate(rows, 1):
            if not isinstance(row, dict):
                continue
            for name, duration in (('max_read_seconds', seconds(row, 'read_seconds')),
                                   ('max_publication_seconds', seconds(row, 'publication_seconds')),
                                   ('max_capture_seconds', seconds(row.get('source_capture'), 'read_seconds'))):
                if duration is not None and duration > detail.get(name, 0):
                    detail[name] = duration
                    if name == 'max_read_seconds':
                        detail['max_read_observation'] = number
    entries = active.get('entries')
    if isinstance(entries, list) and entries:
        detail['entry_attempts'] = len(entries)
        ratios = []
        for index, entry in enumerate(entries):
            remaining = seconds(entry, 'remaining_at_spawn_seconds', minimum=-CONTROLLER_TIMEOUT_SECONDS)
            transport = seconds(entry, 'transport_seconds')
            if remaining is None or transport is None or transport < .000001:
                continue
            status = entry.get('transport_status')
            if status == 'COMPLETE':
                ratios.append((remaining / transport, index))
            if index == len(entries) - 1 and status in ('COMPLETE', 'FAILED', 'INTERRUPTED'):
                detail['last_entry'] = dict(counters(entry, ('slot',)), transport_status=status,
                    remaining_at_spawn_seconds=remaining, transport_seconds=transport)
        if ratios:
            ratio, index = min(ratios)
            detail['min_completed_budget_ratio'] = ratio
            slot = counters(entries[index], ('slot',))
            if slot:
                detail['min_completed_budget_slot'] = slot['slot']
    return detail


def lifecycle_detail(active):
    """Show the last failed case's child without attributing the worker exit to it."""
    phases = active.get('phases')
    if not isinstance(phases, list) or not phases or not isinstance(phases[-1], dict):
        return {}
    last = phases[-1]
    phase = last.get('phase')
    if phase not in ('prepare', 'trade', 'recover', 'protect'):
        return {}
    child = {'phase': phase}
    for key in ('expected_exit_code', 'exit_code'):
        code = last.get(key)
        if type(code) is int and (-127 if key == 'exit_code' else 0) <= code <= 255:
            child[key] = code
    for key in ('timeout_seconds', 'elapsed_seconds'):
        seconds = last.get(key)
        if type(seconds) in (int, float) and 0 <= seconds <= CONTROLLER_TIMEOUT_SECONDS:
            child[key] = seconds
    if type(last.get('timed_out')) is bool:
        child['timed_out'] = last['timed_out']
    view = {'lifecycle_child': child}
    # The runner may have no detail after a signal or a preparation failure.
    # Never borrow a different phase's failure or print an unrestricted receipt.
    failure = active.get('phase_failure')
    if not isinstance(failure, dict) or failure.get('phase') != phase:
        return view
    detail = {'phase': phase, **host.failure_detail(failure)}
    if failure.get('operation') in ('CONTROLLER', 'LIVE_REPORT', 'FINAL_ACCOUNTING', 'TERMINAL_AUDIT'):
        detail['operation'] = failure['operation']
    if failure.get('reason') in ('REPORT_SOURCE_COPY_DEADLINE', 'REPORT_SOURCE_COPY_CAPACITY',
                                 'TERMINAL_REPORT_REQUIRES_STOPPED_OWNER', 'LIFECYCLE_DASHBOARD_BINDING_CHANGED',
                                 'LIFECYCLE_LIVE_ACCOUNTING_UNAVAILABLE', 'LIFECYCLE_CURRENT_PUBLICATION_REQUIRED',
                                 'SOAK_FIRST_PUBLICATION_DEADLINE'):
        detail['reason'] = failure['reason']
    for key in ('startup_publication_waits', 'publications', 'capture_attempts', 'report_reads'):
        if type(failure.get(key)) is int and 0 <= failure[key] <= 2**63 - 1:
            detail[key] = failure[key]
    for key in ('component_failures', 'shutdown_component_failures'):
        rows = failure.get(key)
        if isinstance(rows, list):
            detail[key] = [{'component': row['component'], **host.failure_detail(row)} for row in rows[:8]
                           if isinstance(row, dict) and row.get('component') in
                           ('RUNTIME', 'COLLECTOR', 'PUBLISHER', 'TERMINAL_PUBLISHER')]
    view['phase_failure'] = detail
    return view


def summary(record):
    """Compact operator view of a fully checked status, never an alternate verdict."""
    if record.get('storage_forecasts'):
        record = dict(record)
        record['storage_forecast'] = record.pop('storage_forecasts')[-1]
    stage = record.get('last_stage_result')
    if not stage:
        return record

    def pick(data, keys):
        return {k: data[k] for k in keys.split() if isinstance(data, dict) and k in data}

    view = pick(stage, 'status reason error_class restart_count active_trial progress_age_seconds history_progress')
    view['worker'] = pick(stage.get('worker'), 'Status ExitCode OOMKilled')
    if 'result' in stage:
        result = stage.get('result') or {}
        view['workload'] = pick(result, 'status active_case financial_phase reason error_class')
        active = stage.get('active_case_result') or {}
        view['active'] = pick(active, 'status phase error_class diagnostic_error_class elapsed_seconds final_accounting')
        if isinstance(active.get('observations'), list):
            view['active']['observations'] = len(active['observations'])
        if result.get('active_case') == 'FINANCIAL_HISTORY' and active.get('status') == 'FAILED':
            view['failure_detail'] = financial_detail(active)
        if (result.get('active_case') in ('CALL', 'PUT') and active.get('right') == result['active_case']
                and active.get('status') == 'FAILED'):
            view.update(lifecycle_detail(active))
        financial = result.get('financial_history') or {}
        view['financial'] = pick(financial, 'status orders model_calls decision_slots completed_round_trips final_accounting')
        view['cases'] = [pick(case, 'right status final_accounting') for case in result.get('cases', [])]
        samples = [('seed', result.get('seed_memory')), ('setup', result.get('preparation_memory')),
                   ('financial', financial.get('cgroup_memory'))]
        source = financial or active
        preparation = {k: v for k, v in pick(source,
            'seed_peak_rss_kib migration_peak_rss_kib sqlite_default_secure_delete').items()
            if type(v) is int and v >= 0}
        version = source.get('sqlite_version')
        if isinstance(version, str) and re.fullmatch(r'[0-9]{1,3}(?:[.][0-9]{1,3}){2}', version):
            preparation['sqlite_version'] = version
        if preparation:
            view['preparation'] = preparation
        if view['worker'].get('Status') == 'exited' and view['active'].get('status') == 'RUNNING':
            view['last_inner_record'] = view.pop('active')
        samples.extend((case['right'], case.get('cgroup_memory')) for case in result.get('cases', []))
        samples.append(('failure', result.get('failure_memory')))
        view['lifetime_memory'] = {phase: pick(host.memory_pressure(sample),
            'status peak_bytes limit_bytes headroom_target_met') for phase, sample in samples if sample is not None}
    else:
        view['memory'] = pick(stage.get('memory_pressure'), 'status peak_bytes limit_bytes headroom_target_met')
        view['progress'] = pick(stage.get('progress'), 'status failure elapsed_seconds')
        view['trials'] = [pick(trial, 'trial status reason') for trial in stage.get('trials', [])]
    return dict(record, last_stage_result=view)


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    launch = sub.add_parser('start')
    launch.add_argument('--checkout', type=Path, required=True)
    launch.add_argument('--runtime-checkout', type=Path)
    launch.add_argument('--image-id')
    launch.add_argument('--storage-profile', choices=(recovery.STORAGE_PROFILE,))
    for operation in ('worker', 'status'):
        command = sub.add_parser(operation)
        command.add_argument('--evidence', type=Path, required=True)
        if operation == 'status':
            command.add_argument('--summary', action='store_true')
    args = parser.parse_args()
    result = start(args.checkout, runtime_checkout=args.runtime_checkout,
                   image_id=args.image_id, storage_profile=args.storage_profile) if args.operation == 'start' else (
        worker(args.evidence) if args.operation == 'worker' else status(args.evidence))
    compact = args.operation == 'status' and args.summary
    print(json.dumps(summary(result) if compact else result, indent=2))
    raise SystemExit(0 if result['status'] in ('STARTED', 'RUNNING', 'CREATED', 'BOUNDED_CHECKS_PASSED') else 1)
