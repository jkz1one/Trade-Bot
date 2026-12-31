import contextlib
from datetime import UTC, datetime, timedelta
import io
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

scripts = Path(__file__).resolve().parents[1]/'scripts'
offline = runpy.run_path(str(scripts/'paper-clock-offline.py'))
chain = offline['chain']
now = datetime(2026, 12, 31, 21, 10, tzinfo=UTC)


def waiting():
    day = dict(launch_attempted=True, done=True, image_id='installed', container_id='stopped',
               run_id='daily-20261231')
    return dict(paused=False, activation_pending=False, config=dict(image_id='installed',
                helper_release=offline['DAILY_HELPER'], release=offline['DAILY_RELEASE']),
                operation=dict(days={'2026-12-31': day}, live_enabled=False, status='WAITING_NEXT_SESSION',
                               schedule=dict(target_session='2027-01-04',prepare_at='2027-01-04T09:00:00-05:00')))


class Admission(unittest.TestCase):
    def test_only_reviewed_close_and_next_preparation(self):
        check = offline['idle_window']
        self.assertEqual(check(waiting(), now, 'installed', 3600)['container_id'], 'stopped')
        for stamp in (now - timedelta(microseconds=1), offline['PREPARE'] - timedelta(hours=1)):
            with self.assertRaisesRegex(ValueError, 'OUTSIDE_IDLE_WINDOW'):
                check(waiting(), stamp, 'installed', 3600)
        for field, value in [('paused',True), ('activation_pending',True), ('status','RUNNING'),
                             ('live_enabled',True), ('attention','HOLD'), ('done',False),
                             ('run_id','daily-20261230'), ('target_session','2026-12-31'),
                             ('prepare_at','2027-01-04T08:59:59-05:00'), ('image_id','wrong'),
                             ('helper_release','wrong'), ('release','wrong')]:
            s = waiting()
            op = s['operation']
            section = next(d for d in (s,s['config'],op,op['schedule'],op['days']['2026-12-31'])
                           if field in d or (field == 'attention' and d is op))
            section[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                check(s, now, 'installed', 3600)

    def test_preflight_requires_matching_build_idle_and_flat(self):
        preflight = offline['preflight']
        env = preflight.__globals__
        pin = env['pin']
        from unittest.mock import MagicMock
        folder = MagicMock()
        folder.parent = Mock()
        folder.resolve.return_value = folder
        base = folder.parent
        base.stat.return_value.st_dev = -1
        f = Mock(TIMEOUT=33780, UPGRADE_SETTLE_SECONDS=1800)
        f.candidate.CONTROLLER_TIMEOUT_SECONDS = 9000
        f.gate.CONTROLLER_SECONDS = 1800
        f.candidate.source_identity.return_value = offline['DAILY_HELPER']
        f.host.EVIDENCE = base
        f.host.LABEL = 'offline'
        f.gate.read.side_effect = lambda path: pin if path == 'receipt.json' else {'snapshot':{'binding_sha256':'binding'}}
        f.candidate.recovery.pinned_runtime.return_value = dict(release=pin['release'],artifact_inputs_sha256=pin['inputs'])
        f.candidate.pinned_storage.return_value = dict(status='SCENARIO_FITS')
        f.host.command.side_effect = lambda args: json.dumps(waiting()) if args[-1]=='status' else ''
        op = dict(state='STOPPED',container_running=False,reasons=['BOUNDED_SESSION_ENDED'])
        saved = dict(container_exit_code=0, container_id='stopped', operation=op)
        audit = dict(saved=Mock(return_value=saved), HANDOFF='handoff', IMAGE='installed',
                     stopped_account=Mock(return_value=dict(status='STOPPED_VIEW_FLAT')))
        claim = Mock()
        claim.exists.return_value = claim.is_symlink.return_value = False
        folder.__truediv__.side_effect = lambda name: claim if name == 'offline-claim' else name
        clock = Mock(wraps=datetime,side_effect=datetime)
        clock.now.return_value = now
        with patch.dict(env, folder=folder, datetime=clock, build=dict(VOLUME=base, RELEASE=pin['release'], GIB=1)), \
                patch('os.geteuid', return_value=0), patch('runpy.run_path',return_value=audit):
            self.assertIn('python3', preflight(f))
            audit['saved'].assert_called_once_with(Path('/var/lib/trade-bot-paper-daily'), '2026-12-31')
            for change in (dict(container_exit_code=1), dict(container_exit_code=False), dict(container_id='old'),
                           dict(operation=op | dict(reasons=[])), dict(operation=op | dict(state='FAILED')),
                           dict(operation=op | dict(container_running=True))):
                with patch.dict(saved, change), self.assertRaisesRegex(ValueError, 'STOPPED_FLAT_REQUIRED'):
                    preflight(f)
            audit['stopped_account'].assert_called_once_with(saved, 'binding')
            claim.exists.return_value = True
            with self.assertRaisesRegex(ValueError, 'OFFLINE_ALREADY_CLAIMED'):
                preflight(f)
            claim.exists.return_value = False
            audit['stopped_account'].return_value['status'] = 'REVIEW_REQUIRED'
            with self.assertRaisesRegex(ValueError, 'STOPPED_FLAT_REQUIRED'):
                preflight(f)
            f.candidate.recovery.pinned_runtime.return_value['release'] = 'wrong'
            with self.assertRaisesRegex(ValueError, 'ARTIFACT_CHANGED'):
                preflight(f)


class Worktree(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        seed = self.base/'launcher'
        (seed/'scripts').mkdir(parents=True)
        (seed/'.gitignore').write_text('__pycache__/\n')
        for name in ('follow','candidate-check','release-gate','recovery-check','soak-host','artifact','resources'):
            shutil.copy(scripts/f'paper-{name}.py', seed/'scripts')

        def git(*args):
            return subprocess.check_output(['git','-C',str(seed),*args], text=True, timeout=10).strip()

        git('init','-q')
        git('add','.gitignore','scripts')
        git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid',
            'commit','-qm','Retained reader fixture')
        self.helper = git('rev-parse','HEAD')
        self.run_dir = self.base/'trade-bot-candidate-a1b2c3d4'
        self.run_dir.mkdir()
        for name in ('source','runtime'):
            git('worktree','add','-q','--detach',str(self.run_dir/name),self.helper)
        f = self.f = offline['load_follow'](seed)
        f.host.EVIDENCE = self.base
        image = 'sha256:'+'b'*64
        f.host.save(self.run_dir/'candidate.json', dict(
            version='paper-candidate-check-v1', unit=self.run_dir.name+'.service', status=f.PASS,
            checkout=str(seed), release=self.helper, harness_release=self.helper, image_id=image,
            runtime_checkout=str(self.run_dir/'runtime'), artifact_selection='PINNED_IMAGE',
            storage_profile='row-checkpoint-v1', live_enabled=False, daily_paper_resumed=False,
            full_release_qualified=False))
        f.gate.recovery.pinned_runtime = Mock(return_value=dict(release=self.helper))
        f.candidate.pinned_storage = lambda root,stage: dict(stage=stage,status='SCENARIO_FITS')
        f.upgrade_window = Mock(return_value=dict(delay_seconds=0))
        f.launch_service = Mock(return_value=True)
        with patch('os.geteuid',return_value=0):
            launch = f.start(seed, self.run_dir, image, offline_only=True)
        self.assertEqual(launch['status'],'STARTED')
        self.path = Path(launch['evidence_directory'])

    def test_actual_follow_launch_and_retained_status(self):
        with self.assertRaisesRegex(ValueError,'RETAINED_FOLLOW_SOURCE_REQUIRED'):
            self.f.status(self.path)
        reader = offline['retained_follow'](self.f,self.run_dir,self.path,self.helper)
        self.assertEqual(reader.ROOT, self.path/'source')
        reader.active = lambda unit: True
        record = reader.status(self.path)
        self.assertEqual(record['status'], 'CREATED')
        self.assertEqual(record['helper_release'], self.helper)
        reader.active = lambda unit: False
        self.assertEqual(reader.status(self.path)['status'],'INTERRUPTED')
        record.update(status=reader.OFFLINE_PASS, verified_offline={'forged':True})
        self.f.host.save(self.path/'follow.json',record)
        refused = reader.status(self.path)
        self.assertEqual(refused['status'],'INCOMPLETE')
        self.assertNotIn('verified_offline', refused)

    def test_wrong_directory_revision_or_changed_code(self):
        for path, helper in ((self.path.with_name('trade-bot-follow-44444444'),self.helper),
                             (self.path,'0'*40)):
            with self.assertRaisesRegex(ValueError,'FOLLOW_SOURCE_CHANGED'):
                offline['retained_follow'](self.f,self.run_dir,path,helper)
        (self.path/'source/scripts/paper-follow.py').write_text('raise AssertionError()')
        with self.assertRaisesRegex(ValueError,'CLEAN_PINNED_CANDIDATE_REQUIRED'):
            offline['retained_follow'](self.f,self.run_dir,self.path,self.helper)


class Offline(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        env = patch.dict(chain.__globals__, folder=self.root, preflight=Mock(return_value=['daily']))
        env.start()
        self.addCleanup(env.stop)
        self.output = io.StringIO()
        f = self.f = runpy.run_path(str(scripts/'paper-release-gate.py'))['module']('paper-follow')
        self.real_window = f.upgrade_window
        f.upgrade_window = Mock(return_value={'delay_seconds':0})
        f.host.command = Mock(return_value=json.dumps(dict(status='PAUSED',reasons=['MANUAL_PAUSE'],live_enabled=False)))
        f.host.idle = Mock()
        f.candidate.source_identity = Mock(return_value='helper')
        f.candidate.start = Mock(return_value=dict(status='STARTED',evidence_directory=str(self.root),live_enabled=False))
        f.await_candidate = Mock()
        f.start = Mock(return_value=dict(status='STARTED', evidence_directory=str(self.root),
                                        upgrade_window=dict(delay_seconds=0),live_enabled=False))
        self.result = dict(status=f.OFFLINE_PASS, offline_only=True, live_enabled=False, helper_release='helper',
                           duration_evidence=str(self.root),verified_offline=dict(duration_qualification_sha256='a'*64))
        self.reader = Mock()
        self.reader.status.side_effect = lambda path: {**f.await_candidate.call_args.args[0], **self.result}
        chain.__globals__['retained_follow'] = Mock(return_value=self.reader)
        f.status = Mock(side_effect=AssertionError('launcher is not the retained reader'))
        f.gate.offline_handoff = Mock(return_value=dict(status=f.gate.OFFLINE_PASSED,offline_verified=True,offline_only=True,live_enabled=False))

    def execute(self):
        with contextlib.redirect_stdout(self.output):
            chain(self.f)

    def test_verified_chain_single_use(self):
        self.execute()
        self.reader.status.assert_called_once_with(self.root)
        self.f.start.assert_called_once_with(chain.__globals__['DAILY'],self.root,
                                             chain.__globals__['pin']['image_id'],offline_only=True)
        self.assertEqual(self.f.gate.offline_handoff.call_args.args[-1],'a'*64)
        self.assertIn('OFFLINE_RELEASE_CHECKS_PASSED',self.output.getvalue())
        with self.assertRaises(FileExistsError):
            self.execute()
        self.f.host.command.assert_called_once_with(['daily','pause'])

    def test_preview_never_waits_claims_or_pauses(self):
        self.f.upgrade_window.return_value = dict(delay_seconds=3000, earliest_start_ny='later')
        with patch('time.sleep') as sleep, contextlib.redirect_stdout(self.output):
            chain(self.f, check_only=True)
        self.assertIn('PREFLIGHT_ONLY', self.output.getvalue())
        self.assertEqual(json.loads(self.output.getvalue().split(' ',1)[1])['required_seconds'], 44670)
        chain.__globals__['preflight'].assert_called_once_with(self.f, wait_seconds=3120)
        sleep.assert_not_called()
        self.assertFalse((self.root/'offline-claim').exists())
        self.f.host.command.assert_not_called()
        self.f.candidate.start.assert_not_called()
        self.f.start.assert_not_called()
        self.f.gate.offline_handoff.assert_not_called()

    def test_changed_active_follow_stops_before_wait_or_release(self):
        self.result.update(status='RUNNING', offline_only=False)
        with self.assertRaisesRegex(ValueError, 'VERIFIED_FOLLOW_REQUIRED'), patch('time.sleep') as sleep:
            self.execute()
        sleep.assert_not_called()
        self.f.gate.offline_handoff.assert_not_called()

    def test_pause_must_be_verified(self):
        self.f.host.command.return_value = '{"status":"PAUSE_REQUESTED"}'
        with self.assertRaisesRegex(ValueError,'PAUSE_UNCONFIRMED'):
            self.execute()
        self.f.candidate.start.assert_not_called()

    def test_wait_before_pause(self):
        self.f.upgrade_window.side_effect = [dict(delay_seconds=60,earliest_start_ny='later'),
                                            ValueError('UPGRADE_NOT_IDLE')]
        self.f.upgrade_service_state = Mock(return_value='inactive')
        with patch('time.sleep') as sleep, self.assertRaisesRegex(ValueError,'UPGRADE_NOT_IDLE'):
            self.execute()
        sleep.assert_called_once_with(60)
        self.f.host.command.assert_not_called()

    def test_maintenance_covers_candidate_follow_and_release(self):
        f = self.f
        horizon = offline['chain_seconds'](f)
        # Dec 31 16:10 ET to the observed Jan 1 06:46:31 UTC timer deadline.
        observed = int(now.timestamp())*10**6
        due = observed + 34591*10**6
        self.assertEqual(f.upgrade_delay(observed,due), 0)
        self.assertEqual(f.upgrade_delay(observed,due,minimum_seconds=horizon), 36391)
        boundary = observed + horizon*10**6
        self.assertEqual(f.upgrade_delay(observed,boundary,minimum_seconds=horizon), horizon+1800)
        self.assertEqual(f.upgrade_delay(observed,boundary+1,minimum_seconds=horizon), 0)
        for short in (False, f.TIMEOUT-1):
            with self.assertRaisesRegex(ValueError,'WINDOW_TOO_SHORT'):
                f.upgrade_delay(observed,due,minimum_seconds=short)

    def test_busy_at_wake_then_fresh_trigger_required(self):
        f = self.f
        f.upgrade_window = self.real_window
        trigger = int(now.timestamp()) + 34591
        elapsed = 0
        def sleep(seconds):
            nonlocal elapsed
            elapsed += seconds
        def command(args):
            if args[-1] == 'ScheduledShutdown':
                return '(st) "" 0'
            if args[-1] == 'apt-daily-upgrade.service':
                # Same 23 seconds remaining at wake as the retained journal.
                return 'activating' if 36391 <= elapsed < 36414 else 'inactive'
            if args[-1] == 'NextElapseUSecRealtime':
                if 36391 <= elapsed < 36414:
                    return 't 0'
                return 't '+str((trigger + (86400 if elapsed else 0))*10**6)
            if args[-1] == 'LastTriggerUSec':
                return 't '+str(trigger*10**6)
            self.assertEqual(args,['daily','pause'])
            self.assertEqual(elapsed,36416)
            return json.dumps(dict(status='PAUSED',reasons=['MANUAL_PAUSE'],live_enabled=False))
        f.host.command.side_effect = command
        with patch('time.sleep',sleep), patch('time.monotonic',lambda:elapsed), \
                patch('time.time_ns',lambda:(int(now.timestamp())+elapsed)*10**9):
            self.execute()
        self.assertIn('MAINTENANCE_RECHECKED', self.output.getvalue())
        self.assertEqual(chain.__globals__['preflight'].call_count,2)
        f.candidate.start.assert_called_once()

    def test_invalid_post_upgrade_evidence_stops_before_pause(self):
        f = self.f
        f.upgrade_window = self.real_window
        observed = int(now.timestamp())
        for field, bad, reason in [('ScheduledShutdown', '(st) "reboot" 1', 'SHUTDOWN_STATE_UNSAFE'),
                                   ('NextElapseUSecRealtime', 't 0', 'UNAVAILABLE_NEXT'),
                                   ('LastTriggerUSec', f't {observed*10**6}', 'TRIGGER_UNCONFIRMED'),
                                   ('NextElapseUSecRealtime', f't {(observed+2000)*10**6}', 'OVERLAPS')]:
            elapsed = 0
            def sleep(seconds):
                nonlocal elapsed
                elapsed += seconds
            def command(args):
                if elapsed and args[-1] == field:
                    return bad
                return {'ScheduledShutdown':'(st) "" 0', 'apt-daily-upgrade.service':'inactive',
                        'NextElapseUSecRealtime':f't {(observed+(86400 if elapsed else 1))*10**6}',
                        'LastTriggerUSec':f't {(observed+1)*10**6}'}[args[-1]]
            f.host.command.side_effect = command
            with self.subTest(field=field,bad=bad), patch('time.sleep',sleep), \
                    patch('time.time_ns',lambda:(observed+elapsed)*10**9), self.assertRaisesRegex(ValueError,reason):
                self.execute()
            self.assertEqual(elapsed, 1801)
            self.assertFalse((self.root/'offline-claim').exists())
        f.candidate.start.assert_not_called()

    def test_changed_source_or_new_hold_during_wait(self):
        f = self.f
        f.upgrade_window.side_effect = [dict(delay_seconds=10,earliest_start_ny='later'), {},
                                       dict(delay_seconds=10,earliest_start_ny='later'), {}]
        f.upgrade_service_state = Mock(return_value='inactive')
        f.candidate.source_identity.side_effect = ['helper','different','helper','helper']
        chain.__globals__['preflight'].side_effect = [['daily'],['daily'], ValueError('OUTSTANDING_SESSION')]
        for reason in ('HELPER_CHANGED_DURING_WAIT', 'OUTSTANDING_SESSION'):
            with patch('time.sleep'), self.assertRaisesRegex(ValueError,reason):
                self.execute()
        f.host.command.assert_not_called()
        self.assertFalse((self.root/'offline-claim').exists())

    def test_wait_is_bounded_and_failed_units_never_advance(self):
        f = self.f
        f.upgrade_window.return_value = dict(delay_seconds=10,earliest_start_ny='later')
        for state,reason in [('activating','TIMEOUT'),('failed','NOT_IDLE'),('unknown','NOT_IDLE')]:
            f.upgrade_service_state = Mock(return_value=state)
            elapsed = 0
            def sleep(seconds):
                nonlocal elapsed
                elapsed += seconds
            with self.subTest(state=state), patch('time.sleep',sleep), patch('time.monotonic',lambda:elapsed), \
                    self.assertRaisesRegex(ValueError,reason):
                self.execute()
            self.assertEqual(elapsed,130 if state=='activating' else 10)
        f.host.command.assert_not_called()
        self.assertFalse((self.root/'offline-claim').exists())

    def test_changed_window_before_claim(self):
        self.f.upgrade_window.side_effect = [dict(delay_seconds=0),dict(delay_seconds=30000)]
        with self.assertRaisesRegex(ValueError,'MAINTENANCE_CONFLICT'):
            self.execute()
        self.f.host.command.assert_not_called()
        self.assertFalse((self.root/'offline-claim').exists())

    def test_candidate_failure_blocks_follow(self):
        self.f.await_candidate.side_effect = ValueError('FAILED')
        with self.assertRaisesRegex(ValueError,'FAILED'):
            self.execute()
        self.f.start.assert_not_called()

    def test_wrong_image_blocks_release(self):
        self.result['image_id'] = 'other'
        with self.assertRaisesRegex(ValueError,'VERIFIED_FOLLOW_REQUIRED'):
            self.execute()
        self.f.gate.offline_handoff.assert_not_called()

    def test_unverified_receipt_blocks_success(self):
        self.f.gate.offline_handoff.return_value = dict(status=self.f.gate.OFFLINE_PASSED)
        with self.assertRaisesRegex(ValueError,'OFFLINE_RELEASE_UNVERIFIED'):
            self.execute()


if __name__ == '__main__':
    unittest.main()
