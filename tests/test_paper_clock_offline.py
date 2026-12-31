import contextlib
import io
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import Mock, patch

scripts = Path(__file__).resolve().parents[1]/'scripts'
chain = runpy.run_path(str(scripts/'paper-clock-offline.py'))['chain']


class Admission(unittest.TestCase):
    def test_preflight_requires_matching_build_idle_and_flat(self):
        preflight = runpy.run_path(str(scripts/'paper-clock-offline.py'))['preflight']
        env = preflight.__globals__
        pin = env['pin']
        from unittest.mock import MagicMock
        folder = MagicMock()
        folder.parent = Mock()
        folder.resolve.return_value = folder
        base = folder.parent
        base.stat.return_value.st_dev = -1
        f = Mock()
        f.host.EVIDENCE = base
        f.host.LABEL = 'offline'
        f.gate.read.side_effect = lambda path: pin if path == 'receipt.json' else {'snapshot':{'binding_sha256':'binding'}}
        f.candidate.recovery.pinned_runtime.return_value = dict(release=pin['release'],artifact_inputs_sha256=pin['inputs'])
        f.candidate.pinned_storage.return_value = dict(status='SCENARIO_FITS')
        f.host.command.side_effect = lambda args: '{"operation":{"days":{}}}' if args[-1]=='status' else ''
        audit = dict(saved=Mock(return_value=dict(container_exit_code=0)), HANDOFF='handoff',
                     stopped_account=Mock(return_value=dict(status='STOPPED_VIEW_FLAT')))
        folder.__truediv__.side_effect = lambda name: name
        with patch.dict(env, folder=folder, build=dict(VOLUME=base, RELEASE=pin['release'], GIB=1, window=Mock())), \
                patch('os.geteuid', return_value=0), patch('runpy.run_path',return_value=audit):
            self.assertIn('python3', preflight(f))
            audit['stopped_account'].return_value['status'] = 'REVIEW_REQUIRED'
            with self.assertRaisesRegex(ValueError, 'STOPPED_FLAT_REQUIRED'):
                preflight(f)
            f.candidate.recovery.pinned_runtime.return_value['release'] = 'wrong'
            with self.assertRaisesRegex(ValueError, 'ARTIFACT_CHANGED'):
                preflight(f)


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
        f.upgrade_window = Mock(return_value={'delay_seconds':0})
        f.host.command = Mock(return_value=json.dumps(dict(status='PAUSED',reasons=['MANUAL_PAUSE'],live_enabled=False)))
        f.host.idle = Mock()
        f.candidate.source_identity = Mock(return_value='helper')
        f.candidate.start = Mock(return_value=dict(status='STARTED',evidence_directory=str(self.root),live_enabled=False))
        f.await_candidate = Mock()
        f.start = Mock(return_value=dict(status='STARTED', evidence_directory=str(self.root),
                                        upgrade_window=dict(delay_seconds=0),live_enabled=False))
        self.result = dict(status=f.OFFLINE_PASS, offline_only=True, helper_release='helper',
                           duration_evidence=str(self.root),verified_offline=dict(duration_qualification_sha256='a'*64))
        f.status = Mock(side_effect=lambda path: {**f.await_candidate.call_args.args[0], **self.result})
        f.gate.offline_handoff = Mock(return_value=dict(status=f.gate.OFFLINE_PASSED,offline_verified=True,offline_only=True,live_enabled=False))

    def execute(self):
        with contextlib.redirect_stdout(self.output):
            chain(self.f)

    def test_verified_chain_single_use(self):
        self.execute()
        self.f.start.assert_called_once_with(chain.__globals__['DAILY'],self.root,
                                             chain.__globals__['pin']['image_id'],offline_only=True)
        self.assertEqual(self.f.gate.offline_handoff.call_args.args[-1],'a'*64)
        self.assertIn('OFFLINE_RELEASE_CHECKS_PASSED',self.output.getvalue())
        with self.assertRaises(FileExistsError):
            self.execute()
        self.f.host.command.assert_called_once_with(['daily','pause'])

    def test_pause_must_be_verified(self):
        self.f.host.command.return_value = '{"status":"PAUSE_REQUESTED"}'
        with self.assertRaisesRegex(ValueError,'PAUSE_UNCONFIRMED'):
            self.execute()
        self.f.candidate.start.assert_not_called()

    def test_wait_before_pause(self):
        self.f.upgrade_window.side_effect = [dict(delay_seconds=60,earliest_start_ny='later'),
                                            ValueError('UPGRADE_NOT_IDLE')]
        with patch('time.sleep') as sleep, self.assertRaisesRegex(ValueError,'UPGRADE_NOT_IDLE'):
            self.execute()
        sleep.assert_called_once_with(60)
        self.f.host.command.assert_not_called()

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
