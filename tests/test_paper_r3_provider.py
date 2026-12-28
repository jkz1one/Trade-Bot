"""Offline R3 handoff tests. No systemd, containers, provider, account or real key."""

import importlib.util
import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from datetime import timedelta
from functools import partial
from pathlib import Path
from threading import Barrier
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('r3_provider', ROOT / 'scripts/paper-r3-provider.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class ProviderHandoff(unittest.TestCase):
    def replace(self, obj, name, value):
        return self.stack.enter_context(patch.object(obj, name, value))

    follow = False
    intraday = False

    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        if self.follow:
            self.stack.enter_context(patch.dict(globals(), m=m.follow_session(intraday=self.intraday)))
            self.replace(m, 'require_volume', Mock())
        self.base = Path(self.stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        # Use the same files as the admin and original helper for these isolated fixtures.
        self.gate = g = m.load(ROOT, 'paper-release-gate')
        self.prior = prior = self.base / m.PRIOR.name
        self.job = prior / m.JOB.name
        for directory in (prior / 'runtime', prior / 'source', self.base / 'duration'):
            directory.mkdir(parents=True)
        pin = json.loads(json.dumps(m.PIN).replace(str(m.PRIOR.parent), str(self.base)))
        pin['stages'][0]['evidence_directory'] = str(self.base / 'duration')
        original = dict(m.R3, checkout=str(Path.cwd()), duration_evidence=str(self.base / 'duration'))
        self.local = m.read(ROOT / 'docs/PAPER_ACCESS_REVIEW_HOST_20261221.json')
        self.old = dict(g.BOUNDARIES, **{k: v for k, v in pin.items() if k not in g.BOUNDARIES})
        self.old.pop('offline_verified')
        self.old.update(version=g.VERSION, unit=prior.name + '.service', target_session=None,
                        helper_inputs_sha256='b' * 64, runtime_checkout=str(prior / 'runtime'),
                        checkout=original['checkout'], image_id=original['image_id'],
                        duration_evidence=original['duration_evidence'],
                        image_evidence=pin['stages'][1]['evidence_directory'],
                        migration_evidence=pin['stages'][2]['evidence_directory'])
        g.host.save(prior / 'gate.json', self.old)
        self.time = m.START.replace(hour=1)
        self.commands = []
        self.state = 'active'
        for obj, key, value in (
            (m, 'JOB', self.job), (m, 'SOURCE', ROOT), (m, 'PRIOR', prior), (m, 'PIN', pin),
            (m, 'R3', original), (m, 'CHECKOUT', Path.cwd()), (m, 'now', lambda: self.time),
            (os, 'geteuid', lambda: 0), (m.access.connected, 'private', Mock()),
            (m.access, 'review', Mock(return_value=self.local)),
            (m.admin, 'source_identity', lambda path: pin['helper_release'] if path == prior / 'source' else 'c' * 40),
            (m.admin, 'pinned_storage', Mock(return_value={'status': 'SCENARIO_FITS'})),
            (m, 'pinned', Mock(return_value=g)), (g, 'LOCK', self.base / 'lock'),
            (g, 'offline_capacity', Mock()), (g, 'ROOT', prior / 'source'),
            (g, 'offline_receipts', Mock(return_value=pin['offline_receipts'])),
            (g.candidate, 'source_identity', Mock(return_value=pin['helper_release'])),
            (g.recovery, 'pinned_runtime', Mock(return_value={'release': pin['release']})),
            (g.host, 'status', Mock(return_value={'worker': {'Running': False, 'Status': 'exited'}})),
            (g.host.resources, 'require_capacity', Mock()), (g.host.artifact, 'inputs', lambda _: 'b' * 64),
        ):
            self.replace(obj, key, value)
        for host in (m.host, g.host):
            self.replace(host, 'EVIDENCE', self.base)
            self.replace(host, 'idle', Mock())
            self.replace(host, 'command', self.command)

    def command(self, args):
        self.commands.append(args)
        if args[0] == 'systemctl':
            return self.state
        if args[0] == 'git' and 'worktree' in args and args[-2] != str(ROOT):
            Path(args[-2]).mkdir()
        return ''

    def launches(self):
        return [c for c in self.commands if c[0] == 'systemd-run']

    def queue(self):
        result = m.main('authorize-once')
        self.assertEqual(result['status'], 'PROVIDER_SCHEDULED')
        self.time = m.START

    def handoff(self):
        self.queue()
        result = m.main('dispatch')
        self.assertEqual(result['status'], 'STARTED')
        self.output = Path(result['evidence_directory'])
        return m.read(self.output / 'gate.json')

    def test_reconnect_dispatch_and_reuse(self):
        self.assertEqual(m.main('status')['status'], 'NOT_SCHEDULED')
        self.queue()
        timer, = self.launches()
        self.assertIn('--on-calendar=2026-12-21 10:05:00 America/New_York', timer)
        self.assertIn('--property=Restart=no', timer)
        self.assertEqual(m.main('authorize-once')['status'], 'PROVIDER_SCHEDULED')
        self.assertEqual(len(self.launches()), 1)
        result = m.main('dispatch')
        output = Path(result['evidence_directory'])
        request = m.read(output / 'gate.json')
        self.assertEqual(request['reused_offline_evidence'], str(self.prior))
        for k in ('image_evidence', 'migration_evidence', 'image_id', 'helper_release', 'duration_evidence'):
            self.assertEqual(request[k], self.old[k])
        self.assertEqual(request['target_session'], '2026-12-21')
        self.assertIn('worker', self.launches()[1])
        self.assertIn('--property=RuntimeMaxSec=1800', self.launches()[1])
        self.assertEqual(m.main('authorize-once')['status'], 'CREATED')
        with self.assertRaises(FileExistsError):
            m.main('dispatch')
        self.assertEqual(m.read(self.prior / 'gate.json'), self.old)
        self.assertEqual(len(self.launches()), 2)

    def test_concurrent_phone_submissions_create_one_timer(self):
        barrier = Barrier(2, timeout=10)

        def storage(*args):
            barrier.wait()
            return {'status': 'SCENARIO_FITS'}

        def authorize():
            try:
                return m.main('authorize-once')['status']
            except FileExistsError:
                return 'ALREADY_CLAIMED'

        m.admin.pinned_storage.side_effect = storage
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [pool.submit(authorize) for _ in range(2)]
            self.assertCountEqual([r.result() for r in results], ['PROVIDER_SCHEDULED', 'ALREADY_CLAIMED'])
        self.assertEqual(len(self.launches()), 1)

    def test_late_operator_and_clock_boundaries(self):
        for current in (m.START - timedelta(days=1), m.END, m.START + timedelta(days=1)):
            self.time = current
            with self.assertRaisesRegex(ValueError, 'RESERVATION_WINDOW'):
                m.main('authorize-once')
        self.time = m.START + timedelta(hours=2)
        self.assertEqual(m.main('authorize-once')['at'], '2026-12-21T12:05:30-05:00')
        for current in (self.time, m.END, m.START + timedelta(days=1)):
            self.time = current
            with self.assertRaisesRegex(ValueError, 'DISPATCH_WINDOW'):
                m.main('dispatch')
        self.assertEqual(len(self.launches()), 1)

    def test_reject_unmatched_access_and_space_before_queue(self):
        self.local['status'] = 'REVIEW_REQUIRED'
        with self.assertRaisesRegex(ValueError, 'LOCAL_REVIEW'):
            m.main('authorize-once')
        self.local['status'] = 'LOCAL_CHECKS_MATCHED'
        m.admin.pinned_storage.return_value = {'status': 'INSUFFICIENT_SPACE'}
        with self.assertRaisesRegex(ValueError, 'STORAGE_REQUIRED'):
            m.main('authorize-once')
        self.assertFalse(self.job.exists())

    def test_modified_offline_receipt_or_pin(self):
        self.queue()
        self.old['offline_receipts'] = dict(self.old['offline_receipts'], migration_receipt_sha256='0' * 64)
        m.host.save(self.prior / 'gate.json', self.old)
        self.assertEqual(m.main('dispatch')['status'], 'HANDOFF_STOPPED')
        self.assertEqual(len(self.launches()), 1)
        self.assertEqual(m.main('authorize-once')['step'], 'offline')

    def test_incomplete_and_missing_timer_never_resubmit(self):
        self.queue()
        self.state = 'inactive'
        self.assertEqual(m.main('authorize-once')['status'], 'HANDOFF_UNCONFIRMED')
        (self.job / 'reservation.json').unlink()
        self.assertEqual(m.main('authorize-once')['status'], 'RESERVATION_INCOMPLETE')
        self.assertEqual(len(self.launches()), 1)

    def test_lost_schedule_ack(self):
        def lost(args):
            self.command(args)
            if args[0] == 'systemd-run':
                raise OSError('private details')
        with patch.object(m.host, 'command', lost):
            self.assertEqual(m.main('authorize-once')['status'], 'SCHEDULE_UNCONFIRMED')
        self.assertEqual(m.main('authorize-once')['status'], 'PROVIDER_SCHEDULED')
        self.assertEqual(len(self.launches()), 1)

    def test_missing_ssh_in_systemd_and_maintenance_stop(self):
        self.queue()
        self.local.update(status='REVIEW_REQUIRED', ssh_connection='CONNECTION_CONTEXT_MISSING')
        self.gate.offline_capacity.side_effect = ValueError('private details')
        result = m.main('dispatch')
        self.assertEqual(result['step'], 'maintenance_and_storage')
        self.assertNotIn('private details', json.dumps(result))
        self.assertEqual(len(self.launches()), 1)

    def test_changed_staging_at_wakeup(self):
        self.queue()
        self.local['model'] = 'UNVERIFIED'
        self.assertEqual(m.main('dispatch')['step'], 'access')
        self.assertEqual(len(self.launches()), 1)

    def test_lost_dispatch_and_repeat(self):
        self.queue()
        self.replace(self.gate, 'start', Mock(side_effect=OSError('private details')))
        self.assertEqual(m.main('dispatch')['status'], 'HANDOFF_UNCONFIRMED')
        self.assertEqual(m.main('authorize-once')['status'], 'HANDOFF_UNCONFIRMED')
        with self.assertRaises(FileExistsError):
            m.main('dispatch')
        self.gate.start.assert_called_once()

    def test_observation_when_dispatch_has_no_result(self):
        self.queue()
        m.host.save(self.job / 'handoff.json', {'status': 'HANDOFF_UNCONFIRMED'})
        self.assertEqual(m.main('status')['status'], 'HANDOFF_RUNNING')
        self.state = 'inactive'
        self.assertEqual(m.main('authorize-once')['status'], 'HANDOFF_UNCONFIRMED')
        self.assertEqual(len(self.launches()), 1)

    def test_private_provider_failure_is_redacted(self):
        detail = m.failure_details({'last_stage_result': {'failure': {
            'stage': 'MARKET_READ', 'error_classes': ['ReadTimeout', 'private details'],
            'http_statuses': [429, False, 'private details'], 'body': 'private details'}}})
        self.assertEqual(detail, {'failure_stage': 'MARKET_READ', 'error_classes': ['ReadTimeout'],
                                  'http_statuses': [429]})

    def test_mapping_failures_keep_only_sample_tool_and_exception_class(self):
        samples = [{'issues': []}, {'issues': []}, {'issues': ['equities:NATIVE_MAPPING_REJECTED'],
            'reads': [{'status': 'MAPPED'}, {'reason': 'NATIVE_MAPPING_REJECTED',
                       'tool': 'get_equity_quotes', 'error_class': 'ValueError',
                       'label': 'private', 'raw': 'private'},
                      {'reason': 'NATIVE_MAPPING_REJECTED', 'tool': 'private', 'error_class': 'private'}]}]
        detail = m.failure_details({'last_stage_result': {'samples': samples}})
        self.assertEqual(detail, {'issues': ['NATIVE_MAPPING_REJECTED'], 'mapping_failures': [
            {'sample': 3, 'tool': 'get_equity_quotes', 'error': 'ValueError'},
            {'sample': 3, 'tool': 'OTHER', 'error': 'OTHER'}]})

    def test_reject_changed_ssh_if_context_present(self):
        self.queue()
        self.local.update(ssh_connection='REVIEW')
        self.assertEqual(m.main('dispatch')['step'], 'access')
        self.assertEqual(len(self.launches()), 1)

    def test_mismatched_helper_before_import(self):
        # Temporarily restore the actual loader in a separate module instance.
        other = m.load(ROOT, 'paper-r3-provider')
        other.PRIOR = self.prior
        other.admin.source_identity = lambda _: 'a' * 40
        with self.assertRaisesRegex(ValueError, 'RETAINED_HELPER'):
            other.pinned()

    def test_admin_revision_change_refuses_dispatch(self):
        self.queue()
        self.replace(m.admin, 'source_identity', lambda path: 'd' * 40)
        with self.assertRaisesRegex(ValueError, 'RESERVATION_MISMATCH'):
            m.main('dispatch')
        self.assertEqual(len(self.launches()), 1)

    def test_blocked_projection_preserves_counts_without_text(self):
        request = self.handoff()
        request.update(status='BLOCKED', active_stage='provider', provider_evidence=str(self.base / 'test'))
        m.host.save(self.output / 'gate.json', request)
        checker = Mock()
        checker.status.return_value = dict(request, harness_release=m.PIN['helper_release'],
            last_stage_result={'planned_samples': 3, 'attempted_samples': 2, 'usable_samples': 1,
                               'reason': 'private details', 'samples': [{'issues': [
                                   'private details:QUOTE_AGE_EXCEEDS_DIAGNOSTIC_TARGET', 'private details']}]})
        self.replace(self.gate, 'module', lambda _: checker)
        result = m.main('status')
        self.assertEqual(result['status'], 'BLOCKED')
        self.assertEqual(result['provider']['usable_samples'], 1)
        self.assertEqual(result['provider']['issues'], ['QUOTE_AGE_EXCEEDS_DIAGNOSTIC_TARGET'])
        self.assertNotIn('private details', json.dumps(result))

    def test_historical_verification_and_expiry(self):
        request = self.handoff()
        request.update(status=self.gate.PASSED, provider_evidence=str(self.base / 'test'),
                       bundle=m.PIN['offline_receipts'] | {'private': 'hidden'})
        m.host.save(self.output / 'gate.json', request)
        self.replace(self.gate, 'verify', Mock())
        checker = Mock()
        checker.status.return_value = dict(request, harness_release=m.PIN['helper_release'],
            status='PROVIDER_INPUTS_OBSERVED', historical_observation_verified=True,
            receipt_freshness='STALE', receipt_age_seconds=301,
            proof={'strategy': 'DEGEN', 'symbols': ['SPY', 'QQQ'], 'verified_samples': 3,
                   'requested_tool_calls': 9, 'last_checked_at': m.START.isoformat()})
        self.replace(self.gate, 'module', lambda _: checker)
        result = m.main('status')
        self.assertTrue(result['historical_gate_verified'])
        self.assertFalse(result['paused_installation_current'])
        self.assertEqual(result['provider']['verified_samples'], 3)
        self.assertNotIn('hidden', json.dumps(result))
        request['bundle']['duration_receipt_sha256'] = '0' * 64
        m.host.save(self.output / 'gate.json', request)
        with self.assertRaisesRegex(ValueError, 'BUNDLE_MISMATCH'):
            m.main('status')

    def test_wrong_outputs_never_become_a_pass(self):
        request = self.handoff()
        for field in ('release', 'helper_release', 'target_session', 'migration_evidence', 'live_enabled'):
            m.host.save(self.output / 'gate.json', dict(request, **{field: 'wrong'}))
            with self.assertRaisesRegex(ValueError, 'RELEASE_MISMATCH'):
                m.main('status')
        self.assertEqual(len(self.launches()), 2)


class FollowHandoff(ProviderHandoff):
    follow = True

    def test_reconnect_dispatch_and_reuse(self):
        self.time = m.START - timedelta(days=3)
        result = m.main('authorize-once')
        self.assertEqual(result['at'], '2026-12-28T10:05:00-05:00')
        timer, = self.launches()
        self.assertIn('--on-calendar=2026-12-28 10:05:00 America/New_York', timer)
        self.assertEqual(timer[-2:], ['dispatch', '--follow'])
        self.assertIn('--unit=trade-bot-provider-20261228', timer)
        self.assertEqual(m.main('authorize-once'), result)
        self.time = m.START
        output = Path(m.main('dispatch')['evidence_directory'])
        request = m.read(output / 'gate.json')
        self.assertEqual(request['target_session'], '2026-12-28')
        self.assertEqual(request['reused_offline_evidence'], str(self.prior))
        for key in ('image_evidence', 'migration_evidence', 'image_id', 'helper_release', 'duration_evidence'):
            self.assertEqual(request[key], self.old[key])
        self.assertEqual(m.main('status')['status'], 'CREATED')
        self.assertEqual(len(self.launches()), 2)
        self.assertEqual(m.read(self.prior / 'gate.json'), self.old)

    def test_late_operator_and_clock_boundaries(self):
        for current in (m.OPEN - timedelta(seconds=1), m.START, m.END):
            self.time = current
            with self.assertRaisesRegex(ValueError, 'RESERVATION_WINDOW'):
                m.main('authorize-once')
        self.time = m.OPEN
        self.queue()
        for current in (m.START - timedelta(seconds=1), m.END):
            self.time = current
            with self.assertRaisesRegex(ValueError, 'DISPATCH_WINDOW'):
                m.main('dispatch')
        self.assertEqual(len(self.launches()), 1)

    def test_reservation_cannot_shift_the_trigger(self):
        self.queue()
        path = self.job / 'reservation.json'
        m.host.save(path, dict(m.read(path), at=(m.START + timedelta(seconds=1)).isoformat()))
        self.time += timedelta(seconds=2)
        with self.assertRaisesRegex(ValueError, 'RESERVATION_MISMATCH'):
            m.main('dispatch')
        self.assertEqual(len(self.launches()), 1)

    def test_mount_lost_at_dispatch(self):
        self.queue()
        m.require_volume.side_effect = ValueError('FOLLOW_VOLUME_REQUIRED')
        with self.assertRaisesRegex(ValueError, 'VOLUME'):
            m.main('dispatch')
        self.assertEqual(len(self.launches()), 1)


class IntradayHandoff(FollowHandoff):
    intraday = True

    def setUp(self):
        super().setUp()
        self.time = m.START.replace(hour=12, minute=53, second=20)

    def queue(self):
        result = m.main('authorize-once')
        self.assertEqual(result['status'], 'PROVIDER_SCHEDULED')
        self.trigger = result['at']
        self.time = m.datetime.fromisoformat(self.trigger)
        self.replace(m, 'main', partial(m.main, expected_at=self.trigger))

    def test_reconnect_dispatch_and_reuse(self):
        self.queue()
        timer, = self.launches()
        self.assertEqual(timer[-3:], ['dispatch', '--follow-at', '2026-12-28T12:53:50-05:00'])
        self.assertIn('--on-calendar=2026-12-28 12:53:50 America/New_York', timer)
        self.assertIn('--unit=trade-bot-provider-20261228', timer)
        self.assertEqual(m.main('authorize-once')['at'], self.trigger)
        output = Path(m.main('dispatch')['evidence_directory'])
        request = m.read(output / 'gate.json')
        self.assertEqual(request['target_session'], '2026-12-28')
        self.assertEqual(request['reused_offline_evidence'], str(self.prior))
        self.assertEqual(m.main('authorize-once')['status'], 'CREATED')
        self.assertEqual(len(self.launches()), 2)
        self.assertEqual(m.read(self.prior / 'gate.json'), self.old)

    def test_late_operator_and_clock_boundaries(self):
        for current in (m.OPEN - timedelta(seconds=1), m.CLOSE, m.END, m.OPEN + timedelta(days=1)):
            self.time = current
            with self.assertRaisesRegex(ValueError, 'RESERVATION_WINDOW'):
                m.main('authorize-once')
        self.assertFalse(self.job.exists())
        self.time = m.OPEN
        self.queue()
        at = self.time
        for self.time in (at - timedelta(seconds=1), at + timedelta(minutes=5), m.END):
            with self.assertRaisesRegex(ValueError, 'DISPATCH_WINDOW'):
                m.main('dispatch')
        self.assertFalse((self.job / 'attempt').exists())

    def test_crossing_deadline_during_preflight(self):
        self.gate.offline_capacity.side_effect = lambda: setattr(self, 'time', m.CLOSE)
        with self.assertRaisesRegex(ValueError, 'RESERVATION_WINDOW'):
            m.main('authorize-once')
        self.assertFalse(self.job.exists())
        self.assertFalse(self.launches())

    def test_recheck_at_dispatch_and_absolute_end(self):
        self.time = m.CLOSE - timedelta(seconds=1)
        self.queue()
        self.gate.offline_capacity.side_effect = lambda: setattr(self, 'time', m.END)
        self.assertEqual(m.main('dispatch')['status'], 'HANDOFF_STOPPED')
        self.assertEqual(len(self.launches()), 1)

    def test_morning_claim_blocks_same_day_action(self):
        self.job.mkdir()
        self.assertEqual(m.main('authorize-once')['status'], 'RESERVATION_INCOMPLETE')
        m.host.save(self.job / 'reservation.json', {
            'session': m.SESSION, 'scope': 'ONE_PROVIDER_CHECK', 'at': '2026-12-28T10:05:00-05:00',
            'admin': 'c' * 40, 'offline_result': m.host.digest(m.PIN)})
        with self.assertRaisesRegex(ValueError, 'RESERVATION_MISMATCH'):
            m.main('authorize-once')
        self.assertFalse(self.launches())


if __name__ == '__main__':
    unittest.main()
