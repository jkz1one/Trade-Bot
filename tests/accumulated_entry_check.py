"""Six native lifecycles before endurance; accelerated slots, real entry deadlines."""

import json
import sqlite3
import time
from contextlib import closing

import pytest
import soak_worker
from test_paper_activity_market import (
    fixture_market,
    test_native_same_owner_completes_all_six_hourly_round_trips,
)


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
    result = {'profile': 'six-lifecycle-real-entry-clock-v1', 'status': 'RUNNING',
              'clock': 'REAL_ELAPSED_WITH_SYNTHETIC_INTERSLOT_JUMPS',
              'continuous_duration_qualified': False, 'provider_calls': False, 'live_enabled': False}
    try:
        fixture = fixture_market.__wrapped__(output)
        with pytest.MonkeyPatch.context() as patch:
            test_native_same_owner_completes_all_six_hourly_round_trips(fixture, patch)
        result.update(observation(output))
        result['entry_halted_after_reopen'] = result.pop('entry_halted_at_stop')
        entries = result['entries']
        if (len(entries) != 6 or len({e['slot'] for e in entries}) != 6
                or any(e['transport_status'] != 'COMPLETE' or e['transport_seconds'] <= 0
                       or e['remaining_at_spawn_seconds'] < 2 * e['transport_seconds'] for e in entries)):
            raise ValueError('ACCUMULATED_NATIVE_ENTRY_MARGIN_REQUIRED')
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
