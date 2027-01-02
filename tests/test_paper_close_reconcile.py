"""Stopped-only capacity regression and guarded controller reconciliation."""
import ast
import hashlib
import importlib.util
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
import fcntl

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / 'scripts' / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


reporter = load('paper-session-report')
recovery = load('paper-close-reconcile')
audit = load('paper-contract-check')


class StoppedReadTests(unittest.TestCase):
    def test_large_collector_no_copy_and_readonly(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            owner = root / 'owner/options.db'
            collector = root / 'collector/collector.db'
            owner.parent.mkdir()
            collector.parent.mkdir()
            lease = owner.with_name(owner.name + '.runtime.lock')
            lease.touch(mode=0o600)
            with sqlite3.connect(owner) as db:
                db.executescript("""
                CREATE TABLE execution_option_runtime_slots(slot,status,reason,started_at,completed_at);
                CREATE TABLE execution_option_opportunities(cycle_key,started_at,status,result_json);
                CREATE TABLE execution_events(kind,occurred_at);
                CREATE TABLE execution_option_runtime(id,status,reason,feed_sequence);
                INSERT INTO execution_option_runtime VALUES(1,'STOPPED','OPTION_RUNTIME_STOPPED',100);
                CREATE TABLE execution_control(id,halted,halt_reason);
                INSERT INTO execution_control VALUES(1,1,'OPTION_RUNTIME_STOPPED');
                CREATE TABLE execution_fills(id);
                INSERT INTO execution_option_runtime_slots VALUES(1,'COMPLETE',NULL,'2026-12-31T15:05:00+00:00','2026-12-31T15:05:00+00:00');
                INSERT INTO execution_option_opportunities VALUES('one','2026-12-31T15:05:00+00:00','COMPLETE','{"status":"HOLD","reason":"NO_ADMITTED_CONTRACT"}');
                """)
            with sqlite3.connect(collector) as db:
                db.executescript("""
                CREATE TABLE attempts(sequence,started_at,status,packet_json);
                INSERT INTO attempts VALUES(1,'2026-12-31T15:05:01+00:00','DELIVERED','{}');
                """)
            start, end = '2026-12-31T15:00:00+00:00', '2026-12-31T21:00:00+00:00'
            small = reporter.report(root, start, end)
            with sqlite3.connect(collector) as db:
                db.executescript('PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF; CREATE TABLE ballast(payload);')
                for _ in range(11):
                    db.execute('INSERT INTO ballast VALUES(zeroblob(52428800))')
            self.assertGreater(collector.stat().st_size, reporter.MAX_REPORT_SOURCE_BYTES)
            def digest(path):
                with path.open('rb') as fp:
                    return hashlib.file_digest(fp, 'sha256').hexdigest()
            before = (digest(owner), digest(collector))
            with self.assertRaisesRegex(ValueError, 'REPORT_SOURCE_COPY_CAPACITY'):
                reporter.report(root, start, end)
            with patch.object(reporter, 'connection', side_effect=AssertionError('unexpected copy')):
                result = reporter.stopped_report(root, start, end)
                self.assertEqual(result, small)
                with lease.open('rb') as fd:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    with self.assertRaisesRegex(ValueError, 'STOPPED_REPORT_OWNER_ACTIVE'):
                        reporter.stopped_report(root, start, end)
                    with closing(reporter.stopped_connection(collector, owner, fd.fileno())) as native:
                        with self.assertRaises(sqlite3.OperationalError):
                            native.execute('DELETE FROM attempts')
            self.assertEqual(before, (digest(owner), digest(collector)))
            self.assertEqual(result['decision_count'], 1)
            self.assertEqual(result['collection'][0]['attempts'], 1)

    def test_running_worker_not_read(self):
        with patch.object(reporter, 'inspect_session', return_value={'id': 'a', 'image': 'b',
                          'state': {'Status': 'running'}}), patch.object(reporter, 'host_live_report') as read:
            with self.assertRaisesRegex(ValueError, 'STOPPED_REPORT_REQUIRED'):
                reporter.session_report('daily-20261231', stopped_only=True)
            read.assert_not_called()


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        # Exercise the installed controller's actual transition, not a replica.
        tree = ast.parse((ROOT / 'scripts/paper-daily.py').read_text())
        definitions = [n for n in tree.body if isinstance(n, ast.FunctionDef)
                       and n.name in {'tick', 'status', 'parsed'}]
        namespace = {'datetime': datetime, 'STOPPABLE': {'running','paused','restarting'}}
        exec(compile(ast.Module(body=definitions, type_ignores=[]), 'daily-transition', 'exec'), namespace)
        self.daily = SimpleNamespace(HOME=self.home, activation_pending=lambda _: False,
            tick=namespace['tick'], stamp=lambda: datetime.now(timezone.utc),
            save=Mock(), publish_status=Mock())
        self.item = dict(Id='a'*64, Image=audit.IMAGE, State=dict(Status='exited',
            ExitCode=0, OOMKilled=False, StartedAt='2026-12-31T15:00:00+00:00',
            FinishedAt='2026-12-31T20:58:00+00:00'))
        self.backend = SimpleNamespace(config={'helper_release':recovery.HELPER,
            'release':recovery.RUNTIME,'image_id':audit.IMAGE}, verify_helper=Mock(),
            active=Mock(return_value=[]), container=Mock(return_value=self.item),
            enabled=Mock(return_value=True))
        self.state = {'days':{recovery.SESSION:dict(run_id=recovery.RUN,
            image_id=audit.IMAGE, container_id=self.item['Id'], close_at=recovery.CLOSE.isoformat(),
            launch_attempted=True)}}
        self.report = dict(status='SAVED_SESSION_REPORT', run_id=recovery.RUN,
            container_id=self.item['Id'], image_id=audit.IMAGE, container_exit_code=0,
            provider_calls=False, state_modified=False, live_enabled=False,
            operation={'state':'STOPPED','reasons':['BOUNDED_SESSION_ENDED']},
            window_start=self.item['State']['StartedAt'], window_end=self.item['State']['FinishedAt'],
            decision_count=72, cycle_outcomes=[], run_execution={}, account_total_fills=0)
        self.reporter = SimpleNamespace(session_report=Mock(return_value=self.report))
        handoff = self.home / 'handoff.json'
        handoff.write_text(json.dumps({'snapshot':{'binding_sha256':'a'*64}}))
        self.audit = SimpleNamespace(IMAGE=audit.IMAGE, HANDOFF=handoff,
          opening_slot=audit.opening_slot, stopped_account=Mock(return_value={'status':'STOPPED_VIEW_FLAT'}))
        self.receipt = {}

    def run_recovery(self):
        recovery.reconcile(self.daily, self.backend, self.reporter, self.audit, self.state,
                           datetime.fromisoformat('2027-01-02T01:00:00+00:00'), self.receipt)

    def test_real_transition(self):
        self.run_recovery()
        self.assertEqual(self.receipt['status'], 'RECONCILED')
        self.assertTrue(self.state['days'][recovery.SESSION]['done'])
        self.assertEqual(self.state['status'], 'STOPPED')
        self.assertEqual(self.daily.save.call_count, 2)
        self.assertEqual(self.daily.save.call_args_list[0].args[0], self.home / (recovery.RUN+'-report.json'))
        self.assertEqual(self.daily.save.call_args_list[1].args[0], self.home / 'state.json')

    def test_active_worker_refused(self):
        self.backend.active.return_value = ['worker']
        with self.assertRaisesRegex(ValueError, 'CONNECTED_WORKER_ACTIVE'):
            self.run_recovery()
        self.daily.save.assert_not_called()
        self.reporter.session_report.assert_not_called()

    def test_bad_account_refused(self):
        self.audit.stopped_account.return_value = {'status':'REVIEW_REQUIRED'}
        with self.assertRaisesRegex(ValueError, 'STOPPED_ACCOUNT_REVIEW_REQUIRED'):
            self.run_recovery()
        self.daily.save.assert_not_called()

    def test_identity_changed_refused(self):
        self.report['image_id'] = 'wrong'
        with self.assertRaisesRegex(ValueError, 'NORMAL_STOPPED_REPORT_REQUIRED'):
            self.run_recovery()
        self.daily.save.assert_not_called()


if __name__ == '__main__':
    unittest.main()
