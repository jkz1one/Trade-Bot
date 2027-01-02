#!/usr/bin/env python3
"""Read published live status or stopped native audits without provider calls."""

import argparse
import fcntl
import importlib.util
import json
import math
import os
import re
import sqlite3
import stat
import subprocess
import time
import tempfile
import uuid
from contextlib import closing
from datetime import UTC, datetime, timezone
from decimal import Decimal, InvalidOperation, localcontext
from zoneinfo import ZoneInfo
from pathlib import Path

# Host operation uses the same standard-library copier without installing the trader.
_copy_spec = importlib.util.spec_from_file_location(
    "paper_sqlite_copy", Path(__file__).resolve().parents[1] / "app/mixed/sqlite_copy.py"
)
_copy = importlib.util.module_from_spec(_copy_spec)
_copy_spec.loader.exec_module(_copy)
_telemetry_spec = importlib.util.spec_from_file_location(
    "paper_telemetry_store", Path(__file__).resolve().parents[1] / "app/execution/telemetry_store.py"
)
_telemetry = importlib.util.module_from_spec(_telemetry_spec)
_telemetry_spec.loader.exec_module(_telemetry)

_packets_spec = importlib.util.spec_from_file_location(
    "paper_packet_history", Path(__file__).resolve().parents[1] / "app/execution/packet_history.py"
)
_packets = importlib.util.module_from_spec(_packets_spec)
_packets_spec.loader.exec_module(_packets)

CODE = re.compile(r"[A-Z][A-Z0-9_]{1,95}\Z")
STATE = Path("/var/lib/trade-bot-connected")
EXPORTS = Path('/var/lib/trade-bot-dashboard-publish')
LIVE_REPORT_PROFILE = 'published-session-report-v1'
MAX_DECISION_BYTES = 16 * 1024 * 1024
MAX_SUMMARY_FIELD = 65536
MAX_REPORT_SOURCE_BYTES = 512 * 1024 * 1024
REPORT_COPY_SECONDS = 5
STOPPED_READ_SECONDS = 15
RUNTIME_PHASES = (
    'NATIVE_SNAPSHOT', 'NATIVE_ACCEPT', 'NATIVE_SNAPSHOT_SPAWN', 'NATIVE_ACCEPT_SPAWN', 'NATIVE_ACCEPT_TRANSPORT',
    'TICK_PACKET_VALIDATION', 'TICK_NEW_RECEIPT', 'TICK_REPEAT_RECEIPT', 'TICK_QUOTE_FILLS',
    'CYCLE_OPPORTUNITY_CLAIM', 'PROTECTION', 'RECONCILE_COMMIT', 'PROTECTION_POSITIONS', 'PROTECTION_ASSESS',
    'PROTECTION_RESERVATION', 'PROTECTION_HEARTBEAT', 'DELIVERY_COMMIT', 'SCAN', 'STOCK_SCAN', 'SCOPE_SCAN', 'SCOPE_QUALITY',
    'ENTRY_MODEL_REQUEST', 'ENTRY_MODEL_ADMISSION', 'ENTRY_MODEL', 'ENTRY_MODEL_SETTLEMENT',
    'ENTRY_SETTLEMENT_AND_RESERVATION',
    'ENTRY_MIXED_SELECTION', 'ENTRY_SCOPE_RECEIPT_CHECK', 'ENTRY_SCOPE_SELECTION', 'ENTRY_OPTION_MARKET_READ',
    'ENTRY_PROTECTION_WAIT', 'ENTRY_REVIEW', 'STOCK_REFRESH', 'SCOPE_REFRESH', 'ADMISSION',
    'DISPATCH', 'STOCK_ADMISSION', 'STOCK_DISPATCH', 'OPTION_MANAGEMENT_MODEL',
    'STOCK_MANAGEMENT_MODEL', 'PORTFOLIO_MANAGEMENT_MODEL',
)


def codes(value):
    """Only bounded machine-code leaves from explicitly selected evidence fields."""
    found = set()

    def visit(item, depth=0):
        if depth > 8 or len(found) >= 100:
            return
        if isinstance(item, str) and CODE.fullmatch(item.partition(':')[0]):
            # Native coverage codes may suffix a symbol or provider ID. Keep
            # the machine reason without publishing the identifying suffix.
            found.add(item.partition(':')[0])
        elif isinstance(item, dict):
            for child in list(item.values())[:100]:
                visit(child, depth + 1)
        elif isinstance(item, list):
            for child in item[:100]:
                visit(child, depth + 1)

    visit(value)
    return sorted(found)


def outcome(raw):
    value = json.loads(raw) if raw else {}
    result = {"status": codes(value.get("status")), "reason": codes(value.get("reason"))}
    for field in ("issues", "blocker", "unavailable_families", "rejections",
                  "stock_rejections", "scope_rejections"):
        selected = codes(value.get(field))
        if selected:
            result[field] = selected
    sequence = value.get('option_market_sequence')
    if type(sequence) is int and sequence > 0:
        result['option_market_sequence'] = sequence
        result['option_market_review_reasons'] = codes(value.get('option_market_review_reasons'))
    result['entry_timely'] = value.get('entry_timely') if type(value.get('entry_timely')) is bool else None
    result['scope_admission_reasons'] = codes(value.get('scope_admission_reasons'))
    result["option_candidates"] = len(value.get("candidates") or [])
    result["stock_candidates"] = len(value.get("stock_candidates") or [])
    result["scans"] = []
    for scan in (value.get("scans") or [])[:12]:
        version = scan.get("version")
        result["scans"].append({
            "strategy": "DEGEN" if version == "degen-completed-bars-v1" else
                        "SWING" if version == "swing-next-session-v1" else None,
            "symbol": codes(scan.get("symbol")),
            "issues": codes(scan.get("issues")),
            "setups": [{"family": codes(o.get("family")), "status": codes(o.get("status")),
                        "reasons": codes(o.get("reasons"))}
                       for o in (scan.get("observations") or [])[:12]],
        })
    result["contract_exclusions"] = sorted(set(
        code for plan in (value.get("read_plans") or [])[:12]
        for code in codes([plan.get("issues"), plan.get("exclusions")])
    ))
    return result


def decision_evidence(db, key):
    """Project only summary fields; large original histories never enter Python."""
    row = db.execute(
        "SELECT length(CAST(result_json AS BLOB)),CASE "
        "WHEN length(CAST(result_json AS BLOB))<=? THEN json_valid(result_json) ELSE 0 END "
        "FROM execution_option_opportunities WHERE cycle_key=?", (MAX_DECISION_BYTES, key),
    ).fetchone()
    size, valid = row
    if not valid:
        reason = ('MISSING' if size is None else 'TOO_LARGE' if size > MAX_DECISION_BYTES else 'INVALID_JSON')
        return {'evidence_available': False, 'evidence_issue': reason, 'evidence_bytes': size,
                'option_candidates': None, 'stock_candidates': None}
    omitted = []
    deadline = time.monotonic() + 15

    def bounded():
        if time.monotonic() > deadline:
            raise ValueError('DECISION_SUMMARY_TIMEOUT')

    def field(path):
        bounded()
        value, kind, length = db.execute(
            "SELECT CASE WHEN length(json_extract(result_json,?))<=? "
            "THEN json_extract(result_json,?) END,json_type(result_json,?),"
            "length(json_extract(result_json,?)) FROM execution_option_opportunities WHERE cycle_key=?",
            (path, MAX_SUMMARY_FIELD, path, path, path, key),
        ).fetchone()
        if length is not None and length > MAX_SUMMARY_FIELD:
            omitted.append(path)
        if kind in ('true', 'false'):
            return kind == 'true'
        return json.loads(value) if value is not None and kind in ('object', 'array') else value

    def count(path):
        bounded()
        return db.execute(
            "SELECT CASE WHEN json_type(result_json,?)='array' THEN json_array_length(result_json,?) "
            "ELSE 0 END FROM execution_option_opportunities WHERE cycle_key=?", (path, path, key),
        ).fetchone()[0]

    value = {name: field('$.' + name) for name in (
        'status', 'reason', 'issues', 'blocker', 'unavailable_families',
        'rejections', 'stock_rejections', 'scope_rejections')}
    value['option_market_sequence'] = field('$.option_market_sequence')
    if value['option_market_sequence'] is not None:
        value['option_market_review_reasons'] = field('$.entry_review.reasons')
    value['entry_timely'] = field('$.entry_timely')
    value['scope_admission_reasons'] = field('$.scope_fresh_review.admission_review.reasons')
    value['scans'] = []
    for index in range(min(count('$.scans'), 12)):
        prefix = f'$.scans[{index}]'
        scan = {name: field(prefix + '.' + name) for name in ('symbol', 'issues', 'evaluated_at', 'version')}
        scan['observations'] = [{name: field(f'{prefix}.observations[{n}].{name}')
                                 for name in ('family', 'status', 'reasons')}
                                for n in range(min(count(prefix + '.observations'), 12))]
        value['scans'].append(scan)
    value['read_plans'] = [{name: field(f'$.read_plans[{index}].{name}')
                            for name in ('issues', 'exclusions')}
                           for index in range(min(count('$.read_plans'), 12))]
    summary = outcome(json.dumps(value))
    if summary['entry_timely'] is not None:
        bounded()
        summary['plan_seconds_remaining'] = plan_seconds_remaining(db, key)
    summary.update(option_candidates=count('$.candidates'), stock_candidates=count('$.stock_candidates'),
                   total_scans=count('$.scans'), scans_omitted=max(0, count('$.scans') - 12))
    summary['inventory_timing'] = inventory_timing(db, key, value['scans'])
    return {'evidence_available': True, 'evidence_bytes': size,
            'omitted_summary_fields': omitted, **summary}


def plan_seconds_remaining(db, key):
    """Signed seconds to the original paid plan's deadline at each recorded check."""
    paths = ('$.entry_request.packet.valid_until', '$.entry_completed_at', '$.entry_review_at')
    projection = ','.join(
        f"CASE WHEN json_type(result_json,'{path}')='text' "
        f"AND length(json_extract(result_json,'{path}')) BETWEEN 1 AND 64 "
        f"THEN json_extract(result_json,'{path}') END" for path in paths)
    row = db.execute(f"SELECT {projection} FROM execution_option_opportunities WHERE cycle_key=?",
                     (key,)).fetchone()
    def utc(stamp):
        try:
            at = datetime.fromisoformat(stamp)
            return at.astimezone(timezone.utc) if at.tzinfo is not None else None
        except (TypeError, ValueError, OverflowError):
            return None

    deadline, reply, review = map(utc, row)
    return {
        'at_reply': (deadline - reply).total_seconds() if deadline and reply else None,
        'at_option_review': (deadline - review).total_seconds()
        if deadline and reply and review and review >= reply else None,
    }


def inventory_timing(db, key, scans):
    """Original saved clocks only, projected without contract IDs or private inputs.

    These diagnostics are not a new inventory validation or a readiness claim.
    They also work for old runs; no provider capture or owner mutation is needed.
    """
    if not scans or 'inputs_json' not in {
            row[1] for row in db.execute('PRAGMA table_info(execution_option_opportunities)')}:
        return []
    valid = db.execute('SELECT CASE WHEN length(CAST(inputs_json AS BLOB))<=? '
                       'THEN json_valid(inputs_json) ELSE 0 END '
                       'FROM execution_option_opportunities WHERE cycle_key=?',
                       (MAX_DECISION_BYTES, key)).fetchone()
    if not valid or not valid[0]:
        return []
    columns = ['symbol', 'source_at', 'received_at']
    projection = ','.join("CASE WHEN json_type(j.value,'$." + name + "')='text' "
                         "AND length(json_extract(j.value,'$." + name + "'))<=128 "
                         "THEN json_extract(j.value,'$." + name + "') END" for name in columns)
    rows = db.execute('SELECT ' + projection + ' FROM execution_option_opportunities o, '
                      "json_each(o.inputs_json,'$.inventories') j WHERE o.cycle_key=? "
                      "AND j.type='object' LIMIT 12", (key,)).fetchall()
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    age_limit = None
    if 'execution_option_strategy' in tables:
        row = db.execute("SELECT json_extract(policy_json,'$.selection.max_metadata_age_seconds') "
                         "FROM execution_option_strategy WHERE id=1 AND json_valid(policy_json)").fetchone()
        if row and type(row[0]) is int and 0 < row[0] <= 60:
            age_limit = row[0]
    results = []
    for symbol, source, received in rows:
        if symbol not in ('SPY', 'QQQ'):
            continue
        matching = [scan for scan in scans if scan.get('symbol') == symbol]
        if len(matching) != 1:
            continue
        evaluated = matching[0].get('evaluated_at')
        try:
            times = [datetime.fromisoformat(s) for s in (source, received, evaluated)]
            if any(t.tzinfo is None or t.utcoffset() is None for t in times):
                continue
        except (TypeError, ValueError):
            continue
        results.append({'symbol': symbol, 'source_at': source, 'received_at': received,
                        'evaluated_at': evaluated,
                        'source_age_seconds': (times[2]-times[0]).total_seconds(),
                        'receive_lag_seconds': (times[1]-times[0]).total_seconds(),
                        'clock_order_valid': times[0] <= times[1] <= times[2],
                        'max_metadata_age_seconds': age_limit})
    return results


class ReportConnection(sqlite3.Connection):
    """The report owns its disposable copy, never a long native read lease."""
    def close(self):
        try:
            super().close()
        finally:
            scratch = getattr(self, '_scratch', None)
            if scratch is not None:
                self._scratch = None
                scratch.cleanup()


def connection(path, *, scratch_directory=None, require_delete=False):
    # This host script deliberately has no installed application dependency.
    if scratch_directory is not None:
        scratch_directory = Path(scratch_directory)
        info = scratch_directory.lstat()
        if (not scratch_directory.is_absolute() or scratch_directory.resolve() != scratch_directory
                or not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) != 0o700):
            raise ValueError('PRIVATE_REPORT_SCRATCH_DIRECTORY_REQUIRED')
    scratch = tempfile.TemporaryDirectory(prefix='paper-report-', dir=scratch_directory)
    db = None
    try:
        target = Path(scratch.name) / 'snapshot.db'
        db = sqlite3.connect(target, factory=ReportConnection)
        db._scratch = scratch
        target.chmod(0o600)
        deadline = time.monotonic() + REPORT_COPY_SECONDS
        with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=0)) as source:
            source.execute('PRAGMA query_only=ON')
            if require_delete and source.execute('PRAGMA journal_mode').fetchone()[0] != 'delete':
                raise ValueError('TELEMETRY_REQUIRES_DELETE_JOURNAL')
            _copy.private_backup(source, db, deadline=deadline, max_bytes=MAX_REPORT_SOURCE_BYTES,
                                 capacity_error='REPORT_SOURCE_COPY_CAPACITY',
                                 deadline_error='REPORT_SOURCE_COPY_DEADLINE')
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        return db
    except BaseException:
        if db is not None:
            db.close()
        else:
            scratch.cleanup()
        raise


def amount(value):
    if not isinstance(value, str) or len(value) > 128:
        return None
    try:
        number = Decimal(value)
        if number.is_finite() and 0 <= number <= Decimal('1e12') and number.as_tuple().exponent >= -30:
            return number
    except InvalidOperation:
        pass
    return None


def spending(db, start, end):
    """Exact settled costs only. Unknown charges stay visible, never become zero."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='execution_model_calls'").fetchone():
        return {'status': 'UNAVAILABLE'}
    first, last = datetime.fromisoformat(start), datetime.fromisoformat(end)
    day = last.astimezone(ZoneInfo('America/New_York')).date()
    totals = {k: {'settled_cost': Decimal(0), 'unknown_calls': 0} for k in ('run', 'day', 'account_total')}
    with localcontext() as context:
        context.prec = 192
        for raw, at in db.execute('SELECT CASE WHEN length(cost)<=128 THEN cost END,started_at FROM execution_model_calls'):
            try:
                at = datetime.fromisoformat(at)
                if at.tzinfo is None:
                    raise ValueError('Unbound model clock')
            except (ValueError, TypeError):
                return {'status': 'UNAVAILABLE', 'reason': 'MODEL_COST_CLOCK_INVALID'}
            groups = ['account_total']
            if first <= at <= last:
                groups.append('run')
            if at.astimezone(ZoneInfo('America/New_York')).date() == day:
                groups.append('day')
            value = amount(raw)
            for group in groups:
                if value is None:
                    totals[group]['unknown_calls'] += 1
                else:
                    totals[group]['settled_cost'] += value
    budgets = {'daily_budget': None, 'total_budget': None}
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='execution_cost_policy'").fetchone():
        row = db.execute("SELECT CASE WHEN length(policy_json)<=65536 AND json_valid(policy_json) THEN "
                         "json_extract(policy_json,'$.daily_budget') END,CASE WHEN length(policy_json)<=65536 "
                         "AND json_valid(policy_json) THEN json_extract(policy_json,'$.total_budget') END "
                         "FROM execution_cost_policy WHERE id=1").fetchone()
        if row:
            budgets = {key: format(amount(v), 'f') if amount(v) is not None else None
                       for key, v in zip(budgets, row)}
    return {'status': 'INCOMPLETE' if totals['account_total']['unknown_calls'] else 'COMPLETE',
            'day': day.isoformat(), 'timezone': 'America/New_York', 'budgets': budgets,
            'costs': {k: {**v, 'settled_cost': format(v['settled_cost'], 'f')} for k,v in totals.items()}}


def decision_input_issues(decision):
    """Retained blockers only; a HOLD or completed cycle alone proves no scan."""
    scans = [scan for scan in decision.get('scans', []) if scan.get('strategy') != 'SWING']
    missing = codes([decision.get('issues'), decision.get('blocker'),
                     [issue for scan in scans for issue in codes(scan.get('issues'))
                      if not issue.startswith('SWING_')]])
    setup_reasons = codes([setup.get('reasons') for scan in scans
                          for setup in scan.get('setups', [])])
    missing += [r for r in setup_reasons if r in {
        'COMPLETED_STRUCTURE_INSUFFICIENT', 'HISTORY_UNAVAILABLE_DELAYED_OR_STALE'}]
    missing += [r for r in codes(decision.get('contract_exclusions')) if r in {
        'INVENTORY_BINDING_COVERAGE_OR_FRESHNESS', 'INVENTORY_UNAVAILABLE',
        'SCAN_TIME_OR_STRUCTURE_MISMATCH'}]
    missing += [r for r in codes(decision.get('reason')) if r in {
        'AUTHORITATIVE_RECONCILIATION_REQUIRED', 'PORTFOLIO_PROTECTION_REQUIRED',
        'OPTION_EXECUTION_MARKET_UNAVAILABLE', 'EVIDENCE_IDENTITY_OR_TIME_REGRESSION',
        'CONFLICTING_OPTION_SOURCE_BOOK', 'ENTRY_PLAN_EXPIRED_BEFORE_MODEL',
        'ORIGINAL_PLAN_DEADLINE_EXPIRED'}]
    return sorted(set(missing))


def short_report(result):
    """Bounded public text projected from the same read-only structured report."""
    def reasons(value):
        values = codes(value)
        return ', '.join(values[:5]) + (f' (+{len(values)-5} more)' if len(values)>5 else '')
    operation = result.get('operation', {})
    clocks = result.get('runtime_evidence', {})
    decision = next(iter(reversed(result.get('decisions', []))), {})
    accepted = (result.get('accepted_packet') or {}).get('sequence', 'unknown')
    collected = (result.get('latest_packet') or {}).get('sequence', 'unknown')
    run_id = result.get('run_id', 'unknown')
    if not isinstance(run_id, str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,39}', run_id):
        run_id = 'unknown'
    lines = [f"PAPER {run_id}: {reasons(operation.get('state')) or 'UNKNOWN'}",
             'Reason: ' + (reasons(operation.get('reasons')) or 'not reported')]
    if 'worker_exit' in result:
        exit_info = result['worker_exit']
        lines.append(f"Worker exit code {exit_info['exit_code']}" +
                     (" (Docker reported out of memory)" if exit_info.get('oom_killed') is True else ""))
        for failure in exit_info['failures']:
            last = failure['frames'][-1] if failure['frames'] else None
            location = f" at {last['file']}:{last['line']}" if last else ""
            lines.append(f"Worker failure: {failure['component']} {failure['error_class']}{location}")
            if process := failure.get('option_process'):
                stages = process['child_stages']
                last_stage = stages[-1]['stage'] if stages else process['child_trace_status']
                lines.append(f"Local worker: parent {process['parent_phase']}; last child stage {last_stage}; elapsed {process['elapsed_seconds']}s")
    if 'SESSION_WINDOW_UNAVAILABLE' in result.get('run_issues', []):
        lines.extend(['Session timestamps unavailable. Fill, scan and spending totals are unknown.',
                      'LIVE disabled.'])
        return '\n'.join(lines)
    if result.get('observation_profile') == LIVE_REPORT_PROFILE:
        run = result.get('run_execution', {})
        lines.extend([
            f"Data: heartbeat {reasons(clocks.get('heartbeat')) or 'UNKNOWN'}; feed {reasons(clocks.get('feed')) or 'UNKNOWN'}",
            f"Verified account fills: {result.get('account_total_fills', 'unknown')}",
            (f"Session fills: {run['entry_fills']} entries, {run['exit_fills']} exits; "
             f"{run['completed_round_trips']} completed round trips") if run.get('status') == 'RECORDED'
            else 'Session execution: unavailable',
            'Last decision: ' + (reasons([decision.get('status'), decision.get('reason')]) or 'none recorded'),
            'Live published view. Complete capture and timing audit follows shutdown.',
            'LIVE disabled.',
        ])
        return '\n'.join(lines)
    lines.append(f"Data: heartbeat {reasons(clocks.get('heartbeat')) or 'UNKNOWN'}; feed {reasons(clocks.get('feed')) or 'UNKNOWN'}; accepted {accepted}, collected {collected}")
    timing = result.get('session_timing', {})
    if timing.get('elapsed_seconds') is not None and timing.get('planned_seconds') is not None:
        lines.append(f"Duration: {timing['elapsed_seconds']:.1f}s elapsed, {timing['planned_seconds']}s planned")
    families = operation.get('family_input_issues', {})
    for family in ('DEGEN', 'SWING', 'SCOPE'):
        issues = list(families.get(family, []))
        if family == 'SCOPE':
            issues += codes([decision.get('scope_rejections'), decision.get('scope_admission_reasons')])
        if family in decision.get('unavailable_families', []):
            issues.append(family + '_INPUT_UNAVAILABLE')
        fallback = 'no input blocker reported' if result.get('accepted_packet') else 'input not established'
        if family == 'DEGEN':
            if not result.get('decision_count', len(result.get('decisions', []))):
                fallback = 'no decision recorded; scan not established'
            elif not decision.get('scans'):
                fallback = 'last decision did not record a scan'
            else:
                fallback = 'scan recorded; entry checks below'
        lines.append(family + ': ' + (reasons(issues) or fallback))
    lines.append('Last decision: ' + (reasons([decision.get('status'), decision.get('reason')]) or 'none recorded'))
    shown = set()
    for item in [*result.get('first_decisions', []), *result.get('decisions', [])]:
        key = item.get('cycle_key')
        if key in shown:
            continue
        remaining = item.get('plan_seconds_remaining', {})
        values = [f"{label} {remaining[field]:+.3f}s"
                  for field, label in (('at_reply', 'at reply'), ('at_option_review', 'at option review'))
                  if remaining.get(field) is not None]
        if values:
            shown.add(key)
            why = reasons(item.get('reason')) or reasons(item.get('status'))
            lines.append(f"Paid plan time remaining ({why}) " + ', '.join(values))
    checks = codes([decision.get('issues'), decision.get('blocker'),
                    decision.get('rejections'), decision.get('contract_exclusions')])
    if checks:
        lines.append('Entry checks: ' + reasons(checks[:8]))
    sequence = decision.get('option_market_sequence')
    if type(sequence) is int:
        review = reasons(decision.get('option_market_review_reasons') or decision.get('blocker'))
        lines.append(f"Option entry checked feed {sequence}" + (f": {review}" if review else ""))

    for timing in decision.get('inventory_timing', [])[:4]:
        limit = timing['max_metadata_age_seconds']
        lines.append(f"Inventory {timing['symbol']}: source age {timing['source_age_seconds']:.3f}s; "
                     f"limit <{limit}s; receive lag {timing['receive_lag_seconds']:.3f}s; "
                     f"clock order {'valid' if timing['clock_order_valid'] else 'invalid'}"
                     if limit is not None else
                     f"Inventory {timing['symbol']}: retained clocks available; age limit unavailable")
    scans = decision.get('scans', [])
    if scans:
        setups = [s for scan in scans for s in scan.get('setups', [])]
        symbols = reasons([scan.get('symbol') for scan in scans])
        lines.append('Last scan: ' + symbols + '; ' + '; '.join(
            f'{status.lower()} {sum(status in s.get("status", []) for s in setups)}'
            for status in ('CONFIRMED', 'WATCHING', 'BLOCKED')))
        counts = {}
        for setup in setups:
            for reason in codes(setup.get('reasons')):
                counts[reason] = counts.get(reason, 0) + 1
        if counts:
            lines.append('Setup reasons (shown): ' + '; '.join(
                f'{reason} ({count})' for reason, count in
                sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))[:6]))
    decisions = result.get('decisions', [])
    if decisions:
        scanned = sum(bool(d.get('scans')) for d in decisions)
        lines.append(f'Decisions shown: {len(decisions)}; with scans {scanned}; without scans {len(decisions)-scanned}')
    total = result.get('account_total_fills')
    lines.append(f"Fills (account total): {total if total is not None else 'unknown'}; cycles (run): {result.get('cycle_count', 'unknown')}")
    execution = result.get('run_execution', {})
    if execution.get('status') == 'RECORDED':
        lines.append(f"Run execution: entry fills {execution['entry_fills']}; exit fills {execution['exit_fills']}; "
                     f"completed round trips {execution['completed_round_trips']}; "
                     f"prior-run plays fully exited {execution['carry_in_exits']}")
    elif execution:
        lines.append("Run execution: unavailable (" + (reasons(execution.get('reason')) or 'unknown') + ")")
    freshness = result.get('entry_freshness', {})
    if 'quote_age' in freshness.get('clocks', {}):
        ages = freshness['clocks']['quote_age']
        lines.append(f"Approved entry quote age from source, {freshness['measured']}/{freshness['reservations']} "
                     f"reservations measured, p95 {ages['p95_seconds']:.3f}s, max {ages['max_seconds']:.3f}s")
    elif freshness.get('status') == 'NO_ENTRIES':
        lines.append('Approved entry quote age unmeasured. The run recorded zero opening reservations.')
    elif freshness:
        lines.append('Approved entry quote age unavailable from the recorded reservations.')
    expired = result.get('expired_before_native_submission')
    if expired:
        lines.append(f"Orders that expired before native submission: {expired}")
    recovery = result.get('attempt_recovery')
    if recovery and (recovery['matched_in_run'] or recovery['unresolved_at_last_snapshot']):
        lines.append(f"Order recovery: matched {recovery['matched_in_run']}; "
                     f"unresolved at last reconciliation {recovery['unresolved_at_last_snapshot']}")
    outcomes = result.get('cycle_outcomes')
    if outcomes is not None:
        counts = {s: sum(r['count'] for r in outcomes if s in r['status'])
                  for s in ('COMPLETE', 'SKIPPED', 'WAITING_FOR_FEED', 'STARTED', 'INTERRUPTED')}
        lines.append('Cycles: ' + '; '.join(f'{s.lower()} {n}' for s,n in counts.items()))
        why = [f"{reasons(r['reason'])} ({r['count']})" for r in outcomes if reasons(r['reason'])]
        if why:
            lines.append('Cycle reasons: ' + '; '.join(why[:5]))
    lines.append(f"Feed recoveries: {result.get('flat_feed_recoveries', 'unknown')}; reviewed resumes: {result.get('reviewed_entry_resumes', 'unknown')}")
    history = result.get('entry_control_history', {})
    if history.get('records'):
        lines.append(f"Entry control history, {history['records']} events and {history['omitted']} earlier events omitted")
        for event in history['recent']:
            action = ('Reviewed entry resume' if event['kind'] == 'OPTION_REVIEWED_RESUME'
                      else 'Entry halt ' + (event['reason'] or 'REASON_UNAVAILABLE'))
            lines.append(f"{event['at'] or 'Time unavailable'}  {action}")
    collection = result.get('collection', [])
    lines.append('Collection: ' + '; '.join(f"{s.lower()} {sum(r['attempts'] for r in collection if r['status']==s)}"
                                           for s in ('DELIVERED', 'FAILED', 'INTERRUPTED')))
    timing = result.get('collection_timing', {})
    if timing.get('status') == 'OBSERVED':
        elapsed = timing['attempt_total']
        lines.append(f"Collection timing: {timing['measured']}/{timing['attempts']} measured; "
                     f"p95 {elapsed['p95_seconds']:.3f}s; p99 {elapsed['p99_seconds']:.3f}s; "
                     f"max {elapsed['max_seconds']:.3f}s (includes failures)")
    runtime_timing = result.get('runtime_timing', {})
    if runtime_timing.get('status') == 'OBSERVED':
        lines.append(f"Runtime timing: {runtime_timing['measured']}/{runtime_timing['records']} measured; "
                     f"{runtime_timing['missing_or_invalid']} incomplete/invalid; {runtime_timing['omitted']} omitted")
        counts = runtime_timing.get('by_status', {})
        for phase, label in (('NATIVE_ACCEPT', 'order acknowledgement'), ('NATIVE_SNAPSHOT', 'snapshot')):
            failed = counts.get(phase + ':FAILED', 0)
            interrupted = counts.get(phase + ':INTERRUPTED', 0)
            if failed or interrupted:
                measured = counts.get(phase + ':COMPLETE', 0) + failed + interrupted
                lines.append(f"Local {label} calls (measured {measured}, failed {failed}, interrupted {interrupted})")
        trace_write = runtime_timing.get('trace_start_write')
        if trace_write:
            lines.append(f"Timing record start: n={trace_write['samples']}, "
                         f"p95 {trace_write['p95_seconds']:.3f}s, max {trace_write['max_seconds']:.3f}s")
        trace_prepare = runtime_timing.get('trace_start_prepare')
        if trace_prepare:
            lines.append(f"Timing record preparation: n={trace_prepare['samples']}, "
                         f"p95 {trace_prepare['p95_seconds']:.3f}s; persisted with owner commits")
        for name in RUNTIME_PHASES:
            values = runtime_timing.get('phases', {}).get(name)
            if values:
                lines.append(f"{name}: n={values['samples']}; p95 {values['p95_seconds']:.3f}s; "
                             f"p99 {values['p99_seconds']:.3f}s; max {values['max_seconds']:.3f}s")
        for group, ages in sorted(runtime_timing.get('quote_age_by_phase', {}).items()):
            lines.append(f"{group} quote age from source, n={ages['samples']}, "
                         f"p95 {ages['p95_seconds']:.3f}s, max {ages['max_seconds']:.3f}s")
        for name, budget in runtime_timing.get('native_spawn_budget', {}).items():
            lines.append(f"{name} remaining at start: min {budget['min_seconds']:.3f}s "
                         f"across {budget['samples']} calls")
    if result.get('publication_failures'):
        lines.append('Account publication failed: new entries halted; protection still requires valid native data.')
        details = result['publication_failures'][0]
        failure = failure_evidence(json.dumps(details))
        frames = failure.get('frames', [])
        if frames:
            last = frames[-1]
            lines.append(f"Last publication failure: {failure.get('error_class', 'unknown')} "
                         f"at {last['file']}:{last['line']}")
    if result.get('collector_failures'):
        last = result['collector_failures'][-1]
        phase = reasons((last.get('read_progress') or {}).get('stage')) or 'unavailable'
        lines.append(f"Last collection failure: {last.get('error_class', 'unknown')}; read phase {phase}")
        phases = {}
        for failure in result['collector_failures']:
            phase = reasons((failure.get('read_progress') or {}).get('stage')) or 'unavailable'
            phases[phase] = phases.get(phase, 0) + 1
        lines.append('Read failure phases (shown): ' + '; '.join(
            f'{phase} ({count})' for phase, count in sorted(phases.items())[:8]))
    paid = result.get('model_spending', {})
    if 'costs' in paid:
        values, limits = paid['costs'], paid['budgets']
        lines.append(f"AI settled: run ${values['run']['settled_cost']}; {paid['day']} NY ${values['day']['settled_cost']} / ${limits['daily_budget'] or '?'}; account ${values['account_total']['settled_cost']} / ${limits['total_budget'] or '?'}")
        lines.append(f"AI unsettled/invalid calls (account): {values['account_total']['unknown_calls']}")
    else:
        lines.append('AI spending: unavailable')
    if result.get('run_issues'):
        lines.append('Run issues: ' + reasons(result['run_issues']))
    lines.append('LIVE disabled. No trading-readiness claim; --format json retains the detailed evidence.')
    return '\n'.join(lines)


class RunFillWindow:
    """Group original fill receipts by their native portfolio entry and source clock."""

    def __init__(self, start, end):
        self.first = datetime.fromisoformat(start)
        self.last = datetime.fromisoformat(end)
        self.plays = {}
        self.fill_ids = set()
        self.sequences = set()
        self.entry_fills = 0
        self.exit_fills = 0

    def add(self, play, client, order_id, observation):
        side = observation.get('side')
        instrument = observation.get('instrument', {}).get('instrument_id')
        if (not all(isinstance(key, str) and key for key in (play, client, order_id, instrument))
                or observation.get('client_id') != client or observation.get('order_id') != order_id
                or side not in ('BUY', 'SELL') or (side == 'BUY') != (play == client)):
            raise ValueError('Invalid fill binding')
        total = Decimal(0)
        for fill in observation['fills']:
            if not isinstance(fill, dict):
                raise ValueError('Invalid fill')
            identity, sequence = fill.get('fill_id'), fill.get('sequence')
            at = datetime.fromisoformat(fill['occurred_at'])
            quantity = amount(str(fill.get('quantity')))
            if (not at.tzinfo or quantity is None or quantity <= 0 or type(sequence) is not int
                    or sequence <= 0 or not isinstance(identity, str) or not identity
                    or fill.get('order_id') != order_id or identity in self.fill_ids or sequence in self.sequences):
                raise ValueError('Invalid fill receipt')
            self.fill_ids.add(identity)
            self.sequences.add(sequence)
            total += quantity
            if at <= self.last:
                self.plays.setdefault(play, []).append((sequence, at, side, quantity, instrument))
            if self.first <= at <= self.last:
                if side == 'BUY':
                    self.entry_fills += 1
                else:
                    self.exit_fills += 1
        if total != amount(str(observation.get('filled_quantity'))):
            raise ValueError('Incomplete fill receipts')

    def summary(self):
        round_trips = carry_in_exits = 0
        for events in self.plays.values():
            events.sort()
            balance = Decimal(0)
            opened = previous = events[0][1]
            for index, (_, at, side, quantity, instrument) in enumerate(events):
                if at < previous or (index and balance == 0) or instrument != events[0][4]:
                    raise ValueError('Inconsistent play fills')
                balance += quantity if side == 'BUY' else -quantity
                if balance < 0:
                    raise ValueError('Missing entry fills')
                previous = at
            if balance == 0 and previous >= self.first:
                if opened >= self.first:
                    round_trips += 1
                else:
                    carry_in_exits += 1
        return {'status': 'RECORDED', 'entry_fills': self.entry_fills, 'exit_fills': self.exit_fills,
                'completed_round_trips': round_trips, 'carry_in_exits': carry_in_exits}


def fill_evidence(db, start=None, end=None):
    """Keep the account total independent of availability of per-run fill evidence."""
    columns = {r[1] for r in db.execute('PRAGMA table_info(execution_portfolio_orders)')}
    if not columns:
        count = db.execute('SELECT COUNT(*) FROM execution_fills').fetchone()[0]
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='execution_stock_fills'").fetchone():
            count += db.execute('SELECT COUNT(*) FROM execution_stock_fills').fetchone()[0]
        return count, 'LEGACY_FILL_TABLES', {'status': 'UNAVAILABLE', 'reason': 'LEGACY_FILL_TABLES'}

    detailed = start is not None and {'play_id', 'client_id', 'order_id'} <= columns
    bindings = 'play_id,client_id,order_id' if detailed else 'NULL,NULL,NULL'
    rows = db.execute(f'SELECT {bindings},CASE WHEN length(observation_json)<=2097152 THEN observation_json '
                      'END FROM execution_portfolio_orders WHERE observation_json IS NOT NULL')
    count = 0
    run = {'status': 'UNAVAILABLE', 'reason': 'RUN_FILL_BINDINGS_UNAVAILABLE'}
    window = RunFillWindow(start, end) if detailed else None
    with localcontext() as context:
        context.prec = 192
        for play, client, order_id, raw in rows:
            if raw is None:
                raise ValueError('FILL_EVIDENCE_TOO_LARGE')
            obs = json.loads(raw)
            if not isinstance(obs, dict) or not isinstance(obs.get('fills'), list):
                raise ValueError('FILL_EVIDENCE_UNAVAILABLE')
            count += len(obs['fills'])
            if window is not None:
                try:
                    window.add(play, client, order_id, obs)
                except (ValueError, KeyError, TypeError, AttributeError, ArithmeticError):
                    run = {'status': 'UNAVAILABLE', 'reason': 'RUN_FILL_EVIDENCE_INVALID'}
                    window = None
        if window is not None:
            try:
                run = window.summary()
            except ValueError:
                run = {'status': 'UNAVAILABLE', 'reason': 'RUN_FILL_EVIDENCE_INVALID'}
    if run.get('reason') == 'RUN_FILL_EVIDENCE_INVALID':
        count = None
    return count, 'PORTFOLIO_ORDER_OBSERVATIONS', run


def fill_count(db):
    count, source, _ = fill_evidence(db)
    return count, source


def runtime_failures(db, start, end):
    if 'payload' not in {r[1] for r in db.execute('PRAGMA table_info(execution_events)')}:
        return []
    failures = []
    for row in db.execute(
        "SELECT occurred_at,CASE WHEN length(payload)<=65536 THEN payload END AS payload "
        "FROM execution_events WHERE kind='FIXTURE_READ_FAILED' AND occurred_at>=? "
        "AND occurred_at<=? ORDER BY occurred_at DESC LIMIT 10", (start, end)
    ):
        value = json.loads(row['payload']) if row['payload'] else {}
        item = {'occurred_at': row['occurred_at']}
        error = value.get('error_class')
        if isinstance(error, str) and re.fullmatch(r'[A-Z][A-Za-z0-9]{0,63}', error):
            item['error_class'] = error
        for key in ('timeout_seconds', 'elapsed_seconds'):
            number = value.get(key)
            if type(number) in (int, float) and 0 <= number <= 86400:
                item[key] = number
        if value.get("operation") == "snapshot":
            item["operation"] = "snapshot"
        trace = safe_process(value.get("option_process"))
        if trace:
            item["option_process"] = trace
        failures.append(item)
    return failures


def safe_process(value):
    if not isinstance(value, dict) or value.get('parent_phase') not in (
        'SPAWN', 'REQUEST_WRITE', 'RESPONSE_READ', 'CHILD_EXIT', 'RESPONSE_VALIDATE'
    ):
        return None
    elapsed = value.get('elapsed_seconds')
    status = value.get('child_trace_status')
    stages = value.get('child_stages')
    if (type(elapsed) not in (int, float) or not 0 <= elapsed <= 3600
            or status not in ('INVALID', 'OBSERVED', 'NOT_OBSERVED')
            or not isinstance(stages, list) or len(stages) > 7):
        return None
    checked = []
    for row in stages:
        if (not isinstance(row, dict) or row.get('stage') not in (
                'IMPORTS', 'REQUEST', 'VENUE_OPEN', 'SNAPSHOT', 'ACCEPT', 'SERIALIZE', 'COMPLETE')
                or any(type(row.get(k)) not in (int, float) or not 0 <= row[k] <= 120
                       for k in ('elapsed_seconds', 'cpu_seconds'))):
            return None
        checked.append({key: row[key] for key in ('stage', 'elapsed_seconds', 'cpu_seconds')})
    return {'parent_phase': value['parent_phase'], 'elapsed_seconds': elapsed,
            'child_trace_status': status, 'child_stages': checked}


def failure_evidence(raw):
    """Retain safe native failure locations, never exception messages or locals."""
    try:
        value = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        return {'codes': [], 'evidence_available': False, 'evidence_issue': 'INVALID_JSON'}
    if not isinstance(value, dict):
        return {'codes': [], 'evidence_available': False}
    result = {'codes': codes(value.get('stage')), 'evidence_available': raw is not None}
    error = value.get('error_class')
    if isinstance(error, str) and error in {
        'ValueError', 'TypeError', 'KeyError', 'RuntimeError', 'TimeoutError',
        'OSError', 'PermissionError', 'FileNotFoundError', 'MemoryError',
        'FixtureProcessTimeout', 'FixtureProcessFailed', 'FixtureProcessProtocolError',
        'OperationalError', 'DatabaseError', 'IntegrityError', 'ProgrammingError',
        'CancelledError', 'ExecutionBlocked', 'AssertionError', 'ComponentFailure', 'OTHER_ERROR',
    }:
        result['error_class'] = error
    code, name = value.get('sqlite_errorcode'), value.get('sqlite_errorname')
    if (error in ('OperationalError', 'DatabaseError', 'IntegrityError', 'ProgrammingError')
            and type(code) is int and 0 < code <= 65535 and isinstance(name, str)
            and name.startswith('SQLITE_') and len(name) <= 80 and getattr(sqlite3, name, None) == code):
        result.update(sqlite_errorcode=code, sqlite_errorname=name)
    result['frames'] = []
    progress = value.get('read_progress')
    if (isinstance(progress, dict) and progress.get('stage') in {
            'PRIVATE_AUTH', 'CONNECT', 'SDK_IMPORTS', 'OAUTH_SETUP', 'MCP_INITIALIZE', 'DISCOVER', 'VALIDATE_PLAN', 'MARKET_READ', 'CLOSE', 'SERIALIZE'}
            and type(progress.get('completed_reads')) is int and 0 <= progress['completed_reads'] <= 8):
        result['read_progress'] = {k: progress[k] for k in ('stage', 'completed_reads')}
    frames = value.get('frames')
    for frame in frames[-8:] if isinstance(frames, list) else []:
        if not isinstance(frame, dict):
            continue
        path, line = frame.get('file'), frame.get('line')
        if (isinstance(path, str) and len(path) <= 240
                and re.fullmatch(r'app/(?:[A-Za-z0-9_]+/)*[A-Za-z0-9_]+\.py', path)
                and type(line) is int and 0 < line <= 1000000):
            result['frames'].append({'file': path, 'line': line})
    return result


def attempt_recovery_counts(db, start, end):
    snapshot = db.execute(
        "SELECT CASE WHEN length(payload)<=65536 AND json_valid(payload) "
        "THEN json_extract(payload,'$.attempt_recovery.unresolved') END "
        "FROM execution_events WHERE kind='PORTFOLIO_RECONCILED' AND occurred_at>=? AND occurred_at<=? "
        "ORDER BY occurred_at DESC,rowid DESC LIMIT 1", (start, end)).fetchone()
    if snapshot and type(snapshot[0]) is int and snapshot[0] >= 0:
        matched = db.execute(
            "SELECT COUNT(*) FROM execution_events WHERE kind='PORTFOLIO_ATTEMPT_RECOVERED' "
            "AND occurred_at>=? AND occurred_at<=?", (start, end)).fetchone()[0]
        return {'matched_in_run': matched, 'unresolved_at_last_snapshot': snapshot[0]}
    return None


def owner_diagnostics(db, start, end):
    result = {'first_decisions': [], 'decision_reason_counts': [], 'halt_history': []}
    for row in db.execute(
        "SELECT cycle_key,started_at,status FROM execution_option_opportunities "
        "WHERE started_at>=? AND started_at<=? ORDER BY started_at,cycle_key LIMIT 3", (start, end)
    ):
        result['first_decisions'].append({'cycle_key': row['cycle_key'], 'started_at': row['started_at'],
                                         'stored_status': row['status'],
                                         **decision_evidence(db, row['cycle_key'])})
    for row in db.execute(
        "SELECT CASE WHEN length(result_json)<=? AND json_valid(result_json) THEN "
        "CASE WHEN json_type(result_json,'$.reason')='text' "
        "AND length(json_extract(result_json,'$.reason'))<=128 "
        "THEN json_extract(result_json,'$.reason') END END AS reason,"
        "COUNT(*) AS decisions,MIN(started_at) AS first_at,MAX(started_at) AS last_at "
        "FROM execution_option_opportunities WHERE started_at>=? AND started_at<=? "
        "GROUP BY reason ORDER BY first_at LIMIT 25", (MAX_DECISION_BYTES, start, end)
    ):
        result['decision_reason_counts'].append({**dict(row), 'reason': codes(row['reason'])})
    if 'payload' in {r[1] for r in db.execute('PRAGMA table_info(execution_events)')}:
        result['expired_before_native_submission'] = db.execute(
            "SELECT COUNT(*) FROM execution_events WHERE kind='PORTFOLIO_DISPATCH_REJECTED' "
            "AND occurred_at>=? AND occurred_at<=? AND CASE WHEN length(payload)<=65536 "
            "AND json_valid(payload) THEN json_extract(payload,'$.reason') END="
            "'NATIVE_DEADLINE_EXPIRED_BEFORE_SUBMISSION'", (start, end)).fetchone()[0]
        recovery = attempt_recovery_counts(db, start, end)
        if recovery is not None:
            result['attempt_recovery'] = recovery
        result['flat_feed_recoveries'] = db.execute(
            "SELECT COUNT(*) FROM execution_events WHERE kind='OPTION_REVIEWED_RESUME' "
            "AND occurred_at>=? AND occurred_at<=? AND CASE WHEN length(payload)<=65536 "
            "AND json_valid(payload) THEN json_extract(payload,'$.reason') END="
            "'CONNECTED_FLAT_FEED_RECOVERY'", (start, end)).fetchone()[0]
        for row in db.execute(
            "SELECT occurred_at,CASE WHEN length(payload)<=65536 AND json_valid(payload) "
            "THEN json_extract(payload,'$.reason') END AS reason FROM execution_events "
            "WHERE kind='MANUAL_HALT' AND occurred_at>=? AND occurred_at<=? "
            "ORDER BY occurred_at LIMIT 20", (start, end)
        ):
            result['halt_history'].append({'occurred_at': row['occurred_at'], 'reason': codes(row['reason'])})
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='execution_model_calls'").fetchone():
        result['model_calls'] = {}
        for name, where, args in (('run', 'WHERE started_at>=? AND started_at<=?', (start, end)),
                                  ('account_total', '', ())):
            row = db.execute("SELECT COUNT(*) AS attempts,COALESCE(SUM(cost IS NULL),0) AS unsettled "
                             "FROM execution_model_calls " + where, args).fetchone()
            result['model_calls'][name] = dict(row)
    return result


def source_capture(db, sequence):
    """Project saved worker diagnostics only, including captures from older releases."""
    if 'raw_json' not in {r[1] for r in db.execute('PRAGMA table_info(attempts)')}:
        return {'evidence_available': False}
    row = db.execute(
        "SELECT CASE WHEN length(raw_json)<=1048576 AND json_valid(raw_json) THEN "
        "json_object('status',json_extract(raw_json,'$.status'),"
        "'failure',json_extract(raw_json,'$.failure'),"
        "'schemas_present',json_type(raw_json,'$.schemas')='object') END "
        "FROM attempts WHERE sequence=?", (sequence,)).fetchone()
    if row is None or row[0] is None or len(row[0]) > 65536:
        return {'evidence_available': False}
    value = json.loads(row[0])
    result = {'evidence_available': True, 'status': codes(value.get('status')),
              'schemas_present': bool(value.get('schemas_present'))}
    failure = value.get('failure')
    if not isinstance(failure, dict):
        return result
    stage = failure.get('stage')
    if isinstance(stage, str) and stage in {
        'PRIVATE_AUTH', 'CONNECT', 'SDK_IMPORTS', 'OAUTH_SETUP', 'MCP_INITIALIZE', 'DISCOVER', 'VALIDATE_PLAN', 'MARKET_READ', 'CLOSE', 'PARENT'}:
        result['stage'] = stage
    result['causes'] = []
    for cause in failure.get('causes', [])[:16] if isinstance(failure.get('causes'), list) else []:
        if not isinstance(cause, dict):
            continue
        error = cause.get('error_class')
        known = {'ReadAuthorizationRequired', 'HTTPStatusError', 'ExceptionGroup', 'BaseExceptionGroup',
                 'OAuthFlowError', 'OAuthTokenError', 'OAuthRegistrationError',
                 'InvalidScopeError', 'InvalidRedirectUriError',
                 'ValueError', 'TypeError', 'KeyError', 'RuntimeError', 'TimeoutError', 'OSError',
                 'PermissionError', 'FileNotFoundError', 'ValidationError', 'McpError',
                 'ConnectError', 'ReadError', 'WriteError', 'ConnectTimeout', 'ReadTimeout',
                 'WriteTimeout', 'PoolTimeout', 'RemoteProtocolError', 'LocalProtocolError',
                 'EndOfStream', 'BrokenResourceError', 'ClosedResourceError', 'CancelledError'}
        item = {'error_class': error if isinstance(error, str) and error in known else 'OTHER_ERROR'}
        status, oauth = cause.get('http_status'), cause.get('oauth_error')
        if type(status) is int and 100 <= status <= 599:
            item['http_status'] = status
        if isinstance(oauth, str) and oauth in {
            'invalid_request', 'invalid_client', 'invalid_grant', 'unauthorized_client',
            'unsupported_grant_type', 'invalid_scope', 'access_denied', 'server_error',
            'temporarily_unavailable'}:
            item['oauth_error'] = oauth
        result['causes'].append(item)
    result['truncated'] = failure.get('truncated') is True
    return result


def entry_control_history(db, start, end):
    """Project native halts and reviewed resumes within the requested run."""
    result = {'status': 'UNAVAILABLE', 'records': 0, 'omitted': 0, 'recent': []}
    if not {'occurred_at', 'kind', 'payload'} <= {r[1] for r in db.execute('PRAGMA table_info(execution_events)')}:
        return result
    rows = db.execute(
        "SELECT occurred_at,kind,CASE WHEN kind='MANUAL_HALT' AND length(CAST(payload AS BLOB))<=16384 "
        "THEN payload END,COUNT(*) OVER () FROM execution_events "
        "WHERE kind IN ('MANUAL_HALT','OPTION_REVIEWED_RESUME') AND occurred_at>=? AND occurred_at<=? "
        "ORDER BY rowid DESC LIMIT 8", (start, end),
    ).fetchall()
    for stamp, kind, payload, _ in reversed(rows):
        try:
            at = datetime.fromisoformat(stamp)
            at = at.astimezone(timezone.utc).isoformat() if at.utcoffset() is not None else None
        except (TypeError, ValueError, OverflowError):
            at = None
        try:
            value = json.loads(payload) if payload else None
        except (TypeError, ValueError, RecursionError):
            value = None
        reason = value.get('reason') if isinstance(value, dict) else None
        result['recent'].append({'at': at, 'kind': kind, 'reason': reason
                                 if isinstance(reason, str) and CODE.fullmatch(reason) else None})
    result['records'] = rows[0][3] if rows else 0
    result.update(status='OBSERVED', omitted=result['records'] - len(rows))
    return result


def runtime_evidence(db, now):
    """Current stored clocks and their enrolled bounds; never refresh a heartbeat."""
    columns = {r[1] for r in db.execute('PRAGMA table_info(execution_option_runtime)')}
    if not {'heartbeat_at', 'feed_recorded_at', 'config_json'} <= columns:
        return {'heartbeat': 'UNKNOWN', 'feed': 'UNKNOWN'}
    row = db.execute("SELECT heartbeat_at,feed_recorded_at,CASE WHEN length(config_json)<=262144 "
                     "THEN config_json END AS config FROM execution_option_runtime WHERE id=1").fetchone()
    if row is None or row['config'] is None:
        return {'heartbeat': 'UNKNOWN', 'feed': 'UNKNOWN'}
    policy = json.loads(row['config'])['runtime']
    result = {}
    for key, field, limit in (('heartbeat', 'heartbeat_at', 'heartbeat_max_age_seconds'),
                              ('feed', 'feed_recorded_at', 'feed_max_age_seconds')):
        stamp, bound = row[field], policy[limit]
        if type(bound) not in (int, float) or not 0 < bound <= 86400:
            raise ValueError('INVALID_RUNTIME_FRESHNESS_BOUND')
        age = (now - datetime.fromisoformat(stamp)).total_seconds() if stamp else None
        result.update({key: 'MISSING' if age is None else 'FUTURE' if age < 0 else
                       'FRESH' if age < bound else 'STALE', key + '_at': stamp,
                       key + '_age_seconds': age, key + '_max_age_seconds': bound})
    return result


def operation(result, state):
    """Separate container lifetime, current input health and last setup decision.

    Family gaps are additive: missing Scope/Swing never turns an evaluated DEGEN
    no-setup result into a global failure. No state here grants entry authority.
    """
    runtime = next(iter(result.get('current_runtime', [])), {})
    control = next(iter(result.get('current_control', [])), {})
    clocks = result.get('runtime_evidence', {})
    packet = result.get('accepted_packet') or {}
    decision = next(iter(reversed(result.get('decisions', []))), {})
    issues = packet.get('coverage_issues', [])
    families = {name: sorted(c for c in issues if c.startswith(prefixes))
                for name, prefixes in (('SCOPE', ('SCOPE_', 'SPX_')), ('SWING', ('SWING_',)))}
    for scan in decision.get('scans', []):
        for issue in codes(scan.get('issues')):
            # Legacy reports can lack the scan version but retain named Swing errors.
            family = 'SWING' if issue.startswith('SWING_') else scan.get('strategy') or 'DEGEN'
            families[family] = sorted(set(families.get(family, [])) | {issue})
    reasons = codes([decision.get('reason'), decision.get('issues'), decision.get('blocker'),
                     decision.get('rejections'), decision.get('contract_exclusions')])
    last_failure = next(iter(reversed(result.get('collector_failures', []))), {})
    auth_blocked = (authorization_required(last_failure)
                    and last_failure.get('sequence', 0) > (result.get('latest_packet') or {}).get('sequence', 0))
    timing = result.get('session_timing', {})
    if state['Status'] == 'dead':
        status, why = 'FAILED', ['CONTAINER_DEAD']
    elif state['Status'] == 'exited':
        if state.get('ExitCode') != 0:
            status, why = 'FAILED', ['CONTAINER_EXIT_NONZERO']
        elif 'SESSION_WINDOW_UNAVAILABLE' in result.get('run_issues', []):
            status, why = 'FAILED', ['SESSION_WINDOW_UNAVAILABLE']
        elif timing.get('planned_seconds') is None or timing.get('elapsed_seconds') is None:
            status, why = 'STOPPED', ['SESSION_DURATION_UNVERIFIED']
        elif timing['elapsed_seconds'] < timing['planned_seconds']:
            status, why = 'STOPPED', ['SESSION_ENDED_EARLY']
        else:
            status, why = 'STOPPED', ['BOUNDED_SESSION_ENDED']
    elif runtime.get('status') == 'FAILED':
        status, why = 'FAILED', codes(runtime.get('reason'))
    elif clocks.get('heartbeat') != 'FRESH':
        status, why = 'MISSING_INPUTS', ['RUNTIME_HEARTBEAT_' + clocks.get('heartbeat', 'UNKNOWN')]
    elif runtime.get('status') in {'STOPPED', 'STOPPING'}:
        status, why = 'STOPPED', codes(runtime.get('reason'))
    elif result.get('publication_failures'):
        status, why = 'MISSING_INPUTS', ['CONNECTED_PUBLICATION_FAILED']
    elif auth_blocked:
        status, why = 'MISSING_INPUTS', ['READ_AUTHORIZATION_REQUIRED']
    elif control.get('halted'):
        status, why = 'MISSING_INPUTS', codes(control.get('halt_reason')) or ['ENTRIES_HALTED']
    elif clocks.get('feed') != 'FRESH':
        status, why = 'MISSING_INPUTS', ['RUNTIME_FEED_' + clocks.get('feed', 'UNKNOWN')]
    elif runtime.get('status') == 'BLOCKED':
        status, why = 'MISSING_INPUTS', codes(runtime.get('reason'))
    elif any(not c.startswith(('SCOPE_', 'SPX_', 'SWING_')) for c in issues):
        status, why = 'MISSING_INPUTS', issues
    elif not packet:
        status, why = 'MISSING_INPUTS', ['ACCEPTED_INPUT_NOT_RECORDED']
    elif decision.get('entry_timely') is False:
        status, why = 'MISSING_INPUTS', ['ENTRY_RESPONSE_EXPIRED']
    elif 'ENTRY_HEALTH_BLOCKED' in decision.get('reason', []):
        status, why = 'MISSING_INPUTS', ['ENTRY_HEALTH_BLOCKED']
    elif any(r.startswith('SCOPE_PAID_REFRESH_') or r == 'SCOPE_FRESH_EVIDENCE_TIMEOUT'
             for r in decision.get('reason', [])):
        status, why = 'MISSING_INPUTS', decision['reason']
    elif decision.get('status') == ['HOLD'] and any(
            r.startswith('SCOPE_REFRESH_') for r in decision.get('scope_rejections', [])):
        status, why = 'MISSING_INPUTS', decision['scope_rejections']
    elif 'SCOPE_WATCH_NEW_SOURCE_OBSERVATIONS_REQUIRED' in decision.get('scope_admission_reasons', []):
        status, why = 'MISSING_INPUTS', decision['scope_admission_reasons']
    elif decision.get('evidence_available') and decision.get('status') == ['HOLD']:
        # A completed HOLD with missing history/quotes is not a no-setup claim.
        missing = decision_input_issues(decision)
        status, why = (('MISSING_INPUTS', missing) if missing else
                       ('WAITING_FOR_SETUP', reasons) if decision.get('scans') else
                       ('RUNNING', ['SCAN_NOT_RECORDED']))
    else:
        status, why = 'RUNNING', ['AWAITING_FIRST_SCAN'] if not decision else reasons
    return {'state': status, 'reasons': why, 'family_input_issues': families,
            'last_decision_at': decision.get('started_at'),
            'last_decision_reasons': reasons, 'container_running': state['Status'] == 'running',
            'trading_ready': False}


def authorization_required(failure):
    return any(c.get('error_class') == 'ReadAuthorizationRequired'
               for c in failure.get('source_capture', {}).get('causes', []))


def timing_evidence(db, start, end):
    """Bounded diagnostic summaries, including failures and missing measurements."""

    total = db.execute('SELECT COUNT(*) FROM attempts WHERE started_at>=? AND started_at<=?',
                       (start, end)).fetchone()[0]
    result = {'status': 'UNAVAILABLE', 'attempts': total, 'measured': 0,
              'missing_or_invalid': total, 'omitted': 0, 'by_status': {}, 'phases': {},
              'child_observed_intervals': {}}
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='attempt_timings'").fetchone():
        return result
    phases = {'PREPARE', 'HISTORY_PLAN', 'HISTORY_VALIDATE', 'HISTORY_BINDING',
              'CAPTURE', 'PERSIST_CAPTURE', 'SOURCE_BINDING', 'NORMALIZE',
              'SOURCE_CLOCK_CHECK', 'PUBLISH'}
    child_phases = {'PRIVATE_AUTH', 'CONNECT', 'SDK_IMPORTS', 'OAUTH_SETUP', 'MCP_INITIALIZE', 'DISCOVER', 'VALIDATE_PLAN',
                    'MARKET_READ', 'CLOSE', 'SERIALIZE'}
    values, grouped, child_values, parent = [], {}, {}, []

    def number(v):
        return type(v) in (int, float) and math.isfinite(v) and 0 <= v <= 3600

    inspected = 0
    for row in db.execute(
        'SELECT a.status,CASE WHEN length(t.payload_json)<=16384 THEN t.payload_json END AS timing '
        'FROM attempts a LEFT JOIN attempt_timings t USING(sequence) '
        'WHERE a.started_at>=? AND a.started_at<=? ORDER BY a.sequence DESC LIMIT 20000', (start, end)):
        inspected += 1
        try:
            r = json.loads(row['timing'] or 'null')
            if (not isinstance(r, dict) or r.get('version') != 'collector-attempt-timing-v1'
                    or r.get('status') not in {'DELIVERED', 'FAILED', 'INTERRUPTED', 'NORMALIZED'}
                    or r['status'] != row['status'] or not number(r.get('elapsed_seconds'))
                    or not isinstance(r.get('phases'), dict) or not set(r['phases']) <= phases
                    or not all(number(v) for v in r['phases'].values())):
                continue
            values.append(r['elapsed_seconds'])
            grouped.setdefault(r['status'], []).append(r['elapsed_seconds'])
            for key, value in r['phases'].items():
                result['phases'].setdefault(key, []).append(value)
            read = r.get('read_process')
            if not isinstance(read, dict):
                continue
            if number(read.get('parent_seconds')):
                parent.append(read['parent_seconds'])
            progress = read.get('progress')
            if not isinstance(progress, list) or not 1 <= len(progress) <= 32:
                continue
            intervals, previous = {}, None
            for point in progress:
                if (not isinstance(point, dict) or point.get('stage') not in child_phases
                        or not number(point.get('elapsed_seconds'))
                        or (previous and point['elapsed_seconds'] < previous['elapsed_seconds'])):
                    intervals = {}
                    break
                if previous:
                    key = previous['stage']
                    intervals[key] = intervals.get(key, 0) + point['elapsed_seconds'] - previous['elapsed_seconds']
                previous = point
            for key, value in intervals.items():
                child_values.setdefault(key, []).append(value)
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
            continue

    def summary(items):
        items = sorted(items)
        def percentile(p):
            return round(items[max(0, math.ceil(len(items)*p)-1)], 6)
        return {'samples': len(items), 'p50_seconds': percentile(.5),
                'p95_seconds': percentile(.95), 'p99_seconds': percentile(.99),
                'max_seconds': round(items[-1], 6)}

    result.update(status='OBSERVED' if values else 'UNAVAILABLE', measured=len(values),
                  missing_or_invalid=inspected-len(values), omitted=max(0, total-inspected),
                  by_status={k: summary(v) for k, v in grouped.items()},
                  phases={k: summary(v) for k, v in result['phases'].items()},
                  child_observed_intervals={k: summary(v) for k, v in child_values.items()})
    if values:
        result['attempt_total'] = summary(values)
    if parent:
        result['read_parent'] = summary(parent)
    return result


def runtime_timing_coverage(db, start, end, cycle_slots=(), model_keys=()):
    """Use native commitments as denominators even when no trace was written.

    Work killed before any native commitment is unobservable. Report windows and
    bounded trace inspection can also leave commitments without a matched trace.
    """
    result = {'boundary': 'NATIVE_COMMITMENTS_IN_REPORT_WINDOW',
              'before_first_commit': 'UNOBSERVABLE'}
    for name, table, key, observed, required, predicate in (
        ('cycles', 'execution_option_runtime_slots', 'slot', cycle_slots,
         {'slot', 'status', 'started_at'}, " AND status NOT IN ('SKIPPED','WAITING_FOR_FEED')"),
        ('models', 'execution_model_calls', 'source_key', model_keys,
         {'source_key', 'started_at', 'cost'}, ''),
    ):
        if not required <= {r[1] for r in db.execute(f'PRAGMA table_info({table})')}:
            result[name] = {'status': 'UNAVAILABLE'}
            continue
        where = 'started_at>=? AND started_at<=?' + predicate
        total = db.execute(f'SELECT COUNT(*) FROM {table} WHERE ' + where, (start, end)).fetchone()[0]
        matched = sum(bool(db.execute(f'SELECT 1 FROM {table} WHERE {key}=? AND ' + where,
                                     (value, start, end)).fetchone()) for value in set(observed))
        result[name] = {'status': 'OBSERVED', 'committed': total, 'matched': matched,
                       'without_matched_trace': total - matched,
                       'trace_keys_without_commitment_in_window': len(set(observed)) - matched,
                       'duplicate_trace_keys': len(observed) - len(set(observed))}
        if name == 'cycles':
            result[name]['not_started'] = db.execute(
                "SELECT COUNT(*) FROM execution_option_runtime_slots WHERE started_at>=? AND started_at<=? "
                "AND status IN ('SKIPPED','WAITING_FOR_FEED')", (start, end)).fetchone()[0]
        else:
            result[name]['unsettled'] = db.execute(
                'SELECT COUNT(*) FROM execution_model_calls WHERE cost IS NULL AND ' + where,
                (start, end)).fetchone()[0]
    return result


def timing_summary(items):
    ordered = sorted(items)
    return {
        'samples': len(ordered),
        **{name + '_seconds': ordered[math.ceil(p * len(ordered)) - 1]
           for name, p in (('p50', .5), ('p95', .95), ('p99', .99), ('max', 1))},
    }


def entry_freshness(db, start, end):
    """Measure native opening reservations from their original approval clocks."""
    result = {'status': 'UNAVAILABLE', 'reservations': None, 'measured': 0,
              'missing_or_invalid': 0, 'omitted': 0, 'clocks': {}}
    tables = {
        'execution_events': {'sequence', 'kind', 'occurred_at', 'client_id', 'payload'},
        'execution_portfolio_orders': {'client_id', 'play_id', 'asset', 'intent_json', 'approval_json'},
    }
    for table, required in tables.items():
        if not required <= {row[1] for row in db.execute(f'PRAGMA table_info({table})')}:
            return result
    # Every reservation has an event with its original UTC clock. Group by entry
    # client so a duplicate cannot give that entry twice the statistical weight.
    events = """SELECT client_id, MIN(occurred_at) AS at, COUNT(*) AS copies, MIN(sequence) AS event
                FROM execution_events WHERE kind='PORTFOLIO_RESERVED'
                AND occurred_at>=? AND occurred_at<=? GROUP BY client_id"""
    sql = f"""WITH reserved AS ({events})
        SELECT reserved.at, reserved.copies, reserved.event, o.asset, o.client_id, COUNT(*) OVER (),
               length(CAST(o.intent_json AS BLOB)), length(CAST(o.approval_json AS BLOB)),
               length(CAST(e.payload AS BLOB))
        FROM reserved JOIN execution_events e ON e.sequence=reserved.event LEFT JOIN execution_portfolio_orders o ON o.client_id=reserved.client_id
        WHERE o.play_id IS NULL OR o.play_id=o.client_id
        ORDER BY reserved.at DESC, reserved.client_id LIMIT 20000"""
    source, received, local = [], [], []
    count = inspected = inspected_bytes = 0
    for row in db.execute(sql, (start, end)):
        at, copies, sequence, asset, client, count, intent_bytes, approval_bytes, event_bytes = row
        if inspected_bytes >= 64 * 1024 * 1024:
            break
        inspected += 1
        try:
            if (copies != 1 or not client or asset not in ('STOCK', 'OPTION')
                    or not all(type(n) is int and 0 < n <= MAX_DECISION_BYTES
                               for n in (intent_bytes, approval_bytes, event_bytes))):
                raise ValueError
            size = intent_bytes + approval_bytes + event_bytes
            if inspected_bytes + size > 64 * 1024 * 1024:
                inspected -= 1
                break
            inspected_bytes += size
            intent_raw, approval_raw = db.execute(
                'SELECT intent_json, approval_json FROM execution_portfolio_orders WHERE client_id=?',
                (client,),
            ).fetchone()
            intent, approval = json.loads(intent_raw), json.loads(approval_raw)
            event = db.execute('SELECT payload FROM execution_events WHERE sequence=?', (sequence,)).fetchone()
            if json.loads(event[0]) != {'play_id': client, 'approval': approval}:
                raise ValueError
            inputs = approval['inputs']
            quote = inputs['quote']
            prepared = datetime.fromisoformat(intent['prepared_at'])
            origin = datetime.fromisoformat(quote['source_at'])
            arrival = datetime.fromisoformat(quote['received_at'])
            if (intent['client_id'] != client or intent['side'] != 'BUY'
                    or inputs['proposal']['action'] != 'OPEN_LONG'
                    or approval['admission']['outcome'] != 'APPROVED'
                    or not isinstance(intent['instrument'], dict)
                    or not intent['instrument'].get('instrument_id')
                    or intent['instrument'] != quote['instrument']
                    or any(v.tzinfo is None for v in (prepared, origin, arrival))
                    or prepared != datetime.fromisoformat(at) or not origin <= arrival <= prepared):
                raise ValueError
            source.append((prepared - origin).total_seconds())
            received.append((arrival - origin).total_seconds())
            local.append((prepared - arrival).total_seconds())
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
            result['missing_or_invalid'] += 1
    result.update(reservations=count, measured=len(source), omitted=count - inspected)
    if source:
        result['clocks'] = {k: timing_summary(v) for k, v in
                            (('quote_age', source), ('receive_lag', received), ('local_age', local))}
    result['status'] = ('PARTIAL' if result['missing_or_invalid'] or result['omitted']
                        else 'OBSERVED' if source else 'NO_ENTRIES')
    return result


def runtime_timing_evidence(db, start, end, *, timing_db=None, telemetry_binding=None):
    """Bounded runtime diagnostics with explicit unfinished/omitted denominators."""

    result = {'status': 'UNAVAILABLE', 'records': 0, 'measured': 0,
              'missing_or_invalid': 0, 'omitted': 0, 'spans_omitted': 0, 'native_omitted': 0,
              'by_status': {}, 'phases': {}, 'recent': []}
    timings = db if timing_db is None else timing_db
    if not timings.execute("SELECT 1 FROM sqlite_master WHERE name='execution_runtime_timings'").fetchone():
        result['coverage'] = runtime_timing_coverage(db, start, end)
        return result
    phases = set(RUNTIME_PHASES)
    statuses = {'COMPLETE', 'FAILED', 'INTERRUPTED'}
    has_packets = bool(db.execute("SELECT 1 FROM sqlite_master WHERE name='execution_mixed_runtime_inputs'").fetchone())
    total = timings.execute('SELECT COUNT(*) FROM execution_runtime_timings WHERE started_at>=? AND started_at<=?',
                       (start, end)).fetchone()[0]
    result.update(status='OBSERVED', records=total, omitted=max(0, total-20000))
    values, ages, natives, packet_ages = {}, {}, {}, []
    cycle_slots, model_keys, scheduler_delays, start_writes = [], [], [], []
    start_prepares, storage = [], {}
    spawn_budgets, quote_age_by_phase = {}, {}

    def number(value, signed=False):
        return type(value) in (int, float) and math.isfinite(value) and (-86400 if signed else 0) <= value <= 86400

    rows = timings.execute('SELECT id,started_at,CASE WHEN length(payload_json)<=65536 THEN payload_json END AS payload '
        'FROM execution_runtime_timings WHERE started_at>=? AND started_at<=? ORDER BY id DESC LIMIT 20000', (start, end))
    inspected, inspected_bytes = 0, 0
    for row in rows:
        size = len((row['payload'] or '').encode())
        if inspected_bytes + size > 64 * 1024 * 1024:
            break
        inspected += 1
        inspected_bytes += size
        try:
            item = json.loads(row['payload'] or 'null')
            if (not isinstance(item, dict) or item.get('version') != 'runtime-timing-v1'
                    or item.get('kind') not in {'TICK', 'CYCLE'} or item.get('status') not in statuses
                    or not number(item.get('elapsed_seconds'))
                    or type(item.get('generation')) is not int or item['generation'] < 0
                    or (item.get('slot') is not None and (type(item['slot']) is not int or item['slot'] < 0))
                    or not isinstance(item.get('spans'), list) or len(item['spans']) > 64
                    or not isinstance(item.get('native'), list) or len(item['native']) > 64
                    or type(item.get('spans_omitted')) is not int or not 0 <= item['spans_omitted'] <= 1000000
                    or type(item.get('native_omitted', 0)) is not int or not 0 <= item.get('native_omitted', 0) <= 1000000
                    or ('scheduler_delay_seconds' in item and not number(item['scheduler_delay_seconds']))):
                raise ValueError
            if 'trace_start_write_seconds' in item and not number(item['trace_start_write_seconds']):
                raise ValueError
            if ('trace_storage' in item or 'trace_start_prepare_seconds' in item) and (
                    item.get('trace_storage') not in {'COALESCED', 'DETACHED'}
                    or not number(item.get('trace_start_prepare_seconds'))
                    or 'trace_start_write_seconds' in item):
                raise ValueError
            detached = item.get('trace_storage') == 'DETACHED'
            if detached and (telemetry_binding is None or any(item.get(k) != telemetry_binding[k]
                    for k in ('authority_id', 'telemetry_id')) or item.get('telemetry_version') != _telemetry.VERSION):
                raise ValueError
            if telemetry_binding is not None and row['id'] > telemetry_binding['archive_max_id'] and not detached:
                raise ValueError
            for span in item['spans']:
                if (not isinstance(span, dict) or span.get('phase') not in phases
                        or span.get('status') not in statuses or not number(span.get('elapsed_seconds'))
                        or any(k in span and not number(span[k], signed=True)
                               for k in ('quote_age_seconds', 'receive_lag_seconds', 'local_age_seconds'))
                        or ('remaining_at_start_seconds' in span and
                            (span['phase'] not in {'NATIVE_ACCEPT_SPAWN', 'NATIVE_SNAPSHOT_SPAWN'}
                             or not number(span['remaining_at_start_seconds'], signed=True)))
                        or ('model_source_key' in span and (not isinstance(span['model_source_key'], str)
                            or not 1 <= len(span['model_source_key']) <= 200))):
                    raise ValueError
            if any(safe_process(n) is None for n in item['native']):
                raise ValueError
            sequence, digest = item.get('packet_sequence'), item.get('packet_sha256')
            if sequence is None and digest is not None:
                raise ValueError
            if sequence is not None and (type(sequence) is not int or sequence < 1
                    or not isinstance(digest, str) or not re.fullmatch('[0-9a-f]{64}', digest)
                    or not number(item.get('packet_age_seconds'), signed=True)):
                raise ValueError
            if has_packets and sequence is not None:
                packet = db.execute('SELECT packet_hash FROM execution_mixed_runtime_inputs WHERE sequence=?', (sequence,)).fetchone()
                if packet is None or packet['packet_hash'] != digest:
                    raise ValueError
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
            result['missing_or_invalid'] += 1
            continue
        result['measured'] += 1
        result['spans_omitted'] += item['spans_omitted']
        result['native_omitted'] += item.get('native_omitted', 0)
        if item['kind'] == 'CYCLE' and item['slot'] is not None:
            cycle_slots.append(item['slot'])
        if item['kind'] == 'TICK' and 'scheduler_delay_seconds' in item:
            scheduler_delays.append(item['scheduler_delay_seconds'])
        if 'trace_start_write_seconds' in item:
            start_writes.append(item['trace_start_write_seconds'])
        if 'trace_start_prepare_seconds' in item:
            start_prepares.append(item['trace_start_prepare_seconds'])
        storage_kind = item.get('trace_storage', 'DIRECT')
        storage[storage_kind] = storage.get(storage_kind, 0) + 1
        label = item['kind'] + ':' + item['status']
        result['by_status'][label] = result['by_status'].get(label, 0) + 1
        values.setdefault(item['kind'], []).append(item['elapsed_seconds'])
        if sequence is not None:
            packet_ages.append(item['packet_age_seconds'])
        for span in item['spans']:
            if span['phase'] in {'ENTRY_MODEL', 'OPTION_MANAGEMENT_MODEL',
                                 'STOCK_MANAGEMENT_MODEL', 'PORTFOLIO_MANAGEMENT_MODEL'} and 'model_source_key' in span:
                model_keys.append(span['model_source_key'])
            if 'remaining_at_start_seconds' in span:
                spawn_budgets.setdefault(span['phase'], []).append(span['remaining_at_start_seconds'])
            values.setdefault(span['phase'], []).append(span['elapsed_seconds'])
            key = span['phase'] + ':' + span['status']
            result['by_status'][key] = result['by_status'].get(key, 0) + 1
            for name in ('quote_age_seconds', 'receive_lag_seconds', 'local_age_seconds'):
                if name in span:
                    ages.setdefault(name, []).append(span[name])
            if 'quote_age_seconds' in span:
                group = item['kind'] + ':' + span['phase']
                quote_age_by_phase.setdefault(group, []).append(span['quote_age_seconds'])
        for native in item['native']:
            for left, right in zip(native['child_stages'], native['child_stages'][1:]):
                delta = right['elapsed_seconds'] - left['elapsed_seconds']
                if delta >= 0:
                    natives.setdefault(left['stage'], []).append(delta)
        if len(result['recent']) < 25:
            result['recent'].append({'id': row['id'], 'started_at': row['started_at'],
                **{k: item[k] for k in ('kind', 'status', 'generation', 'slot', 'packet_sequence', 'packet_sha256', 'elapsed_seconds')},
                'native': [safe_process(n) for n in item['native']]})
    result['phases'] = {k: timing_summary(v) for k, v in values.items()}
    result['execution_quote_clocks'] = {k: timing_summary(v) for k, v in ages.items()}
    result['quote_age_by_phase'] = {k: timing_summary(v) for k, v in quote_age_by_phase.items()}
    result['native_spawn_budget'] = {k: {**timing_summary(v), 'min_seconds': min(v)} for k, v in spawn_budgets.items()}
    result['native_observed_intervals'] = {k: timing_summary(v) for k, v in natives.items()}
    result['packet_age'] = timing_summary(packet_ages) if packet_ages else None
    result['omitted'] = max(0, total - inspected)
    result['inspected_bytes'] = inspected_bytes
    result['scheduler_delay'] = timing_summary(scheduler_delays) if scheduler_delays else None
    result['trace_start_write'] = timing_summary(start_writes) if start_writes else None
    result['trace_start_prepare'] = timing_summary(start_prepares) if start_prepares else None
    result['trace_storage'] = storage
    result['coverage'] = runtime_timing_coverage(db, start, end, cycle_slots, model_keys)
    return result


def stopped_connection(path, journal_path, lease, *, require_delete=False):
    """Use a bounded native read transaction only during a stopped audit."""
    held = os.fstat(lease)
    lock = journal_path.with_name(journal_path.name + '.runtime.lock')
    expected = lock.lstat()
    if (not stat.S_ISREG(held.st_mode) or not stat.S_ISREG(expected.st_mode)
            or (held.st_dev, held.st_ino) != (expected.st_dev, expected.st_ino)):
        raise ValueError('STOPPED_REPORT_OWNER_LEASE_REQUIRED')
    # Reassert the same open-file-description lock; a different active owner
    # cannot be bypassed by passing an unlocked descriptor to this helper.
    fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
    result = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=0)
    try:
        deadline = time.monotonic() + STOPPED_READ_SECONDS
        result.set_progress_handler(lambda: int(time.monotonic() >= deadline), 1000)
        result.row_factory = sqlite3.Row
        result.execute('PRAGMA query_only=ON')
        if require_delete and result.execute('PRAGMA journal_mode').fetchone()[0] != 'delete':
            raise ValueError('TELEMETRY_REQUIRES_DELETE_JOURNAL')
        result.execute('BEGIN')
        return result
    except BaseException:
        result.close()
        raise


def stopped_timing_connection(path, journal_path, lease):
    return stopped_connection(path, journal_path, lease, require_delete=True)


def stored_runtime_timing_evidence(db, journal_path, start, end, *, scratch_directory=None, stopped_lease=None):
    """Financial commitments remain the denominator when diagnostics disappear."""
    try:
        binding = _telemetry.binding(db)
        if binding is None:
            return runtime_timing_evidence(db, start, end)
        path = _telemetry.private_file(_telemetry.store_path(journal_path))
        if path.stat().st_size > MAX_REPORT_SOURCE_BYTES:
            raise ValueError('TELEMETRY_SOURCE_TOO_LARGE')
        deadline = time.monotonic() + REPORT_COPY_SECONDS
        # Verify/query a bounded private snapshot, as with the financial report.
        # Hashing the retained archive under a source read transaction can block
        # DELETE-mode writer commits for the entire analysis. Copy in batches
        # first; never weaken the writer's failure record or terminal verifier.
        # The stopped audit already excludes the owner. Avoid copying its
        # retained archive a second time before hashing it under the same 5s
        # budget. Other callers retain the bounded private snapshot behavior.
        source = (stopped_timing_connection(path, journal_path, stopped_lease) if stopped_lease is not None else
                  connection(path, scratch_directory=scratch_directory, require_delete=True))
        with closing(source) as timings:
            timings.set_progress_handler(lambda: int(time.monotonic() >= deadline), 1000)
            _telemetry.check_identity(timings, binding)
            manifest = _telemetry.archive_manifest(timings, max_id=binding['archive_max_id'], deadline=deadline)
            if any(binding[k] != v for k, v in manifest.items()):
                raise ValueError('TELEMETRY_ARCHIVE_CHANGED')
            result = runtime_timing_evidence(db, start, end, timing_db=timings, telemetry_binding=binding)
            writers = timings.execute('SELECT COUNT(*),COALESCE(SUM(dropped),0),COALESCE(SUM(failures),0),'
                "COALESCE(SUM(status!='CLOSED' OR pending!=0),0) FROM telemetry_writers").fetchone()
            result['storage'] = {'kind': 'DETACHED', 'authority_id': binding['authority_id'],
                'telemetry_id': binding['telemetry_id'], 'archive': 'CONTENT_VERIFIED',
                'writers': writers[0], 'dropped': writers[1], 'write_failures': writers[2],
                'writers_not_closed': writers[3],
                'read_view': 'STOPPED_NATIVE_READ_TRANSACTION' if stopped_lease is not None else 'PRIVATE_SQLITE_SNAPSHOT',
                'boundary': 'LIVE_OBSERVATION_NOT_TERMINAL_PROOF',
                'qualification_ready': False}
            if writers[1] or writers[2]:
                result['status'] = 'PARTIAL'
            return result
    except (OSError, ValueError, TypeError, KeyError, sqlite3.Error) as exc:
        unavailable = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
        if isinstance(exc, TimeoutError) and CODE.fullmatch(str(exc)):
            unavailable = str(exc)
    return {'status': 'UNAVAILABLE', 'reason': unavailable,
            'records': 0, 'measured': 0, 'missing_or_invalid': 0,
            'coverage': runtime_timing_coverage(db, start, end),
            'storage': {'kind': 'DETACHED', 'qualification_ready': False}}


def report_window(started, finished):
    start = datetime.fromisoformat(started).astimezone(timezone.utc).isoformat()
    end = datetime.fromisoformat(finished).astimezone(timezone.utc).isoformat()
    if end < start:
        raise ValueError("INVALID_SESSION_WINDOW")
    return start, end


def owner_report(db, start, end, *, timing=None):
    """Project the same native rows from a stopped copy or verified publication."""
    result = {"window_start": start, "window_end": end, "live_enabled": False,
              "provider_calls": False, "state_modified": False}
    result["cycles"] = [dict(r) for r in db.execute(
        "SELECT slot,status,reason,started_at,completed_at FROM execution_option_runtime_slots "
        "WHERE started_at>=? AND started_at<=? ORDER BY slot DESC LIMIT 25", (start, end))]
    result["decisions"] = []
    for row in db.execute(
        "SELECT cycle_key,started_at,status FROM execution_option_opportunities "
        "WHERE started_at>=? AND started_at<=? ORDER BY started_at DESC LIMIT 5", (start, end)
    ):
        result["decisions"].append({"cycle_key": row["cycle_key"],
            "started_at": row["started_at"], "stored_status": row["status"],
            **decision_evidence(db, row["cycle_key"])})
    result['cycle_count'] = db.execute(
        'SELECT COUNT(*) FROM execution_option_runtime_slots WHERE started_at>=? AND started_at<=?',
        (start, end)).fetchone()[0]
    result['cycle_outcomes'] = [{'status': codes(r['status']), 'reason': codes(r['reason']),
                                 'count': r['count']} for r in db.execute(
        'SELECT status,reason,COUNT(*) AS count FROM execution_option_runtime_slots '
        'WHERE started_at>=? AND started_at<=? GROUP BY status,reason ORDER BY status,reason LIMIT 25',
        (start, end))]
    result['decision_count'] = db.execute(
        'SELECT COUNT(*) FROM execution_option_opportunities WHERE started_at>=? AND started_at<=?',
        (start, end)).fetchone()[0]
    result['cycles_omitted'] = max(0, result['cycle_count'] - len(result['cycles']))
    result['decisions_omitted'] = max(0, result['decision_count'] - len(result['decisions']))
    result["cycles"].reverse()
    result["decisions"].reverse()
    result["runtime_evidence"] = runtime_evidence(db, datetime.fromisoformat(end))
    result["reviewed_entry_resumes"] = db.execute(
        "SELECT COUNT(*) FROM execution_events WHERE kind='OPTION_REVIEWED_RESUME' "
        "AND occurred_at>=? AND occurred_at<=?", (start, end)).fetchone()[0]
    result['entry_control_history'] = entry_control_history(db, start, end)
    result["current_runtime"] = [dict(r) for r in db.execute(
        "SELECT status,reason,feed_sequence FROM execution_option_runtime WHERE id=1")]
    result['accepted_packet'] = None
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='execution_mixed_runtime_inputs'").fetchone():
        accepted = db.execute(
            "SELECT sequence,accepted_at,packet_json "
            "FROM execution_mixed_runtime_inputs WHERE status='DELIVERED' AND sequence="
            "(SELECT feed_sequence FROM execution_option_runtime WHERE id=1) "
            "AND accepted_at>=? AND accepted_at<=?", (start, end)).fetchone()
        if accepted:
            packet = json.loads(_packets.resolve(db, accepted['packet_json']))
            issues = packet.get('coverage_issues', [])
            if len(json.dumps(issues)) > 65536:
                issues = []
            result['accepted_packet'] = {'sequence': accepted['sequence'], 'accepted_at': accepted['accepted_at'],
                'kind': codes(packet.get('kind')), 'coverage_issues': codes(issues)}
    result["current_control"] = [dict(r) for r in db.execute(
        "SELECT halted,halt_reason FROM execution_control WHERE id=1")]
    (result["account_total_fills"], result["fill_count_source"],
     result["run_execution"]) = fill_evidence(db, start, end)
    result['entry_freshness'] = entry_freshness(db, start, end)
    result['model_spending'] = spending(db, start, end)
    result["runtime_failures"] = runtime_failures(db, start, end)
    event_columns = {r[1] for r in db.execute('PRAGMA table_info(execution_events)')}
    publication_available = {'occurred_at', 'kind', 'payload'} <= event_columns
    result['publication_failure_evidence'] = 'AVAILABLE' if publication_available else 'UNAVAILABLE'
    result["publication_failures"] = ([
        {"at": r["occurred_at"], "component": "PUBLISHER", **failure_evidence(r["payload"])}
        for r in db.execute("SELECT occurred_at,CASE WHEN length(payload)<=16384 THEN payload END AS payload "
            "FROM execution_events WHERE kind='CONNECTED_PUBLICATION_FAILED' "
            "AND occurred_at>=? AND occurred_at<=? ORDER BY rowid DESC LIMIT 10", (start, end))]
        if publication_available else [])
    result["runtime_timing"] = (timing() if timing is not None else
        {"status": "DEFERRED", "reason": "STOPPED_SOURCE_AUDIT_REQUIRED", "by_status": {}})
    result.update(owner_diagnostics(db, start, end))
    return result


def report(directory, started, finished, *, scratch_directory=None, _stopped_lease=None):
    start, end = report_window(started, finished)
    journal = directory / "owner/options.db"

    def open_source(path):
        if _stopped_lease is not None:
            return stopped_connection(path, journal, _stopped_lease)
        return connection(path, scratch_directory=scratch_directory)

    db = open_source(journal)
    try:
        result = owner_report(db, start, end, timing=lambda: stored_runtime_timing_evidence(
            db, directory / "owner/options.db", start, end, scratch_directory=scratch_directory,
            **({'stopped_lease': _stopped_lease} if _stopped_lease is not None else {})))
    finally:
        db.close()
    db = open_source(directory / "collector/collector.db")
    try:
        result["collection"] = [dict(r) for r in db.execute(
            "SELECT status,COUNT(*) AS attempts,MIN(sequence) AS first_sequence,"
            "MAX(sequence) AS last_sequence FROM attempts WHERE started_at>=? "
            "AND started_at<=? GROUP BY status", (start, end))]
        if 'packet_json' in {r[1] for r in db.execute('PRAGMA table_info(attempts)')}:
            latest = db.execute(
                "SELECT sequence,started_at,status,json_extract(packet_json,'$.kind') AS kind,"
                "CASE WHEN length(json_extract(packet_json,'$.coverage_issues'))<=65536 "
                "THEN json_extract(packet_json,'$.coverage_issues') END AS issues "
                "FROM attempts WHERE started_at>=? AND started_at<=? AND status='DELIVERED' "
                "AND json_valid(packet_json) ORDER BY sequence DESC LIMIT 1", (start, end)).fetchone()
            result['latest_packet'] = ({'sequence': latest['sequence'], 'started_at': latest['started_at'],
                'kind': codes(latest['kind']), 'coverage_issues': codes(json.loads(latest['issues'] or '[]'))}
                if latest else None)
            result['packet_summary'] = [{
                'kind': codes(row['kind']), 'coverage_issues': codes(json.loads(row['issues'] or '[]')),
                'packets': row['packets'], 'first_sequence': row['first_sequence'],
                'last_sequence': row['last_sequence'],
            } for row in db.execute(
                "SELECT json_extract(packet_json,'$.kind') AS kind,"
                "CASE WHEN length(json_extract(packet_json,'$.coverage_issues'))<=65536 "
                "THEN json_extract(packet_json,'$.coverage_issues') END AS issues,"
                "COUNT(*) AS packets,MIN(sequence) AS first_sequence,MAX(sequence) AS last_sequence "
                "FROM attempts WHERE started_at>=? AND started_at<=? AND packet_json IS NOT NULL "
                "AND json_valid(packet_json) GROUP BY kind,issues ORDER BY first_sequence LIMIT 25", (start, end))]
        result['collection_timing'] = timing_evidence(db, start, end)
        # Packet sequence is the collector attempt sequence; check both the
        # original hash and delivery before joining the two diagnostic ledgers.
        for trace in result.get('runtime_timing', {}).get('recent', []):
            sequence = trace.get('packet_sequence')
            bound = None
            if sequence is not None and 'packet_hash' in {r[1] for r in db.execute('PRAGMA table_info(attempts)')}:
                bound = db.execute('SELECT sequence,status,packet_hash FROM attempts WHERE sequence=?', (sequence,)).fetchone()
            trace['collector_attempt'] = sequence if bound and bound['status'] == 'DELIVERED' and bound['packet_hash'] == trace['packet_sha256'] else None
            trace['collector_binding'] = 'MATCHED' if trace['collector_attempt'] is not None else 'UNAVAILABLE_OR_MISMATCHED'

        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='attempt_failures'").fetchone():
            result['collector_failures'] = [{
                'sequence': row['sequence'], 'started_at': row['started_at'],
                **failure_evidence(row['details']),
                'source_capture': source_capture(db, row['sequence']),
            } for row in db.execute(
                'SELECT f.sequence,a.started_at,CASE WHEN length(f.details_json)<=65536 THEN f.details_json END AS details '
                'FROM attempt_failures f JOIN attempts a USING(sequence) '
                'WHERE a.started_at>=? AND a.started_at<=? AND f.sequence IN ('
                'SELECT f.sequence FROM attempt_failures f JOIN attempts a USING(sequence) '
                'WHERE a.started_at>=? AND a.started_at<=? ORDER BY f.sequence ASC LIMIT 3) '
                'UNION SELECT f.sequence,a.started_at,CASE WHEN length(f.details_json)<=65536 '
                'THEN f.details_json END FROM attempt_failures f JOIN attempts a USING(sequence) '
                'WHERE a.started_at>=? AND a.started_at<=? AND f.sequence IN ('
                'SELECT f.sequence FROM attempt_failures f JOIN attempts a USING(sequence) '
                'WHERE a.started_at>=? AND a.started_at<=? ORDER BY f.sequence DESC LIMIT 10) '
                'ORDER BY sequence', (start, end, start, end, start, end, start, end))]
    finally:
        db.close()
    concerns = []
    if result['run_execution'].get('reason') == 'RUN_FILL_EVIDENCE_INVALID':
        concerns.append('RUN_FILL_EVIDENCE_INVALID')
    if result['decision_count'] == 0:
        concerns.append('NO_DECISION_RECORDED')
    if result.get('runtime_evidence', {}).get('feed') in {'MISSING', 'STALE', 'FUTURE'}:
        concerns.append('FEED_' + result['runtime_evidence']['feed'])
    if any(row['status'] == 'FAILED' and row['attempts'] for row in result['collection']):
        concerns.append('COLLECTOR_FAILURES_RECORDED')
    if any(authorization_required(f) for f in result.get('collector_failures', [])):
        concerns.append('READ_AUTHORIZATION_REQUIRED_RECORDED')
    if result.get('publication_failures'):
        concerns.append('CONNECTED_PUBLICATION_FAILED')
    if result['runtime_failures']:
        concerns.append('RUNTIME_READ_FAILURES_RECORDED')
    if any('ENTRY_HEALTH_BLOCKED' in row['reason'] for row in result['decision_reason_counts']):
        concerns.append('ENTRY_HEALTH_BLOCKED')
    result['run_issues'] = concerns
    return result


def stopped_report(directory, started, finished, *, scratch_directory=None):
    """Exclude any owner, including a different session, throughout the full audit."""
    fd = os.open(directory / 'owner/options.db.runtime.lock', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError('STOPPED_REPORT_OWNER_LEASE_REQUIRED')
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError('STOPPED_REPORT_OWNER_ACTIVE') from exc
        return report(directory, started, finished, scratch_directory=scratch_directory, _stopped_lease=fd)
    finally:
        os.close(fd)


def _verified_projection(directory, binding, started, *, expected_source, expected_destination, clock_source):
    """Use the installed reader's binding/replacement/freshness and financial checks."""
    from app.mixed.dashboard_reader import parse_binding, read_publication
    from app.mixed.dashboard_snapshot import connect_readonly
    from app.mixed.dashboard_projection import PublishedAccountingObserver

    binding = parse_binding(json.dumps(binding))
    if (binding['source_journal'] != expected_source or binding['destination'] != expected_destination):
        raise ValueError('LIVE_REPORT_BINDING_CHANGED')

    def project():
        now = clock_source()
        start, end = report_window(started, now.isoformat())
        # Use the installed financial projection without rendering a second
        # dashboard's charts/decision history. The separate dashboard consumer
        # is exercised by its own request; both retain their original deadlines.
        observer = PublishedAccountingObserver(directory / 'options.db', binding['population_id'],
                                               binding=binding, clock=lambda: now)
        view = observer.report(limit=5)
        if view.get('status') != 'OK' or view.get('accounting') != 'VERIFIED':
            raise ValueError('LIVE_REPORT_ACCOUNTING_UNAVAILABLE')
        with closing(connect_readonly(directory / 'options.db')) as db:
            db.row_factory = sqlite3.Row
            deadline = time.monotonic() + REPORT_COPY_SECONDS
            db.set_progress_handler(lambda: int(time.monotonic() >= deadline), 1000)
            db.execute('BEGIN')
            value = owner_report(db, start, end)
        if value['account_total_fills'] != view['fill_count']:
            raise ValueError('LIVE_REPORT_FILL_COUNT_CHANGED')
        return value | {'accounting': 'VERIFIED'}

    return read_publication(directory, binding, clock_source, project)


def stopped_projection(directory, binding, started, *, expected_source, expected_destination):
    """Maintenance only. Do not issue a session report or disclose records."""
    receipt, result = _verified_projection(
        directory, binding, started, expected_source=expected_source, expected_destination=expected_destination,
        clock_source=lambda: datetime.now(UTC))
    if receipt['publication_state'] != 'STOPPED_RECORDS' or receipt['published_at'] != started:
        raise ValueError('MATCHING_STOPPED_PUBLICATION_REQUIRED')
    return {'status': 'STOPPED_PROJECTION_VERIFIED', 'accounting': result['accounting'],
            'fills': result['account_total_fills'], 'binding_sha256': receipt['binding_sha256'],
            'checkpoint': receipt['checkpoint'], 'provider_calls': False, 'live_enabled': False}


def published_report(directory, binding, started, *, expected_source, expected_destination,
                     clock_source=lambda: datetime.now(timezone.utc)):
    receipt, result = _verified_projection(
        directory, binding, started, expected_source=expected_source, expected_destination=expected_destination,
        clock_source=clock_source)
    if (receipt['publication_state'] != 'CURRENT'
            or datetime.fromisoformat(receipt['published_at']) < datetime.fromisoformat(started)):
        raise ValueError('LIVE_REPORT_CURRENT_SESSION_REQUIRED')
    return result | {'observation_profile': LIVE_REPORT_PROFILE,
                     'report_source': 'PUBLISHED_DASHBOARD', 'publication': receipt,
                     'collector_evidence': 'DEFERRED_UNTIL_STOPPED_AUDIT',
                     'qualification_ready': False}


def host_live_report(container, started):
    """A bounded reader in the worker's exact image; mount only its publication and this reporter."""
    image = container.get('image')
    cmd = container.get('cmd')
    prefix = ['python', '-I', '-W', 'error', '-m', 'app.mixed.connected_runtime', 'run']
    if (not isinstance(cmd, list) or cmd[:len(prefix)] != prefix
            or cmd.count('--snapshot-directory') != 1):
        raise ValueError('LIVE_REPORT_PINNED_WORKER_REQUIRED')
    index = cmd.index('--snapshot-directory') + 1
    destination = cmd[index] if index < len(cmd) else None
    return _read_display(image, destination, started, stopped=False)


def verify_stopped_display(image, destination, snapshot):
    value = _read_display(image, destination, snapshot['published_at'], stopped=True)
    if (value.get('status') != 'STOPPED_PROJECTION_VERIFIED'
            or any(value.get(k) != snapshot[k] for k in ('binding_sha256', 'checkpoint', 'fills'))):
        raise ValueError('STOPPED_PROJECTION_CHANGED')
    return value['status']


def _read_display(image, destination, started, *, stopped):
    if not isinstance(image, str) or not re.fullmatch(r'sha256:[a-f0-9]{64}', image):
        raise ValueError('LIVE_REPORT_PINNED_WORKER_REQUIRED')
    if destination not in {'/exports/connected-v1', '/exports/connected-price-options-v1'}:
        raise ValueError('LIVE_REPORT_PUBLICATION_REQUIRED')
    directory = EXPORTS / Path(destination).name
    info = directory.lstat()
    if directory.resolve() != directory or not stat.S_ISDIR(info.st_mode) or info.st_uid != 0:
        raise ValueError('LIVE_REPORT_PUBLICATION_REQUIRED')
    fd = os.open(directory / 'binding.json', os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
                or stat.S_IMODE(info.st_mode) != 0o600 or not 0 < info.st_size <= 4096):
            raise ValueError('LIVE_REPORT_PRIVATE_BINDING_REQUIRED')
        binding = json.loads(stream.read(4097))
    if binding.get('destination') != destination or binding.get('source_journal') != '/source/options.db':
        raise ValueError('LIVE_REPORT_BINDING_CHANGED')
    if (binding.get('publisher_uid'), binding.get('reader_uid'), binding.get('reader_gid')) != (0, 10001, 10001):
        raise ValueError('LIVE_REPORT_READER_IDENTITY_CHANGED')
    name = 'trade-bot-paper-report-' + uuid.uuid4().hex
    script = Path(__file__).resolve()
    target = '/opt/trade-bot/scripts/paper-session-report.py'
    function = 'stopped_projection' if stopped else 'published_report'
    bootstrap = (
        'import importlib.util,json,signal,sys;from pathlib import Path;signal.alarm(15);'
        f's=importlib.util.spec_from_file_location("report",{target!r});'
        'm=importlib.util.module_from_spec(s);s.loader.exec_module(m);'
        f'print(json.dumps(m.{function}(Path(sys.argv[3]),json.loads(sys.argv[1]),sys.argv[2],'
        'expected_source="/source/options.db",expected_destination=sys.argv[3])))')
    args = ['docker', 'run', '--rm', '--pull=never', '--name', name, '--network', 'none', '--read-only',
            '--user', '10001:10001', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges:true',
            '--memory', '256m', '--memory-swap', '256m', '--cpus', '0.5', '--pids-limit', '32',
            '--tmpfs', '/tmp:size=32m,mode=1777', '-e', 'TRADER_LIVE_ENABLED=false',
            '--mount', f'type=bind,src={directory},dst={destination},readonly',
            '--mount', f'type=bind,src={script},dst={target},readonly', image,
            'python', '-I', '-W', 'error', '-c', bootstrap, json.dumps(binding), started, destination]
    try:
        output = subprocess.run(args, capture_output=True, text=True, timeout=20, check=True)
    except (OSError, subprocess.SubprocessError) as exc:
        # A lost CLI reply may leave our reader alive. Never stop the trading worker.
        try:
            subprocess.run(['docker', 'rm', '--force', name], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=5, check=False)
        except (OSError, subprocess.SubprocessError) as cleanup:
            exc.add_note('Reader cleanup unavailable: ' + type(cleanup).__name__)
        raise
    if len(output.stdout) > 1024 * 1024:
        raise ValueError('LIVE_REPORT_TOO_LARGE')
    value = json.loads(output.stdout)
    if (value.get('accounting') != 'VERIFIED'
            or (not stopped and (value.get('observation_profile') != LIVE_REPORT_PROFILE
                                 or value.get('report_source') != 'PUBLISHED_DASHBOARD'))
            or value.get('live_enabled') is not False or value.get('provider_calls') is not False):
        raise ValueError('LIVE_REPORT_VERIFICATION_REQUIRED')
    return value


def terminal_failures(container_id):
    """Read only the stopped container's final structured failure, never emit raw logs."""
    if not isinstance(container_id, str) or not re.fullmatch(r'[0-9a-f]{64}', container_id):
        return []
    try:
        with tempfile.TemporaryFile() as output:
            command = subprocess.run(['docker', 'logs', '--tail', '1', container_id],
                                     stdout=output, stderr=subprocess.DEVNULL, timeout=5)
            if command.returncode or not 0 < output.tell() <= 32768:
                return []
            output.seek(0)
            payload = json.loads(output.read())
    except (OSError, ValueError, RecursionError, subprocess.TimeoutExpired):
        return []
    if not isinstance(payload, dict) or payload.get('status') != 'UNAVAILABLE' or payload.get('live_enabled') is not False:
        return []
    parts = payload.get('failures')
    if parts is None and payload.get('reason') == 'CONNECTED_RUNTIME_UNAVAILABLE' and isinstance(payload.get('failure'), dict):
        parts = [dict(payload['failure'], component='WORKER')]
    if not isinstance(parts, list):
        return []
    failures = []
    for part in parts[:8]:
        if not isinstance(part, dict) or part.get('component') not in ('RUNTIME','COLLECTOR','PUBLISHER','TERMINAL_PUBLISHER','WORKER'):
            continue
        safe = failure_evidence(json.dumps(part))
        error = part.get('error_class')
        if error not in ('SHUTDOWN_TIMEOUT', 'UNEXPECTED_RETURN'):
            error = safe.get('error_class', 'OTHER_ERROR')
        failure = {'component': part['component'], 'error_class': error, 'frames': safe['frames']}
        failure.update({k: safe[k] for k in ('sqlite_errorcode', 'sqlite_errorname') if k in safe})
        process = safe_process(part.get('option_process'))
        if process:
            failure['option_process'] = process
        failures.append(failure)
    return failures


def session_timing(cmd, start, end):
    # Only recover the duration from the inspected connected worker's own argv.
    planned = None
    prefix = ['python', '-I', '-W', 'error', '-m', 'app.mixed.connected_runtime', 'run']
    if isinstance(cmd, list) and cmd[:len(prefix)] == prefix and cmd.count('--seconds') == 1:
        index = cmd.index('--seconds') + 1
        if index < len(cmd) and isinstance(cmd[index], str) and re.fullmatch(r'[1-9][0-9]{0,4}', cmd[index]):
            value = int(cmd[index])
            if value <= 86400:
                planned = value
    elapsed = None
    try:
        first, last = datetime.fromisoformat(start), datetime.fromisoformat(end)
        if first.tzinfo is not None and last.tzinfo is not None and first.year > 1 and last >= first:
            elapsed = (last - first).total_seconds()
    except (ValueError, TypeError, OverflowError):
        pass
    return {'planned_seconds': planned, 'elapsed_seconds': elapsed}


def inspect_session(run_id):
    fmt = '{"id":{{json .Id}},"image":{{json .Image}},"state":{{json .State}},"cmd":{{json .Config.Cmd}},"label":{{json (index .Config.Labels "trade-bot.connected-session-v1")}}}'
    inspected = subprocess.run(
        ["docker", "inspect", "--format", fmt, "trade-bot-connected-" + run_id],
        capture_output=True, text=True, timeout=5,
    )
    if inspected.returncode or len(inspected.stdout) > 16384:
        raise ValueError("SESSION_INSPECTION_FAILED")
    container = json.loads(inspected.stdout)
    if not container.get("label"):
        raise ValueError("NOT_A_CONNECTED_SESSION")
    state = container["state"]
    if state['Status'] not in {'running', 'exited', 'dead'}:
        raise ValueError('SESSION_NOT_RUNNING_OR_FINISHED')
    if (not re.fullmatch('[a-f0-9]{64}', str(container.get('id')))
            or not re.fullmatch('sha256:[a-f0-9]{64}', str(container.get('image')))):
        raise ValueError('SESSION_IDENTITY_REQUIRED')
    return container


def session_report(run_id, *, expected_container=None, expected_image=None, stopped_only=False):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,39}", run_id):
        raise ValueError("INVALID_RUN_ID")
    container = inspect_session(run_id)
    if ((expected_container is not None and container['id'] != expected_container)
            or (expected_image is not None and container['image'] != expected_image)):
        raise ValueError('SESSION_IDENTITY_CHANGED')
    state = container['state']
    active = state['Status'] == 'running'
    if stopped_only and active:
        raise ValueError('STOPPED_REPORT_REQUIRED')
    end = datetime.now(timezone.utc).isoformat() if active else state.get('FinishedAt')
    start = state.get('StartedAt')
    timing = session_timing(container.get('cmd'), start, end)
    if timing['elapsed_seconds'] is None:
        if active:
            raise ValueError('SESSION_WINDOW_UNAVAILABLE')
        result = {'provider_calls': False, 'state_modified': False, 'live_enabled': False,
                  'run_issues': ['SESSION_WINDOW_UNAVAILABLE'],
                  'run_execution': {'status': 'UNAVAILABLE', 'reason': 'SESSION_WINDOW_UNAVAILABLE'}}
    elif active:
        result = host_live_report(container, start)
        timing = session_timing(container.get('cmd'), start, result['window_end'])
    else:
        result = stopped_report(STATE, start, end)
    if not active and (state['Status'] == 'dead' or state.get('ExitCode') != 0):
        result['worker_exit'] = {'exit_code': state.get('ExitCode'),
                                 'oom_killed': state.get('OOMKilled'),
                                 'failures': terminal_failures(container.get('id'))}
    latest = inspect_session(run_id)
    if (any(latest[k] != container[k] for k in ('id', 'image', 'cmd', 'label'))
            or any(latest['state'].get(k) != state.get(k) for k in
                   ('Status', 'StartedAt', 'FinishedAt', 'ExitCode', 'OOMKilled'))):
        raise ValueError('SESSION_CHANGED_DURING_REPORT')
    result['session_timing'] = timing
    result.update(run_id=run_id, container_exit_code=None if active else state.get('ExitCode'),
                  container_id=container['id'], image_id=container['image'],
                  status='CURRENT_SESSION_REPORT' if active else 'SAVED_SESSION_REPORT',
                  operation=operation(result, state))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument('--format', choices=('json', 'text'), default='json')
    parser.add_argument('--expected-container')
    parser.add_argument('--expected-image')
    args = parser.parse_args()
    result = session_report(args.run_id, expected_container=args.expected_container,
                            expected_image=args.expected_image)
    print(short_report(result) if args.format == 'text' else json.dumps(result, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, AttributeError, OSError,
            sqlite3.Error, subprocess.SubprocessError) as exc:
        reason = str(exc) if type(exc) is ValueError and CODE.fullmatch(str(exc)) else type(exc).__name__
        print(json.dumps({"status": "UNAVAILABLE", "reason": reason,
                          "state_modified": False, "provider_calls": False}))
        raise SystemExit(2)
