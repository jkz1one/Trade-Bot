"""Inspect the December 28 handoff, repair its display or verify the paused daily helper."""
import argparse
import fcntl
import json
import os
import runpy
import subprocess
import time
from contextlib import contextmanager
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
        d.create_app(sys.argv[2],binding,key.name)
        result['phase']='INSPECT'
        report=d.inspect(sys.argv[2],binding)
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
    require(flags.count('--mount') == 1 and f'type=bind,src={reader.SNAPSHOT},dst={reader.destination()},readonly' in flags,
            'DISPLAY_ONLY_REQUIRED')
    start = time.monotonic()
    response = reader.docker('run', '--rm', '--pull=never', '--network', 'none', *flags,
                             image, 'python', '-I', '-W', 'error', '-c', CHILD, json.dumps(binding), reader.destination(),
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
    require(backup['status'] == 'BACKUP_VERIFIED' and backup['source_identity'] == plan['source']
            and migration.identity(directory / 'backup') == backup['backup_identity']
            and migration.identity(Path(plan['backup'])) == plan['copy']
            and after['status'] == 'ACCOUNT_MIGRATED'
            and after['financial_history'] == after['runtime_configuration'] == 'UNCHANGED'
            and after['storage_profile'] == 'row-checkpoint-v1'
            and migration.identity(stage.OWNER) == after['source_identity_after'], 'ACCOUNT_REVIEW_REQUIRED')


def inspect_host(out):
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
        out['legacy_path'] = reader.check_predecessor(current, binding)
    out['step'] = 'IMAGE'
    item, = json.loads(reader.docker('image','inspect',image).stdout)
    reader.artifact.check(item, r['release'], expected=image, qualification=True)
    return r, plan, config, current, binding


def held():
    daily.host.no_active_session()
    require(daily.read(daily.HOME / 'activation.json') == {
        'evidence_directory': str(folder), 'release': stage.r3.PIN['release'],
        'helper_release': stage.r3.PIN['helper_release'], 'reason': 'RELEASE_ACCOUNT_MIGRATION'}
        and daily.read(daily.HOME / 'paused.json')
        and daily.read(daily.HOME / 'state.json')['attention'] == 'SESSION_STOPPED_REVIEW_REQUIRED',
        'REVIEW_HOLDS_REQUIRED')
    for suffix in ('.timer', '.service'):
        state = stage.host.command(['systemctl', 'show', '--property=ActiveState', '--value', daily.UNIT + suffix])
        require(state == 'inactive', 'DAILY_NOT_QUIESCENT')


def installed(r, plan, config):
    # Historical authorization for this already migrated account. Never use
    # this record to install, clear activation, start the timer or start PAPER.
    expected = stage.r3.read(ROOT / 'docs/PAPER_INTRADAY_HOST_20261228.json')
    request = stage.HOME / 'request'
    approved = daily.read(request / 'approved.json')
    artifact = r['qualified_artifact']
    require(daily.read(request / 'result.json') == expected['installation']
            and plan['admin'] == expected['admin'] and approved['plan'] == stage.host.digest(plan)
            and approved['report'] == expected['gate']
            and artifact['release_gate_evidence'] == config['release_evidence'] == expected['gate']['evidence_directory']
            and artifact['image_id'] == image and r['activation_error_class'] == 'ReleaseStageFailed'
            and r['operation'] == 'deploy' and r['account_reset'] is r['timer_restored'] is False
            and r['activation_paused'] is r['migration_attempted'] is True, 'APPROVED_HANDOFF_CHANGED')
    root = stage.r3.CHECKOUT
    helper = stage.admin.source_identity(root)
    require(helper == config['helper_release']
            and stage.load(ROOT, 'paper-image-check').helper_binding(root, helper) == config['helper_binding'],
            'INSTALLED_HELPER_CHANGED')
    for name, body in daily.units(root).items():
        unit = daily.UNIT_HOME / name
        require(not unit.is_symlink() and unit.read_text() == body, 'MANAGED_UNIT_CHANGED')
    for name in ('runtime.json', 'policy.json', 'schemas.json', 'manifest.json'):
        path = daily.host.STATE / 'config' / name
        daily.private(path)
        require(stage.admin.recovery.sha(path) == plan['installation']['inputs'][name], 'ENROLLMENT_CHANGED')
    last = r['stages'][-1]
    snapshot = last['result']
    require(last['step'] == 'migrated-snapshot' and snapshot['status'] == 'PUBLISHED'
            and snapshot['source_modified'] is snapshot['live_enabled'] is False
            and snapshot['held_plays'] == 0, 'MIGRATED_SNAPSHOT_REQUIRED')
    return snapshot


def enrolled_scope():
    settings = daily.read(stage.OWNER / 'runtime.json')
    families = settings['stock_policy']['family_priority']
    require(settings['limits']['mode'] == 'PAPER' and families
            and set(families) <= {'DEGEN', 'SWING', 'SCOPE'}, 'PAPER_SETTINGS_REQUIRED')
    return {'families': families, 'degen_spy_qqq': sorted(settings['setup']['symbols']) == ['QQQ', 'SPY'],
            'swing_options': bool(settings.get('swing_policy')), 'scope': bool(settings.get('scope_policy')),
            'swing_stock': bool(settings['stock_policy'].get('swing'))}


def repair(out, r, plan, config, current, binding):
    out['step'] = 'APPROVED_HANDOFF'
    held()
    snapshot = installed(r, plan, config)
    require(current and out['legacy_path'] and current['Id'] == plan['installation']['reader']
            and current['Image'] != image and current['RestartCount'] == 0
            and not current['State']['OOMKilled'] and current['State']['Status'] == 'running'
            and out['previous'] is out['failed'] is None and all(out['shadow_present'])
            and snapshot['binding_sha256'] == reader.digest(binding), 'ORIGINAL_READER_REQUIRED')
    out['enrollment'] = enrolled_scope()
    workers = reader.workers()
    recovery = {'prior': reader.identity(current), 'image': image, 'binding': binding,
                'workers': workers, 'snapshot': snapshot}
    # Keep the historical failure and both holds intact. A lost acknowledgment
    # leaves a durable claim and cannot dispatch a second switch.
    admin = stage.admin.source_identity(ROOT)
    target = stage.HOME / 'reader-repair'
    target.mkdir(mode=0o700)
    stage.sync_directory(stage.HOME)
    daily.save(target / 'claim.json', {'admin': admin, 'image': image,
               'original': current['Id'], 'workers': workers, 'release_sha256': reader.digest(r)})
    out['step'] = 'READER_UPDATE'
    result = reader.update_reader(r['release'], recovery=recovery)
    out['step'] = 'VERIFY'
    held()
    require(result['status'] == 'DASHBOARD_READER_UPDATED' and reader.workers() == workers
            and daily.read(daily.HOME / 'config.json') == config
            and daily.read(folder / 'release.json') == r, 'POST_SWITCH_REVIEW_REQUIRED')
    out.update(status='DASHBOARD_READER_UPDATED', step='COMPLETE', original_retained=True,
               authenticated=True, snapshot='STOPPED_RECORDS', workers_unchanged=True,
               activation_hold=True, scheduler_resumed=False, live_enabled=False)
    daily.save(target / 'result.json', {'reader': result['reader'], 'previous': result['previous'],
               'report': out})


@contextmanager
def existing_lock(path):
    daily.private(path)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def confirm_repair(inputs, state):
    r, plan, config, current, binding = inputs
    snapshot = installed(r, plan, config)
    prior = plan['installation']['reader']
    saved = stage.HOME / 'reader-repair'
    claim = daily.read(saved / 'claim.json')
    result = daily.read(saved / 'result.json')
    expected = stage.r3.read(ROOT / 'docs/PAPER_INTRADAY_HOST_20261228.json')['reader_repair']
    require(claim == {'admin': expected['admin'], 'image': image, 'original': prior,
                      'workers': reader.workers(), 'release_sha256': reader.digest(r)}
            and all(result['report'][k] == v for k, v in expected['report'].items())
            and result['report']['enrollment'] == enrolled_scope()
            and result['previous'] == 'trade-bot-dashboard-reader-' + prior[:12]
            and state['previous']['original'] and state['previous']['Status'] == 'exited'
            and state['failed'] is None and state['legacy_path'] is False
            and current['Id'] == result['reader'] and current['Image'] == image
            and current['Config']['Labels']['trade-bot.reader-predecessor'] == prior
            and reader.digest(binding) == snapshot['binding_sha256'], 'REPAIRED_READER_CHANGED')
    reader.wait_ready('operations', expected_restarts=0)
    return snapshot, claim


def retained_catalog(r, plan, output):
    # Reuse signed-off inputs for offline proposal only. The old pre-migration
    # account identity is no longer current and cannot authorize an install.
    artifact = r['qualified_artifact']
    gate = stage.load(ROOT, 'paper-release-gate')
    proof = gate.read(Path(artifact['release_gate_evidence']) / 'gate.json')
    bundle = proof['bundle']
    require(proof['status'] == gate.PASSED and proof['bundle_sha256'] == stage.host.digest(bundle)
            and bundle['migration_source_identity'] == plan['source']
            and bundle['series_evidence'] == plan['series']
            and bundle['provider_evidence'] == artifact['provider_evidence']
            and bundle['target_session'] == artifact['target_session'] == stage.r3.SESSION,
            'HISTORICAL_GATE_CHANGED')
    provider = gate.verified_provider(Path(artifact['provider_evidence']), helper_root=stage.r3.CHECKOUT,
                                      runtime_root=stage.RUNTIME, require_current=False)
    require(stage.host.digest(provider) == bundle['provider_receipt_sha256']
            and provider['image_id'] == image and provider['target_session'] == stage.r3.SESSION,
            'HISTORICAL_PROVIDER_CHANGED')
    path = output / 'proposal/policy.json'
    report = daily.host.run(argparse.Namespace(operation='prepare-session', target_session=stage.r3.SESSION,
                            capture_directory=provider['catalog'], next_policy=str(path),
                            observed_swing_history=False), r['release'])
    policy = daily.read(path)
    daily.require_degen_catalog(daily.read(stage.OWNER / 'runtime.json'), policy, stage.r3.SESSION)
    original = daily.read(Path(provider['inputs']) / 'report.json')
    require(report['live_enabled'] is False and report['target_session'] == stage.r3.SESSION
            and report['capture_hashes'] == original['catalog_capture_hashes']
            and report['option_candidates'] == original['option_candidates']
            and original['option_candidates'] == [i['instrument_id'] for i in policy['candidates']],
            'HISTORICAL_CATALOG_CHANGED')
    return len(policy['candidates'])


def qualify_daily(out):
    """Qualify the staged controller only. Never write installed state or lift a hold."""
    out.update(step='HANDOFF', scheduler_resumed=False, live_enabled=False)
    held()
    admin = stage.admin.source_identity(ROOT)
    output = stage.HOME / 'daily-review'
    require(not os.path.lexists(output), 'RETAINED_DAILY_REVIEW_EXISTS')
    upgrade = stage.load(ROOT, 'paper-account-upgrade')
    with upgrade.lease(stage.OWNER):
        state = {}
        inputs = inspect_host(state)
        r, plan, config, current, _ = inputs
        out.update(step='READER')
        snapshot, claim = confirm_repair(inputs, state)
        out.update(step='REPORTER', reader='REPAIR_VERIFIED', account_and_backups='MATCHED')
        output.mkdir(mode=0o700)
        stage.sync_directory(stage.HOME)
        daily.save(output / 'claim.json', {'helper': admin, 'repair': claim, 'config': stage.host.digest(config)})
        reporter = stage.load(ROOT, 'paper-session-report')
        out['reporter'] = reporter.verify_stopped_display(image, reader.destination(), snapshot)
        out['step'] = 'CATALOG'
        require(daily.host.image(r['release']) == image, 'PINNED_IMAGE_REQUIRED')
        out['retained_degen_contracts'] = retained_catalog(r, plan, output)
        out['step'] = 'DAILY_INFO'
        info = daily.host.run(argparse.Namespace(operation='daily-info'), r['release'])
        require(info['status'] == 'DAILY_INFO' and not info['automatic_catalog_blockers']
                and info['receipt'] is None and info['owner_state'] == r['retained_timeout_review']
                and all(info[k] is False for k in ('live_enabled', 'provider_calls', 'state_modified')),
                'STOPPED_DAILY_REVIEW_REQUIRED')

    # The stopped reporter takes its own exclusive owner lease. Preserve the
    # saved November report by giving this audit a separate private directory.
    out['step'] = 'TIMEOUT_REVIEW'
    backend = daily.Backend({'release': r['release'], 'image_id': image}, home=output)
    reviewed = daily.review_timeout(daily.read(daily.HOME / 'state.json'), backend, info, stage.TIMEOUT_RUN)
    require(reviewed == r['retained_timeout_review'], 'SAVED_TIMEOUT_CHANGED')
    out.update(step='IMAGE_CHECK', timeout_review='MATCHED')
    checker = stage.load(ROOT, 'paper-image-check')
    checked = checker.start(plan['series'], stage.RUNTIME, stage.r3.CHECKOUT)
    require(checked['status'] == 'IMAGE_CHECK_PASSED' and checked['helper_release'] == admin
            and checked['release'] == r['release'] and checked['image_id'] == image,
            'STAGED_HELPER_IMAGE_CHANGED')
    # Exercise the candidate controller in its own clean checkout. The old
    # release gate is never attached to the staged helper.
    out['step'] = 'RECHECK'
    staged = daily.Backend({k: checked[k] for k in ('release', 'image_id', 'helper_release', 'helper_binding')},
                           home=daily.HOME)
    staged.verify()
    with upgrade.lease(stage.OWNER):
        held()
        verify_account(plan)
        require(not staged.enabled() and daily.read(daily.HOME / 'config.json') == config
                and daily.read(folder / 'release.json') == r and reader.workers() == claim['workers']
                and reader.identity(current) == reader.identity(reader.container(reader.ACTIVE))
                and installed(r, plan, config) == snapshot,
                'DAILY_REVIEW_INPUTS_CHANGED')
        result = dict(out, status='PAUSED_DAILY_CHECKS_PASSED', step='COMPLETE', helper=admin,
                      image_check=checked['status'], strategy='DEGEN', symbols=['SPY', 'QQQ'],
                      installed_helper_changed=False, activation_hold=True, provider_calls=0, trading_ready=False)
        daily.save(output / 'result.json', {'summary': result, 'image_evidence': checked['evidence_directory'],
                   'image_receipt_sha256': stage.host.digest(checked), 'reviewed_at': daily.stamp().isoformat()})
        out.update(result)


def run(out, *, replace=False, qualify=False):
    require(os.geteuid() == 0, 'ROOT_REQUIRED')
    stage.private(stage.HOME, True)
    with (stage.release_lock(), existing_lock(daily.HOME / 'controller.lock'),
          existing_lock(daily.host.LOCK), reader.operation_lock()):
        if qualify:
            return qualify_daily(out)
        with stage.load(ROOT, 'paper-account-upgrade').lease(stage.OWNER):
            return inspect_or_repair(out, replace)


def inspect_or_repair(out, replace):
    if replace and os.path.lexists(stage.HOME / 'reader-repair'):
        out.update(status='ALREADY_CLAIMED', step='REVIEW_RECEIPT')
        return
    inputs = inspect_host(out)
    if replace:
        reader.handle_interrupts()
        repair(out, *inputs)
    else:
        out['step'] = 'ISOLATED_READER'
        out['probe'] = probe(inputs[-1])
        out['step'] = 'COMPLETE'


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument('--repair-reader', action='store_true')
    actions.add_argument('--qualify-daily', action='store_true')
    args = parser.parse_args()
    result = {'step': 'LOCKS'}
    try:
        if args.qualify_daily:
            os.chdir(ROOT)
            os.umask(0o077)
            os.environ[reader.artifact.PIN_ENV] = image
            os.environ[reader.artifact.RUNTIME_ENV] = stage.r3.PIN['release']
        run(result, replace=args.repair_reader, qualify=args.qualify_daily)
    except (OSError, ValueError, RuntimeError, KeyError, TypeError, IndexError, subprocess.SubprocessError) as error:
        result.update(status='BLOCKED', error=type(error).__name__)
        if isinstance(error, ValueError) and str(error).isascii() and str(error).replace('_', '').isalpha() and str(error).isupper():
            result['reason'] = str(error)[:80]
    if args.qualify_daily:
        print('PAPER_DAILY ' + json.dumps(result), flush=True)
        raise SystemExit(0 if result.get('status') == 'PAUSED_DAILY_CHECKS_PASSED' else 2)
    if args.repair_reader:
        print('PAPER_READER ' + json.dumps({k: v for k, v in result.items()
              if k not in ('active', 'previous', 'failed', 'shadow_present', 'legacy_path')}), flush=True)
        raise SystemExit(0 if result.get('status') == 'DASHBOARD_READER_UPDATED' else 2)
    print(json.dumps(result, indent=2))
