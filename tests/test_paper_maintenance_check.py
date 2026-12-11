"""Scoped host maintenance policy and bounded, disposable termination probe."""

import importlib.util
import json
import os
import signal
import subprocess
from pathlib import Path

import pytest


spec = importlib.util.spec_from_file_location('maintenance_check', Path(__file__).resolve().parents[1] /
                                            'scripts/paper-maintenance-check.py')
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)
RELEASE = 'a' * 40


@pytest.fixture
def policy(tmp_path, monkeypatch):
    if os.geteuid() != 0:
        pytest.skip('Use an isolated root user namespace for root-owned policy paths')
    config_dir = tmp_path / 'needrestart'
    dropins = config_dir / 'conf.d'
    dropins.mkdir(parents=True)
    config = dropins / 'trade-bot-qualification.conf'
    main = config_dir / 'needrestart.conf'
    main.write_text("$nrconf{override_rc} = { qr(^docker\\.service$) => 1 };\n"
                    + "for my $cfg (glob q(" + str(dropins / '*.conf') + ")) {\n"
                    + "    do $cfg; die $@ if $@;\n}\n1;\n")
    monkeypatch.setattr(check, 'CONFIG', config)
    monkeypatch.setattr(check, 'MAIN_CONFIG', main)
    return config, main


def test_real_perl_rule_protects_only_finite_services_and_install_is_idempotent(policy):
    config, _ = policy
    before = check.effective_rules()
    first = check.install_policy()
    inode = config.stat().st_ino
    assert check.install_policy() == first
    assert config.stat().st_ino == inode
    assert config.read_bytes() == check.POLICY
    assert first['selection'] == {**dict.fromkeys(check.PROTECTED, 0), **dict.fromkeys(check.UNAFFECTED, 1)}
    after = check.effective_rules()
    assert all(after[name] == [0] for name in check.PROTECTED)
    assert all(after[name] == before[name] for name in check.UNAFFECTED)
    assert list(config.parent.iterdir()) == [config]


def test_effective_config_accepts_normal_verbosity_hooks(policy):
    config, main = policy
    original = main.read_text()
    main.write_text("set_verbosity(0);\n" + original + "set_verbosity($nrconf{verbosity});\n1;\n")
    check.install_policy()
    after = check.effective_rules()
    assert all(after[name] == [0] for name in check.PROTECTED)
    assert config.read_bytes() == check.POLICY


@pytest.mark.parametrize('unsafe', ['different', 'symlink', 'group-write', 'directory'])
def test_existing_operator_policy_is_never_replaced_or_followed(policy, unsafe):
    config, _ = policy
    if unsafe == 'symlink':
        target = config.parent / 'existing-policy'
        target.write_bytes(check.POLICY)
        config.symlink_to(target)
    elif unsafe == 'directory':
        config.mkdir()
    else:
        config.write_bytes(b'# operator-owned policy\n' if unsafe == 'different' else check.POLICY)
        if unsafe == 'group-write':
            config.chmod(0o664)
    original = config.lstat()
    with pytest.raises(ValueError):
        check.install_policy()
    assert config.lstat() == original
    if unsafe == 'different':
        assert config.read_bytes() == b'# operator-owned policy\n'
    if unsafe == 'symlink':
        assert target.read_bytes() == check.POLICY and config.is_symlink()


def test_unsafe_main_or_dropin_is_rejected_before_perl_execution(policy, monkeypatch):
    config, main = policy
    invocations = []
    monkeypatch.setattr(check.subprocess, 'run', lambda *a, **k: invocations.append(a))
    main.chmod(0o666)
    with pytest.raises(ValueError, match='ROOT_OWNED_CANONICAL'):
        check.effective_rules()
    main.chmod(0o644)
    config.write_bytes(check.POLICY)
    config.chmod(0o666)
    with pytest.raises(ValueError, match='ROOT_OWNED_CANONICAL'):
        check.effective_rules()
    assert invocations == []


@pytest.fixture
def host(policy, tmp_path, monkeypatch):
    candidate = check.candidate()
    monkeypatch.setattr(check, 'candidate', lambda: candidate)
    monkeypatch.setattr(candidate, 'source_identity', lambda _: RELEASE)
    monkeypatch.setattr(candidate.host, 'EVIDENCE', tmp_path / 'evidence')
    calls = []
    monkeypatch.setattr(candidate.host, 'idle', lambda path: calls.append(('idle', path)))

    def command(args):
        calls.append(tuple(args))
        if args[0] == 'systemctl':
            return 'inactive'
        if args[0] == 'dpkg-query':
            return '3.6-test'
        raise AssertionError('Unexpected host command: ' + repr(args))

    monkeypatch.setattr(candidate.host, 'command', command)
    return candidate, calls


def test_active_maintenance_blocks_before_policy_install_or_probe(policy, host, tmp_path, monkeypatch):
    candidate, calls = host
    monkeypatch.setattr(candidate.host, 'command', lambda _: 'activating')
    monkeypatch.setattr(check.subprocess, 'run', lambda *a, **k: calls.append('unexpected-process'))
    with pytest.raises(ValueError, match='PACKAGE_MAINTENANCE_ACTIVE'):
        check.prepare(tmp_path)
    assert not policy[0].exists()
    assert not candidate.host.EVIDENCE.exists()
    assert calls == [('idle', tmp_path)]


@pytest.mark.parametrize('broken', ['missing-include', 'conflicting-rule'])
def test_ineffective_host_policy_blocks_before_any_probe(policy, host, tmp_path, monkeypatch, broken):
    config, main = policy
    candidate, _ = host
    if broken == 'missing-include':
        main.write_text('1;\n')
    else:
        (config.parent / 'conflicting.conf').write_text(
            '$nrconf{override_rc}{qr(^trade-bot-.*)} = 1;\n')
    original_run = check.subprocess.run
    processes = []

    def run(args, **kwargs):
        processes.append(args[0])
        assert args[0] == 'perl'
        return original_run(args, **kwargs)

    monkeypatch.setattr(check.subprocess, 'run', run)
    with pytest.raises(ValueError, match='FINITE_JOB_POLICY_NOT_EFFECTIVE'):
        check.prepare(tmp_path)
    assert processes and not candidate.host.EVIDENCE.exists()
    assert config.read_bytes() == check.POLICY


@pytest.mark.parametrize('receipt', [
    {'status': 'INTERRUPTED', 'reason': 'CONTROLLER_SIGNAL:SIGTERM', 'live_enabled': False},
    {'status': 'INTERRUPTED', 'reason': 'CONTROLLER_SIGNAL:SIGINT', 'live_enabled': False},
    {'status': 'READY', 'live_enabled': False},
    None,
])
def test_bounded_probe_requires_persisted_term_receipt_even_if_service_command_succeeds(
        policy, host, tmp_path, monkeypatch, receipt):
    candidate, calls = host
    original_run = check.subprocess.run
    launches = []

    def run(args, **kwargs):
        if args[0] == 'perl':
            return original_run(args, **kwargs)
        assert args[0] == 'systemd-run'
        launches.append(args)
        assert '--wait' in args and '--collect' in args
        assert '--property=Restart=no' in args
        assert '--property=RuntimeMaxSec=5' in args and '--property=TimeoutStopSec=5' in args
        assert '--property=Type=exec' in args and '--expand-environment=no' in args
        assert kwargs['timeout'] == 25 and kwargs['check'] is False
        assert args[-3:-1] == ['probe-worker', '--evidence']
        output = Path(args[-1])
        saved = json.loads((output / 'check.json').read_text())
        assert saved['status'] == 'RUNNING' and saved['helper_release'] == RELEASE
        if receipt is not None:
            candidate.host.save(output / 'probe.json', receipt)
        # A timeout-generated nonzero unit result is expected on success; an
        # exit-zero command without the receipt is insufficient proof.
        return subprocess.CompletedProcess(args, 1 if receipt and receipt.get('reason', '').endswith('SIGTERM') else 0)

    monkeypatch.setattr(check.subprocess, 'run', run)
    result = check.prepare(tmp_path)
    expected = 'MAINTENANCE_CHECK_PASSED' if receipt and receipt.get('reason', '').endswith('SIGTERM') else 'FAILED'
    assert result['status'] == expected
    assert len(launches) == 1
    assert not result['live_enabled'] and not result['trading_ready'] and not result['updates_disabled']
    assert result['effective_policy_verified'] is True
    assert json.loads((Path(result['evidence_directory']) / 'check.json').read_text()) == result
    assert not any(isinstance(call, tuple) and call[0] in ('docker', 'apt', 'systemd-run') for call in calls)


def test_policy_changed_while_probe_runs_cannot_pass(policy, host, tmp_path, monkeypatch):
    candidate, _ = host
    original_run = check.subprocess.run

    def run(args, **kwargs):
        if args[0] == 'perl':
            return original_run(args, **kwargs)
        assert args[0] == 'systemd-run'
        candidate.host.save(Path(args[-1]) / 'probe.json',
                            {'status': 'INTERRUPTED', 'reason': 'CONTROLLER_SIGNAL:SIGTERM'})
        policy[0].write_bytes(check.POLICY + b'# concurrent operator edit\n')
        return subprocess.CompletedProcess(args, 1)

    monkeypatch.setattr(check.subprocess, 'run', run)
    result = check.prepare(tmp_path)
    assert result['status'] == 'FAILED'
    assert result['reason'] == 'EXISTING_POLICY_DIFFERS_NO_OVERWRITE'
    assert policy[0].read_bytes().endswith(b'# concurrent operator edit\n')


def test_new_conflicting_dropin_while_probe_runs_cannot_pass(policy, host, tmp_path, monkeypatch):
    candidate, _ = host
    original_run = check.subprocess.run

    def run(args, **kwargs):
        if args[0] == 'perl':
            return original_run(args, **kwargs)
        assert args[0] == 'systemd-run'
        candidate.host.save(Path(args[-1]) / 'probe.json',
                            {'status': 'INTERRUPTED', 'reason': 'CONTROLLER_SIGNAL:SIGTERM'})
        (policy[0].parent / 'new-conflict.conf').write_text(
            '$nrconf{override_rc}{qr(^trade-bot-.*)} = 1;\n')
        return subprocess.CompletedProcess(args, 1)

    monkeypatch.setattr(check.subprocess, 'run', run)
    result = check.prepare(tmp_path)
    assert result['status'] == 'FAILED'
    assert result['reason'] == 'EFFECTIVE_POLICY_CHANGED_DURING_PROBE'
    assert policy[0].read_bytes() == check.POLICY


@pytest.mark.parametrize('exception,expected', [
    (subprocess.TimeoutExpired(['systemd-run'], 25), 'FAILED'),
    (KeyboardInterrupt(), 'INTERRUPTED'),
])
def test_probe_launcher_failure_or_interruption_is_retained(policy, host, tmp_path, monkeypatch,
                                                           exception, expected):
    original_run = check.subprocess.run

    def run(args, **kwargs):
        if args[0] == 'perl':
            return original_run(args, **kwargs)
        assert args[0] == 'systemd-run'
        raise exception

    monkeypatch.setattr(check.subprocess, 'run', run)
    result = check.prepare(tmp_path)
    assert result['status'] == expected and result['error_class'] == type(exception).__name__
    assert json.loads((Path(result['evidence_directory']) / 'check.json').read_text()) == result
    assert check.exit_code('prepare', result) == 1


@pytest.mark.parametrize('operation,status,expected', [
    ('prepare', 'MAINTENANCE_CHECK_PASSED', 0),
    ('prepare', 'INTERRUPTED', 1),
    ('prepare', 'FAILED', 1),
    ('prepare', 'READY', 1),
    ('probe-worker', 'INTERRUPTED', 0),
    ('probe-worker', 'FAILED', 1),
    ('probe-worker', 'MAINTENANCE_CHECK_PASSED', 1),
])
def test_exit_status_never_allows_candidate_launch_after_interrupted_prepare(operation, status, expected):
    assert check.exit_code(operation, {'status': status}) == expected


def test_real_term_signal_is_saved_and_previous_handlers_are_restored(policy, host, tmp_path, monkeypatch):
    _, _calls = host
    output = tmp_path / 'probe'
    output.mkdir()
    previous = {n: signal.getsignal(n) for n in (signal.SIGTERM, signal.SIGINT)}

    def send_term(_):
        assert json.loads((output / 'probe.json').read_text())['status'] == 'READY'
        os.kill(os.getpid(), signal.SIGTERM)

    monkeypatch.setattr(check.time, 'sleep', send_term)
    result = check.probe_worker(output)
    assert result['status'] == 'INTERRUPTED' and result['reason'] == 'CONTROLLER_SIGNAL:SIGTERM'
    assert {n: signal.getsignal(n) for n in previous} == previous
    assert json.loads((output / 'probe.json').read_text()) == result | {'live_enabled': False}


def test_probe_cannot_pass_without_a_signal(policy, host, tmp_path, monkeypatch):
    output = tmp_path / 'probe'
    output.mkdir()
    times = iter([0, 13])
    monkeypatch.setattr(check.time, 'monotonic', lambda: next(times))
    result = check.probe_worker(output)
    assert result == {'status': 'FAILED', 'reason': 'SERVICE_TERM_NOT_RECEIVED'}
    assert json.loads((output / 'probe.json').read_text()) == result | {'live_enabled': False}


@pytest.mark.parametrize('modern', [False, True])
def test_packaged_config_eval_loop_with_no_explicit_return(policy, modern):
    config, main = policy
    hook = 'set_verbosity;\n' if modern else ''
    main.write_text("$nrconf{override_rc} = {};\n" + hook
        + "if (-d q(" + str(config.parent) + ")) {\n"
        + "foreach my $fn (sort <" + str(config.parent / '*.conf') + ">) {\n"
        + "eval do { local(@ARGV, $/) = $fn; <> }; die $@ if $@;\n" + hook + "}\n}\n")
    assert all(check.effective_rules()[name] == [] for name in check.PROTECTED)
    check.install_policy()
    assert all(check.effective_rules()[name] == [0] for name in check.PROTECTED)


def test_non_numeric_truthy_override_cannot_be_misread_as_zero(policy):
    config, _ = policy
    check.install_policy()
    (config.parent / 'conflicting.conf').write_text('$nrconf{override_rc}{qr(^trade-bot-)} = "yes";\n')
    assert all(1 in check.effective_rules()[name] for name in check.PROTECTED)
