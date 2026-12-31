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
