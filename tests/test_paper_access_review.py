"""Read-only host projections with simulated system responses and disposable files."""

import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location('access_review',
    Path(__file__).resolve().parents[1] / 'scripts/paper-access-review.py')
review = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(review)

CONTEXT = '192.0.2.11 54000 192.0.2.22 22'
POLICY = ('passwordauthentication no\nkbdinteractiveauthentication no\n'
          'pubkeyauthentication yes\nusedns no\nbanner /private/DO_NOT_PRINT')
VERSION = 'install ok installed|26.2-0ubuntu1~24.04.3'


class AccessReview(unittest.TestCase):
    def setUp(self):
        self.invocations = []
        self.policy = POLICY
        self.package = VERSION
        self.password = 'root L 2014-04-16 0 99999 7 -1'
        self.enterContext(patch.dict(os.environ, SSH_CONNECTION=CONTEXT))
        self.enterContext(patch.object(review.os, 'geteuid', return_value=0))
        self.enterContext(patch.object(review.platform, 'freedesktop_os_release',
                                       return_value={'ID': 'ubuntu', 'VERSION_ID': '24.04'}))
        self.private = self.enterContext(patch.object(review.connected, 'private'))
        self.enterContext(patch.object(review.subprocess, 'run', side_effect=self.respond))

    def respond(self, args, **kw):
        self.invocations.append(args)
        self.assertEqual(kw['timeout'], 5)
        self.assertEqual(kw['stderr'], subprocess.DEVNULL)
        self.assertEqual(kw['stdin'], subprocess.DEVNULL)
        self.assertTrue(kw['check'])
        self.assertNotIn('SSH_CONNECTION', kw['env'])
        self.assertNotIn('shell', kw)
        if args[0] == '/usr/sbin/sshd':
            self.assertEqual(args[1:3], ('-T', '-C'))
            self.assertEqual(len(args), 4)
            answer = self.policy
        elif args[0] == '/usr/bin/passwd':
            self.assertEqual(args[1:], ('-S', 'root'))
            answer = self.password
        elif args[0] == '/usr/bin/dpkg-query':
            self.assertEqual(args[1:], ('-W', '-f=${Status}|${Version}', 'cloud-init'))
            answer = self.package
        else:
            self.assertEqual(args, ('/usr/bin/dpkg', '--compare-versions', '26.2-0ubuntu1~24.04.3',
                                    'ge', '26.2-0ubuntu1~24.04.3'))
            answer = ''
        return subprocess.CompletedProcess(args, 0, stdout=answer)

    def observe(self):
        with patch.object(Path, 'open', side_effect=AssertionError('Unexpected file read')):
            result = review.review()
        encoded = json.dumps(result)
        for hidden in ['192.0.2.', '2001:db8', 'DO_NOT_PRINT', '2014-04-16', '/etc/', 'oauth.json', 'model_key']:
            self.assertNotIn(hidden, encoded)
        self.assertEqual(result['provider_calls'], 0)
        for key in ('live_enabled', 'daily_paper_resumed', 'connected_authorized', 'staged_provider_credentials_read'):
            self.assertIs(result[key], False)
        return result

    def test_matching_observation_does_not_authorize_access(self):
        result = self.observe()
        self.assertEqual(result['status'], 'LOCAL_CHECKS_MATCHED')
        self.assertEqual(len(self.invocations), 4)
        self.assertEqual(self.invocations[-1][-1],
                         'user=root,addr=192.0.2.11,host=192.0.2.11,laddr=192.0.2.22,lport=22')
        self.assertEqual(self.private.call_count, 10)
        self.private.assert_any_call(review.connected.AUTH / 'robinhood-oauth.json')
        self.private.assert_any_call(review.connected.PROFILE_HOME / 'model_key')

    def test_ipv6(self):
        with patch.dict(os.environ, SSH_CONNECTION='2001:db8::1 4444 2001:db8::2 2222'):
            self.assertEqual(self.observe()['ssh_connection'], 'ADDRESS_POLICY_MATCHED')
        self.assertEqual(self.invocations[-1][-1],
                         'user=root,addr=2001:db8::1,host=2001:db8::1,laddr=2001:db8::2,lport=2222')

    def test_unusable_connection_does_not_fall_back_to_global_config(self):
        for value in ('', 'unavailable', '192.0.2.1 4 ::1 22', 'x,user=guest 1 192.0.2.1 22',
                      '::1 0 ::1 22', '::1 333 ::2 65536', 'fe80::1%eth0 33 fe80::2 22'):
            with self.subTest(value=value), patch.dict(os.environ, SSH_CONNECTION=value):
                self.assertEqual(self.observe()['status'], 'REVIEW_REQUIRED')
        self.assertFalse(any(c[0].endswith('sshd') for c in self.invocations))

    def test_missing_ambiguous_or_changed_ssh_option(self):
        for policy in ('', POLICY.replace('usedns no', 'usedns yes'),
                       POLICY.replace('pubkeyauthentication yes', 'pubkeyauthentication no'),
                       POLICY.replace('passwordauthentication no', 'passwordauthentication yes'),
                       POLICY.replace('kbdinteractiveauthentication no', 'kbdinteractiveauthentication yes'),
                       POLICY + '\npasswordauthentication yes'):
            with self.subTest(policy=policy):
                self.policy = policy
                self.assertEqual(self.observe()['status'], 'REVIEW_REQUIRED')

    def test_unavailable_or_changed_password_status(self):
        for self.password in ('root P', 'root NP', 'nobody L', ''):
            self.assertEqual(self.observe()['status'], 'REVIEW_REQUIRED')

    def test_package_not_installed(self):
        self.package = 'deinstall ok config-files|26.2-0ubuntu1~24.04.3'
        self.assertEqual(self.observe()['cloud_init'], 'PACKAGE_REVIEW')

    def test_wrong_distribution(self):
        with patch.object(review.platform, 'freedesktop_os_release', return_value={'ID': 'ubuntu', 'VERSION_ID': '22.04'}):
            self.assertEqual(self.observe()['cloud_init'], 'RELEASE_REVIEW')

    def test_timeout_or_nonzero_never_prints_diagnostics(self):
        for exc in (subprocess.TimeoutExpired('DO_NOT_PRINT', 5),
                    subprocess.CalledProcessError(1, 'DO_NOT_PRINT'), OSError('DO_NOT_PRINT')):
            with patch.object(review.subprocess, 'run', side_effect=exc):
                result = self.observe()
                self.assertEqual(result['status'], 'REVIEW_REQUIRED')
                self.assertEqual(result['cloud_init'], 'UNVERIFIED')
                self.assertEqual(result['ssh_connection'], 'UNVERIFIED')

    def test_each_missing_or_nonprivate_path_blocks(self):
        for index in range(10):
            self.private.side_effect = [None] * index + [ValueError('DO_NOT_PRINT')] + [None] * 10
            self.assertEqual(self.observe()['status'], 'REVIEW_REQUIRED')

    def test_nonroot_does_no_work(self):
        with patch.object(review.os, 'geteuid', return_value=1000):
            self.assertEqual(self.observe()['reason'], 'ROOT_OPERATOR_REQUIRED')
        self.assertFalse(self.invocations)
        self.private.assert_not_called()


class PathSafety(unittest.TestCase):
    def test_real_path_validator_rejects_symlink_and_nonprivate_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            path = root / 'fixture'
            path.touch()
            path.chmod(0o644)
            (root / 'alias').symlink_to(path)
            with self.assertRaises(ValueError):
                review.connected.private(path)
            path.chmod(0o600)
            with self.assertRaises(ValueError):
                review.connected.private(root / 'alias')


if __name__ == '__main__':
    unittest.main()
