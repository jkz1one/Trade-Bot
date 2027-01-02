#!/usr/bin/env python3
"""Local configuration and path observations only. No login or provider operation."""

import importlib.util
import ipaddress
import json
import os
import platform
import re
import subprocess
from datetime import UTC, datetime
from pathlib import Path

spec = importlib.util.spec_from_file_location('connected_review', Path(__file__).with_name('connected-session-host.py'))
connected = importlib.util.module_from_spec(spec)
spec.loader.exec_module(connected)

FIXED_NOBLE = '26.2-0ubuntu1~24.04.3'
ERRORS = (OSError, ValueError, RuntimeError, subprocess.SubprocessError)


def local(*argv):
    # Discard diagnostics and never send subprocess text to the caller's terminal.
    return subprocess.run(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          env={'LC_ALL': 'C', 'PATH': '/usr/sbin:/usr/bin:/sbin:/bin'},
                          check=True, text=True, timeout=5).stdout.strip()


def package():
    system = platform.freedesktop_os_release()
    if (system.get('ID'), system.get('VERSION_ID')) != ('ubuntu', '24.04'):
        return 'RELEASE_REVIEW'
    state, version = local('/usr/bin/dpkg-query', '-W', '-f=${Status}|${Version}', 'cloud-init').split('|')
    if (state not in ('install ok installed', 'hold ok installed')
            or not re.fullmatch(r'[0-9][0-9A-Za-z~.+:-]*', version)):
        return 'PACKAGE_REVIEW'
    local('/usr/bin/dpkg', '--compare-versions', version, 'ge', FIXED_NOBLE)
    return 'FIXED_VERSION_OR_LATER'


def password():
    fields = local('/usr/bin/passwd', '-S', 'root').split()
    return 'LOCKED' if fields[:2] == ['root', 'L'] else 'REVIEW'


def ssh():
    value = os.environ.get('SSH_CONNECTION', '')
    if not value:
        return 'CONNECTION_CONTEXT_MISSING'
    client, remote_port, server, port = value.split()
    if any(not re.fullmatch('[0-9]{1,5}', p) or not 0 < int(p) <= 65535 for p in (remote_port, port)):
        return 'CONNECTION_CONTEXT_INVALID'
    if '%' in client + server:
        return 'CONNECTION_CONTEXT_INVALID'
    peer, address = ipaddress.ip_address(client), ipaddress.ip_address(server)
    if peer.version != address.version:
        return 'CONNECTION_CONTEXT_INVALID'
    context = f'user=root,addr={peer},host={peer},laddr={address},lport={int(port)}'
    options = local('/usr/sbin/sshd', '-T', '-C', context)
    expected = {'passwordauthentication': 'no', 'kbdinteractiveauthentication': 'no',
                'pubkeyauthentication': 'yes', 'usedns': 'no'}
    observed = {}
    for line in options.splitlines():
        name, _, setting = line.partition(' ')
        if name in expected:
            if name in observed:
                return 'AMBIGUOUS'
            observed[name] = setting.strip()
    if observed.get('usedns') == 'yes':
        return 'HOSTNAME_REVIEW'
    return 'ADDRESS_POLICY_MATCHED' if observed == expected else 'REVIEW'


def staging(directory, *names):
    connected.private(directory, True)
    for name in names:
        connected.private(directory / name)
    return 'PRIVATE_PATHS'


def review():
    result = {'scope': 'LOCAL_CONFIGURATION_ONLY', 'observed_at': datetime.now(UTC).isoformat(),
              'status': 'REVIEW_REQUIRED', 'provider_calls': 0, 'staged_provider_credentials_read': False,
              'connected_authorized': False, 'daily_paper_resumed': False, 'live_enabled': False}
    if os.geteuid() != 0:
        return dict(result, reason='ROOT_OPERATOR_REQUIRED')
    checks = (
        ('cloud_init', package, 'FIXED_VERSION_OR_LATER'),
        ('root_password', password, 'LOCKED'),
        ('ssh_connection', ssh, 'ADDRESS_POLICY_MATCHED'),
        ('market_read', lambda: staging(connected.AUTH, 'robinhood-oauth.json', 'discovery.json'), 'PRIVATE_PATHS'),
        ('model', lambda: staging(connected.PROFILE_HOME, 'model_key'), 'PRIVATE_PATHS'),
        ('configuration', lambda: staging(connected.STATE / 'config', 'policy.json', 'schemas.json',
                                          'runtime.json', 'manifest.json'), 'PRIVATE_PATHS'),
    )
    for name, observe, _ in checks:
        try:
            result[name] = observe()
        except ERRORS:
            result[name] = 'UNVERIFIED'
    if all(result[name] == expected for name, _, expected in checks):
        result['status'] = 'LOCAL_CHECKS_MATCHED'
    return result


if __name__ == '__main__':
    observation = review()
    print(json.dumps(observation, indent=2))
    raise SystemExit(0 if observation['status'] == 'LOCAL_CHECKS_MATCHED' else 1)
