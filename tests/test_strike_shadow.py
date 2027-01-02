"""Offline selection tests on synthetic, normalized instruments. No order path."""
import json
import unittest
from pathlib import Path
from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace as Row

from app.mixed.strike_shadow import assess_capture, comparison, compare_plans as compare, evaluate, quote_request
from app.options.degen import DegenScan
from app.options.models import OptionInstrument
from app.options.selection import ContractMetadata, ContractSelectionPolicy, OptionInventory

now = datetime.fromisoformat('2026-12-29T15:55:16+00:00')


def pair(symbol, strike):
    return [Row(instrument_id=f'{symbol}-{strike}-{side}', provider='robinhood',
                metadata_complete=True, option_tradable=True,
                contract=Row(underlying=symbol, root=symbol, expiration=now.date(), adjusted=False,
                             multiplier=100, last_trading_at=now + timedelta(hours=5),
                             right=side, strike=Decimal(strike))) for side in ('CALL', 'PUT')]


class Shadow(unittest.TestCase):
    def setUp(self):
        self.listing = pair('SPY', 738) + pair('QQQ', 620) + pair('SPY', 736) + pair('QQQ', 622)
        self.fixed = [i.instrument_id for i in self.listing[:4]]
        self.scans = [Row(symbol=s, version='degen-completed-bars-v1', last_close=Decimal(price),
                          evaluated_at=now, completed_through=now.replace(second=0), issues=[],
                          observations=[Row(status='CONFIRMED', right='PUT')])
                      for s, price in [('SPY', '736.39'), ('QQQ', '621.9')]]

    def plan(self, protected=(), listed=now):
        return comparison(self.scans, self.listing, self.fixed,
                                    protected_ids=protected, listed_at=listed, now=now)

    def test_nearest_and_tie(self):
        self.scans[0].last_close = Decimal('737')
        self.listing.reverse()
        result = self.plan()
        self.assertFalse(result['execution_authority'])
        self.assertEqual(result['symbols']['SPY']['rotating']['PUT'], 'SPY-736-PUT')
        self.assertEqual(result['symbols']['QQQ']['rotating']['CALL'], 'QQQ-622-CALL')
        self.assertEqual(len(result['instrument_ids']), 8)

    def test_single_side_never_used(self):
        self.listing.pop()
        result = self.plan(['pending', 'held'])
        self.assertEqual(result['symbols']['QQQ']['rotating']['PUT'], 'QQQ-620-PUT')
        self.assertTrue({'pending', 'held'} <= set(result['instrument_ids']))

    def test_capacity_never_drops_held(self):
        with self.assertRaisesRegex(ValueError, 'OVER_CAPACITY'):
            self.plan(['held'])
        self.assertEqual(len(self.plan(self.fixed)['instrument_ids']), 8)

    def test_wrong_day_or_future(self):
        for when in [now - timedelta(days=1), now + timedelta(seconds=1)]:
            with self.assertRaisesRegex(ValueError, 'LISTING_TIME'):
                self.plan(listed=when)
        self.listing[0].contract.expiration += timedelta(days=1)
        with self.assertRaisesRegex(ValueError, 'IDENTITY'):
            self.plan()

    def test_stale_or_forming_bar(self):
        for offset in (-5, 5):
            for scan in self.scans:
                scan.completed_through = now.replace(second=0) + timedelta(minutes=offset)
            with self.assertRaisesRegex(ValueError, 'COMPLETED_BAR'):
                self.plan()

    def test_ambiguous_listing(self):
        extra = pair('SPY', 736)[0]
        extra.instrument_id = 'different'
        self.listing.append(extra)
        with self.assertRaisesRegex(ValueError, 'DUPLICATE_SIDE'):
            self.plan()

    def test_missing_baseline(self):
        self.listing.pop(0)
        with self.assertRaisesRegex(ValueError, 'BASELINE_PAIR'):
            self.plan()

    def test_same_scan_and_observed_coverage(self):
        ids = self.plan()['symbols']['SPY']
        fixed = Row(symbol='SPY', evaluated_at=now, issues=['NO_ELIGIBLE_METADATA'], instruments=[],
                    exclusions={'SPY-738-CALL': ['IDENTITY'], 'SPY-738-PUT': ['DELTA_RANGE_OR_DIRECTION_INELIGIBLE']})
        rotating = Row(symbol='SPY', evaluated_at=now, issues=[], instruments=[self.listing[5]],
                       exclusions={'SPY-736-CALL': ['IDENTITY']})
        self.assertEqual(compare(fixed, rotating, self.scans[0], 'PUT', ids),
                         {'fixed': False, 'rotating': True})
        with self.assertRaisesRegex(ValueError, 'UNPAIRED'):
            compare(fixed, rotating, self.scans[0], 'CALL', ids)
        fixed.exclusions['SPY-738-PUT'] = ['OBSERVED_DELTA_REQUIRED']
        with self.assertRaisesRegex(ValueError, 'UNAVAILABLE'):
            compare(fixed, rotating, self.scans[0], 'PUT', ids)
        fixed.exclusions.clear()
        with self.assertRaisesRegex(ValueError, 'COVERAGE'):
            compare(fixed, rotating, self.scans[0], 'PUT', ids)

    def native_setup(self):
        def native(i):
            c = i.contract
            return OptionInstrument(
                provider='robinhood', instrument_id=i.instrument_id, metadata_complete=True,
                option_tradable=True, simulation_terms='STANDARD_ETF_INTRADAY_V1',
                contract=dict(vars(c), underlying_kind='ETF', underlying_market='US_LISTED',
                              deliverable_kind='SHARES', deliverable_units=100, exercise_style='AMERICAN',
                              settlement='PHYSICAL', settlement_session='PM', expires_at=c.last_trading_at,
                              settles_at=now+timedelta(days=1), tick_below_three='.01', tick_at_or_above_three='.01'))
        self.listing = [native(i) for i in self.listing]
        self.scans = [DegenScan.model_validate(dict(vars(s), observations=[
            dict(family='ORB_CONTINUATION', status='CONFIRMED', reasons=[], right='PUT')]))
            for s in self.scans]
        limits = Row(mode='PAPER', provider='robinhood', max_receive_lag_seconds=2)
        policy = ContractSelectionPolicy(metadata_source='robinhood-mcp', max_inventory_contracts=8,
            max_quote_contracts=4, max_metadata_age_seconds=10, minimum_abs_delta='.25',
            maximum_abs_delta='.70', target_abs_delta='.45', maximum_strike_distance_fraction='.02',
            minimum_volume=10, minimum_open_interest=100)
        return limits, policy

    def test_native_planner_on_one_batch(self):
        limits, policy = self.native_setup()
        source = dict(source='robinhood-mcp', source_at=now, received_at=now, entitlement='UNKNOWN',
                      complete=True, simulation_basis='ROBINHOOD_OBSERVED_V1')
        subjects = [i for i in self.listing if i.contract.underlying == 'SPY']
        rows = tuple(ContractMetadata(instrument=i, greek_provenance='OBSERVED', volume=500,
                     open_interest=1000, delta=d, **source)
                     for i, d in zip(subjects, ['.21', '-.79', '.55', '-.45'], strict=True))
        inv = OptionInventory(request_id='fixture', symbol='SPY', expiration=now.date(), contracts=rows, **source)
        selection = self.plan()
        self.assertEqual(evaluate(selection, inv, 'PUT', policy, limits), dict(fixed=False, rotating=True))
        with self.assertRaisesRegex(ValueError, 'UNMATCHED_METADATA'):
            evaluate(selection, inv.model_copy(update={'contracts': rows[:2]}), 'PUT', policy, limits)
        with self.assertRaisesRegex(ValueError, 'PLAN_COVERAGE'):
            evaluate(selection, inv.model_copy(update={'source_at': now-timedelta(minutes=1)}),
                     'PUT', policy, limits)
        limits.mode = 'LIVE'
        with self.assertRaisesRegex(ValueError, 'SHADOW_ONLY'):
            evaluate(selection, inv, 'PUT', policy, limits)


    def capture_fixture(self):
        self.limits, self.policy = self.native_setup()
        self.selection = self.plan()
        self.request = quote_request(self.selection)
        sample = {
            "instrument_id": "contract-one",
            "bid_price": "1",
            "ask_price": "1.01",
            "bid_size": 4,
            "ask_size": 3,
            "break_even_price": "601.01",
            "adjusted_mark_price": "1.005",
            "mark_price": "1.005",
            "high_fill_rate_buy_price": "1.01",
            "low_fill_rate_buy_price": "1",
            "high_fill_rate_sell_price": "1.01",
            "low_fill_rate_sell_price": "1",
            "previous_close_price": "1",
            "previous_close_date": "2026-12-28",
            "implied_volatility": ".3",
            "delta": ".5",
            "gamma": ".1",
            "rho": ".1",
            "theta": "-.04",
            "vega": ".1",
            "open_interest": 1000,
            "volume": 200,
            "chance_of_profit_long": None,
            "chance_of_profit_short": None,
            "updated_at": now.isoformat(),
        }
        rows = []
        for key in self.request.instrument_ids:
            delta = '.42' if key.endswith('CALL') else '-.79' if key == 'SPY-738-PUT' else '-.45'
            rows.append({'quote': dict(sample, instrument_id=key, delta=delta)})
        self.rows = rows
        schemas = json.loads((Path(__file__).parent / 'fixtures/robinhood_read_schemas.json').read_text())
        self.end = now + timedelta(seconds=2)
        self.final = [s.model_copy(update={'evaluated_at': self.end}) for s in self.scans]
        self.receipt = dict(label='strike-shadow', tool='get_option_quotes', completed=True,
                            attempted_at=now.isoformat(), received_at=(now+timedelta(seconds=1)).isoformat(),
                            raw={'isError': False, 'structuredContent': {'data': {'results': rows}, 'guide': ''}})
        self.artifact = dict(operation='capture', execution_authority=False, status='COMPLETE', result=dict(
            request_id='a'*32, policy_sha256='b'*64, operation='CAPTURE', started_at=now.isoformat(),
            collected_at=self.end.isoformat(), elapsed_seconds=2.0, status='COMPLETE',
            schemas=schemas, plan=self.request.model_dump(mode='json'), observations=[self.receipt]))

    def assess(self):
        return assess_capture(self.selection, self.artifact, self.final, self.policy, self.limits,
                              deadline=now+timedelta(seconds=3), policy_sha256='b'*64)

    def test_wire_batch(self):
        self.capture_fixture()
        self.rows.reverse()
        before = json.dumps(self.artifact)
        result = self.assess()
        self.assertFalse(result['execution_authority'])
        self.assertEqual(result['observations']['SPY']['PUT'], {'fixed': False, 'rotating': True})
        self.assertEqual(result['observations']['QQQ']['PUT'], {'fixed': True, 'rotating': True})
        self.assertEqual(before, json.dumps(self.artifact))

    def test_missing_delta_retained(self):
        self.capture_fixture()
        for row in self.rows:
            if row['quote']['instrument_id'] == 'SPY-738-PUT':
                row['quote']['delta'] = None
        self.assertEqual(self.assess()['observations']['SPY']['PUT'],
                         {'unavailable': 'OBSERVATION_UNAVAILABLE'})

    def test_deadline_and_original_scan(self):
        self.capture_fixture()
        self.final = self.scans
        with self.assertRaisesRegex(ValueError, 'SCAN_OR_DEADLINE_CHANGED'):
            self.assess()
        self.artifact['result']['collected_at'] = (now+timedelta(seconds=3)).isoformat()
        with self.assertRaisesRegex(ValueError, 'CAPTURE_CLOCKS'):
            self.assess()

    def test_different_bar_or_policy(self):
        self.capture_fixture()
        self.final[0] = self.final[0].model_copy(update={'last_close': Decimal('731')})
        with self.assertRaisesRegex(ValueError, 'SCAN_OR_DEADLINE_CHANGED'):
            self.assess()
        self.artifact['result']['policy_sha256'] = 'c'*64
        with self.assertRaisesRegex(ValueError, 'CAPTURE_BINDING'):
            self.assess()

    def test_wrong_subject_and_ambiguous_protection(self):
        self.capture_fixture()
        self.artifact['result']['plan']['calls'][0]['label'] = 'different'
        self.receipt['label'] = 'different'
        with self.assertRaisesRegex(ValueError, 'CAPTURE_BINDING'):
            self.assess()
        self.selection['instrument_ids'].append('unbound')
        with self.assertRaisesRegex(ValueError, 'EXACT_SUBJECTS_REQUIRED'):
            quote_request(self.selection)

    def test_future_source(self):
        self.capture_fixture()
        self.rows[0]['quote']['updated_at'] = self.end.isoformat()
        with self.assertRaisesRegex(ValueError, 'Source quote cannot follow receipt'):
            self.assess()


class Listings(unittest.TestCase):
    def setUp(self):
        self.schemas = json.loads((Path(__file__).parent / 'fixtures/robinhood_read_schemas.json').read_text())
        self.pages, self.requests, self.morning = {}, [], {'contracts': []}
        self.arguments = []
        for symbol, fixed, near in [('SPY', 738, 736), ('QQQ', 620, 622)]:
            for side in ('call', 'put'):
                rows = []
                for strike in (fixed, near):
                    row = dict(chain_id=symbol+'-chain', chain_symbol=symbol, id=f'{symbol}-{strike}-{side}',
                               underlying_type='equity', expiration_date=now.date().isoformat(),
                               sellout_datetime='2026-12-29T20:30:00Z', strike_price=str(strike),
                               type=side, state='active', tradability='tradable', trade_value_multiplier='100',
                               min_ticks=dict(above_tick='.01', below_tick='.01', cutoff_price='0'))
                    rows.append(row)
                self.morning['contracts'].append({'provider_record': rows[0].copy()})
                self.pages[symbol, side] = {'instruments': rows}

    def split(self, symbol, side):
        page = self.pages[symbol, side]
        page['next'] = 'opaque+token='
        self.pages[symbol, side, page['next']] = {'instruments': [page['instruments'].pop()]}

    def capture(self, name, plan):
        self.requests.append(name)
        call, = plan['calls']
        args = call['arguments']
        self.arguments.append(args.copy())
        symbol = args['chain_id'][:3]
        key = (symbol, args.get('type'))
        if 'cursor' in args:
            key += (args['cursor'],)
        data = self.pages[key] if 'type' in args else {'instruments': []}
        tick = now + timedelta(seconds=len(self.requests))
        receipt = dict(label=call['label'], tool=call['tool'], completed=True,
                       attempted_at=tick.isoformat(), received_at=tick.isoformat(),
                       raw={'isError': False, 'structuredContent': {'data': data, 'guide': ''}})
        return dict(operation='capture', execution_authority=False, status='COMPLETE', result=dict(
            request_id='a'*32, policy_sha256='b'*64, operation='CAPTURE', started_at=tick.isoformat(),
            collected_at=tick.isoformat(), elapsed_seconds=0., status='COMPLETE',
            schemas=self.schemas, plan=plan, observations=[receipt]))

    def listing(self, seconds=10):
        from app.mixed.strike_shadow import shadow_listing
        return shadow_listing(self.morning, self.capture, start=now, deadline=now+timedelta(seconds=seconds),
                              policy_sha256='b'*64)

    def test_split_pairs(self):
        listing = self.listing()
        self.assertEqual(len(listing['contracts']), 8)
        self.assertEqual(len(listing['fixed_ids']), 4)
        self.assertFalse(listing['execution_authority'])
        self.assertEqual(listing['listed_at'], now+timedelta(seconds=4))
        self.assertEqual([len(x) for x in listing['page_hashes'].values()], [2, 2])
        self.assertEqual(self.arguments, [
            dict(chain_id=symbol+'-chain', expiration_dates=now.date().isoformat(),
                 state='active', tradability='tradable', type=side)
            for symbol in ('SPY', 'QQQ') for side in ('call', 'put')])

    def test_morning_probe_unchanged(self):
        from app.mixed.session_capture import listed_strike
        strike, hashes = listed_strike('SPY', now.date(), 'SPY-chain', Decimal(737), self.capture)
        self.assertEqual((strike, len(hashes), self.requests), (736, 1, ['spy-strikes-1']))
        self.assertEqual(self.arguments[0]['type'], 'call')

    def test_query_scoped_cursor(self):
        for symbol in ('SPY', 'QQQ'):
            for side in ('call', 'put'):
                self.split(symbol, side)
        listing = self.listing()
        self.assertEqual([len(x) for x in listing['page_hashes'].values()], [4, 4])
        for first, second in zip(self.arguments[::2], self.arguments[1::2], strict=True):
            self.assertNotIn('cursor', first)
            self.assertEqual(second, dict(first, cursor='opaque+token='))

    def test_cursor_loop(self):
        self.split('SPY', 'call')
        self.pages['SPY', 'call', 'opaque+token=']['next'] = 'opaque+token='
        with self.assertRaisesRegex(ValueError, 'CURSOR_REPEATED'):
            self.listing()
        self.assertEqual(len(self.requests), 2)

    def test_shared_page_limit(self):
        self.split('SPY', 'call')
        self.split('SPY', 'put')
        self.pages['SPY', 'put', 'opaque+token=']['next'] = 'fifth'
        with self.assertRaisesRegex(ValueError, 'PAGE_LIMIT'):
            self.listing()
        self.assertEqual(len(self.requests), 4)

    def test_no_room_for_puts(self):
        self.split('SPY', 'call')
        second = self.pages['SPY', 'call', 'opaque+token=']
        second['next'] = 'third'
        row = dict(second['instruments'][0], id='third-call', strike_price='737')
        self.pages['SPY', 'call', 'third'] = {'instruments': [row], 'next': 'fourth'}
        with self.assertRaisesRegex(ValueError, 'PAGE_LIMIT'):
            self.listing()
        self.assertEqual(len(self.requests), 3)

    def test_wrong_side_or_reused_id(self):
        row = self.pages['SPY', 'put']['instruments'][0]
        row['type'] = 'call'
        with self.assertRaisesRegex(ValueError, 'LISTING_INVALID'):
            self.listing()
        row.update(type='put', id=self.pages['SPY', 'call']['instruments'][0]['id'])
        with self.assertRaisesRegex(ValueError, 'LISTING_INVALID'):
            self.listing()

    def test_page_row_limit(self):
        page = self.pages['SPY', 'call']
        page['instruments'] = [dict(page['instruments'][0], id=str(i), strike_price=str(i+1))
                               for i in range(257)]
        with self.assertRaisesRegex(ValueError, 'LISTING_INVALID'):
            self.listing()
        self.assertEqual(len(self.requests), 1)

    def test_duplicate_terms(self):
        rows = self.pages['SPY', 'put']['instruments']
        rows.append(dict(rows[1], id='another'))
        with self.assertRaisesRegex(ValueError, 'AMBIGUOUS'):
            self.listing()

    def test_changed_baseline(self):
        self.pages['SPY', 'put']['instruments'][0]['id'] = 'replacement'
        with self.assertRaisesRegex(ValueError, 'BASELINE_CHANGED'):
            self.listing()

    def test_deadline(self):
        with self.assertRaisesRegex(ValueError, 'PAGE_BINDING'):
            self.listing(1)
        self.assertEqual(len(self.requests), 1)


class Probe(unittest.TestCase):
    def setUp(self):
        from unittest.mock import patch
        from app.mixed import strike_probe as p
        self.p = p
        start = now.replace(second=0)
        times = patch.multiple(p, START=start, OPEN=start-timedelta(minutes=20), STOP=start+timedelta(minutes=4))
        times.start()
        self.addCleanup(times.stop)
        self.pages = Listings('test_split_pairs')
        self.pages.setUp()
        self.native = Shadow('test_wire_batch')
        self.native.setUp()
        self.native.capture_fixture()
        for page in self.pages.pages.values():
            for row in page['instruments']:
                row['id'] = row['id'][:-len(row['type'])] + row['type'].upper()
        for item in self.pages.morning['contracts']:
            row = item['provider_record']
            row['id'] = row['id'].rsplit('-', 1)[0] + '-' + row['type'].upper()
        self.feed = Row(candidates=self.native.listing[:4], calls_per_minute=24, carry_intents=())
        self.settings = dict(limits=dict(mode='PAPER', max_receive_lag_seconds=2),
                             setup=dict(max_bar_age_seconds=120), selection=self.native.policy.model_dump())
        self.t = now
        self.calls = []
        self.missing = False

    def read(self, name, plan):
        import copy
        self.calls.append(name)
        self.t += timedelta(seconds=1)
        if name not in ('history', 'quotes'):
            return self.pages.capture(name, plan)
        artifact = copy.deepcopy(self.native.artifact)
        result = artifact['result']
        stamp = self.t.isoformat()
        result.update(plan=plan, started_at=stamp, collected_at=stamp)
        receipt, = result['observations']
        call, = plan['calls']
        receipt.update(label=call['label'], tool=call['tool'], attempted_at=stamp, received_at=stamp)
        data = receipt['raw']['structuredContent']['data']
        if name == 'history':
            data['results'] = [dict(symbol=s, interval='5minute', bounds='regular', bars=[
                dict(begins_at=(self.p.OPEN+timedelta(minutes=i*5)).isoformat(), session='reg',
                     volume=100, open_price=v, high_price=v, low_price=v, close_price=v)
                for i in range(int(self.missing),4)]) for s,v in [('SPY','736'), ('QQQ','622')]]
        else:
            for row in data['results']:
                row['quote']['updated_at'] = stamp
        return artifact

    def observe(self):
        return self.p.coverage(self.pages.morning, self.feed, self.settings, lambda _: self.native.listing,
                               self.read, lambda: self.t, 'b'*64)

    def test_end_to_end(self):
        result = self.observe()
        self.assertEqual(result['subjects'], 8)
        self.assertEqual(result['symbols']['SPY']['fixed']['PUT'], 'HIGH')
        self.assertEqual(result['symbols']['SPY']['rotating']['PUT'], 'IN_BAND')
        self.assertEqual(self.calls[-2:], ['history','quotes'])
        self.assertEqual(len(self.calls), 6)

    def test_full_read_budget(self):
        for symbol in ('SPY','QQQ'):
            for side in ('call','put'):
                self.pages.split(symbol, side)
        self.feed.calls_per_minute = 10
        self.assertEqual(self.observe()['subjects'], 8)
        self.assertEqual(self.calls, [f'{s}-paired-strikes-{p}' for s in ('spy','qqq')
                                      for p in range(1,5)] + ['history','quotes'])

    def test_missing_bar(self):
        self.missing = True
        with self.assertRaisesRegex(ValueError, 'BAR_COVERAGE'):
            self.observe()
        self.assertNotIn('quotes', self.calls)

    def test_empty_first_side_stops(self):
        self.pages.pages['SPY', 'call'] = {'instruments': []}
        with self.assertRaisesRegex(ValueError, 'STRIKE_LISTING_EMPTY_CALL'):
            self.observe()
        self.assertEqual(self.calls, ['spy-paired-strikes-1'])

    def test_empty_put_with_cursor_stops(self):
        self.pages.pages['SPY', 'put'] = {'instruments': None, 'next': 'opaque+token='}
        with self.assertRaisesRegex(ValueError, 'STRIKE_LISTING_EMPTY_PUT'):
            self.observe()
        self.assertEqual(self.calls, ['spy-paired-strikes-1', 'spy-paired-strikes-2'])

    def test_no_reads(self):
        self.feed.calls_per_minute = 9
        with self.assertRaisesRegex(ValueError, 'BUDGET'):
            self.observe()
        self.t = self.p.STOP
        with self.assertRaisesRegex(ValueError, 'WINDOW'):
            self.observe()
        self.assertFalse(self.calls)
