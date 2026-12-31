"""Build and exercise one detached PAPER image. No installation or scheduler writes."""
import fcntl
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
DAILY = Path('/opt/trade-bot-dashboard')
VOLUME = Path('/mnt/trade_bot_storage/paper-soak-1223')
RELEASE = '6af426b23c8f7530972943ebb577c4b4d5c8788c'
GIB = 1024**3
TEST = """
import sys
from pathlib import Path
from app.mixed import continuous_feed, quote_clock
if (continuous_feed.source_conflict is not quote_clock.source_conflict
        or not Path(quote_clock.__file__).is_relative_to(sys.prefix)):
    raise RuntimeError('INSTALLED_RUNTIME_REQUIRED')
sys.path.append('/opt/trade-bot/qualification-deps')
import pytest
raise SystemExit(pytest.main(['-o','pythonpath=','-p','no:cacheprovider','-q','--disable-warnings',
    'tests/test_paper_clock_review.py','tests/test_portfolio_feed.py']))
"""


def window(status, now):
    state = status['operation']
    prepare = datetime.fromisoformat(state['schedule']['prepare_at'])
    if (status['paused'] is not False or status['activation_pending'] is not False
            or state['live_enabled'] is not False or state['status'] != 'WAITING_NEXT_SESSION'
            or state['schedule']['target_session'] != '2026-12-31'
            or prepare != datetime(2026,12,31,14,tzinfo=UTC)
            or not datetime(2026,12,30,21,tzinfo=UTC) <= now < prepare-timedelta(hours=1)):
        raise ValueError('OUTSIDE_IDLE_WINDOW')


def capacity(root_free, volume_free):
    # Allow 4 GiB for the image build while keeping the 2 GiB root reserve.
    if root_free < 6*GIB or volume_free < 8*GIB:
        raise ValueError('BUILD_SPACE_REQUIRED')


def build(host, receipt):
    command = host.command
    base = host.EVIDENCE
    if not base.is_mount() or not base.samefile(VOLUME) or base.stat().st_dev == Path('/').stat().st_dev:
        raise ValueError('EVIDENCE_MOUNT_REQUIRED')
    status = json.loads(command(['python3','-IB',str(DAILY/'scripts/paper-daily.py'),'status']))
    window(status, datetime.now(UTC))
    for label in (host.LABEL, 'trade-bot.connected-session-v1'):
        if command(['docker','ps','--filter','label='+label,'--format','{{.ID}}']):
            raise ValueError('WORKER_ACTIVE')
    host.resources.require_capacity(host.resources.PAPER)
    capacity(shutil.disk_usage('/').free, shutil.disk_usage(base).free)
    out = Path(tempfile.mkdtemp(prefix='trade-bot-clock-build-',dir=base))
    record = out/'receipt.json'
    receipt.update(evidence_directory=str(out), step='SOURCE')
    host.save(record, receipt)
    try:
        runtime = out/'runtime'
        command(['git','-C',str(ROOT),'worktree','add','--detach',str(runtime),RELEASE])
        receipt.update(step='BUILD', inputs=host.artifact.inputs(runtime))
        host.save(record, receipt)
        image = host.artifact.build(runtime,out,RELEASE,command=command)
        receipt.update(step='IDENTITY',image_id=image,root_free=shutil.disk_usage('/').free)
        host.inspect_image(dict(version='paper-soak-host-v4',image_id=image,release=RELEASE))
        if receipt['root_free'] < 2*GIB:
            raise ValueError('ROOT_RESERVE')
        receipt.update(step='OFFLINE_TESTS')
        host.save(record, receipt)
        args = ['docker','run','--rm','--pull=never','--network=none','--read-only',
                '--cap-drop=ALL','--security-opt=no-new-privileges','--cpus=1','--memory=1g',
                '--memory-swap=1g','--pids-limit=96','--ulimit','core=0',
                '--tmpfs','/tmp:rw,noexec,nosuid,size=128m,mode=1777',
                '--env','TRADER_LIVE_ENABLED=false','--env','PYTEST_DISABLE_PLUGIN_AUTOLOAD=1',
                '--entrypoint','timeout',image,'-k','5s','120s','python','-IB','-c',TEST]
        with (out/'tests.log').open('x') as log:
            result = subprocess.run(args, stdout=log, stderr=subprocess.STDOUT, timeout=145)
        if result.returncode:
            raise ValueError('IMAGE_TEST_FAILED')
        receipt.update(step='COMPLETE', status='IMAGE_BUILT_TESTED')
    finally:
        host.save(record, receipt)


def main():
    os.umask(0o077)
    receipt = dict(status='BLOCKED',step='PREFLIGHT',release=RELEASE,live_enabled=False,
                   deployed=False,full_release_qualified=False)
    try:
        host = runpy.run_path(str(ROOT/'scripts/paper-candidate-check.py'))['host']
        with host.LOCK.open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            build(host,receipt)
    except Exception as exc:
        receipt['reason'] = str(exc) if type(exc) is ValueError and str(exc).isidentifier() and str(exc).isupper() else type(exc).__name__
    print('PAPER_BUILD',json.dumps(receipt),flush=True)
    return int(receipt['status'] != 'IMAGE_BUILT_TESTED')


if __name__ == '__main__':
    raise SystemExit(main())
