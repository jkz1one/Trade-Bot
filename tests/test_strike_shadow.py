"""Offline selection tests on synthetic, normalized instruments. No order path."""
import unittest
from datetime import datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace as Row

from app.mixed.strike_shadow import comparison, compare_plans as compare, evaluate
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

    def test_native_planner_on_one_batch(self):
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
