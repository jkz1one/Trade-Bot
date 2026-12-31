"""One-shot offline chain for the reviewed clock image. Never resume or install."""
import argparse
import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path
import runpy
import shutil
import time

ROOT = Path(__file__).resolve().parents[1]
build = runpy.run_path(str(ROOT/'scripts/paper-clock-build.py'))
DAILY = build['DAILY']
pin = json.loads((ROOT/'docs/PAPER_CLOCK_BUILD_HOST_20261231.json').read_text())
folder = Path(pin['evidence_directory'])
CLOSED_SESSION = '2026-12-31'
DAILY_HELPER = '247bdcf5037f7ac2224dacfede45647091c433bf'
DAILY_RELEASE = '8c2890c9cf369b08de0655115f5cb25b10ba1ffd'
PREPARE = datetime(2027, 1, 4, 14, tzinfo=UTC)
UPGRADE_DRAIN_SECONDS = 120


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def report(step, **fields):
    print('PAPER_OFFLINE', json.dumps({'step': step, 'live_enabled': False, **fields}), flush=True)


def load_follow(root):
    return runpy.run_path(str(root/'scripts/paper-release-gate.py'))['module']('paper-follow')


def retained_follow(f, run, path, helper):
    """The follow reader must run from its own clean, matching worktree."""
    match = re.fullmatch(r'trade-bot-candidate-([a-z0-9_]{8})', run.name)
    source = path/'source'
    require(match and run.parent == f.host.EVIDENCE and run.resolve(strict=True) == run
            and path == run.parent/('trade-bot-follow-' + match[1])
            and source.resolve(strict=True) == source
            and f.host.command(['git','-C',str(source),'rev-parse','--show-toplevel']) == str(source)
            and f.candidate.source_identity(source) == helper, 'FOLLOW_SOURCE_CHANGED')
    return load_follow(source)


def idle_window(status, now, image, reserve_seconds):
    """Only the reviewed gap between the Dec 31 close and Jan 4 preparation."""
    state, config = status['operation'], status['config']
    schedule = state['schedule']
    require(status['paused'] is False and status['activation_pending'] is False
            and state['live_enabled'] is False and state['status'] == 'WAITING_NEXT_SESSION'
            and schedule['target_session'] == '2027-01-04'
            and datetime.fromisoformat(schedule['prepare_at']) == PREPARE
            and datetime(2026,12,31,21,10,tzinfo=UTC) <= now
            and (PREPARE - now).total_seconds() > reserve_seconds, 'OUTSIDE_IDLE_WINDOW')
    require(config['helper_release'] == DAILY_HELPER and config['release'] == DAILY_RELEASE
            and config['image_id'] == image, 'DAILY_INSTALLATION_CHANGED')
    require(not state.get('attention') and not any(day.get('launch_attempted') and not day.get('done')
            for day in state['days'].values()), 'OUTSTANDING_SESSION')
    day = state['days'][CLOSED_SESSION]
    require(day.get('launch_attempted') is True and day.get('done') is True
            and day['image_id'] == image and day['run_id'] == 'daily-20261231', 'CLOSED_SESSION_REQUIRED')
    return day


def chain_seconds(f):
    # The candidate precedes the follow service and the release check follows it.
    return f.candidate.CONTROLLER_TIMEOUT_SECONDS + f.TIMEOUT + 90 + f.gate.CONTROLLER_SECONDS


def preflight(f, *, wait_seconds=0):
    c, host = f.candidate, f.host
    base = host.EVIDENCE
    require(os.geteuid() == 0 and base.is_mount() and base.samefile(build['VOLUME'])
            and base.stat().st_dev != Path('/').stat().st_dev and folder.parent == base
            and folder.resolve(strict=True) == folder, 'MOUNT_REQUIRED')
    require(f.gate.read(folder/'receipt.json') == pin and pin['release'] == build['RELEASE']
            and pin['status'] == 'IMAGE_BUILT_TESTED' and pin['live_enabled'] is False,
            'BUILD_CHANGED')
    artifact = c.recovery.pinned_runtime(host, folder/'runtime', pin['image_id'])
    require(artifact['release'] == pin['release'] and artifact['artifact_inputs_sha256'] == pin['inputs'],
            'ARTIFACT_CHANGED')
    require(c.source_identity(DAILY) == DAILY_HELPER, 'DAILY_INSTALLATION_CHANGED')
    host.command(['git','-C',str(ROOT),'merge-base','--is-ancestor',DAILY_HELPER,pin['release']])
    require(not (folder/'offline-claim').exists() and not (folder/'offline-claim').is_symlink(),
            'OFFLINE_ALREADY_CLAIMED')
    host.resources.require_capacity(host.resources.PAPER)
    require(shutil.disk_usage('/').free >= 2*build['GIB'], 'ROOT_RESERVE')
    for stage in ('history-recovery','reporting'):
        require(c.pinned_storage(base, stage)['status'] == 'SCENARIO_FITS', 'SPACE_REQUIRED')
    for label in (host.LABEL, 'trade-bot.connected-session-v1'):
        require(not host.command(['docker','ps','--filter','label='+label,'--format','{{.ID}}']), 'ACTIVE_WORKER')
    audit = runpy.run_path(str(ROOT/'scripts/paper-contract-check.py'))
    daily = ['python3','-IB',str(DAILY/'scripts/paper-daily.py')]
    # Keep the original allowance for a later shift of the follow timer.
    reserve = wait_seconds + chain_seconds(f) + f.TIMEOUT + f.UPGRADE_SETTLE_SECONDS + 3600
    day = idle_window(json.loads(host.command(daily+['status'])), datetime.now(UTC), audit['IMAGE'], reserve)
    saved = audit['saved'](Path('/var/lib/trade-bot-paper-daily'), CLOSED_SESSION)
    binding = f.gate.read(audit['HANDOFF'])['snapshot']['binding_sha256']
    require(saved['container_id'] and saved['container_id'] == day['container_id']
            and type(saved['container_exit_code']) is int and saved['container_exit_code'] == 0
            and saved['operation']['state'] == 'STOPPED'
            and saved['operation']['container_running'] is False
            and saved['operation']['reasons'] == ['BOUNDED_SESSION_ENDED']
            and audit['stopped_account'](saved, binding)['status']
            == 'STOPPED_VIEW_FLAT', 'STOPPED_FLAT_REQUIRED')
    return daily


def wait_for_maintenance(f, plan):
    """Wait once before claiming anything. Never retry a rejected timer reading."""
    report('WAIT_MAINTENANCE', earliest=plan['earliest_start_ny'], plan=plan)
    time.sleep(plan['delay_seconds'])
    deadline = time.monotonic() + UPGRADE_DRAIN_SECONDS
    while True:
        require(time.monotonic() < deadline, 'UPGRADE_SERVICE_TIMEOUT')
        state = f.upgrade_service_state()
        remaining = deadline - time.monotonic()
        require(remaining > 0, 'UPGRADE_SERVICE_TIMEOUT')
        if state == 'inactive':
            break
        require(state in ('activating', 'active', 'deactivating'), 'UPGRADE_SERVICE_NOT_IDLE')
        time.sleep(min(5, remaining))
    checked = f.upgrade_window(plan=plan, minimum_seconds=chain_seconds(f))
    report('MAINTENANCE_RECHECKED', observation=checked)


def chain(f, *, check_only=False):
    c, gate = f.candidate, f.gate
    helper = c.source_identity(ROOT)
    horizon = chain_seconds(f)
    plan = f.upgrade_window(minimum_seconds=horizon)
    delay = plan['delay_seconds']
    daily = preflight(f, wait_seconds=delay + UPGRADE_DRAIN_SECONDS if delay else 0)
    if check_only:
        report('PREFLIGHT_ONLY', closed_session=CLOSED_SESSION, upgrade_window=plan,
               required_seconds=horizon, pause_requested=False, qualification_started=False)
        return
    if delay:
        wait_for_maintenance(f, plan)
        require(c.source_identity(ROOT) == helper, 'HELPER_CHANGED_DURING_WAIT')
        daily = preflight(f)
    require(f.upgrade_window(minimum_seconds=horizon)['delay_seconds'] == 0, 'MAINTENANCE_CONFLICT')
    (folder/'offline-claim').mkdir(mode=0o700)
    report('PAUSE_REQUESTED')
    paused = json.loads(f.host.command(daily+['pause']))
    require(paused.get('status') == 'PAUSED' and paused.get('reasons') == ['MANUAL_PAUSE']
            and paused.get('live_enabled') is False, 'PAUSE_UNCONFIRMED')
    f.host.idle(DAILY)
    start = c.start(DAILY, runtime_checkout=folder/'runtime', image_id=pin['image_id'],
                    storage_profile='row-checkpoint-v1')
    report('CANDIDATE', **start)
    require(start['status'] == 'STARTED', 'CANDIDATE_START_UNCONFIRMED')
    run = Path(start['evidence_directory'])
    binding = dict(checkout=str(DAILY), candidate_helper_release=helper, release=pin['release'],
                   candidate_evidence=str(run), runtime_checkout=str(run/'runtime'), image_id=pin['image_id'])
    f.await_candidate(binding)
    launch = f.start(DAILY, run, pin['image_id'], offline_only=True)
    report('FOLLOW', **launch)
    require(launch['status'] in ('STARTED','OFFLINE_SCHEDULED'), 'FOLLOW_START_UNCONFIRMED')
    path = Path(launch['evidence_directory'])
    observer = retained_follow(f, run, path, helper)
    deadline = time.monotonic() + launch['upgrade_window']['delay_seconds'] + f.TIMEOUT + 90
    while True:
        record = observer.status(path)
        require(record.get('offline_only') is True and record.get('live_enabled') is False
                and record.get('helper_release') == helper
                and all(record.get(k) == v for k,v in binding.items()), 'VERIFIED_FOLLOW_REQUIRED')
        if record['status'] not in (*f.ACTIVE, 'OFFLINE_SCHEDULED'):
            break
        require(time.monotonic() < deadline, 'FOLLOW_OBSERVATION_TIMEOUT')
        time.sleep(20)
    require(record['status'] == f.OFFLINE_PASS, 'VERIFIED_FOLLOW_REQUIRED')
    seal = record['verified_offline']['duration_qualification_sha256']
    require(isinstance(seal, str) and len(seal) == 64, 'DURATION_PIN_REQUIRED')
    report('IMAGE_AND_MIGRATION', duration=record['duration_evidence'])
    result = gate.offline_handoff(DAILY, record, Path(record['duration_evidence']), seal)
    require(result['status'] == gate.OFFLINE_PASSED and result.get('offline_verified') is True
            and result.get('offline_only') is True and result.get('live_enabled') is False,
            'OFFLINE_RELEASE_UNVERIFIED')
    report('RELEASE', **result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(allow_abbrev=False)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check-only', action='store_true')
    mode.add_argument('--pause-and-qualify', action='store_true')
    args = parser.parse_args()
    os.umask(0o077)
    try:
        chain(load_follow(ROOT), check_only=args.check_only)
    except Exception as exc:
        report('BLOCKED', reason=str(exc) if isinstance(exc, ValueError) and str(exc).isidentifier()
               and str(exc).isupper() else type(exc).__name__)
        raise SystemExit(1)
