#!/usr/bin/env python3
"""Operator-authorized reporter-only maintenance of the already approved PAPER helper."""
import fcntl
import hashlib
import json
import os
from contextlib import contextmanager, ExitStack
from datetime import datetime, timezone
from pathlib import Path
import re
import runpy
import sqlite3
import stat
import subprocess
import time
from types import SimpleNamespace

ROOT = Path('/opt/trade-bot-dashboard')
BASE = '247bdcf5037f7ac2224dacfede45647091c433bf'
PATCH = '6d5cca127a18300b428634e78d0bf6d1084753c0'
RECOVERY = '3e992289c8c471607e08ae6164edc9293d5a45ba'
RELEASE = '8c2890c9cf369b08de0655115f5cb25b10ba1ffd'
IMAGE = 'sha256:592e1c417cbbc6b2c6eae6bdc5e3d37a526523504ebb19e919555b8bdb1580a2'
REPORTER = 'scripts/paper-session-report.py'
REPORTER_BLOB = '429c9e281f1c3a04fe429c019ce0ebe766dafadc'
RUN = 'daily-20261231'
SESSION = '2026-12-31'
PREPARE = datetime.fromisoformat('2027-01-04T14:00:00+00:00')
CLOSED = datetime.fromisoformat('2026-12-31T21:10:00+00:00')
RECEIPT = 'reporter-maintenance-20270101.json'
CONFIG_KEYS = {'version', 'release', 'image_id', 'max_feed_recoveries', 'helper_release',
               'helper_binding', 'image_evidence', 'release_evidence'}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def now():
    return datetime.now(timezone.utc)


def command(*args, timeout=15):
    return subprocess.run(args, cwd=ROOT, text=True, capture_output=True,
                          check=True, timeout=timeout).stdout.strip()


def git(*args):
    return command('git', '-c', 'core.hooksPath=/dev/null', *args)


def check_diff(git_fn=git):
    # The patch tree is precisely the installed tree plus the already-tested reporter.
    require(git_fn('rev-list', '--parents', '-n', '1', PATCH) == PATCH + ' ' + BASE
            and git_fn('diff', '--name-status', BASE, PATCH, '--') == 'M\t' + REPORTER
            and git_fn('rev-parse', PATCH + ':' + REPORTER) == REPORTER_BLOB
            and git_fn('rev-parse', RECOVERY + ':' + REPORTER) == REPORTER_BLOB,
            'REPORTER_ONLY_PATCH_REQUIRED')


@contextmanager
def lock(path, *, owner=False, create=False, wait=0):
    fd = os.open(path, (os.O_RDONLY if owner else os.O_RDWR) | os.O_NOFOLLOW |
                 os.O_NONBLOCK | (os.O_CREAT if create else 0), 0o600)
    try:
        info, named = os.fstat(fd), path.lstat()
        require(stat.S_ISREG(info.st_mode) and (owner or (info.st_uid == 0
                and not info.st_mode & 0o022)) and (info.st_dev, info.st_ino) ==
                (named.st_dev, named.st_ino), 'LOCK_IDENTITY_CHANGED')
        deadline = time.monotonic() + wait
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                require(time.monotonic() < deadline, 'MAINTENANCE_LOCK_BUSY')
                time.sleep(.2)
        yield
    finally:
        os.close(fd)


def patched_config(old, binding, receipt):
    previous = old['helper_binding']
    require(binding['helper_release'] == PATCH and previous['helper_release'] == BASE
            and binding['fixed_inputs_sha256'] == previous['fixed_inputs_sha256']
            and set(binding['files']) == set(previous['files'])
            and {k for k in binding['files'] if binding['files'][k] != previous['files'][k]}
            == {REPORTER}, 'HELPER_BINDING_DELTA_CHANGED')
    return dict(old, helper_release=PATCH, helper_binding=binding, reporter_maintenance=str(receipt))


def closed_day(state, report):
    require(state.get('live_enabled') is False and not state.get('attention')
            and state['status'] in ('STOPPED', 'WAITING_NEXT_SESSION')
            and not any(d.get('launch_attempted') and not d.get('done') for d in state['days'].values()),
            'SCHEDULER_NOT_IDLE')
    d = state['days'][SESSION]
    require(d['run_id'] == RUN and d['done'] is True and d['launch_attempted'] is True
            and d['image_id'] == IMAGE and report['run_id'] == RUN
            and report['image_id'] == IMAGE and report['container_id'] == d['container_id']
            and report['status'] == 'SAVED_SESSION_REPORT' and report['container_exit_code'] == 0
            and report['live_enabled'] is False and report['provider_calls'] is False
            and report['state_modified'] is False and report['operation']['state'] == 'STOPPED'
            and report['operation']['container_running'] is False
            and report['operation']['reasons'] == ['BOUNDED_SESSION_ENDED']
            and report['decision_count'] == 72 and report['account_total_fills'] == 0
            and not report['run_issues'], 'RECONCILED_DECEMBER_CLOSE_REQUIRED')
    return d


def match_report(saved, fresh):
    # Telemetry deadline evidence can vary without modifying the financial journal.
    # Compare every other field, including collection evidence and run accounting.
    require({k: v for k, v in fresh.items() if k != 'runtime_timing'} ==
            {k: v for k, v in saved.items() if k != 'runtime_timing'},
            'STOPPED_REPORT_CHANGED')


def switch(release):
    git('switch', '--detach', release)
    require(git('rev-parse', 'HEAD') == release and not git('status', '--porcelain'),
            'CLEAN_SWITCH_REQUIRED')
    (ROOT / REPORTER).chmod(0o644)  # The existing UID 10001 publication reader mounts this script.


def audit_module():
    text = git('show', RECOVERY + ':scripts/paper-contract-check.py')
    require(0 < len(text) < 65536, 'CLOSE_AUDIT_SOURCE_REQUIRED')
    obj = {'__file__': str(ROOT / 'scripts/paper-contract-check.py'), '__name__': 'paper_install_audit'}
    exec(compile(text, obj['__file__'], 'exec'), obj)
    return SimpleNamespace(**obj)


def validate_gate(old):
    # Historical approval belongs to BASE, not PATCH. Never rewrite its receipt
    # or present it as a new provider qualification.
    gate_path = Path(old['release_evidence']) / 'gate.json'
    image_path = Path(old['image_evidence']) / 'check.json'
    gate = json.loads(gate_path.read_text())
    image = json.loads(image_path.read_text())
    def digest(value):
        return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    require(gate['status'] == 'PAPER_RELEASE_GATES_PASSED' and gate['live_enabled'] is False
            and gate['paused_installation_only'] is True
            and image['status'] == 'IMAGE_CHECK_PASSED'
            and gate['bundle_sha256'] == digest(gate['bundle'])
            and gate['bundle']['image_receipt_sha256'] == digest(image)
            and all(gate['bundle'][k] == old[k] for k in
                    ('helper_release','release','image_id','helper_binding','image_evidence'))
            and all(image[k] == old[k] for k in ('helper_release','release','image_id','helper_binding')),
            'ORIGINAL_RELEASE_EVIDENCE_CHANGED')
    return {'release_gate_sha256': hashlib.sha256(gate_path.read_bytes()).hexdigest(),
            'image_check_sha256': hashlib.sha256(image_path.read_bytes()).hexdigest()}


def install(daily, out):
    config_path, state_path = daily.HOME / 'config.json', daily.HOME / 'state.json'
    receipt = daily.HOME / RECEIPT
    old, state = daily.read(config_path), daily.read(state_path)
    require(CLOSED <= now() and (PREPARE - now()).total_seconds() >= 600,
            'OUTSIDE_MAINTENANCE_WINDOW')
    require(set(old) == CONFIG_KEYS and old['version'] == 'paper-daily-v1'
            and old['helper_release'] == BASE and old['release'] == RELEASE
            and old['image_id'] == IMAGE and old['max_feed_recoveries'] == 2,
            'ORIGINAL_INSTALLATION_REQUIRED')
    require(not receipt.exists() and not receipt.is_symlink(), 'MAINTENANCE_RECEIPT_EXISTS')
    backend = daily.Backend(old)
    require(backend.enabled() and not backend.active(), 'ACTIVE_OR_HELD_SCHEDULER')
    backend.verify()
    require(command('systemctl','is-enabled',daily.UNIT+'.timer') == 'enabled'
            and command('systemctl','is-active',daily.UNIT+'.timer') == 'active', 'TIMER_POLICY_CHANGED')
    # Existing unit body and runtime/strategy have no edits.
    for name, expected in daily.units(ROOT).items():
        unit = daily.UNIT_HOME / name
        require(not unit.is_symlink() and unit.read_text() == expected, 'UNIT_CHANGED')
    saved = daily.read(daily.HOME / (RUN+'-report.json'))
    day = closed_day(state, saved)
    item = backend.container(RUN, image_id=IMAGE)
    require(item is not None and item['Id'] == day['container_id']
            and item['State']['Status'] == 'exited' and item['State']['ExitCode'] == 0
            and item['State']['OOMKilled'] is False, 'EXACT_STOPPED_WORKER_REQUIRED')
    proof = validate_gate(old)
    check_diff()
    audit = audit_module()
    binding = json.loads(audit.HANDOFF.read_text())['snapshot']['binding_sha256']
    account = audit.stopped_account(saved, binding)
    require(account['status'] == 'STOPPED_VIEW_FLAT' and account['fill_count'] == 0,
            'STOPPED_ACCOUNT_REVIEW_REQUIRED')
    record = {'version':'paper-reporter-maintenance-v1', 'status':'PREPARED',
              'old_config':old, 'old_approval':proof, 'patch':PATCH, 'reporter_blob':REPORTER_BLOB,
              'account':account, 'live_enabled':False, 'provider_calls':0,
              'run_id':RUN, 'container_id':day['container_id']}
    daily.save(receipt, record)
    out['phase'] = 'SWITCH_AND_VERIFY'
    try:
        switch(PATCH)
        checker = daily.module('paper_maintenance_image_check', 'paper-image-check.py')
        candidate = patched_config(old, checker.helper_binding(ROOT, PATCH), receipt)
        candidate_backend = daily.Backend(candidate)
        candidate_backend.verify()
        # This is the precise CLI, interpreter and 40-second bound used by
        # Backend.report, without that method's write to the historical report.
        raw = subprocess.run(['python3', str(ROOT / REPORTER), '--run-id', RUN,
                              '--expected-container', day['container_id'], '--expected-image', IMAGE],
                             capture_output=True, text=True, timeout=40, cwd=ROOT)
        if raw.returncode:
            try:
                reason = json.loads(raw.stdout).get('reason', '')
            except (ValueError, AttributeError):
                reason = ''
            raise ValueError(reason if isinstance(reason, str) and re.fullmatch('[A-Z_]{1,96}', reason)
                             else 'INSTALLED_REPORTER_FAILED')
        raw = raw.stdout
        require(len(raw) <= 1024 * 1024, 'DAILY_REPORT_TOO_LARGE')
        fresh = json.loads(raw)
        match_report(saved, fresh)
        require(not candidate_backend.active() and candidate_backend.enabled()
                and daily.read(state_path) == state and daily.read(config_path) == old
                and (PREPARE - now()).total_seconds() >= 300, 'SCHEDULER_CHANGED_DURING_MAINTENANCE')
        # Keep the real owner excluded across the config commit. The reporter
        # already used its own lease and returned; this cannot deadlock it.
        with lock(daily.host.STATE / 'owner/options.db.runtime.lock', owner=True):
            candidate_backend.verify()
            require(not candidate_backend.active(), 'CONNECTED_WORKER_ACTIVE')
            record.update(status='VERIFIED_PENDING_CONFIG', new_config=candidate,
                          report_sha256=hashlib.sha256(raw.encode()).hexdigest())
            daily.save(receipt, record)
            daily.save(config_path, candidate)
            require(daily.read(config_path) == candidate and daily.read(state_path) == state
                    and candidate_backend.enabled(), 'MAINTENANCE_CONFIG_CHANGED')
            candidate_backend.verify()
            record.update(status='INSTALLED', installed_at=now().isoformat())
            daily.save(receipt, record)
        out.update(status='REPORTER_INSTALLED', phase='COMPLETE', helper_release=PATCH,
                   runtime_release=RELEASE, daily_timer='UNCHANGED_ACTIVE', account='STOPPED_VIEW_FLAT',
                   decision_count=fresh['decision_count'], verified_stopped_report=True,
                   release_gate='ORIGINAL_UNCHANGED', next_prepare_utc=PREPARE.isoformat())
    except BaseException:
        # No account writes. Restore only the exact prior checkout and config
        # on ordinary failure, while the daily and connected locks are held.
        out['failed_phase'] = out['phase']
        out['phase'] = 'ROLLBACK'
        try:
            require(not backend.active(), 'ROLLBACK_ACTIVE_WORKER')
            switch(BASE)
            daily.save(config_path, old)
            backend.verify()
            record.update(status='ROLLED_BACK')
            daily.save(receipt, record)
            out['rollback'] = 'PREVIOUS_HELPER_RESTORED'
        except BaseException:
            out['rollback'] = 'REVIEW_REQUIRED'
        raise


def main(out):
    require(os.geteuid() == 0, 'ROOT_OPERATOR_REQUIRED')
    os.chdir(ROOT)
    os.umask(0o077)
    daily = SimpleNamespace(**runpy.run_path(str(ROOT / 'scripts/paper-daily.py')))
    daily.private(daily.HOME, True)
    daily.private(daily.HOME / 'controller.lock')
    # Standard lock hierarchy; no forced service stop or timer restart.
    with ExitStack() as stack:
        for name in ('trade-bot-paper-release.lock','trade-bot-paper-release-gate.lock',
                     'trade-bot-dashboard-switch.lock'):
            stack.enter_context(lock(Path('/run/lock') / name, create=True))
        stack.enter_context(lock(daily.HOME / 'controller.lock', wait=12))
        stack.enter_context(lock(daily.host.LOCK, create=True))
        install(daily, out)


if __name__ == '__main__':
    out = {'status':'BLOCKED','phase':'PRECHECK','live_enabled':False,'provider_calls':0}
    try:
        main(out)
    except (OSError, ValueError, RuntimeError, TypeError, AttributeError, IndexError,
            KeyError, sqlite3.Error, ArithmeticError, subprocess.SubprocessError) as exc:
        out['reason'] = str(exc) if type(exc) is ValueError and re.fullmatch('[A-Z_]{1,100}',str(exc)) else type(exc).__name__
    print('PAPER_REPORT_INSTALL ' + json.dumps(out, sort_keys=True))
    raise SystemExit(0 if out['status'] == 'REPORTER_INSTALLED' else 2)
