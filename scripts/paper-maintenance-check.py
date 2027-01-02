#!/usr/bin/env python3
"""Install one finite-job needrestart rule and exercise a disposable systemd job.

No update timer, Docker daemon, trading service, account or deployment is changed.
The probe proves service termination/receipt handling, not a trading lifecycle.
"""

import argparse
import hashlib
import importlib.util
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = Path('/etc/needrestart/conf.d/trade-bot-qualification.conf')
MAIN_CONFIG = Path('/etc/needrestart/needrestart.conf')
POLICY = b'''# Finite qualification controllers exit within their existing RuntimeMaxSec.
# Defer their library restart until they exit; leave production and updates alone.
$nrconf{override_rc}{qr(^trade-bot-(?:candidate|preflight|provider|release-gate)-[a-z0-9_]{8}\\.service$)} = 0;
'''
PROTECTED = tuple('trade-bot-' + name + '-a1b2c3_4.service'
                  for name in ('candidate', 'preflight', 'provider', 'release-gate'))
UNAFFECTED = ('docker.service', 'containerd.service', 'ssh.service', 'apt-daily-upgrade.service',
              'trade-bot-paper-runtime.service', 'trade-bot-paper-control.service',
              'trade-bot-candidate-production.service', 'trade-bot-candidate-a1b2c3_4.timer')
PERL_CHECK = r'''use strict; use warnings; use JSON::PP;
our %nrconf;
my $file = shift; my $loaded = do $file;
die "CONFIG_LOAD_FAILED" unless defined($loaded) && !$@;
my @rules = keys %{$nrconf{override_rc}};
die "EXACT_RULE_REQUIRED" unless @rules == 1 && $nrconf{override_rc}{$rules[0]} == 0;
my %selection;
for my $unit (@ARGV) { $selection{$unit} = $unit =~ $rules[0] ? 0 : 1; }
print JSON::PP->new->canonical->encode(\%selection);
'''
PERL_EFFECTIVE = r'''use strict; use warnings; use JSON::PP;
our %nrconf = (verbosity => 1, override_rc => {});
our $LOGPREF = '[paper-maintenance]';
# Newer configs call this around drop-ins. With no -q/-v CLI options,
# upstream's function changes nothing; logging never selects services.
sub set_verbosity {}
my $file = shift; my $loaded = do $file;
die "CONFIG_LOAD_FAILED" unless defined($loaded) && !$@;
my %matches;
for my $unit (@ARGV) {
    $matches{$unit} = [map { $nrconf{override_rc}{$_} ? 1 : 0 }
                       grep { $unit =~ $_ } sort keys %{$nrconf{override_rc}}];
}
print JSON::PP->new->canonical->encode(\%matches);
'''


def candidate():
    spec = importlib.util.spec_from_file_location('maintenance_candidate',
                                                ROOT / 'scripts/paper-candidate-check.py')
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def safe_path(path, *, directory=False):
    info = path.lstat()
    if (path.resolve() != path or info.st_uid != 0 or stat.S_IMODE(info.st_mode) & 0o022
            or not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode))):
        raise ValueError('ROOT_OWNED_CANONICAL_POLICY_PATH_REQUIRED')


def verify_policy(path):
    safe_path(path)
    if path.read_bytes() != POLICY:
        raise ValueError('EXISTING_POLICY_DIFFERS_NO_OVERWRITE')
    result = subprocess.run(['perl', '-e', PERL_CHECK, str(path), *PROTECTED, *UNAFFECTED],
                            capture_output=True, text=True, timeout=5, check=True)
    expected = {**dict.fromkeys(PROTECTED, 0), **dict.fromkeys(UNAFFECTED, 1)}
    if json.loads(result.stdout) != expected:
        raise ValueError('FINITE_JOB_POLICY_SCOPE_CHANGED')
    return {'sha256': hashlib.sha256(POLICY).hexdigest(), 'selection': expected}


def install_policy():
    safe_path(CONFIG.parent, directory=True)
    if CONFIG.exists() or CONFIG.is_symlink():
        return verify_policy(CONFIG)
    fd, temporary = tempfile.mkstemp(prefix='.trade-bot-', dir=CONFIG.parent)
    path = Path(temporary)
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(POLICY)
            stream.flush()
            os.fchmod(stream.fileno(), 0o644)
            os.fsync(stream.fileno())
        verified = verify_policy(path)
        try:
            os.link(path, CONFIG)  # Atomic create; never replace another operator's file.
        except FileExistsError:
            return verify_policy(CONFIG)
        directory = os.open(CONFIG.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        return verified
    finally:
        path.unlink()


def effective_rules():
    # Evaluate the host's normal configuration entry point, not needrestart's
    # process scanner/restart command. Reject unsafe config files before Perl.
    safe_path(MAIN_CONFIG.parent, directory=True)
    safe_path(MAIN_CONFIG)
    safe_path(CONFIG.parent, directory=True)
    for path in CONFIG.parent.glob('*.conf'):
        safe_path(path)
    result = subprocess.run(['perl', '-e', PERL_EFFECTIVE, str(MAIN_CONFIG), *PROTECTED, *UNAFFECTED],
                            capture_output=True, text=True, timeout=5, check=True)
    return json.loads(result.stdout)


def probe_worker(output):
    check = candidate()
    safe_path(output, directory=True)
    previous = check.install_signal_handlers()
    result = {'status': 'READY', 'live_enabled': False}
    check.host.save(output / 'probe.json', result)
    try:
        # systemd RuntimeMaxSec=5 must deliver TERM before this fallback ends.
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            time.sleep(.1)
        result = {'status': 'FAILED', 'reason': 'SERVICE_TERM_NOT_RECEIVED'}
    except KeyboardInterrupt as exc:
        result = check.controller_failure(exc)
    finally:
        try:
            check.host.save(output / 'probe.json', result | {'live_enabled': False})
        finally:
            check.restore_signal_handlers(previous)
    return result


def prepare(checkout):
    if os.geteuid() != 0:
        raise ValueError('ROOT_HOST_OPERATOR_REQUIRED')
    check = candidate()
    release = check.source_identity(ROOT)
    check.host.idle(checkout.resolve(strict=True))
    active = check.host.command(['systemctl', 'show', '--property=ActiveState', '--value',
                                 'apt-daily-upgrade.service'])
    if active not in ('inactive', 'failed'):
        raise ValueError('PACKAGE_MAINTENANCE_ACTIVE')
    version = check.host.command(['dpkg-query', '-W', '-f=${Version}', 'needrestart'])
    before = effective_rules()
    policy = install_policy()
    after = effective_rules()
    if (any(not after.get(unit) or any(after[unit]) for unit in PROTECTED)
            or any(before.get(unit) != after.get(unit) for unit in UNAFFECTED)):
        raise ValueError('FINITE_JOB_POLICY_NOT_EFFECTIVE')
    check.host.EVIDENCE.mkdir(mode=0o700, parents=True, exist_ok=True)
    safe_path(check.host.EVIDENCE, directory=True)
    output = Path(tempfile.mkdtemp(prefix='trade-bot-maintenance-check-', dir=check.host.EVIDENCE))
    unit = 'trade-bot-candidate-' + output.name.rsplit('-', 1)[-1] + '.service'
    record = {'status': 'RUNNING', 'helper_release': release, 'policy': policy,
              'needrestart_version': version, 'effective_policy_verified': True,
              'unit': unit, 'evidence_directory': str(output),
              'live_enabled': False, 'trading_ready': False, 'updates_disabled': False}
    check.host.save(output / 'check.json', record)
    try:
        process = subprocess.run(['systemd-run', '--quiet', '--wait', '--collect', '--unit=' + unit,
            '--property=Type=exec', '--property=Restart=no', '--property=RuntimeMaxSec=5',
            '--property=TimeoutStopSec=5', '--property=UMask=0077',
            '--property=StandardOutput=append:' + str(output / 'probe.log'),
            '--property=StandardError=inherit', '--expand-environment=no',
            sys.executable, '-I', str(Path(__file__).resolve()), 'probe-worker', '--evidence', str(output)],
            capture_output=True, text=True, timeout=25, check=False)
        # A deliberate RuntimeMaxSec expiry may produce a nonzero systemd exit.
        # Only the child's persisted, exact signal receipt establishes the probe.
        receipt = json.loads((output / 'probe.json').read_text())
        record.update(systemd_run_exit_code=process.returncode, probe=receipt)
        if receipt.get('status') != 'INTERRUPTED' or receipt.get('reason') != 'CONTROLLER_SIGNAL:SIGTERM':
            raise ValueError('SERVICE_INTERRUPTION_PROBE_FAILED')
        if verify_policy(CONFIG) != policy:
            raise ValueError('POLICY_CHANGED_DURING_PROBE')
        if effective_rules() != after:
            raise ValueError('EFFECTIVE_POLICY_CHANGED_DURING_PROBE')
        record['status'] = 'MAINTENANCE_CHECK_PASSED'
    except BaseException as exc:
        record.update(check.controller_failure(exc, allow_reason=True))
    finally:
        check.host.save(output / 'check.json', record)
    return record


def exit_code(operation, value):
    expected = 'MAINTENANCE_CHECK_PASSED' if operation == 'prepare' else 'INTERRUPTED'
    return 0 if value.get('status') == expected else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    sub.add_parser('prepare').add_argument('--checkout', type=Path, required=True)
    sub.add_parser('probe-worker').add_argument('--evidence', type=Path, required=True)
    args = parser.parse_args()
    value = prepare(args.checkout) if args.operation == 'prepare' else probe_worker(args.evidence)
    print(json.dumps(value, indent=2))
    raise SystemExit(exit_code(args.operation, value))
