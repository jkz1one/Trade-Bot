"""Stopped R3 only. Exercise real monitoring/SQLite and simulated container boundaries."""

import copy
import importlib.util
import json
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_paper_verifier_check import check, stopped  # noqa: F401 -- shared fixture


def module(name):
    spec = importlib.util.spec_from_file_location(name, check.ROOT / 'scripts' / (name + '.py'))
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


probe = module('paper-accounting-probe')
runner = module('paper-stopped-accounting')
host = check.host
gate = check.follow.gate


@pytest.mark.parametrize('case', ['flat', 'positions', 'fills', 'empty', 'validation', 'interrupt', 'deadline'])
def test_observe_first_read_and_never_promote_warm_control(tmp_path, monkeypatch, case):
    monkeypatch.syspath_prepend(str(check.ROOT))
    monkeypatch.setattr(probe, 'PROOF', check.ROOT / 'scripts/paper-soak-proof.py')
    path = tmp_path / 'journal'
    path.touch()
    activity = {'status': 'VERIFIED', 'completed_round_trips': 6}
    calls = []
    ticks = iter([0, 2.01, 3, 3.4])
    monkeypatch.setattr(probe, 'time', SimpleNamespace(monotonic=lambda: next(ticks), thread_time=lambda: 1.0))

    def report():
        calls.append(1)
        try:
            if case == 'empty':
                return {'status': 'EMPTY'}
            if case == 'validation':
                raise ValueError('private text')
            if case == 'interrupt' and len(calls) == 1:
                with closing(sqlite3.connect(':memory:')) as db:
                    db.set_progress_handler(lambda: 1, 1)
                    db.execute('SELECT 1').fetchone()
            if case == 'deadline' and len(calls) == 1:
                raise ValueError('Database identity/deadline changed')
            return {'status': 'OK', 'accounting': 'VERIFIED', 'positions': ['private'] if case == 'positions' else [],
                    'fill_count': 11 if case == 'fills' else 12}
        except (sqlite3.Error, ValueError):
            return {'status': 'UNAVAILABLE'}

    def reconstruct():
        view = report()
        if view.get('accounting') != 'VERIFIED' or view['positions'] or view['fill_count'] != 12:
            raise ValueError('ACTIVITY_FLAT_ACCOUNTING_REQUIRED')
        return activity

    sample = probe.experiment(reconstruct, report.__code__, path)
    assert 'private' not in json.dumps(sample)
    assert sys.monitoring.get_tool(3) is None
    first = sample['first']
    assert first['seconds'] == 2.01 and first['calls'] == 1 and first['same_file']
    if case == 'flat':
        runner.require_match(sample, activity, {})
        assert first['verified'] and first['positions'] == 0 and first['fills'] == 12
        return
    with pytest.raises(ValueError, match='FIRST_RECONSTRUCTION'):
        runner.require_match(sample, activity, {})
    if case in ('interrupt', 'deadline'):
        assert len(calls) == 2 and sample['warm_diagnostic_only']['activity_completed']
        assert 'activity' not in sample
        if case == 'interrupt':
            assert first['handled']['sqlite_errorname'] == 'SQLITE_INTERRUPT'
        else:
            assert first['handled']['condition'] == 'IDENTITY_OR_DEADLINE'
    else:
        assert len(calls) == 1 and 'warm_diagnostic_only' not in sample


@pytest.fixture
def experiment(stopped, monkeypatch):  # noqa: F811 -- fixture injection
    f = stopped
    prior = Path(f.pin['evidence_directory'])
    (prior / 'controller.lock').touch()
    monkeypatch.setattr(runner, 'host', host)
    monkeypatch.setattr(runner, 'check', check)
    monkeypatch.setattr(runner, 'gate', gate)
    monkeypatch.setattr(host, 'LOCK', prior.parent / 'soak.lock')
    monkeypatch.setattr(gate, 'LOCK', prior.parent / 'gate.lock')
    monkeypatch.setattr(check.follow, 'check_successor', lambda *args: None)
    monkeypatch.setattr(host, 'verify_duration_prerequisites', lambda receipt: None)
    monkeypatch.setattr(host, 'inspect_image', lambda receipt: None)
    monkeypatch.setattr(host, 'idle', lambda checkout: None)
    monkeypatch.setattr(host.resources, 'require_capacity', lambda profile: None)
    artifact = {k: f.receipt[k] for k in gate.IDENTITY}
    monkeypatch.setattr(gate.recovery, 'pinned_runtime', lambda *args: artifact)

    f.receipt.update(checkout=f.pin['checkout'], duration_prerequisites={
        'candidate': f.pin['candidate_evidence'], 'reporting': f.pin['reporting_evidence'],
        'stages': [{'stage': 'entry-repeat', 'status': 'ENTRY_SERIES_PASSED', 'evidence_directory': str(prior)}]})
    host.save(f.output / 'host.json', f.receipt)
    f.item['State']['Error'] = ''
    summary = json.loads((f.root / 'summary.json').read_text())
    summary.update(seconds=host.SECONDS, wall_clock_soak='OBSERVED')
    host.save(f.root / 'summary.json', summary)
    progress = json.loads((f.root / 'progress.json').read_text())
    progress.update(planned_seconds=host.SECONDS, logical_cpus=2, memory_limit_bytes=2**31,
                    wall_clock_full_duration='OBSERVED', children_reaped=True, native_headroom_target_met=True,
                    first_current_report_seconds=5.1, startup_publication_waits=0, cgroup_memory=summary['cgroup_memory'])
    host.save(f.root / 'progress.json', progress)
    f.expected = {}
    check.diagnose(f.pin, f.expected)
    f.sample = {'first': {'calls': 1, 'status': 'OK', 'same_file': True, 'verified': True,
                          'positions': 0, 'fills': 12, 'seconds': 0.5, 'cpu_seconds': 0.48},
                'activity': progress['activity_evidence']}
    f.started, f.stopped = [], []
    containers = {}
    original = host.command

    def command(args):
        if args[:2] == ['docker', 'create']:
            cli = args[args.index(f.receipt['image_id']) + 1:]
            assert cli[:3] == ['-I', '-W', 'error']
            assert args[args.index('--network') + 1] == 'none' and '--read-only' in args
            assert all(args[i + 1].endswith(',readonly') for i, arg in enumerate(args) if arg == '--mount')
            item = copy.deepcopy(f.item)
            item.update(Id=str(len(containers) + 1) * 64, Name='/' + args[args.index('--name') + 1])
            item['Config']['Cmd'] = cli
            item['Mounts'][0]['RW'] = f.defect == 'writable'
            containers[item['Id']] = item
            return item['Id']
        if args[:2] == ['docker', 'stop']:
            f.stopped.append(args[-1])
            return args[-1]
        if args[:3] == ['docker', 'container', 'inspect'] and args[3] in containers:
            return json.dumps([containers[args[3]]])
        return original(args)

    def start(args, *, stdout, timeout, **kwargs):
        assert args[:3] == ['docker', 'start', '-a'] and timeout == 60
        item = containers[args[-1]]
        cli = item['Config']['Cmd']
        assert cli[3] == '-c'
        if cli[4] == Path(probe.__file__).read_text():
            f.started.append('probe')
            assert cli[5:] == [progress['terminal']['window'][k] for k in ('start', 'end')]
            if f.defect == 'timeout':
                raise subprocess.TimeoutExpired(args, 60)
            if f.defect == 'restart':
                item['RestartCount'] = 1
            if f.defect == 'input':
                (f.root / 'owner/options.db').write_bytes(b'changed')
            if f.defect == 'worker':
                f.item['RestartCount'] = 1
            stdout.write(json.dumps(f.sample).encode())
        else:
            f.started.append('cost-verifier')
            assert cli[4] == (check.ROOT / 'scripts/paper-cost-audit.py').read_text()
            terminal = progress['terminal']
            assert cli[5:] == [terminal['receipt_sha256'], terminal['window']['start'], terminal['window']['end']]
            if f.defect == 'cost-timeout':
                raise subprocess.TimeoutExpired(args, 60)
            if f.defect == 'cost-input':
                (f.root / 'owner/options.db').write_bytes(b'changed')
            if f.defect == 'fail-proof':
                stdout.write('COST_AUDIT {"calls": 66, "audit_seconds": 3.5, "hidden": "private"}\n')
                stdout.write('ValueError: ACTIVITY_FLAT_ACCOUNTING_REQUIRED\n')
                return SimpleNamespace(returncode=1)
            activity = {} if f.defect == 'mismatch' else progress['activity_evidence']
            audit = {'status': 'MATCHED', 'calls': 66, 'audit_seconds': 4.0, 'report_seconds': 0.6}
            if f.defect == 'cost-missing':
                audit = None
            if f.defect == 'cost-count':
                audit['calls'] = 65
            stdout.write(json.dumps({'status': 'TERMINAL_TIMING_VERIFIED', **progress['terminal'], 'cost_audit': audit,
                                     'contract': f.manifest, 'activity_evidence': activity, 'source_modified': False}))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(host, 'command', command)
    monkeypatch.setattr(host.subprocess, 'run', start)
    return f


@pytest.mark.parametrize('defect', [None, 'log', 'missing-control', 'writable', 'restart', 'input', 'worker',
                                    'positions', 'fills', 'unavailable', 'timeout', 'count', 'fail-proof', 'mismatch'])
def test_stopped_only_once_with_original_clean_verifier(experiment, defect):
    f = experiment
    f.defect = defect
    prior = Path(f.pin['evidence_directory'])
    if defect == 'log':
        f.log.write_text('different')
    elif defect == 'missing-control':
        (prior / 'controller.lock').unlink()
    elif defect == 'positions':
        f.sample['first']['positions'] = 1
    elif defect == 'fills':
        f.sample['first']['fills'] = 11
    elif defect == 'unavailable':
        f.sample['first'].update(status='UNAVAILABLE', verified=False)
    elif defect == 'count':
        f.sample['activity']['counts']['execution_events'] -= 1
    original = [(p, p.read_bytes()) for p in (prior / 'follow.json', f.log, f.root / 'progress.json')]
    result = runner.once(f.pin, f.expected)
    if defect == 'missing-control':
        assert result['step'] == 'LOCKS' and not f.started
        return
    if defect == 'log':
        assert result['step'] == 'ORIGINAL_DIAGNOSIS' and not (prior / 'stopped-accounting-v1').exists()
    else:
        assert runner.once(f.pin, f.expected) == dict(result, historical=True)
    assert all(path.read_bytes() == data for path, data in original)
    expected = [] if defect in ('log', 'writable') else ['probe']
    if defect in (None, 'fail-proof', 'mismatch'):
        expected.append('cost-verifier')
    assert f.started == expected, result
    assert f.stopped == (['1' * 64] if defect == 'timeout' else [])
    assert result['full_release_qualified'] is result['live_enabled'] is False
    updated = json.loads((f.output / 'host.json').read_text())
    if defect is None:
        assert result['duration'] == 'DURATION_VERIFIED', result
        assert host.pinned_terminal(f.output, updated)
        assert result['duration_qualification_sha256'] == updated['qualification_sha256']
    else:
        assert 'stopped' in result and result['duration'] == 'UNVERIFIED'
        assert updated == f.receipt and not (f.output / 'qualification.json').exists()
    if defect == 'fail-proof':
        assert result['verifier_log']['errors'][0]['cause'] == 'ACTIVITY_FLAT_ACCOUNTING_REQUIRED'


def test_only_count_approval_reconstruction_during_the_report(tmp_path):
    def replay():
        return None

    def report():
        for _ in range(12):
            replay()
        return {'status': 'OK', 'accounting': 'VERIFIED', 'positions': [], 'fill_count': 12}

    def activity():
        replay()
        report()
        replay()
        return {'status': 'VERIFIED'}

    sample = probe.experiment(activity, report.__code__, tmp_path, replay.__code__)
    first = sample['first']
    assert first['replay_calls'] == first['replays_completed'] == 12
    assert 0 <= first['first_replay_at_seconds'] <= first['seconds']
    assert 0 <= first['replay_seconds'] <= first['seconds'] + 0.000012
    assert sys.monitoring.get_tool(3) is None


def test_original_receipt_does_not_override_failed_postcheck(experiment, monkeypatch):
    f = experiment

    def reject(*args, allow_qualification):
        assert allow_qualification is False
        raise ValueError('private data')

    monkeypatch.setattr(gate, 'duration_evidence', reject)
    result = runner.once(f.pin, f.expected)
    assert result['step'] == 'DURATION_RECHECK' and result['standard_verifier'] == 'PASSED'
    assert result['duration'] == 'UNVERIFIED' and result['stopped'] == 'ValueError'
    assert 'private data' not in json.dumps(result)
    assert runner.once(f.pin, f.expected)['historical']
    assert len(f.started) == 2


def test_claim_survives_incomplete_result(experiment):
    f = experiment
    folder = Path(f.pin['evidence_directory']) / 'stopped-accounting-v1'
    folder.mkdir()
    result = runner.once(f.pin, f.expected)
    assert result['step'] == 'CLAIM' and result['stopped'] == 'FileNotFoundError'
    assert not f.started and not list(folder.iterdir())


@pytest.mark.parametrize('defect', [None, 'prior-log', 'prior-result', 'cost-count', 'cost-missing',
                                    'cost-timeout', 'cost-input', 'fail-proof', 'mismatch', 'writable'])
def test_recover_only_the_diagnosed_cost_interrupt(experiment, defect):
    f = experiment
    f.defect = defect
    evidence = json.loads((check.ROOT / 'docs/PAPER_STOPPED_ACCOUNTING_HOST_20261220.json').read_text())
    prior = Path(f.pin['evidence_directory'])
    original = prior / 'stopped-accounting-v1'
    original.mkdir()
    host.save(original / 'result.json', evidence)
    sample = {k: evidence[k] for k in ('first', 'warm_diagnostic_only')}
    (original / 'probe.log').write_text(json.dumps(sample))
    if defect == 'prior-log':
        (original / 'probe.log').write_text('{}')
    if defect == 'prior-result':
        host.save(original / 'result.json', dict(evidence, duration='DURATION_VERIFIED'))
    before = {p: p.read_bytes() for p in (prior / 'follow.json', original / 'probe.log',
                                        original / 'result.json', f.log, f.root / 'progress.json')}
    result = runner.once(f.pin, f.expected, after_interrupt=evidence)
    assert all(p.read_bytes() == raw for p, raw in before.items())
    if defect in ('prior-log', 'prior-result'):
        assert result['step'] == 'PRIOR_COST_INTERRUPT' and not f.started
        assert not (prior / 'stopped-cost-audit-v1').exists()
        return
    assert runner.once(f.pin, f.expected, after_interrupt=evidence) == dict(result, historical=True)
    assert f.started == ([] if defect == 'writable' else ['cost-verifier'])
    assert f.stopped == (['1' * 64] if defect == 'cost-timeout' else [])
    assert result['live_enabled'] is result['full_release_qualified'] is False
    if defect is None:
        assert result['duration'] == 'DURATION_VERIFIED', result
        assert result['cost_audit']['calls'] == 66 and result['cost_audit']['status'] == 'MATCHED'
        qualification = json.loads((f.output / 'qualification.json').read_text())
        assert qualification['trials'][0]['cost_audit'] == result['cost_audit']
        assert qualification['duration_promotion'] == result['duration']
        assert host.pinned_terminal(f.output, json.loads((f.output / 'host.json').read_text()))
    else:
        assert result['duration'] == 'UNVERIFIED' and 'stopped' in result
        assert json.loads((f.output / 'host.json').read_text()) == f.receipt
        assert not (f.output / 'qualification.json').exists()
    if defect == 'fail-proof':
        assert result['verifier_log']['measurements'] == {'calls': 66, 'audit_seconds': 3.5}
        assert 'private' not in json.dumps(result)


@pytest.mark.parametrize('change', [{'calls': True}, {'calls': 0}, {'report_seconds': 2.001},
                                    {'audit_seconds': 15.001}, {'report_seconds': False},
                                    {'audit_seconds': float('nan')}, {'status': 'PARTIAL'}])
def test_invalid_audit_cannot_be_sealed(change):
    audit = dict(status='MATCHED', calls=66, audit_seconds=4, report_seconds=.6)
    with pytest.raises(ValueError, match='INDEPENDENT_COST_AUDIT_REQUIRED'):
        host.checked_cost_audit(audit | change, {'counts': {'execution_model_calls': 66}}, b'program')
