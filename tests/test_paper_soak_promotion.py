"""Actual fixture contract checks and simulated Docker handoff fault cases."""

import copy
import importlib.util
import json
import shutil
import sqlite3
import subprocess
from contextlib import closing
from types import SimpleNamespace

import pytest
from test_paper_soak_host import evidence, host, upgraded_evidence

SPEC = importlib.util.spec_from_file_location('soak_proof', host.ROOT / 'scripts/paper-soak-proof.py')
proof = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(proof)


def manifest():
    m = {'run_id': 'offline', 'profile': 'entry', 'release': 'a' * 40,
         'image_id': 'sha256:' + 'b' * 64, 'application_manifest_sha256': 'd' * 64,
         'artifact_inputs_sha256': host.artifact_inputs(host.ROOT),
         'resources': host.resources.limits(host.resources.PAPER)}
    m['workload_sha256'] = host.workload(m)
    return m


@pytest.fixture
def initialized(tmp_path):
    from soak_worker import BASE

    from app.options.runtime_cli import initialize

    output = tmp_path / 'run'
    output.mkdir()
    key = output / 'synthetic-key'
    key.write_text('disposable-only')
    key.chmod(0o600)
    settings, policy = proof.fixture_settings(output)
    initialize(output / 'owner', settings, clock=lambda: BASE)
    path = output / 'policy.json'
    path.write_text(policy.model_dump_json())
    path.chmod(0o600)
    return output, manifest()


def test_expected_fixture_contract_matches_enrollment_without_writing(initialized):
    output, m = initialized
    before = {p: p.read_bytes() for p in output.rglob('*') if p.is_file()}
    result = proof.contract(output, m)
    with closing(sqlite3.connect((output / 'owner/options.db').as_uri() + '?mode=ro', uri=True)) as db:
        config = json.loads(db.execute('SELECT config_json FROM execution_control').fetchone()[0])
    assert result['configuration_sha256'] == host.digest(config)
    assert all(p.read_bytes() == raw for p, raw in before.items())


@pytest.mark.parametrize('detached', [False, True])
@pytest.mark.parametrize('trace', ['present', 'missing', 'duplicate'])
def test_entry_diagnostic_preserves_original_clocks_across_storage(initialized, detached, trace):
    from soak_diagnostics import entry_diagnostic
    from soak_worker import BASE

    from app.execution.telemetry_store import migrate_stopped
    from app.options.runtime_cli import existing_runtime

    output, _ = initialized
    path = output / 'owner/options.db'
    slot = int(BASE.timestamp()) // 300
    key = f'degen:{slot}:portfolio:0'
    packet = {'cycle_key': key, 'as_of': BASE.isoformat(), 'valid_until': BASE.isoformat(),
              'account': {'captured_at': BASE.isoformat()}, 'opportunities': [],
              'limits': {'account_max_age_seconds': 20, 'quote_max_age_seconds': 10}}
    with existing_runtime(output / 'owner', clock=lambda: BASE) as (runtime, _):
        with runtime.c.engine.journal.write() as db:
            db.execute('INSERT INTO execution_option_opportunities VALUES(?,?,?,?,?,?)',
                       (key, 'a' * 64, BASE.isoformat(), '{}', 'COMPLETE', json.dumps({
                           'status': 'OPEN', 'entry_request': {'packet': packet}})))
            db.execute('CREATE TABLE IF NOT EXISTS execution_runtime_timings '
                       '(id INTEGER PRIMARY KEY,started_at TEXT NOT NULL,payload_json TEXT NOT NULL)')
            for _ in range({'present': 1, 'missing': 0, 'duplicate': 2}[trace]):
                db.execute('INSERT INTO execution_runtime_timings(started_at,payload_json) VALUES(?,?)',
                           (BASE.isoformat(), json.dumps({'kind': 'CYCLE', 'slot': slot, 'status': 'COMPLETE'})))
    if detached:
        migrate_stopped(path, now=BASE)
    before = {p: p.read_bytes() for p in (output / 'owner').iterdir() if p.is_file()}
    result = entry_diagnostic(path, key)
    if trace == 'duplicate':
        assert result['status'] == 'UNAVAILABLE'
    else:
        assert result['status'] == 'RECORDED' and result['decision_status'] == 'OPEN'
        assert result['clocks']['deadline'] == packet['valid_until']
        assert (result['cycle_timing'] is None) == (trace == 'missing')
    assert all(p.read_bytes() == raw for p, raw in before.items())


@pytest.mark.parametrize('change', ['policy', 'runtime', 'venue', 'harness', 'resources', 'workload', 'trial'])
def test_effective_configuration_and_workload_cannot_be_substituted(initialized, change):
    output, m = initialized
    if change in ('policy', 'runtime'):
        path = output / ('policy.json' if change == 'policy' else 'owner/runtime.json')
        path.write_text('{}')
    elif change == 'venue':
        with closing(sqlite3.connect(output / 'owner/venue.db')) as db:
            row = json.loads(db.execute('SELECT meta FROM option_fixture_control').fetchone()[0])
            row['initial_capital'] = '999999'
            db.execute('UPDATE option_fixture_control SET meta=?', (json.dumps(row),))
            db.commit()
    elif change == 'harness':
        m['artifact_inputs_sha256'] = 'e' * 64
        m['workload_sha256'] = host.workload(m)
    elif change == 'resources':
        m['resources']['memory_bytes'] = 4 * 1024**3
    elif change == 'workload':
        m['workload_sha256'] = 'e' * 64
    with pytest.raises(ValueError):
        proof.contract(output, m, trial=1 if change == 'trial' else None)


@pytest.fixture(params=('paper-soak-host-v3', 'paper-soak-host-v4'))
def v3(tmp_path, monkeypatch, request):
    item, receipt, summary, progress = upgraded_evidence(evidence.__wrapped__())
    receipt.update(version=request.param, data=str(tmp_path / 'data'), checkout='/installed')
    m = manifest()
    if request.param == 'paper-soak-host-v4':
        receipt['artifact_kind'] = m['artifact_kind'] = host.artifact.KIND
        item['HostConfig'].update(Init=True, Tmpfs={'/tmp': 'size=128m,mode=1777'})
        item['Config']['Env'] = ['TRADER_LIVE_ENABLED=false', 'TRADER_RELEASE_SHA=' + receipt['release']]
        m['artifact_inputs_sha256'] = host.artifact_inputs(host.ROOT, kind=host.artifact.KIND)
        m['workload_sha256'] = host.workload(m)
        item['Config']['Entrypoint'] = ['python']
        item['Config']['Cmd'] = ['-I', '-W', 'error', '/opt/trade-bot/scripts/paper-soak.py', *item['Config']['Cmd']]
    receipt.update(artifact_inputs_sha256=m['artifact_inputs_sha256'], manifest_sha256=host.digest(m))
    item['Mounts'][0]['Source'] = receipt['data']
    item['Mounts'].append({'Type': 'bind', 'RW': False, 'Source': str(tmp_path / 'manifest.json'),
                           'Destination': '/qualification.json'})
    item['Config']['Cmd'] += ['--qualification-contract', '/qualification.json']
    progress['runtime_timing'] = {'storage': {'kind': 'DETACHED'}}
    window = {'start': '2026-10-28T14:00:00+00:00', 'end': '2026-10-28T14:05:39+00:00'}
    progress['terminal'] = {'receipt_sha256': 'f' * 64, 'window': window}
    root = tmp_path / 'data/run'
    (root / 'owner').mkdir(parents=True)
    for name in ('policy.json', 'schemas.json', 'report.json', 'terminal.json', 'owner/runtime.json',
                 'owner/options.db', 'owner/options.db.authority.db', 'owner/options.db.timings.db', 'owner/venue.db'):
        (root / name).write_bytes(b'{}')
    diagnostic = {'status': 'RECORDED', 'decision_status': 'OPEN', 'stored_status': 'COMPLETE',
                  'cycle_timing': {'status': 'COMPLETE'}, 'clocks': {'deadline': 'original'}}
    if request.param == 'paper-soak-host-v4':
        memory = {'status': 'OBSERVED', 'max_bytes': 2**31, 'peak_bytes': 2**30,
                  'events': {'max': 0, 'oom': 0, 'oom_kill': 0}}
        summary['cgroup_memory'] = memory
        progress.update(cgroup_memory=memory, dashboard_reads=11, report_reads=11,
                        startup_publication_waits=0, first_current_report_seconds=5.3)
        diagnostic['cycle_timing']['spans'] = [
            {'phase': 'NATIVE_ACCEPT_SPAWN', 'status': 'COMPLETE', 'remaining_at_start_seconds': 2},
            {'phase': 'NATIVE_ACCEPT_TRANSPORT', 'status': 'COMPLETE', 'elapsed_seconds': 1}]
    for name, value in [('host.json', receipt), ('manifest.json', m), ('data/run/summary.json', summary),
                        ('data/run/progress.json', progress), ('data/run/entry-diagnostic.json', diagnostic)]:
        host.save(tmp_path / name, value)
    calls, verifiers = [], {}
    monkeypatch.setattr(host, 'LOCK', tmp_path / 'lock')
    monkeypatch.setattr(host, 'idle', lambda p: calls.append(['idle', str(p)]))
    monkeypatch.setattr(host.resources, 'require_capacity', lambda p: {})
    state = SimpleNamespace(output=tmp_path, receipt=receipt, manifest=m, item=item, calls=calls,
                            root=root, defect=None)

    def command(args):
        calls.append(args)
        if args[:3] == ['docker', 'image', 'inspect']:
            if receipt['version'] == 'paper-soak-host-v4':
                from test_paper_runtime_artifact import runtime_image
                return json.dumps([runtime_image()])
            return json.dumps([{'Id': receipt['image_id'], 'Config': {'Labels': {
                'trade-bot.offline-soak.release': receipt['release']}}}])
        if args[:3] == ['docker', 'container', 'inspect']:
            return json.dumps([item if args[-1] == item['Id'] else verifiers[args[-1]]])
        if args[:2] == ['docker', 'create']:
            v = copy.deepcopy(item)
            v['Id'] = 'e' * 64
            v['Name'] = '/' + args[args.index('--name') + 1]
            v['Config']['Entrypoint'] = ['python']
            v['Config']['Cmd'] = args[args.index(receipt['image_id']) + 1:]
            v['Mounts'][0]['RW'] = state.defect == 'writable'
            verifiers[v['Id']] = v
            return v['Id']
        if args[:2] == ['docker', 'stop']:
            return args[-1]
        pytest.fail(str(args))

    def run(args, *, stdout, **kwargs):
        calls.append(args)
        if state.defect == 'timeout':
            raise subprocess.TimeoutExpired(args, 60)
        value = {'status': 'TERMINAL_TIMING_VERIFIED', 'receipt_sha256': 'f' * 64,
                 'source_modified': False, 'window': window, 'contract': {
                     k: m[k] for k in ('run_id', 'profile', 'release', 'image_id',
                                      'application_manifest_sha256', 'workload_sha256', 'resources')}}
        if state.defect == 'wrong-pin':
            value['receipt_sha256'] = '0' * 64
        if state.defect == 'wrong-image':
            value['contract']['image_id'] = 'sha256:' + '0' * 64
        if state.defect == 'edit':
            (root / 'owner/options.db').write_bytes(b'changed')
        v = verifiers['e' * 64]
        if state.defect == 'oom':
            v['State']['OOMKilled'] = True
        if state.defect == 'restart':
            v['RestartCount'] = 1
        stdout.write(json.dumps(value))
        return SimpleNamespace(returncode=1 if state.defect == 'exit' else 0)

    monkeypatch.setattr(host, 'command', command)
    monkeypatch.setattr(host.subprocess, 'run', run)
    return state


@pytest.mark.parametrize('damage', ['absent', 'event', 'limit', 'regression', 'over', 'missing-read',
                                    'late-read', 'no-reads', 'unpaired', 'entry-margin'])
def test_v4_entry_cannot_promote_without_measured_margins(tmp_path, monkeypatch, damage):
    state = v3.__wrapped__(tmp_path, monkeypatch, SimpleNamespace(param='paper-soak-host-v4'))
    summary, progress, diagnostic = [json.loads((state.root / name).read_text()) for name in
                                     ('summary.json', 'progress.json', 'entry-diagnostic.json')]
    if damage == 'absent':
        del summary['cgroup_memory']
    elif damage == 'event':
        summary['cgroup_memory']['events']['max'] = 1
    elif damage == 'limit':
        summary['cgroup_memory']['max_bytes'] *= 2
    elif damage == 'regression':
        summary['cgroup_memory']['peak_bytes'] -= 1
    elif damage == 'over':
        summary['cgroup_memory']['peak_bytes'] = 2**31 * 4 // 5 + 1
    elif damage == 'missing-read':
        del progress['first_current_report_seconds']
    elif damage == 'late-read':
        progress['first_current_report_seconds'] = 30
    elif damage == 'no-reads':
        progress.update(dashboard_reads=0, report_reads=0)
    elif damage == 'unpaired':
        progress['report_reads'] -= 1
    else:
        diagnostic['cycle_timing']['spans'][0]['remaining_at_start_seconds'] = 1.9999
    for name, row in [('summary.json', summary), ('progress.json', progress), ('entry-diagnostic.json', diagnostic)]:
        host.save(state.root / name, row)
    expected = ('ENTRY_MARGIN_NOT_QUALIFIED' if damage == 'entry-margin' else
                'MEMORY_HEADROOM_NOT_QUALIFIED' if damage in ('absent', 'event', 'limit', 'regression', 'over')
                else 'LIVE_OBSERVATION_EVIDENCE_REQUIRED')
    assert host.status(state.output)['reason'] == expected
    with pytest.raises(ValueError, match='STOPPED_COMPLETE_LIFECYCLE_REQUIRED'):
        host.qualify(state.output)
    assert not any(cmd[:2] == ['docker', 'create'] for cmd in state.calls)
    assert not (state.output / 'qualification.json').exists()


def test_v4_verified_entry_discloses_only_measured_values(tmp_path, monkeypatch):
    state = v3.__wrapped__(tmp_path, monkeypatch, SimpleNamespace(param='paper-soak-host-v4'))
    assert not host.status(state.output).get('entry_measurements')
    result = host.qualify(state.output)
    assert result['status'] == 'ENTRY_GATE_PASSED'
    assert result['entry_measurements'] == [{
        'peak_bytes': 2**30, 'report_reads': 11, 'first_current_report_seconds': 5.3,
        'remaining_at_spawn_seconds': 2, 'transport_seconds': 1}]
    path = state.root / 'summary.json'
    row = json.loads(path.read_text())
    row['cgroup_memory']['events']['max'] = 1
    host.save(path, row)
    again = host.status(state.output)
    assert again['status'] == 'INCOMPLETE' and not again.get('entry_measurements')


@pytest.mark.parametrize('damage', [None, 'peak-reset', 'wrong-limit', 'mismatched-reads', 'event', 'missing-read'])
def test_v4_series_checks_each_worker_against_previous_launcher(tmp_path, monkeypatch, damage):
    state = v3.__wrapped__(tmp_path, monkeypatch, SimpleNamespace(param='paper-soak-host-v4'))
    state.receipt.update(profile='entry-repeat', seconds=1005)
    cmd = state.item['Config']['Cmd']
    cmd.insert(cmd.index('--qualification-contract'), '--repeat-entry')
    for trial in range(1, 4):
        target = state.root / f'trial-{trial}'
        target.mkdir()
        for name in ('progress.json', 'summary.json', 'entry-diagnostic.json'):
            shutil.copyfile(state.root / name, target / name)
    host.save(state.root / 'series.json', {'status': 'PASSED', 'seconds_each': 335, 'repetitions': 3,
              'application_manifest_sha256': state.receipt['application_manifest_sha256']})
    path = state.root / 'trial-2/progress.json'
    row = json.loads(path.read_bytes())
    if damage == 'peak-reset':
        row['cgroup_memory']['peak_bytes'] -= 1
    elif damage == 'wrong-limit':
        row['cgroup_memory']['max_bytes'] *= 2
    elif damage == 'mismatched-reads':
        row['dashboard_reads'] = True
    elif damage == 'event':
        row['cgroup_memory']['events']['oom'] = 1
    elif damage == 'missing-read':
        row['first_current_report_seconds'] = None
    host.save(path, row)
    result = host.repeat_status(tmp_path, state.item, state.receipt, terminal_verified=True)
    if damage is None:
        assert result['status'] == 'ENTRY_SERIES_PASSED' and len(result['entry_measurements']) == 3
    else:
        assert result['status'] == 'INCOMPLETE' and not result['entry_measurements']
        assert result['trials'][1]['status'] == 'INCOMPLETE'


def test_stopped_host_verification_is_required_and_pinned_outside_worker_mount(v3):
    assert host.status(v3.output)['status'] == 'INCOMPLETE'
    assert host.qualify(v3.output)['status'] == 'ENTRY_GATE_PASSED'
    assert host.pinned_terminal(v3.output, json.loads((v3.output / 'host.json').read_text()))
    create = next(c for c in v3.calls if c[:2] == ['docker', 'create'])
    assert 'type=bind,src=' + v3.receipt['data'] + ',dst=/evidence,readonly' in create
    assert str(v3.output / 'qualification.json') not in ' '.join(create)
    count = len(v3.calls)
    assert host.qualify(v3.output)['status'] == 'ENTRY_GATE_PASSED'
    assert all(c[:2] != ['docker', 'create'] for c in v3.calls[count:])
    (v3.root / 'progress.json').write_text('{}')
    assert host.status(v3.output)['status'] == 'INCOMPLETE'


@pytest.mark.parametrize('defect', ['writable', 'timeout', 'wrong-pin', 'wrong-image', 'edit', 'oom', 'restart', 'exit'])
def test_failed_verifier_never_issues_a_promotable_pin(v3, defect):
    v3.defect = defect
    with pytest.raises((ValueError, subprocess.TimeoutExpired)):
        host.qualify(v3.output)
    assert not (v3.output / 'qualification.json').exists()
    assert 'qualification_sha256' not in json.loads((v3.output / 'host.json').read_text())
    if defect == 'timeout':
        assert ['docker', 'stop', '--time', '1', 'e' * 64] in v3.calls
    assert not any('systemctl' in c or 'resume' in c or 'switch' in c for c in v3.calls)


@pytest.mark.parametrize('defect', ['running', 'exit', 'image', 'manifest'])
def test_invalid_source_rejected_before_verifier_launch(v3, defect):
    if defect == 'running':
        v3.item['State']['Running'] = True
    elif defect == 'exit':
        v3.item['State']['ExitCode'] = 2
    elif defect == 'image':
        v3.item['Image'] = 'sha256:' + '0' * 64
    else:
        (v3.output / 'manifest.json').write_text('{}')
    with pytest.raises(ValueError):
        host.qualify(v3.output)
    assert not any(c[:2] == ['docker', 'create'] for c in v3.calls)


@pytest.mark.parametrize('change', [None, 'release', 'inputs', 'resources', 'unverified', 'source-edit'])
def test_reuse_requires_matching_verified_artifact_and_unchanged_sources(v3, change):
    if change != 'unverified':
        host.qualify(v3.output)
    args = [v3.output, v3.receipt['release'], v3.receipt['artifact_inputs_sha256'], host.resources.PAPER]
    if change in ('release', 'inputs', 'resources'):
        args[{'release': 1, 'inputs': 2, 'resources': 3}[change]] = (
            host.resources.BASELINE if change == 'resources' else '0' * (40 if change == 'release' else 64))
    if change == 'source-edit':
        (v3.root / 'owner/options.db').write_bytes(b'changed')
    if change or v3.receipt['version'] != 'paper-soak-host-v4':
        with pytest.raises(ValueError):
            host.reusable_artifact(*args)
    else:
        assert host.reusable_artifact(*args)['image_id'] == v3.receipt['image_id']
    assert all(c[:2] != ['docker', 'build'] for c in v3.calls)


def test_repeat_without_predecessor_fails_before_any_host_access(tmp_path, monkeypatch):
    monkeypatch.setattr(host, 'command', lambda *a: pytest.fail('No host call allowed'))
    with pytest.raises(ValueError, match='VERIFIED_ENTRY_ARTIFACT_REQUIRED'):
        host.start(tmp_path, profile='entry-repeat', resource_profile=host.resources.PAPER)
    assert not list(tmp_path.iterdir())


def test_restarting_the_same_container_invalidates_the_prior_receipt(v3):
    assert host.qualify(v3.output)['status'] == 'ENTRY_GATE_PASSED'
    v3.item['State']['StartedAt'] = '2026-12-01T00:00:00Z'
    assert host.status(v3.output)['status'] == 'INCOMPLETE'


def test_repeated_stage_reuses_exact_image_without_build_or_archive(v3, monkeypatch):
    monkeypatch.setattr(host.os, 'geteuid', lambda: 0)
    if v3.receipt['version'] != 'paper-soak-host-v4':
        with pytest.raises(ValueError, match='VERIFIED_MATCHING_ENTRY_ARTIFACT_REQUIRED'):
            host.reusable_artifact(v3.output, v3.receipt['release'],
                                   v3.receipt['artifact_inputs_sha256'], host.resources.PAPER)
        return
    host.qualify(v3.output)
    original_command, original_status = host.command, host.status
    monkeypatch.setattr(host, 'EVIDENCE', v3.output / 'next')
    def command(args, **kwargs):
        if 'rev-parse' in args:
            return v3.receipt['release']
        if 'status' in args and '--porcelain' in args:
            return ''
        if args[:2] == ['docker', 'start']:
            v3.calls.append(args)
            return args[-1]
        return original_command(args, **kwargs)
    monkeypatch.setattr(host, 'command', command)
    monkeypatch.setattr(host, 'status', lambda p, **kwargs: original_status(p, **kwargs)
                        if p == v3.output else {'status': 'RUNNING'})
    host.start(v3.output, profile='entry-repeat', resource_profile=host.resources.PAPER,
               reuse_artifact=v3.output)
    output, = host.EVIDENCE.iterdir()
    receipt = json.loads((output / 'host.json').read_text())
    assert receipt['image_id'] == v3.receipt['image_id']
    assert receipt['artifact_source'] == str(v3.output)
    assert receipt['profile'] == 'entry-repeat'
    assert not (output / 'source.tar').exists() and not (output / 'image-id').exists()
    assert not any(c[:2] == ['docker', 'build'] or 'archive' in c for c in v3.calls)


@pytest.mark.parametrize('field', ['status', 'stored_status', 'decision_status', 'clocks', 'cycle_timing'])
def test_missing_original_entry_evidence_cannot_pass_the_worker(field):
    from soak_worker import require_entry_diagnostic

    diagnostic = {'status': 'RECORDED', 'stored_status': 'COMPLETE', 'decision_status': 'OPEN',
                  'clocks': {'deadline': 'original'}, 'cycle_timing': {'status': 'COMPLETE'}}
    require_entry_diagnostic(diagnostic)
    diagnostic[field] = None
    with pytest.raises(AssertionError, match='COMPLETE_ORIGINAL_ENTRY_DIAGNOSTIC_REQUIRED'):
        require_entry_diagnostic(diagnostic)
