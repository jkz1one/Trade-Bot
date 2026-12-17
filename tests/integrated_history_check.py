"""Bounded combined native-history/execution/publication diagnostic.

Synthetic clocks skip waiting between slots only. Native entry and observer
deadlines remain unchanged. This is not continuous-duration qualification.
"""

import asyncio
import json
import os
import resource
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from datetime import datetime, timedelta

# Keep this module light. The migration interpreter needs only the installed
# storage modules, without the market fixture, trader or dashboard imports.
PROFILE = 'six-lifecycle-integrated-history-v5'


def save(path, value):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n')
    temporary.replace(path)


def seed(output, *, inputs=2500):
    from test_paper_activity_market import fixture_market, seed_market

    if inputs not in (250, 2500) or output.exists():
        raise ValueError('NEW_DECLARED_INTEGRATED_FIXTURE_REQUIRED')
    output.mkdir(mode=0o700)
    started = time.monotonic()
    result = {'profile': PROFILE, 'status': 'RUNNING',
              'history_inputs': inputs, 'history_snapshots': 4 * inputs,
              'clock': 'REAL_ELAPSED_WITH_SYNTHETIC_INTERSLOT_JUMPS',
              'provider_calls': False, 'live_enabled': False,
              'continuous_duration_qualified': False, 'observations': []}
    save(output / 'integrated-result.json', result)
    try:
        fixture = fixture_market.__wrapped__(output)
        fixture.history_inputs = inputs
        if inputs == 2500:
            fixture.publication_padding_mib = 256
        seeded_at = seed_market(fixture)
        result.update(phase='SEEDED', preparation_pid=os.getpid(), started_monotonic=started,
                      seed_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                      seeded_at=seeded_at.isoformat(), history_seed=fixture.history_seed,
                      publication_padding_rows=getattr(fixture, 'publication_padding_rows', 0))
    except BaseException as exc:
        result.update(status='FAILED', error_class=type(exc).__name__, error=str(exc)[:240])
        raise
    finally:
        result['elapsed_seconds'] = time.monotonic() - started
        save(output / 'integrated-result.json', result)


def migrate_market(output, at):
    from app.execution import incremental_restore, packet_history, telemetry_store

    receipts = []
    for migration in (telemetry_store, packet_history, incremental_restore):
        at += timedelta(microseconds=1)
        receipt = migration.migrate_stopped(output / 'owner/options.db', now=at)
        if receipt['status'] != 'MIGRATED':
            raise ValueError('FRESH_STOPPED_MIGRATION_REQUIRED')
        receipts.append(receipt)
    return at, receipts[0]['archive_count']


def _claim(output, inputs, expected, phase):
    # One controller, fresh private directory, sequential checked children.
    # Consume the marker before any migration or trade. Never resume a partial phase.
    path = output / 'integrated-result.json'
    result = json.loads(path.read_text())
    if (inputs not in (250, 2500) or result.get('profile') != PROFILE
            or result['status'] != 'RUNNING' or result.get('phase') != expected
            or result['history_inputs'] != inputs or result['history_snapshots'] != 4 * inputs
            or result['history_seed']['collector_attempts'] != inputs or result['observations']
            or (inputs == 2500 and result['publication_padding_rows'] != 68584)
            or (expected == 'PREPARED' and result.get('archive_count') != result['publication_padding_rows'])):
        raise ValueError('FRESH_PREPARED_HISTORY_REQUIRED')
    result['phase'] = phase
    save(path, result)
    return result


def migrate_seeded(output, *, inputs=2500):
    result = _claim(output, inputs, 'SEEDED', 'MIGRATING')
    try:
        result['migration_pid'] = os.getpid()
        result['sqlite_version'] = sqlite3.sqlite_version
        with closing(sqlite3.connect(':memory:')) as db:
            result['sqlite_default_secure_delete'] = db.execute('PRAGMA secure_delete').fetchone()[0]
        at, count = migrate_market(output, datetime.fromisoformat(result['seeded_at']))
        if count != result['publication_padding_rows']:
            raise ValueError('MIGRATED_PADDING_COUNT_MISMATCH')
        result.update(phase='PREPARED', prepared_at=at.isoformat(), archive_count=count)
    except BaseException as exc:
        result.update(status='FAILED', error_class=type(exc).__name__, error=str(exc)[:240])
        raise
    finally:
        result['migration_peak_rss_kib'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        result['elapsed_seconds'] = time.monotonic() - result['started_monotonic']
        save(output / 'integrated-result.json', result)


def prepare(output, *, inputs=2500):
    seed(output, inputs=inputs)
    migrate_seeded(output, inputs=inputs)


def run(output, *, inputs=2500):
    """Standalone logic diagnostic. Only the controller isolates all three phases."""
    prepare(output, inputs=inputs)
    return run_prepared(output, inputs=inputs)


def run_prepared(output, *, inputs=2500):
    result = _claim(output, inputs, 'PREPARED', 'LIFECYCLE')
    started = result['started_monotonic']

    import pytest
    import soak_worker
    from accumulated_entry_check import observation, publication_check
    from published_reader_check import PublishedReadProcess
    from test_paper_activity_market import (
        fixture_market,
        test_native_same_owner_completes_all_six_hourly_round_trips,
    )

    from app.mixed.dashboard_snapshot import DashboardPublisher

    fixture = fixture_market.__wrapped__(output)
    fixture.history_inputs = inputs
    fixture.history_seed = result['history_seed']
    fixture.prepared_at = datetime.fromisoformat(result['prepared_at'])
    fixture.publication_padding_rows = result['publication_padding_rows']
    fixture.native_steps = []
    publisher = None
    reader = None

    def inspect(clock):
        nonlocal publisher
        record = {'started_at': clock().isoformat(), 'status': 'RUNNING',
                  'started_monotonic': time.monotonic()}
        phase_started = time.monotonic()
        try:
            if publisher is None:
                publisher = DashboardPublisher(output / 'owner', output / 'dashboard',
                    os.getuid(), os.getgid(), create=True, clock_source=clock)
                record['publisher_startup_seconds'] = time.monotonic() - phase_started
                phase_started = time.monotonic()
            receipt = publisher.publish()
            record.update(publication_seconds=time.monotonic() - phase_started,
                          source_capture=receipt['source_capture'], fills=receipt['fills'],
                          verification_worker=receipt['verification_worker'],
                          verification_worker_startup_seconds=receipt['verification_worker_startup_seconds'])
            phase_started = time.monotonic()
            # Deployment serves dashboard reads in its own process. Keep the same
            # CPU allowance and original two-second read bound without adding a
            # synthetic renderer thread to the native owner's Python interpreter.
            report = reader.read(clock())
            record.update(read_seconds=time.monotonic() - phase_started,
                          dashboard_status=report['status'], dashboard_reason=report.get('reason'),
                          reader_pid=report['pid'], reader_started_monotonic=report['started_monotonic'],
                          reader_finished_monotonic=report['finished_monotonic'])
            if report.get('status') != 'OK' or report.get('accounting') != 'VERIFIED':
                raise ValueError('INTEGRATED_DASHBOARD_UNAVAILABLE')
            record.update(status='VERIFIED', account_fills=report['fill_count'])
        except BaseException as exc:
            record.update(status='FAILED', error_class=type(exc).__name__, error=str(exc)[:240],
                          phase_seconds=time.monotonic() - phase_started,
                          source_capture=getattr(publisher, 'capture_metrics', None))
            raise
        finally:
            record['finished_monotonic'] = time.monotonic()
            result['observations'].append(record)

    async def observe(clock):
        try:
            await asyncio.to_thread(inspect, clock)
        finally:
            save(output / 'integrated-result.json', result)

    fixture.step_observer = observe
    try:
        reader = PublishedReadProcess(output / 'dashboard')
        result['reader_process'] = {'pid': reader.process.pid, 'owner_pid': os.getpid(),
                                    'startup_seconds': reader.startup_seconds}
        with pytest.MonkeyPatch.context() as patch:
            test_native_same_owner_completes_all_six_hourly_round_trips(fixture, patch)
        publisher.close()
        publisher = None
        reader.close()
        reader = None
        result.update(observation(output), history_seed=fixture.history_seed)
        result['entry_halted_after_reopen'] = result.pop('entry_halted_at_stop')
        result['overlapping_steps'] = sum(
            max(native['started_monotonic'], observed['started_monotonic'])
                < min(native['finished_monotonic'], observed['finished_monotonic'])
            for native, observed in zip(fixture.native_steps, result['observations'], strict=True))
        result['reader_overlapping_steps'] = sum(
            max(native['started_monotonic'], observed['reader_started_monotonic'])
                < min(native['finished_monotonic'], observed['reader_finished_monotonic'])
            for native, observed in zip(fixture.native_steps, result['observations'], strict=True))
        if min(result['overlapping_steps'], result['reader_overlapping_steps']) < 6:
            raise ValueError('INTEGRATED_EXECUTION_OBSERVATION_OVERLAP_REQUIRED')
        with closing(sqlite3.connect((output / 'owner/options.db').as_uri() + '?mode=ro', uri=True)) as db:
            result['counts'] = {table: db.execute('SELECT COUNT(*) FROM ' + table).fetchone()[0]
                for table in ('execution_snapshots', 'execution_mixed_runtime_inputs',
                              'execution_option_scope_runtime_inputs')}
        if (result['counts']['execution_snapshots'] < 4 * inputs
                or result['counts']['execution_mixed_runtime_inputs'] < inputs
                or result['counts']['execution_option_scope_runtime_inputs'] < inputs):
            raise ValueError('INTEGRATED_NATIVE_HISTORY_REQUIRED')
        if (len(result['entries']) != 6 or any(
                entry['transport_status'] != 'COMPLETE' or entry['transport_seconds'] <= 0
                or entry['remaining_at_spawn_seconds'] < 2 * entry['transport_seconds']
                for entry in result['entries'])):
            raise ValueError('INTEGRATED_NATIVE_ENTRY_MARGIN_REQUIRED')
        at = soak_worker.BASE + timedelta(seconds=soak_worker.NOMINAL_SECONDS)
        # Refresh after the stopped owner's final fence before a fresh reader.
        with closing(DashboardPublisher(output / 'owner', output / 'dashboard',
                     os.getuid(), os.getgid(), clock_source=lambda: at)) as terminal:
            result['terminal_publication'] = terminal.publish()
        child = ("import json,sys,time;from pathlib import Path;from datetime import datetime;"
                 "from app.mixed.dashboard_projection import PublishedObserver;start=time.monotonic();"
                 "b=json.loads(Path(sys.argv[1]).with_name('binding.json').read_text());"
                 "v=PublishedObserver(Path(sys.argv[1]),sys.argv[2],binding=b,clock=lambda:datetime.fromisoformat(sys.argv[3])).report(limit=100);"
                 "print(json.dumps({'elapsed_seconds':time.monotonic()-start,**{k:v.get(k) for k in ('status','accounting','fill_count','reason')}}))")
        cold = subprocess.run([sys.executable, '-I', '-W', 'error', '-c', child,
            str(output / 'dashboard/options.db'), fixture.settings.limits.population_id, at.isoformat()],
            capture_output=True, text=True, timeout=15, check=True)
        result['cold_reader'] = json.loads(cold.stdout)
        if (result['cold_reader'].get('status') != 'OK'
                or result['cold_reader'].get('accounting') != 'VERIFIED'
                or result['cold_reader'].get('fill_count') != 12):
            raise ValueError('INTEGRATED_COLD_ACCOUNTING_REQUIRED')
        result['checkpoint_proof'] = fixture.proof.module('paper-recovery-check').checkpoint_proof(output)
        if inputs == 2500:
            if not fixture.proof.module('paper-recovery-check').integrated_passed(result):
                raise ValueError('INTEGRATED_OPERATING_MARGIN_REQUIRED')
            result['publication_check'] = publication_check(output, fixture.publication_padding_rows)
        result.update(status='INTEGRATED_HISTORY_PASSED', phase='COMPLETE', completed_round_trips=6,
                      final_accounting='VERIFIED_FLAT')
    except BaseException as exc:
        result.update(status='FAILED', error_class=type(exc).__name__, error=str(exc)[:240])
        try:
            result.update(observation(output))
        except (OSError, sqlite3.Error, KeyError, ValueError) as diagnostic:
            result['diagnostic_error_class'] = type(diagnostic).__name__
        raise
    finally:
        if publisher is not None:
            publisher.close()
        if reader is not None:
            reader.close()
        if hasattr(fixture, 'history_seed'):
            result['history_seed'] = fixture.history_seed
        result['native_steps'] = fixture.native_steps
        result['elapsed_seconds'] = time.monotonic() - started
        save(output / 'integrated-result.json', result)
    return result
