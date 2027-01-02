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
            for reason in ('STRIKE_LISTING_EMPTY_CALL', 'STRIKE_LISTING_EMPTY_PUT'):
                raw = '{"reason":"' + reason + '","line":42}'
                self.assertEqual(probe['failure'](raw, root),
                                 dict(step='spy-paired-strikes-2', reason=reason, line=42))
            (root/'history-plan.json').touch()
            for raw in ('sensitive data', '{"reason":"private", "line":"secret"}', '{"reason":[]}'):
                self.assertEqual(probe['failure'](raw, root), dict(step='history', reason='UNCLASSIFIED'))
            self.assertEqual(probe['failure']('{"line":55,"reason":"BAR_AGE"}', root),
                             dict(step='history', reason='BAR_AGE', line=55))

    def test_stdin_bundle_in_fresh_interpreter(self):
        import json
        import subprocess
        import sys
        import tempfile
        files = {name:'pass' for name in probe['FILES']}
        files['tests/test_strike_shadow.py'] = 'value = 123'
        bundle = json.dumps(files)
        with tempfile.TemporaryDirectory() as tmp:
            script = probe['bootstrap'](bundle).replace('/tmp/probe', tmp+'/probe')
            script += "\nsys.path.insert(0,str(root/'tests'))\nimport test_strike_shadow as t\nprint(t.value)"
            def check(data):
                return subprocess.run([sys.executable,'-IB','-c',script], input=data, text=True, capture_output=True)
            self.assertIn('SOURCE_TRANSPORT', check(bundle[:-1]).stderr)
            self.assertEqual(check(bundle).stdout, '123\n')

    def test_clock_review_read_only(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        with patch.object(Path, 'resolve', lambda path, strict: path), patch('subprocess.check_output', return_value=b'source'), patch('subprocess.run', return_value=SimpleNamespace(stdout=b'PAPER_CLOCK {"failed":73}')) as run:
            self.assertEqual(probe['clock_review']('a'*40), {'failed':73})
        cmd, = run.call_args.args
        self.assertIn('--network=none', cmd)
        self.assertIn('--read-only', cmd)
        self.assertEqual([v for v in cmd if v.startswith('type=bind')],
                         ['type=bind,src=/var/lib/trade-bot-connected/collector,dst=/collector,readonly'])

    def test_clock_candidate_uses_pinned_sources(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        base = Path(__file__).resolve().parents[1]
        def show(cmd, timeout):
            rev, path = cmd[2].split(':')
            self.assertEqual(rev, 'a'*40)
            return (base/path).read_bytes()
        with patch.object(Path, 'resolve', lambda path, strict: path), patch('subprocess.check_output', side_effect=show), patch('subprocess.run', return_value=SimpleNamespace(stdout=b'PAPER_CLOCK {"failed":73}')) as run:
            probe['clock_review']('a'*40, sequential=True)
        source = run.call_args.kwargs['input']
        compile(source, 'candidate', 'exec')
        self.assertTrue(source.startswith(b'SEQUENTIAL = True'))
        self.assertIn(b'def source_conflict(', source)
        self.assertIn('--network=none', run.call_args.args[0])
