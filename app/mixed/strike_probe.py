"""One pre-start coverage observation, without a setup, enrollment or execution path."""
from contextlib import redirect_stdout
from datetime import UTC, datetime, timedelta
import io
import json
from pathlib import Path

from app.mixed.contract_catalog import capture, digest, review
from app.mixed.session_capture import SYMBOLS, plan
from app.mixed.strike_shadow import _select, quote_request, shadow_listing
from app.options.read_capture import CapturePolicy, policy_digest
from app.options.read_mapping import equity_history, instant, option_quotes_and_metadata
from app.options.selection import ContractSelectionPolicy

OPEN = datetime(2026, 12, 31, 14, 30, tzinfo=UTC)
START = OPEN + timedelta(minutes=20)
STOP = START + timedelta(minutes=4)


def coverage(morning, feed, settings, normalize, read, clock, pin):
    """All provider calls flow through the same bounded read callback."""
    start = instant(clock())
    if not START <= start < STOP or settings['limits']['mode'] != 'PAPER':
        raise ValueError('WINDOW_OR_MODE')
    if feed.calls_per_minute < 10 or feed.carry_intents or len(feed.candidates) != 4:
        raise ValueError('BUDGET_OR_CATALOG')
    policy = ContractSelectionPolicy.model_validate(settings['selection'])
    fixed = {i.instrument_id: i for i in feed.candidates}
    if set(fixed) != {r['provider_record']['id'] for r in morning['contracts']}:
        raise ValueError('MORNING_BINDING')
    listing = shadow_listing(morning, read, start=start, deadline=STOP, policy_sha256=pin)
    items = normalize(listing)
    if {i.instrument_id: i for i in items if i.instrument_id in fixed} != fixed:
        raise ValueError('TERMS_CHANGED')

    def batch(name, request, earliest):
        artifact = read(name, request)
        call, = request['calls']
        result, _ = capture(artifact, call['tool'])
        receipt, = result.observations
        received = instant(receipt['received_at'])
        if (result.plan.model_dump(mode='json') != request or result.policy_sha256 != pin
                or result.failure or result.scope_requested
                or not earliest <= result.started_at <= instant(receipt['attempted_at'])
                <= received <= result.collected_at <= clock() < STOP):
            raise ValueError('BATCH_BINDING')
        return (result.schemas, result.plan.calls[0], receipt['raw']), received, digest(artifact)

    history = plan([dict(label='history', tool='get_equity_historicals', arguments=dict(
        symbols=list(SYMBOLS), start_time=OPEN.isoformat(), end_time=START.isoformat(),
        interval='5minute', bounds='regular', adjustment_type='split'))])
    args, received, history_hash = batch('history', history, listing['listed_at'])
    histories = equity_history(*args, received_at=received)
    if any(not h.complete or h.source_at != START or len(h.bars) != 4 for h in histories):
        raise ValueError('BAR_COVERAGE')
    closes = {h.symbol: h.bars[-1].close for h in histories}
    expiry = min(STOP, START + timedelta(seconds=settings['setup']['max_bar_age_seconds']))
    now = clock()
    if not received <= now < expiry:
        raise ValueError('BAR_AGE')
    selection = _select(closes, items, listing['fixed_ids'], (), listing['listed_at'], now)
    request = quote_request(selection).model_dump(mode='json')
    args, received, quote_hash = batch('quotes', request, now)
    _, metadata = option_quotes_and_metadata(*args, received_at=received,
                                             instruments=tuple(selection['instruments'].values()))
    checked = clock()
    if not received <= checked < expiry:
        raise ValueError('BAR_AGE')
    observations = {}
    for m in metadata:
        if (not m.complete or not 0 <= (checked-m.source_at).total_seconds() < policy.max_metadata_age_seconds
                or (received-m.source_at).total_seconds() > settings['limits']['max_receive_lag_seconds']):
            raise ValueError('BOOK_OR_CLOCK')
        d = m.delta
        observations[m.instrument.instrument_id] = (
            'MISSING' if d is None else 'WRONG_SIGN' if (
                d <= 0 if m.instrument.contract.right == 'CALL' else d >= 0)
            else 'HIGH' if abs(d) > policy.maximum_abs_delta else 'LOW' if abs(d) < policy.minimum_abs_delta
            else 'IN_BAND')
    symbols = {}
    for symbol, arms in selection['symbols'].items():
        symbols[symbol] = {arm: dict(strike=str(selection['instruments'][ids['CALL']].contract.strike),
                                   **{side: observations[key] for side, key in ids.items()})
                           for arm, ids in arms.items()}
    return dict(status='COVERAGE_ONLY', execution_authority=False, live_enabled=False,
                symbols=symbols, checked=checked.isoformat(), page_hashes=listing['page_hashes'],
                history_hash=history_hash, quote_hash=quote_hash, subjects=len(metadata))


def run(expected):
    from app.options.engine import fingerprint
    from app.mixed.continuous_feed import FeedPolicy
    from app.mixed.simulation_catalog import instruments
    from app.options.operator_inbox import read, save
    from app.options.read_cli import main
    from app.options.schema_artifact import load_reviewed_schemas
    from app.robinhood.schedule import XNYSCalendar

    def load(path):
        return json.loads(read(Path(path), 8 * 1024 * 1024))

    cal = XNYSCalendar().calendar
    if cal.session_open('2026-12-31').to_pydatetime() != OPEN:
        raise ValueError('SESSION')
    feed = FeedPolicy.model_validate(load('/policy.json'))
    if fingerprint(feed) != expected:
        raise ValueError('POLICY_BINDING')
    settings = load('/runtime.json')
    morning = review(load('/morning/contracts.json'), [load(f'/morning/quotes-{n}.json') for n in range(1,4)],
                     retain_future_quotes=True)
    report = load('/morning/report.json')
    if (report['capture_hashes'] != morning['capture_hashes'] or report['target_session'] != '2026-12-31'
            or report['live_enabled'] is not False or instant(morning['captured_at']) >= START-timedelta(minutes=1)):
        raise ValueError('CATALOG_RECEIPT')
    schemas = load_reviewed_schemas('/auth/discovery.json')
    policy = CapturePolicy(oauth_file='/auth/robinhood-oauth.json', timeout_seconds=30.0)
    out = Path('/out')
    calls = 0
    def clock():
        return datetime.now(UTC)

    def collect(name, request):
        nonlocal calls
        calls += 1
        if (calls > 10 or len(request['calls']) != 1 or not START <= clock() < STOP-timedelta(seconds=32)
                or request['calls'][0]['tool'] not in {
                    'get_option_instruments', 'get_equity_historicals', 'get_option_quotes'}):
            raise ValueError('READ_BOUND')
        src, dst = out/(name+'-plan.json'), out/(name+'.json')
        save(src, request)
        with redirect_stdout(io.StringIO()):
            code = main(['capture', '--oauth-file', policy.oauth_file, '--schemas', '/auth/discovery.json',
                         '--schema-sha256', schemas.sha256, '--plan', str(src), '--output', str(dst)])
        if code:
            raise ValueError('READ_FAILED')
        return load(dst)

    result = coverage(morning, feed, settings, lambda listing: instruments(feed, listing, OPEN.date(), cal),
                      collect, clock, policy_digest(policy))
    result['calls'] = calls
    save(out/'summary.json', result)
    print(json.dumps({k: result[k] for k in ('status','calls','subjects','symbols','live_enabled')}))
