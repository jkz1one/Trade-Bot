"""One-shot offline chain for the reviewed clock image. Never resume or install."""
import argparse
import json
import os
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


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def report(step, **fields):
    print('PAPER_OFFLINE', json.dumps({'step': step, 'live_enabled': False, **fields}), flush=True)


def preflight(f):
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
    host.command(['git','-C',str(ROOT),'merge-base','--is-ancestor',c.source_identity(DAILY),pin['release']])
    host.resources.require_capacity(host.resources.PAPER)
    require(shutil.disk_usage('/').free >= 2*build['GIB'], 'ROOT_RESERVE')
    for stage in ('history-recovery','reporting'):
        require(c.pinned_storage(base, stage)['status'] == 'SCENARIO_FITS', 'SPACE_REQUIRED')
    for label in (host.LABEL, 'trade-bot.connected-session-v1'):
        require(not host.command(['docker','ps','--filter','label='+label,'--format','{{.ID}}']), 'ACTIVE_WORKER')
    audit = runpy.run_path(str(ROOT/'scripts/paper-contract-check.py'))
    saved = audit['saved'](Path('/var/lib/trade-bot-paper-daily'), '2026-12-30')
    binding = f.gate.read(audit['HANDOFF'])['snapshot']['binding_sha256']
    require(saved['container_exit_code'] == 0 and audit['stopped_account'](saved, binding)['status']
            == 'STOPPED_VIEW_FLAT', 'STOPPED_FLAT_REQUIRED')
    daily = ['python3','-IB',str(DAILY/'scripts/paper-daily.py')]
    status = json.loads(host.command(daily+['status']))
    build['window'](status, datetime.now(UTC))
    state = status['operation']
    require(not state.get('attention') and not any(day.get('launch_attempted') and not day.get('done')
            for day in state['days'].values()), 'OUTSTANDING_SESSION')
    return daily


def chain(f):
    c, gate = f.candidate, f.gate
    helper = c.source_identity(ROOT)
    plan = f.upgrade_window()
    if plan['delay_seconds'] and plan['delay_seconds'] <= c.CONTROLLER_TIMEOUT_SECONDS + f.UPGRADE_SETTLE_SECONDS + 90:
        report('WAIT_MAINTENANCE', earliest=plan['earliest_start_ny'])
        time.sleep(plan['delay_seconds'])
        f.upgrade_window(plan=plan)
    daily = preflight(f)
    plan = f.upgrade_window()
    require(not plan['delay_seconds'] or plan['delay_seconds'] >
            c.CONTROLLER_TIMEOUT_SECONDS + f.UPGRADE_SETTLE_SECONDS + 30, 'MAINTENANCE_CONFLICT')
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
    deadline = time.monotonic() + launch['upgrade_window']['delay_seconds'] + f.TIMEOUT + 90
    while True:
        record = f.status(path)
        if record['status'] not in (*f.ACTIVE, 'OFFLINE_SCHEDULED'):
            break
        require(time.monotonic() < deadline, 'FOLLOW_OBSERVATION_TIMEOUT')
        time.sleep(20)
    require(record['status'] == f.OFFLINE_PASS and record.get('offline_only') is True
            and record['helper_release'] == helper and all(record[k] == v for k,v in binding.items()),
            'VERIFIED_FOLLOW_REQUIRED')
    seal = record['verified_offline']['duration_qualification_sha256']
    require(isinstance(seal, str) and len(seal) == 64, 'DURATION_PIN_REQUIRED')
    report('IMAGE_AND_MIGRATION', duration=record['duration_evidence'])
    result = gate.offline_handoff(DAILY, record, Path(record['duration_evidence']), seal)
    require(result['status'] == gate.OFFLINE_PASSED and result.get('offline_verified') is True
            and result.get('offline_only') is True and result.get('live_enabled') is False,
            'OFFLINE_RELEASE_UNVERIFIED')
    report('RELEASE', **result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--pause-and-qualify', action='store_true', required=True)
    parser.parse_args()
    os.umask(0o077)
    try:
        follow = runpy.run_path(str(ROOT/'scripts/paper-release-gate.py'))['module']('paper-follow')
        chain(follow)
    except Exception as exc:
        report('BLOCKED', reason=str(exc) if isinstance(exc, ValueError) and str(exc).isidentifier()
               and str(exc).isupper() else type(exc).__name__)
        raise SystemExit(1)
