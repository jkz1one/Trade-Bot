#!/usr/bin/env python3
"""One-time, stopped-only reconciliation of the retained December 31 PAPER session."""
import fcntl
import json
import os
import re
import runpy
import sqlite3
import stat
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

ROOT = Path('/opt/trade-bot-dashboard')
SESSION = '2026-12-31'
RUN = 'daily-20261231'
HELPER = '247bdcf5037f7ac2224dacfede45647091c433bf'
RUNTIME = '8c2890c9cf369b08de0655115f5cb25b10ba1ffd'
CLOSE = datetime.fromisoformat('2026-12-31T21:00:00+00:00')
NEXT_PREP = datetime.fromisoformat('2027-01-04T14:00:00+00:00')


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def source(revision, name):
    # Load the fetched repair without replacing any bound installed helper.
    text = subprocess.run(['git', 'show', revision + ':scripts/' + name],
                          cwd=ROOT, capture_output=True, check=True, timeout=5).stdout
    require(0 < len(text) <= 512 * 1024, 'RECOVERY_SOURCE_SIZE')
    path = ROOT / 'scripts' / name
    namespace = {'__name__': 'paper_close_' + name.replace('-', '_'), '__file__': str(path)}
    exec(compile(text, str(path), 'exec'), namespace)
    return SimpleNamespace(**namespace)


def reconcile(daily, backend, reporter, audit, state, now, receipt):
    require(CLOSE.timestamp() + 600 <= now.timestamp() < NEXT_PREP.timestamp(),
            'RECOVERY_WINDOW_CLOSED')
    require(not daily.activation_pending(daily.HOME), 'ACTIVATION_PENDING')
    require(not state.get('attention'), 'EXISTING_ATTENTION_REQUIRED')
    require(backend.config.get('helper_release') == HELPER
            and backend.config.get('release') == RUNTIME
            and backend.config.get('image_id') == audit.IMAGE, 'INSTALLED_BINDING_CHANGED')
    backend.verify_helper()
    pending = [(target, day) for target, day in state['days'].items()
               if day.get('launch_attempted') and not day.get('done')]
    require(len(pending) == 1 and pending[0][0] == SESSION, 'EXACT_UNFINISHED_SESSION_REQUIRED')
    day = pending[0][1]
    require(day['run_id'] == RUN and day['image_id'] == audit.IMAGE
            and re.fullmatch('[a-f0-9]{64}', day['container_id'])
            and datetime.fromisoformat(day['close_at']) == CLOSE
            and not day.get('awaiting_container'), 'RETAINED_SESSION_CHANGED')

    def inspect():
        require(not backend.active(), 'CONNECTED_WORKER_ACTIVE')
        item = backend.container(RUN, image_id=day['image_id'])
        require(item is not None and item['Id'] == day['container_id']
                and item['Image'] == day['image_id']
                and item['State']['Status'] == 'exited'
                and type(item['State']['ExitCode']) is int and item['State']['ExitCode'] == 0
                and item['State']['OOMKilled'] is False, 'NORMAL_STOPPED_WORKER_REQUIRED')
        return item

    receipt['phase'] = 'STOPPED_REPORT'
    original = inspect()
    report = reporter.session_report(RUN, expected_container=day['container_id'],
                                     expected_image=day['image_id'], stopped_only=True)
    require(report['status'] == 'SAVED_SESSION_REPORT' and report['run_id'] == RUN
            and report['container_id'] == day['container_id']
            and report['image_id'] == day['image_id'] and report['container_exit_code'] == 0
            and all(report[key] is False for key in ('provider_calls', 'state_modified', 'live_enabled'))
            and report['operation']['state'] == 'STOPPED'
            and 'BOUNDED_SESSION_ENDED' in report['operation']['reasons'],
            'NORMAL_STOPPED_REPORT_REQUIRED')
    first = audit.opening_slot(SESSION)
    start, end = (datetime.fromisoformat(report[k]) for k in ('window_start', 'window_end'))
    require(first + 6 <= start.timestamp() / 300 < first + 7 and start < end
            and end.timestamp() / 300 < first + 90, 'WINDOW_MISMATCH')
    require(len(json.dumps(report, indent=2)) <= 1024 * 1024, 'DAILY_REPORT_TOO_LARGE')

    receipt['phase'] = 'ACCOUNT_VERIFICATION'
    binding = json.loads(audit.HANDOFF.read_text())['snapshot']['binding_sha256']
    account = audit.stopped_account(report, binding)
    receipt['account'] = account
    require(account['status'] == 'STOPPED_VIEW_FLAT', 'STOPPED_ACCOUNT_REVIEW_REQUIRED')

    def container(run_id, *, image_id):
        require(run_id == RUN and image_id == day['image_id'], 'RECOVERY_IDENTITY_CHANGED')
        item = inspect()
        require(all(item['State'].get(k) == original['State'].get(k) for k in
                    ('Status', 'StartedAt', 'FinishedAt', 'ExitCode', 'OOMKilled')),
                'SESSION_CHANGED_DURING_REPORT')
        return item

    def save_report(run_id, *, expected_container, expected_image):
        require((run_id, expected_container, expected_image) ==
                (RUN, day['container_id'], day['image_id']), 'RECOVERY_IDENTITY_CHANGED')
        daily.save(daily.HOME / (RUN + '-report.json'), report)
        receipt['report_saved'] = True
        return report

    # Reuse the installed state transition, with no launch, stop, prepare, info,
    # or resume capability. Only the exact verified stopped branch is available.
    receipt['phase'] = 'RECONCILE'
    restricted = SimpleNamespace(container=container, report=save_report,
                                 enabled=backend.enabled, config=backend.config)
    daily.tick(state, restricted, lambda _: None, now)
    require(day.get('done') is True and not state.get('attention')
            and state['status'] in ('STOPPED', 'PAUSED'), 'RECONCILIATION_INCOMPLETE')
    state['updated_at'] = daily.stamp().isoformat()
    daily.save(daily.HOME / 'state.json', state)
    receipt.update(status='RECONCILED', phase='COMPLETE', day_done=True,
                   controller_status=state['status'], decision_count=report['decision_count'],
                   cycle_outcomes=report['cycle_outcomes'], run_execution=report['run_execution'],
                   run_issues=report.get('run_issues', []))
    daily.publish_status(state)


def main(revision, receipt):
    require(os.geteuid() == 0 and re.fullmatch('[a-f0-9]{40}', revision), 'ROOT_AND_PINNED_REVISION_REQUIRED')
    os.chdir(ROOT)
    os.umask(0o077)
    daily = SimpleNamespace(**runpy.run_path(str(ROOT / 'scripts/paper-daily.py')))
    daily.private(daily.HOME, True)
    path = daily.HOME / 'controller.lock'
    daily.private(path)
    fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        held, expected = os.fstat(fd), path.lstat()
        require(stat.S_ISREG(held.st_mode) and (held.st_dev, held.st_ino) ==
                (expected.st_dev, expected.st_ino), 'CONTROLLER_LOCK_CHANGED')
        deadline = time.monotonic() + 12
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                require(time.monotonic() < deadline, 'CONTROLLER_BUSY')
                time.sleep(.25)
        config = daily.read(daily.HOME / 'config.json')
        state = daily.read(daily.HOME / 'state.json')
        reporter = source(revision, 'paper-session-report.py')
        audit = source(revision, 'paper-contract-check.py')
        reconcile(daily, daily.Backend(config), reporter, audit, state,
                  datetime.now(timezone.utc), receipt)
    finally:
        os.close(fd)


if __name__ == '__main__':
    receipt = dict(status='BLOCKED', phase='PRECHECK', provider_calls=0,
                   live_enabled=False, report_saved=False)
    try:
        require(len(sys.argv) == 2, 'PINNED_REVISION_REQUIRED')
        main(sys.argv[1], receipt)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, sqlite3.Error,
            ArithmeticError, RuntimeError, subprocess.SubprocessError) as exc:
        receipt['reason'] = str(exc) if type(exc) is ValueError and re.fullmatch(
            '[A-Z_]{1,96}', str(exc)) else type(exc).__name__
    print('PAPER_RECOVERY ' + json.dumps(receipt, sort_keys=True))
    raise SystemExit(0 if receipt['status'] == 'RECONCILED' else 2)
