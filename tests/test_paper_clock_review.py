"""Exact native option models with synthetic clocks, no calls."""
import runpy
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
import unittest

from app.options.read_capture import CaptureResult
from app.options.read_mapping import option_quotes_and_metadata
from app.mixed.observed_simulation import annotate
import test_strike_shadow as fixtures

difference = runpy.run_path(str(Path(__file__).resolve().parents[1]/'scripts/paper-clock-review.py'))['difference']


class Clock(unittest.TestCase):
    def test_native_repeated_quote(self):
        fixture = fixtures.Shadow('test_wire_batch')
        fixture.setUp()
        fixture.capture_fixture()
        sample = CaptureResult.model_validate(fixture.artifact['result'])
        def mapped(delay):
            quotes, _ = option_quotes_and_metadata(
                sample.schemas, sample.plan.calls[0], sample.observations[0]['raw'],
                received_at=fixtures.now + timedelta(seconds=delay),
                instruments=tuple(fixture.selection['instruments'].values()))
            return annotate(quotes[0])
        a, b = mapped(1), mapped(11)
        self.assertIsNone(difference(a, a))
        self.assertEqual(difference(a, b), 'SAME_CLOCK:greeks.received_at')
        self.assertEqual(difference(a, b.model_copy(update={'bid':Decimal('.50')})),
                         'SAME_CLOCK:bid+greeks.received_at')
        self.assertEqual(difference(a, b.model_copy(update={'source_at':a.source_at-timedelta(seconds=1)})),
                         'REGRESSION')

    def test_clock_boundary(self):
        from app.mixed.quote_clock import source_conflict
        from app.options.governor import _fresh

        fixture = fixtures.Shadow('test_wire_batch')
        fixture.setUp()
        fixture.capture_fixture()
        sample = CaptureResult.model_validate(fixture.artifact['result'])
        def mapped(seconds):
            quotes, _ = option_quotes_and_metadata(
                sample.schemas, sample.plan.calls[0], sample.observations[0]['raw'],
                received_at=fixtures.now + timedelta(seconds=seconds),
                instruments=tuple(fixture.selection['instruments'].values()))
            return quotes[0]
        first, later = mapped(1), mapped(11)
        self.assertTrue(source_conflict(first, later))
        old, new = annotate((first, later))
        self.assertFalse(source_conflict(old, new))
        self.assertTrue(source_conflict(new, old))
        def changed(**values):
            return new.model_copy(update={'greeks':new.greeks.model_copy(update=values)})
        for values in (dict(delta=Decimal('.40')), dict(delta=Decimal('.40'), implied_volatility=Decimal('.32'))):
            quote = changed(**values)
            before = quote.model_dump_json()
            self.assertFalse(source_conflict(old, quote))
            self.assertEqual(quote.model_dump_json(), before)
            self.assertFalse(_fresh(quote.source_at, quote.received_at, quote.received_at, 10, 2))
        for values in (dict(delta=None), dict(theta=Decimal('-.03')), dict(provenance='ESTIMATED'),
                       dict(complete=False), dict(source_at=fixtures.now-timedelta(seconds=1)),
                       dict(received_at=old.received_at)):
            self.assertTrue(source_conflict(old, changed(**values)))
        for values in (dict(bid=Decimal('.5')), dict(ask_size=99), dict(ask=Decimal('2')),
                       dict(bid_size=99), dict(greeks=None), dict(complete=False),
                       dict(source_at=old.source_at-timedelta(seconds=1))):
            self.assertTrue(source_conflict(old, new.model_copy(update=values)))


class Sequence(unittest.TestCase):
    def setUp(self):
        from types import SimpleNamespace
        from app.mixed.quote_clock import source_conflict
        self.check = source_conflict
        self.ordered = runpy.run_path(str(Path(__file__).resolve().parents[1]/'scripts/paper-clock-review.py'))['ordered']
        self.q = lambda t, price: SimpleNamespace(source_at=t, model_dump=lambda exclude: {'bid':price})

    def test_blocked_packet_never_advances_peers(self):
        rows = [(1,'DELIVERED',{'A':self.q(1,1), 'B':self.q(1,1)}),
                (2,'FAILED',{'A':self.q(1,2), 'B':self.q(3,1)}),
                (3,'DELIVERED',{'B':self.q(2,1)})]
        self.assertEqual(self.ordered(rows,self.check)['counts'],
                         {'delivered_accepted':2,'previously_failed_blocked':1})
        # A candidate clearing A also advances B. The formerly valid B then regresses.
        permissive = lambda old,new: new.source_at < old.source_at
        result = self.ordered(rows,permissive)
        self.assertEqual(result['status'],'CLOCK_SEQUENCE_REVIEW')
        self.assertEqual(result['counts']['delivered_blocked'],1)

    def test_missing_subject_preserved_and_baseline_must_match(self):
        rows = [(9,'DELIVERED',{'A':self.q(1,1)}), (10,'DELIVERED',{}),
                (11,'FAILED',{'A':self.q(1,2)})]
        self.assertEqual(self.ordered(rows,lambda old,new: False)['status'],'CLOCK_SEQUENCE_CLEAR')
        with self.assertRaisesRegex(ValueError,'SEQUENCE_GAP'):
            self.ordered(rows[::2],self.check)
        with self.assertRaisesRegex(ValueError,'ORIGINAL_DECISION_MISMATCH'):
            self.ordered(rows[:2]+[(11,'DELIVERED',rows[-1][2])],self.check)
