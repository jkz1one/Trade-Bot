#!/usr/bin/env python3
"""Offline diagnosis of the blocked December 22 input check. No release authority."""

import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

CAPTURE_ROOT = Path('/root')
SESSION = '2026-12-22'
HELPER = '42c80b35a0bd6bceaf4bb3937211cd9dd5f0f654'
TOOLS = ('get_equity_historicals', 'get_equity_quotes', 'get_option_quotes')
OBSERVED = {'sample': 3, 'tool': TOOLS[2], 'error': 'ValueError'}
# Only fixed codes can cross the offline replay boundary.
REASONS = {
    'Every requested quote must be available': 'QUOTE_UNAVAILABLE',
    'Incomplete subject coverage': 'MISSING_SUBJECT',
    'Explicit timezone-aware observation clock required': 'INVALID_SOURCE_CLOCK',
    'Invalid decimal money': 'INVALID_DECIMAL',
    'Finite money with at most 28 digits and scale/exponent 12 required': 'DECIMAL_RANGE',
    'Money requires Decimal, decimal text or integer, never float/bool': 'NON_DECIMAL_PRICE',
    'Reviewed Robinhood option identity required': 'PROVIDER_IDENTITY',
    'Successful bounded structured read required': 'READ_ENVELOPE',
}
CODES = frozenset(REASONS.values()) | {
    'RECEIPT_OUTSIDE_CAPTURE', 'INVALID_RECEIPT', 'INVALID_SOURCE_CLOCK', 'DUPLICATE_ID',
    'UNREQUESTED_ID', 'NEGATIVE_BID', 'NEGATIVE_ASK', 'CROSSED_OPTION', 'SOURCE_AFTER_RECEIPT', 'OTHER',
}
LEADS = ('UP_TO_10_MS', 'UP_TO_100_MS', 'UP_TO_1_S', 'OVER_1_S')
CLOCKS = ('BY_COLLECTION', 'BY_CHECK', 'AFTER_CHECK')


def require(ok):
    if not ok:
        raise ValueError('EVIDENCE_MISMATCH')


def classify(exc, call, raw, received, collected, checked):
    from app.options.models import _decimal
    from app.options.read_mapping import instant, quote_rows

    # The mapper already rejected. Distinguish compound predicates in native request order.
    message = exc.args[0] if exc.args else None
    if isinstance(message, str) and message.startswith('Invalid isoformat string:'):
        return {'reason': 'INVALID_SOURCE_CLOCK'}
    if message not in ('Unexpected or duplicate subject', 'Invalid option book', 'Source quote cannot follow receipt'):
        return {'reason': REASONS.get(message, 'OTHER')}
    data = raw['structuredContent']['data']
    ids = call.arguments['instrument_ids']
    if message == 'Unexpected or duplicate subject':
        seen = set()
        for row in data['results']:
            key = row['quote']['instrument_id']
            if key not in ids:
                return {'reason': 'UNREQUESTED_ID'}
            if key in seen:
                return {'reason': 'DUPLICATE_ID'}
            seen.add(key)
    for quote in quote_rows(data, ids, 'instrument_id'):
        if message == 'Source quote cannot follow receipt':
            source = instant(quote['updated_at'])
            if source > received:
                lead = (source - received).total_seconds()
                return {'reason': 'SOURCE_AFTER_RECEIPT',
                        'lead': LEADS[sum(lead > cutoff for cutoff in (0.01, 0.1, 1))],
                        'clock': CLOCKS[0 if source <= collected else 1 if source <= checked else 2]}
        else:
            bid, ask = _decimal(quote['bid_price']), _decimal(quote['ask_price'])
            if bid < 0 or ask < 0:
                return {'reason': 'NEGATIVE_BID' if bid < 0 else 'NEGATIVE_ASK'}
            if ask and bid > ask:
                return {'reason': 'CROSSED_OPTION'}
    raise ValueError('PREDICATE_MISMATCH')


def explain(native, instruments, capture, checked):
    call, receipt = capture.plan.calls[2], capture.observations[2]
    try:
        received = native.instant(receipt['received_at'])
    except ValueError:
        return {'reason': 'INVALID_RECEIPT'}
    if not capture.started_at <= received <= capture.collected_at:
        return {'reason': 'RECEIPT_OUTSIDE_CAPTURE'}
    try:
        native.option_quotes_and_metadata(capture.schemas, call, receipt['raw'],
                                          received_at=received, instruments=instruments)
    except ValueError as exc:
        require(type(exc) is ValueError)
        return classify(exc, call, receipt['raw'], received, capture.collected_at, checked)
    raise ValueError('REJECTION_NOT_REPRODUCED')


def read_clocks(capture, checked):
    """Aggregates only. Compare every source to its own read, including healthy peers."""
    from app.options.read_mapping import instant

    equity, options = capture.observations[1:]
    def quotes(read):
        return [r['quote'] for r in read['raw']['structuredContent']['data']['results']]

    eq = max(instant(q[k]) for q in quotes(equity) for k in ('venue_bid_time', 'venue_ask_time'))
    sources = [instant(q['updated_at']) for q in quotes(options)]
    receipt = instant(options['received_at'])
    # Per-read brackets are close. The full worker and parent start at different points.
    errors = []
    for read in capture.observations:
        if 'attempted_at' in read and 'elapsed_seconds' in read:
            wall = instant(read['received_at']) - instant(read['attempted_at'])
            errors.append(abs(wall.total_seconds() - read['elapsed_seconds']))
    return {'options': len(sources), 'ahead': sum(t > receipt for t in sources),
            'after_check': sum(t > checked for t in sources),
            'whole_second': sum(t.microsecond == 0 for t in sources),
            'option_max_ms': round(1000 * (max(sources) - receipt).total_seconds()),
            'equity_max_ms': round(1000 * (eq - instant(equity['received_at'])).total_seconds()),
            'wall_gap_ms': round(1000 * max(errors)) if len(errors) == 3 else None}


def bounded_clocks(reads):
    require(isinstance(reads, list) and len(reads) == 3)
    for item in reads:
        require(set(item) == {'options', 'ahead', 'after_check', 'whole_second',
                              'option_max_ms', 'equity_max_ms', 'wall_gap_ms'})
        require(all(type(v) is int and abs(v) <= 86400000 or (k == 'wall_gap_ms' and v is None)
                    for k, v in item.items()))
        require(1 <= item['options'] <= 6 and 0 <= item['after_check'] <= item['ahead'] <= item['options']
                and 0 <= item['whole_second'] <= item['options'])
    require([r['ahead'] > 0 for r in reads] == [False, False, True])
    return reads


def replay(catalog, inputs, config, session):
    from app.mixed import feed_readiness as native
    from app.options.operator_inbox import private_directory, read
    from app.options.read_gateway import CapturePlan

    def value(path, size=8 * 1024 * 1024):
        return json.loads(read(path, size))

    for directory in (catalog, inputs):
        private_directory(directory)
    day, calendar = date.fromisoformat(session), native.XNYSCalendar()
    base = native.FeedPolicy.model_validate(value(config / 'policy.json', 256 * 1024))
    schemas = native.reviewed_schemas(native.ReadSchemas.model_validate(value(config / 'schemas.json', 256 * 1024)))
    artifacts = [value(catalog / name) for name in ('contracts.json', 'quotes-1.json', 'quotes-2.json', 'quotes-3.json')]
    policy, hashes = native.diagnostic_policy(base, artifacts[0], artifacts[1:], day, calendar)
    summary, report = (value(path / 'report.json', 65536) for path in (catalog, inputs))
    require(summary['status'] == 'CATALOG_CAPTURED' and summary['target_session'] == session
            and summary['capture_hashes'] == hashes and summary['live_enabled'] is summary['trading_ready'] is False)
    expected = {'version': 'degen-input-readiness-v1', 'target_session': session, 'status': 'INPUTS_UNAVAILABLE',
                    'strategy': 'DEGEN', 'symbols': [s.symbol for s in policy.stocks], 'planned_samples': 3,
                    'attempted_samples': 3, 'usable_samples': 2, 'requested_tool_calls': 9, 'maximum_tool_calls': 9,
                    'option_candidates': [i.instrument_id for i in policy.candidates], 'catalog_capture_hashes': hashes,
                    'policy_sha256': native.digest(policy.model_dump(mode='json')), 'schema_sha256': schemas.sha256,
                    'base_policy_sha256': native.digest(base.model_dump(mode='json')), 'entitlement': 'UNKNOWN',
                    'diagnostic_quote_age_seconds': native.QUOTE_AGE_SECONDS, 'live_enabled': False, 'owner_modified': False,
                    'trading_ready': False, 'model_calls': 0, 'orders_submitted': 0}
    require(native.digest({k: report[k] for k in expected}) == native.digest(expected)
            and len(report['samples']) == 3 and set(expected['symbols']) == {'SPY', 'QQQ'}
            and policy.calls_per_minute >= 9)
    seen, prior, samples = set(), None, []
    for i, sample in enumerate(report['samples'], 1):
        plan = CapturePlan.model_validate(value(inputs / f'sample-{i}-plan.json'))
        capture = native.CaptureResult.model_validate(value(inputs / f'sample-{i}-capture.json'))
        saved = value(inputs / f'sample-{i}-result.json', 65536)
        checked = native.instant(saved['checked_at'])
        window = calendar.current_window(capture.started_at)
        require(native.window_reason(capture.started_at, window, day) is None
                and native.window_reason(checked, calendar.current_window(checked), day) is None
                and capture.request_id not in seen and capture.status == 'COMPLETE'
                and len(capture.observations) == 3
                and (prior is None or capture.started_at >= prior + timedelta(seconds=policy.poll_seconds)))
        samples.append((capture, checked))
        seen.add(capture.request_id)
        prior = checked
        # Reconstruct the request at its stored bar boundary, never at today's clock.
        end = native.instant(plan.calls[0].arguments['end_time'])
        require(tuple(c.tool for c in plan.calls) == TOOLS and end.timestamp() % 300 == 0
                and 0 <= (capture.started_at - end).total_seconds() < 300 + policy.capture.timeout_seconds)
        original, instruments = native.planned(policy, (), end, window, cycle=True)
        require(original == plan)
        assessed = native.assess(policy, schemas, plan, instruments, capture, checked)
        require(native.digest(assessed) == native.digest(saved) == native.digest(sample)
                and assessed['inputs_observed'] is (i < 3))
    require(assessed['issues'] == ['options:NATIVE_MAPPING_REJECTED']
            and assessed['reads'][2]['error_class'] == OBSERVED['error'])
    result = explain(native, instruments, capture, checked)
    if result['reason'] == 'SOURCE_AFTER_RECEIPT':
        result['sample_clocks'] = [read_clocks(*s) for s in samples]
    return result


def snapshot(admin, output, record):
    """Bind stage digests and compare the raw files before and after the local replay."""
    provider = admin.provider
    files = {}
    expected = ('WINDOW_OPEN', 'CATALOG_CAPTURED', 'INPUTS_UNAVAILABLE')
    for stage, name, status in zip(record['stages'], ('window', 'catalog', 'inputs'), expected, strict=True):
        path = output / (name + '.json')
        admin.private(path)
        require(path.stat().st_size <= 128 * 1024)
        raw = path.read_bytes()
        require(stage['stage'] == name and stage['sha256'] == hashlib.sha256(raw).hexdigest())
        data = json.loads(raw)
        require(stage['status'] == data['status'] == status and data['target_session'] == SESSION)
        if name == 'window':
            continue
        root = Path(record[name])
        prefix = 'trade-bot-readiness-' if name == 'inputs' else 'trade-bot-options-proof-'
        require(root.parent == CAPTURE_ROOT and re.fullmatch(prefix + '[a-z0-9_]{8}', root.name))
        admin.private(root, True)
        admin.private(root / 'report.json')
        require((root / 'report.json').stat().st_size <= 65536)
        report = admin.read(root / 'report.json')
        augmented = dict(report, evidence_directory=str(root))
        if name == 'inputs':
            augmented.update(release=record['release'], image_id=record['image_id'])
        require(admin.host.digest(data) == admin.host.digest(augmented))
    for name in ('policy.json', 'schemas.json'):
        path = provider.connected.STATE / 'config' / name
        admin.private(path)
        files[name] = provider.recovery.sha(path)
        require(files[name] == record['configuration_sha256'][str(path)])
    return files | provider.source_receipts(record['catalog'], record['inputs'])


def inspect_saved(admin):
    output = Path(admin.read(admin.JOB / 'launch.json')['directory'])
    require(output.parent == admin.host.EVIDENCE and re.fullmatch('trade-bot-provider-[a-z0-9_]{8}', output.name))
    record = admin.read(output / 'provider.json')
    require(record['version'] == 'paper-provider-check-v1' and record['unit'] == output.name + '.service'
            and record['target_session'] == SESSION and record['harness_release'] == HELPER
            and all(record[k] == admin.PIN[k] for k in ('release', 'image_id'))
            and record['status'] == 'BLOCKED' and record['active_stage'] == 'inputs'
            and all(record[k] is False for k in ('live_enabled', 'trading_ready', 'daily_paper_resumed',
                                                'full_release_qualified', 'owner_modified'))
            and all(type(record[k]) is int and record[k] == 0 for k in
                    ('model_calls', 'orders_submitted', 'metadata_requests')))
    provider = admin.provider
    provider.identities(output, record)
    before = snapshot(admin, output, record)
    failures = admin.load('paper-r3-provider').mapping_failures(admin.read(output / 'inputs.json')['samples'])
    require(failures == [OBSERVED])
    c = provider.connected
    config = c.STATE / 'config'
    result = c.h.docker('run', '--rm', '--pull=never', '--network', 'none', '--log-driver', 'none',
                        *c.isolation(), *c.mount(Path(__file__).resolve(), '/replay.py'),
                        *c.mount(record['catalog'], '/catalog'), *c.mount(record['inputs'], '/inputs'),
                        *c.mount(config / 'policy.json', '/config/policy.json'),
                        *c.mount(config / 'schemas.json', '/config/schemas.json'), admin.PIN['image_id'],
                        'python', '-IB', '-W', 'error', '/replay.py', '--inside', timeout=60)
    require(result.returncode == 0 and len(result.stdout) <= 2048 and before == snapshot(admin, output, record)
            and admin.host.digest(record) == admin.host.digest(admin.read(output / 'provider.json')))
    info = json.loads(result.stdout)
    require(info['reason'] in CODES)
    detail = OBSERVED | {'reason': info['reason']}
    if info['reason'] == 'SOURCE_AFTER_RECEIPT':
        require(info['lead'] in LEADS and info['clock'] in CLOCKS)
        detail.update(lead=info['lead'], clock=info['clock'],
                      sample_clocks=bounded_clocks(info['sample_clocks']))
    return detail


def local_output(*args):
    try:
        return subprocess.run(args, text=True, capture_output=True, timeout=5, check=True,
                              env=dict(os.environ, LC_ALL='C', SYSTEMD_COLORS='0')).stdout.strip()
    except (OSError, ValueError, subprocess.SubprocessError):
        return ''


def current_clock():
    """Current state only. Never print the time server name, address or tracking text."""
    state = local_output('timedatectl', 'show', '--property=NTPSynchronized', '--value')
    result = {'synchronized': {'yes': True, 'no': False}.get(state)}
    if local_output('systemctl', 'is-active', 'systemd-timesyncd.service') == 'active':
        report = local_output('timedatectl', '--no-pager', 'timesync-status')
        offset = re.search(r'^\s*Offset:\s*([+-]?\d{1,6}(?:\.\d+)?)\s*(us|µs|ms|s)\s*$', report, re.MULTILINE)
        if offset:
            scale = {'us': 0.001, 'µs': 0.001, 'ms': 1, 's': 1000}
            result['timesyncd_abs_offset_ms'] = round(abs(float(offset[1])) * scale[offset[2]], 3)
    elif local_output('systemctl', 'is-active', 'chrony.service') == 'active':
        report = local_output('chronyc', '-n', '-h', '/run/chrony/chronyd.sock', 'tracking')
        offset = re.search(r'^System time\s*:\s*(\d{1,6}(?:\.\d+)?) seconds (fast|slow) of NTP time', report, re.MULTILINE)
        if offset:
            result['chrony_abs_correction_ms'] = round(float(offset[1]) * 1000, 3)
    return result


def main(args):
    if args == ['--inside']:
        import signal
        signal.alarm(45)
        result = replay(Path('/catalog'), Path('/inputs'), Path('/config'), SESSION)
        print(json.dumps(result))
        return
    require(os.geteuid() == 0 and (not args or (len(args) == 1 and re.fullmatch('[a-z0-9]{25}', args[0]))))
    spec = importlib.util.spec_from_file_location('admin', Path(__file__).with_name('paper-schema-provider.py'))
    admin = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(admin)
    failure = inspect_saved(admin)
    result = {'status': 'REJECTION_REPRODUCED', 'prior_samples_matched': 2, 'failure': failure,
              'full_release_qualified': False, 'live_enabled': False}
    if failure['reason'] == 'SOURCE_AFTER_RECEIPT':
        result['clock_now'] = current_clock()
    if args:
        result['cache_preview'] = admin.cache_preview(args[0])
        version = local_output('docker', '--context', 'default', 'buildx', 'version')
        match = re.search(r'\bv(\d{1,3}\.\d{1,3}\.\d{1,3})\b', version)
        result['buildx_version'] = match[1] if match else None
    try:
        result['candidate_storage'] = admin.storage()
    except (OSError, ValueError):
        result['candidate_storage'] = {'forecast': 'UNAVAILABLE'}
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    try:
        main(sys.argv[1:])
    except Exception as exc:  # noqa: BLE001 -- Never print exception text or subprocess output.
        from traceback import walk_tb
        lines = [n for f, n in walk_tb(exc.__traceback__) if f.f_globals is globals()
                 and f.f_code.co_name != 'require']
        print(json.dumps({'status': 'REPLAY_UNVERIFIED', 'check_line': lines[-1], 'live_enabled': False}))
        raise SystemExit(1) from None
