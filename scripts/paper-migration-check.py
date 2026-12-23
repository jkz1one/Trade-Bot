#!/usr/bin/env python3
"""Rehearse the stopped owner's storage migration on a private disposable copy.

The host source is mounted read-only. Optional headless read-auth discovery uses
the same image and can refresh the saved OAuth token. No account activation,
scheduler change, reset or production migration is implemented by this command.
"""

import argparse
import fcntl
import hashlib
import importlib.util
import json
import os
import re
import signal
import sqlite3
import stat
import subprocess
import tempfile
import time
import uuid
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

FILES = ('runtime.json', 'options.db', 'options.db.authority.db', 'venue.db', 'options.db.runtime.lock')
SIDECAR = 'options.db.timings.db'
MAX_BYTES = 512 * 1024**2
LEGACY_STORAGE = 'detached-telemetry-v1'
ROW_STORAGE = 'row-checkpoint-v1'
STORAGE_PROFILES = (LEGACY_STORAGE, ROW_STORAGE)


def module(name):
    # Host helpers are siblings. The child is mounted at /probe.py and must not
    # assume a repository ancestor exists before its CLI can even start.
    spec = importlib.util.spec_from_file_location(name.replace('-', '_'), Path(__file__).with_name(name + '.py'))
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def identity(source):
    if not source.is_absolute() or source.resolve(strict=True) != source:
        raise ValueError('CANONICAL_OWNER_REQUIRED')
    result = {}
    for name in (*FILES, *([SIDECAR] if (source / SIDECAR).exists() else [])):
        fd = os.open(source / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or stat.S_IMODE(info.st_mode) != 0o600 or info.st_size > MAX_BYTES
                    or info.st_uid != os.geteuid()):
                raise ValueError('PRIVATE_BOUNDED_OWNER_REQUIRED')
            result[name] = {'bytes': info.st_size, 'mtime_ns': info.st_mtime_ns,
                            'sha256': hashlib.file_digest(stream, 'sha256').hexdigest()}
    if any(p.name.endswith(('-journal', '-wal', '-shm')) for p in source.iterdir()):
        raise ValueError('OWNER_SQLITE_SIDECAR_REQUIRES_REVIEW')
    return result


def connect(path):
    db = sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=1)
    try:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
    except BaseException:
        db.close()
        raise
    return db


def contents(path):
    """Hash logical financial rows, including exact original packet text.

    Representation/binding tables are independently checked by restore.status;
    changing inline packets to content-addressed references must not change the
    financial history comparison. Whitespace and Unicode remain significant.
    """
    from app.execution import incremental_restore, packet_history, restore, telemetry_store

    with closing(connect(path)) as db:
        fence = restore.status(db, restore.authority_path(path))
        if fence['status'] != 'VERIFIED':
            raise ValueError('VERIFIED_SOURCE_AUTHORITY_REQUIRED')
        telemetry_store._stopped(db)
        binding = dict(db.execute('SELECT * FROM execution_restore_binding').fetchone())
        excluded = {telemetry_store.TIMINGS, telemetry_store.TABLE, 'execution_restore_binding',
                    packet_history.BINDING, packet_history.PAYLOADS, incremental_restore.BINDING}
        tables = db.execute("SELECT name,sql FROM sqlite_schema WHERE type='table' AND name GLOB 'execution_*' ORDER BY name")
        manifest = {}
        for name, schema in tables.fetchall():
            if name in excluded:
                continue
            if not re.fullmatch('execution_[a-z_]+', name):
                raise ValueError('UNEXPECTED_OWNER_TABLE')
            columns = db.execute(f'PRAGMA table_info({name})').fetchall()
            keys = [r['name'] for r in sorted(columns, key=lambda r: r['pk']) if r['pk']]
            order = ','.join('"' + k.replace('"', '""') + '"' for k in keys) or 'rowid'
            digest, count = hashlib.sha256(schema.encode()), 0
            for row in db.execute(f'SELECT * FROM {name} ORDER BY {order}'):
                values = list(row)
                if name in packet_history.TABLES:
                    index = [r['name'] for r in columns].index('packet_json')
                    values[index] = packet_history.resolve(db, values[index])
                digest.update(json.dumps(values, separators=(',', ':'), ensure_ascii=True).encode() + b'\n')
                count += 1
            manifest[name] = {'rows': count, 'sha256': digest.hexdigest()}
        storage = {'authority_schema': db.execute('SELECT schema FROM authority.restore_authority WHERE id=1').fetchone()[0],
                   'telemetry': (telemetry_store.binding(db) or {}).get('version'),
                   'packets': (packet_history.binding(db) or {}).get('version'),
                   'row_checkpoint': (dict(incremental_restore.binding(db) or {})).get('version')}
        telemetry = telemetry_store.binding(db)
        if telemetry:
            with telemetry_store.connect_store(path, telemetry) as timings:
                archive = telemetry_store.archive_manifest(timings, max_id=telemetry['archive_max_id'])
            if any(archive[k] != telemetry[k] for k in archive):
                raise ValueError('TELEMETRY_ARCHIVE_CHANGED')
        elif db.execute("SELECT 1 FROM sqlite_master WHERE name=?", (telemetry_store.TIMINGS,)).fetchone():
            archive = telemetry_store.archive_manifest(db)
        else:
            archive = {'archive_count': 0, 'archive_max_id': 0, 'archive_sha256': hashlib.sha256().hexdigest()}
        return {'restore_binding': binding, 'tables': manifest, 'authority': fence, 'storage': storage,
                'telemetry_archive': archive}


def migrate_profile(path, storage_profile, *, progress=None):
    """Each existing migration commits atomically; the sequence is not atomic.

    A stopped controller and durable backup span the complete sequence. A partial
    result requires review with compatible code, never a financial rollback.
    """
    from app.execution import incremental_restore, packet_history, telemetry_store

    if storage_profile not in STORAGE_PROFILES:
        raise ValueError('UNKNOWN_STORAGE_PROFILE')
    steps = [('telemetry', telemetry_store)]
    if storage_profile == ROW_STORAGE:
        steps += [('packets', packet_history), ('row_checkpoint', incremental_restore)]
    results = {}
    for name, implementation in steps:
        if progress:
            progress(name, None)
        results[name] = implementation.migrate_stopped(path, now=datetime.now(UTC))
        if results[name].get('status') not in {'MIGRATED', 'ALREADY_MIGRATED'}:
            raise ValueError('MIGRATION_STAGE_INCOMPLETE')
        if progress:
            progress(name, results[name])
    return results


def verify_migration(original, after, migrations, storage_profile):
    from app.execution import incremental_restore, packet_history, telemetry_store

    keys = ['telemetry'] + (['packets', 'row_checkpoint'] if storage_profile == ROW_STORAGE else [])
    if storage_profile not in STORAGE_PROFILES or set(migrations) != set(keys):
        raise ValueError('MIGRATION_PROFILE_MISMATCH')
    if any(migrations[k].get('status') not in {'MIGRATED', 'ALREADY_MIGRATED'} for k in keys):
        raise ValueError('MIGRATION_STAGE_INCOMPLETE')
    expected = dict(original['restore_binding'])
    expected['generation'] += sum(migrations[k]['status'] == 'MIGRATED' for k in keys)
    if (after['tables'] != original['tables'] or after['restore_binding'] != expected
            or after['telemetry_archive'] != original['telemetry_archive']
            or after['authority']['status'] != 'VERIFIED'
            or after['authority']['authority_id'] != original['authority']['authority_id']):
        raise ValueError('MIGRATION_CHANGED_FINANCIAL_HISTORY')
    if after['storage']['telemetry'] != telemetry_store.VERSION:
        raise ValueError('MIGRATION_STORAGE_PROFILE_INCOMPLETE')
    if storage_profile == ROW_STORAGE and after['storage'] != {
            'authority_schema': incremental_restore.AUTHORITY_SCHEMA,
            'telemetry': telemetry_store.VERSION, 'packets': packet_history.VERSION,
            'row_checkpoint': incremental_restore.VERSION}:
        raise ValueError('MIGRATION_STORAGE_PROFILE_INCOMPLETE')
    versions = {'telemetry': telemetry_store.VERSION, 'packets': packet_history.VERSION,
                'row_checkpoint': incremental_restore.VERSION}
    for key in keys:
        status = 'ALREADY_MIGRATED' if original['storage'][key] else 'MIGRATED'
        if migrations[key].get('version') != versions[key] or migrations[key]['status'] != status:
            raise ValueError('MIGRATION_STAGE_SOURCE_MISMATCH')


def migration_matches(actual, expected):
    """Compare repeatable migration evidence, excluding new timing-store UUID/time."""
    if set(actual) != set(expected):
        return False
    for name in actual:
        fields = (('status', 'archive_count', 'archive_max_id', 'archive_sha256', 'authority_id', 'version')
                  if name == 'telemetry' else tuple(expected[name]))
        if any(actual[name].get(k) != expected[name].get(k) for k in fields):
            return False
    return True


def copy_owner(source, target, files):
    target.mkdir(mode=0o700)
    for name in files:
        destination = target / name
        if name.endswith('.db'):
            with destination.open('xb'):
                destination.chmod(0o600)
            with closing(connect(source / name)) as original, closing(sqlite3.connect(destination)) as copied:
                original.backup(copied, pages=128, sleep=.01)
                if copied.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                    raise ValueError('OWNER_COPY_INTEGRITY_FAILED')
        else:
            with destination.open('xb') as copied:
                destination.chmod(0o600)
                copied.write((source / name).read_bytes())


def rehearse(source, output, *, storage_profile=LEGACY_STORAGE):
    if storage_profile not in STORAGE_PROFILES:
        raise ValueError('UNKNOWN_STORAGE_PROFILE')
    if (not output.is_absolute() or output.resolve() != output or output.exists()
            or source.is_relative_to(output) or output.is_relative_to(source)):
        raise ValueError('NEW_SEPARATE_ABSOLUTE_OUTPUT_REQUIRED')
    output.mkdir(mode=0o700)
    result = {'version': 'paper-migration-rehearsal-v1', 'status': 'RUNNING',
              'source_modified': None, 'execution_authority': False, 'credentials_opened': False,
              'provider_calls': False, 'live_enabled': False, 'qualification_ready': False,
              'storage_profile': storage_profile}
    started = time.monotonic()
    before = None
    fd = None
    try:
        from app.mixed.dashboard_snapshot import DashboardPublisher

        # The same inode lease is observed by the host owner even through the
        # read-only bind mount. Do not copy a running or simultaneously resumed owner.
        before = identity(source)
        fd = os.open(source / 'options.db.runtime.lock', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if identity(source) != before:
            raise ValueError('SOURCE_CHANGED_BEFORE_LEASE')
        result['source_identity'] = before
        original = contents(source / 'options.db')
        result['history'] = original
        copied = output / 'owner'
        copy_owner(source, copied, before)
        if contents(copied / 'options.db') != original:
            raise ValueError('OWNER_COPY_CONTENT_CHANGED')
        copied_before = identity(copied)
        result['migrations'] = migrate_profile(copied / 'options.db', storage_profile)
        result['migration'] = result['migrations']['telemetry']
        after = contents(copied / 'options.db')
        verify_migration(original, after, result['migrations'], storage_profile)
        result['storage'] = after['storage']
        unchanged = identity(copied)
        repeated = migrate_profile(copied / 'options.db', storage_profile)
        if (any(r['status'] != 'ALREADY_MIGRATED' for r in repeated.values())
                or identity(copied) != unchanged or contents(copied / 'options.db') != after):
            raise ValueError('MIGRATION_NOT_IDEMPOTENT')
        result['idempotence'] = 'VERIFIED_UNCHANGED_FILES'
        publisher = DashboardPublisher(copied, output / 'dashboard', os.getuid(), os.getgid(), create=True)
        try:
            result['publication'] = publisher.publish()
        finally:
            publisher.close()
        if result['publication']['status'] != 'PUBLISHED':
            raise ValueError('MIGRATED_PUBLICATION_FAILED')
        if identity(copied) != unchanged:
            raise ValueError('PUBLICATION_CHANGED_MIGRATED_OWNER')
        for name in ('runtime.json', 'venue.db', 'options.db.runtime.lock'):
            if unchanged[name] != copied_before[name]:
                raise ValueError('MIGRATION_CHANGED_RUNTIME_OR_VENUE')
        result['copy_identity'] = unchanged
        result.update(status='MIGRATION_REHEARSAL_PASSED', financial_history='UNCHANGED',
                      runtime_configuration='UNCHANGED', source_modified=False)
    except BaseException as exc:
        result.update(status='FAILED', error_class=type(exc).__name__)
        if isinstance(exc, ValueError) and re.fullmatch('[A-Z_]+', str(exc)):
            result['reason'] = str(exc)
        raise
    finally:
        try:
            if before is not None:
                result['source_modified'] = identity(source) != before
                if result['source_modified']:
                    result['status'] = 'SOURCE_CHANGED'
        finally:
            if fd is not None:
                os.close(fd)
            result['elapsed_seconds'] = time.monotonic() - started
            (output / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


def verify_copy(source, output, *, storage_profile):
    """Independent installed-runtime audit; both owner trees are mounted read-only."""
    result = json.loads((output / 'result.json').read_text())
    if (result.get('status') != 'MIGRATION_REHEARSAL_PASSED'
            or result.get('storage_profile') != storage_profile):
        raise ValueError('MATCHING_MIGRATION_REHEARSAL_REQUIRED')
    copied = output / 'owner'
    before, copy_before = identity(source), identity(copied)
    fd = os.open(source / 'options.db.runtime.lock', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if before != result['source_identity'] or copy_before != result['copy_identity']:
            raise ValueError('MIGRATION_EVIDENCE_CHANGED')
        original, after = contents(source / 'options.db'), contents(copied / 'options.db')
        if original != result['history'] or after['storage'] != result['storage']:
            raise ValueError('MIGRATION_EVIDENCE_CHANGED')
        verify_migration(original, after, result['migrations'], storage_profile)
        if identity(source) != before or identity(copied) != copy_before:
            raise ValueError('MIGRATION_EVIDENCE_CHANGED')
    finally:
        os.close(fd)
    return {'status': 'MIGRATION_COPY_VERIFIED', 'storage_profile': storage_profile,
            'source_modified': False, 'copy_modified': False, 'live_enabled': False}


def start(evidence, checkout, *, read_auth=False, storage_profile=LEGACY_STORAGE):
    if storage_profile not in STORAGE_PROFILES:
        raise ValueError('UNKNOWN_STORAGE_PROFILE')
    host = module('paper-soak-host')
    replay = module('paper-publisher-replay')
    connected = module('connected-session-host')
    source = connected.STATE / 'owner'
    if os.geteuid() != 0:
        raise ValueError('ROOT_HOST_OPERATOR_REQUIRED')
    evidence, checkout = evidence.resolve(strict=True), checkout.resolve(strict=True)
    with host.LOCK.open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        receipt = json.loads((evidence / 'host.json').read_text())
        if (receipt.get('version') != 'paper-soak-host-v4' or receipt.get('artifact_kind') != host.artifact.KIND
                or receipt.get('resources') != host.resources.limits(host.resources.PAPER)
                or host.status(evidence)['status'] != 'ENTRY_SERIES_PASSED'):
            raise ValueError('VERIFIED_RUNTIME_SERIES_REQUIRED')
        host.bound_manifest(evidence, receipt)
        host.inspect_image(receipt)
        host.idle(checkout)
        host.resources.require_capacity(host.resources.PAPER)
        identity(source)
        output = Path(tempfile.mkdtemp(prefix='trade-bot-migration-check-', dir=host.EVIDENCE))
        data = output / 'data'
        data.mkdir(mode=0o700)
        script = output / 'probe.py'
        script.write_bytes(Path(__file__).read_bytes())
        record = {'version': 'paper-migration-check-host-v1', 'status': 'STARTING',
                  'evidence_directory': str(output), 'image_id': receipt['image_id'], 'release': receipt['release'],
                  'name': output.name, 'source': str(source),
                  'worker_log': str(output / 'worker.log'),
                  'resource_contract': receipt['resources'], 'source_mount': 'READ_ONLY',
                  'storage_profile': storage_profile,
                  'probe_sha256': hashlib.sha256(script.read_bytes()).hexdigest(),
                  'source_qualification': str(evidence), 'live_enabled': False, 'scheduler_resumed': False}
        host.save(output / 'check.json', record)
        container = None
        try:
            arguments = replay.create_args(host, output.name, receipt, source, data, script)
            container = host.command([*arguments, '--storage-profile', storage_profile])
            if not re.fullmatch('[a-f0-9]{64}', container):
                raise ValueError('NEW_CONTAINER_ID_REQUIRED')
            record['container_id'] = container
            host.save(output / 'check.json', record)
            item, = json.loads(host.command(['docker', 'container', 'inspect', container]))
            if (not isolation_matches(item, record, output) or item['State'].get('Status') != 'created'
                    or item['State'].get('Running') is not False or item['RestartCount'] != 0):
                raise ValueError('MIGRATION_WORKER_ISOLATION_MISMATCH')
            with (output / 'worker.log').open('w') as log:
                completed = subprocess.run(['docker', 'start', '--attach', container],
                    stdout=log, stderr=subprocess.STDOUT, timeout=180, check=False)
            item, = json.loads(host.command(['docker', 'container', 'inspect', container]))
            record.update(worker=item['State'], restart_count=item['RestartCount'],
                          result=host.load_optional(data / 'replay/result.json'))
            passed = (completed.returncode == 0 and item['State']['Status'] == 'exited'
                      and item['State']['ExitCode'] == 0 and item['State']['OOMKilled'] is False
                      and item['RestartCount'] == 0 and (record['result'] or {}).get('status') == 'MIGRATION_REHEARSAL_PASSED'
                      and (record['result'] or {}).get('source_modified') is False
                      and (record['result'] or {}).get('storage_profile') == storage_profile)
            record['status'] = 'MIGRATION_REHEARSAL_PASSED' if passed else 'MIGRATION_REHEARSAL_FAILED'
            if not record['result']:
                record['reason'] = 'MIGRATION_RESULT_MISSING'
            if passed and read_auth:
                # This is a separate schema/authentication probe. It does not
                # validate market freshness and never mounts auth in the copy test.
                record['read_auth'] = connected.read_auth(receipt['image_id'])
                if record['read_auth']['status'] != 'READ_AUTH_VERIFIED':
                    record['status'] = 'MIGRATION_PASSED_AUTH_BLOCKED'
        except BaseException as exc:
            record.update(status='FAILED', error_class=type(exc).__name__)
            raise
        finally:
            try:
                if container and re.fullmatch('[a-f0-9]{64}', container):
                    # Stops only the newly created diagnostic, including after timeout.
                    host.command(['docker', 'stop', '--time', '5', container])
            finally:
                host.save(output / 'check.json', record)
    if record['status'] == 'MIGRATION_REHEARSAL_PASSED':
        try:
            seal(output, image_id=receipt['image_id'], series_evidence=evidence, storage_profile=storage_profile)
        except BaseException as exc:
            record.update(status='MIGRATION_REHEARSAL_FAILED', error_class=type(exc).__name__)
            host.save(output / 'check.json', record)
            raise
    return record


def isolation_matches(item, record, evidence, *, verification=False):
    """Exact offline diagnostic contract, including both original read-only binds."""
    try:
        host, config = item['HostConfig'], item['Config']
        contract = record['resource_contract']
        expected = [
            {'Type': 'bind', 'RW': not verification, 'Source': str(evidence / 'data'), 'Destination': '/evidence'},
            {'Type': 'bind', 'RW': False, 'Source': record['source'], 'Destination': '/source'},
            {'Type': 'bind', 'RW': False, 'Source': str(evidence / 'probe.py'), 'Destination': '/probe.py'}]
        binds = [m for m in item['Mounts'] if m['Type'] != 'tmpfs']
        labels = config.get('Labels') or {}
        return (item['Id'] == record['container_id'] and item['Name'] == '/' + record['name']
                and item['Image'] == record['image_id'] and config['Image'] == record['image_id']
                and config['Entrypoint'] == ['python'] and config['User'] == '0:0'
                and config['Cmd'] == ['-I', '-W', 'error', '/probe.py',
                                     'verify-copy' if verification else 'child', '--source', '/source',
                                     '--output', '/evidence/replay', '--storage-profile', record['storage_profile']]
                and labels.get('trade-bot.offline-soak-v1') == 'true'
                and labels.get('trade-bot.offline-soak.release') == record['release']
                and host['NetworkMode'] == 'none' and host['ReadonlyRootfs'] is True
                and host['NanoCpus'] == contract['cpus'] * 1000000000
                and host['Memory'] == contract['memory_bytes'] and host['MemorySwap'] == contract['memory_swap_bytes']
                and host['PidsLimit'] == contract['pids_limit'] and host['RestartPolicy']['Name'] == 'no'
                and host.get('Init') is True and host['Privileged'] is False
                and not host.get('CapAdd') and host['CapDrop'] == ['ALL']
                and host.get('Tmpfs') == {'/tmp': 'rw,nosuid,nodev,noexec,size=268435456'}
                and any(v in ('no-new-privileges', 'no-new-privileges:true') for v in host['SecurityOpt'])
                and len(binds) == len(expected)
                and all(any(all(m.get(k) == v for k, v in wanted.items()) for m in binds) for wanted in expected))
    except (KeyError, TypeError, ValueError):
        return False


def _verify(evidence, *, image_id, series_evidence, storage_profile, create_proof):
    host = module('paper-soak-host')
    connected = module('connected-session-host')
    evidence = Path(evidence).resolve(strict=True)
    series_evidence = Path(series_evidence).resolve(strict=True)
    record = json.loads((evidence / 'check.json').read_text())
    series = json.loads((series_evidence / 'host.json').read_text())
    result = record.get('result') or {}
    script_hash = hashlib.sha256((evidence / 'probe.py').read_bytes()).hexdigest()
    if (storage_profile not in STORAGE_PROFILES
            or record.get('version') != 'paper-migration-check-host-v1'
            or record.get('status') != 'MIGRATION_REHEARSAL_PASSED'
            or record.get('evidence_directory') != str(evidence) or record.get('name') != evidence.name
            or record.get('source') != str(connected.STATE / 'owner')
            or record.get('source_mount') != 'READ_ONLY' or record.get('storage_profile') != storage_profile
            or record.get('source_qualification') != str(series_evidence)
            or record.get('image_id') != image_id or series.get('image_id') != image_id
            or series.get('version') != 'paper-soak-host-v4' or series.get('artifact_kind') != host.artifact.KIND
            or series.get('profile') != 'entry-repeat' or record.get('release') != series.get('release')
            or record.get('resource_contract') != host.resources.limits(host.resources.PAPER)
            or series.get('resources') != record['resource_contract']
            or record.get('probe_sha256') != script_hash
            or script_hash != hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
            or result != json.loads((evidence / 'data/replay/result.json').read_text())
            or result.get('status') != 'MIGRATION_REHEARSAL_PASSED'
            or result.get('storage_profile') != storage_profile
            or result.get('source_modified') is not False
            or result.get('financial_history') != 'UNCHANGED' or result.get('runtime_configuration') != 'UNCHANGED'
            or result.get('idempotence') != 'VERIFIED_UNCHANGED_FILES'
            or result.get('publication', {}).get('status') != 'PUBLISHED'
            or result.get('live_enabled') is not False or result.get('provider_calls') is not False
            or record.get('live_enabled') is not False or record.get('scheduler_resumed') is not False
            or host.status(series_evidence)['status'] != 'ENTRY_SERIES_PASSED'):
        raise ValueError('MATCHING_MIGRATION_REHEARSAL_REQUIRED')
    host.bound_manifest(series_evidence, series)
    host.inspect_image(series)
    item, = json.loads(host.command(['docker', 'container', 'inspect', record['container_id']]))
    if (not isolation_matches(item, record, evidence) or item['State'] != record.get('worker')
            or item['State'].get('Running') is not False or item['State'].get('Status') != 'exited'
            or item['State'].get('ExitCode') != 0 or item['State'].get('OOMKilled') is not False
            or item['RestartCount'] != 0 or record.get('restart_count') != 0):
        raise ValueError('STOPPED_MIGRATION_CONTAINER_REQUIRED')
    source = Path(record['source'])
    fd = os.open(source / 'options.db.runtime.lock', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if identity(source) != result.get('source_identity'):
            raise ValueError('REHEARSED_SOURCE_CHANGED')
    finally:
        os.close(fd)
    copy_identity = identity(evidence / 'data/replay/owner')
    if copy_identity != result.get('copy_identity'):
        raise ValueError('MIGRATION_EVIDENCE_CHANGED')
    expected_audit = {'status': 'MIGRATION_COPY_VERIFIED', 'storage_profile': storage_profile,
                      'source_modified': False, 'copy_modified': False, 'live_enabled': False}
    pins = {'check_sha256': hashlib.sha256((evidence / 'check.json').read_bytes()).hexdigest(),
            'probe_sha256': script_hash,
            'result_sha256': hashlib.sha256((evidence / 'data/replay/result.json').read_bytes()).hexdigest(),
            'source_identity': result['source_identity'], 'copy_identity': copy_identity}
    proof_path = evidence / 'verification.json'
    if proof_path.exists():
        # Admission repeatedly rechecks receipts. Reuse this independent native
        # audit only while every native file and the exact verifier remain pinned;
        # a changed retained artifact is a failure, never an automatic rerun.
        proof = json.loads(proof_path.read_text())
        if (proof.get('version') != 'paper-migration-copy-verification-v1'
                or proof.get('pins') != pins or proof.get('result') != expected_audit
                or not re.fullmatch('[a-f0-9]{64}', proof.get('container_id', ''))
                or not re.fullmatch(re.escape(evidence.name) + '-verify-[a-f0-9]{8}', proof.get('name', ''))):
            raise ValueError('MIGRATION_VERIFICATION_CHANGED')
        log_path = evidence / (proof['name'] + '.log')
        if (hashlib.sha256(log_path.read_bytes()).hexdigest() != proof.get('log_sha256')
                or json.loads(log_path.read_text()) != expected_audit):
            raise ValueError('MIGRATION_VERIFICATION_CHANGED')
        inspected, = json.loads(host.command(['docker', 'container', 'inspect', proof['container_id']]))
        audit_record = record | {'container_id': proof['container_id'], 'name': proof['name']}
        if (not isolation_matches(inspected, audit_record, evidence, verification=True)
                or inspected['State'] != proof.get('worker') or inspected['RestartCount'] != 0
                or inspected['State'].get('Running') is not False or inspected['State'].get('Status') != 'exited'
                or inspected['State'].get('ExitCode') != 0 or inspected['State'].get('OOMKilled') is not False):
            raise ValueError('MIGRATION_VERIFICATION_CHANGED')
        return record
    if not create_proof:
        raise ValueError('NATIVE_MIGRATION_COPY_PROOF_REQUIRED')
    replay = module('paper-publisher-replay')
    name = evidence.name + '-verify-' + uuid.uuid4().hex[:8]
    args = replay.create_args(host, name, series, source, evidence / 'data', evidence / 'probe.py')
    args[args.index('child')] = 'verify-copy'
    mount = f'type=bind,src={evidence / "data"},dst=/evidence'
    args[args.index(mount)] += ',readonly'
    args += ['--storage-profile', storage_profile]
    container = None
    try:
        container = host.command(args)
        if not re.fullmatch('[a-f0-9]{64}', container):
            raise ValueError('NEW_CONTAINER_ID_REQUIRED')
        audit_record = record | {'container_id': container, 'name': name}
        inspected, = json.loads(host.command(['docker', 'container', 'inspect', container]))
        if not isolation_matches(inspected, audit_record, evidence, verification=True):
            raise ValueError('MIGRATION_VERIFIER_ISOLATION_MISMATCH')
        with (evidence / (name + '.log')).open('x') as log:
            completed = subprocess.run(['docker', 'start', '--attach', container],
                stdout=log, stderr=subprocess.STDOUT, timeout=180, check=False)
        inspected, = json.loads(host.command(['docker', 'container', 'inspect', container]))
        audit = json.loads((evidence / (name + '.log')).read_text())
        if (completed.returncode != 0 or not isolation_matches(inspected, audit_record, evidence, verification=True)
                or inspected['State'].get('Running') is not False or inspected['State'].get('Status') != 'exited'
                or inspected['State'].get('ExitCode') != 0 or inspected['State'].get('OOMKilled') is not False
                or inspected['RestartCount'] != 0 or audit != expected_audit):
            raise ValueError('MIGRATION_COPY_VERIFICATION_REQUIRED')
        if identity(source) != pins['source_identity'] or identity(evidence / 'data/replay/owner') != copy_identity:
            raise ValueError('MIGRATION_EVIDENCE_CHANGED')
        host.save(proof_path, {'version': 'paper-migration-copy-verification-v1',
                  'container_id': container, 'name': name, 'pins': pins, 'worker': inspected['State'],
                  'result': audit, 'log_sha256': hashlib.sha256((evidence / (name + '.log')).read_bytes()).hexdigest()})
    finally:
        if container and re.fullmatch('[a-f0-9]{64}', container):
            host.command(['docker', 'stop', '--time', '5', container])
    return record


def verify(evidence, *, image_id, series_evidence, storage_profile=ROW_STORAGE):
    """Read-only admission check: exact native files plus stopped verifier proof."""
    return _verify(evidence, image_id=image_id, series_evidence=series_evidence,
                   storage_profile=storage_profile, create_proof=False)


def seal(evidence, *, image_id, series_evidence, storage_profile=ROW_STORAGE):
    """Complete one independent read-only native audit after the rehearsal stops."""
    return _verify(evidence, image_id=image_id, series_evidence=series_evidence,
                   storage_profile=storage_profile, create_proof=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    launch = sub.add_parser('start')
    launch.add_argument('--evidence', type=Path, required=True)
    launch.add_argument('--checkout', type=Path, required=True)
    launch.add_argument('--read-auth', action='store_true', help='Also check headless read discovery; may refresh OAuth')
    launch.add_argument('--storage-profile', choices=STORAGE_PROFILES, default=LEGACY_STORAGE)
    child = sub.add_parser('child')
    child.add_argument('--source', type=Path, required=True)
    child.add_argument('--output', type=Path, required=True)
    child.add_argument('--storage-profile', choices=STORAGE_PROFILES, default=LEGACY_STORAGE)
    audit = sub.add_parser('verify-copy')
    audit.add_argument('--source', type=Path, required=True)
    audit.add_argument('--output', type=Path, required=True)
    audit.add_argument('--storage-profile', choices=STORAGE_PROFILES, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    if args.operation != 'start':
        signal.alarm(170)
    if args.operation == 'start':
        result = start(args.evidence, args.checkout, read_auth=args.read_auth, storage_profile=args.storage_profile)
    elif args.operation == 'child':
        result = rehearse(args.source, args.output, storage_profile=args.storage_profile)
    else:
        result = verify_copy(args.source, args.output, storage_profile=args.storage_profile)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['status'] in {'MIGRATION_REHEARSAL_PASSED', 'MIGRATION_COPY_VERIFIED'} else 1)
