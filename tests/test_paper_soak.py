import importlib.util
import asyncio
import json
import sqlite3
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

SPEC = importlib.util.spec_from_file_location(
    "paper_soak", Path(__file__).resolve().parents[1] / "scripts/paper-soak.py"
)
soak = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(soak)


@pytest.mark.parametrize('observation,shutdown,final_evidence', [
    (False, False, False), (True, False, False), (False, True, False),
    (True, True, False), (True, True, True), (False, False, True), (False, True, True),
])
def test_soak_retains_primary_and_drain_failures_without_replacing_the_cause(
    observation, shutdown, final_evidence
):
    from soak_worker import connected, observed_worker
    async def scenario():
        stop = asyncio.Event()
        cleaned = []
        metrics = {}
        first = ValueError('test observation failure')
        details = [{'component': 'PUBLISHER', 'stage': 'RUNNING', 'error_class': 'TimeoutError',
                    'frames': [{'file': 'app/mixed/dashboard_snapshot.py', 'line': 372}]}]
        drain = connected.ComponentFailure('CONNECTED_COMPONENT_STOPPED:PUBLISHER', details)
        last = OSError('test resource evidence failure')
        async def worker():
            await stop.wait()
            cleaned.append('worker')
            if shutdown:
                raise drain
            return {'feed_recoveries': 0}
        def finalize():
            cleaned.append('evidence')
            if final_evidence:
                raise last
        task = asyncio.create_task(worker())
        try:
            async with observed_worker(task, stop, metrics, finalize=finalize):
                if observation:
                    raise first
        except BaseException as exc:
            assert exc is (first if observation else drain if shutdown else last)
        else:
            assert not (observation or shutdown or final_evidence)
        assert task.done() and stop.is_set() and cleaned == ['worker', 'evidence']
        records = metrics.get('failure_evidence', [])
        assert [r['phase'] for r in records] == [
            phase for active, phase in ((observation, 'OBSERVATION'), (shutdown, 'SHUTDOWN'),
                                        (final_evidence, 'FINAL_EVIDENCE')) if active]
        assert 'test observation failure' not in json.dumps(records)
        if shutdown:
            assert next(r for r in records if r['phase'] == 'SHUTDOWN')['components'] == details
        else:
            assert metrics['feed_recoveries'] == 0
    asyncio.run(scenario())


def test_soak_cancellation_still_drains_and_retains_component_cause():
    from soak_worker import connected, observed_worker
    async def scenario():
        stop = asyncio.Event()
        metrics = {}
        async def worker():
            await stop.wait()
            raise connected.ComponentFailure('CONNECTED_COMPONENT_STOPPED:PUBLISHER', [
                {'component': 'PUBLISHER', 'error_class': 'MemoryError', 'frames': []}])
        task = asyncio.create_task(worker())
        with pytest.raises(asyncio.CancelledError):
            async with observed_worker(task, stop, metrics):
                raise asyncio.CancelledError()
        assert task.done()
        assert metrics['failure_evidence'][0]['error_class'] == 'CancelledError'
        assert metrics['failure_evidence'][1]['components'][0]['error_class'] == 'MemoryError'
    asyncio.run(scenario())


@pytest.mark.parametrize('field,message', [('native', 'Native acceptance failure'),
                                         ('runtime', 'Runtime failure'),
                                         ('publication', 'Publication failure')])
def test_soak_stops_on_recorded_failure_without_waiting_for_duration(field, message):
    from soak_worker import reject_recorded_failure
    report = {'runtime_timing': {'by_status': {}}, 'runtime_failures': [],
              'publication_failures': []}
    reject_recorded_failure(report)  # Missing fills alone are not a terminal failure.
    if field == 'native':
        report['runtime_timing']['by_status']['NATIVE_ACCEPT:FAILED'] = 1
    else:
        report[field + '_failures'] = [{'error_class': 'TimeoutError'}]
    with pytest.raises(AssertionError, match=message):
        reject_recorded_failure(report)


def test_unavailable_timing_preserves_the_failure_instead_of_a_secondary_keyerror():
    from soak_worker import reject_recorded_failure
    with pytest.raises(ValueError, match='SOAK_RUNTIME_TIMING_UNAVAILABLE:TimeoutError'):
        reject_recorded_failure({'runtime_timing': {'status': 'UNAVAILABLE', 'reason': 'TimeoutError'},
                                 'runtime_failures': [], 'publication_failures': []})


@pytest.mark.parametrize('field,message', [('dropped', 'Timing records dropped'),
                                         ('write_failures', 'Timing write failure')])
def test_soak_stops_on_irrecoverable_timing_health_without_waiting_for_terminal(field, message):
    from soak_worker import reject_recorded_failure

    storage = {'kind': 'DETACHED', 'writers_not_closed': 1, 'dropped': 0, 'write_failures': 0}
    report = {'runtime_timing': {'by_status': {}, 'storage': storage},
              'runtime_failures': [], 'publication_failures': []}
    reject_recorded_failure(report)  # A live writer is expected during observation.
    storage[field] = 1
    with pytest.raises(AssertionError, match=message):
        reject_recorded_failure(report)


@pytest.mark.parametrize('reason', ['ORIGINAL_PLAN_DEADLINE_EXPIRED',
                                  'NATIVE_DEADLINE_EXPIRED_BEFORE_SUBMISSION'])
def test_soak_rejects_terminal_loss_of_its_only_fixture_entry(reason):
    from soak_worker import reject_recorded_failure

    report = {'runtime_timing': {'by_status': {}}, 'runtime_failures': [],
              'publication_failures': [],
              'first_decisions': [{'cycle_key': 'fixture-entry', 'stored_status': 'COMPLETE',
                                   'status': ['HOLD'], 'reason': [reason],
                                   'entry_timely': True}],
              'run_execution': {'entry_fills': 0, 'completed_round_trips': 0}}
    # Without this exact fixture expectation, a timely HOLD is legitimate.
    reject_recorded_failure(report)
    metrics = {}
    with pytest.raises(AssertionError, match='Known fixture entry failed: ' + reason):
        reject_recorded_failure(report, fixture_entry_cycle='fixture-entry', metrics=metrics)
    assert metrics['fixture_entry_failure']['status'] == ['HOLD']
    assert metrics['fixture_entry_failure']['reason'] == [reason]


@pytest.mark.parametrize('where', ['first_decisions', 'decisions'])
@pytest.mark.parametrize('key,stored,status', [
    ('another-entry', 'COMPLETE', ['HOLD']),
    ('fixture-entry', 'STARTED', ['HOLD']),
    ('fixture-entry', 'COMPLETE', ['OPEN']),
])
def test_soak_does_not_confuse_unrelated_pending_or_open_decisions_with_failure(
    where, key, stored, status
):
    from soak_worker import reject_recorded_failure

    report = {'runtime_timing': {'by_status': {}}, 'runtime_failures': [],
              'publication_failures': [], where: [
                  {'cycle_key': key, 'stored_status': stored, 'status': status,
                   'reason': ['ENTRY_MODEL_HOLD_OR_REJECTED']}],
              'run_execution': {'entry_fills': 0, 'completed_round_trips': 0}}
    reject_recorded_failure(report, fixture_entry_cycle='fixture-entry')


def test_soak_finds_fixture_failure_after_first_decision_summary():
    from soak_worker import reject_recorded_failure

    report = {'runtime_timing': {'by_status': {}}, 'runtime_failures': [],
              'publication_failures': [], 'first_decisions': [], 'decisions': [
                  {'cycle_key': 'fixture-entry', 'stored_status': 'COMPLETE',
                   'status': ['HOLD'], 'reason': ['ORIGINAL_PLAN_DEADLINE_EXPIRED']}]}
    with pytest.raises(AssertionError, match='Known fixture entry failed'):
        reject_recorded_failure(report, fixture_entry_cycle='fixture-entry')


@pytest.mark.parametrize('damage', ['MISSING', 'INVALID_JSON', 'TOO_LARGE'])
def test_fixture_guard_retains_reporter_evidence_failure_without_calling_it_a_rejected_trade(damage):
    from soak_worker import reject_recorded_failure, reports

    key = 'degen:5977368:portfolio:0'
    raw = {'MISSING': None, 'INVALID_JSON': 'invalid'}.get(damage)
    if damage == 'TOO_LARGE':
        raw = json.dumps({'status': 'OPEN', 'private': 'x' * reports.MAX_DECISION_BYTES})
    with sqlite3.connect(':memory:') as db:
        db.execute('CREATE TABLE execution_option_opportunities(cycle_key,result_json)')
        db.execute('INSERT INTO execution_option_opportunities VALUES(?,?)', (key, raw))
        before = db.total_changes
        decision = reports.decision_evidence(db, key)
        assert db.total_changes == before
    report = {'runtime_timing': {'by_status': {}}, 'runtime_failures': [],
              'publication_failures': [], 'decisions': [
                  {'cycle_key': key, 'stored_status': 'COMPLETE', **decision}]}
    metrics = {}
    with pytest.raises(ValueError, match='SOAK_FIXTURE_EVIDENCE_UNAVAILABLE:' + damage):
        reject_recorded_failure(report, fixture_entry_cycle=key, metrics=metrics)
    failure = metrics['fixture_entry_failure']
    assert failure['cycle_key'] == key and failure['stored_status'] == 'COMPLETE'
    assert failure['evidence_issue'] == damage and failure['evidence_available'] is False
    assert failure['evidence_bytes'] == (len(raw.encode()) if raw is not None else None)
    assert not failure['status'] and not failure['reason']
    assert len(json.dumps(failure)) < 512 and 'private' not in json.dumps(failure)


def test_fixture_failure_metadata_excludes_prose_and_non_native_identifiers():
    from soak_worker import reject_recorded_failure

    private = 'PRIVATE_PATH /var/secret'
    report = {'runtime_timing': {'by_status': {}}, 'runtime_failures': [],
              'publication_failures': [], 'decisions': [{
                  'cycle_key': private, 'stored_status': 'COMPLETE', 'status': ['HOLD'],
                  'reason': [private], 'evidence_issue': private, 'evidence_bytes': private}]}
    metrics = {}
    with pytest.raises(AssertionError, match='Known fixture entry failed: OUTCOME_UNAVAILABLE') as caught:
        reject_recorded_failure(report, fixture_entry_cycle=private, metrics=metrics)
    assert 'PRIVATE' not in json.dumps(metrics) + str(caught.value)
    assert metrics['fixture_entry_failure']['cycle_key'] is None
    assert metrics['fixture_entry_failure']['evidence_bytes'] is None


@pytest.fixture
def isolated(monkeypatch):
    monkeypatch.setattr(soak, "sys", SimpleNamespace(flags=SimpleNamespace(isolated=True)))


@pytest.mark.parametrize("seconds", [0, 59, 23401, True, 75.5])
def test_reject_invalid_duration_before_creating_state(isolated, tmp_path, seconds):
    output = tmp_path / "new"
    with pytest.raises(ValueError, match="DURATION"):
        soak.run(output, seconds, 68)
    assert not output.exists()


@pytest.mark.parametrize('failed_trial', [None, 1, 2, 3])
def test_repeated_entry_retains_distinct_attempts_and_stops_at_failure(tmp_path, monkeypatch, failed_trial):
    monkeypatch.setattr(soak, 'validate', lambda *args: {'application_manifest_sha256': 'same'})
    calls = []
    def attempt(output, seconds, seed, **kwargs):
        calls.append(output)
        output.mkdir()
        (output / 'entry-diagnostic.json').write_text(json.dumps({
            'status': 'RECORDED', 'decision_status': 'OPEN', 'stored_status': 'COMPLETE',
            'clocks': {'deadline': 'original'}, 'cycle_timing': {'status': 'COMPLETE', 'spans': [
                {'phase': 'NATIVE_ACCEPT_SPAWN', 'status': 'COMPLETE', 'remaining_at_start_seconds': 3},
                {'phase': 'NATIVE_ACCEPT_TRANSPORT', 'status': 'COMPLETE', 'elapsed_seconds': 1}]}}))
        assert seconds == 335 and seed == 112 and kwargs['cpus'] == 1
        return {'status': 'FAILED' if len(calls) == failed_trial else 'PASSED', 'child_exit_code': 0}
    monkeypatch.setattr(soak, 'run', attempt)
    result = soak.repeat(tmp_path / 'series', 335, 112)
    assert result['status'] == ('FAILED' if failed_trial else 'PASSED')
    assert len(calls) == (failed_trial or 3) and len(set(calls)) == len(calls)
    assert json.loads((tmp_path / 'series/series.json').read_text()) == result


def test_repeat_does_not_continue_after_marginal_entry_or_exception(tmp_path, monkeypatch):
    monkeypatch.setattr(soak, 'validate', lambda *args: {})
    def attempt(output, *args, **kwargs):
        output.mkdir()
        (output / 'entry-diagnostic.json').write_text('{}')
        return {'status': 'PASSED'}
    monkeypatch.setattr(soak, 'run', attempt)
    result = soak.repeat(tmp_path / 'marginal', 335, 112)
    assert result['status'] == 'FAILED' and len(result['trials']) == 1
    def interrupted(*args, **kwargs):
        raise KeyboardInterrupt
    monkeypatch.setattr(soak, 'run', interrupted)
    with pytest.raises(KeyboardInterrupt):
        soak.repeat(tmp_path / 'interrupted', 335, 112)
    assert json.loads((tmp_path / 'interrupted/series.json').read_text())['status'] == 'FAILED'


def test_reject_existing_account_without_modification(isolated, tmp_path):
    evidence = tmp_path / "existing.db"
    evidence.write_bytes(b"retain")
    with pytest.raises(ValueError, match="EXISTING_OUTPUT"):
        soak.run(tmp_path, 75, 68)
    assert evidence.read_bytes() == b"retain"
    assert list(tmp_path.iterdir()) == [evidence]


def test_reject_symlink_and_checkout_output(isolated, tmp_path):
    output = tmp_path / "alias"
    output.symlink_to(tmp_path / "absent")
    with pytest.raises(ValueError, match="OUTPUT"):
        soak.run(output, 75, 68)
    with pytest.raises(ValueError, match="OUTSIDE_CHECKOUT"):
        soak.run(soak.ROOT / "new", 75, 68)


def test_reject_network_before_import_or_state_creation(isolated, tmp_path, monkeypatch):
    original = Path.read_text

    def read(path, *args, **kwargs):
        if str(path) == "/proc/net/dev":
            return "header\nheader\n lo: 0\n eth0: 0\n"
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read)
    output = tmp_path / "new"
    with pytest.raises(ValueError, match="NETWORK_NAMESPACE"):
        soak.run(output, 75, 68)
    assert not output.exists()


def test_reject_mismatched_proc_before_import_or_state_creation(isolated, tmp_path, monkeypatch):
    original = Path.read_text

    def read(path, *args, **kwargs):
        if str(path) == "/proc/net/dev":
            return "header\nheader\n lo: 0\n"
        if str(path) == "/proc/self/stat":
            return str(soak.os.getpid() + 1) + " (python) R 0"
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read)
    output = tmp_path / "new"
    with pytest.raises(ValueError, match="PID_NAMESPACE_REQUIRES_MATCHING_PROC_MOUNT"):
        soak.run(output, 75, 68)
    assert not output.exists()


def test_cgroup_memory_distinguishes_process_memory_from_file_and_tmpfs_charges(tmp_path):
    from soak_memory import cgroup_memory

    for name, value in {'current': '900', 'peak': '1024', 'max': '1073741824',
                        'events': 'oom 1\noom_kill 1\nunknown 99\n',
                        'stat': 'anon 600\nfile 250\nshmem 200\nslab 50\nunknown 0\n'}.items():
        (tmp_path / ('memory.' + name)).write_text(value)
    result = cgroup_memory(tmp_path)
    assert result['current_bytes'] == 900 and result['peak_bytes'] == 1024
    assert result['max_bytes'] == 1073741824
    assert result['events'] == {'oom': 1, 'oom_kill': 1}
    assert result['stat'] == {'anon': 600, 'file': 250, 'shmem': 200, 'slab': 50}
    (tmp_path / 'memory.max').write_text('max')
    assert cgroup_memory(tmp_path)['max_bytes'] is None
    (tmp_path / 'memory.events').write_text('oom_kill -1')
    assert cgroup_memory(tmp_path) == {'status': 'UNAVAILABLE'}
    assert cgroup_memory(tmp_path / 'absent') == {'status': 'UNAVAILABLE'}


@pytest.mark.parametrize("cpus", [0, 2, 3, True])
def test_cpu_comparison_cannot_expand_available_affinity(cpus, tmp_path, monkeypatch):
    monkeypatch.setattr(soak, "validate", lambda *_: {})
    monkeypatch.setattr(soak.os, "sched_getaffinity", lambda _: {7})
    output = tmp_path / "new"
    with pytest.raises(ValueError, match="CPU_AFFINITY"):
        soak.run(output, 90, 68, cpus=cpus)
    assert not output.exists()


@pytest.mark.parametrize('memory_mib', [0, 512, 4096, True, 2048.0])
def test_invalid_memory_allowance_is_rejected_before_state_creation(memory_mib, tmp_path):
    with pytest.raises(ValueError, match='MEMORY_MUST_BE'):
        soak.run(tmp_path / 'new', 335, 112, memory_mib=memory_mib)
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize('cpus,memory_mib', [(1, 1024), (2, 2048)])
def test_memory_allowance_reaches_actual_child_bootstrap(tmp_path, monkeypatch, cpus, memory_mib):
    if len(soak.os.sched_getaffinity(0)) < cpus:
        pytest.skip('This local bootstrap check requires two available CPUs')
    root = tmp_path / 'source'
    for folder in ('tests', 'scripts', 'examples', 'app/mixed', 'app/execution'):
        (root / folder).mkdir(parents=True)
    for name in ('paper_health.py', 'sqlite_copy.py'):
        (root / 'app/mixed' / name).write_text('')
    (root / 'app/execution/telemetry_store.py').write_text('')
    (root / 'scripts/paper-soak-proof.py').write_text(
        (soak.ROOT / 'scripts/paper-soak-proof.py').read_text())
    # The real isolated subprocess runs this stub instead of a trading workload.
    # It verifies parameter transport; it does not qualify runtime or memory use.
    (root / 'tests/soak_worker.py').write_text(
        'import json,os,app,tests.soak_worker\n'
        'def run(output,seconds,seed_mib,**kwargs):\n'
        '    data=dict(status="PASSED",logical_cpus=len(os.sched_getaffinity(0)),**kwargs)\n'
        '    (output/"progress.json").write_text(json.dumps(data))\n')
    monkeypatch.setattr(soak, 'ROOT', root)
    monkeypatch.setattr(soak, 'validate', lambda *a: {'application_manifest_sha256': 'stub'})
    result = soak.run(tmp_path / 'run', 335, 112, cpus=cpus, memory_mib=memory_mib)
    progress = json.loads((tmp_path / 'run/progress.json').read_text())
    assert result['status'] == 'PASSED'
    assert progress['memory_limit_bytes'] == result['memory_limit_bytes'] == memory_mib * 1024**2
    assert progress['logical_cpus'] == result['logical_cpus'] == cpus


@pytest.mark.parametrize("cpus, percent", [(1, 60.0), (2, 30.0)])
def test_cpu_window_includes_reaped_child_and_excludes_setup(cpus, percent):
    from soak_worker import cpu_window

    result = cpu_window((100, 25, 20, 11, 5), (110, 28, 20.5, 13, 5.5), cpus)
    assert result == {
        "elapsed_seconds": 10, "worker_user_seconds": 3, "worker_system_seconds": .5,
        "reaped_child_user_seconds": 2, "reaped_child_system_seconds": .5,
        "average_busy_cores": .6, "average_allocated_cpu_percent": percent,
    }


def test_capacity_seed_uses_distinct_history_and_preserves_restore_verification(tmp_path):
    from soak_worker import seed_capacity
    from test_option_execution import NOW, owned

    with owned(tmp_path) as (engine, _, _):
        engine.journal.enable_restore_fence(now=NOW)
        with engine.journal.write() as db:
            db.execute("CREATE TABLE execution_runtime_timings("
                       "id INTEGER PRIMARY KEY,started_at TEXT,payload_json TEXT)")
        count = seed_capacity(engine.journal, 1)
        with engine.journal.read(verify_restore=True) as db:
            rows = db.execute("SELECT payload_json FROM execution_runtime_timings").fetchall()
        assert len(rows) == count > 200
        assert len({row[0] for row in rows}) == count
        assert sum(len(row[0].encode()) for row in rows) >= 1024**2
        assert all(json.loads(row[0])["version"] == "synthetic-capacity-padding-v2" for row in rows)


@pytest.mark.parametrize("allowance", [-1, 4, True, 1.5])
def test_invalid_recovery_allowance_leaves_output_absent(tmp_path, monkeypatch, allowance):
    monkeypatch.setattr(soak, "validate", lambda *_: {})
    output = tmp_path / "new"
    with pytest.raises(ValueError, match="FEED_RECOVERY_ALLOWANCE"):
        soak.run(output, 90, 68, max_feed_recoveries=allowance)
    assert not output.exists()


def test_scan_coverage_needs_both_original_evaluations_in_the_expected_slot():
    from soak_worker import BASE, decision_coverage

    def scan(symbol, at):
        return {"version": "degen-completed-bars-v1", "symbol": symbol, "evaluated_at": at.isoformat()}

    first = int(BASE.timestamp()) // 300
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE execution_option_runtime_slots(slot,status)")
        db.execute("CREATE TABLE execution_option_opportunities(cycle_key,started_at,status,result_json)")
        for i in range(6):
            at = BASE + timedelta(minutes=5 * i)
            if i == 3:
                continue
            db.execute("INSERT INTO execution_option_runtime_slots VALUES(?,?)",
                       (first+i, "SKIPPED" if i == 2 else "COMPLETE"))
            values = [scan("SPY", at), scan("QQQ", BASE if i == 1 else at)]
            db.execute("INSERT INTO execution_option_opportunities VALUES(?,?,?,?)",
                       (f"degen:{first+i}:portfolio:0", at.isoformat(), "COMPLETE",
                        "damaged" if i == 4 else json.dumps({"status": "HOLD", "scans": values})))
        result = decision_coverage(db, BASE, 1500)
        assert (result["expected"], result["evaluated"], result["coverage_percent"]) == (5, 1, 20)
        assert [row["runtime_status"] for row in result["unmeasured_slots"]] == [
            "COMPLETE", "SKIPPED", "MISSING", "COMPLETE"]
        assert not result["target_met"]
        assert decision_coverage(db, BASE, 300)["target_met"]


def test_opening_restore_profile_clips_overlaps_and_counts_only_whole_call_cpu():
    from soak_restore_profile import OpeningRestoreProfile

    profile = OpeningRestoreProfile(None, [0])
    profile.spans = [(1, 3, .6, True, "earlier"), (3, 5, 1.5, True, "tick"),
                     (4, 5, .3, False, "reader"), (5.5, 8, 1., True, "later")]
    assert profile.window(2, 6) == {
        "window_seconds": 4, "wall_seconds_with_digest_running": 3.5,
        "wholly_contained_calls": 2, "owner_thread_cpu_seconds": 1.5,
        "background_cpu_seconds": .3, "owner_thread_calls": {"tick": 1},
    }


def test_opening_restore_profile_refuses_unverified_and_truncated_windows():
    from soak_worker import BASE
    from soak_restore_profile import OpeningRestoreProfile

    profile = OpeningRestoreProfile(BASE, [10.])
    assert profile.report(None, {"status": "PARTIAL"})["status"] == "UNMEASURED"
    with sqlite3.connect(":memory:") as db:
        db.execute("CREATE TABLE execution_events(kind,client_id,occurred_at,sequence)")
        db.execute("CREATE TABLE execution_portfolio_orders(client_id,play_id,approval_json)")
        quote = {"source_at": BASE.isoformat(), "received_at": (BASE + timedelta(seconds=1)).isoformat()}
        db.execute("INSERT INTO execution_portfolio_orders VALUES('op','op',?)",
                   (json.dumps({"inputs": {"quote": quote}}),))
        db.execute("INSERT INTO execution_events VALUES('PORTFOLIO_RESERVED','op',?,1)",
                   ((BASE + timedelta(seconds=4)).isoformat(),))
        profile.first_omitted = 13.
        assert profile.report(db, {"status": "OBSERVED"})["reason"] == "OPENING_OUTSIDE_PROFILE"
        profile.first_omitted = 15.
        result = profile.report(db, {"status": "OBSERVED"})
        assert result["status"] == "OBSERVED"
        assert result["source_to_reservation"]["window_seconds"] == 4
        assert result["receipt_to_reservation"]["window_seconds"] == 3
