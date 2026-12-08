#!/usr/bin/env python3
"""Internal stopped-account migration step for the gated release installer.

The scheduler must already be durably paused and the controller quiescent. The
runtime's migration owns its own lease and attached SQLite transaction. This
helper saves a verified, durable backup first and never restores it automatically.
"""

import argparse
import fcntl
import importlib.util
import json
import os
import re
import signal
import tempfile
from contextlib import contextmanager
from pathlib import Path


def rehearsal():
    spec = importlib.util.spec_from_file_location('account_rehearsal',
                                                Path(__file__).with_name('paper-migration-check.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sync(path, *, directory=False):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | (os.O_DIRECTORY if directory else 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def save(path, value):
    fd, temporary = tempfile.mkstemp(prefix='.upgrade-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(value, stream, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        sync(path.parent, directory=True)
    finally:
        Path(temporary).unlink(missing_ok=True)


@contextmanager
def lease(source):
    fd = os.open(source / 'options.db.runtime.lock', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def upgrade(source, output, expected):
    """Called inside the pinned image, with only owner and backup mounts writable."""
    probe = rehearsal()
    storage_profile = expected.get('storage_profile', probe.LEGACY_STORAGE)
    if storage_profile not in probe.STORAGE_PROFILES:
        raise ValueError('UNKNOWN_STORAGE_PROFILE')
    if storage_profile == probe.ROW_STORAGE and not all(k in expected for k in ('migrations', 'storage')):
        raise ValueError('REHEARSED_STORAGE_PROFILE_REQUIRED')
    if (not output.is_absolute() or output.resolve() != output or output.exists()
            or source.is_relative_to(output) or output.is_relative_to(source)):
        raise ValueError('NEW_SEPARATE_ABSOLUTE_OUTPUT_REQUIRED')
    output.mkdir(mode=0o700)
    sync(output.parent, directory=True)
    record = {'version': 'paper-account-upgrade-v1', 'status': 'CHECKING',
              'stage': 'CHECK_SOURCE', 'live_enabled': False, 'scheduler_resumed': False,
              'execution_authority': False, 'credentials_opened': False, 'provider_calls': False,
              'automatic_restore': False, 'migration_started': False,
              'storage_profile': storage_profile, 'migrations': {}}
    persist = lambda: save(output / 'result.json', record)
    persist()
    try:
        with lease(source):
            before = probe.identity(source)
            if before != expected['source_identity']:
                raise ValueError('REHEARSED_SOURCE_CHANGED')
            original = probe.contents(source / 'options.db')
            if original != expected['history']:
                raise ValueError('REHEARSED_HISTORY_CHANGED')
            record['stage'] = 'BACKUP'
            persist()
            backup = output / 'backup'
            probe.copy_owner(source, backup, before)
            if probe.contents(backup / 'options.db') != original or probe.identity(source) != before:
                raise ValueError('BACKUP_SOURCE_CHANGED')
            for name in before:
                sync(backup / name)
            sync(backup, directory=True)
            # Paired backup verification happens under the same owner lease;
            # independent SQLite backups alone do not establish pair consistency.
            save(output / 'backup.json', {'version': 'paper-account-backup-v1',
                 'source_identity': before, 'backup_identity': probe.identity(backup),
                 'history': original, 'status': 'BACKUP_VERIFIED'})
            record.update(stage='BACKUP_VERIFIED', backup_directory=str(backup))
            persist()

        # migrate_stopped opens and locks the runtime inode itself. Keeping our
        # separately opened lease here would deadlock/refuse the migration. The
        # host retains the controller lock and durable pause across this handoff.
        # Any out-of-band owner change is rejected again below; never restore over
        # it or resume automatically.
        if probe.identity(source) != before:
            raise ValueError('SOURCE_CHANGED_AFTER_BACKUP')
        record.update(stage='MIGRATION_STARTED', migration_started=True)
        persist()
        def progress(stage, migrated):
            record['migration_stage'] = stage
            if migrated is not None:
                record['migrations'][stage] = migrated
            persist()
        migrations = probe.migrate_profile(source / 'options.db', storage_profile, progress=progress)
        migrated = migrations['telemetry']
        with lease(source):
            after = probe.contents(source / 'options.db')
            probe.verify_migration(original, after, migrations, storage_profile)
            rehearsed = expected.get('migrations', {'telemetry': expected['migration']})
            if not probe.migration_matches(migrations, rehearsed):
                raise ValueError('MIGRATION_DIFFERS_FROM_REHEARSAL')
            if storage_profile == probe.ROW_STORAGE and after['storage'] != expected['storage']:
                raise ValueError('MIGRATION_STORAGE_DIFFERS_FROM_REHEARSAL')
            identities = probe.identity(source)
            for name in ('runtime.json', 'venue.db', 'options.db.runtime.lock'):
                if identities[name] != before[name]:
                    raise ValueError('MIGRATION_CHANGED_RUNTIME_OR_VENUE')
            record.update(status='ACCOUNT_MIGRATED', stage='VERIFIED', migration=migrated,
                          migrations=migrations, storage=after['storage'],
                          source_identity_after=identities, financial_history='UNCHANGED',
                          runtime_configuration='UNCHANGED')
    except BaseException as exc:
        record.update(status='MIGRATION_REVIEW_REQUIRED', error_class=type(exc).__name__)
        if isinstance(exc, ValueError) and re.fullmatch('[A-Z_]+', str(exc)):
            record['reason'] = str(exc)
        raise
    finally:
        persist()
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=['child'])
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--expected', type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    def deadline(*_):
        raise TimeoutError('ACCOUNT_UPGRADE_TIMEOUT')
    signal.signal(signal.SIGALRM, deadline)
    signal.alarm(170)
    result = upgrade(args.source, args.output, json.loads(args.expected.read_text()))
    print(json.dumps(result))


if __name__ == '__main__':
    main()
