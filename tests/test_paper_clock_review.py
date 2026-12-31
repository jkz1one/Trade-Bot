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
