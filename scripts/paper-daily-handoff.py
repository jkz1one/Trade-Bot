"""One operator-requested, paused controller replacement for the repaired December account."""
import argparse
import json
import os
import runpy
import subprocess
import time
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
load = runpy.run_path(str(ROOT / 'scripts/paper-r3-install.py'))['load']
m = load(ROOT, 'paper-reader-review')
stage, daily, reader, require = m.stage, m.daily, m.reader, m.require
CHECKOUT = stage.r3.CHECKOUT
SOURCE = stage.HOME / 'daily-source'
REVIEW = stage.HOME / 'daily-review'
JOB = stage.HOME / 'daily-handoff'
EXPECTED = stage.r3.read(ROOT / 'docs/PAPER_INTRADAY_HOST_20261228.json')['daily_review']
TARGET = EXPECTED['helper']
UNIT = 'paper-handoff-1228'
ERRORS = (OSError, ValueError, RuntimeError, KeyError, TypeError, IndexError, subprocess.SubprocessError)
WINDOW = """
import json
import sys
from datetime import UTC, datetime, timedelta
from app.mixed.daily_plan import schedule
now = datetime.now(UTC) + timedelta(seconds=int(sys.argv[1]))
p = schedule(now)
close = datetime.fromisoformat(p['close_at'])
print(json.dumps(schedule(close) if now >= close - timedelta(minutes=35) else p))
"""


def window(lead_seconds=0):
    result = reader.docker('run', '--rm', '--pull=never', '--network', 'none', *daily.host.isolation(),
                           m.image, 'python', '-I', '-W', 'error', '-c', WINDOW, str(lead_seconds), timeout=45)
    plan = json.loads(result.stdout)
    start = datetime.fromisoformat(plan['start_at']) + timedelta(minutes=5)
    end = datetime.fromisoformat(plan['close_at']) - timedelta(minutes=35)
    return plan['target_session'], start, end


def sources():
    require(ROOT == stage.HOME / 'handoff-source' and SOURCE.resolve(strict=True) == SOURCE
            and stage.admin.source_identity(SOURCE) == TARGET, 'QUALIFIED_SOURCE_REQUIRED')
    return stage.admin.source_identity(ROOT)


def access(worker=False):
    value = stage.r3.access.review()
    expected = stage.r3.read(ROOT / 'docs/PAPER_ACCESS_REVIEW_HOST_20261221.json')
    require((value.get('status') == 'LOCAL_CHECKS_MATCHED'
             or (worker and value.get('ssh_connection') == 'CONNECTION_CONTEXT_MISSING'))
            and all(value.get(k) == expected[k] for k in
                    ('cloud_init', 'root_password', 'market_read', 'model', 'configuration')),
            'LOCAL_REVIEW_REQUIRED')


@contextmanager
def stopped():
    with (m.existing_lock(daily.HOME / 'controller.lock'), m.existing_lock(daily.host.LOCK),
          load(ROOT, 'paper-account-upgrade').lease(stage.OWNER)):
        m.held()
        require(stage.host.command(['systemctl', 'is-enabled', daily.UNIT + '.timer']) == 'enabled',
                'TIMER_POLICY_CHANGED')
        yield


def holds():
    return {name: daily.read(daily.HOME / name) for name in ('paused.json', 'activation.json', 'state.json')}


def inspect(session):
    state = {}
    inputs = m.inspect_host(state)
    r, plan, config, current, _ = inputs
    snapshot, claim = m.confirm_repair(inputs, state)
    require(config['version'] == 'paper-daily-v1' and config['max_feed_recoveries'] == 2
            and set(config) == {'version', 'release', 'helper_release', 'image_id', 'max_feed_recoveries',
                                'helper_binding', 'image_evidence', 'release_evidence'}, 'DAILY_CONFIG_CHANGED')
    review = daily.read(REVIEW / 'result.json')
    require(review['summary'] == EXPECTED and daily.read(REVIEW / 'claim.json') ==
            {'helper': TARGET, 'repair': claim, 'config': stage.host.digest(config)}, 'DAILY_REVIEW_CHANGED')
    info = daily.host.run(argparse.Namespace(operation='daily-info'), r['release'])
    require(info['status'] == 'DAILY_INFO' and info['target_session'] == session and daily.timeout_owner(info)
            and not info['automatic_catalog_blockers'] and info['receipt'] is None
            and info['owner_state'] == r['retained_timeout_review']
            and all(info[k] is False for k in ('live_enabled', 'provider_calls', 'state_modified')),
            'STOPPED_DAILY_REVIEW_REQUIRED')
    after = daily.read(m.folder / 'account-upgrade/upgrade/result.json')['source_identity_after']
    return {'config': config, 'holds': holds(), 'review': review, 'plan': plan, 'snapshot': snapshot,
            'reader': reader.digest(reader.identity(current)), 'workers': claim['workers'], 'owner': after,
            'units': daily.units(CHECKOUT), 'automatic_account_restore': False}


def reuse_image(gate, before):
    review = before['review']
    checked = load(SOURCE, 'paper-image-check').verify(Path(review['image_evidence']), SOURCE, stage.RUNTIME)
    require(checked['image_id'] == m.image and checked['helper_release'] == TARGET
            and checked['source_qualification'] == before['plan']['series']
            and stage.host.digest(checked) == review['image_receipt_sha256'], 'DAILY_IMAGE_CHANGED')
    # Partial reference for the gate's reuse interface. No pass, migration or provider authority.
    ref = JOB / 'image-reference'
    ref.mkdir(mode=0o700)
    daily.save(ref / 'gate.json', {'version': gate.VERSION, 'status': 'IMAGE_ONLY',
               'release': before['config']['release'], 'image_id': m.image, 'helper_release': TARGET,
               'helper_inputs_sha256': stage.host.artifact.inputs(SOURCE),
               'duration_evidence': stage.r3.R3['duration_evidence'], 'image_evidence': review['image_evidence']})
    return ref


def qualify(gate, before, reservation, out):
    gate.offline_capacity()
    partial = reuse_image(gate, before)
    require(daily.stamp() < datetime.fromisoformat(reservation['deadline']), 'DISPATCH_WINDOW_CLOSED')
    launch = gate.start(CHECKOUT, reservation['session'], duration=Path(stage.r3.R3['duration_evidence']),
                        runtime_checkout=stage.RUNTIME, image_id=m.image, reuse=partial)
    evidence = Path(launch['evidence_directory'])
    out.update(evidence_directory=str(evidence))
    progress(out, 'GATE')
    daily.save(JOB / 'gate-ref.json', launch)
    require(launch['status'] == 'STARTED', 'GATE_LAUNCH_UNCONFIRMED')
    end = time.monotonic() + gate.CONTROLLER_SECONDS
    while time.monotonic() < end:
        record = gate.read(evidence / 'gate.json')
        state = stage.host.command(['systemctl', 'show', '--property=ActiveState', '--value', record['unit']])
        if state in ('inactive', 'failed'):
            # The final write can race the systemd observation.
            record = gate.read(evidence / 'gate.json')
            require(record['status'] not in ('CREATED', 'RUNNING'), 'GATE_INTERRUPTED')
            break
        time.sleep(5)
    else:
        raise ValueError('GATE_RESULT_UNCONFIRMED')
    if record['status'] != gate.PASSED:
        out['gate_stage'] = record.get('active_stage')
        if record.get('provider_evidence'):
            provider = load(SOURCE, 'paper-provider-check').status(Path(record['provider_evidence']))
            out['provider'] = stage.r3.failure_details(provider)
        raise ValueError('NEW_GATE_NOT_PASSED')
    return evidence


def verify(gate, evidence, session, before):
    proof = gate.verify(evidence, helper_root=SOURCE, require_current_provider=True)
    offline = stage.r3.PIN['offline_receipts']
    require(proof['paused_installation_only'] is True and proof['release'] == before['config']['release']
            and proof['helper_release'] == TARGET
            and proof['image_id'] == m.image and proof['target_session'] == session
            and proof['series_evidence'] == before['plan']['series']
            and proof['image_evidence'] == before['review']['image_evidence']
            and proof['image_receipt_sha256'] == before['review']['image_receipt_sha256']
            and all(proof[k] == offline[k] for k in ('duration_qualification_sha256', 'duration_receipt_sha256'))
            and proof['migration_source_identity'] == before['owner'], 'NEW_GATE_BINDING_CHANGED')
    audit = gate.read(Path(proof['migration_evidence']) / 'check.json')
    changes = audit['result']['migrations']
    require(stage.host.digest(audit) == proof['migration_receipt_sha256']
            and set(changes) == {'telemetry', 'packets', 'row_checkpoint'}
            and all(item['status'] == 'ALREADY_MIGRATED' for item in changes.values()), 'OWNER_NOT_MIGRATED')
    return proof


def switch(release):
    release.git(CHECKOUT, 'switch', '--detach', TARGET)
    script = CHECKOUT / 'scripts/paper-session-report.py'
    require(stage.admin.source_identity(CHECKOUT) == TARGET and script.resolve(strict=True) == script
            and script.read_bytes() == (SOURCE / 'scripts' / script.name).read_bytes(), 'INSTALLED_SOURCE_CHANGED')
    script.chmod(0o644)  # UID 10001 reads this bind-mounted code under the operator's private umask.


def install(release, proof, evidence):
    result = release.structured(CHECKOUT, 'paper-daily.py',
        ['install', '--keep-timer-stopped', '--runtime-release', proof['release'], '--image-id', m.image,
         '--image-evidence', proof['image_evidence'], '--release-evidence', str(evidence)],
        {'DAILY_SCHEDULE_INSTALLED'})
    require(result['paused'] is result['updated'] is True and result['live_enabled'] is result['trading_ready'] is False
            and result['schedule']['target_session'] == proof['target_session']
            and all(result[k] == proof[k] for k in ('image_id', 'release', 'helper_release')), 'INSTALL_UNCONFIRMED')


def postcheck(before, proof, evidence):
    expected = dict(before['config'], helper_release=TARGET, helper_binding=proof['helper_binding'],
                    image_evidence=proof['image_evidence'], release_evidence=str(evidence))
    stage.r3.require_volume()
    require(stage.admin.source_identity(CHECKOUT) == TARGET and daily.read(daily.HOME / 'config.json') == expected
            and holds() == before['holds'] and reader.workers() == before['workers']
            and reader.digest(reader.identity(reader.container(reader.ACTIVE))) == before['reader'], 'RECHECK_REQUIRED')
    for name, body in before['units'].items():
        unit = daily.UNIT_HOME / name
        require(not unit.is_symlink() and unit.read_text() == body, 'UNIT_CHANGED')
    for name, digest in before['plan']['installation']['inputs'].items():
        require(stage.admin.recovery.sha(daily.host.STATE / 'config' / name) == digest, 'ENROLLMENT_CHANGED')
    m.verify_account(before['plan'])
    reader.wait_ready('operations', expected_restarts=0)
    reporter = load(CHECKOUT, 'paper-session-report')
    require(reporter.verify_stopped_display(m.image, reader.destination(), before['snapshot']) ==
            EXPECTED['reporter'], 'STOPPED_REPORT_CHANGED')


def progress(out, step):
    out.update(step=step)
    daily.save(JOB / 'progress.json', out)


def handoff(reservation, out):
    access(worker=True)
    stage.r3.require_volume()
    stage.capacity()
    admin = sources()
    session, start, end = window()
    at = datetime.fromisoformat(reservation['at'])
    deadline = datetime.fromisoformat(reservation['deadline'])
    require(reservation['admin'] == admin and reservation['action'] == 'INSTALL_PAUSED'
            and reservation['helper'] == TARGET and reservation['session'] == session
            and start <= at <= daily.stamp() < deadline
            and deadline == min(end, at + timedelta(minutes=5)), 'RESERVATION_MISMATCH')
    os.chdir(SOURCE)
    os.environ[reader.artifact.PIN_ENV] = m.image
    os.environ[reader.artifact.RUNTIME_ENV] = stage.r3.PIN['release']
    gate = load(SOURCE, 'paper-release-gate')
    release = load(SOURCE, 'paper-release')
    with stage.release_lock(), reader.operation_lock():
        progress(out, 'REVIEW')
        with stopped():
            before = inspect(session)
            daily.save(JOB / 'previous-installation.json', before)
        # The release gate and daily installer each acquire their own session and owner locks.
        progress(out, 'QUALIFY')
        evidence = qualify(gate, before, reservation, out)
        progress(out, 'VERIFY')
        with gate.locked():
            stage.r3.require_volume()
            proof = verify(gate, evidence, session, before)
            with stopped():
                require(sources() == admin and inspect(session) == before, 'PAUSED_STATE_CHANGED')
                progress(out, 'SWITCH')
                switch(release)
            progress(out, 'INSTALL')
            install(release, proof, evidence)
            progress(out, 'RECHECK')
            with stopped():
                postcheck(before, proof, evidence)
    out.update(status='DAILY_HELPER_INSTALLED_PAUSED', step='COMPLETE', helper=TARGET, session=session,
               account_and_backups='MATCHED', activation_hold=True, scheduler_resumed=False,
               trading_ready=False, live_enabled=False, strategy='DEGEN', symbols=['SPY', 'QQQ'])


def worker():
    # Never overwrite a previous attempt, even if its last acknowledgement was lost.
    (JOB / 'attempt').mkdir(mode=0o700)
    stage.sync_directory(JOB)
    out = {'step': 'RESERVATION'}
    try:
        handoff(daily.read(JOB / 'reservation.json'), out)
    except ERRORS as error:
        out.update(stage.admin.controller_failure(error, allow_reason=True), status='REVIEW_REQUIRED')
    daily.save(JOB / 'result.json', out)
    return out


def status():
    if not JOB.exists():
        return {'status': 'NOT_REQUESTED'}
    daily.private(JOB, True)
    result = daily.read(JOB / 'result.json')
    if result:
        return result
    request = daily.read(JOB / 'reservation.json') or {}
    running = (JOB / 'attempt').exists()
    unit = UNIT + ('.service' if running else '.timer')
    state = stage.host.command(['systemctl', 'show', '--property=ActiveState', '--value', unit])
    out = daily.read(JOB / 'progress.json', {})
    if state in ('active', 'activating'):
        out.update(status='RUNNING' if running else 'SCHEDULED')
    else:
        out.update(status='HANDOFF_UNCONFIRMED')
    return daily.read(JOB / 'result.json') or dict(out, at=request.get('at'))


def request():
    if os.path.lexists(JOB):
        return status()
    access()
    stage.r3.require_volume()
    admin = sources()
    m.held()
    require(daily.read(REVIEW / 'result.json')['summary'] == EXPECTED, 'REVIEW_REQUIRED')
    # Allow time for the local preflight before committing the last slot.
    session, start, end = window(90)
    now = daily.stamp()
    at = max(start, now).astimezone(daily.NY)
    require(at < end, 'OUTSIDE_RESERVATION_WINDOW')
    scheduled = at > now
    if scheduled and (at - now).total_seconds() < 10:
        at += timedelta(seconds=10)
    JOB.mkdir(mode=0o700)
    stage.sync_directory(stage.HOME)
    daily.save(JOB / 'reservation.json', {'action': 'INSTALL_PAUSED', 'admin': admin, 'helper': TARGET,
               'session': session, 'at': at.isoformat(), 'deadline': min(end, at + timedelta(minutes=5)).isoformat()})
    when = (['--on-calendar=' + at.strftime('%Y-%m-%d %H:%M:%S America/New_York'), '--timer-property=AccuracySec=1s']
            if scheduled else ['--wait'])
    subprocess.run(['systemd-run', '--quiet', '--collect', '--unit=' + UNIT, *when,
                    '--property=Type=exec', '--property=Restart=no', '--property=UMask=0077', '--property=LimitCORE=0',
                    '--property=RuntimeMaxSec=2100', '--expand-environment=no', '--setenv=GIT_OPTIONAL_LOCKS=0',
                    '/usr/bin/python3', '-IB', str(ROOT / 'scripts/paper-daily-handoff.py'), 'worker'],
                   check=True, timeout=2160, capture_output=True)
    return status()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', nargs='?', choices=('status', 'worker'), default='status')
    parser.add_argument('--install-paused', action='store_true')
    args = parser.parse_args()
    os.umask(0o077)
    try:
        require(os.geteuid() == 0, 'ROOT_REQUIRED')
        stage.private(stage.HOME, True)
        if args.action == 'worker':
            stage.private(JOB, True)
            result = worker()
        else:
            result = request() if args.install_paused else status()
    except ERRORS as error:
        result = stage.admin.controller_failure(error, allow_reason=True)
    print('PAPER_HANDOFF ' + json.dumps(result), flush=True)
