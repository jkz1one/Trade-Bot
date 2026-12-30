"""Offline strike comparison on reviewed same-day instruments. No provider or order access."""
from datetime import datetime
from decimal import localcontext
from zoneinfo import ZoneInfo

from app.options.selection import plan_contract_reads


def comparison(scans, listing, fixed_ids, *, protected_ids, listed_at, now):
    """Plan a single paired observation. Inputs are validated DegenScans and OptionInstruments.

    The caller supplies only the bounded same-session listing known before selection.
    Refuse an incomplete comparison instead of dropping held or pending subjects.
    """
    if len(scans) != 2 or {s.symbol for s in scans} != {'SPY', 'QQQ'}:
        raise ValueError('UNIVERSE')
    if scans[0].completed_through != scans[1].completed_through:
        raise ValueError('BAR_MISMATCH')
    for scan in scans:
        if (scan.version != 'degen-completed-bars-v1' or scan.issues or scan.evaluated_at != now
                or scan.completed_through is None or scan.completed_through.utcoffset() is None
                or not 0 <= (now - scan.completed_through).total_seconds() < 300
                or scan.completed_through.timestamp() % 300 or scan.last_close is None
                or not scan.last_close.is_finite() or scan.last_close <= 0):
            raise ValueError('COMPLETED_BAR_REQUIRED')
    return _select({s.symbol: s.last_close for s in scans}, listing, fixed_ids,
                   protected_ids, listed_at, now) | {'scans': {s.symbol: s for s in scans}}


def _select(closes, listing, fixed_ids, protected_ids, listed_at, now):
    if set(closes) != {'SPY', 'QQQ'}:
        raise ValueError('UNIVERSE')
    if not isinstance(now, datetime) or now.utcoffset() is None or listed_at.utcoffset() is None:
        raise ValueError('OFFSET_REQUIRED')
    session = now.astimezone(ZoneInfo('America/New_York')).date()
    if listed_at > now or listed_at.astimezone(ZoneInfo('America/New_York')).date() != session:
        raise ValueError('LISTING_TIME')
    if not 4 <= len(listing) <= 4096 or len(fixed_ids) != 4 or len(set(fixed_ids)) != 4:
        raise ValueError('LISTING_SIZE')
    if (isinstance(protected_ids, str) or len(protected_ids) > 8
            or any(not isinstance(i, str) or not i for i in protected_ids)):
        raise ValueError('PROTECTED_SUBJECTS')
    pairs = {'SPY': {}, 'QQQ': {}}
    seen = set()
    for item in listing:
        c = item.contract
        if (not item.instrument_id or item.instrument_id in seen or item.provider != 'robinhood'
                or not item.metadata_complete or not item.option_tradable
                or c.underlying not in pairs or c.root != c.underlying or c.expiration != session
                or c.adjusted or c.multiplier != 100 or c.last_trading_at <= now
                or c.right not in ('CALL', 'PUT') or not c.strike.is_finite() or c.strike <= 0):
            raise ValueError('LISTING_IDENTITY')
        seen.add(item.instrument_id)
        sides = pairs[c.underlying].setdefault(c.strike, {})
        if c.right in sides:
            raise ValueError('DUPLICATE_SIDE')
        sides[c.right] = item.instrument_id
    symbols = {}
    subjects = set(fixed_ids).union(protected_ids)
    for symbol, close in closes.items():
        paired = {k: v for k, v in pairs[symbol].items() if len(v) == 2}
        baseline = [k for k, v in paired.items() if set(v.values()) <= set(fixed_ids)]
        if len(baseline) != 1:
            raise ValueError('BASELINE_PAIR_REQUIRED')
        with localcontext(prec=192):
            nearest = min(paired, key=lambda k: (abs(k - close), k))
        subjects.update(paired[nearest].values())
        symbols[symbol] = dict(fixed=paired[baseline[0]], rotating=paired[nearest])
    if len(subjects) > 8:
        raise ValueError('COMPARISON_OVER_CAPACITY')
    return dict(symbols=symbols, instrument_ids=sorted(subjects), execution_authority=False,
                instruments={i.instrument_id: i for i in listing if i.instrument_id in subjects})


def compare_plans(fixed, rotating, scan, side, identities):
    """Compare original plan_contract_reads results for one confirmed direction."""
    if (side not in ('CALL', 'PUT') or fixed.symbol != rotating.symbol
            or fixed.symbol != scan.symbol or scan.issues
            or not any(o.right == side and o.status == 'CONFIRMED' for o in scan.observations)
            or fixed.evaluated_at != rotating.evaluated_at or scan.evaluated_at != fixed.evaluated_at):
        raise ValueError('UNPAIRED_PLANS')
    flags = {}
    for name, plan in (('fixed', fixed), ('rotating', rotating)):
        planned = {i.instrument_id: i.contract.right for i in plan.instruments}
        expected = identities[name]
        if (set(expected) != {'CALL', 'PUT'} or len(set(expected.values())) != 2
                or len(planned) != len(plan.instruments)
                or set(planned).intersection(plan.exclusions)
                or set(planned).union(plan.exclusions) != set(expected.values())
                or any(expected[right] != key for key, right in planned.items())
                or (plan.issues and (tuple(plan.issues) != ('NO_ELIGIBLE_METADATA',) or planned))):
            raise ValueError('PLAN_COVERAGE')
        reasons = plan.exclusions.get(expected[side], ())
        if expected[side] not in planned and (not reasons or set(reasons) - {
                'DELTA_RANGE_OR_DIRECTION_INELIGIBLE', 'STRIKE_TOO_DISTANT',
                'OPTION_VOLUME_UNAVAILABLE_OR_LOW', 'OPEN_INTEREST_UNAVAILABLE_OR_LOW'}):
            raise ValueError('OBSERVATION_UNAVAILABLE')
        flags[name] = expected[side] in planned
    return flags


def evaluate(selection, inventory, side, policy, limits):
    """Run both native read plans against the same observed symbol inventory."""
    if selection['execution_authority'] is not False or limits.mode != 'PAPER':
        raise ValueError('SHADOW_ONLY')
    symbol = inventory.symbol
    scan = selection['scans'][symbol]
    identities = selection['symbols'][symbol]
    rows = {m.instrument.instrument_id: m for m in inventory.contracts}
    if len(rows) != len(inventory.contracts):
        raise ValueError('DUPLICATE_METADATA')
    plans = {}
    for name in ('fixed', 'rotating'):
        keys = identities[name].values()
        if any(k not in rows or rows[k].instrument != selection['instruments'][k] for k in keys):
            raise ValueError('UNMATCHED_METADATA')
        # Keep original source clocks, completeness, entitlement and every item unchanged.
        subset = inventory.model_copy(update={'contracts': tuple(rows[k] for k in keys)})
        plans[name] = plan_contract_reads(scan, subset, policy, limits, now=scan.evaluated_at)
    return compare_plans(plans['fixed'], plans['rotating'], scan, side, identities)


def quote_request(selection):
    """Describe one read. Never submit it or discard unbound protection subjects."""
    from app.options.read_gateway import CapturePlan, ReadSample

    ids = selection['instrument_ids']
    for symbol, pairs in selection['symbols'].items():
        for name in ('fixed', 'rotating'):
            pair = pairs[name]
            if set(pair) != {'CALL', 'PUT'} or not set(pair.values()) <= set(ids):
                raise ValueError('PAIR_BINDING')
            for right, key in pair.items():
                contract = selection['instruments'][key].contract
                if contract.underlying != symbol or contract.right != right:
                    raise ValueError('PAIR_BINDING')
    if (selection['execution_authority'] is not False or len(ids) > 8
            or ids != sorted(selection['instruments'])):
        raise ValueError('EXACT_SUBJECTS_REQUIRED')
    return CapturePlan(purpose='SCHEMA_MAPPING_EVIDENCE', symbols=('SPY', 'QQQ'),
                       instrument_ids=tuple(ids), calls=(ReadSample(
                           label='strike-shadow', tool='get_option_quotes',
                           arguments={'instrument_ids': list(ids)}),))


def assess_capture(selection, artifact, scans, policy, limits, *, deadline, policy_sha256):
    """Evaluate a retained batch with independently produced post-read scans of the same bars."""
    from app.mixed.contract_catalog import capture
    from app.mixed.observed_simulation import annotate
    from app.options.degen import DegenScan
    from app.options.read_mapping import instant, option_quotes_and_metadata
    from app.options.selection import OptionInventory

    if limits.mode != 'PAPER':
        raise ValueError('SHADOW_ONLY')
    request = quote_request(selection)
    result, _ = capture(artifact, 'get_option_quotes')
    if (result.plan != request or result.policy_sha256 != policy_sha256
            or result.scope_requested or result.failure is not None):
        raise ValueError('CAPTURE_BINDING')
    receipt, = result.observations
    received = instant(receipt['received_at'])
    if not (instant(result.started_at) <= instant(receipt['attempted_at']) <= received
            <= instant(result.collected_at) < instant(deadline)):
        raise ValueError('CAPTURE_CLOCKS')
    final = [DegenScan.model_validate(s.model_dump()) for s in scans]
    if (len(final) != 2 or {s.symbol for s in final} != {'SPY', 'QQQ'}
            or final[0].evaluated_at != final[1].evaluated_at):
        raise ValueError('SCAN_PAIR')
    for scan in final:
        before = selection['scans'][scan.symbol]
        # No retiming old scans or quotes. Only the evaluation instant may change.
        if (not before.evaluated_at <= result.started_at <= result.collected_at
                <= scan.evaluated_at < deadline
                or scan.completed_through is None
                or not 0 <= (scan.evaluated_at - scan.completed_through).total_seconds() < 300
                or scan.model_dump(exclude={'evaluated_at'}) != before.model_dump(exclude={'evaluated_at'})):
            raise ValueError('SCAN_OR_DEADLINE_CHANGED')
    _, metadata = option_quotes_and_metadata(
        result.schemas, request.calls[0], receipt['raw'], received_at=received,
        instruments=tuple(selection['instruments'].values()))
    findings = {}
    for scan in final:
        ids = {i for pair in selection['symbols'][scan.symbol].values() for i in pair.values()}
        rows = tuple(m for m in metadata if m.instrument.instrument_id in ids)
        inventory = annotate(OptionInventory(
            request_id=result.request_id, symbol=scan.symbol, expiration=rows[0].instrument.contract.expiration,
            contracts=rows, source=rows[0].source, source_at=min(m.source_at for m in rows),
            received_at=received, entitlement='UNKNOWN', complete=all(m.complete for m in rows)))
        sides = {o.right for o in scan.observations if o.status == 'CONFIRMED'}
        outcomes = {}
        for side in sorted(sides):
            # Missing evidence remains an observation in the denominator.
            try:
                outcomes[side] = evaluate(dict(selection, scans={scan.symbol: scan}),
                                          inventory, side, policy, limits)
            except ValueError as exc:
                if str(exc) not in ('OBSERVATION_UNAVAILABLE', 'PLAN_COVERAGE'):
                    raise
                outcomes[side] = {'unavailable': str(exc)}
        findings[scan.symbol] = outcomes
    return {'execution_authority': False, 'observations': findings}


def shadow_listing(morning, capture, *, start, deadline, policy_sha256):
    """Read or replay bounded pages for simulation_catalog.instruments, without enrollment.

    morning comes from contract_catalog.review. The callback retains the original
    artifacts and enforces the host deadline and read lease before each request.
    """
    from app.mixed.session_capture import SYMBOLS, checked_contract, listed_rows
    from app.options.read_mapping import instant

    zone = ZoneInfo('America/New_York')
    last = instant(start)
    target = last.astimezone(zone).date()
    if not last < instant(deadline) or deadline.astimezone(zone).date() != target:
        raise ValueError('LISTING_WINDOW')
    baseline, chains, pairs = {}, {}, {}
    for item in morning['contracts']:
        row = item['provider_record']
        symbol = row['chain_symbol']
        if symbol not in SYMBOLS or not row['id'] or not row['chain_id']:
            raise ValueError('MORNING_IDENTITY')
        strike = checked_contract(row, symbol, target, chains.setdefault(symbol, row['chain_id']))
        if row['id'] in baseline or strike != pairs.setdefault(symbol, strike):
            raise ValueError('MORNING_PAIR')
        baseline[row['id']] = row
    if len(baseline) != 4 or {(r['chain_symbol'], r['type']) for r in baseline.values()} != {
            (s, side) for s in SYMBOLS for side in ('call', 'put')}:
        raise ValueError('MORNING_PAIR')

    def check_page(result):
        nonlocal last
        receipt, = result.observations
        if (result.scope_requested or result.failure is not None or result.policy_sha256 != policy_sha256
                or not last <= result.started_at <= instant(receipt['attempted_at'])
                <= instant(receipt['received_at']) <= result.collected_at < deadline):
            raise ValueError('PAGE_BINDING')
        last = result.collected_at

    rows, terms, hashes = {}, set(), {}
    for symbol in SYMBOLS:
        records, hashes[symbol] = listed_rows(symbol, target, chains[symbol], capture,
                                             calls_only=False, review_page=check_page)
        for strike, row in records:
            key = symbol, strike, row['type']
            if not row['id'] or row['id'] in rows or key in terms:
                raise ValueError('AMBIGUOUS_LISTING')
            terms.add(key)
            rows[row['id']] = row
        if any(rows.get(k) != r for k, r in baseline.items() if r['chain_symbol'] == symbol):
            raise ValueError('BASELINE_CHANGED')
    return dict(contracts=[{'provider_record': row} for row in rows.values()],
                fixed_ids=sorted(baseline), listed_at=last, page_hashes=hashes, execution_authority=False)
