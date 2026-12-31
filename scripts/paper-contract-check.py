"""Inspect a retained DEGEN decision or a reviewed December close on the published copy."""
import argparse
from collections import Counter
import json
import shutil
import sqlite3
import time
from contextlib import closing
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

DISPLAY = Path('/var/lib/trade-bot-dashboard-publish/connected-price-options-v1/options.db')
HANDOFF = Path('/root/paper-follow-1228/daily-handoff/previous-installation.json')
AT = '2026-12-29T15:55:16.320882+00:00'
# Only the reviewed full sessions. Do not extrapolate this window to early closes.
SESSIONS = ('2026-12-29', '2026-12-30', '2026-12-31')


def opening_slot(session):
    if session not in SESSIONS:
        raise ValueError('UNREVIEWED_SESSION')
    return int(datetime.fromisoformat(session + 'T14:30:00+00:00').timestamp()) // 300


OPEN = opening_slot(AT[:10])
IDENTITY = 'INSTRUMENT_OR_ZERO_DTE_IDENTITY_INELIGIBLE'
DELTA = 'DELTA_RANGE_OR_DIRECTION_INELIGIBLE'


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def project(frame, result, policy):
    require(result['reason'] == 'NO_ADMITTED_CONTRACT', 'DECISION_CHANGED')
    pairs = [(s, p) for s, p in zip(result['scans'], result['read_plans'], strict=True)
             if s['symbol'] == 'SPY' and s['version'] == 'degen-completed-bars-v1']
    (scan, plan), = pairs
    setup, = [o for o in scan['observations'] if o['status'] == 'CONFIRMED']
    side = setup['right']
    require(side in ('CALL', 'PUT') and setup['family'] == 'ORB_CONTINUATION'
            and plan['symbol'] == 'SPY' and plan['evaluated_at'] == scan['evaluated_at'],
            'SETUP_CHANGED')
    inventory, = [i for i in frame['inventories'] if i['symbol'] == 'SPY']
    low, high = (Decimal(str(policy[k])) for k in ('minimum_abs_delta', 'maximum_abs_delta'))
    require(0 < low <= high <= 1 and 1 <= len(inventory['contracts']) <= 32, 'POLICY_OR_INVENTORY')
    rows = []
    for item in inventory['contracts']:
        instrument = item['instrument']
        c = instrument['contract']
        right = c['right']
        require(right in ('CALL', 'PUT') and c['underlying'] == 'SPY', 'CONTRACT_CHANGED')
        codes = plan['exclusions'].get(instrument['instrument_id'], [])
        delta = None if item['delta'] is None else Decimal(str(item['delta']))
        require(delta is None or abs(delta) <= 1, 'INVALID_DELTA')
        rows.append(dict(right=right, matches_setup=right == side,
                         same_day=c['expiration'] == inventory['expiration'] == AT[:10],
                         strike=str(Decimal(str(c['strike']))), delta=None if delta is None else str(delta),
                         observed=item['greek_provenance'] == 'OBSERVED',
                         sign_ok=None if delta is None else (delta > 0 if right == 'CALL' else delta < 0),
                         in_band=None if delta is None else low <= abs(delta) <= high,
                         identity_exclusion=IDENTITY in codes, delta_exclusion=DELTA in codes,
                         other_exclusions=len(set(codes) - {IDENTITY, DELTA})))
    return dict(symbol='SPY', confirmed=side, close=str(Decimal(str(scan['last_close']))),
                abs_delta_band=[str(low), str(high)], planned=len(plan['instruments']),
                no_eligible_metadata='NO_ELIGIBLE_METADATA' in plan['issues'], contracts=rows)


def classify(scan, plan, inventory, right, policy, session):
    """Classify a confirmed side once. Never infer other strikes' Greeks."""
    require(right in ('CALL', 'PUT') and scan['symbol'] == plan['symbol']
            and scan['evaluated_at'] == plan['evaluated_at'], 'PLAN_MISMATCH')
    if scan['issues']:
        return 'scan_blocked'
    if any(i['contract']['right'] == right for i in plan['instruments']):
        return 'planned'
    if not inventory or inventory['expiration'] != session:
        return 'inventory_unavailable'
    matching = [m for m in inventory['contracts'] if m['instrument']['contract']['right'] == right]
    if not matching:
        return 'side_unavailable'
    if plan['issues'] != ['NO_ELIGIBLE_METADATA'] and plan['issues']:
        return 'other_block'
    low, high = (Decimal(str(policy[k])) for k in ('minimum_abs_delta', 'maximum_abs_delta'))
    require(0 < low <= high <= 1, 'INVALID_BAND')
    for item in matching:
        instrument = item['instrument']
        contract = instrument['contract']
        if (contract['expiration'] != session or contract['underlying'] != scan['symbol']
                or plan['exclusions'].get(instrument['instrument_id']) != [DELTA]
                or item['greek_provenance'] != 'OBSERVED' or item['delta'] is None):
            return 'other_block'
        delta = Decimal(str(item['delta']))
        if not (0 < abs(delta) <= 1 and (delta > 0) == (right == 'CALL')):
            return 'other_block'
        if low <= abs(delta) <= high:
            return 'other_block'
    return 'delta_only'


def blocking_codes(plan, inventory, right):
    """Keep combined reasons for this side, without exposing provider IDs."""
    known = {DELTA, IDENTITY, 'STRIKE_TOO_DISTANT', 'INVENTORY_BINDING_COVERAGE_OR_FRESHNESS',
             'CONTRACT_METADATA_STALE_DELAYED_OR_INCOMPLETE', 'OBSERVED_DELTA_REQUIRED',
             'OPTION_VOLUME_UNAVAILABLE_OR_LOW', 'OPEN_INTEREST_UNAVAILABLE_OR_LOW',
             'INVENTORY_CAPACITY_EXCEEDED', 'DUPLICATE_OR_CONFLICTING_CONTRACT_IDENTITY',
             'SCAN_TIME_OR_STRUCTURE_MISMATCH', 'OUTSIDE_FROZEN_QUOTE_CAPACITY'}
    codes = set(plan['issues']) - {'NO_ELIGIBLE_METADATA'}
    for row in inventory['contracts']:
        inst = row['instrument']
        if inst['contract']['right'] == right:
            codes.update(plan['exclusions'].get(inst['instrument_id'], ()))
    return sorted(codes & known) + (['UNCLASSIFIED'] if not codes or codes - known else [])


def collector(report):
    """The stopped reporter retains only a sample of sanitized failures."""
    counts = {r['status']: r['attempts'] for r in report.get('collection', [])}
    failures = report.get('collector_failures', [])
    groups = Counter()
    for f in failures:
        source = f.get('source_capture', {})
        causes = tuple((c.get('error_class'), c.get('http_status')) for c in source.get('causes', []))
        frame = (f.get('frames') or [{}])[-1]
        groups[(tuple(f.get('codes', [])), f.get('error_class'), source.get('stage'),
                causes, frame.get('file'), frame.get('line'))] += 1
    return dict(attempts=counts, sampled=len(failures), sample_groups=[
        dict(codes=codes, error=error, stage=stage, causes=causes, location=[file, line], count=n)
        for (codes, error, stage, causes, file, line), n in groups.most_common(5)])


def coverage(db, policy, report, session):
    """Regular session. Six warm-up slots, then 72 scheduled slots."""
    first = opening_slot(session)
    slots = dict(db.execute('SELECT slot,status FROM execution_option_runtime_slots '
                            'WHERE slot>=? AND slot<?', (first + 6, first + 78)))
    counts = Counter(slots.values())
    totals = {s: Counter() for s in ('SPY', 'QQQ')}
    blocks = []
    seen = set()
    # Read only the stored decision projections, never histories or model prompts.
    query = """SELECT started_at,status,json_extract(result_json,'$.scans','$.read_plans'),
               json_extract(inputs_json,'$.inventories') FROM execution_option_opportunities
               WHERE started_at>=? AND started_at<? LIMIT 73"""
    for stamp, status, raw, inputs in db.execute(query, (report['window_start'], report['window_end'])):
        slot = int(datetime.fromisoformat(stamp).timestamp()) // 300
        require(first + 6 <= slot < first + 78 and slot not in seen, 'DECISION_SLOT_MISMATCH')
        seen.add(slot)
        if status != 'COMPLETE' or raw is None:
            continue
        scans, plans = json.loads(raw)
        if not scans:
            continue
        by_symbol = {}
        for scan, plan in zip(scans, plans, strict=True):
            if scan.get('version') != 'degen-completed-bars-v1':
                continue
            symbol = scan['symbol']
            require(symbol in totals and symbol not in by_symbol, 'SCAN_MISMATCH')
            by_symbol[symbol] = (scan, plan)
        inventories = json.loads(inputs) if inputs else []
        for symbol, (scan, plan) in by_symbol.items():
            summary = totals[symbol]
            summary['scans'] += 1
            rights = {o['right'] for o in scan['observations'] if o['status'] == 'CONFIRMED'}
            if not rights:
                summary['scan_blocked' if scan['issues'] or not scan['observations'] else 'no_setup'] += 1
                continue
            inventory = [i for i in inventories if i['symbol'] == symbol]
            require(len(inventory) <= 1, 'DUPLICATE_INVENTORY')
            summary['confirmed_scans'] += 1
            for right in sorted(rights):
                category = classify(scan, plan, inventory[0] if inventory else None, right, policy, session)
                summary[right + '_' + category] += 1
                if category == 'other_block':
                    blocks.append((stamp, symbol, right, blocking_codes(plan, inventory[0], right)))
                if category == 'delta_only':
                    magnitudes = [abs(Decimal(str(m['delta']))) for m in inventory[0]['contracts']
                                  if m['instrument']['contract']['right'] == right]
                    label = ('high' if min(magnitudes) > Decimal(str(policy['maximum_abs_delta']))
                             else 'low' if max(magnitudes) < Decimal(str(policy['minimum_abs_delta']))
                             else 'mixed')
                    summary[right + '_delta_' + label] += 1
    require(len(seen) == report['decision_count'], 'DECISION_COUNT_MISMATCH')
    require(len(slots) + 6 == report['cycle_count'], 'SLOT_COUNT_MISMATCH')
    saved_counts = Counter()
    for row in report['cycle_outcomes']:
        status, = row['status']
        saved_counts[status] += row['count']
    require(saved_counts == counts + Counter(SKIPPED=6), 'SLOT_STATUS_MISMATCH')
    return dict(scheduled=72, missing=72 - len(slots), slots=dict(counts), decisions=len(seen),
                by_symbol=totals, other_blocks=sorted(blocks)[:12])


class StoppedReportRequired(ValueError):
    """Describe the same two reads that failed, without rereading a moving session."""

    def __init__(self, session, state, day, report):
        super().__init__('STOPPED_REPORT_REQUIRED')
        ny = ZoneInfo('America/New_York')
        observed = datetime.now(ny)
        review = datetime.fromisoformat(session + 'T16:10:00').replace(tzinfo=ny)
        kind = report.get('status')
        self.check = {
            'session': session, 'observed_at': observed.isoformat(timespec='seconds'),
            'review_at': review.isoformat(), 'before_review': observed < review,
            'day_done': day.get('done') is True, 'attention_set': bool(state.get('attention')),
            'report_status': kind if kind in ('CURRENT_SESSION_REPORT', 'SAVED_SESSION_REPORT') else 'UNKNOWN',
        }


def saved(directory, session):
    first = opening_slot(session)
    run_id = 'daily-' + session.replace('-', '')
    state = json.loads((directory / 'state.json').read_text())
    day = state['days'][session]
    report = json.loads((directory / f'{run_id}-report.json').read_text())
    require(day['run_id'] == report['run_id'] == run_id
            and report['live_enabled'] is False and report['container_id'] == day['container_id']
            and report['image_id'] == day['image_id'], 'SESSION_MISMATCH')
    if day.get('done') is not True or report.get('status') != 'SAVED_SESSION_REPORT':
        raise StoppedReportRequired(session, state, day, report)
    start, end = (datetime.fromisoformat(report[k]) for k in ('window_start', 'window_end'))
    require(first + 6 <= start.timestamp() / 300 < first + 7 and start < end
            and end.timestamp() / 300 < first + 90, 'WINDOW_MISMATCH')
    return report


IMAGE = 'sha256:592e1c417cbbc6b2c6eae6bdc5e3d37a526523504ebb19e919555b8bdb1580a2'
DEST = '/exports/connected-price-options-v1'
READER = """
import json, sys
from datetime import datetime, timezone
from pathlib import Path
from app.mixed.dashboard_reader import parse_binding, read_publication
from app.mixed.dashboard_projection import PublishedObserver
from app.mixed.dashboard_snapshot import connect_readonly
from contextlib import closing

binding = parse_binding(sys.argv[1])
directory = Path(binding['destination'])
clock = lambda: datetime.now(timezone.utc)
def project():
    view = PublishedObserver(directory / 'options.db', binding['population_id'],
                            binding=binding, clock=clock).report(limit=5)
    if (view['status'] != 'OK' or view['accounting'] != 'VERIFIED'
            or view['halted'] is not True or not isinstance(view['positions'], list)
            or not isinstance(view['unknown_costs'], list)):
        raise ValueError('PROJECTION_UNAVAILABLE')
    with closing(connect_readonly(directory/'options.db')) as db:
        heartbeat, feed = db.execute('SELECT heartbeat_at,feed_recorded_at FROM execution_option_runtime WHERE id=1').fetchone()
    return dict(heartbeat_at=heartbeat, feed_at=feed, positions=len(view['positions']), unknown_costs=len(view['unknown_costs']),
                **{k:view[k] for k in ('fill_count','unresolved','occupied_plays','cash',
                                       'settled_cash','reserved_cash','captured_at')})

receipt, summary = read_publication(directory, binding, clock, project)
if (receipt['publication_state'] != 'STOPPED_RECORDS'
        or receipt['stored_runtime'] != {'status':'STOPPED','halted':True}):
    raise ValueError('STOPPED_REQUIRED')
print(json.dumps(dict(summary, published_at=receipt['published_at'], binding=receipt['binding_sha256'])))
"""


def reconcile(value, report, binding):
    """Cross-check the signed stopped view against the native saved report."""
    require(value['binding'] == binding and report['image_id'] == IMAGE
            and report['live_enabled'] is False, 'PUBLICATION_IDENTITY')
    start, end, captured, published = map(datetime.fromisoformat, (
        report['window_start'], report['window_end'], value['captured_at'], value['published_at']))
    # The worker may publish its stopped state before Docker records FinishedAt.
    # Match both final owner clocks, never assume a tolerance around that exit.
    for key in ('heartbeat_at', 'feed_at'):
        require(value[key] == report['runtime_evidence'][key], 'FINAL_CLOCK_MISMATCH')
        stamp = datetime.fromisoformat(value[key])
        require(start <= stamp <= min(end, published), 'PUBLICATION_WINDOW')
    require(all(t.utcoffset() is not None for t in (start, end, captured, published))
            and start <= captured <= published and start < end, 'PUBLICATION_WINDOW')
    counts = ('positions', 'unresolved', 'occupied_plays', 'unknown_costs', 'fill_count')
    require(all(type(value[k]) is int and value[k] >= 0 for k in counts)
            and type(report['account_total_fills']) is int
            and value['fill_count'] == report['account_total_fills'], 'FILL_OR_COUNT_MISMATCH')
    money = ('cash', 'settled_cash', 'reserved_cash')
    require(all(isinstance(value[k], str) and Decimal(value[k]).is_finite() for k in money),
            'BALANCE_UNAVAILABLE')
    flat = (not any(value[k] for k in counts[:-1]) and Decimal(value['reserved_cash']) == 0
            and Decimal(value['cash']) >= Decimal(value['settled_cash']) >= 0)
    return dict(status='STOPPED_VIEW_FLAT' if flat else 'REVIEW_REQUIRED',
                **{k:value[k] for k in (*counts, *money, 'captured_at', 'published_at')})


def stopped_account(report, binding):
    import stat
    import subprocess
    directory = DISPLAY.parent
    source = directory / 'binding.json'
    info = source.lstat()
    require(directory.resolve() == directory and directory.stat().st_uid == 0
            and source.resolve() == source and stat.S_ISREG(info.st_mode)
            and info.st_uid == 0 and stat.S_IMODE(info.st_mode) == 0o600
            and 0 < info.st_size <= 4096, 'BINDING_FILE')
    config = json.loads(source.read_text())
    require(config['destination'] == DEST and config['source_journal'] == '/source/options.db'
            and config['publisher_uid'] == 0 and report['image_id'] == IMAGE, 'DISPLAY_IDENTITY')
    command = ['docker','run','--rm','--pull=never','--network=none','--read-only',
               '--user','10001:10001','--cap-drop=ALL','--security-opt=no-new-privileges',
               '--cpus=1','--memory=512m','--memory-swap=512m','--pids-limit=64',
               '--tmpfs','/tmp:size=32m,mode=1777','--env','TRADER_LIVE_ENABLED=false',
               '--mount',f'type=bind,src={directory},dst={DEST},readonly',
               '--entrypoint','timeout',IMAGE,'-k','2s','20s','python','-IB','-c',READER,json.dumps(config)]
    try:
        result = subprocess.run(command, capture_output=True, timeout=26, check=True)
    except subprocess.SubprocessError:
        raise ValueError('STOPPED_READER_UNAVAILABLE') from None
    require(len(result.stdout) <= 4096, 'READER_SIZE')
    return reconcile(json.loads(result.stdout), report, binding)


def closing_review(directory, path, binding, session=AT[:10], *, verify_account=False):
    report = saved(directory, session)
    out = {k: report.get(k) for k in ('window_end', 'container_exit_code', 'cycle_outcomes',
           'decision_count', 'decision_reason_counts', 'run_issues', 'run_execution', 'model_spending', 'flat_feed_recoveries')}
    out.update(session=session, attempt_recovery=report.get('attempt_recovery'), collector=collector(report), status='SAVED_REPORT', live_enabled=False, reasons=report['operation']['reasons'],
               model_calls=report.get('model_calls', {}).get('run'),
               free_bytes=shutil.disk_usage(directory).free)
    try:
        out['coverage'] = inspect(path, binding, report, session)
    except (OSError, sqlite3.Error, ValueError, ArithmeticError, KeyError, TypeError, IndexError) as exc:
        out.update(status='COVERAGE_UNAVAILABLE', error=type(exc).__name__)
        if type(exc) is ValueError and str(exc).isupper() and str(exc).isidentifier():
            out['reason'] = str(exc)
    if verify_account:
        try:
            out['account'] = stopped_account(report, binding)
        except (OSError, KeyError, ValueError, TypeError, ArithmeticError) as exc:
            reason = str(exc) if type(exc) is ValueError and str(exc).isupper() and str(exc).isidentifier() else type(exc).__name__
            out['account'] = dict(status='UNVERIFIED', reason=reason)
    return out


def inspect(path, binding, report=None, session=AT[:10]):
    first = opening_slot(session)
    require(report is not None or session == AT[:10], 'DECISION_DATE_MISMATCH')
    require(path.resolve(strict=True) == path and path.is_file(), 'DISPLAY_PATH')
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=0)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('PRAGMA trusted_schema=OFF')
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 32 * 1024 * 1024)
        deadline = time.monotonic() + 5
        db.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
        db.execute('BEGIN')
        receipt = json.loads(db.execute('SELECT payload FROM dashboard_snapshot WHERE id=1').fetchone()[0])
        require(receipt['binding_sha256'] == binding and len(binding) == 64
                and datetime.fromisoformat(receipt['published_at']) >= datetime.fromisoformat(
                    report['window_start'] if report is not None else AT),
                'PUBLICATION_MISMATCH')
        config = json.loads(db.execute('SELECT config_json FROM execution_option_runtime WHERE id=1').fetchone()[0])
        require(config['engine']['limits']['mode'] == 'PAPER', 'PAPER_REQUIRED')
        slots = db.execute('SELECT slot,status,reason FROM execution_option_runtime_slots '
                           'WHERE slot>=? AND slot<? ORDER BY slot', (first, first + 18)).fetchall()
        opening = [(first + i, 'SKIPPED', 'RUNTIME_SLOT_NOT_OBSERVED') for i in range(6)]
        if report is not None:
            require(opening == slots[:6], 'OPENING_SLOT_MISMATCH')
            return coverage(db, config['strategy']['selection'], report, session)
        key = 'degen:' + str(OPEN + 17)
        rows = db.execute("SELECT inputs_json,result_json FROM execution_option_opportunities "
                          "WHERE (cycle_key=? OR cycle_key GLOB ?) AND started_at=? "
                          "AND status='COMPLETE' LIMIT 2", (key, key + ':portfolio:*', AT)).fetchall()
        require(len(rows) == 1, 'DECISION_UNAVAILABLE')
        frame, result = map(json.loads, rows[0])
        return dict(status='RETAINED_DECISION', at=AT, opening_six_skipped=slots[:6] == opening,
                    next_twelve_complete=[(s, t) for s, t, _ in slots[6:]] ==
                    [(first + i, 'COMPLETE') for i in range(6, 18)],
                    **project(frame, result, config['strategy']['selection']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--after-close', action='store_true')
    parser.add_argument('--verify-account', action='store_true')
    parser.add_argument('--session', choices=SESSIONS)
    args = parser.parse_args()
    if (args.session or args.verify_account) and not args.after_close:
        parser.error('--session requires --after-close')
    try:
        binding = json.loads(HANDOFF.read_text())['snapshot']['binding_sha256']
        if args.after_close:
            output = closing_review(Path('/var/lib/trade-bot-paper-daily'), DISPLAY, binding, args.session or AT[:10], verify_account=args.verify_account)
        else:
            output = inspect(DISPLAY, binding)
    except StoppedReportRequired as error:
        output = dict(status='UNAVAILABLE', error='ValueError', reason=str(error), check=error.check)
    except Exception as error:
        output = {'status': 'UNAVAILABLE', 'error': type(error).__name__}
        if type(error) is ValueError and str(error).isupper() and str(error).isidentifier():
            output['reason'] = str(error)
    print('PAPER_CONTRACT', json.dumps(output))
