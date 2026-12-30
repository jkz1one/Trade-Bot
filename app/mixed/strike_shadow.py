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
    if not isinstance(now, datetime) or now.utcoffset() is None or listed_at.utcoffset() is None:
        raise ValueError('OFFSET_REQUIRED')
    session = now.astimezone(ZoneInfo('America/New_York')).date()
    if listed_at > now or listed_at.astimezone(ZoneInfo('America/New_York')).date() != session:
        raise ValueError('LISTING_TIME')
    if len(scans) != 2 or {s.symbol for s in scans} != {'SPY', 'QQQ'}:
        raise ValueError('UNIVERSE')
    if not 4 <= len(listing) <= 4096 or len(fixed_ids) != 4 or len(set(fixed_ids)) != 4:
        raise ValueError('LISTING_SIZE')
    if (isinstance(protected_ids, str) or len(protected_ids) > 8
            or any(not isinstance(i, str) or not i for i in protected_ids)):
        raise ValueError('PROTECTED_SUBJECTS')
    if scans[0].completed_through != scans[1].completed_through:
        raise ValueError('BAR_MISMATCH')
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
    for scan in scans:
        if (scan.version != 'degen-completed-bars-v1' or scan.issues or scan.evaluated_at != now
                or scan.completed_through is None or scan.completed_through.utcoffset() is None
                or not 0 <= (now - scan.completed_through).total_seconds() < 300
                or scan.completed_through.timestamp() % 300 or scan.last_close is None
                or not scan.last_close.is_finite() or scan.last_close <= 0):
            raise ValueError('COMPLETED_BAR_REQUIRED')
        paired = {k: v for k, v in pairs[scan.symbol].items() if len(v) == 2}
        baseline = [k for k, v in paired.items() if set(v.values()) <= set(fixed_ids)]
        if len(baseline) != 1:
            raise ValueError('BASELINE_PAIR_REQUIRED')
        with localcontext(prec=192):
            nearest = min(paired, key=lambda k: (abs(k - scan.last_close), k))
        subjects.update(paired[nearest].values())
        symbols[scan.symbol] = dict(fixed=paired[baseline[0]], rotating=paired[nearest])
    if len(subjects) > 8:
        raise ValueError('COMPARISON_OVER_CAPACITY')
    return dict(symbols=symbols, instrument_ids=sorted(subjects), execution_authority=False,
                instruments={i.instrument_id: i for i in listing if i.instrument_id in subjects},
                scans={s.symbol: s for s in scans})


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
