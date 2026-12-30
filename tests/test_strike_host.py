"""Offline host guard checks. No installed modules, Docker or credentials."""
import runpy
import unittest
from datetime import datetime, timedelta
from pathlib import Path

probe = runpy.run_path(str(Path(__file__).resolve().parents[1]/'scripts/paper-strike-preflight.py'))


class Host(unittest.TestCase):
    def setUp(self):
        self.at = datetime.fromisoformat('2026-12-31T09:50:20-05:00')
        target = '2026-12-31'
        image = probe['IMAGE']
        receipt = dict(target_session=target, live_enabled=False)
        self.day = dict(run_id='daily-20261231', receipt=receipt, failures=0,
                        degen_review=dict(image_id=image, receipt=receipt))
        self.status = dict(paused=False, activation_pending=False, config=dict(image_id=image),
                           operation=dict(days={target:self.day}, updated_at=self.at.isoformat(),
                                          status='READY', live_enabled=False,
                                          schedule=dict(start_at='2026-12-31T10:00:00-05:00', target_session=target)))

    def test_window(self):
        self.assertEqual(probe['ready'](self.status, self.at), self.day)
        for seconds in (-21, 40):
            with self.assertRaises(ValueError):
                probe['ready'](self.status, self.at+timedelta(seconds=seconds))

    def test_hold_and_launch(self):
        for obj, key in [(self.status,'paused'), (self.status,'activation_pending'),
                         (self.day,'launch_attempted'), (self.day,'done'),
                         (self.status['operation'],'live_enabled')]:
            obj[key] = True
            with self.assertRaises(ValueError):
                probe['ready'](self.status, self.at)
            obj[key] = False

    def test_sandbox_scripts(self):
        for key in ('CHECK','ENTRY'):
            compile(probe[key], key, 'exec')

    def test_sanitized_progress(self):
        import tempfile
        with tempfile.TemporaryDirectory() as path:
            root = Path(path)
            (root/'spy-paired-strikes-2-plan.json').touch()
            (root/'history-plan.json').touch()
            for raw in ('sensitive data', '{"reason":"private", "line":"secret"}', '{"reason":[]}'):
                self.assertEqual(probe['failure'](raw, root), dict(step='history', reason='UNCLASSIFIED'))
            self.assertEqual(probe['failure']('{"line":55,"reason":"BAR_AGE"}', root),
                             dict(step='history', reason='BAR_AGE', line=55))
