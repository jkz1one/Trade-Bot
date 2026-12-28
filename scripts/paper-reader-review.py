"""Inspect the stopped December 28 handoff without retrying any release action."""
import json
import os
import runpy
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
stage = runpy.run_path(str(ROOT / 'scripts/paper-r3-install.py'))['follow_install']()
require = stage.require
folder = stage.HOME / 'trade-bot-release-r3-20261228'
image = stage.r3.R3['image_id']
daily = stage.load(ROOT, 'paper-daily')
reader = daily.host.h
reader.SNAPSHOT_NAME = 'connected-price-options-v1'
reader.SNAPSHOT = reader.SNAPSHOT.parent / reader.SNAPSHOT_NAME

# Match the two inspect calls of the real CLI, using an ephemeral dummy
# password in the private tmpfs. Never start a listener or mount a secret.
CHILD = """
import json,os,resource,signal,sys,tempfile,time,traceback
signal.alarm(55)
start=time.monotonic()
result={'phase':'IMPORT'}
try:
    from app.mixed import dashboard_reader as d
    result['phase']='BINDING'
    binding=d.parse_binding(sys.argv[1])
    with tempfile.NamedTemporaryFile() as key:
        key.write(os.urandom(32).hex().encode())
        key.flush()
        result['phase']='CREATE_APP'
        d.create_app('/data',binding,key.name)
        result['phase']='INSPECT'
        report=d.inspect('/data',binding)
        if (report['status']=='SNAPSHOT_READER_READY' and report['binding_sha256']==d.fingerprint(binding)
                and report['held_plays']==0 and report['live_enabled'] is False):
            result['phase']='READY'
except Exception as exc:
    result.update(error=type(exc).__name__, frames=[
        [os.path.basename(f.filename),f.lineno] for f in traceback.extract_tb(exc.__traceback__)[-4:]])
result.update(seconds=round(time.monotonic()-start,3),rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
print(json.dumps(result))
"""


def probe(binding):
    flags = reader.isolation()
    secret = flags.index(f'type=bind,src={reader.SECRET},dst=/run/secrets/dashboard_password,readonly')
    require(flags[secret-1] == '--mount', 'MOUNT_LAYOUT_CHANGED')
    del flags[secret-1:secret+1]
    require(flags.count('--mount') == 1 and f'type=bind,src={reader.SNAPSHOT},dst=/data,readonly' in flags,
            'DISPLAY_ONLY_REQUIRED')
    start = time.monotonic()
    response = reader.docker('run', '--rm', '--pull=never', '--network', 'none', *flags,
                             image, 'python', '-I', '-W', 'error', '-c', CHILD, json.dumps(binding),
                             allow_failure=True, timeout=70)
    result = {'exit': response.returncode, 'elapsed': round(time.monotonic()-start, 3)}
    if response.returncode == 0:
        data = json.loads(response.stdout)
        result.update({k: data[k] for k in ('phase', 'error', 'frames', 'seconds', 'rss_kib') if k in data})
    return result


def verify_account(plan):
    directory = folder / 'account-upgrade/upgrade'
    backup = daily.read(directory / 'backup.json')
    after = daily.read(directory / 'result.json')
    migration = stage.load(ROOT, 'paper-migration-check')
    with stage.load(ROOT, 'paper-account-upgrade').lease(stage.OWNER):
        require(backup['status'] == 'BACKUP_VERIFIED' and backup['source_identity'] == plan['source']
                and migration.identity(directory / 'backup') == backup['backup_identity']
                and migration.identity(Path(plan['backup'])) == plan['copy']
                and after['status'] == 'ACCOUNT_MIGRATED'
                and after['financial_history'] == after['runtime_configuration'] == 'UNCHANGED'
                and after['storage_profile'] == 'row-checkpoint-v1'
                and migration.identity(stage.OWNER) == after['source_identity_after'], 'ACCOUNT_REVIEW_REQUIRED')


def review(out):
    require(os.geteuid() == 0, 'ROOT_REQUIRED')
    stage.r3.require_volume()
    r = daily.read(folder / 'release.json')
    plan = daily.read(stage.HOME / 'ready.json')
    config = daily.read(daily.HOME / 'config.json')
    require(r['status'] == 'MIGRATION_REVIEW_REQUIRED' and r['failed_stage'] == r['stage'] == 'reader'
            and r['live_enabled'] is r['scheduler_resumed'] is False
            and r['release'] == config['release'] == stage.r3.PIN['release']
            and r['helper_release'] == config['helper_release'] == stage.r3.PIN['helper_release']
            and config['image_id'] == image and plan['offline'] == stage.host.digest(stage.r3.PIN)
            and daily.read(daily.HOME / 'paused.json') and daily.activation_pending(daily.HOME)
            and daily.read(daily.HOME / 'state.json')['attention'] == 'SESSION_STOPPED_REVIEW_REQUIRED',
            'PAUSED_READER_FAILURE_REQUIRED')
    out.update(step='ACCOUNT', activation_error=r.get('activation_error_class'), pause_and_review=True)
    daily.host.no_active_session()
    verify_account(plan)
    out.update(step='CONTAINERS', account_and_backups='MATCHED')
    old = plan['installation']['reader']
    for key, name in [('active',reader.ACTIVE), ('previous','trade-bot-dashboard-reader-'+old[:12]),
                      ('failed','trade-bot-dashboard-update-failed-'+image[7:19])]:
        item = reader.container(name, missing=True)
        out[key] = None if not item else {
            'original': item['Id'] == old, 'target_image': item['Image'] == image,
            'restarts': item['RestartCount'],
            **{k:item['State'][k] for k in ('Status','OOMKilled','ExitCode','StartedAt','FinishedAt')}}
    out['shadow_present'] = [reader.container(name, missing=True) is not None for name in reader.WORKERS]
    out['step'] = 'BINDING'
    binding = reader.binding()
    current = reader.container(reader.ACTIVE, missing=True)
    if current:
        reader.check_reader(current, frozen=False)
        out['same_command'] = current['Config']['Cmd'] == reader.reader_args(binding, 'serve')
    out['step'] = 'IMAGE'
    item, = json.loads(reader.docker('image','inspect',image).stdout)
    reader.artifact.check(item, r['release'], expected=image, qualification=True)
    out['step'] = 'ISOLATED_READER'
    out['probe'] = probe(binding)
    out['step'] = 'COMPLETE'


if __name__ == '__main__':
    result = {}
    try:
        require(os.geteuid() == 0, 'ROOT_REQUIRED')
        with stage.release_lock():
            review(result)
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, subprocess.SubprocessError) as error:
        result['error'] = type(error).__name__
    print(json.dumps(result, indent=2))
