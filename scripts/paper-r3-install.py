#!/usr/bin/env python3
"""Stage a private R3 backup. Only a fresh result and interactive INSTALL can request a paused install."""

import argparse
import fcntl
import importlib.util
import json
import os
import select
import shutil
import sqlite3
import sys
import tempfile
import termios
import time
from contextlib import closing, contextmanager
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOME = Path('/root/paper-r3-1221')
PROVIDER = 'ce1a0bc83553285c8598bc6892bd20443c6676f4'
TIMEOUT_RUN = 'daily-20261123'
UNIT = 'trade-bot-r3-paused-20261221'
LOCK = Path('/run/lock/trade-bot-paper-release.lock')
PASSED = 'PAPER_RELEASE_GATES_PASSED'
INSTALLED = 'RELEASE_INSTALLED_PAUSED'


def load(root, name):
    spec = importlib.util.spec_from_file_location(name, root / 'scripts' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


r3 = load(ROOT, 'paper-r3-provider')
host, admin, require = r3.host, r3.admin, r3.require
private = r3.access.connected.private
HELPER = r3.PRIOR / 'source'
OWNER = r3.access.connected.STATE / 'owner'
RUNTIME = r3.PRIOR / 'runtime'
STEP = 'opening'


def follow_install():
    """Keep the new backup, worker and receipts separate from the December 21 installation."""
    stage = load(ROOT, 'paper-r3-install')
    stage.r3 = stage.r3.follow_session(intraday=True)
    stage.host, stage.admin = stage.r3.host, stage.r3.admin
    stage.private = stage.r3.access.connected.private
    stage.HOME = Path('/root/paper-follow-1228')
    stage.UNIT = 'trade-bot-paused-20261228'
    stage.HELPER = stage.r3.PRIOR / 'source'
    stage.RUNTIME = stage.r3.PRIOR / 'runtime'
    return stage


def operator_command(action):
    suffix = ' --follow-now' if r3.INTRADAY else ''
    return f'python3 -IB {ROOT}/scripts/paper-r3-install.py {action}{suffix}'


def step(name):
    global STEP
    STEP = name


def reservation():
    private(r3.PRIOR, True)
    if r3.INTRADAY:
        # Use our own clean copy of the same admin revision. Independently
        # compare the timer acknowledgment retained outside the volume.
        private(HOME / 'scheduled.json')
        require(r3.SOURCE.resolve(strict=True) == r3.SOURCE
                and admin.source_identity(r3.SOURCE) == admin.source_identity(ROOT)
                and r3.read(HOME / 'scheduled.json') == {
                    'status': 'PROVIDER_SCHEDULED', 'at': r3.reservation().isoformat()},
                'R3_RESERVATION_CHANGED')
        return r3
    require(r3.SOURCE.resolve(strict=True) == r3.SOURCE and admin.source_identity(r3.SOURCE) == PROVIDER, 'R3_PROVIDER_HELPER_CHANGED')
    provider = load(r3.SOURCE, 'paper-r3-provider')
    receipt = r3.read(ROOT / 'docs/PAPER_PROVIDER_R3_SCHEDULED_HOST_20261221.json')
    require(provider.PIN == r3.PIN and provider.R3 == r3.R3
            and receipt == {'status': 'PROVIDER_SCHEDULED', 'at': provider.reservation().isoformat()},
            'R3_RESERVATION_CHANGED')
    return provider


@contextmanager
def release_lock():
    fd = os.open(LOCK, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    with os.fdopen(fd, 'a'):
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def capacity(extra_bytes=0):
    for directory in (HOME, OWNER):
        forecast = admin.pinned_storage(directory, 'release')
        require(forecast['status'] == 'SCENARIO_FITS'
                and forecast['projected_available_bytes'] >= forecast['reserve_bytes'] + extra_bytes,
                'INSTALL_STORAGE_REQUIRED')


def cold_copy(upgrade, source, target, expected):
    """The extra local copy never substitutes for the installer's own paired backup."""
    probe = upgrade.rehearsal()
    with upgrade.lease(source):
        require(probe.identity(source) == expected, 'REHEARSED_SOURCE_CHANGED')
        target.mkdir(mode=0o700)
        for name in expected:
            path = target / name
            with (source / name).open('rb') as src, path.open('xb') as dst:
                os.fchmod(dst.fileno(), 0o600)
                shutil.copyfileobj(src, dst, 1024**2)
                dst.flush()
                os.fsync(dst.fileno())
            if name.endswith('.db'):
                with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=1)) as db:
                    require(db.execute('PRAGMA integrity_check').fetchall() == [('ok',)], 'COPY_INTEGRITY_FAILED')
        copied = probe.identity(target)
        require(set(copied) == set(expected) and all(
            copied[name][key] == expected[name][key] for name in expected for key in ('bytes', 'sha256')),
            'COPY_BYTES_CHANGED')
        upgrade.sync(target, directory=True)
        upgrade.sync(target.parent, directory=True)
        require(probe.identity(source) == expected, 'SOURCE_CHANGED_DURING_COPY')
        return copied


def reader_identity(daily):
    reader = daily.host.h
    reader.SNAPSHOT_NAME = 'connected-price-options-v1'
    reader.SNAPSHOT = reader.SNAPSHOT.parent / reader.SNAPSHOT_NAME
    item = reader.container(reader.ACTIVE)
    reader.check_reader(item, frozen=False)
    require(item['State']['Running'] and item['Config']['Cmd'] == reader.reader_args(reader.binding(), 'serve'),
            'DASHBOARD_BINDING_REQUIRED')
    if item['Image'] != r3.R3['image_id']:
        reader.absent('trade-bot-dashboard-reader-' + item['Id'][:12],
                      'trade-bot-dashboard-update-failed-' + r3.R3['image_id'][7:19])
    return item['Id']


def configuration(release):
    daily = release.daily
    prior = admin.source_identity(r3.CHECKOUT)
    old = daily.read(daily.HOME / 'config.json')
    require(old and old.get('helper_release', old.get('release')) == prior
            and not daily.activation_pending(daily.HOME), 'INSTALLED_CONFIG_OR_HOLD_CHANGED')
    units = {}
    for name in daily.units(r3.CHECKOUT):
        path = daily.UNIT_HOME / name
        require(not path.is_symlink() and path.read_text().startswith(daily.MARKER), 'MANAGED_UNIT_REQUIRED')
        units[name] = host.digest(path.read_text())
    inputs = {}
    for name in ('policy.json', 'schemas.json', 'runtime.json', 'manifest.json'):
        path = daily.host.STATE / 'config' / name
        private(path)
        inputs[name] = admin.recovery.sha(path)
    return {'prior': prior, 'config': host.digest(old), 'units': units, 'reader': reader_identity(daily),
            'inputs': inputs}


def review(release):
    daily = release.daily
    info = release.structured(RUNTIME, 'connected-session-host.py', ['daily-info'], {'DAILY_INFO'},
                              runtime_release=r3.PIN['release'], image_id=r3.R3['image_id'])
    require(info['target_session'] == r3.SESSION and info['automatic_catalog_blockers'] == []
            and all(info[k] is False for k in ('provider_calls', 'state_modified', 'live_enabled'))
            and type(info['swing_history_enrolled']) is bool, 'DAILY_CONFIGURATION_REQUIRED')
    state = daily.read(daily.HOME / 'state.json')
    # Backend.report saves its result. Keep this precheck out of daily history.
    with tempfile.TemporaryDirectory(dir=HOME) as scratch:
        backend = daily.Backend({'release': r3.PIN['release'], 'image_id': r3.R3['image_id']}, home=Path(scratch))
        daily.review_timeout(state, backend, info, TIMEOUT_RUN)
    return info['swing_history_enrolled']


def prepare():
    step('reservation')
    if r3.INTRADAY:
        require(r3.OPEN <= r3.now() < r3.CLOSE, 'OUTSIDE_RESERVATION_WINDOW')
        require(Path.cwd() == r3.CHECKOUT, 'OPERATOR_CHECKOUT_REQUIRED')
    else:
        reservation()
    require(r3.access.review()['status'] == 'LOCAL_CHECKS_MATCHED', 'LOCAL_REVIEW_REQUIRED')
    step('offline')
    gate = r3.pinned()
    r3.verify_prior(gate)
    old = r3.read(r3.PRIOR / 'gate.json')
    series = Path(old['series_evidence'])
    release = load(HELPER, 'paper-release')
    step('installation')
    capacity()
    host.idle(r3.CHECKOUT)
    before = configuration(release)
    for root, a, b in ((r3.CHECKOUT, before['prior'], r3.PIN['helper_release']),
                       (HELPER, r3.PIN['release'], 'origin/slice2/robinhood-read-shadow')):
        release.git(root, 'merge-base', '--is-ancestor', a, b)
    artifact = release.qualified_image(series, r3.PIN['release'], deploy=False, runtime_root=RUNTIME)
    require(artifact['image_id'] == r3.R3['image_id'], 'R3_IMAGE_REQUIRED')
    expected = release.migration_expectation(old['migration_evidence'], dict(artifact, storage_profile='row-checkpoint-v1'))
    step('retained_timeout')
    swing = review(release)
    step('backup')
    upgrade = load(HELPER, 'paper-account-upgrade')
    # An interrupted copy is evidence only. It never acquires a ready receipt.
    capacity(sum(item['bytes'] for item in expected['source_identity'].values()))
    folder = Path(tempfile.mkdtemp(prefix='backup-', dir=HOME))
    copied = cold_copy(upgrade, OWNER, folder / 'owner', expected['source_identity'])
    capacity()
    require(configuration(release) == before, 'INSTALL_CONFIGURATION_CHANGED')
    ready = {'admin': admin.source_identity(ROOT), 'series': str(series), 'installation': before,
             'source': expected['source_identity'], 'copy': copied, 'backup': str(folder / 'owner'),
             'swing_catalog': swing, 'session': r3.SESSION, 'offline': host.digest(r3.PIN)}
    host.save(HOME / 'ready.json', ready)
    return prepared(ready)


def prepared(plan):
    return {'status': 'R3_INSTALL_PREPARED', 'extra_backup': 'BYTES_AND_INTEGRITY_VERIFIED',
            'watch_command': operator_command('watch'),
            'backup_files': len(plan['copy']), 'reviewed_timeout': TIMEOUT_RUN,
            'additional_swing_catalog_at_install': plan['swing_catalog'], 'provider_calls': 0,
            'installation_started': False, 'scheduler_resumed': False, 'live_enabled': False}


def plan_for_install():
    private(HOME / 'ready.json')
    plan = r3.read(HOME / 'ready.json')
    require(plan['admin'] == admin.source_identity(ROOT) and plan['offline'] == host.digest(r3.PIN)
            and plan['session'] == r3.SESSION, 'PREPARATION_CHANGED')
    return plan


def verify_copy(plan, upgrade):
    probe = upgrade.rehearsal()
    target = Path(plan['backup'])
    require(target.parent.parent == HOME and target.name == 'owner', 'PRIVATE_BACKUP_REQUIRED')
    private(target.parent, True)
    private(target, True)
    require(probe.identity(target) == plan['copy'], 'EXTRA_BACKUP_CHANGED')
    with upgrade.lease(OWNER):
        require(probe.identity(OWNER) == plan['source'], 'REHEARSED_SOURCE_CHANGED')


def passed(report):
    require(report.get('status') == PASSED and report.get('historical_gate_verified') is True
            and report.get('paused_installation_current') is True
            and report.get('provider_receipt_freshness') == 'CURRENT_SESSION_DIAGNOSTIC'
            and report['target_session'] == r3.SESSION and report['release'] == r3.PIN['release']
            and report['helper_release'] == r3.PIN['helper_release']
            and all(report[k] is False for k in ('live_enabled', 'daily_paper_resumed',
                                                  'trading_ready', 'full_release_qualified')),
            'VERIFIED_CURRENT_PROVIDER_REQUIRED')
    provider = report['provider']
    require(provider.get('model_authentication') == 'METADATA_AUTHENTICATED'
            and provider.get('metadata_requests') == 1 and provider.get('verified_samples') == 3
            and provider.get('strategy') == 'DEGEN' and sorted(provider['symbols']) == ['QQQ', 'SPY']
            and provider.get('model_calls') == provider.get('orders_submitted') == 0
            and provider.get('owner_modified') is False, 'R3_PROVIDER_SCOPE_REQUIRED')
    checked = datetime.fromisoformat(provider['last_checked_at'])
    seconds = (checked + timedelta(seconds=300) - r3.now()).total_seconds()
    if r3.INTRADAY:
        require(checked >= datetime.fromisoformat(r3.read(HOME / 'scheduled.json')['at']),
                'PROVIDER_PREDATES_RESERVATION')
    require(r3.START <= checked and checked.astimezone(r3.NY).date() == r3.START.date()
            and 0 < seconds <= 300, 'PROVIDER_RECEIPT_EXPIRED')
    return seconds


def approval(report, plan):
    print(json.dumps(report, indent=2), flush=True)
    left = passed(report)
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        return False
    print('Update PAPER, back up and migrate the stopped account, update its dashboard and leave it paused.')
    if plan['swing_catalog']:
        print('Existing enrollment also requires a read-only Swing catalog request. OAuth may refresh.')
    print(f'About {int(left)} seconds of diagnostic freshness remain. The installer rechecks it.')
    termios.tcflush(sys.stdin.fileno(), termios.TCIFLUSH)
    print('Type INSTALL and press Enter to proceed now. Any other response leaves it staged.', flush=True)
    return bool(select.select([sys.stdin], [], [], left)[0]) and sys.stdin.readline(16) == 'INSTALL\n'


def sync_directory(folder):
    fd = os.open(folder, os.O_DIRECTORY | os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def request_install(report, plan):
    # A lost systemd acknowledgement consumes this request, including on disconnect.
    passed(report)
    job = HOME / 'request'
    job.mkdir(mode=0o700)
    host.save(job / 'approved.json', {'plan': host.digest(plan), 'report': report})
    sync_directory(HOME)
    passed(report)
    host.command(['systemd-run', '--quiet', '--collect', '--unit=' + UNIT, '--property=Type=exec',
                  '--property=Restart=no', '--property=UMask=0077', '--property=LimitCORE=0',
                  '--property=RuntimeMaxSec=1800', '--expand-environment=no', sys.executable, '-IB',
                  str(ROOT / 'scripts/paper-r3-install.py'), 'worker', *(['--follow-now'] if r3.INTRADAY else [])])
    return {'status': 'PAUSED_INSTALL_REQUESTED',
            'check_command': operator_command('status')}


def watch(plan):
    step('watch')
    provider = reservation()
    require(r3.START - timedelta(minutes=5) <= r3.now() < r3.END, 'WATCH_NEAR_SESSION_ONLY')
    deadline = time.monotonic() + 2100
    previous = None
    while time.monotonic() < deadline:
        report = provider.main('status')
        if report['status'] == PASSED:
            if report.get('paused_installation_current') is not True:
                return report
            if approval(report, plan):
                step('dispatch')
                requested = request_install(report, plan)
                print(json.dumps(requested, indent=2), flush=True)
                step('observe_install')
                end = time.monotonic() + 300
                while True:
                    result = status()
                    if result['status'] != 'INSTALL_RUNNING' or time.monotonic() >= end:
                        return result
                    time.sleep(3)
            return {'status': 'NO_INSTALL_REQUESTED'}
        if report['status'] not in ('PROVIDER_SCHEDULED', 'HANDOFF_RUNNING', 'CREATED', 'RUNNING'):
            return report
        progress = (report['status'], report.get('active_stage'))
        if progress != previous:
            print(json.dumps({'status': progress[0], 'stage': progress[1]}), flush=True)
            previous = progress
        time.sleep(4)
    return {'status': 'WATCH_EXPIRED'}


def receipt(release, output, plan):
    daily = release.daily
    record = daily.read(output / 'release.json')
    require(record['status'] == INSTALLED and record['release'] == r3.PIN['release']
            and record['helper_release'] == r3.PIN['helper_release']
            and record['account_reset'] is False and record['activation_paused'] is True
            and record['scheduler_resumed'] is False and record['live_enabled'] is False,
            'INSTALL_EVIDENCE_REQUIRED')
    current = daily.read(daily.HOME / 'config.json')
    require(current['image_id'] == r3.R3['image_id'] and current['release'] == r3.PIN['release']
            and current['helper_release'] == admin.source_identity(r3.CHECKOUT) == r3.PIN['helper_release']
            and daily.read(daily.HOME / 'paused.json') and not daily.activation_pending(daily.HOME)
            and daily.read(daily.HOME / 'state.json')['attention'] == 'SESSION_STOPPED_REVIEW_REQUIRED',
            'DURABLE_PAUSE_AND_REVIEW_REQUIRED')
    folder = output / 'account-upgrade/upgrade'
    backup = daily.read(folder / 'backup.json')
    migrated = daily.read(folder / 'result.json')
    probe = load(HELPER, 'paper-migration-check')
    require(backup['status'] == 'BACKUP_VERIFIED' and backup['source_identity'] == plan['source']
            and probe.identity(folder / 'backup') == backup['backup_identity']
            and migrated['status'] == 'ACCOUNT_MIGRATED'
            and migrated['financial_history'] == migrated['runtime_configuration'] == 'UNCHANGED'
            and migrated['storage_profile'] == 'row-checkpoint-v1'
            and probe.identity(OWNER) == migrated['source_identity_after'],
            'MIGRATION_EVIDENCE_REQUIRED')
    return {'status': INSTALLED, 'backup': 'BACKUP_VERIFIED', 'migration': 'ACCOUNT_MIGRATED',
            'history_and_configuration': 'UNCHANGED', 'review_hold': True,
            'scheduler_resumed': False, 'live_enabled': False, 'evidence_directory': str(output)}


def install(plan, approved):
    step('proof')
    require(approved['plan'] == host.digest(plan), 'APPROVAL_BINDING_CHANGED')
    report = approved['report']
    passed(report)
    provider = reservation()
    gate = r3.pinned()
    # Observe the same retained reservation afresh, then let the original
    # installer reverify the aggregate at all three of its existing gates.
    current = provider.main('status')
    passed(current)
    require(current['evidence_directory'] == report['evidence_directory']
            and current['provider']['last_checked_at'] == report['provider']['last_checked_at'],
            'PROVIDER_ATTEMPT_CHANGED')
    evidence = Path(current['evidence_directory'])
    step('recheck')
    release = load(HELPER, 'paper-release')
    with release_lock(), gate.locked():
        gate.offline_capacity()
        capacity()
        host.idle(r3.CHECKOUT)
        require(configuration(release) == plan['installation'], 'INSTALL_CONFIGURATION_CHANGED')
        verify_copy(plan, load(HELPER, 'paper-account-upgrade'))
        record = r3.read(evidence / 'gate.json')
        require(record['series_evidence'] == plan['series']
                and record['bundle']['migration_source_identity'] == plan['source'],
                'QUALIFICATION_OR_SOURCE_CHANGED')
        output = HOME / ('trade-bot-release-r3-' + r3.SESSION.replace('-', ''))
        step('install')
        passed(current)
        result = release.execute(r3.CHECKOUT, deploy=True, output=output,
                                 runtime_root=evidence / 'runtime', qualification=Path(plan['series']),
                                 release_evidence=evidence, after_read_timeout=TIMEOUT_RUN)
        if result['status'] != INSTALLED:
            return {k: result[k] for k in ('status', 'stage', 'failed_stage', 'evidence_directory',
                                          'live_enabled', 'scheduler_resumed') if k in result}
        step('reconciliation')
        return receipt(release, output, plan)


def failure(exc):
    return dict(admin.controller_failure(exc, allow_reason=True), step=STEP)


def worker():
    step('claim')
    job = HOME / 'request'
    private(job, True)
    private(job / 'approved.json')
    (job / 'claimed').mkdir(mode=0o700)
    try:
        sync_directory(job)
        result = install(plan_for_install(), r3.read(job / 'approved.json'))
    except Exception as exc:
        result = failure(exc)
    host.save(job / 'result.json', result)
    return result


def status():
    job = HOME / 'request'
    if job.exists():
        private(job, True)
        result = job / 'result.json'
        if not result.exists():
            state = host.command(['systemctl', 'show', '--property=ActiveState', '--value', UNIT + '.service'])
            if not result.exists():
                return {'status': 'INSTALL_RUNNING' if state in ('activating', 'active') else 'INSTALL_UNCONFIRMED'}
        private(result)
        return r3.read(result)
    if (HOME / 'ready.json').exists():
        return prepared(plan_for_install())
    return {'status': 'NOT_PREPARED'}


def authorize_once():
    """Finish the extra backup before consuming the only provider slot."""
    require(r3.INTRADAY and sys.stdin.isatty() and sys.stdout.isatty(), 'INTERACTIVE_FOLLOW_REQUIRED')
    with release_lock():
        require(not r3.JOB.exists() and not r3.JOB.is_symlink()
                and not any((HOME / name).exists() for name in ('ready.json', 'scheduled.json', 'request')),
                'PRIOR_ATTEMPT_REVIEW_REQUIRED')
        ready = prepare()
        print(json.dumps(ready), flush=True)
        plan = plan_for_install()
        step('schedule')
        scheduled = r3.main('authorize-once')
        if scheduled['status'] != 'PROVIDER_SCHEDULED':
            return scheduled
        host.save(HOME / 'scheduled.json', scheduled)
        print(json.dumps(scheduled), flush=True)
    return watch(plan)


def main(action):
    require(os.geteuid() == 0 and ROOT == HOME / 'source', 'RETAINED_ROOT_CHECKOUT_REQUIRED')
    private(HOME, True)
    if r3.INTRADAY:
        r3.require_volume()
        private(host.EVIDENCE, True)
        private(r3.PRIOR, True)
        if action == 'authorize-once':
            return authorize_once()
        if action == 'status' and not (HOME / 'request').exists() and r3.JOB.exists():
            return r3.main('status')
    if action == 'worker':
        require(os.environ.get('INVOCATION_ID'), 'DETACHED_WORKER_ONLY')
        return worker()
    if action == 'status' or (HOME / 'request').exists():
        return status()
    if action == 'watch':
        require(r3.access.review()['status'] == 'LOCAL_CHECKS_MATCHED', 'LOCAL_REVIEW_REQUIRED')
        return watch(plan_for_install())
    require(not r3.INTRADAY and action == 'prepare', 'PREPARE_REQUIRED')
    with release_lock():
        if (HOME / 'ready.json').exists() or (HOME / 'request').exists():
            return status()
        return prepare()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'watch', 'status', 'worker', 'authorize-once'))
    parser.add_argument('--follow-now', action='store_true', help='Use the December 28 intraday handoff.')
    args = parser.parse_args()
    stage = sys.modules[__name__]
    os.umask(0o077)
    try:
        if args.follow_now:
            stage = follow_install()
        outcome = stage.main(args.action)
    except Exception as error:
        outcome = stage.failure(error)
    print(json.dumps(outcome, indent=2))
    raise SystemExit(0 if outcome['status'] in ('R3_INSTALL_PREPARED', 'NO_INSTALL_REQUESTED',
                                                'PAUSED_INSTALL_REQUESTED', 'INSTALL_RUNNING', INSTALLED) else 1)
