"""Seal/recheck one disposable soak's stopped owner inside its pinned image.

The host supplies the artifact manifest read-only. Fixture settings are rebuilt
from the image, not accepted from a success flag or from the stored journal.
This is offline fixture evidence, never permission to install or resume PAPER.
"""

import argparse
import hashlib
import importlib.machinery
import importlib.metadata
import importlib.util
import json
import re
import sqlite3
import sys
from contextlib import closing
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def fixture_imports():
    """Expose only the in-image fixture namespace, not the app source checkout."""
    dependencies = ROOT / 'qualification-deps'
    if dependencies.is_dir():
        # Append, never shadow the standard library or runtime site-packages.
        # Native children use a new isolated interpreter and never inherit this.
        if str(dependencies) not in sys.path:
            sys.path.append(str(dependencies))
        for line in (ROOT / 'requirements-qualification.lock').read_text().splitlines():
            if line and not line.startswith('#'):
                name, version = line.split('==')
                if importlib.metadata.version(name) != version:
                    raise ValueError('QUALIFICATION_DEPENDENCY_MISMATCH')
    spec = importlib.machinery.PathFinder.find_spec('tests', [str(ROOT)])
    if spec is None:
        raise ValueError('IN_IMAGE_FIXTURE_NAMESPACE_REQUIRED')
    sys.modules['tests'] = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(ROOT / 'tests'))


def module(name):
    spec = importlib.util.spec_from_file_location(name.replace('-', '_'), ROOT / 'scripts' / (name + '.py'))
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def fixture_settings(output):
    from test_combined_session_feed import combined
    from test_contract_catalog import captures

    settings, policy = combined(captures.__wrapped__())
    raw = settings.model_dump()
    raw['limits']['population_id'] = 'offline-duration-capacity-v1'
    raw['key_file'] = str(output / 'synthetic-key')
    raw['runtime']['feed_file'] = str(output / 'collector/feed.json')
    settings = type(settings).model_validate(raw)
    policy = type(policy).model_validate(
        policy.model_dump() | {'population_id': settings.limits.population_id})
    return settings, policy


def contract(output, manifest, *, trial=None):
    """Check the effective fixture configuration, including its unique venue."""
    from app.execution import checkpoint
    from app.options.engine import OptionJournal

    host = module('paper-soak-host')
    terminal = module('paper-terminal-evidence')
    host.checked_manifest(manifest)
    host.verify_runtime_inputs(ROOT, manifest)
    profile = manifest['profile']
    if (profile == 'entry-repeat') != (type(trial) is int and 1 <= trial <= 3):
        raise ValueError('EXACT_QUALIFICATION_TRIAL_REQUIRED')
    settings, policy = fixture_settings(output)
    for path, expected in ((output / 'owner/runtime.json', settings.model_dump(mode='json')),
                           (output / 'policy.json', policy.model_dump(mode='json'))):
        with checkpoint.private_file(path, max_bytes=1024**2) as source:
            if json.load(source) != expected:
                raise ValueError('QUALIFICATION_FIXTURE_CONFIGURATION_CHANGED')
    venue = output / 'owner/venue.db'
    with checkpoint.private_file(venue, max_bytes=terminal.MAX_FILE_BYTES), closing(
        sqlite3.connect(venue.as_uri() + '?mode=ro', uri=True)
    ) as db:
        db.execute('PRAGMA query_only=ON')
        meta = json.loads(db.execute('SELECT meta FROM option_fixture_control WHERE id=1').fetchone()[0])
    if (not re.fullmatch(r'[0-9a-f]{32}', meta.get('venue_id', ''))
            or meta.get('limits') != settings.limits.model_dump(mode='json')
            or meta.get('initial_capital') != str(settings.execution.capital)):
        raise ValueError('QUALIFICATION_FIXTURE_VENUE_CHANGED')
    expected = {'schema': OptionJournal.schema, 'capital': str(settings.execution.capital),
                'limits': settings.limits.model_dump(mode='json'),
                'policy': settings.execution.model_dump(mode='json'),
                'venue_id': meta['venue_id'], 'venue_path': str(venue)}
    return terminal.checked_contract({
        **{k: manifest[k] for k in ('profile', 'release', 'image_id',
                                    'application_manifest_sha256', 'workload_sha256', 'resources')},
        'run_id': manifest['run_id'] + (f'-trial-{trial}' if trial else ''),
        'configuration_sha256': hashlib.sha256(terminal.canonical(expected)).hexdigest(),
    })


def seal(output, manifest, window, *, trial=None):
    terminal = module('paper-terminal-evidence')
    expected = contract(output, manifest, trial=trial)
    result = terminal.seal(output / 'owner/options.db', output / 'terminal.json',
                           contract=expected, window=window)
    # Recheck through the same public API the stopped host verifier will use.
    terminal.verify(output / 'owner/options.db', output / 'terminal.json',
                    expected_sha256=result['receipt_sha256'], expected_contract=expected,
                    expected_window=window)
    return result


def verify(output, manifest, *, expected_pin, expected_window, trial=None):
    terminal = module('paper-terminal-evidence')
    expected = contract(output, manifest, trial=trial)
    # Read original rows before verifying their sealed bytes. The final verifier
    # then rejects any source change, rather than trusting a worker success flag.
    activity = activity_evidence(output, manifest, expected_window) if manifest.get('activity_profile') else None
    result = terminal.verify(output / 'owner/options.db', output / 'terminal.json',
                             expected_sha256=expected_pin, expected_contract=expected,
                             expected_window=expected_window)
    return result | ({'activity_evidence': activity} if activity is not None else {})


def running_report(report, start, last_fill, seconds):
    """Require a current financial publication before the planned reporting stop."""
    stop = start + timedelta(seconds=seconds)
    margin = (stop - last_fill).total_seconds()
    if margin < 10:
        raise ValueError('ACTIVITY_EXIT_MARGIN_REQUIRED')
    expected = {'status': 'RECORDED', 'entry_fills': 2, 'exit_fills': 2,
                'completed_round_trips': 2, 'carry_in_exits': 0}
    publication = report.get('publication') or {}
    if (report.get('report_source') != 'PUBLISHED_DASHBOARD'
            or report.get('accounting') != 'VERIFIED' or report.get('account_total_fills') != 4
            or report.get('run_execution') != expected or report.get('window_start') != start.isoformat()
            or publication.get('publication_state') != 'CURRENT'
            or not last_fill <= datetime.fromisoformat(publication['published_at'])
            <= datetime.fromisoformat(report['window_end']) < stop):
        raise ValueError('ACTIVITY_RUNNING_REPORT_REQUIRED')
    return {'window_end': report['window_end'], 'published_at': publication['published_at'],
            'last_fill_at': last_fill.isoformat(), 'exit_margin_seconds': margin}


def activity_evidence(output, manifest, window):
    """Reconstruct scheduled same-owner fills from native rows, not progress JSON."""
    from app.execution import incremental_restore, restore
    from app.mixed.observer import PortfolioAccountingObserver
    from app.mixed.portfolio_store import intent
    from soak_worker import BASE, decision_coverage

    host = module('paper-soak-host')
    host.checked_manifest(manifest)
    if manifest.get('activity_profile') != host.ACTIVITY_PROFILE:
        raise ValueError('ACTIVITY_CONTRACT_REQUIRED')
    slots = host.activity_slots(manifest['profile'])
    start, end = (datetime.fromisoformat(window[k]) for k in ('start', 'end'))
    seconds = host.workload_seconds(manifest['profile'], manifest['activity_profile'])
    if start != BASE or (end - start).total_seconds() < seconds:
        raise ValueError('ACTIVITY_COMPLETE_WINDOW_REQUIRED')
    path = output / 'owner/options.db'
    settings, _ = fixture_settings(output)
    observer = PortfolioAccountingObserver(path, settings.limits.population_id, clock=lambda: end, native_journal=True)
    view = observer.report(limit=5)
    if view.get('accounting') != 'VERIFIED' or view.get('positions') or view.get('fill_count') != 2 * len(slots):
        raise ValueError('ACTIVITY_FLAT_ACCOUNTING_REQUIRED')
    with observer.read() as db:
        orders = db.execute('SELECT * FROM execution_portfolio_orders ORDER BY rowid').fetchall()
        if len(orders) != 2 * len(slots):
            raise ValueError('ACTIVITY_EXACT_ORDER_COUNT_REQUIRED')
        entries, exits = {}, {}
        last_fill = start
        for row in orders:
            original = intent(row)
            observation = json.loads(row['observation_json'] or '{}')
            fills = observation.get('fills', [])
            if (row['status'] != 'FILLED' or row['active_play'] is not None or len(fills) != 1
                    or not start <= datetime.fromisoformat(fills[0]['occurred_at']) <= end):
                raise ValueError('ACTIVITY_COMPLETE_NATIVE_FILLS_REQUIRED')
            last_fill = max(last_fill, datetime.fromisoformat(fills[0]['occurred_at']))
            collection = entries if original.side == 'BUY' else exits
            if row['play_id'] in collection:
                raise ValueError('ACTIVITY_DUPLICATE_PLAY_EFFECT')
            collection[row['play_id']] = original
        if set(entries) != set(exits) or len(entries) != len(slots):
            raise ValueError('ACTIVITY_SAME_OWNER_ROUND_TRIPS_REQUIRED')
        observed = sorted(int(i.prepared_at.timestamp()) // 300 - int(BASE.timestamp()) // 300 for i in entries.values())
        if observed != list(slots) or any(exits[k].prepared_at <= entry.prepared_at for k, entry in entries.items()):
            raise ValueError('ACTIVITY_ENTRY_SCHEDULE_CHANGED')
        coverage = decision_coverage(db, BASE, seconds)
        if not coverage['target_met']:
            raise ValueError('ACTIVITY_DECISION_COVERAGE_REQUIRED')
        counts = {name: db.execute('SELECT COUNT(*) FROM ' + name).fetchone()[0] for name in
                  ('execution_portfolio_orders', 'execution_model_calls', 'execution_snapshots',
                   'execution_events', 'execution_mixed_runtime_inputs', 'execution_option_runtime_slots')}
    with closing(sqlite3.connect(restore.authority_path(path).as_uri() + '?mode=ro', uri=True)) as authority:
        if authority.execute('SELECT schema FROM restore_authority').fetchone()[0] != incremental_restore.AUTHORITY_SCHEMA:
            raise ValueError('ACTIVITY_ROW_CHECKPOINT_REQUIRED')
    for offset in slots:
        from soak_diagnostics import entry_diagnostic
        diagnostic = entry_diagnostic(path, f'degen:{int(BASE.timestamp()) // 300 + offset}:portfolio:0')
        if host.entry_margin(diagnostic)['status'] != 'MET':
            raise ValueError('ACTIVITY_ORIGINAL_ENTRY_MARGIN_REQUIRED')
    live = {}
    if manifest['profile'] == 'entry':
        report = json.loads(host.harness_module().read(output / 'latest-report.json'))
        live['running_report'] = running_report(report, start, last_fill, seconds)
    return {'status': 'VERIFIED', 'profile': host.ACTIVITY_PROFILE, 'entry_slots': observed, **live,
            'completed_round_trips': len(entries), 'storage_profile': 'row-checkpoint-v1',
            'counts': counts, 'decision_coverage': coverage}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--pin', required=True)
    parser.add_argument('--start', required=True)
    parser.add_argument('--end', required=True)
    parser.add_argument('--trial', type=int, choices=(1, 2, 3))
    args = parser.parse_args()
    # Only immutable in-image fixtures; never load code from evidence mounts.
    fixture_imports()
    result = verify(args.output, json.loads(args.manifest.read_text()), expected_pin=args.pin,
                    expected_window={'start': args.start, 'end': args.end}, trial=args.trial)
    print(json.dumps(result, sort_keys=True))
