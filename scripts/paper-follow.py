#!/usr/bin/env python3
"""Follow one pinned candidate through offline PAPER checks, optionally stopping before release."""

import argparse
import fcntl
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
VERSION = 'paper-follow-v1'
spec = importlib.util.spec_from_file_location('release_gate', Path(__file__).with_name('paper-release-gate.py'))
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)
candidate, host = gate.candidate, gate.host
TIMEOUT = candidate.CONTROLLER_TIMEOUT_SECONDS + candidate.BOUNDS[1] + host.SECONDS + 900 + gate.CONTROLLER_SECONDS
ACTIVE = ('CREATED', 'RUNNING')
SCHEDULED = ('PROVIDER_SCHEDULED', 'PROVIDER_SCHEDULE_UNCONFIRMED')
NY = ZoneInfo('America/New_York')
PASS = 'BOUNDED_CHECKS_PASSED'
OFFLINE_PASS = 'OFFLINE_CHECKS_PASSED'
UPGRADE_SETTLE_SECONDS = 1800
FOLLOW_IDENTITY = ('version', 'checkout', 'candidate_evidence', 'candidate_helper_release',
                   'candidate_artifact_selection', 'release', 'runtime_checkout', 'image_id')


def candidate_runtime(path, current):
    selection = current.get('artifact_selection')
    if selection not in ('BUILD', 'PINNED_IMAGE'):
        raise ValueError('CANDIDATE_ARTIFACT_SELECTION_REQUIRED')
    runtime = path / ('source' if selection == 'BUILD' else 'runtime')
    if (current.get('runtime_checkout') != str(runtime)
            or (selection == 'BUILD' and (current.get('status') != PASS
                                         or current.get('harness_release') != current.get('release')))):
        raise ValueError('COMPLETE_MATCHING_CANDIDATE_LAYOUT_REQUIRED')
    if runtime.resolve(strict=True) != runtime:
        raise ValueError('CANONICAL_CANDIDATE_REQUIRED')
    return selection, runtime


def read_candidate(record):
    path = Path(record['candidate_evidence'])
    current = gate.read(path / 'candidate.json')
    candidate_runtime(path, current)
    expected = {'version': 'paper-candidate-check-v1', 'unit': path.name + '.service',
                'artifact_selection': record.get('candidate_artifact_selection', 'PINNED_IMAGE'),
                'storage_profile': 'row-checkpoint-v1',
                'harness_release': record['candidate_helper_release'],
                **{k: record[k] for k in ('checkout', 'release', 'runtime_checkout', 'image_id')}}
    if (any(current.get(k) != v for k, v in expected.items())
            or any(current.get(k) is not False for k in
                   ('live_enabled', 'daily_paper_resumed', 'full_release_qualified'))):
        raise ValueError('PINNED_CANDIDATE_CHANGED')
    return current


def active(unit):
    return host.command(['systemctl', 'show', '--property=ActiveState', '--value', unit]) in (
        'active', 'activating')


def upgrade_time(property_name):
    value = host.command(['busctl', '--system', 'get-property', 'org.freedesktop.systemd1',
                          '/org/freedesktop/systemd1/unit/apt_2ddaily_2dupgrade_2etimer',
                          'org.freedesktop.systemd1.Timer', property_name])
    if not re.fullmatch(r't [0-9]{1,20}', value) or not 0 < int(value[2:]) < 2**64 - 1:
        field = 'LAST' if property_name == 'LastTriggerUSec' else 'NEXT'
        raise ValueError('UPGRADE_TIMER_UNAVAILABLE_' + field)
    return int(value[2:])


def upgrade_delay(observed, due, *, minimum_seconds=TIMEOUT):
    if type(observed) is not int or type(due) is not int or not 0 < observed < due:
        raise ValueError('UPGRADE_TIMER_UNAVAILABLE_INTERVAL')
    if type(minimum_seconds) is not int or minimum_seconds < TIMEOUT:
        raise ValueError('UPGRADE_WINDOW_TOO_SHORT')
    seconds = (due - observed + 999_999) // 1_000_000
    return seconds + UPGRADE_SETTLE_SECONDS if seconds <= minimum_seconds else 0


def upgrade_service_state():
    return host.command(['systemctl', 'show', '--property=ActiveState', '--value',
                         'apt-daily-upgrade.service'])


def upgrade_window(*, plan=None, minimum_seconds=TIMEOUT):
    """Plan one activation or recheck it. Never change APT or reschedule a worker."""
    shutdown = host.command(['busctl', '--system', 'get-property', 'org.freedesktop.login1',
                             '/org/freedesktop/login1', 'org.freedesktop.login1.Manager', 'ScheduledShutdown'])
    if shutdown not in ('(st) "" 18446744073709551615', '(st) "" 0'):
        raise ValueError('SHUTDOWN_STATE_UNSAFE')
    due = upgrade_time('NextElapseUSecRealtime')
    if upgrade_service_state() != 'inactive':
        raise ValueError('UPGRADE_SERVICE_NOT_IDLE')
    now = time.time_ns() // 1000
    # Require space for the existing controller ceiling. The extra half hour
    # only selects a wakeup time. It cannot substitute for a fresh observation.
    delay = upgrade_delay(now, due, minimum_seconds=minimum_seconds)
    result = {'observed_usec': now, 'next_upgrade_usec': due, 'delay_seconds': delay,
              'earliest_start_ny': datetime.fromtimestamp(now / 1_000_000 + delay, NY).isoformat()}
    if plan is not None:
        if (plan['delay_seconds'] != upgrade_delay(plan.get('observed_usec'), plan.get('next_upgrade_usec'),
                                                   minimum_seconds=minimum_seconds)
                or now < plan['observed_usec'] + plan['delay_seconds'] * 1_000_000):
            raise ValueError('UPGRADE_PLAN_MISMATCH')
        if delay:
            raise ValueError('UPGRADE_OVERLAPS_OFFLINE_CHECKS')
        if plan['delay_seconds']:
            last = upgrade_time('LastTriggerUSec')
            if not plan['observed_usec'] < last <= now:
                raise ValueError('UPGRADE_TRIGGER_UNCONFIRMED')
            result['last_trigger_usec'] = last
    return result


def await_candidate(record):
    # Only observe the existing controller. It owns its own clock and cleanup.
    deadline = time.monotonic() + candidate.CONTROLLER_TIMEOUT_SECONDS
    while True:
        current = read_candidate(record)
        if current['status'] in ACTIVE and not active(current['unit']):
            # The terminal receipt can land between read and systemctl.
            current = read_candidate(record)
            if current['status'] in ACTIVE:
                raise ValueError('CANDIDATE_CONTROLLER_INTERRUPTED')
        if current['status'] == PASS:
            candidate.verified_stages(Path(record['candidate_evidence']), current)
            return
        if current['status'] not in ACTIVE:
            raise ValueError('CANDIDATE_NOT_PASSED:' + current['status'])
        left = deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError('CANDIDATE_OBSERVATION_DEADLINE')
        time.sleep(min(left, 15))


def launch_service(output, unit, action, limit, *options):
    try:
        host.command(['systemd-run', '--quiet', '--collect', '--unit=' + unit, *options,
                      '--property=Type=exec', f'--property=RuntimeMaxSec={limit}', '--property=Restart=no',
                      '--property=KillMode=mixed', '--property=TimeoutStopSec=60', '--property=UMask=0077',
                      '--property=StandardOutput=append:' + str(output / 'controller.log'),
                      '--property=StandardError=inherit', '--expand-environment=no',
                      sys.executable, '-I', str(output / 'source/scripts/paper-follow.py'),
                      action, '--evidence', str(output)])
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
    return True


def require_storage(output, stage, forecasts):
    """Measure the evidence volume before a new claim or handoff, never during trading."""
    if output.parent != host.EVIDENCE or host.EVIDENCE.resolve(strict=True) != host.EVIDENCE:
        raise ValueError('CANONICAL_EVIDENCE_DIRECTORY_REQUIRED')
    try:
        sample = candidate.pinned_storage(host.EVIDENCE, stage)
    except (OSError, ValueError) as exc:
        sample = {'stage': stage, 'observed_at': datetime.now(UTC).isoformat(),
                  'status': 'UNAVAILABLE', 'error_class': type(exc).__name__}
    forecasts.append(sample)
    if sample.get('stage') != stage or sample.get('status') != 'SCENARIO_FITS':
        raise ValueError('FOLLOW_STORAGE_REQUIRED')


def prior_reporting_failure(suffix, binding):
    """Pin the stopped v1 failure. No path, arbitrary attempt ID or retry count from the caller."""
    if not re.fullmatch(r'[a-z0-9_]{8}', suffix):
        raise ValueError('REPORTING_CANDIDATE_REQUIRED')
    prior = host.EVIDENCE / ('trade-bot-follow-' + suffix)
    read = host.harness_module().read
    with (prior / 'controller.lock').open('rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        record = json.loads(read(prior / 'follow.json'))
        if (record.get('status') != 'FAILED' or record.get('active_stage') != 'reporting'
                or record.get('offline_only') is not True or record.get('provider_session') is not None
                or record.get('unit') != 'trade-bot-release-gate-' + suffix + '.service'
                or record.get('stages') != [{'stage': 'candidate', 'status': PASS}]
                or any(k in record for k in ('duration_evidence', 'release_evidence', 'provider_unit'))
                or any(record.get(k) != binding[k] for k in FOLLOW_IDENTITY)
                or any(record.get(k) != v for k, v in gate.BOUNDARIES.items())
                or record['helper_release'] == binding['helper_release']):
            raise ValueError('FAILED_OFFLINE_REPORTING_REQUIRED')
        folder = Path(record['reporting_evidence'])
        if (folder.parent != host.EVIDENCE or folder.resolve(strict=True) != folder
                or not re.fullmatch('trade-bot-offline-soak-' + binding['release'][:12] + '-[a-z0-9_]{8}', folder.name)):
            raise ValueError('CANONICAL_REPORTING_REQUIRED')
        receipt = json.loads(read(folder / 'host.json'))
        expected = dict(version='paper-soak-host-v4', profile='entry', seconds=335,
                        activity_profile='same-owner-targets-v1', data=str(folder / 'data'),
                        **{k: record[k] for k in ('release', 'image_id', 'helper_release', 'checkout')})
        if any(receipt.get(k) != v for k, v in expected.items()):
            raise ValueError('PRIOR_REPORTING_CONTRACT_REQUIRED')
        root = folder / 'data/run'
        progress, summary, report = (json.loads(read(root / name)) for name in
                                     ('progress.json', 'summary.json', 'report.json'))
        execution = {'status': 'RECORDED', 'entry_fills': 2, 'exit_fills': 1,
                     'completed_round_trips': 1, 'carry_in_exits': 0}
        if (progress.get('status') != 'FAILED' or progress.get('failure') != 'ACTIVITY_FLAT_ACCOUNTING_REQUIRED'
                or summary.get('status') != 'FAILED' or summary.get('child_exit_code') != 1
                or report.get('account_total_fills') != 3 or report.get('run_execution') != execution):
            raise ValueError('REPORTING_CUTOFF_FAILURE_REQUIRED')
        return host.digest([record, receipt, progress, summary, report])


def prior_duration_failure(suffix, binding):
    """Only the diagnosed, stopped R2 run permits the R3 successor."""
    prior = host.EVIDENCE / ('trade-bot-follow-' + suffix + '-r2')
    read = host.harness_module().read
    pin = json.loads(read(ROOT / 'docs/PAPER_DURATION_R2_HOST_20261218.json'))
    if str(prior) != pin['evidence_directory'] or prior.resolve(strict=True) != prior:
        raise ValueError('DIAGNOSED_DURATION_REQUIRED')
    with (prior / 'controller.lock').open('rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        record = json.loads(read(prior / 'follow.json'))
        if (any(record.get(k) != v for k, v in pin.items() if k not in ('source', 'evidence_directory', 'current'))
                or any(record.get(k) != binding[k] for k in FOLLOW_IDENTITY)
                or any(record.get(k) != v for k, v in gate.BOUNDARIES.items())
                or record['helper_release'] == binding['helper_release']
                or any(k in record for k in ('release_evidence', 'provider_unit', 'prior_duration_sha256'))):
            raise ValueError('FAILED_OFFLINE_DURATION_REQUIRED')
        if record['prior_reporting_sha256'] != prior_reporting_failure(suffix, record):
            raise ValueError('PRIOR_REPORTING_CHANGED')
        snapshot = offline_snapshot(record)
        receipt, result = gate.module('paper-dashboard-check').stopped(host, pin)
        links = receipt['duration_prerequisites']
        if (receipt != snapshot['duration'][0] or result['exit_code'] != 1
                or result['oom_killed'] is not False or result['restart_count'] != 0
                or links['candidate'] != record['candidate_evidence']
                or links['reporting'] != record['reporting_evidence']
                or links['reporting_sha256'] != host.digest(snapshot['reporting'][0])
                or snapshot['reporting'][1]['execution'] != record['stages'][1]['execution']):
            raise ValueError('DURATION_FAILURE_LINKS_CHANGED')
        # Recheck the original reporting seal and candidate without promoting R2.
        host.verify_duration_prerequisites(receipt)
        if snapshot != offline_snapshot(record) or record != json.loads(read(prior / 'follow.json')):
            raise ValueError('PRIOR_DURATION_CHANGED')
        return host.digest([record, snapshot])


def check_successor(output, record, offline_only):
    for revision, stage, verify in (('r2', 'reporting', prior_reporting_failure),
                                    ('r3', 'duration', prior_duration_failure)):
        field = 'prior_' + stage + '_sha256'
        if not output.name.endswith('-' + revision) and field not in record:
            continue
        match = re.fullmatch(r'trade-bot-follow-([a-z0-9_]{8})-' + revision, output.name)
        if (not offline_only or not match or output.parent != host.EVIDENCE
                or any(record.get(k) != v for k, v in gate.BOUNDARIES.items())
                or record['unit'] != f'trade-bot-release-gate-{match[1]}-{revision}.service'
                or record['candidate_evidence'] != str(host.EVIDENCE / ('trade-bot-candidate-' + match[1]))
                or record.get(field) != verify(match[1], record)):
            raise ValueError('PRIOR_' + stage.upper() + '_CHANGED')


def start(checkout, run, image_id, provider_session=None, *, offline_only=False,
          after_reporting_failure=False, after_duration_failure=False):
    if os.geteuid() != 0:
        raise ValueError('ROOT_HOST_OPERATOR_REQUIRED')
    if type(offline_only) is not bool or (offline_only and provider_session is not None):
        raise ValueError('OFFLINE_FOLLOW_FORBIDS_PROVIDER')
    if type(after_reporting_failure) is not bool or (after_reporting_failure and not offline_only):
        raise ValueError('REPORTING_SUCCESSOR_OFFLINE_ONLY')
    if (type(after_duration_failure) is not bool
            or (after_duration_failure and (after_reporting_failure or not offline_only))):
        raise ValueError('DURATION_SUCCESSOR_OFFLINE_ONLY')
    match = re.fullmatch('trade-bot-candidate-([a-z0-9_]{8})', run.name)
    if not match or run.parent != host.EVIDENCE or run.resolve(strict=True) != run:
        raise ValueError('CANONICAL_CANDIDATE_REQUIRED')
    checkout = checkout.resolve(strict=True)
    selection, runtime = candidate_runtime(run, gate.read(run / 'candidate.json'))
    if any(p.resolve(strict=True) != p for p in (runtime, run / 'source', run / 'candidate.json')):
        raise ValueError('CANONICAL_CANDIDATE_REQUIRED')
    helper = candidate.source_identity(ROOT)
    artifact = gate.recovery.pinned_runtime(host, runtime, image_id)
    suffix = match[1] + ('-r3' if after_duration_failure else '-r2' if after_reporting_failure else '')
    output = host.EVIDENCE / ('trade-bot-follow-' + suffix)
    source = output / 'source'
    unit = 'trade-bot-release-gate-' + suffix + '.service'
    binding = {'version': VERSION, 'helper_release': helper, 'checkout': str(checkout),
               'candidate_evidence': str(run), 'candidate_helper_release': candidate.source_identity(run / 'source'),
               'candidate_artifact_selection': selection,
               'release': artifact['release'], 'runtime_checkout': str(runtime), 'image_id': image_id,
               'unit': unit, 'provider_session': provider_session, **gate.BOUNDARIES}
    current = read_candidate(binding)
    if after_reporting_failure:
        binding['prior_reporting_sha256'] = prior_reporting_failure(match[1], binding)
    if after_duration_failure:
        binding['prior_duration_sha256'] = prior_duration_failure(match[1], binding)
    check = f'python3 -IB {source}/scripts/paper-follow.py status --evidence {output}'
    result = {'evidence_directory': str(output), 'check_command': check, 'live_enabled': False,
              'offline_only': offline_only}
    # An exclusive, durable directory claim survives lost launch replies or reboots.
    if output.exists():
        if output.resolve(strict=True) != output:
            raise ValueError('CANONICAL_FOLLOW_REQUIRED')
        previous = gate.read(output / 'follow.json')
        if (previous.get('offline_only', False) is not offline_only
                or any(previous.get(k) != v for k, v in binding.items())):
            raise ValueError('FOLLOW_BINDING_CHANGED')
        return dict(result, status='ALREADY_QUEUED', recorded_status=previous['status'])
    if current['status'] != PASS and (offline_only or current['status'] not in ACTIVE):
        raise ValueError('CANDIDATE_NOT_PASSED:' + current['status'])
    if provider_session is not None:
        target = date.fromisoformat(provider_session)
        if target.isoformat() != provider_session or target < datetime.now(NY).date():
            raise ValueError('VALID_PROVIDER_SESSION_REQUIRED')
    host.command(['git', '-C', str(ROOT), 'merge-base', '--is-ancestor',
                  candidate.source_identity(checkout), artifact['release']])
    forecasts = []
    require_storage(output, 'reporting', forecasts)
    options = []
    if offline_only:
        window = upgrade_window()
        result['upgrade_window'] = binding['upgrade_window'] = window
        if window['delay_seconds']:
            options = ['--on-active=' + str(window['delay_seconds']) + 's',
                       '--timer-property=RemainAfterElapse=no', '--timer-property=AccuracySec=1s']
    output.mkdir(mode=0o700)
    host.command(['git', '-C', str(ROOT), 'worktree', 'add', '--detach', str(source), helper])
    host.save(output / 'follow.json', dict(binding, status='CREATED', stages=[], active_stage=None,
                                          storage_forecasts=forecasts, offline_only=offline_only,
                                          controller_timeout_seconds=TIMEOUT, created_at=datetime.now(UTC).isoformat()))
    # Use a common basename for the transient timer and its service.
    name = unit.removesuffix('.service') if options else unit
    started = launch_service(output, name, 'offline-worker' if offline_only else 'worker', TIMEOUT, *options)
    label = 'OFFLINE_SCHEDULED' if options else 'STARTED'
    return dict(result, status=label if started else 'LAUNCH_UNCONFIRMED', provider_session=provider_session)


def offline_binding(record):
    """Only a calendar stop before any provider work can defer to the designated session."""
    prior = gate.read(Path(record['release_evidence']) / 'gate.json')
    expected = [('duration', 'PASSED'), ('production-image', 'IMAGE_CHECK_PASSED'),
                ('migration', 'MIGRATION_REHEARSAL_PASSED'), ('provider', 'NOT_TESTED')]
    if (prior['status'] != 'BLOCKED' or prior['active_stage'] != 'provider'
            or prior['target_session'] != record['provider_session']
            or any(prior.get(k) != record[k] for k in
                   ('checkout', 'helper_release', 'image_id', 'release', 'duration_evidence'))
            or [(s['stage'], s['status']) for s in prior['stages']] != expected
            or not prior.get('image_evidence') or not prior.get('migration_evidence')
            or prior['stages'][-1].get('evidence_directory') != prior['provider_evidence']):
        raise ValueError('OFFLINE_GATES_AND_UNTESTED_WINDOW_REQUIRED')
    provider = gate.module('paper-provider-check').status(Path(prior['provider_evidence']))
    window = provider.get('last_stage_result') or {}
    if (provider['status'] != 'NOT_TESTED' or provider.get('cleanup_unconfirmed')
            or any(provider.get(k) != prior[k] for k in ('release', 'image_id', 'target_session', 'checkout'))
            or provider.get('harness_release') != prior['helper_release']
            or provider.get('source_inputs_sha256') != prior['helper_inputs_sha256']
            or provider.get('live_enabled') is not False
            or [s['stage'] for s in provider['stages']] != ['window']
            or window.get('target_session') != record['provider_session'] or window.get('status') != 'NOT_TESTED'
            or window.get('reason') not in ('MARKET_CLOSED', 'FIRST_COMPLETED_BAR_PENDING', 'TARGET_SESSION_MISMATCH')):
        raise ValueError('PROVIDER_WINDOW_ONLY_REQUIRED')
    return host.digest({k: prior[k] for k in ('image_evidence', 'migration_evidence', 'provider_evidence',
                                              'stages', 'helper_inputs_sha256')} | {'window': window})


def defer_provider(output, record):
    if record.get('offline_only', False) is not False:
        raise ValueError('OFFLINE_FOLLOW_FORBIDS_PROVIDER')
    when = record['provider_session'] + ' 10:05:00'
    scheduled = datetime.fromisoformat(when).replace(tzinfo=NY)
    path = Path(record['release_evidence']) / 'gate.json'
    deadline = time.monotonic() + gate.CONTROLLER_SECONDS + 30
    while gate.read(path)['status'] in ACTIVE:
        if time.monotonic() >= deadline:
            raise TimeoutError('RELEASE_OBSERVATION_DEADLINE')
        time.sleep(10)
    if gate.read(path)['status'] != 'BLOCKED' or datetime.now(NY) >= scheduled:
        return
    record['offline_binding'] = offline_binding(record)
    unit = record['unit'].replace('release-gate-', 'provider-')
    record.update(provider_unit=unit, provider_at=scheduled.isoformat())
    confirmed = launch_service(output, unit.removesuffix('.service'), 'provider', 300,
                               '--on-calendar=' + when + ' America/New_York', '--timer-property=AccuracySec=1s')
    record['status'] = 'PROVIDER_SCHEDULED' if confirmed else 'PROVIDER_SCHEDULE_UNCONFIRMED'


def provider(output):
    """Consume the reservation before handoff. A lost response never permits another launch."""
    if ROOT != output / 'source':
        raise ValueError('RETAINED_FOLLOW_SOURCE_REQUIRED')
    path = output / 'follow.json'
    with (output / 'controller.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        record = gate.read(path)
        now = datetime.now(NY)
        if (record['version'] != VERSION or record.get('offline_only', False) is not False
                or record['status'] not in SCHEDULED
                or record['provider_session'] != now.date().isoformat()
                or now < datetime.fromisoformat(record['provider_at'])):
            raise ValueError('PROVIDER_NO_REPLAY_OR_WRONG_SESSION')
        record.update(status='LAUNCH_UNCONFIRMED', offline_evidence=record['release_evidence'])
        host.save(path, record)
        previous = candidate.install_signal_handlers()
        try:
            if offline_binding(record) != record['offline_binding']:
                raise ValueError('OFFLINE_EVIDENCE_CHANGED')
            require_storage(output, 'provider', record.setdefault('storage_forecasts', []))
            host.save(path, record)
            launch = gate.start(Path(record['checkout']), record['provider_session'],
                                duration=Path(record['duration_evidence']), runtime_checkout=Path(record['runtime_checkout']),
                                image_id=record['image_id'], reuse=Path(record['offline_evidence']))
            record.update(release_evidence=launch['evidence_directory'], release_check_command=launch['check_command'],
                          status='RELEASE_GATE_STARTED' if launch['status'] == 'STARTED' else 'LAUNCH_UNCONFIRMED')
        except BaseException as exc:
            record.update(candidate.controller_failure(exc, allow_reason=True))
        finally:
            candidate.restore_signal_handlers(previous)
            record['updated_at'] = datetime.now(UTC).isoformat()
            host.save(path, record)
        return record


def verified_reader(progress):
    """Independent check of the separate process after the stopped proof was sealed."""
    reader = progress.get('reader_process') if isinstance(progress, dict) else None
    if (not isinstance(reader, dict)
            or any(type(reader.get(k)) is not int or reader[k] <= 0 for k in ('pid', 'owner_pid', 'pairs'))
            or reader['pid'] == reader['owner_pid'] or reader.get('reaped') is not True
            or any(type(progress.get(k)) is not int or progress[k] != reader['pairs']
                   for k in ('dashboard_reads', 'report_reads'))
            or any(type(reader.get(k)) not in (float, int) or not 0 < reader[k] <= limit
                   for k, limit in (('startup_seconds', 10), ('max_pair_seconds', 15)))
            or any(progress.get(k) is not None for k in ('dashboard_failure', 'reader_failure', 'observer_failure'))):
        raise ValueError('SEPARATE_READER_PROOF_REQUIRED')
    return {k: reader[k] for k in ('pid', 'owner_pid', 'pairs', 'reaped', 'startup_seconds', 'max_pair_seconds')}


def worker(output, *, offline_only=False):
    if ROOT != output / 'source':
        raise ValueError('RETAINED_FOLLOW_SOURCE_REQUIRED')
    with (output / 'controller.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        path = output / 'follow.json'
        record = gate.read(path)
        # Bind the saved scope to the service action. A missing or changed
        # field must never turn an offline service into a release handoff.
        if (record['version'] != VERSION or record['status'] != 'CREATED' or record['stages']
                or record.get('offline_only', False) is not offline_only
                or (offline_only and record.get('provider_session') is not None)
                or record['active_stage'] is not None or record['live_enabled'] is not False):
            raise ValueError('FOLLOW_NO_REPLAY')
        duration_successor = output.name.endswith('-r3') or 'prior_duration_sha256' in record
        if not duration_successor:
            check_successor(output, record, offline_only)
        checkout, runtime = Path(record['checkout']), Path(record['runtime_checkout'])
        pinned = {'runtime_checkout': runtime, 'image_id': record['image_id']}

        def persist():
            record['updated_at'] = datetime.now(UTC).isoformat()
            host.save(path, record)

        def begin(stage):
            record.update(status='RUNNING', active_stage=stage)
            persist()
            if (candidate.source_identity(ROOT) != record['helper_release']
                    or candidate.source_identity(runtime) != record['release']):
                raise ValueError('FOLLOW_SOURCE_CHANGED')
            if offline_only:
                plan = record.get('upgrade_window')
                if not isinstance(plan, dict) or type(plan.get('delay_seconds')) is not int:
                    raise ValueError('UPGRADE_PLAN_REQUIRED')
                record.setdefault('upgrade_rechecks', {})[stage] = upgrade_window(plan=plan)
            if stage != 'candidate':
                require_storage(output, stage, record.setdefault('storage_forecasts', []))
                persist()

        owned = None
        previous = candidate.install_signal_handlers()
        try:
            # Retain a reason if the old evidence changes during a scheduled wait.
            if duration_successor:
                check_successor(output, record, offline_only)
            begin('candidate')
            await_candidate(record)
            record['stages'].append({'stage': 'candidate', 'status': PASS})
            for stage, profile, expected in (('reporting', 'entry', 'ENTRY_GATE_PASSED'),
                                             ('duration', 'duration', 'PASSED')):
                if duration_successor and stage == 'duration':
                    check_successor(output, record, offline_only)
                begin(stage)
                prerequisites = {} if profile == 'entry' else {
                    'candidate_evidence': Path(record['candidate_evidence']),
                    'reporting_evidence': Path(record['reporting_evidence'])}
                launch = host.start(checkout, profile=profile, resource_profile=host.resources.PAPER,
                                    use_harness=True, activity_profile=host.ACTIVITY_PROFILE, **pinned, **prerequisites)
                folder = Path(launch['evidence_directory']).resolve(strict=True)
                owned = folder
                record[stage + '_evidence'] = str(folder)
                persist()
                if launch['status'] not in (*candidate.RUNNING, 'STARTED'):
                    raise ValueError('SOAK_LAUNCH_FAILED')
                verified = candidate.wait_soak(folder, profile=profile)
                if verified['status'] != expected:
                    raise ValueError('SOAK_PROOF_REQUIRED')
                owned = None
                # Every activity run uses the separate reader, including the first
                # run on a new image. Only predecessor checks depend on retry history.
                progress = json.loads(host.harness_module().read(folder / 'data/run/progress.json'))
                item = {'stage': stage, 'status': expected,
                        'execution': (verified.get('progress') or {}).get('execution'),
                        'reader_process': verified_reader(progress)}
                record['stages'].append(item)
            if offline_only:
                record.update(status=OFFLINE_PASS, active_stage=None)
                return record  # The finally block persists before the controller exits.
            begin('release')
            target = record.get('provider_session') or datetime.now(NY).date().isoformat()
            launch = gate.start(checkout, target, duration=Path(record['duration_evidence']), **pinned)
            record.update(release_evidence=launch['evidence_directory'], release_check_command=launch['check_command'],
                          status='RELEASE_GATE_STARTED' if launch['status'] == 'STARTED' else 'LAUNCH_UNCONFIRMED')
            if record.get('provider_session') and launch['status'] == 'STARTED':
                record['status'] = 'RUNNING'
                persist()
                defer_provider(output, record)
                if record['status'] == 'RUNNING':
                    record['status'] = 'RELEASE_GATE_STARTED'
        except BaseException as exc:
            record.update(candidate.controller_failure(exc, allow_reason=True))
            persist()
            if owned is not None:
                # Only the isolated soak created in this invocation is ours.
                try:
                    candidate.stop_owned(owned, record['image_id'])
                except BaseException as cleanup:
                    record['cleanup_error_class'] = type(cleanup).__name__
        finally:
            candidate.restore_signal_handlers(previous)
            persist()
        return record


def offline_snapshot(record):
    """Bracket the existing stopped-proof verifier with small, stable measurements."""
    snapshot = {}
    # Use the harness reader's existing size, file type and no-symlink checks.
    read = host.harness_module().read
    for stage in ('reporting', 'duration'):
        folder = Path(record[stage + '_evidence'])
        if (folder.parent != host.EVIDENCE or folder.resolve(strict=True) != folder
                or not re.fullmatch(r'trade-bot-offline-soak-[0-9a-f]{12}-[a-z0-9_]{8}', folder.name)
                or not folder.name.startswith('trade-bot-offline-soak-' + record['release'][:12] + '-')):
            raise ValueError('CANONICAL_SOAK_REQUIRED')
        receipt = json.loads(read(folder / 'host.json'))
        if any(receipt[k] != record[k] for k in ('helper_release', 'checkout')):
            raise ValueError('FOLLOW_HELPER_CHANGED')
        run = folder / 'data/run'
        progress = json.loads(read(run / 'progress.json'))
        summary = json.loads(read(run / 'summary.json'))
        snapshot[stage] = (receipt, progress, summary)
    return snapshot


def verified_offline(output, record):
    check_successor(output, record, record.get('offline_only') is True)
    match = re.fullmatch(r'trade-bot-follow-([a-z0-9_]{8})(?:-r[23])?', output.name)
    if (not match or output.parent != host.EVIDENCE or output.resolve(strict=True) != output
            or record['unit'] != 'trade-bot-release-gate-' + output.name.removeprefix('trade-bot-follow-') + '.service'
            or record['candidate_evidence'] != str(host.EVIDENCE / ('trade-bot-candidate-' + match[1]))):
        raise ValueError('MATCHING_FOLLOW_REQUIRED')
    expected = [('candidate', PASS), ('reporting', 'ENTRY_GATE_PASSED'), ('duration', 'PASSED')]
    if (record['version'] != VERSION or record.get('offline_only') is not True
            or record['provider_session'] is not None or record['active_stage'] is not None
            or 'provider_unit' in record or 'release_evidence' in record
            or any(record.get(k) != v for k, v in gate.BOUNDARIES.items())
            or [(s['stage'], s['status']) for s in record['stages']] != expected
            or candidate.source_identity(ROOT) != record['helper_release']
            or read_candidate(record)['status'] != PASS):
        raise ValueError('OFFLINE_FOLLOW_REQUIRED')
    snapshot = offline_snapshot(record)
    proof = gate.duration_evidence(Path(record['duration_evidence']), Path(record['runtime_checkout']),
                                   record['image_id'], allow_qualification=False)
    gate.matching(record, proof['artifact'])
    if (any(proof[k] != record[k] for k in ('candidate_evidence', 'reporting_evidence', 'duration_evidence'))
            or snapshot != offline_snapshot(record) or gate.read(output / 'follow.json') != record):
        raise ValueError('OFFLINE_EVIDENCE_CHANGED')
    measured = {k: proof[k] for k in ('duration_receipt_sha256', 'duration_qualification_sha256')}
    for item in record['stages'][1:]:
        _, progress, summary = snapshot[item['stage']]
        if item['execution'] != progress['execution']:
            raise ValueError('FOLLOW_EXECUTION_CHANGED')
        measured[item['stage']] = {k: progress.get(k) for k in (
            'elapsed_seconds', 'first_current_report_seconds', 'report_reads', 'dashboard_reads',
            'native_snapshot_calls', 'native_snapshot_failures', 'final_accounting')} | {
                'peak_bytes': summary['cgroup_memory']['peak_bytes']}
        reader = verified_reader(progress)
        if host.digest(reader) != host.digest(item.get('reader_process')):
            raise ValueError('FOLLOW_READER_CHANGED')
        measured[item['stage']]['reader_process'] = reader
    activity = snapshot['reporting'][1].get('activity_evidence') or {}
    measured['reporting']['running_report'] = activity.get('running_report')
    return measured


def status(output):
    path = output / 'follow.json'
    record = gate.read(path)
    if record['version'] != VERSION or ROOT != output / 'source':
        raise ValueError('RETAINED_FOLLOW_SOURCE_REQUIRED')
    if record['status'] == 'CREATED' and (record.get('upgrade_window') or {}).get('delay_seconds'):
        timer = record['unit'].removesuffix('.service') + '.timer'
        if host.command(['systemctl', 'show', '--property=SubState', '--value', timer]) == 'waiting':
            record = gate.read(path)
            if record['status'] == 'CREATED':
                return dict(record, status='OFFLINE_SCHEDULED')
    if record['status'] in ACTIVE and not active(record['unit']):
        record = gate.read(path)
        if record['status'] in ACTIVE:
            record.update(status='INTERRUPTED', reason='FOLLOW_CONTROLLER_INACTIVE')
    waiting = record['status'] in SCHEDULED
    if waiting:
        unit = record['provider_unit']
        if not active(unit.removesuffix('.service') + '.timer') and not active(unit):
            record = gate.read(path)
            if record['status'] in SCHEDULED:
                record.update(status='INTERRUPTED', reason='PROVIDER_TIMER_INACTIVE')
            else:
                waiting = False
    if record['status'] == OFFLINE_PASS:
        try:
            record['verified_offline'] = verified_offline(output, record)
        except (AttributeError, KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError) as exc:
            record.pop('verified_offline', None)
            record.update(status='INCOMPLETE', reason='OFFLINE_EVIDENCE_UNVERIFIED', error_class=type(exc).__name__)
        return record
    record.pop('verified_offline', None)
    stage = record['active_stage']
    folder = record.get(str(stage) + '_evidence')
    if folder:
        try:
            if stage == 'candidate':
                child = read_candidate(record)
            elif stage == 'release':
                child = gate.status(Path(folder))
                if record['status'] == 'RELEASE_GATE_STARTED':
                    record.update(status=child['status'], active_stage=child.get('active_stage'))
            else:
                child = host.status(Path(folder))
                progress_file = Path(folder) / 'data/run/progress.json'
                if child['status'] == 'FAILED' and isinstance(child.get('progress'), dict) and progress_file.is_file():
                    raw = json.loads(host.harness_module().read(progress_file))
                    for key in ('reader_failure', 'observer_failure'):
                        if key in raw:
                            child['progress'][key] = host.failure_detail(raw[key])
            label = 'offline_release' if waiting else 'current'
            record[label] = {k: child[k] for k in (
                'status', 'active_stage', 'stages', 'reason', 'error_class', 'target_session',
                'provider_receipt_freshness', 'paused_installation_current', 'provider_evidence',
                'planned_seconds', 'progress', 'activity_input_check') if k in child}
        except (KeyError, TypeError, ValueError, OSError, subprocess.SubprocessError) as exc:
            record['current'] = {'status': 'UNAVAILABLE', 'error_class': type(exc).__name__}
    return record


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    launch = sub.add_parser('start', allow_abbrev=False)
    launch.add_argument('--checkout', type=Path, required=True)
    launch.add_argument('--candidate-evidence', type=Path, required=True)
    launch.add_argument('--image-id', required=True)
    prior = launch.add_mutually_exclusive_group()
    prior.add_argument('--after-reporting-failure', action='store_true',
                       help='Reserve the corrected offline probe once after the stopped v1 three-fill failure.')
    prior.add_argument('--after-duration-failure', action='store_true',
                       help='Reserve fresh offline reporting and duration after the diagnosed R2 dashboard failure.')
    scope = launch.add_mutually_exclusive_group(required=True)
    scope.add_argument('--release-today', action='store_true',
                       help='Continue through release checks for the NY date reached after duration')
    scope.add_argument('--provider-session', help='One NY session, with a 10:05 ET handoff if the window is pending')
    scope.add_argument('--offline-only', action='store_true',
                       help='Reporting and duration only. Defer once if the APT upgrade timer overlaps.')
    for action in ('worker', 'offline-worker', 'provider', 'status'):
        sub.add_parser(action).add_argument('--evidence', type=Path, required=True)
    args = parser.parse_args()
    if args.operation == 'start':
        result = start(args.checkout, args.candidate_evidence, args.image_id, args.provider_session,
                       offline_only=args.offline_only, after_reporting_failure=args.after_reporting_failure,
                       after_duration_failure=args.after_duration_failure)
    elif args.operation == 'offline-worker':
        result = worker(args.evidence.resolve(strict=True), offline_only=True)
    else:
        result = {'worker': worker, 'provider': provider, 'status': status}[args.operation](args.evidence.resolve(strict=True))
    print(json.dumps(result, indent=2))
    if args.operation != 'status' and result['status'] not in ('STARTED', 'ALREADY_QUEUED', 'RELEASE_GATE_STARTED',
                                                               'PROVIDER_SCHEDULED', 'OFFLINE_SCHEDULED', OFFLINE_PASS):
        raise SystemExit(1)
