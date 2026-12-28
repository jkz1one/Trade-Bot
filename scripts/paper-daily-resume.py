"""Explicitly resume the installed DEGEN PAPER schedule after the reviewed December handoff."""

import argparse
import json
import os
import runpy
import subprocess
import time
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
load = runpy.run_path(str(ROOT / 'scripts/paper-r3-install.py'))['load']
h = load(ROOT, 'paper-daily-handoff')
stage, daily, require = h.stage, h.daily, h.require
INSTALL = stage.r3.read(ROOT / 'docs/PAPER_INTRADAY_HOST_20261228.json')['daily_install']
EXPECTED = INSTALL['result']
JOB = stage.HOME / 'daily-resume'
UNIT = 'paper-resume-1228'
TIMER = daily.UNIT + '.timer'
PAUSE = daily.HOME / 'paused.json'
ACTIVATION = daily.HOME / 'activation.json'
TIMES = ('prepare_at', 'start_at', 'close_at')
# A persistent timer may catch up the instant it is started. Give the first
# full session a pre-preparation interval in which we can observe its own tick.
PLAN = """
import json
from datetime import UTC, datetime, timedelta
from app.mixed.daily_plan import schedule
now = datetime.now(UTC)
p = schedule(now)
at = now
if now + timedelta(minutes=10) >= datetime.fromisoformat(p['prepare_at']):
    close = datetime.fromisoformat(p['close_at'])
    p = schedule(close)
    at = close + timedelta(minutes=2)
print(json.dumps(dict(p, at=at.isoformat())))
"""


def system(*args):
    return stage.host.command(['systemctl', *args])


def active(unit):
    return system('show', '--property=ActiveState', '--value', unit) == 'active'


def free_bytes():
    fs = os.statvfs(stage.OWNER)
    return fs.f_bavail * fs.f_frsize


def installation():
    stage.r3.require_volume()
    require(stage.admin.source_identity(h.CHECKOUT) == EXPECTED['helper'] == h.TARGET
            and stage.admin.source_identity(stage.HOME / 'handoff-source') == INSTALL['admin']
            and daily.read(h.JOB / 'result.json') == EXPECTED, 'PAUSED_INSTALL_REQUIRED')
    prior = daily.read(h.JOB / 'reservation.json')
    before = daily.read(h.JOB / 'previous-installation.json')
    require(prior['action'] == 'INSTALL_PAUSED' and prior['admin'] == INSTALL['admin']
            and prior['helper'] == h.TARGET and prior['session'] == EXPECTED['session']
            and before['review'] == daily.read(h.REVIEW / 'result.json')
            and before['review']['summary'] == h.EXPECTED and before['holds'] == h.holds()
            and before['plan'] == daily.read(stage.HOME / 'ready.json')
            and before['units'] == daily.units(h.CHECKOUT)
            and before['config']['release'] == stage.r3.PIN['release']
            and before['config']['image_id'] == h.m.image and before['config']['max_feed_recoveries'] == 2,
            'PAUSED_INSTALL_CHANGED')
    h.m.held()
    return before


def reserve():
    if os.path.lexists(JOB):
        return status()
    h.access()
    before = installation()
    revision = stage.admin.source_identity(ROOT)
    plan = json.loads(h.reader.docker('run', '--rm', '--pull=never', '--network', 'none',
                      *daily.host.isolation(), h.m.image, 'python', '-I', '-W', 'error', '-c', PLAN, timeout=45).stdout)
    at = daily.parsed(plan['at']).astimezone(daily.NY)
    require(plan['target_session'] > EXPECTED['session'] and at < daily.parsed(plan['prepare_at']),
            'NEXT_SESSION_REQUIRED')
    when = (['--on-calendar=' + at.strftime('%Y-%m-%d %H:%M:%S America/New_York'), '--timer-property=AccuracySec=1s']
            if at > daily.stamp() else ['--wait'])
    JOB.mkdir(mode=0o700)
    stage.sync_directory(stage.HOME)
    daily.save(JOB / 'request.json', {'action': 'RESUME_DAILY_PAPER', 'admin': revision, 'installed': EXPECTED,
               'before_sha256': stage.host.digest(before), 'at': at.isoformat(),
               'schedule': {k: plan[k] for k in ('target_session', *TIMES)}})
    subprocess.run(['systemd-run', '--quiet', '--collect', '--unit=' + UNIT, *when,
                    '--property=Type=exec', '--property=Restart=no', '--property=UMask=0077',
                    '--property=LimitCORE=0', '--property=RuntimeMaxSec=600', '--expand-environment=no',
                    '--setenv=GIT_OPTIONAL_LOCKS=0', '/usr/bin/python3', '-IB',
                    str(ROOT / 'scripts/paper-daily-resume.py'), '--worker'],
                   check=True, timeout=660, capture_output=True)
    return status()


def eligible(info, plan, state, owner):
    target = plan['target_session']
    require(info['status'] == 'DAILY_INFO' and set(plan) == {'target_session', *TIMES}
            and all(info[k] == v for k, v in plan.items())
            and target > EXPECTED['session'] and daily.stamp() + timedelta(minutes=3) < daily.parsed(info['prepare_at'])
            and all(info[k] is False for k in ('state_modified', 'provider_calls', 'trading_ready', 'live_enabled'))
            and info['receipt'] is None and not info['automatic_catalog_blockers']
            and daily.timeout_owner(info) and info['owner_state'] == owner
            and daily.parsed(info['last_runtime_started_at']).astimezone(daily.NY).date().isoformat() < target,
            'STOPPED_ACCOUNT_OR_SCHEDULE_CHANGED')
    require(state['attention'] == 'SESSION_STOPPED_REVIEW_REQUIRED' and target not in state['days']
            and not any((day.get('awaiting_container') or day.get('launch_attempted')) and not day.get('done')
                        for day in state['days'].values()), 'UNRESOLVED_DAILY_HISTORY')


def verify_install(gate, before):
    # Reconstruct the historical installation. This cannot install code,
    # renew diagnostic freshness, prepare a catalog or authorize a quote.
    evidence = Path(EXPECTED['evidence_directory'])
    proof = gate.verify(evidence, helper_root=h.CHECKOUT, require_current_provider=False)
    require(proof['target_session'] == EXPECTED['session'] and proof['helper_release'] == h.TARGET
            and proof['image_id'] == h.m.image and proof['release'] == stage.r3.PIN['release']
            and proof['migration_source_identity'] == before['owner']
            and proof['image_receipt_sha256'] == before['review']['image_receipt_sha256']
            and proof['image_evidence'] == before['review']['image_evidence']
            and all(proof[k] == stage.r3.PIN['offline_receipts'][k]
                    for k in ('duration_receipt_sha256', 'duration_qualification_sha256')), 'INSTALL_PROOF_CHANGED')
    with h.stopped():
        h.postcheck(before, proof, evidence)
        return daily.read(daily.HOME / 'config.json')


def restore_pause():
    # Never replace a newer operator pause, even if it arrived under the controller lock.
    try:
        os.link(JOB / 'paused.json', PAUSE, follow_symlinks=False)
    except FileExistsError:
        return
    stage.sync_directory(daily.HOME)


def commit(before, approval, release):
    """Called under all stopped locks. Keep activation as the last interlock."""
    old = before['holds']
    require(h.holds() == old and not os.path.lexists(JOB / 'paused.json'), 'PAUSE_CHANGED')
    # An immediate catch-up cannot enter the locked controller. Confirm the
    # timer starts while *both* durable stops are still present.
    system('start', TIMER)
    require(active(TIMER) and h.holds() == old, 'TIMER_OR_PAUSE_CHANGED')
    PAUSE.rename(JOB / 'paused.json')
    try:
        stage.sync_directory(JOB)
        stage.sync_directory(daily.HOME)
        require(daily.read(JOB / 'paused.json') == old['paused.json'] and not os.path.lexists(PAUSE)
                and daily.read(ACTIVATION) == old['activation.json'], 'PAUSE_CHANGED')
        # Same state transition as the installed controller's explicit timeout
        # resume. Its report went to JOB, leaving the November file untouched.
        state = dict(old['state.json'], timeout_review=approval)
        state.pop('attention')
        daily.save(daily.HOME / 'state.json', daily.status(state, 'STOPPED', ['EXPLICIT_SCHEDULE_RESUME']))
        require(not os.path.lexists(PAUSE) and active(TIMER), 'PAUSE_OR_TIMER_CHANGED')
        release.clear_activation_hold()
    except h.ERRORS:
        restore_pause()
        raise


def resume(request, out):
    at = daily.parsed(request['at'])
    plan = request['schedule']
    require(request['action'] == 'RESUME_DAILY_PAPER' and request['admin'] == stage.admin.source_identity(ROOT)
            and request['installed'] == EXPECTED and at <= daily.stamp() < at + timedelta(minutes=5),
            'EXACT_REQUEST_REQUIRED')
    h.access(worker=True)
    before = installation()
    require(stage.host.digest(before) == request['before_sha256'], 'HANDOFF_CHANGED')
    os.chdir(h.CHECKOUT)
    os.environ[h.reader.artifact.PIN_ENV] = h.m.image
    os.environ[h.reader.artifact.RUNTIME_ENV] = stage.r3.PIN['release']
    d = load(h.CHECKOUT, 'paper-daily')
    gate = load(h.CHECKOUT, 'paper-release-gate')
    release = load(h.CHECKOUT, 'paper-release')
    out['step'] = 'INSTALLATION'
    with stage.release_lock(), h.reader.operation_lock(), gate.locked():
        stage.host.idle(h.CHECKOUT)
        stage.host.resources.require_capacity(stage.host.resources.PAPER)
        maintenance = load(h.CHECKOUT, 'paper-follow').upgrade_window()
        require(maintenance['next_upgrade_usec'] - maintenance['observed_usec'] > 600_000_000,
                'MAINTENANCE_OVERLAP')
        # 3 GiB duration allowance plus 512 MiB overhead and the existing 2 GiB reserve.
        stage.capacity(extra_bytes=1024**3)
        out['owner_available_bytes_at_review'] = free_bytes()
        config = verify_install(gate, before)
        backend = d.Backend(config, home=JOB)
        backend.verify()
        out['step'] = 'TIMEOUT_REVIEW'
        state = before['holds']['state.json']
        owner = daily.read(h.m.folder / 'release.json')['retained_timeout_review']
        info = d.host.run(argparse.Namespace(operation='daily-info'), config['release'])
        eligible(info, plan, state, owner)
        # The stopped reporter takes the owner lease itself. Approval is
        # single-use and bound to the exact stopped worker, error and revision.
        approved = d.review_timeout(state, backend, info, stage.TIMEOUT_RUN)
        require(approved == owner, 'SAVED_TIMEOUT_CHANGED')
        with h.stopped():
            out['step'] = 'RECHECK'
            h.m.verify_account(before['plan'])
            backend.verify()
            require(daily.read(daily.HOME / 'config.json') == config and h.reader.workers() == before['workers']
                    and h.reader.digest(h.reader.identity(h.reader.container(h.reader.ACTIVE))) == before['reader'],
                    'INSTALLATION_CHANGED')
            eligible(d.host.run(argparse.Namespace(operation='daily-info'), config['release']), plan, state, approved)
            daily.save(JOB / 'review.json', {'approval': approved, 'original_holds': before['holds'],
                       'request_sha256': stage.host.digest(request), 'reviewed_at': daily.stamp().isoformat()})
            out['step'] = 'TIMER'
            commit(before, approved, release)
    out['step'] = 'FIRST_TICK'
    deadline = time.monotonic() + 150
    while time.monotonic() < deadline:
        current = daily.read(daily.HOME / 'state.json')
        require(not os.path.lexists(PAUSE) and not os.path.lexists(ACTIVATION) and active(TIMER),
                'RESUME_INTERRUPTED')
        require(current.get('status') in ('STOPPED', 'WAITING_NEXT_SESSION'), 'FIRST_TICK_REVIEW_REQUIRED')
        if current.get('status') == 'WAITING_NEXT_SESSION' and current.get('schedule') == plan:
            require(current.get('timeout_review') == approved and not current.get('attention')
                    and current.get('live_enabled') is current.get('trading_ready') is False, 'FIRST_TICK_CHANGED')
            if display(before)['state'] == 'WAITING_NEXT_SESSION':
                out.update(step='COMPLETE', status='PAPER_SCHEDULE_RESUMED', target_session=plan['target_session'],
                           strategy='DEGEN', symbols=['SPY', 'QQQ'], connected_health='UNVERIFIED',
                           trading_ready=False, live_enabled=False,
                           **{k: daily.parsed(plan[k]).astimezone(daily.NY).isoformat() for k in TIMES})
                return
        time.sleep(3)
    raise TimeoutError('FIRST_TICK_UNCONFIRMED')


def display(before):
    return daily.desk_health.display(daily.host.EXPORTS / 'connected-price-options-v1',
                                     before['snapshot']['binding_sha256'], 0, daily.stamp())


def worker():
    (JOB / 'attempt').mkdir(mode=0o700)
    stage.sync_directory(JOB)
    out = {'step': 'REQUEST'}
    try:
        resume(daily.read(JOB / 'request.json'), out)
    except h.ERRORS as error:
        out.update(stage.admin.controller_failure(error, allow_reason=True), status='REVIEW_REQUIRED')
        if out['step'] == 'FIRST_TICK':
            restore_pause()
    daily.save(JOB / 'result.json', out)
    return out


def status():
    if not JOB.exists():
        return {'status': 'NOT_REQUESTED'}
    daily.private(JOB, True)
    result = daily.read(JOB / 'result.json')
    if result:
        if result['status'] == 'PAPER_SCHEDULE_RESUMED':
            view = display(daily.read(h.JOB / 'previous-installation.json'))
            if view.get('session', '').startswith('Historical'):
                view = {k: view[k] for k in ('state', 'title', 'detail', 'checked', 'schedule') if k in view}
            result.update(dashboard=view, owner_available_bytes=free_bytes())
        if result['step'] in ('COMPLETE', 'TIMER', 'FIRST_TICK'):
            result.update(timer_active=active(TIMER), paused=os.path.lexists(PAUSE) or os.path.lexists(ACTIVATION))
        if result['status'] == 'PAPER_SCHEDULE_RESUMED':
            current = daily.read(daily.HOME / 'state.json')
            if result['paused'] or not result['timer_active'] or current.get('attention'):
                result.update(status='SCHEDULE_NOW_HELD')
            elif view['state'] in ('FAILED', 'UNKNOWN', 'MISSING_INPUTS'):
                result.update(status='SCHEDULE_REVIEW_REQUIRED')
        return result
    request = daily.read(JOB / 'request.json') or {}
    running = (JOB / 'attempt').exists()
    pending = active(UNIT + ('.service' if running else '.timer'))
    out = {'status': ('RUNNING' if running else 'SCHEDULED') if pending else 'RESUME_UNCONFIRMED',
           'at': request.get('at'), 'target_session': request.get('schedule', {}).get('target_session')}
    if not pending:
        out.update(timer_active=active(TIMER), paused=os.path.lexists(PAUSE) or os.path.lexists(ACTIVATION))
    return daily.read(JOB / 'result.json') or out


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument('--resume-paper', action='store_true')
    actions.add_argument('--worker', action='store_true')
    args = parser.parse_args()
    os.umask(0o077)
    try:
        require(os.geteuid() == 0, 'ROOT_REQUIRED')
        stage.private(stage.HOME, True)
        if args.worker:
            daily.private(JOB, True)
            result = worker()
        else:
            result = reserve() if args.resume_paper else status()
    except h.ERRORS as error:
        result = stage.admin.controller_failure(error, allow_reason=True)
    print('PAPER_RESUME ' + json.dumps(result), flush=True)
