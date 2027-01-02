"""Duration prerequisites and activity must not inherit a one-entry pass."""
import copy
import json
import sqlite3
from contextlib import nullcontext
from datetime import timedelta
from types import SimpleNamespace

import pytest
from test_paper_soak_host import host
from test_paper_soak_promotion import manifest, proof, v3  # noqa: F401 -- shared Docker simulator fixture


def harness_descriptor():
    return {'version': 'paper-soak-harness-v1', 'release': 'a' * 40,
            'files': dict.fromkeys(host.harness_module().FILES, 'b' * 64), 'effective_inputs_sha256': 'c' * 64}


def activity_manifest(profile='entry'):
    value = manifest()
    value['profile'] = profile
    value['artifact_kind'] = host.artifact.KIND
    value['harness'] = harness_descriptor()
    value['activity_profile'] = host.ACTIVITY_PROFILE
    value['workload_sha256'] = host.workload(value)
    return value


def test_activity_schedule_and_storage_are_bound_to_the_workload():
    short, full = activity_manifest(), activity_manifest('duration')
    assert host.activity_slots('entry') == (0, 1)
    assert host.activity_slots('duration') == (0, 12, 24, 36, 48, 60)
    assert host.checked_manifest(short) == short and host.checked_manifest(full) == full
    old = copy.deepcopy(short); old.pop('activity_profile')
    with pytest.raises(ValueError, match='QUALIFICATION_WORKLOAD_CHANGED'):
        host.checked_manifest(old)
    full['activity_profile'] = 'single-entry'
    with pytest.raises(ValueError, match='BOUND_ACTIVITY_HARNESS_REQUIRED'):
        host.checked_manifest(full)


@pytest.mark.parametrize('resource', [host.resources.BASELINE, host.resources.PAPER])
def test_elapsed_duration_and_cpu_contract_are_checked_separately(resource):
    from soak_worker import completed_duration
    limits = host.resources.limits(resource)
    receipt = {'version': 'paper-soak-host-v4', 'profile': 'duration', 'resources': limits,
               'application_manifest_sha256': 'a' * 64, 'activity_profile': host.ACTIVITY_PROFILE,
               'prerequisites_sha256': 'b' * 64}
    clock = completed_duration(host.SECONDS, host.SECONDS + .2)
    summary = {'status': 'PASSED', 'child_exit_code': 0, 'seconds': host.SECONDS, 'seed_mib': 112,
               'application_manifest_sha256': 'a' * 64, 'wall_clock_soak': clock,
               'logical_cpus': limits['cpus'], 'memory_limit_bytes': limits['memory_bytes'],
               'cgroup_memory': {'status': 'OBSERVED', 'max_bytes': limits['memory_bytes'],
                   'peak_bytes': limits['memory_bytes'] // 2, 'events': {'max': 0, 'oom': 0, 'oom_kill': 0}}}
    progress = {'status': 'PASSED', 'wall_clock_full_duration': clock, 'elapsed_seconds': host.SECONDS + .2,
                'cgroup_memory': copy.deepcopy(summary['cgroup_memory']),
                'dashboard_reads': 707, 'report_reads': 707,
                'first_current_report_seconds': 5.5, 'startup_publication_waits': 0,
                'planned_seconds': host.SECONDS, 'logical_cpus': limits['cpus'],
                'final_accounting': 'VERIFIED_FLAT', 'children_reaped': True,
                'native_snapshot_failures': 0, 'native_headroom_target_met': True,
                'decision_coverage': {'target_met': True}, 'execution': {'completed_round_trips': 6},
                'memory_limit_bytes': limits['memory_bytes'],
                'activity_evidence': {'profile': host.ACTIVITY_PROFILE, 'status': 'VERIFIED',
                    'entry_slots': list(host.activity_slots('duration')), 'completed_round_trips': 6,
                    'storage_profile': 'row-checkpoint-v1'}}
    assert host.completion(receipt, summary, progress, terminal_verified=True) == ('PASSED', None)
    for invalid in ({'first_current_report_seconds': 30}, {'startup_publication_waits': True},
                    {'startup_publication_waits': 20}, {'report_reads': 800, 'dashboard_reads': 800},
                    {'dashboard_reads': 0, 'report_reads': 0}, {'cgroup_memory': {'status': 'UNAVAILABLE'}}):
        assert host.completion(receipt, summary, progress | invalid, terminal_verified=True)[0] == 'INCOMPLETE'
    progress['logical_cpus'] = 3
    assert host.completion(receipt, summary, progress, terminal_verified=True)[0] == 'INCOMPLETE'
    progress.update(logical_cpus=limits['cpus'], elapsed_seconds=3901.36)
    assert host.completion(receipt, summary, progress, terminal_verified=True)[0] == 'INCOMPLETE'


@pytest.mark.parametrize('missing', ['candidate_evidence', 'reporting_evidence', 'image_id', 'runtime_checkout', 'activity_profile'])
def test_duration_requires_complete_explicit_prerequisites_before_host_work(tmp_path, monkeypatch, missing):
    monkeypatch.setattr(host, 'command', lambda *a, **k: pytest.fail('Host work before prerequisites'))
    args = dict(profile='duration', resource_profile=host.resources.PAPER, use_harness=True,
                candidate_evidence=tmp_path, reporting_evidence=tmp_path, runtime_checkout=tmp_path,
                image_id='sha256:' + 'a' * 64, activity_profile=host.ACTIVITY_PROFILE)
    args[missing] = None
    with pytest.raises(ValueError): host.start(tmp_path, **args)
    assert not list(tmp_path.iterdir())


@pytest.fixture
def prerequisite_fixture(tmp_path, monkeypatch):
    candidate, reporting, recovery = [tmp_path / n for n in ('candidate', 'reporting', 'recovery')]
    for p in (candidate, reporting, recovery): p.mkdir()
    identity = {'release': 'a' * 40, 'image_id': 'sha256:' + 'b' * 64,
                'application_manifest_sha256': 'c' * 64, 'artifact_inputs_sha256': 'd' * 64,
                'resources': host.resources.limits(host.resources.PAPER)}
    record = {'status': 'BOUNDED_CHECKS_PASSED', 'storage_profile': 'row-checkpoint-v1'}
    reporter = identity | {'version': 'paper-soak-host-v4', 'profile': 'entry',
                           'harness': harness_descriptor(), 'activity_profile': host.ACTIVITY_PROFILE,
                           'qualification_sha256': 'e' * 64}
    (candidate/'candidate.json').write_text(json.dumps(record))
    (recovery/'host.json').write_text(json.dumps(identity))
    (reporting/'host.json').write_text(json.dumps(reporter))
    calls = []
    def verify(path, value):
        calls.append(path)
        if value['status'] != 'BOUNDED_CHECKS_PASSED': raise ValueError('FAILED_PREREQUISITE')
        return [{'evidence_directory': str(recovery), 'receipt_sha256': host.digest(identity)}]
    mock = SimpleNamespace(verified_stages=verify)
    monkeypatch.setattr(host.importlib.util, 'spec_from_file_location', lambda *a: SimpleNamespace(loader=SimpleNamespace(exec_module=lambda _: None)))
    monkeypatch.setattr(host.importlib.util, 'module_from_spec', lambda _: mock)
    monkeypatch.setattr(host, 'status', lambda _: {'status': 'ENTRY_GATE_PASSED'})
    monkeypatch.setattr(host, 'bound_manifest', lambda *a: calls.append('bound'))
    return SimpleNamespace(candidate=candidate, reporting=reporting, recovery=recovery,
                           identity=identity, calls=calls, reporter=reporter)


def test_duration_reverifies_both_existing_sources_without_launching(prerequisite_fixture):
    f = prerequisite_fixture
    value = host.duration_prerequisites(f.candidate, f.reporting, f.identity)
    assert value['identity'] == f.identity and f.calls == [f.candidate, 'bound']
    receipt = f.identity | {'duration_prerequisites': value, 'prerequisites_sha256': host.digest(value),
                            'harness': f.reporter['harness']}
    host.verify_duration_prerequisites(receipt)
    f.reporter['qualification_sha256'] = 'f' * 64
    (f.reporting/'host.json').write_text(json.dumps(f.reporter))
    with pytest.raises(ValueError, match='DURATION_PREREQUISITES_CHANGED'):
        host.verify_duration_prerequisites(receipt)


@pytest.mark.parametrize('change', ['image', 'release', 'file', 'effective-inputs', 'missing-harness'])
def test_prerequisite_descriptor_cannot_be_transferred_to_another_image_or_harness(prerequisite_fixture, change):
    f = prerequisite_fixture
    value = host.duration_prerequisites(f.candidate, f.reporting, f.identity)
    receipt = f.identity | {'duration_prerequisites': value, 'prerequisites_sha256': host.digest(value),
                            'harness': copy.deepcopy(f.reporter['harness'])}
    if change == 'image':
        receipt['image_id'] = 'sha256:' + 'f' * 64
    elif change == 'release':
        receipt['harness']['release'] = 'f' * 40
    elif change == 'file':
        receipt['harness']['files']['tests/soak_worker.py'] = 'f' * 64
    elif change == 'effective-inputs':
        receipt['harness']['effective_inputs_sha256'] = 'f' * 64
    else:
        del receipt['harness']
    with pytest.raises(ValueError, match='DURATION_PREREQUISITES_CHANGED'):
        host.verify_duration_prerequisites(receipt)


@pytest.mark.parametrize('damage', ['candidate-failed', 'storage', 'image', 'release', 'resource', 'report-failed',
                                    'no-harness', 'no-activity', 'wrong-activity'])
def test_missing_or_foreign_prerequisite_is_not_a_duration_pass(prerequisite_fixture, monkeypatch, damage):
    f = prerequisite_fixture
    if damage in ('candidate-failed', 'storage'):
        value = json.loads((f.candidate/'candidate.json').read_text())
        value['status' if damage == 'candidate-failed' else 'storage_profile'] = 'INVALID'
        (f.candidate/'candidate.json').write_text(json.dumps(value))
    elif damage == 'report-failed': monkeypatch.setattr(host, 'status', lambda _: {'status': 'FAILED'})
    else:
        if damage == 'image': f.reporter['image_id'] = 'sha256:' + 'f'*64
        elif damage == 'release': f.reporter['release'] = 'f'*40
        elif damage == 'resource': f.reporter['resources'] = host.resources.limits(host.resources.BASELINE)
        elif damage == 'no-activity': f.reporter.pop('activity_profile')
        elif damage == 'wrong-activity': f.reporter['activity_profile'] = 'single-entry'
        else: f.reporter.pop('harness')
        (f.reporting/'host.json').write_text(json.dumps(f.reporter))
    with pytest.raises(ValueError): host.duration_prerequisites(f.candidate, f.reporting, f.identity)


@pytest.fixture(params=['entry', 'duration'])
def activity_rows(tmp_path, monkeypatch, request):
    """Relational validator cases; real accounting/restore is covered by the installed loop."""
    import soak_diagnostics
    import soak_worker
    from app.execution import incremental_restore, restore
    from app.mixed import observer, portfolio_store

    m = activity_manifest(request.param)
    slots = host.activity_slots(request.param)
    db = sqlite3.connect(':memory:')
    db.row_factory = sqlite3.Row
    db.execute('CREATE TABLE execution_portfolio_orders(play_id TEXT,side TEXT,prepared_at TEXT,'
               'status TEXT,active_play TEXT,observation_json TEXT)')
    db.execute('CREATE TABLE execution_option_runtime_slots(slot INTEGER,status TEXT)')
    db.execute('CREATE TABLE execution_option_opportunities(cycle_key TEXT,started_at TEXT,status TEXT,result_json TEXT)')
    for name in ('execution_model_calls', 'execution_snapshots', 'execution_events', 'execution_mixed_runtime_inputs'):
        db.execute('CREATE TABLE ' + name + '(id INTEGER)')
    base = soak_worker.BASE
    for slot in slots:
        for side, offset in [('BUY', 12), ('SELL', 25)]:
            at = base + timedelta(seconds=slot * 300 + offset)
            db.execute('INSERT INTO execution_portfolio_orders VALUES(?,?,?,?,?,?)',
                       (str(slot), side, at.isoformat(), 'FILLED', None,
                        json.dumps({'fills': [{'occurred_at': (at + timedelta(seconds=1)).isoformat()}]})))
    seconds = host.workload_seconds(request.param, m['activity_profile'])
    if request.param == 'entry':
        host.save(tmp_path / 'latest-report.json', {
            'report_source': 'PUBLISHED_DASHBOARD', 'accounting': 'VERIFIED', 'account_total_fills': 4,
            'window_start': base.isoformat(), 'window_end': (base + timedelta(seconds=370)).isoformat(),
            'publication': {'publication_state': 'CURRENT', 'published_at': (base + timedelta(seconds=368)).isoformat()},
            'run_execution': {'status': 'RECORDED', 'entry_fills': 2, 'exit_fills': 2,
                              'completed_round_trips': 2, 'carry_in_exits': 0}})
    for offset in range((seconds + 299) // 300):
        at = base + timedelta(seconds=offset * 300 + 12)
        slot = int(at.timestamp()) // 300
        db.execute('INSERT INTO execution_option_runtime_slots VALUES(?,?)', (slot, 'COMPLETE'))
        db.execute('INSERT INTO execution_option_opportunities VALUES(?,?,?,?)',
                   (f'degen:{slot}:portfolio:0', at.isoformat(), 'COMPLETE', json.dumps({'scans': [
                       {'symbol': s, 'evaluated_at': at.isoformat(), 'version': 'degen-completed-bars-v1'}
                       for s in ('SPY', 'QQQ')]})))
    view = {'accounting': 'VERIFIED', 'positions': [], 'fill_count': 2 * len(slots)}
    diagnostic = {'status': 'RECORDED', 'stored_status': 'COMPLETE', 'decision_status': 'OPEN',
        'clocks': {'deadline': 'original'}, 'cycle_timing': {'status': 'COMPLETE', 'spans': [
            {'phase': 'NATIVE_ACCEPT_SPAWN', 'status': 'COMPLETE', 'remaining_at_start_seconds': 3},
            {'phase': 'NATIVE_ACCEPT_TRANSPORT', 'status': 'COMPLETE', 'elapsed_seconds': 1}]}}
    monkeypatch.setattr(observer, 'PortfolioAccountingObserver', lambda *a, **k:
                        SimpleNamespace(report=lambda **k: view, read=lambda: nullcontext(db)))
    monkeypatch.setattr(portfolio_store, 'intent', lambda row:
                        SimpleNamespace(side=row['side'], prepared_at=soak_worker.datetime.fromisoformat(row['prepared_at'])))
    monkeypatch.setattr(proof, 'fixture_settings', lambda _: (SimpleNamespace(limits=SimpleNamespace(population_id='fixture')), None))
    monkeypatch.setattr(soak_diagnostics, 'entry_diagnostic', lambda *a: diagnostic)
    path = tmp_path / 'owner/options.db'
    path.parent.mkdir()
    authority = restore.authority_path(path)
    with sqlite3.connect(authority) as connection:
        connection.execute('CREATE TABLE restore_authority(schema TEXT)')
        connection.execute('INSERT INTO restore_authority VALUES(?)', (incremental_restore.AUTHORITY_SCHEMA,))
    window = {'start': base.isoformat(), 'end': (base + timedelta(seconds=seconds)).isoformat()}
    yield SimpleNamespace(output=tmp_path, manifest=m, db=db, view=view, diagnostic=diagnostic,
                          authority=authority, window=window, slots=slots)
    db.close()


def test_activity_requires_exact_paired_native_rows_and_complete_schedule(activity_rows):
    f = activity_rows
    result = proof.activity_evidence(f.output, f.manifest, f.window)
    if f.manifest['profile'] == 'entry':
        assert result['running_report']['exit_margin_seconds'] == 64
        short = f.window | {'end': '2026-10-28T14:05:35.613009+00:00'}
        with pytest.raises(ValueError, match='ACTIVITY_COMPLETE_WINDOW_REQUIRED'):
            proof.activity_evidence(f.output, f.manifest, short)
        (f.output / 'latest-report.json').write_text('{}')
        with pytest.raises(ValueError, match='ACTIVITY_RUNNING_REPORT_REQUIRED'):
            proof.activity_evidence(f.output, f.manifest, f.window)
    else:
        assert 'running_report' not in result
    assert result['entry_slots'] == list(f.slots)
    assert result['completed_round_trips'] == len(f.slots)
    assert result['decision_coverage']['coverage_percent'] == 100
    assert result['counts']['execution_portfolio_orders'] == 2 * len(f.slots)


@pytest.mark.parametrize('damage', ['missing-order', 'duplicate-play', 'wrong-slot', 'exit-before-entry',
    'unpaired-exit', 'pending', 'active', 'missing-fill', 'outside-window', 'unverified', 'held',
    'short-window', 'coverage', 'storage', 'entry-margin'])
def test_activity_rejects_incomplete_or_substituted_evidence(activity_rows, damage):
    f = activity_rows
    statements = {
        'missing-order': 'DELETE FROM execution_portfolio_orders WHERE rowid=1',
        'duplicate-play': "UPDATE execution_portfolio_orders SET play_id='0' WHERE rowid=3",
        'wrong-slot': "UPDATE execution_portfolio_orders SET prepared_at='2026-10-28T14:10:12+00:00' WHERE rowid=1",
        'exit-before-entry': "UPDATE execution_portfolio_orders SET prepared_at='2026-10-28T14:00:01+00:00' WHERE rowid=2",
        'unpaired-exit': "UPDATE execution_portfolio_orders SET play_id='foreign' WHERE rowid=2",
        'pending': "UPDATE execution_portfolio_orders SET status='UNKNOWN' WHERE rowid=1",
        'active': "UPDATE execution_portfolio_orders SET active_play='held' WHERE rowid=1",
        'missing-fill': "UPDATE execution_portfolio_orders SET observation_json='{}' WHERE rowid=1",
        'outside-window': "UPDATE execution_portfolio_orders SET observation_json=json_set(observation_json,'$.fills[0].occurred_at','2026-10-29T14:00:00+00:00') WHERE rowid=1",
        'coverage': 'DELETE FROM execution_option_runtime_slots WHERE rowid=1',
    }
    if damage in statements: f.db.execute(statements[damage])
    elif damage == 'unverified': f.view['accounting'] = 'UNVERIFIED'
    elif damage == 'held': f.view['positions'] = ['held']
    elif damage == 'short-window': f.window['end'] = f.window['start']
    elif damage == 'storage':
        with sqlite3.connect(f.authority) as db: db.execute("UPDATE restore_authority SET schema='old'")
    else: f.diagnostic['cycle_timing']['spans'][0]['remaining_at_start_seconds'] = .5
    with pytest.raises(ValueError, match='ACTIVITY_'):
        proof.activity_evidence(f.output, f.manifest, f.window)


@pytest.mark.parametrize('damage', [None, 'no-activity', 'one-trade', 'short', 'missing-independent',
                                  'different-independent', 'memory-missing', 'memory-event', 'memory-limit',
                                  'memory-no-margin'])
@pytest.mark.parametrize('v3', ['paper-soak-host-v4'], indirect=True)
def test_duration_qualification_requires_independent_activity_and_unchanged_sources(v3, monkeypatch, damage):  # noqa: F811 -- pytest fixture injection
    """Exercise the retained host qualification orchestration with simulated Docker."""
    f = v3
    m, receipt = f.manifest, f.receipt
    m.update(profile='duration', activity_profile=host.ACTIVITY_PROFILE, prerequisites_sha256='9' * 64)
    m['workload_sha256'] = host.workload(m)
    receipt.update(profile='duration', seconds=host.SECONDS, activity_profile=host.ACTIVITY_PROFILE,
                   prerequisites_sha256='9' * 64)
    f.item['Config']['Cmd'][f.item['Config']['Cmd'].index('--seconds') + 1] = str(host.SECONDS)
    # Manifest binding/mount isolation have separate real-file tests. This case
    # focuses on independent verifier output versus worker-provided flags.
    monkeypatch.setattr(host, 'bound_manifest', lambda *a: m)
    prerequisite_reads = []
    monkeypatch.setattr(host, 'verify_duration_prerequisites', lambda r: prerequisite_reads.append(r))
    progress = json.loads((f.root / 'progress.json').read_text())
    summary = json.loads((f.root / 'summary.json').read_text())
    activity = {'status': 'VERIFIED', 'profile': host.ACTIVITY_PROFILE, 'entry_slots': [0, 12, 24, 36, 48, 60],
                'completed_round_trips': 6, 'storage_profile': 'row-checkpoint-v1'}
    progress.update(activity_evidence=activity, planned_seconds=host.SECONDS, elapsed_seconds=host.SECONDS + 1,
                    wall_clock_full_duration='OBSERVED', execution={'completed_round_trips': 6})
    progress['terminal']['window']['end'] = '2026-10-28T19:58:00+00:00'
    summary.update(seconds=host.SECONDS, wall_clock_soak='OBSERVED')
    # The launcher samples after the worker's 1 GiB peak in the same cgroup.
    summary['cgroup_memory'] = {'status': 'OBSERVED', 'max_bytes': 2147483648, 'peak_bytes': 1200000000,
                               'events': {'max': 0, 'oom': 0, 'oom_kill': 0}}
    if damage == 'no-activity': progress.pop('activity_evidence')
    elif damage == 'one-trade': progress['activity_evidence']['completed_round_trips'] = 1
    elif damage == 'short': progress['elapsed_seconds'] = 335
    elif damage == 'memory-missing': summary.pop('cgroup_memory')
    elif damage == 'memory-event': summary['cgroup_memory']['events']['max'] = 1
    elif damage == 'memory-limit': summary['cgroup_memory']['max_bytes'] = 1073741824
    elif damage == 'memory-no-margin': summary['cgroup_memory']['peak_bytes'] = 2000000000
    for path, value in [('host.json', receipt), ('data/run/progress.json', progress), ('data/run/summary.json', summary)]:
        host.save(f.output / path, value)
    original = host.subprocess.run
    def verifier(args, *, stdout, **kwargs):
        import io
        log = io.StringIO()
        result = original(args, stdout=log, **kwargs)
        value = json.loads(log.getvalue())
        value['window'] = progress['terminal']['window']
        if damage != 'missing-independent': value['activity_evidence'] = dict(activity)
        if damage == 'different-independent': value['activity_evidence']['completed_round_trips'] = 1
        stdout.write(json.dumps(value))
        return result
    monkeypatch.setattr(host.subprocess, 'run', verifier)
    assert host.status(f.output)['status'] == 'INCOMPLETE'
    if damage:
        with pytest.raises(ValueError): host.qualify(f.output)
        assert not (f.output / 'qualification.json').exists()
    else:
        assert host.qualify(f.output)['status'] == 'PASSED'
        assert prerequisite_reads
        saved = json.loads((f.output / 'qualification.json').read_text())
        assert saved['trials'][0]['activity_evidence'] == activity
        (f.root / 'owner/options.db').write_bytes(b'changed')
        assert host.status(f.output)['status'] == 'INCOMPLETE'
