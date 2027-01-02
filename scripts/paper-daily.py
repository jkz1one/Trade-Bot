#!/usr/bin/env python3
"""Install or control the persistent, bounded daily PAPER schedule."""
import argparse
import fcntl
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import stat
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
HOME = Path('/var/lib/trade-bot-paper-daily')
UNIT_HOME = Path('/etc/systemd/system')
UNIT = 'trade-bot-paper-daily'
MARKER = '# Managed by Trade-Bot paper-daily-v1\n'
NY = ZoneInfo('America/New_York')
STOPPABLE = {'running', 'paused', 'restarting'}


def module(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / filename)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


starter = module('paper_daily_starter', 'paper-session-start.py')
host = module('paper_daily_host', 'connected-session-host.py')
desk_health = module('paper_desk_health', '../app/mixed/paper_health.py')


def private(path, directory=False):
    host.private(path, directory)


def save(path, value):
    """Atomic replacement; durable markers precede any external mutation."""
    if path.exists() or path.is_symlink():
        private(path)
    fd, temp = tempfile.mkstemp(prefix='.daily-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(value, stream, sort_keys=True)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
        directory = os.open(path.parent, os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def read(path, default=None):
    if not path.exists() and not path.is_symlink():
        return default
    private(path)
    if path.stat().st_size > 4 * 1024 * 1024:
        raise ValueError('DAILY_STATE_TOO_LARGE')
    return json.loads(path.read_text())


def publish_status(state):
    # The daily timer runs outside the worker. A dead worker or failed account
    # publication must still leave a visible, dated operating status.
    path = host.EXPORTS / 'connected-price-options-v1'
    temp = None
    try:
        private(host.EXPORTS, True)
        info = path.lstat()
        if (path.resolve() != path or not stat.S_ISDIR(info.st_mode) or info.st_uid != 0
                or stat.S_IMODE(info.st_mode) != 0o711):
            raise ValueError('INVALID_STATUS_DIRECTORY')
        binding = read(path / 'binding.json')
        if (binding['population_id'] != 'connected-simulation-1000-v1'
                or binding['destination'] != '/exports/' + path.name or binding['publisher_uid'] != 0):
            raise ValueError('INVALID_STATUS_BINDING')
        report = None
        for _, day in sorted(state.get('days', {}).items(), reverse=True):
            run_id = day.get('run_id', '')
            if day.get('launch_attempted') and re.fullmatch(r'daily-[0-9]{8}', run_id):
                report = read(HOME / (run_id + '-report.json'))
                if report and report.get('run_id') != run_id:
                    raise ValueError('INVALID_STATUS_REPORT')
                break
        status_record = desk_health.evidence(state, report, observed_at=stamp().isoformat(),
                                             binding_hash=host.h.digest(binding))
        fd, temp = tempfile.mkstemp(prefix='.paper-status-', dir=path)
        with os.fdopen(fd, 'w') as stream:
            json.dump(status_record, stream, allow_nan=False)
            stream.flush()
            os.fchmod(stream.fileno(), 0o444)
            os.fsync(stream.fileno())
        os.replace(temp, path / 'paper-status.json')
    except (OSError, ValueError, KeyError, TypeError):
        print('PAPER dashboard status publication unavailable', file=sys.stderr)
    finally:
        if temp is not None:
            Path(temp).unlink(missing_ok=True)


def stamp():
    return datetime.now(timezone.utc)


def parsed(value):
    return datetime.fromisoformat(value)


def status(state, name, reasons=()):
    state.update(status=name, reasons=list(reasons), live_enabled=False, trading_ready=False)
    return state


def step_failure(exc):
    """Retain the same bounded diagnostics exposed by the host, never stderr."""
    if not isinstance(exc, starter.StepFailed) or not isinstance(exc.report, dict):
        return None
    report = exc.report
    detail = {'step': exc.step if isinstance(exc.step, str) and re.fullmatch('[a-z-]{1,40}', exc.step) else 'unknown'}
    path = report.get('evidence_directory')
    if isinstance(path, str) and re.fullmatch(r'/root/trade-bot-options-proof-[A-Za-z0-9_-]{1,80}', path):
        detail['evidence_directory'] = path
    code = report.get('exit_code')
    if type(code) is int and -128 <= code <= 255:
        detail['exit_code'] = code
    # Reuse the public capture sanitizer, including bounded changed paths.
    failure = report.get('failure')
    if isinstance(failure, dict):
        classes = failure.get('error_classes')
        classes = classes[:16] if isinstance(classes, list) else []
        capture = {'status': 'FAILED', 'reason': failure.get('reason'), 'failure': {
            'stage': failure.get('stage'),
            'causes': [{'error_class': kind} for kind in classes]},
            **{k: failure.get(k) for k in ('schema_sha256', 'schema_contract_sha256', 'completed_reads', 'schema_changes')}}
        safe = host.capture_failure(json.dumps(capture))
        if safe:
            statuses = failure.get('http_statuses')
            safe['http_statuses'] = [n for n in statuses[:16] if type(n) is int and 100 <= n <= 599] if isinstance(statuses, list) else []
            detail['failure'] = safe
        elif failure.get('error_class'):
            detail['failure'] = host.HostCommandFailure('diagnostic', '', 0, failure).failure
    module = report.get('module')
    if isinstance(module, str) and re.fullmatch(r'app(?:\.[a-z_][a-z_0-9]*){1,8}', module):
        detail['module'] = module
    reason = report.get('reason')
    if isinstance(reason, str) and re.fullmatch('[A-Z_]{1,100}', reason):
        detail['reason'] = reason
    return detail


def activation_pending(home):
    marker = home / 'activation.json'
    return marker.exists() or marker.is_symlink()


REQUIRED_FAMILY_BLOCKERS = {'SWING_OBSERVED_HISTORY_NOT_ENROLLED', 'SCOPE_CONNECTED_INDEX_REFERENCE_UNAVAILABLE'}


def require_degen_catalog(settings, policy, target):
    """The pinned native Swing binder needs a complete positive-DTE batch, even for stocks."""
    swing = settings['swing_policy']
    contracts = [item['contract'] for item in policy['candidates']]
    if (settings['limits']['mode'] != 'PAPER' or sorted(settings['setup']['symbols']) != ['QQQ', 'SPY']
            or settings['stock_policy']['family_priority'] != ['DEGEN', 'SWING', 'SCOPE']
            or swing['minimum_dte'] != 7 or swing['family_batch'] != 'complete-family-batch-v1'
            or sorted(i['symbol'] for i in policy['stocks']) != ['QQQ', 'SPY']
            or policy.get('observed_simulation') != 'robinhood-observed-v1'
            or any(policy.get(k) for k in ('scope_binding', 'swing_observed_simulation',
                                           'carry_intents', 'company_earnings'))
            or not 1 <= len(contracts) <= 6
            or {c['underlying'] for c in contracts} != {'SPY', 'QQQ'}
            or any(c['expiration'] != target for c in contracts)):
        raise ValueError('DAILY_DEGEN_CATALOG_REQUIRED')


def degen_binding(info, image, receipt):
    if (receipt.get('version') != 'paper-session-preparation-v1' or receipt.get('live_enabled') is not False
            or receipt.get('target_session') != info['target_session']
            or not all(re.fullmatch('[0-9a-f]{64}', receipt[k]) for k in ('session_review_sha256', 'policy_sha256'))):
        raise ValueError('DAILY_DEGEN_RECEIPT_REQUIRED')
    return {'receipt': dict(receipt), 'image_id': image,
            'owner_configuration_sha256': info['owner_state']['owner_configuration_sha256']}


class Backend:
    def __init__(self, config, home=HOME):
        self.config, self.home = config, home

    def enabled(self):
        return not (self.home / 'paused.json').exists() and not activation_pending(self.home)

    def verify_helper(self):
        if (host.h.command(['git', 'rev-parse', 'HEAD']).stdout.strip()
                != self.config.get('helper_release', self.config['release'])
                or host.h.command(['git', 'status', '--porcelain']).stdout):
            raise ValueError('SCHEDULE_RELEASE_CHANGED_REINSTALL_REQUIRED')
        if 'helper_release' in self.config:
            checker = module('paper_daily_image_check', 'paper-image-check.py')
            if checker.helper_binding(ROOT, self.config['helper_release']) != self.config.get('helper_binding'):
                raise ValueError('SCHEDULE_HELPER_BINDING_CHANGED_REINSTALL_REQUIRED')

    def verify(self):
        self.verify_helper()
        if 'helper_release' in self.config:
            item, = json.loads(host.h.docker('image', 'inspect', self.config['image_id']).stdout)
            host.h.artifact.check(item, self.config['release'], expected=self.config['image_id'], qualification=True)
        elif host.image(self.config['release']) != self.config['image_id']:
            raise ValueError('SCHEDULE_IMAGE_CHANGED_REINSTALL_REQUIRED')

    def environment(self):
        env = os.environ.copy()
        # Parent shell pins must never override a retained scheduler binding.
        for key in (host.h.artifact.PIN_ENV, host.h.artifact.RUNTIME_ENV):
            env.pop(key, None)
        if 'helper_release' in self.config:
            env[host.h.artifact.PIN_ENV] = self.config['image_id']
            env[host.h.artifact.RUNTIME_ENV] = self.config['release']
        return env

    def invoke(self, args):
        if args[0] not in {'daily-info', 'status', 'stop'} and not self.enabled():
            raise ValueError('DAILY_PAUSED')
        if 'helper_release' not in self.config:
            return starter.invoke_host(ROOT, args)
        self.verify_helper()
        return starter.invoke_host(ROOT, args, runner=lambda command, **kwargs:
                                   subprocess.run(command, **kwargs, env=self.environment()))

    def info(self):
        return self.invoke(['daily-info'])

    def active(self):
        return host.h.docker('ps', '--filter', 'label=' + host.LABEL,
                             '--format', '{{.Names}}').stdout.splitlines()

    def container(self, run_id, *, image_id=None):
        item = host.h.container('trade-bot-connected-' + run_id, missing=True)
        if item is None:
            # A failed inspect can also mean Docker is unavailable. Only a
            # successful exact-name listing can establish absence after dispatch.
            name = 'trade-bot-connected-' + run_id
            found = host.h.docker('container', 'ls', '--all', '--filter', 'name=^/' + name + '$',
                                  '--format', '{{.Names}}').stdout.strip()
            if found:
                raise ValueError('DAILY_CONTAINER_INSPECTION_UNAVAILABLE')
        if item and (not (item['Config'].get('Labels') or {}).get(host.LABEL)
                     or item['Image'] != (image_id or self.config['image_id'])):
            raise ValueError('DAILY_CONTAINER_IDENTITY_CHANGED')
        return item

    def stop(self, run_id, identity, *, image_id=None):
        # A dirty/changed checkout must not prevent the persistent stop control.
        # Inspection still binds the label, pinned image, name and exact ID.
        item = self.container(run_id, image_id=image_id)
        if item is None or item['Id'] != identity:
            raise ValueError('DAILY_CONTAINER_IDENTITY_CHANGED')
        host.h.docker('stop', '--time', '45', identity, timeout=55)
        return {'status': 'SESSION_STOPPED', 'container_id': identity}

    def report(self, run_id, *, expected_container, expected_image):
        if 'helper_release' in self.config:
            self.verify_helper()
        output = subprocess.run(['python3', str(ROOT / 'scripts/paper-session-report.py'),
                                 '--run-id', run_id, '--expected-container', expected_container,
                                 '--expected-image', expected_image], capture_output=True, text=True,
                                timeout=40, check=True, cwd=ROOT)
        if len(output.stdout) > 1024 * 1024:
            raise ValueError('DAILY_REPORT_TOO_LARGE')
        result = json.loads(output.stdout)
        if (result.get('run_id') != run_id or result.get('container_id') != expected_container
                or result.get('image_id') != expected_image
                or result.get('status') not in ('CURRENT_SESSION_REPORT', 'SAVED_SESSION_REPORT')
                or result.get('live_enabled') is not False):
            raise ValueError('DAILY_REPORT_IDENTITY_OR_EVIDENCE_CHANGED')
        save(self.home / (run_id + '-report.json'), result)
        return result

    def prepare(self, day, info, persist):
        target = info['target_session']

        def invoke(args):
            if args[0] != 'review-session':
                return self.invoke(args)
            path = Path(args[args.index('--next-policy') + 1])
            policy = read(path)
            require_degen_catalog(read(host.STATE / 'owner/runtime.json'), policy, target)
            review = self.invoke(args)
            binding = review['binding']
            if (review['status'] != 'ROLLOVER_REVIEWED_WITH_ENTRY_BLOCKERS'
                    or review['live_enabled'] is not False or review['degen_option_configuration_ready'] is not True
                    or not REQUIRED_FAMILY_BLOCKERS.issubset(review['entry_blockers'])
                    or binding['target_session'] != target or binding['owner_state'] != info['owner_state']
                    or read(path) != policy):
                raise ValueError('DAILY_DEGEN_REVIEW_REQUIRED')
            # The native apply rechecks this exact review. Persist its expected receipt
            # before dispatch so a lost enrollment reply needs no second enrollment.
            receipt = {'version': 'paper-session-preparation-v1', 'target_session': target,
                       'policy_sha256': binding['proposed_sha256'], 'session_review_sha256': review['review_sha256'],
                       'live_enabled': False}
            day['degen_review'] = degen_binding(info, self.config['image_id'], receipt)
            persist()
            return review

        return starter.launch(day['degen_capture'], target,
                              day['run_id'] + '-prep-' + str(day['failures']), 600,
                              invoke=invoke, session_root=host.PROFILE_HOME / 'sessions',
                              today=target, prepare_only=True)

    def launch(self, day, info, now, before_run):
        if (not info.get('receipt') or day['receipt'] != info['receipt']
                or day.get('degen_review') != degen_binding(info, self.config['image_id'], day['receipt'])):
            raise ValueError('DAILY_DEGEN_RECEIPT_REQUIRED')
        seconds = int((parsed(info['close_at']) - now).total_seconds()) - 120
        # Review and launch must fit inside the cushion. No late session extension.
        def invoke(args):
            if args[0] == 'run':
                if stamp().timestamp() + seconds > parsed(info['close_at']).timestamp():
                    raise ValueError('DAILY_LAUNCH_WINDOW_EXPIRED')
                if not self.enabled():
                    raise ValueError('DAILY_PAUSED')
                before_run()
            report = self.invoke(args)
            if args[0] == 'review-run':
                owner = report.get('binding', {}).get('owner_state')
                if (owner != info['owner_state'] or not isinstance(owner, dict)
                        or not ((owner.get('runtime_status'), owner.get('halt_reason')) == ('STOPPED', 'OPTION_RUNTIME_STOPPED')
                                or (info.get('timeout_review') == owner and timeout_owner(info)))
                        or report.get('image_id') != self.config['image_id']
                        or not REQUIRED_FAMILY_BLOCKERS.issubset(report.get('entry_blockers', ()))):
                    raise ValueError('DAILY_REVIEW_BINDING_CHANGED')
            return report
        return starter.run_prepared(day['receipt'], day['run_id'], seconds,
                                    invoke=invoke, today=info['target_session'],
                                    max_feed_recoveries=self.config['max_feed_recoveries'])


def timeout_owner(info):
    owner = info.get('owner_state', {})
    return (info.get('failed_snapshot_read') is True and owner.get('runtime_status') == 'FAILED'
            and owner.get('halt_reason') == 'OPTION_RUNTIME_FAILED' and owner.get('entry_halted') is True
            and set(info['start_blockers']) == {'OWNER_NOT_NORMALLY_STOPPED', 'OWNER_HALT_REQUIRES_REVIEW'})


def review_timeout(state, backend, info, run_id):
    day = next((day for day in state.get('days', {}).values() if day.get('run_id') == run_id), {})
    if (not re.fullmatch(r'daily-[0-9]{8}', run_id) or not timeout_owner(info)
            or state.get('attention') != 'SESSION_STOPPED_REVIEW_REQUIRED' or not day.get('done')
            or not day.get('launch_attempted') or not day.get('container_id') or not day.get('image_id')):
        raise ValueError('SAVED_DAILY_READ_TIMEOUT_REQUIRED')
    item = backend.container(run_id, image_id=day['image_id'])
    if (not item or item['Id'] != day['container_id'] or item['State']['Status'] != 'exited'
            or item['State'].get('ExitCode') != 2 or item['State'].get('OOMKilled') is not False):
        raise ValueError('SAVED_DAILY_READ_TIMEOUT_REQUIRED')
    report = backend.report(run_id, expected_container=item['Id'], expected_image=day['image_id'])
    exit_info = report.get('worker_exit', {})
    failures = exit_info.get('failures', [])
    if (report.get('run_id') != run_id or report.get('status') != 'SAVED_SESSION_REPORT'
            or report.get('live_enabled') is not False or exit_info.get('exit_code') != 2
            or len(failures) != 1 or failures[0].get('component') != 'RUNTIME'
            or failures[0].get('error_class') != 'FixtureProcessTimeout'
            or not parsed(report['window_start']) <= parsed(info['last_runtime_started_at']) <= parsed(report['window_end'])):
        raise ValueError('SAVED_DAILY_READ_TIMEOUT_REQUIRED')
    return dict(info['owner_state'])


def tick(state, backend, persist, now):
    """One bounded step. Never replay a launch after uncertain delivery or failure."""
    state.setdefault('days', {})
    # Always reconcile a persisted launch before selecting a new calendar date.
    for target, day in sorted(state['days'].items(), reverse=True):
        if not day.get('launch_attempted') or day.get('done'):
            continue
        item = backend.container(day['run_id'], image_id=day.get('image_id'))
        if item is None:
            day['awaiting_container'] = True
            state['attention'] = 'LAUNCH_OUTCOME_UNKNOWN_NO_AUTOMATIC_RETRY'
            return status(state, 'FAILED', [state['attention']])
        if day.get('container_id') and item['Id'] != day['container_id']:
            raise ValueError('DAILY_CONTAINER_IDENTITY_CHANGED')
        if day.pop('awaiting_container', False) and state.get('attention') == 'LAUNCH_OUTCOME_UNKNOWN_NO_AUTOMATIC_RETRY':
            state.pop('attention')
        if not day.get('container_id'):
            day['container_id'] = item['Id']
            persist(state)
        worker_state = item['State']['Status']
        if worker_state in STOPPABLE and (not backend.enabled() or now >= parsed(day['close_at'])):
            backend.stop(day['run_id'], item['Id'], image_id=day.get('image_id'))
            return status(state, 'STOPPING', ['PAUSE_REQUESTED' if not backend.enabled() else 'SESSION_CLOSED'])
        if worker_state not in {'running', 'exited', 'dead'}:
            reason = {
                'created': 'WORKER_CREATED',
                'restarting': 'WORKER_RESTARTING',
                'paused': 'WORKER_PAUSED',
                'removing': 'WORKER_REMOVING',
            }.get(worker_state, 'WORKER_UNKNOWN')
            # A Docker transition can outlive this tick or the controller process.
            # Retain the exact worker and re-inspect before declaring a final result.
            operation = 'STARTING' if worker_state in {'created', 'restarting'} else 'FAILED'
            return status(state, operation, [reason])
        report = backend.report(day['run_id'], expected_container=item['Id'],
                                expected_image=day.get('image_id', backend.config['image_id']))
        day['operation'] = report['operation']
        day['fills'] = report.get('account_total_fills')
        if 'run_execution' in report:
            day['run_execution'] = report['run_execution']
        if worker_state in {'exited', 'dead'}:
            day['done'] = True
            if (worker_state == 'dead' or item['State'].get('ExitCode') != 0
                    or report['operation']['state'] == 'FAILED'
                    or 'BOUNDED_SESSION_ENDED' not in report['operation'].get('reasons', [])):
                state['attention'] = 'SESSION_STOPPED_REVIEW_REQUIRED'
            if not backend.enabled():
                return status(state, 'PAUSED', [state.get('attention', 'MANUAL_PAUSE')])
            if state.get('attention'):
                return status(state, 'FAILED', [state['attention']])
            return status(state, 'STOPPED', report['operation'].get('reasons', []))
        return status(state, report['operation']['state'], report['operation'].get('reasons', []))
    if not backend.enabled():
        return status(state, 'PAUSED', ['MANUAL_PAUSE'])
    if state.get('attention'):
        return status(state, 'FAILED', [state['attention']])
    backend.verify()
    if backend.active():
        return status(state, 'STOPPED', ['EXISTING_MANUAL_WORKER'])
    if (state.get('status') == 'WAITING_NEXT_SESSION' and state.get('schedule')
            and now < parsed(state['schedule']['prepare_at'])):
        return state
    info = backend.info()
    target = info['target_session']
    state['schedule'] = {k: info[k] for k in ('target_session', 'prepare_at', 'start_at', 'close_at')}
    if now < parsed(info['prepare_at']):
        return status(state, 'WAITING_NEXT_SESSION')
    day = state['days'].setdefault(target, {'run_id': 'daily-' + target.replace('-', ''), 'failures': 0})
    if day.get('done'):
        return status(state, 'STOPPED', ['DAILY_SESSION_ALREADY_FINISHED'])
    if now >= parsed(info['close_at']) - timedelta(minutes=15):
        return status(state, 'STOPPED', ['TOO_LATE_TO_START'])
    previous = info.get('last_runtime_started_at')
    if previous and parsed(previous).astimezone(NY).date().isoformat() == target:
        day['done'] = True
        return status(state, 'STOPPED', ['SESSION_ALREADY_RUN_TODAY'])
    reviewed = state.get('timeout_review')
    if reviewed is not None and reviewed == info.get('owner_state') and timeout_owner(info):
        info = dict(info, timeout_review=reviewed)
    elif info['start_blockers']:
        return status(state, 'MISSING_INPUTS', info['start_blockers'])
    # Require native enrollment and the matching durable daily review, including
    # recovery after a lost apply reply. A manual rollover grants no daily authority.
    if info['automatic_catalog_blockers']:
        return status(state, 'MISSING_INPUTS', info['automatic_catalog_blockers'])
    day['receipt'] = info.get('receipt')
    if not day.get('receipt'):
        if day['failures'] >= 3:
            return status(state, 'MISSING_INPUTS', ['PREPARATION_RETRY_LIMIT', day.get('last_error', '')])
        # Reserve before the action so crashes cannot reset the attempt allowance.
        day['failures'] += 1
        persist(state)
        if not day.get('degen_capture'):
            result = backend.invoke(['capture-session', '--target-session', target])
            day['degen_capture'] = result['evidence_directory']
        else:
            backend.prepare(day, info, lambda: persist(state))
        day['failures'] -= 1  # Successful stages do not consume the failure allowance.
        day.pop('last_failure', None)
        day.pop('last_error', None)
        return status(state, 'PREPARING')
    if day.get('degen_review') != degen_binding(info, backend.config['image_id'], day['receipt']):
        return status(state, 'MISSING_INPUTS', ['DAILY_DEGEN_RECEIPT_REQUIRED'])
    if now < parsed(info['start_at']):
        return status(state, 'READY', ['WAITING_FOR_SIX_COMPLETED_BARS'])
    if day.get('review_attempts', 0) >= 3:
        return status(state, 'MISSING_INPUTS', ['LAUNCH_REVIEW_RETRY_LIMIT'])
    day['review_attempts'] = day.get('review_attempts', 0) + 1
    persist(state)

    def before_run():
        state.pop('timeout_review', None)
        day.update(launch_attempted=True, close_at=info['close_at'], image_id=backend.config['image_id'])
        persist(state)

    result = backend.launch(day, info, now, before_run)
    day['container_id'] = result['container_id']
    return status(state, 'RUNNING', ['WAITING_FOR_FIRST_REPORT'])


def units(root):
    if not re.fullmatch(r'/[A-Za-z0-9_./-]+', str(root)):
        raise ValueError('SYSTEMD_CHECKOUT_PATH_UNSUPPORTED')
    service = (MARKER + '[Unit]\nDescription=Trade-Bot daily PAPER controller\n'
               'After=docker.service network-online.target\nWants=network-online.target\n'
               '[Service]\nType=oneshot\nUser=root\nUMask=0077\n'
               f'WorkingDirectory={root}\nExecStart=/usr/bin/python3 {root}/scripts/paper-daily.py tick\n'
               'TimeoutStartSec=900\n')
    timer = (MARKER + '[Unit]\nDescription=Trade-Bot daily PAPER schedule\n'
             '[Timer]\nOnCalendar=*-*-* *:*:00\nPersistent=true\nAccuracySec=5s\n'
             '[Install]\nWantedBy=timers.target\n')
    return {UNIT + '.service': service, UNIT + '.timer': timer}


def install(*, start_timer=True, runtime_release=None, image_id=None, image_evidence=None, release_evidence=None):
    # Reject foreign units before building or writing configuration.
    for name in units(ROOT):
        path = UNIT_HOME / name
        if path.is_symlink() or (path.exists() and not path.read_text().startswith(MARKER)):
            raise ValueError('EXISTING_UNMANAGED_SYSTEMD_UNIT')
    old = read(HOME / 'config.json')
    if host.h.command(['git', 'status', '--porcelain']).stdout:
        raise ValueError('CLEAN_RELEASE_CHECKOUT_REQUIRED')
    host.no_active_session()
    helper_release = host.h.command(['git', 'rev-parse', 'HEAD']).stdout.strip()
    split = any(value is not None for value in (runtime_release, image_id, image_evidence, release_evidence))
    if split:
        if (runtime_release is None or image_id is None or image_evidence is None or release_evidence is None
                or start_timer or not (HOME / 'paused.json').exists()):
            raise ValueError('PAUSED_IMAGE_BOUND_INSTALL_REQUIRED')
        checker = module('paper_daily_image_check', 'paper-image-check.py')
        gate = module('paper_daily_release_gate', 'paper-release-gate.py')
        release_proof = gate.verify(release_evidence, helper_root=ROOT, require_current_provider=True)
        if (release_proof['release'] != runtime_release or release_proof['image_id'] != image_id
                or release_proof['helper_release'] != helper_release
                or Path(release_proof['image_evidence']).resolve(strict=True) != Path(image_evidence).resolve(strict=True)):
            raise ValueError('INSTALL_RELEASE_EVIDENCE_CHANGED')
        evidence = checker.verify(image_evidence, ROOT)
        if (evidence['release'] != runtime_release or evidence['image_id'] != image_id
                or evidence['helper_release'] != helper_release):
            raise ValueError('INSTALL_IMAGE_HELPER_BINDING_CHANGED')
        release = runtime_release
    else:
        # This command is also used to repair existing managed units. That may
        # only reinstall the already bound image/helper; new releases use gates.
        if (not old or old.get('helper_release', old.get('release')) != helper_release
                or not old.get('release') or not old.get('image_id')):
            raise ValueError('PAPER_RELEASE_GATES_REQUIRED')
        try:
            Backend(old).verify()
        except (ValueError, RuntimeError):
            raise ValueError('PAPER_RELEASE_GATES_REQUIRED') from None
        release, image_id = old['release'], old['image_id']
    config = ({'version': 'paper-daily-v1', 'release': release, 'image_id': image_id, 'max_feed_recoveries': 2}
              if split else dict(old))
    if split:
        config.update(helper_release=helper_release, helper_binding=evidence['helper_binding'],
                      image_evidence=str(Path(image_evidence).resolve(strict=True)),
                      release_evidence=str(Path(release_evidence).resolve(strict=True)))
    info = Backend(config).info()
    if 'DAILY_PROFILE_MISMATCH' in info['start_blockers']:
        raise ValueError('DAILY_PROFILE_MISMATCH')
    save(HOME / 'config.json', config)
    for name, body in units(ROOT).items():
        path = UNIT_HOME / name
        fd, temporary = tempfile.mkstemp(prefix='.paper-unit-', dir=UNIT_HOME)
        with os.fdopen(fd, 'w') as stream:
            stream.write(body)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    subprocess.run(['systemctl', 'daemon-reload'], check=True, timeout=30)
    subprocess.run(['systemctl', 'enable', *(['--now'] if start_timer else []), UNIT + '.timer'], check=True, timeout=30)
    return {'status': 'DAILY_SCHEDULE_INSTALLED', 'paused': not Backend(config).enabled(),
            'schedule': {k: info[k] for k in ('target_session', 'prepare_at', 'start_at', 'close_at')},
            'release': release, 'image_id': image_id, 'updated': old is not None,
            **({'helper_release': config['helper_release']} if 'helper_release' in config else {}),
            'live_enabled': False, 'trading_ready': False}


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('operation', choices=('install', 'tick', 'status', 'pause', 'resume'))
    p.add_argument('--after-read-timeout', metavar='RUN_ID')
    p.add_argument('--keep-timer-stopped', action='store_true')
    p.add_argument('--runtime-release')
    p.add_argument('--image-id')
    p.add_argument('--image-evidence', type=Path)
    p.add_argument('--release-evidence', type=Path)
    args = p.parse_args(argv)
    if args.after_read_timeout and args.operation != 'resume':
        p.error('--after-read-timeout requires resume')
    if args.keep_timer_stopped and args.operation != 'install':
        p.error('--keep-timer-stopped requires install')
    if any(v is not None for v in (args.runtime_release, args.image_id, args.image_evidence, args.release_evidence)) and args.operation != 'install':
        p.error('image binding is only for install')
    if os.geteuid() != 0:
        raise ValueError('ROOT_HOST_OPERATOR_REQUIRED')
    os.chdir(ROOT)
    os.umask(0o077)
    HOME.mkdir(mode=0o700, exist_ok=True)
    private(HOME, True)
    if args.operation == 'status':
        config = read(HOME / 'config.json')
        return {'config': config, 'paused': (HOME / 'paused.json').exists() or activation_pending(HOME),
                'activation_pending': activation_pending(HOME),
                'operation': read(HOME / 'state.json', {'status': 'WAITING_FIRST_TICK' if config else 'NOT_INSTALLED'}),
                'observed_at': stamp().isoformat()}
    if args.operation == 'pause':
        save(HOME / 'paused.json', {'requested_at': stamp().isoformat()})
    lock_fd = os.open(HOME / 'controller.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(lock_fd, 'a') as lock:
        private(HOME / 'controller.lock')
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {'status': 'PAUSE_REQUESTED' if args.operation == 'pause' else 'CONTROLLER_BUSY'}
        if args.operation == 'install':
            result = install(start_timer=not args.keep_timer_stopped, runtime_release=args.runtime_release,
                             image_id=args.image_id, image_evidence=args.image_evidence,
                             release_evidence=args.release_evidence)
            publish_status(read(HOME / 'state.json') or {'status': 'WAITING_FIRST_TICK'})
            return result
        config = read(HOME / 'config.json')
        if not config:
            raise ValueError('SCHEDULE_NOT_INSTALLED')
        if args.operation == 'resume':
            # The release wrapper retains this marker across the install/migrate
            # lock handoff and every uncertain migration outcome. A flat owner
            # is not sufficient permission to clear that activation hold.
            if activation_pending(HOME):
                raise ValueError('RELEASE_ACTIVATION_REVIEW_REQUIRED')
            backend = Backend(config)
            backend.verify()
            info = backend.info()
            if backend.active() or (info['start_blockers'] and not args.after_read_timeout):
                raise ValueError('RESUME_REQUIRES_NORMALLY_STOPPED_FLAT_OWNER')
            state = read(HOME / 'state.json', {'version': 'paper-daily-state-v1'})
            if args.after_read_timeout:
                state['timeout_review'] = review_timeout(state, backend, info, args.after_read_timeout)
            else:
                state.pop('timeout_review', None)
            for day in state.get('days', {}).values():
                if day.get('awaiting_container') and not day.get('done'):
                    if backend.container(day['run_id'], image_id=day.get('image_id')) is not None:
                        raise ValueError('RESUME_REQUIRES_SAVED_WORKER_REPORT')
                    day.update(done=True, awaiting_container=False)
            state.pop('attention', None)
            save(HOME / 'state.json', status(state, 'STOPPED', ['EXPLICIT_SCHEDULE_RESUME']))
            (HOME / 'paused.json').unlink(missing_ok=True)
            publish_status(state)
            return {'status': 'SCHEDULE_RESUMED', 'automatic_failure_retry': False}
        state = read(HOME / 'state.json', {'version': 'paper-daily-state-v1'})
        persist = lambda value: save(HOME / 'state.json', value)
        backend = Backend(config)
        try:
            tick(state, backend, persist, stamp())
        except (ValueError, RuntimeError, OSError, KeyError, TypeError, subprocess.SubprocessError) as exc:
            reason = str(exc) if type(exc) is ValueError and re.fullmatch('[A-Z_]+', str(exc)) else type(exc).__name__
            day = state.get('days', {}).get(state.get('schedule', {}).get('target_session'))
            if day is not None and not day.get('done'):
                day['last_error'] = reason
                detail = step_failure(exc)
                if detail:
                    day['last_failure'] = dict(detail, at=stamp().isoformat())
            status(state, 'FAILED', [reason])
        finally:
            state['updated_at'] = stamp().isoformat()
            persist(state)
            publish_status(state)
            # A pause arriving during a capture/review/launch takes effect before
            # releasing the controller lock, using the exact inspected identity.
            if not backend.enabled():
                for day in state.get('days', {}).values():
                    if day.get('launch_attempted') and not day.get('done'):
                        item = backend.container(day['run_id'], image_id=day.get('image_id'))
                        if item and item['State']['Status'] in STOPPABLE:
                            if day.get('container_id') and item['Id'] != day['container_id']:
                                raise ValueError('DAILY_CONTAINER_IDENTITY_CHANGED')
                            backend.stop(day['run_id'], item['Id'], image_id=day.get('image_id'))
        return {k: state[k] for k in ('status', 'reasons', 'updated_at', 'schedule', 'live_enabled', 'trading_ready') if k in state}


if __name__ == '__main__':
    try:
        print(json.dumps(main(), sort_keys=True))
    except (ValueError, RuntimeError, OSError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print(json.dumps({'status': 'FAILED', 'reason': str(exc) if type(exc) is ValueError else type(exc).__name__,
                          'live_enabled': False}))
        raise SystemExit(2)
