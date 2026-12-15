"""Six native lifecycles before endurance; accelerated slots, real entry deadlines."""

import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from datetime import timedelta

import pytest
import soak_worker
from test_paper_activity_market import (
    fixture_market,
    test_native_same_owner_completes_all_six_hourly_round_trips,
)


def publication_check(output, padding_rows):
    """Bounded financial-history publication with explicitly labeled page padding.

    This is neither authentic input history nor continuous-duration evidence.
    Real selected financial rows and all original deadlines remain in use.
    """
    from app.mixed import dashboard_snapshot as snapshot
    from app.options.runtime_cli import load

    source, destination = output / 'owner', output / 'publication'
    at = soak_worker.BASE + timedelta(seconds=soak_worker.NOMINAL_SECONDS)
    settings = load(source / 'runtime.json')
    def identity():
        files = {}
        for path in source.iterdir():
            if path.is_file():
                with path.open('rb') as stream:
                    files[path.name] = hashlib.file_digest(stream, 'sha256').hexdigest()
        return files

    before = identity()
    original = snapshot._materialize_selected_tables
    result = {'status': 'RUNNING', 'profile': 'financial-publication-v1',
              'source_padding_mib': 256, 'source_padding_rows': padding_rows,
              'source_padding_kind': 'SYNTHETIC_DIAGNOSTIC_NOT_MARKET_HISTORY',
              'source_bytes': (source / 'options.db').stat().st_size,
              'writer_probes': 0, 'publications': [], 'injected_private_delay_seconds': .6}

    def delayed(db, tables, **kwargs):
        with closing(sqlite3.connect(source / 'options.db', timeout=0)) as writer:
            writer.execute('BEGIN EXCLUSIVE')
            writer.commit()
        result['writer_probes'] += 1
        time.sleep(.6)  # Private work exceeds .5s without consuming the source lease.
        return original(db, tables, **kwargs)

    try:
        with closing(snapshot.DashboardPublisher(source, destination, os.getuid(), os.getgid(),
                     create=True, clock_source=lambda: at)) as publisher:
            for index in range(3):
                started = time.monotonic()
                with pytest.MonkeyPatch.context() as patch:
                    patch.setattr(snapshot, '_materialize_selected_tables', delayed)
                    receipt = publisher.publish()
                result['publications'].append({'trial': index + 1,
                    'elapsed_seconds': time.monotonic() - started,
                    'source_capture': receipt['source_capture'], 'status': receipt['status'],
                    'fills': receipt['fills'], 'held_plays': receipt['held_plays'],
                    'display_bytes': receipt['display_database_bytes']})
        # A fresh process has no inherited accounting/model-validation cache.
        child = ("import json,sys;from datetime import datetime;from pathlib import Path;"
                 "from app.mixed.observer import MixedObserver;"
                 "v=MixedObserver(Path(sys.argv[1]),sys.argv[2],clock=lambda:datetime.fromisoformat(sys.argv[3])).report(limit=100);"
                 "print(json.dumps({k:v.get(k) for k in ('status','accounting','fill_count','reason')}))")
        cold = subprocess.run([sys.executable, '-I', '-W', 'error', '-c', child,
            str(destination / 'options.db'), settings.limits.population_id, at.isoformat()],
            capture_output=True, text=True, timeout=15, check=True)
        result['cold_reader'] = json.loads(cold.stdout)
        if (result['cold_reader'].get('status') != 'OK'
                or result['cold_reader'].get('accounting') != 'VERIFIED'
                or result['cold_reader'].get('fill_count') != 12):
            raise ValueError('ACCUMULATED_COLD_DASHBOARD_REQUIRED')
        if (result['source_bytes'] < 256 * 1024**2 or result['writer_probes'] != 3
                or any(r['status'] != 'PUBLISHED' or r['fills'] != 12 or r['held_plays'] != 0
                       for r in result['publications'])):
            raise ValueError('ACCUMULATED_PUBLICATION_REQUIRED')
        result['status'] = 'FINANCIAL_PUBLICATION_PASSED'
    except BaseException as exc:
        result.update(status='FAILED', error_class=type(exc).__name__, error=str(exc)[:240])
        raise
    finally:
        result['source_unchanged'] = identity() == before
        (output / 'publication-check.json').write_text(json.dumps(result, indent=2) + '\n')
    if not result['source_unchanged']:
        raise ValueError('ACCUMULATED_PUBLICATION_CHANGED_OWNER')
    return result


def observation(output):
    result = {}
    with closing(sqlite3.connect((output / 'owner/options.db').as_uri() + '?mode=ro', uri=True)) as db:
        result['orders'] = dict(db.execute('SELECT status,COUNT(*) FROM execution_portfolio_orders GROUP BY status'))
        result['model_calls'] = db.execute('SELECT COUNT(*) FROM execution_model_calls').fetchone()[0]
        coverage = soak_worker.decision_coverage(db, soak_worker.BASE, soak_worker.NOMINAL_SECONDS)
        result['decision_coverage'] = coverage
        result['decision_slots'] = coverage['evaluated']
        result['total_retained_slots'] = db.execute('SELECT COUNT(*) FROM execution_option_runtime_slots').fetchone()[0]
        result['entry_halted_at_stop'] = db.execute('SELECT halted FROM execution_control').fetchone()[0]
    entries = []
    with closing(sqlite3.connect((output / 'owner/options.db.timings.db').as_uri() + '?mode=ro', uri=True)) as db:
        for raw, in db.execute("SELECT payload_json FROM execution_runtime_timings WHERE json_extract(payload_json,'$.kind')='CYCLE' ORDER BY id"):
            trace = json.loads(raw)
            phases = {s['phase']: s for s in trace['spans']}
            if 'NATIVE_ACCEPT_SPAWN' in phases:
                entries.append({'slot': trace['slot'],
                    'settlement_seconds': phases['ENTRY_SETTLEMENT_AND_RESERVATION']['elapsed_seconds'],
                    'remaining_at_spawn_seconds': phases['NATIVE_ACCEPT_SPAWN']['remaining_at_start_seconds'],
                    'transport_seconds': phases['NATIVE_ACCEPT_TRANSPORT']['elapsed_seconds'],
                    'transport_status': phases['NATIVE_ACCEPT_TRANSPORT']['status']})
    result['entries'] = entries
    return result


def run(output):
    if output.exists():
        raise ValueError('NEW_ACCUMULATION_DIRECTORY_REQUIRED')
    output.mkdir(mode=0o700)
    started = time.monotonic()
    result = {'profile': 'six-lifecycle-published-history-v2', 'status': 'RUNNING',
              'clock': 'REAL_ELAPSED_WITH_SYNTHETIC_INTERSLOT_JUMPS',
              'continuous_duration_qualified': False, 'provider_calls': False, 'live_enabled': False}
    try:
        result['preparation_storage'] = {'free_bytes': shutil.disk_usage(output).free,
                                         'required_free_bytes': 1024**3}
        if result['preparation_storage']['free_bytes'] < result['preparation_storage']['required_free_bytes']:
            raise ValueError('ACCUMULATED_FIXTURE_STORAGE_REQUIRED')
        fixture = fixture_market.__wrapped__(output)
        fixture.publication_padding_mib = 256
        with pytest.MonkeyPatch.context() as patch:
            test_native_same_owner_completes_all_six_hourly_round_trips(fixture, patch)
        result.update(observation(output))
        result['entry_halted_after_reopen'] = result.pop('entry_halted_at_stop')
        entries = result['entries']
        if (len(entries) != 6 or len({e['slot'] for e in entries}) != 6
                or any(e['transport_status'] != 'COMPLETE' or e['transport_seconds'] <= 0
                       or e['remaining_at_spawn_seconds'] < 2 * e['transport_seconds'] for e in entries)):
            raise ValueError('ACCUMULATED_NATIVE_ENTRY_MARGIN_REQUIRED')
        result['publication_check'] = publication_check(output, fixture.publication_padding_rows)
        result.update(status='ACCUMULATED_HISTORY_PASSED', completed_round_trips=6,
                      final_accounting='VERIFIED_FLAT')
    except BaseException as exc:
        result.update(status='FAILED', error_class=type(exc).__name__, error=str(exc)[:240])
        if 'entries' not in result:
            try:
                result.update(observation(output))
            except (OSError, ValueError, KeyError, sqlite3.Error) as diagnostic:
                result['diagnostic_error_class'] = type(diagnostic).__name__
        raise
    finally:
        result['elapsed_seconds'] = time.monotonic() - started
        (output / 'result.json').write_text(json.dumps(result, indent=2) + '\n')
    return result
