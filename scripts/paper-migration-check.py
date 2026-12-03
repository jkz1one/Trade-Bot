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
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

FILES = ('runtime.json', 'options.db', 'options.db.authority.db', 'venue.db', 'options.db.runtime.lock')
SIDECAR = 'options.db.timings.db'
MAX_BYTES = 512 * 1024**2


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
    """Hash financial/configuration rows independently of the migration digest."""
    from app.execution import restore, telemetry_store

    with closing(connect(path)) as db:
        fence = restore.status(db, restore.authority_path(path))
        if fence['status'] != 'VERIFIED':
            raise ValueError('VERIFIED_SOURCE_AUTHORITY_REQUIRED')
        telemetry_store._stopped(db)
        binding = dict(db.execute('SELECT * FROM execution_restore_binding').fetchone())
        excluded = {telemetry_store.TIMINGS, telemetry_store.TABLE, 'execution_restore_binding'}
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
                digest.update(json.dumps(list(row), separators=(',', ':'), ensure_ascii=True).encode() + b'\n')
                count += 1
            manifest[name] = {'rows': count, 'sha256': digest.hexdigest()}
        return {'restore_binding': binding, 'tables': manifest, 'authority': fence}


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


def rehearse(source, output):
    if (not output.is_absolute() or output.resolve() != output or output.exists()
            or source.is_relative_to(output) or output.is_relative_to(source)):
        raise ValueError('NEW_SEPARATE_ABSOLUTE_OUTPUT_REQUIRED')
    output.mkdir(mode=0o700)
    result = {'version': 'paper-migration-rehearsal-v1', 'status': 'RUNNING',
              'source_modified': None, 'execution_authority': False, 'credentials_opened': False,
              'provider_calls': False, 'live_enabled': False, 'qualification_ready': False}
    started = time.monotonic()
    before = None
    fd = None
    try:
        from app.execution import telemetry_store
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
        migrated = telemetry_store.migrate_stopped(copied / 'options.db', now=datetime.now(UTC))
        result['migration'] = migrated
        after = contents(copied / 'options.db')
        expected = dict(original['restore_binding'])
        expected['generation'] += int(migrated['status'] == 'MIGRATED')
        if after['tables'] != original['tables'] or after['restore_binding'] != expected:
            raise ValueError('MIGRATION_CHANGED_FINANCIAL_HISTORY')
        if telemetry_store.migrate_stopped(copied / 'options.db', now=datetime.now(UTC))['status'] != 'ALREADY_MIGRATED':
            raise ValueError('MIGRATION_NOT_IDEMPOTENT')
        publisher = DashboardPublisher(copied, output / 'dashboard', os.getuid(), os.getgid(), create=True)
        try:
            result['publication'] = publisher.publish()
        finally:
            publisher.close()
        if result['publication']['status'] != 'PUBLISHED':
            raise ValueError('MIGRATED_PUBLICATION_FAILED')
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


def start(evidence, checkout, *, read_auth=False):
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
                  'worker_log': str(output / 'worker.log'),
                  'resource_contract': receipt['resources'], 'source_mount': 'READ_ONLY',
                  'probe_sha256': hashlib.sha256(script.read_bytes()).hexdigest(),
                  'source_qualification': str(evidence), 'live_enabled': False, 'scheduler_resumed': False}
        host.save(output / 'check.json', record)
        container = None
        try:
            container = host.command(replay.create_args(host, output.name, receipt, source, data, script))
            if not re.fullmatch('[a-f0-9]{64}', container):
                raise ValueError('NEW_CONTAINER_ID_REQUIRED')
            record['container_id'] = container
            with (output / 'worker.log').open('w') as log:
                completed = subprocess.run(['docker', 'start', '--attach', container],
                    stdout=log, stderr=subprocess.STDOUT, timeout=180, check=False)
            item, = json.loads(host.command(['docker', 'container', 'inspect', container]))
            record.update(worker=item['State'], restart_count=item['RestartCount'],
                          result=host.load_optional(data / 'replay/result.json'))
            passed = (completed.returncode == 0 and item['State']['Status'] == 'exited'
                      and item['State']['ExitCode'] == 0 and item['State']['OOMKilled'] is False
                      and item['RestartCount'] == 0 and (record['result'] or {}).get('status') == 'MIGRATION_REHEARSAL_PASSED'
                      and (record['result'] or {}).get('source_modified') is False)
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
    return record


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    launch = sub.add_parser('start')
    launch.add_argument('--evidence', type=Path, required=True)
    launch.add_argument('--checkout', type=Path, required=True)
    launch.add_argument('--read-auth', action='store_true', help='Also check headless read discovery; may refresh OAuth')
    child = sub.add_parser('child')
    child.add_argument('--source', type=Path, required=True)
    child.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    if args.operation == 'child':
        signal.alarm(170)
    result = (start(args.evidence, args.checkout, read_auth=args.read_auth)
              if args.operation == 'start' else rehearse(args.source, args.output))
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['status'] == 'MIGRATION_REHEARSAL_PASSED' else 1)
