#!/usr/bin/env python3
"""Check real inputs using the independently qualified immutable runtime image.

Run from a separate candidate worktree. No account reset, enrollment, worker
launch, scheduler resume or retry reset is performed. Receipts survive failure.
"""
import argparse
import fcntl
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import tempfile
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('release_daily', ROOT/'scripts/paper-daily.py')
daily = importlib.util.module_from_spec(spec)
spec.loader.exec_module(daily)
TIMER = daily.UNIT + '.timer'
SERVICE = daily.UNIT + '.service'
spec = importlib.util.spec_from_file_location('release_soak', ROOT/'scripts/paper-soak-host.py')
soak = importlib.util.module_from_spec(spec)
spec.loader.exec_module(soak)


class ReleaseStageFailed(ValueError):
    def __init__(self, detail):
        super().__init__('RELEASE_STAGE_FAILED')
        self.detail = detail


def command(args, *, cwd=ROOT, timeout=60, check=True, env=None):
    return subprocess.run(args, cwd=cwd, text=True, capture_output=True, timeout=timeout, check=check, env=env)


def git(root, *args):
    return command(['git', *args], cwd=root).stdout.strip()


def structured(root, script, args, expected, *, timeout=300, image_id=None, runtime_release=None):
    env = dict(os.environ)
    env.pop(soak.artifact.PIN_ENV, None)
    env.pop('TRADE_BOT_RUNTIME_RELEASE', None)
    if image_id is not None:
        env[soak.artifact.PIN_ENV] = image_id
    if runtime_release is not None:
        if image_id is None:
            raise ValueError('PINNED_RUNTIME_IMAGE_REQUIRED')
        env['TRADE_BOT_RUNTIME_RELEASE'] = runtime_release
    output = command(['python3', str(root/'scripts'/script), *args], cwd=root, timeout=timeout, check=False, env=env)
    if len(output.stdout) + len(output.stderr) > 1024*1024:
        raise ValueError('RELEASE_REPORT_BOUND')
    result = None
    for raw in (output.stdout, output.stderr):
        for line in raw.splitlines():
            try:
                value = json.loads(line)
                if isinstance(value, dict) and 'status' in value:
                    result = value
            except ValueError:
                pass
    if output.returncode or result is None or result.get('status') not in expected:
        raise ReleaseStageFailed(daily.step_failure(daily.starter.StepFailed(
            'release', step=args[0], report=result)))
    return result


@contextmanager
def quiesce(checkout, record, persist):
    active = command(['systemctl', 'is-active', '--quiet', TIMER], check=False).returncode == 0
    record['timer_was_active'] = active
    restore = True
    try:
        command(['systemctl', 'stop', TIMER])
        deadline = time.monotonic() + 60
        while command(['systemctl', 'show', '-p', 'ActiveState', '--value', SERVICE]).stdout.strip() not in {'inactive', 'failed'}:
            if time.monotonic() >= deadline:
                raise ValueError('CONTROLLER_STILL_BUSY')
            time.sleep(1)
        daily.host.no_active_session()
        yield
        restore = record.get('status') != 'ROLLBACK_FAILED' and not record.get('activation_paused')
    finally:
        if record.get('status') == 'ROLLBACK_FAILED' or record.get('activation_paused'):
            restore = False
        if active and restore:
            command(['systemctl', 'start', TIMER])
        record['timer_restored'] = active and restore
        persist()


def qualified_image(evidence, release, *, deploy, runtime_root=None, release_evidence=None):
    """No Docker rebuild, tag write, provider read or scheduler mutation here."""
    if evidence is None:
        raise ValueError('QUALIFIED_RUNTIME_EVIDENCE_REQUIRED')
    runtime_root = ROOT if runtime_root is None else runtime_root
    evidence = Path(evidence).resolve(strict=True)
    receipt = json.loads((evidence / 'host.json').read_text())
    if (receipt.get('version') != 'paper-soak-host-v4'
            or receipt.get('artifact_kind') != soak.artifact.KIND
            or receipt.get('release') != release
            or receipt.get('artifact_inputs_sha256') != soak.artifact_inputs(runtime_root, kind=soak.artifact.KIND)
            or receipt.get('resources') != soak.resources.limits(soak.resources.PAPER)
            or receipt.get('profile') != 'entry-repeat'
            or soak.status(evidence)['status'] != 'ENTRY_SERIES_PASSED'):
        raise ValueError('VERIFIED_MATCHING_RUNTIME_SERIES_REQUIRED')
    soak.bound_manifest(evidence, receipt)
    soak.inspect_image(receipt)
    result = {'status': 'QUALIFIED_IMAGE_REUSED', 'image_id': receipt['image_id'],
              'evidence_directory': str(evidence), 'qualification_sha256': receipt['qualification_sha256']}
    if deploy:
        result.update(verified_release_gate(release_evidence, runtime_root, release, receipt['image_id'], evidence))
    return result


def release_gate():
    spec = importlib.util.spec_from_file_location('release_gate', ROOT / 'scripts/paper-release-gate.py')
    gate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gate)
    return gate


def verified_release_gate(evidence, runtime_root, release, image_id, series):
    """A full stopped evidence chain permits installation while remaining paused."""
    if evidence is None:
        raise ValueError('PAPER_RELEASE_GATES_REQUIRED')
    checked = release_gate().verify(Path(evidence), helper_root=ROOT, runtime_root=runtime_root,
                                   require_current_provider=True)
    if (checked.get('release') != release or checked.get('image_id') != image_id
            or Path(checked['series_evidence']).resolve(strict=True) != series
            or checked.get('helper_release') != git(ROOT, 'rev-parse', 'HEAD')
            or checked.get('paused_installation_only') is not True):
        raise ValueError('MATCHING_PAPER_RELEASE_GATES_REQUIRED')
    return {'release_gate_evidence': str(Path(evidence).resolve(strict=True)),
            'helper_release': checked['helper_release'],
            'image_evidence': checked['image_evidence'],
            'migration_evidence': checked['migration_evidence'],
            'provider_evidence': checked['provider_evidence'],
            'target_session': checked['target_session'],
            'storage_profile': 'row-checkpoint-v1'}


def migration_expectation(evidence, artifact):
    """Bind the original account to the successful read-only rehearsal."""
    if evidence is None:
        raise ValueError('MIGRATION_REHEARSAL_REQUIRED')
    evidence = Path(evidence).resolve(strict=True)
    if artifact.get('storage_profile') == 'row-checkpoint-v1':
        spec = importlib.util.spec_from_file_location('release_migration', ROOT / 'scripts/paper-migration-check.py')
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        record = migration.verify(evidence, image_id=artifact['image_id'],
                                  series_evidence=Path(artifact['evidence_directory']),
                                  storage_profile=artifact['storage_profile'])
        return {name: record['result'][name] for name in
                ('source_identity', 'history', 'migration', 'storage_profile', 'migrations', 'storage')}
    record = json.loads((evidence / 'check.json').read_text())
    result = record.get('result') or {}
    if (record.get('version') != 'paper-migration-check-host-v1'
            or record.get('status') != 'MIGRATION_REHEARSAL_PASSED'
            or record.get('image_id') != artifact['image_id']
            or Path(record['source_qualification']).resolve() != Path(artifact['evidence_directory']).resolve()
            or record.get('source_mount') != 'READ_ONLY'
            or record.get('resource_contract') != soak.resources.limits(soak.resources.PAPER)
            or record.get('restart_count') != 0
            or record.get('worker', {}).get('Status') != 'exited'
            or record['worker'].get('ExitCode') != 0 or record['worker'].get('OOMKilled') is not False
            or record.get('probe_sha256') != hashlib.sha256((evidence / 'probe.py').read_bytes()).hexdigest()
            or result.get('status') != 'MIGRATION_REHEARSAL_PASSED' or result.get('source_modified') is not False
            or result.get('financial_history') != 'UNCHANGED' or result.get('runtime_configuration') != 'UNCHANGED'
            or result.get('publication', {}).get('status') != 'PUBLISHED'):
        raise ValueError('MATCHING_MIGRATION_REHEARSAL_REQUIRED')
    return {name: result[name] for name in ('source_identity', 'history', 'migration')}


def migrate_account(folder, artifact, expected):
    """No auth/network; actual application migration comes from the pinned image."""
    source = daily.host.STATE / 'owner'
    data = folder / 'account-upgrade'
    data.mkdir(mode=0o700)
    daily.save(data / 'expected.json', expected)
    scripts = ('paper-account-upgrade.py', 'paper-migration-check.py')
    for name in scripts:
        with (data / name).open('xb') as stream:
            stream.write((ROOT / 'scripts' / name).read_bytes())
            stream.flush()
            os.fsync(stream.fileno())
    receipt = json.loads((Path(artifact['evidence_directory']) / 'host.json').read_text())
    args = soak.create_args(folder.name + '-migration', receipt['release'], artifact['image_id'], data,
                            profile='entry', resource_profile=soak.resources.PAPER, artifact_kind=soak.artifact.KIND)
    args = args[:args.index(artifact['image_id'])]
    args += ['--mount', f'type=bind,src={source},dst=/owner']
    for name in scripts:
        args += ['--mount', f'type=bind,src={data / name},dst=/{name},readonly']
    args += ['--mount', f'type=bind,src={data / "expected.json"},dst=/expected.json,readonly',
             artifact['image_id'], '-I', '-W', 'error', '/paper-account-upgrade.py', 'child',
             '--source', '/owner', '--output', '/evidence/upgrade', '--expected', '/expected.json']
    container = None
    try:
        container = command(args).stdout.strip()
        if not re.fullmatch('[a-f0-9]{64}', container):
            raise ValueError('NEW_MIGRATION_CONTAINER_REQUIRED')
        daily.save(data / 'container.json', {'container_id': container, 'image_id': artifact['image_id'],
                   'scripts': {name: hashlib.sha256((data / name).read_bytes()).hexdigest() for name in scripts}})
        with (data / 'worker.log').open('x') as log:
            completed = subprocess.run(['docker', 'start', '--attach', container],
                stdout=log, stderr=subprocess.STDOUT, timeout=180, check=False)
        item, = json.loads(command(['docker', 'container', 'inspect', container]).stdout)
        result = daily.read(data / 'upgrade/result.json', {})
        if (completed.returncode != 0 or item['Id'] != container or item['Image'] != artifact['image_id']
                or item['State']['Status'] != 'exited' or item['State']['ExitCode'] != 0
                or item['State']['OOMKilled'] is not False or item['RestartCount'] != 0
                or result.get('status') != 'ACCOUNT_MIGRATED'):
            raise ValueError('ACCOUNT_MIGRATION_REVIEW_REQUIRED')
        return {**result, 'host_backup_directory': str(data / 'upgrade/backup')}
    finally:
        if container and re.fullmatch('[a-f0-9]{64}', container):
            command(['docker', 'stop', '--time', '5', container], check=False)


def clear_activation_hold():
    """Only a completed paused handoff or pre-migration rollback releases it."""
    path = daily.HOME / 'activation.json'
    retained = daily.read(path)
    try:
        path.unlink()
        fd = os.open(daily.HOME, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    except OSError:
        # A failed durability acknowledgement is a review outcome. Keep the
        # activation interlock even when unlink succeeded before fsync failed.
        daily.save(path, retained)
        raise


def execute(checkout, *, deploy=False, output=None, qualification=None, migration_evidence=None,
            runtime_root=None, after_read_timeout=None, release_evidence=None):
    checkout = Path(checkout).resolve()
    if checkout == ROOT.resolve() or not checkout.is_dir():
        raise ValueError('SEPARATE_INSTALLED_CHECKOUT_REQUIRED')
    runtime_root = ROOT if runtime_root is None else Path(runtime_root).resolve(strict=True)
    if runtime_root == checkout:
        raise ValueError('SEPARATE_CANDIDATE_RUNTIME_REQUIRED')
    if (git(ROOT, 'status', '--porcelain') or git(checkout, 'status', '--porcelain')
            or git(runtime_root, 'status', '--porcelain')):
        raise ValueError('CLEAN_RELEASE_CHECKOUT_REQUIRED')
    release, prior = git(runtime_root, 'rev-parse', 'HEAD'), git(checkout, 'rev-parse', 'HEAD')
    if not re.fullmatch('[a-f0-9]{40}', release) or not re.fullmatch('[a-f0-9]{40}', prior):
        raise ValueError('PINNED_RELEASE_REQUIRED')
    helper_release = git(ROOT, 'rev-parse', 'HEAD')
    git(checkout, 'merge-base', '--is-ancestor', prior, helper_release if deploy else release)
    if deploy:
        git(ROOT, 'merge-base', '--is-ancestor', release, helper_release)
    git(ROOT, 'merge-base', '--is-ancestor', release, 'origin/slice2/robinhood-read-shadow')
    artifact = qualified_image(qualification, release, deploy=deploy, runtime_root=runtime_root,
                               release_evidence=release_evidence)
    if deploy:
        bound_migration = artifact.get('migration_evidence')
        if bound_migration is None:
            raise ValueError('PAPER_RELEASE_GATES_REQUIRED')
        if migration_evidence is not None and Path(migration_evidence).resolve() != Path(bound_migration).resolve():
            raise ValueError('MATCHING_MIGRATION_REHEARSAL_REQUIRED')
        migration_evidence = Path(bound_migration)
    expected_migration = migration_expectation(migration_evidence, artifact) if deploy else None
    if command(['docker', 'ps', '--filter', 'label=' + soak.LABEL, '--format', '{{.ID}}']).stdout.strip():
        raise ValueError('OFFLINE_QUALIFICATION_STILL_RUNNING')
    folder = Path(tempfile.mkdtemp(prefix='trade-bot-release-', dir='/root')) if output is None else Path(output)
    if output is not None:
        folder.mkdir(mode=0o700)
    record = {'version': 'paper-release-v3', 'release': release, 'prior_release': prior,
              'helper_release': artifact.get('helper_release'),
              'qualified_artifact': artifact,
              'operation': 'deploy' if deploy else 'preflight', 'status': 'CHECKING',
              'started_at': datetime.now(UTC).isoformat(), 'stages': [],
              'live_enabled': False, 'scheduler_resumed': False, 'account_reset': False}
    def persist():
        daily.save(folder/'release.json', record)
    def step(name, root, script, args, expected, timeout=300, *, image_id=None, runtime_release=None):
        record['stage'] = name
        persist()
        try:
            result = structured(root, script, args, set(expected), timeout=timeout,
                                image_id=image_id or artifact['image_id'],
                                runtime_release=runtime_release or (release if image_id is None else None))
        except ReleaseStageFailed as exc:
            record['last_failure'] = exc.detail
            persist()
            raise
        record['stages'].append({'step': name, 'result': result})
        persist()
        return result
    persist()
    try:
        with quiesce(checkout, record, persist):
            record['stages'].append({'step': 'reuse-image', 'result': artifact})
            info = step('daily-info', runtime_root, 'connected-session-host.py', ['daily-info'], ['DAILY_INFO'])
            normal = (info.get('start_blockers') == []
                      and (info.get('owner_state') or {}).get('runtime_status') == 'STOPPED'
                      and (info.get('owner_state') or {}).get('halt_reason') == 'OPTION_RUNTIME_STOPPED')
            if (info.get('automatic_catalog_blockers') != [] or info.get('live_enabled') is not False
                    or not (normal or (after_read_timeout and daily.timeout_owner(info)))):
                raise ValueError('CANDIDATE_OWNER_BLOCKED')
            if after_read_timeout:
                record['retained_timeout_review'] = daily.review_timeout(
                    daily.read(daily.HOME / 'state.json', {}),
                    daily.Backend({'release': release, 'image_id': artifact['image_id']}, home=daily.HOME),
                    info, after_read_timeout)
                persist()
            target = info['target_session']
            if deploy and target != artifact['target_session']:
                raise ValueError('MATCHING_PROVIDER_SESSION_REQUIRED')
            record['target_session'] = target
            dates = [target]
            if info.get('swing_history_enrolled'):
                dates.append(info['swing_expiration'])
            for day in dict.fromkeys(dates):
                if deploy and day == target:
                    # The aggregate has already reverified this target's raw
                    # catalog and input captures. Do not make them twice.
                    continue
                step('capture-' + day, runtime_root, 'connected-session-host.py', ['capture-session', '--target-session', day], ['CATALOG_CAPTURED'])
            snapshot = step('snapshot', runtime_root, 'connected-session-host.py', ['recover-snapshot'], ['PUBLISHED'])
            if snapshot.get('source_modified') is not False or snapshot.get('held_plays') != 0:
                raise ValueError('CANDIDATE_ACCOUNT_CHECK_FAILED')
            after = step('owner-recheck', runtime_root, 'connected-session-host.py', ['daily-info'], ['DAILY_INFO'])
            if (after.get('owner_state') != info.get('owner_state') or after.get('start_blockers') != info.get('start_blockers')
                    or after.get('target_session') != target
                    or after.get('swing_expiration') != info.get('swing_expiration')):
                raise ValueError('CANDIDATE_OWNER_CHANGED')
            record.update(status='CANDIDATE_READ_CHECKED', image_id=artifact['image_id'],
                          connected_health='UNVERIFIED', account_source_modified=False)
            persist()
            if deploy:
                if git(checkout, 'rev-parse', 'HEAD') != prior or git(checkout, 'status', '--porcelain'):
                    raise ValueError('INSTALLED_CHECKOUT_CHANGED')
                repeated = verified_release_gate(release_evidence, runtime_root, release,
                                                  artifact['image_id'], Path(artifact['evidence_directory']))
                if any(artifact.get(key) != value for key, value in repeated.items()):
                    raise ValueError('RELEASE_GATES_CHANGED_BEFORE_INSTALL')
                record['stage'] = 'activate'
                persist()
                original_config = daily.read(daily.HOME/'config.json')
                if not original_config or original_config.get('helper_release', original_config.get('release')) != prior:
                    raise ValueError('PRIOR_INSTALLED_RELEASE_MISMATCH')
                unit_files = {daily.UNIT_HOME/name: (daily.UNIT_HOME/name).read_bytes()
                              for name in daily.units(checkout)}
                if any(not raw.startswith(daily.MARKER.encode()) for raw in unit_files.values()):
                    raise ValueError('UNMANAGED_SYSTEMD_UNIT')
                daily.save(folder / 'previous-installation.json', {
                    'release': prior, 'config': original_config,
                    'units': {path.name: raw.decode() for path, raw in unit_files.items()},
                    'pause': daily.read(daily.HOME / 'paused.json'),
                    'state': daily.read(daily.HOME / 'state.json'),
                    'automatic_account_restore': False})
                # A stopped but enabled timer can restart after reboot. Keep an
                # application-level pause durable before changing code or format.
                record['activation_paused'] = True
                persist()
                daily.save(daily.HOME / 'activation.json', {'evidence_directory': str(folder),
                           'release': release, 'helper_release': artifact['helper_release'],
                           'reason': 'RELEASE_ACCOUNT_MIGRATION'})
                if not (daily.HOME / 'paused.json').exists():
                    daily.save(daily.HOME / 'paused.json', {'requested_at': datetime.now(UTC).isoformat(),
                               'reason': 'RELEASE_ACCOUNT_MIGRATION', 'evidence_directory': str(folder)})
                try:
                    command(['docker', 'tag', artifact['image_id'], 'trade-bot-dashboard:' + release])
                    git(checkout, 'switch', '--detach', artifact['helper_release'])
                    result = step('install', checkout, 'paper-daily.py',
                                  ['install', '--keep-timer-stopped', '--runtime-release', release,
                                   '--image-id', artifact['image_id'], '--image-evidence', artifact['image_evidence'],
                                   '--release-evidence', artifact['release_gate_evidence']],
                                  ['DAILY_SCHEDULE_INSTALLED'])
                    if (result.get('release') != release or result.get('image_id') != artifact['image_id']
                            or result.get('helper_release') != artifact['helper_release']):
                        raise ValueError('INSTALLED_RELEASE_IDENTITY_CHANGED')
                    lock_fd = os.open(daily.HOME / 'controller.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
                    with os.fdopen(lock_fd, 'a') as lock:
                        daily.private(daily.HOME / 'controller.lock')
                        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        if not (daily.HOME / 'paused.json').exists():
                            raise ValueError('DURABLE_MIGRATION_PAUSE_REQUIRED')
                        daily.host.no_active_session()
                        # Persist before invoking a child: a lost response may
                        # conceal a committed migration. Never restore old code.
                        record.update(stage='migrate-account', migration_attempted=True,
                                      account_source_modified=None)
                        persist()
                        migration = migrate_account(folder, artifact, expected_migration)
                        record['account_source_modified'] = any(stage.get('status') == 'MIGRATED' for stage in
                            migration.get('migrations', {'telemetry': migration['migration']}).values())
                        record['stages'].append({'step': 'migrate-account', 'result': migration})
                        persist()
                        migrated_info = step('migrated-owner', ROOT, 'connected-session-host.py',
                                             ['daily-info'], ['DAILY_INFO'])
                        if migrated_info.get('owner_state') != info['owner_state']:
                            raise ValueError('MIGRATION_OWNER_REVIEW_CHANGED')
                        if (migrated_info.get('start_blockers') != info.get('start_blockers')
                                or migrated_info.get('automatic_catalog_blockers') != []
                                or migrated_info.get('live_enabled') is not False):
                            raise ValueError('MIGRATION_OWNER_REVIEW_CHANGED')
                        if after_read_timeout:
                            checked = daily.review_timeout(daily.read(daily.HOME / 'state.json', {}),
                                daily.Backend({'release': release, 'image_id': artifact['image_id']}, home=daily.HOME),
                                migrated_info, after_read_timeout)
                            if checked != record['retained_timeout_review']:
                                raise ValueError('MIGRATION_TIMEOUT_REVIEW_CHANGED')
                        display = step('migrated-snapshot', ROOT, 'connected-session-host.py',
                                       ['recover-snapshot'], ['PUBLISHED'])
                        if display.get('source_modified') is not False or display.get('held_plays') != 0:
                            raise ValueError('MIGRATED_ACCOUNT_CHECK_FAILED')
                    step('reader', checkout, 'connected-dashboard-host.py',
                         ['update-reader', '--snapshot-name', 'connected-price-options-v1'],
                         ['DASHBOARD_READER_UPDATED', 'DASHBOARD_READER_CURRENT'])
                    record['status'] = 'RELEASE_INSTALLED_PAUSED'
                    persist()
                    clear_activation_hold()
                except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError) as exc:
                    if not (daily.HOME / 'activation.json').exists():
                        daily.save(daily.HOME / 'activation.json', {'evidence_directory': str(folder),
                                   'release': release, 'helper_release': artifact['helper_release'],
                                   'reason': 'RELEASE_ACTIVATION_REVIEW_REQUIRED'})
                    if not (daily.HOME / 'paused.json').exists():
                        daily.save(daily.HOME / 'paused.json', {'requested_at': datetime.now(UTC).isoformat(),
                                   'reason': 'RELEASE_ACTIVATION_REVIEW_REQUIRED', 'evidence_directory': str(folder)})
                    record['activation_error_class'] = type(exc).__name__
                    record['failed_stage'] = record.get('stage')
                    if record.get('migration_attempted'):
                        record['status'] = 'MIGRATION_REVIEW_REQUIRED'
                        record['finished_at'] = datetime.now(UTC).isoformat()
                        persist()
                        return {'status': record['status'], 'release': release, 'stage': record.get('stage'),
                                'evidence_directory': str(folder), 'live_enabled': False,
                                'scheduler_resumed': False, 'paused': True,
                                'failed_stage': record.get('failed_stage')}
                    try:
                        # Roll back while the timer is still stopped. Running the
                        # older installer would start it midway through rollback.
                        git(checkout, 'switch', '--detach', prior)
                        daily.save(daily.HOME/'config.json', original_config)
                        for path, raw in unit_files.items():
                            fd, temporary = tempfile.mkstemp(prefix='.paper-unit-', dir=path.parent)
                            with os.fdopen(fd, 'wb') as stream:
                                stream.write(raw)
                                stream.flush()
                                os.fsync(stream.fileno())
                            os.chmod(temporary, 0o644)
                            os.replace(temporary, path)
                        command(['systemctl', 'daemon-reload'])
                        step('rollback-reader', checkout, 'connected-dashboard-host.py',
                             ['update-reader', '--snapshot-name', 'connected-price-options-v1'],
                             ['DASHBOARD_READER_UPDATED', 'DASHBOARD_READER_CURRENT'],
                             image_id=original_config['image_id'], runtime_release=original_config['release'])
                        record['status'] = 'ROLLED_BACK'
                        clear_activation_hold()
                    except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError):
                        record['status'] = 'ROLLBACK_FAILED'
                    persist()
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError) as exc:
        record.update(status='FAILED', error_class=type(exc).__name__)
        persist()
    record['finished_at'] = datetime.now(UTC).isoformat()
    persist()
    return {'status': record['status'], 'release': release, 'stage': record.get('stage'),
            'evidence_directory': str(folder), 'live_enabled': False,
            'connected_health': 'UNVERIFIED', 'scheduler_resumed': False,
            'paused_for_activation': record.get('activation_paused', False),
            'last_failure': record.get('last_failure'), 'failed_stage': record.get('failed_stage')}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=['preflight', 'deploy'])
    parser.add_argument('--checkout', type=Path, default=Path('/opt/trade-bot-dashboard'))
    parser.add_argument('--qualification', type=Path, required=True)
    parser.add_argument('--migration-evidence', type=Path)
    parser.add_argument('--runtime-checkout', type=Path)
    parser.add_argument('--release-evidence', type=Path,
                        help='Verified duration/image/migration/authentic-input bundle; paused installation only')
    parser.add_argument('--after-read-timeout', metavar='RUN_ID')
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise ValueError('ROOT_HOST_OPERATOR_REQUIRED')
    os.umask(0o077)
    with open('/run/lock/trade-bot-paper-release.lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = execute(args.checkout, deploy=args.operation == 'deploy', qualification=args.qualification,
                         migration_evidence=args.migration_evidence, runtime_root=args.runtime_checkout,
                         after_read_timeout=args.after_read_timeout, release_evidence=args.release_evidence)
    print(json.dumps(result, sort_keys=True))
    return 0 if result['status'] in {'CANDIDATE_READ_CHECKED', 'RELEASE_INSTALLED_PAUSED'} else 2


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.SubprocessError) as exc:
        print(json.dumps({'status': 'RELEASE_UNAVAILABLE', 'error_class': type(exc).__name__, 'live_enabled': False}))
        raise SystemExit(2)
