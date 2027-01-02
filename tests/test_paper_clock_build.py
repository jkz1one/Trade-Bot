"""Exercise offline build admission without Docker, server files or network."""
from datetime import datetime, UTC
import json
from pathlib import Path
import runpy
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

build = runpy.run_path(str(Path(__file__).resolve().parents[1]/'scripts/paper-clock-build.py'))
NOW = datetime(2026,12,31,4,tzinfo=UTC)


class Build(unittest.TestCase):
    def setUp(self):
        self.status = dict(paused=False, activation_pending=False,
                           operation=dict(status='WAITING_NEXT_SESSION',live_enabled=False,
                                          schedule=dict(target_session='2026-12-31',
                                                        prepare_at='2026-12-31T09:00:00-05:00')))

    def test_guard(self):
        build['window'](self.status,NOW)
        for now in (NOW.replace(hour=13), NOW.replace(day=30,hour=18)):
            with self.assertRaises(ValueError):
                build['window'](self.status,now)
        for key in ('paused','activation_pending'):
            with self.assertRaises(ValueError):
                build['window'](self.status | {key:True},NOW)
        for key, value in [('live_enabled',True),('status','READY')]:
            with self.assertRaises(ValueError):
                build['window'](self.status | dict(operation=self.status['operation'] | {key:value}),NOW)

    def test_capacity(self):
        gb = 1024**3
        build['capacity'](6*gb,8*gb)
        for pair in ((6*gb-1,8*gb),(6*gb,8*gb-1)):
            with self.assertRaises(ValueError):
                build['capacity'](*pair)

    def test_isolated_image_and_failed_tests(self):
        with tempfile.TemporaryDirectory() as d:
            host = Mock()
            host.LABEL = 'offline'
            host.EVIDENCE = Path(d)
            host.artifact.build.return_value = 'sha256:'+'a'*64
            host.command.side_effect = lambda cmd: json.dumps(self.status) if cmd[0]=='python3' else ''
            f = build['build']
            clock = Mock(wraps=datetime)
            clock.side_effect = datetime
            clock.now.return_value = NOW
            stat = Path.stat
            with patch.dict(f.__globals__,VOLUME=Path(d),datetime=clock), patch.object(Path,'is_mount',return_value=True), \
                    patch.object(Path,'stat',lambda p,*a,**kw: SimpleNamespace(st_dev=-1) if p==Path('/') else stat(p,*a,**kw)), \
                    patch('shutil.disk_usage',return_value=SimpleNamespace(free=10*1024**3)), patch('subprocess.run') as run:
                run.return_value.returncode=1
                with self.assertRaisesRegex(ValueError,'IMAGE_TEST_FAILED'):
                    f(host,{})
                run.return_value.returncode=0
                result = {}
                f(host,result)
                self.assertEqual(result['status'],'IMAGE_BUILT_TESTED')
                args = run.call_args.args[0]
                self.assertIn('--network=none',args)
                self.assertIn('--read-only',args)
                self.assertNotIn('--mount',args)
                compile(args[-1],'image','exec')
                self.assertEqual(args[args.index('timeout')+1],host.artifact.build.return_value)
