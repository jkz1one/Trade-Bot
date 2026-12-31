"""Read-only attribution of the December 30 source-clock failures inside the pinned image."""
from collections import Counter
from contextlib import closing
from datetime import datetime
from functools import lru_cache
import json
import sqlite3


def difference(old, new):
    if new.source_at < old.source_at:
        return 'REGRESSION'
    if new.source_at != old.source_at:
        return None
    omit = {'received_at', 'receipt_sha256', 'provider_updated_at'}
    a, b = (q.model_dump(exclude=omit) for q in (old, new))
    if a == b:
        return None
    fields = set(a) | set(b)
    changed = {k for k in fields if a.get(k) != b.get(k)}
    if 'greeks' in changed and isinstance(a.get('greeks'), dict) and isinstance(b.get('greeks'), dict):
        changed.remove('greeks')
        changed.update('greeks.' + k for k in set(a['greeks']) | set(b['greeks'])
                       if a['greeks'].get(k) != b['greeks'].get(k))
    safe = {'bid','ask','bid_size','ask_size','complete','greeks','greeks.received_at',
            'greeks.delta','greeks.theta','greeks.implied_volatility','greeks.provenance','greeks.complete'}
    return 'SAME_CLOCK:' + '+'.join(sorted((changed & safe) | ({'OTHER'} if changed-safe else set())))


def ordered(rows, candidate):
    """Maintain separate last-accepted maps. A rejected packet advances no subject."""
    baseline, trial = {}, {}
    totals = Counter()
    last = None
    for seq, status, observations in rows:
        if last is not None and seq != last + 1:
            raise ValueError('SEQUENCE_GAP')
        last = seq
        if status not in ('FAILED', 'DELIVERED'):
            raise ValueError('ATTEMPT_STATUS')
        rejected = any(key in baseline and difference(baseline[key], value) is not None
                       for key, value in observations.items())
        if rejected != (status == 'FAILED'):
            raise ValueError('ORIGINAL_DECISION_MISMATCH')
        blocked = any(key in trial and candidate(trial[key], value)
                      for key, value in observations.items())
        if not rejected:
            baseline.update(observations)
        if not blocked:
            trial.update(observations)
        totals[('previously_failed' if rejected else 'delivered') +
               ('_blocked' if blocked else '_accepted')] += 1
    if not totals:
        raise ValueError('EMPTY_SEQUENCE')
    return dict(status='CLOCK_SEQUENCE_REVIEW' if totals['previously_failed_blocked'] or totals['delivered_blocked']
                else 'CLOCK_SEQUENCE_CLEAR', attempts=sum(totals.values()), counts=dict(totals),
                scope='SOURCE_CLOCK_ONLY', live_enabled=False, deployed=False)


def replay(db, candidate=None, *, sequential=False):
    from app.mixed.continuous_feed import available_quotes, PortfolioRuntimePacket
    from app.mixed.observed_simulation import annotate
    from app.options.engine import fingerprint
    from app.options.read_capture import CaptureResult
    from app.options.read_mapping import instant, equity_and_stock_quotes, option_quotes_and_metadata

    @lru_cache(maxsize=8)
    def previous(before):
        row = db.execute('SELECT sequence, packet_json,packet_hash FROM attempts WHERE sequence<? '
                         'AND packet_json IS NOT NULL ORDER BY sequence DESC LIMIT 1', (before,)).fetchone()
        if not row:
            raise ValueError('NO_PRIOR')
        return row[0], unpack(row)

    def unpack(row):
        packet = PortfolioRuntimePacket.model_validate_json(row[1])
        if fingerprint(packet) != row[2] or packet.sequence != row[0]:
            raise ValueError('PACKET_BINDING')
        frame = packet.frame
        return {identity(q): q for q in (*frame.quotes, *frame.held_quotes, *(s.quote for s in frame.stocks))}

    def identity(q):
        if hasattr(q.instrument, 'contract'):
            return 'OPTION', q.instrument.instrument_id
        return 'STOCK', q.instrument.symbol

    def prior(seq, key):
        for _ in range(16):
            seq, values = previous(seq)
            if key in values:
                return values[key]
        raise ValueError('PRIOR_LIMIT')

    def compare(seq, raw):
        captured = CaptureResult.model_validate_json(raw)
        matches = Counter()
        blocked = False
        values = {}
        for call, receipt in zip(captured.plan.calls, captured.observations):
            if call.tool not in ('get_equity_quotes', 'get_option_quotes'):
                continue
            options = call.tool == 'get_option_quotes'
            field = 'instrument_ids' if options else 'symbols'
            received = instant(receipt.get('received_at', captured.collected_at))
            for one, body in available_quotes(captured.schemas, call, receipt['raw'], issues=[]):
                old = prior(seq, ('OPTION' if options else 'STOCK', one.arguments[field][0]))
                try:
                    mapper = option_quotes_and_metadata if options else equity_and_stock_quotes
                    pair = mapper(captured.schemas, one, body, received_at=received, instruments=(old.instrument,))
                except (ValueError, TypeError, ArithmeticError):
                    continue  # Same per-subject rejection as the installed collector.
                current, = annotate(pair[0 if options else 1])
                if sequential:
                    key = identity(current)
                    if key in values:
                        raise ValueError('DUPLICATE_SUBJECT')
                    values[key] = current
                    continue
                if candidate is not None and candidate(old, current):
                    blocked = True
                reason = difference(old, current)
                if reason:
                    name = old.instrument.contract.underlying if options else old.instrument.symbol
                    if name not in ('SPY', 'QQQ'):
                        raise ValueError('UNIVERSE')
                    side = old.instrument.contract.right if options else 'STOCK'
                    matches[f'{name}.{side}.{reason}'] += 1
        return values if sequential else (matches, blocked)

    window = ('2026-12-30T15:00:00+00:00','2026-12-30T21:00:00+00:00')
    counts = dict(db.execute('SELECT status,count(*) FROM attempts WHERE started_at>=? AND started_at<? GROUP BY status', window))
    if counts != {'DELIVERED':2064, 'FAILED':73}:
        return dict(status='WINDOW_MISMATCH', total=sum(counts.values()))
    if sequential:
        def stream():
            sql = """SELECT a.sequence,a.status,a.packet_json,a.packet_hash,
                     CASE WHEN a.status='FAILED' THEN a.raw_json END,f.details_json
                     FROM attempts a LEFT JOIN attempt_failures f USING(sequence)
                     WHERE a.started_at>=? AND a.started_at<? ORDER BY a.sequence"""
            for seq, status, packet, digest, raw, details in db.execute(sql, window):
                if status == 'FAILED':
                    if packet is not None or json.loads(details)['stage'] != 'SOURCE_CLOCK_CHECK':
                        raise ValueError('FAILURE_BINDING')
                    values = compare(seq, raw)
                else:
                    values = unpack((seq, packet, digest))
                yield seq, status, values
        result = ordered(stream(), candidate)
        if result['attempts'] != sum(counts.values()):
            raise ValueError('INCOMPLETE_SEQUENCE')
        return result
    rows = db.execute("""SELECT a.sequence,a.started_at,f.details_json,a.raw_json FROM attempts a
        LEFT JOIN attempt_failures f USING(sequence) WHERE a.started_at>=? AND a.started_at<?
        AND a.status='FAILED' ORDER BY a.sequence""",window)
    comparison = Counter()
    events, subjects, times = Counter(), Counter(), []
    for seq, stamp, details, raw in rows:
        info = json.loads(details or '{}')
        if info.get('stage') != 'SOURCE_CLOCK_CHECK':
            events['other_stage'] += 1
            continue
        times.append(datetime.fromisoformat(stamp).strftime('%H:%M:%S'))
        try:
            found, blocked = compare(seq, raw)
        except (ValueError, TypeError, KeyError, ArithmeticError, AttributeError) as exc:
            events['unavailable_'+type(exc).__name__] += 1
            continue
        if candidate is not None and found:
            comparison['still_blocked' if blocked else 'cleared_clock_only'] += 1
        subjects.update(found)
        kinds = {k.split('.',2)[2] for k in found}
        events['no_match' if not found else 'receipt_only' if kinds == {'SAME_CLOCK:greeks.received_at'}
               else 'includes_regression' if 'REGRESSION' in kinds else 'other_change'] += 1
    if candidate is not None:
        return dict(status='CLOCK_COMPARISON', failed=73, original=dict(events),
                    unclassified=73-sum(comparison.values()), candidate=dict(comparison), deployed=False)
    return dict(status='CLOCK_REVIEW', failed=73, events=dict(events), subject_mismatches=dict(subjects),
                first_utc=times[:1], last_utc=times[-1:], live_enabled=False)


if __name__ == '__main__':
    try:
        with closing(sqlite3.connect('file:/collector/collector.db?mode=ro', uri=True, timeout=0)) as db:
            db.execute('PRAGMA query_only=ON')
            db.execute('PRAGMA trusted_schema=OFF')
            db.execute('BEGIN')
            result = replay(db, globals().get("source_conflict"), sequential=globals().get("SEQUENTIAL", False))
    except Exception as exc:
        result = dict(status='UNAVAILABLE', error=type(exc).__name__)
    print('PAPER_CLOCK', json.dumps(result))
