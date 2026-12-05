"""Finite storage-boundary experiment, NOT a migration or trading qualification.

Uses a new disposable account and the existing synthetic capacity records. The
alternative retains every timing row in a separate SQLite file. It does not change
production code, weaken the v1 financial fence or accept an existing account path.
"""

import argparse
import asyncio
import gc
import hashlib
import json
import os
import shutil
import sqlite3
import statistics
import sys
import time
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

from soak_worker import seed_capacity
from test_option_execution import NOW, enter, intent_for, ledger, owned
from test_restore_encoding import legacy_digest

from app.execution import restore
from app.options.models import OptionProposal

TABLE = 'execution_runtime_timings'
SIZES = (0, 112, 256)
SAMPLES = 5


def financial_digest(db):
    """Compare all non-timing fixture contents, ignoring per-copy authority IDs."""
    digest = hashlib.sha256()
    counts = {}
    for name, ddl in db.execute("SELECT name,sql FROM sqlite_master WHERE type='table' "
                                "AND name GLOB 'execution_*' ORDER BY name").fetchall():
        if name in {TABLE, 'execution_restore_binding'}:
            continue
        digest.update(ddl.encode())
        query = 'SELECT * FROM "' + name.replace('"', '""') + '"'
        if name == 'execution_events':
            # Each fresh fence records its own random authority ID. Independently
            # verify that fence below; it is not a financial difference between arms.
            query += " WHERE kind != 'RESTORE_FENCE_ENABLED'"
        rows = sorted(json.dumps(list(row), separators=(',', ':')) for row in db.execute(query))
        counts[name] = len(rows)
        for row in rows:
            digest.update(row.encode() + b'\n')
    return digest.hexdigest(), counts


def save(path, result):
    path.write_text(json.dumps(result, indent=2) + '\n')


def round_trip(engine, venue, data):
    buy = enter(engine, venue, data)
    engine.assess(data['quote'], data['underlying'], now=NOW)
    close = engine.prepare('close', OptionProposal(action='CLOSE', contract=buy.instrument.contract,
                           thesis='Disposable boundary experiment'), data['quote'], now=NOW)
    assert close['status'] == 'PREPARED', close
    sell = intent_for(engine, close['client_id'])
    assert asyncio.run(engine.dispatch(sell.client_id, data['quote'], now=NOW)) == 'OPEN'
    venue.fill(sell, buy.quantity, data['quote'], NOW, fill_id='exit-fill')
    assert engine.reconcile(venue.snapshot(NOW), now=NOW)['reconciled']
    assert ledger(engine).position is None


def run(output):
    if not output.is_absolute() or output.resolve() != output or output.exists():
        raise ValueError('NEW_CANONICAL_OUTPUT_REQUIRED')
    if any(line.split(':')[0].strip() != 'lo'
           for line in Path('/proc/net/dev').read_text().splitlines()[2:]):
        raise ValueError('NETWORK_ISOLATION_REQUIRED')
    output.mkdir(mode=0o700)
    if shutil.disk_usage(output).free < 400 * 1024**2:
        raise ValueError('PROBE_REQUIRES_400_MIB_FREE_DISK')
    affinity = sorted(os.sched_getaffinity(0))[:2]
    os.sched_setaffinity(0, affinity)
    result = {'version': 'telemetry-boundary-probe-v1', 'status': 'RUNNING',
              'python': sys.version.split()[0], 'sqlite': sqlite3.sqlite_version,
              'cpu_affinity': affinity, 'provider_calls': False, 'live_enabled': False,
              'scope': 'Local disposable storage experiment; no host or end-to-end timing proof',
              'sizes_mib': SIZES, 'samples_per_case': SAMPLES, 'cases': [],
              'disposable_case_databases_retained': False}
    save(output / 'result.json', result)
    original = restore._ROW_ENCODINGS, restore._TEXT_ENCODINGS, restore._prefixes
    try:
        # Build actual order/fill/fee/receipt rows once, not fabricated financial padding.
        seed = output / 'seed'
        seed.mkdir()
        with owned(seed) as (engine, venue, data):
            round_trip(engine, venue, data)
            with engine.journal.read() as db:
                config = json.loads(db.execute('SELECT config_json FROM execution_control').fetchone()[0])
                result['fixture_financial_digest'], result['fixture_rows'] = financial_digest(db)
            source = engine.journal.path
        from app.options.engine import OptionJournal
        for mib in SIZES:
            # Alternate ordering to reduce a fixed first/second arm bias.
            modes = ('inline', 'detached') if mib != 112 else ('detached', 'inline')
            pair = {}
            for mode in modes:
                directory = output / f'{mib}-{mode}'
                directory.mkdir()
                path = directory / 'options.db'
                # The fixture enrolled its fence during dispatch. It is now
                # stopped, so copy both files of that consistent disposable pair.
                for old, new in ((source, path),
                                 (restore.authority_path(source), restore.authority_path(path))):
                    with closing(sqlite3.connect(old)) as src, closing(sqlite3.connect(new)) as dst:
                        src.backup(dst)
                journal = OptionJournal(path, config)
                with journal.write() as db:
                    db.execute(f'CREATE TABLE {TABLE}(id INTEGER PRIMARY KEY,'
                               'started_at TEXT NOT NULL,payload_json TEXT NOT NULL)')
                with closing(sqlite3.connect(directory / 'telemetry.db')) as sidecar:
                    if mode == 'detached':
                        # Seed directly into diagnostics to avoid copying/deleting
                        # hundreds of MiB. Same generator, schema, clocks and rows.
                        # This explicitly does NOT test migration of an old journal.
                        sidecar.execute(f'CREATE TABLE {TABLE}(id INTEGER PRIMARY KEY,'
                                        'started_at TEXT NOT NULL,payload_json TEXT NOT NULL)')
                        rows = seed_capacity(SimpleNamespace(write=lambda: sidecar), mib)
                        assert sidecar.execute(f'SELECT count(*) FROM {TABLE}').fetchone()[0] == rows
                    else:
                        rows = seed_capacity(journal, mib)
                    restore._ROW_ENCODINGS = restore.RowEncodings()
                    restore._TEXT_ENCODINGS = restore._TextEncodingCache(max_bytes=32 * 1024**2)
                    restore._prefixes = ()
                    gc.collect()
                    cold = time.monotonic()
                    journal.enable_restore_fence(now=NOW)
                    case = {'mode': mode, 'seed_mib': mib, 'retained_timing_rows': rows,
                            'verification_seconds': time.monotonic() - cold, 'samples': []}
                    for index in range(SAMPLES):
                        started, cpu = time.monotonic(), time.process_time()
                        with journal.write() as db:
                            db.execute('UPDATE execution_control SET halt_reason=? WHERE id=1',
                                       (f'DISPOSABLE_BOUNDARY_{index}',))
                            if mode == 'inline':
                                db.execute(f'INSERT INTO {TABLE}(started_at,payload_json) VALUES(?,?)',
                                           (NOW.isoformat(), json.dumps({'sample': index})))
                        owner_seconds = time.monotonic() - started
                        if mode == 'detached':
                            sidecar.execute(f'INSERT INTO {TABLE}(started_at,payload_json) VALUES(?,?)',
                                            (NOW.isoformat(), json.dumps({'sample': index})))
                            sidecar.commit()
                        case['samples'].append({'owner_seconds': owner_seconds,
                            'total_seconds': time.monotonic() - started,
                            'cpu_seconds': time.process_time() - cpu})
                    with journal.read(verify_restore=True) as db:
                        assert restore._digest(db) == legacy_digest(db)
                        pair[mode] = financial_digest(db)[0]
                        inline_count = db.execute(f'SELECT count(*) FROM {TABLE}').fetchone()[0]
                    retained = inline_count if mode == 'inline' else sidecar.execute(f'SELECT count(*) FROM {TABLE}').fetchone()[0]
                    assert retained == rows + SAMPLES
                    case['v1_financial_fence_verified'] = True
                    case['retained_rows_verified'] = retained
                    case['median_owner_seconds'] = statistics.median(s['owner_seconds'] for s in case['samples'])
                    case['median_total_seconds'] = statistics.median(s['total_seconds'] for s in case['samples'])
                    result['cases'].append(case)
                    save(output / 'result.json', result)
                    print(json.dumps({k: v for k, v in case.items() if k != 'samples'}), flush=True)
                # Keep result receipts, not six regenerable copies of the fixture.
                shutil.rmtree(directory)
            assert pair['inline'] == pair['detached']
        result['paired_financial_contents_equal'] = True
        result['status'] = 'EXPERIMENT_RECORDED'
    except BaseException as exc:
        result['status'] = 'FAILED'
        result['error_class'] = type(exc).__name__
        result['sqlite_errorname'] = getattr(exc, 'sqlite_errorname', None)
        raise
    finally:
        restore._ROW_ENCODINGS, restore._TEXT_ENCODINGS, restore._prefixes = original
        save(output / 'result.json', result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    run(parser.parse_args().output)
