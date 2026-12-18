"""Pinned terminal timing evidence for a stopped, explicitly migrated PAPER owner.

This verifies diagnostic completeness, not trading qualification or container
identity. The future host promotion controller supplies and independently checks
the expected artifact/workload contract and retains the returned receipt pin.
No deployment, migration, resume, financial write or external call occurs here.
"""

import fcntl
import hashlib
import importlib.util
import json
import os
import re
import time
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from app.execution import checkpoint, restore, telemetry_store

ROOT = Path(__file__).resolve().parent
VERSION = 'paper-terminal-timing-evidence-v1'
MAX_FILE_BYTES = 512 * 1024**2
MAX_RECEIPT_BYTES = 1024**2


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / filename)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


reports = load('terminal_session_report', 'paper-session-report.py')
resources = load('terminal_resources', 'paper-resources.py')


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def checked_contract(value):
    keys = {'run_id', 'profile', 'release', 'image_id', 'application_manifest_sha256',
            'configuration_sha256', 'workload_sha256', 'resources'}
    if not isinstance(value, dict) or set(value) != keys:
        raise ValueError('TERMINAL_CONTRACT_REQUIRED')
    patterns = {'run_id': r'[a-zA-Z0-9_-]{1,100}', 'release': r'[0-9a-f]{40}',
                'image_id': r'sha256:[0-9a-f]{64}'}
    patterns.update({k: r'[0-9a-f]{64}' for k in keys if k.endswith('_sha256')})
    if (value['profile'] not in {'entry', 'entry-repeat', 'duration'}
            or any(not isinstance(value[k], str) or not re.fullmatch(p, value[k])
                   for k, p in patterns.items())):
        raise ValueError('TERMINAL_CONTRACT_INVALID')
    resources.checked(value['resources'])
    return json.loads(canonical(value))


def checked_window(value):
    if not isinstance(value, dict) or set(value) != {'start', 'end'}:
        raise ValueError('TERMINAL_WINDOW_REQUIRED')
    parsed = [datetime.fromisoformat(value[k]) for k in ('start', 'end')]
    if any(p.utcoffset() is None for p in parsed) or parsed[1] < parsed[0]:
        raise ValueError('TERMINAL_WINDOW_INVALID')
    return dict(zip(('start', 'end'), (p.astimezone(UTC).isoformat() for p in parsed)))


def file_digest(path, deadline):
    digest, size = hashlib.sha256(), 0
    with checkpoint.private_file(path, max_bytes=MAX_FILE_BYTES) as stream:
        while chunk := stream.read(65536):
            checkpoint._check_time(deadline)
            size += len(chunk)
            if size > MAX_FILE_BYTES:
                raise ValueError('TERMINAL_SOURCE_TOO_LARGE')
            digest.update(chunk)
    return {'sha256': digest.hexdigest(), 'bytes': size}


def require_complete(timing):
    if (timing.get('status') != 'OBSERVED' or not timing.get('measured')
            or any(timing.get(k) != 0 for k in
                   ('missing_or_invalid', 'omitted', 'spans_omitted', 'native_omitted'))
            or timing['records'] != timing['measured']
            or any(key.endswith(':INTERRUPTED') or key in ('TICK:FAILED', 'CYCLE:FAILED')
                   for key in timing['by_status'])):
        raise ValueError('TERMINAL_TIMING_INCOMPLETE')
    # A finished child span can record a handled rejection (e.g. risk pause or
    # no initial feed file). Retain that failure, rather than demand a trade or
    # rewrite its status. This receipt establishes complete evidence only;
    # the workload separately rejects native/component failures and requires its
    # expected lifecycle. A failed/interrupted root is never complete here.
    for family in ('cycles', 'models'):
        coverage = timing['coverage'][family]
        if (coverage.get('status') != 'OBSERVED'
                or coverage['committed'] != coverage['matched']
                or any(coverage.get(k, 0) != 0 for k in
                       ('without_matched_trace', 'trace_keys_without_commitment_in_window',
                        'duplicate_trace_keys', 'not_started', 'unsettled'))):
            raise ValueError('TERMINAL_COMMITMENT_COVERAGE_INCOMPLETE')
    if timing['coverage']['cycles']['committed'] < 1:
        raise ValueError('TERMINAL_COMMITTED_CYCLE_REQUIRED')


def collect(journal_path, contract, window, deadline):
    """Freeze the stopped source with its owner lease and read transactions.

    Reading each DELETE-journal database acquires SHARED locks before raw-byte
    hashing. Ordinary writers cannot commit while these reads remain open.
    Connections are never used across threads and are explicitly closed.
    """
    path = telemetry_store.private_file(journal_path)
    authority = telemetry_store.private_file(restore.authority_path(path))
    telemetry = telemetry_store.private_file(telemetry_store.store_path(path))
    lock = telemetry_store.private_file(Path(str(path) + '.runtime.lock'))
    for source in (path, authority, telemetry):
        if source.stat().st_size > MAX_FILE_BYTES:
            raise ValueError('TERMINAL_SOURCE_TOO_LARGE')
    fd = os.open(lock, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with closing(checkpoint._db(path, deadline=deadline)) as db:
            db.execute('PRAGMA query_only=ON')
            db.execute('BEGIN')
            fence = restore.status(db, authority)
            if fence['status'] != 'VERIFIED':
                raise ValueError('TERMINAL_FINANCIAL_FENCE_INVALID')
            for schema in ('main', 'authority'):
                if db.execute(f'PRAGMA {schema}.journal_mode').fetchone()[0] != 'delete':
                    raise ValueError('TERMINAL_DELETE_JOURNAL_REQUIRED')
            telemetry_store._stopped(db)
            binding = telemetry_store.binding(db)
            if binding is None:
                raise ValueError('TERMINAL_DETACHED_OWNER_REQUIRED')
            config = json.loads(db.execute('SELECT config_json FROM execution_control').fetchone()[0])
            if hashlib.sha256(canonical(config)).hexdigest() != contract['configuration_sha256']:
                raise ValueError('TERMINAL_CONFIGURATION_MISMATCH')
            with telemetry_store.connect_store(path, binding) as timings:
                timings.set_progress_handler(lambda: int(time.monotonic() >= deadline), 1000)
                manifest = telemetry_store.archive_manifest(
                    timings, max_id=binding['archive_max_id'], deadline=deadline)
                if any(binding[k] != v for k, v in manifest.items()):
                    raise ValueError('TERMINAL_ARCHIVE_CHANGED')
                writers, incomplete = timings.execute(
                    "SELECT COUNT(*),COALESCE(SUM(status!='CLOSED' OR dropped!=0 OR failures!=0 "
                    "OR last_error IS NOT NULL OR pending!=0),0) FROM telemetry_writers").fetchone()
                if not writers or incomplete:
                    raise ValueError('TERMINAL_WRITERS_INCOMPLETE')
                timing = reports.runtime_timing_evidence(
                    db, window['start'], window['end'], timing_db=timings, telemetry_binding=binding)
                require_complete(timing)
                state_hash = db.execute('SELECT state_hash FROM authority.restore_authority').fetchone()[0]
                files = {name: file_digest(source, deadline) for name, source in
                         (('journal', path), ('authority', authority), ('telemetry', telemetry))}
                return {'version': VERSION, 'contract': contract, 'window': window,
                        'files': files, 'fence': {**fence, 'state_hash': state_hash},
                        'binding': binding, 'closed_writers': writers, 'timing': timing,
                        'report_reader_sha256': hashlib.sha256(Path(reports.__file__).read_bytes()).hexdigest()}
    finally:
        os.close(fd)


def seal(journal_path, output, *, contract, window, timeout_seconds=30):
    """Retain an exclusive receipt and return the pin to its independent caller."""
    deadline = checkpoint._deadline(timeout_seconds)
    contract, window = checked_contract(contract), checked_window(window)
    target = Path(output).absolute()
    if target.exists() or target.is_symlink():
        raise FileExistsError('TERMINAL_RECEIPT_ALREADY_EXISTS')
    value = collect(journal_path, contract, window, deadline)
    raw = canonical(value)
    if len(raw) > MAX_RECEIPT_BYTES:
        raise ValueError('TERMINAL_RECEIPT_TOO_LARGE')
    checkpoint._check_time(deadline)
    # Exclusive publication has no overwrite path. An interrupted partial file
    # has no returned pin; verification rejects it. Retain it for inspection.
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    checkpoint._fsync_dir(target.parent)
    return {'status': 'TERMINAL_TIMING_SEALED', 'receipt_sha256': hashlib.sha256(raw).hexdigest(),
            'contract': contract, 'window': window, 'qualification_ready': False,
            'execution_authority': False, 'source_modified': False}


def verify(journal_path, receipt, *, expected_sha256, expected_contract, expected_window,
           timeout_seconds=30):
    """Never trust an embedded success flag, pin, artifact or window as its own proof."""
    deadline = checkpoint._deadline(timeout_seconds)
    checkpoint._pin(expected_sha256)
    contract, window = checked_contract(expected_contract), checked_window(expected_window)
    with checkpoint.private_file(receipt, max_bytes=MAX_RECEIPT_BYTES) as stream:
        raw = stream.read(MAX_RECEIPT_BYTES + 1)
    if len(raw) > MAX_RECEIPT_BYTES or hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError('TERMINAL_RECEIPT_PIN_MISMATCH')
    value = json.loads(raw, object_pairs_hook=checkpoint._unique)
    if (value.get('version') != VERSION or value.get('contract') != contract
            or value.get('window') != window):
        raise ValueError('TERMINAL_CONTRACT_OR_WINDOW_MISMATCH')
    current = collect(journal_path, contract, window, deadline)
    if canonical(value) != canonical(current):
        raise ValueError('TERMINAL_EVIDENCE_CHANGED')
    return {'status': 'TERMINAL_TIMING_VERIFIED', 'receipt_sha256': expected_sha256,
            'contract': contract, 'window': window, 'timing': current['timing'],
            'qualification_ready': False, 'execution_authority': False, 'source_modified': False}
