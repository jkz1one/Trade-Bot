"""Disposable sustained PAPER fixture; only external market/advice are synthetic."""

import asyncio
import hashlib
import importlib.util
import json
import os
import re
import resource
import sqlite3
import stat
import subprocess
import sys
import time
from contextlib import asynccontextmanager, closing, contextmanager, nullcontext
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from soak_diagnostics import entry_diagnostic, resource_window, resources
from soak_memory import cgroup_memory
from test_observed_profile_lifecycle import market_reader
from test_option_observer import PASSWORD
from test_paper_session_report import module as reports
from test_robinhood_read_mapping import schemas

from app.execution.economics import UsageEvidence
from app.execution.failure import failure_details
from app.mixed import connected_runtime as connected
from app.mixed.continuous_feed import ContinuousFeed
from app.mixed.dashboard_reader import MAX_PUBLICATION_AGE, create_app
from app.mixed.dashboard_worker import DashboardWorker, STARTUP_SECONDS
from app.mixed.dashboard_snapshot import DashboardPublisher, file_identity
from app.options import entry_judgment, position_judgment
from app.options.engine import fingerprint
from app.options.entry_reasoning import plan_class
from app.options.runtime_cli import initialize

NOMINAL_SECONDS = 21480  # 10:00 to 16:00, less the daily launcher's 120s cushion.
BASE = datetime(2026, 10, 28, 14, tzinfo=UTC)


def activity_reader(at, policy, target=None):
    """A fixed synthetic tape with later setups; completed bars never change.

    The original six-bar opening remains. Subsequent bars continue by one cent
    and ten percent volume, instead of repeating a flat last bar forever. This
    is deliberately eligible lifecycle input, not strategy-performance evidence.
    """
    from loaded_lifecycle import targeted_reader

    reader = targeted_reader(at, policy, 'CALL', target)

    async def capture(capture_policy, **kwargs):
        result = await reader(capture_policy, **kwargs)
        for observation in result.observations:
            if observation['label'] != 'history':
                continue
            for row in observation['raw']['structuredContent']['data']['results']:
                bars = row['bars']
                for index in range(6, len(bars)):
                    prior = bars[index - 1]
                    close = Decimal(prior['close_price']) + Decimal('.01')
                    bars[index] = bars[index] | {
                        'open_price': prior['close_price'], 'close_price': str(close),
                        'high_price': str(close + Decimal('.10')),
                        'low_price': str(Decimal(prior['close_price']) - Decimal('.10')),
                        'volume': prior['volume'] * 11 // 10,
                    }
        return result

    return capture


async def check_activity_market(output, settings, policy, schema, slots):
    """Reject a broken deterministic schedule before the measured workload.

    This separate collector checks fixture inputs through native normalization,
    scanning and contract selection. It neither trades nor proves elapsed time.
    """
    from app.options.degen import scan_degen
    from app.options.runtime import read_packet
    from app.options.selection import plan_contract_reads
    from app.robinhood.schedule import XNYSCalendar

    rows = []
    result = {'status': 'CHECKING', 'scope': 'SYNTHETIC_INPUT_SCHEDULE_ONLY',
              'provider_calls': False, 'live_enabled': False, 'samples': rows}
    feed = ContinuousFeed(output / 'activity-input-check', policy, schema, create=True)
    try:
        for slot in slots:
            at = BASE + timedelta(seconds=slot * 300 + 1)
            window = XNYSCalendar().current_window(at)
            delivered = await feed.tick(now=at, source_settings=settings, window=window,
                                        reader=activity_reader(at, policy))
            if delivered['status'] != 'DELIVERED':
                raise ValueError('ACTIVITY_FIXTURE_INPUT_UNAVAILABLE')
            packet = read_packet(feed.directory / 'feed.json')
            inventories = {i.symbol: i for i in packet.frame.inventories}
            if {h.symbol for h in packet.frame.histories} != set(settings.setup.symbols):
                raise ValueError('ACTIVITY_FIXTURE_HISTORY_COVERAGE')
            for history in packet.frame.histories:
                scan = scan_degen(history, settings.setup, window, now=packet.recorded_at)
                plan = plan_contract_reads(scan, inventories[history.symbol], settings.selection,
                                           settings.limits, now=packet.recorded_at)
                sample = {'slot': slot, 'symbol': history.symbol,
                          'confirmed': [o.family for o in scan.observations if o.status == 'CONFIRMED'],
                          'issues': list(scan.issues), 'plan_issues': list(plan.issues),
                          'contracts': len(plan.instruments),
                          'setups': [o.model_dump(mode='json') for o in scan.observations]}
                rows.append(sample)
                if scan.issues or plan.issues or not plan.instruments:
                    raise ValueError('ACTIVITY_FIXTURE_SCHEDULE_INELIGIBLE')
        result['status'] = 'ELIGIBLE_SYNTHETIC_SCHEDULE'
        return result
    except BaseException:
        result['status'] = 'FAILED'
        raise
    finally:
        feed.close()
        save(output / 'activity-input-check.json', result)


def completed_duration(seconds, elapsed):
    """Elapsed-time evidence is independent of the separately checked CPU quota."""
    if elapsed < seconds:
        raise ValueError('ACTIVITY_MEASURED_DURATION_INCOMPLETE')
    return 'OBSERVED' if seconds >= NOMINAL_SECONDS else 'NOT_RUN'


def awaiting_initial_publication(directory, binding, initial_identity, elapsed):
    """The prepared stopped snapshot is not a live read or a startup failure."""
    identity = file_identity(directory / 'options.db', binding['reader_uid'], binding['reader_gid'])
    if identity != initial_identity:
        return False
    if not 0 <= elapsed < MAX_PUBLICATION_AGE:
        raise ValueError('SOAK_FIRST_PUBLICATION_DEADLINE')
    return True


def retain_failure(metrics, error, phase):
    """Keep the original failure and component causes even if draining also fails."""
    record = {'phase': phase, **failure_details(error)}
    if isinstance(error, connected.ComponentFailure):
        record['error_class'] = 'ComponentFailure'
        # The supervisor already strips messages, locals and credentials.
        record['components'] = error.details[:16]
    metrics.setdefault('failure_evidence', []).append(record)


@asynccontextmanager
async def observed_worker(task, stop, metrics, *, finalize=lambda: None):
    primary = None
    try:
        yield
    except BaseException as exc:
        primary = exc
        retain_failure(metrics, exc, 'OBSERVATION')
        raise
    finally:
        stop.set()
        pending = None
        try:
            outcome = await asyncio.wait_for(task, 60)
            metrics['feed_recoveries'] = outcome['feed_recoveries']
        except BaseException as exc:
            retain_failure(metrics, exc, 'SHUTDOWN')
            if primary is None:
                pending = exc
        try:
            finalize()
        except BaseException as exc:
            retain_failure(metrics, exc, 'FINAL_EVIDENCE')
            if primary is None and pending is None:
                pending = exc
        if pending is not None:
            raise pending


def require_supported_timing_proof(report, *, verifier=None):
    timing = report.get('runtime_timing') or {}
    if ((timing.get('storage') or {}).get('kind') == 'DETACHED'
            or 'DETACHED' in (timing.get('trace_storage') or {})):
        assert verifier is not None, 'DETACHED_TELEMETRY_TERMINAL_PROOF_REQUIRED'
        assert verifier()['status'] == 'TERMINAL_TIMING_VERIFIED', 'TERMINAL_VERIFICATION_REQUIRED'


def require_entry_diagnostic(value):
    assert (value.get('status') == 'RECORDED' and value.get('stored_status') == 'COMPLETE'
            and value.get('decision_status') == 'OPEN' and value.get('clocks')
            and (value.get('cycle_timing') or {}).get('status') == 'COMPLETE'), (
                'COMPLETE_ORIGINAL_ENTRY_DIAGNOSTIC_REQUIRED')


def reject_recorded_failure(report, *, fixture_entry_cycle=None, metrics=None):
    """Stop on evidence that already makes the final soak gate fail."""
    timing = report.get('runtime_timing') or {}
    if timing.get('status') == 'UNAVAILABLE' or not isinstance(timing.get('by_status'), dict):
        raise ValueError('SOAK_RUNTIME_TIMING_UNAVAILABLE:' + str(timing.get('reason', 'MISSING_COUNTS'))[:120])
    assert not report["runtime_timing"]["by_status"].get("NATIVE_ACCEPT:FAILED"), "Native acceptance failure"
    assert not report["runtime_failures"], "Runtime failure"
    assert not report["publication_failures"], "Publication failure"
    storage = report['runtime_timing'].get('storage') or {}
    if storage.get('kind') == 'DETACHED':
        assert not storage.get('dropped'), 'Timing records dropped'
        assert not storage.get('write_failures'), 'Timing write failure'
    if fixture_entry_cycle is not None:
        # A completed rejection of a requested fixture entry makes its required
        # round trip impossible. Unavailable reporting evidence is a distinct
        # failure; neither pending decisions nor unrelated HOLDs prove rejection.
        for decision in (*report.get("first_decisions", []), *report.get("decisions", [])):
            if (decision.get("cycle_key") == fixture_entry_cycle
                    and decision.get("stored_status") == "COMPLETE"
                    and decision.get("status") != ["OPEN"]):
                issue = decision.get('evidence_issue')
                issue = issue if issue in ('MISSING', 'INVALID_JSON', 'TOO_LARGE') else 'UNKNOWN'
                if metrics is not None:
                    key, size = decision.get('cycle_key'), decision.get('evidence_bytes')
                    metrics['fixture_entry_failure'] = {
                        'cycle_key': key if isinstance(key, str) and re.fullmatch(
                            r'degen:[0-9]{1,12}:portfolio:[0-9]{1,6}', key) else None,
                        'stored_status': 'COMPLETE',
                        'status': reports.codes(decision.get('status')),
                        'reason': reports.codes(decision.get('reason')),
                        'evidence_available': (decision['evidence_available']
                            if type(decision.get('evidence_available')) is bool else None),
                        'evidence_issue': issue,
                        'evidence_bytes': size if type(size) is int and size >= 0 else None,
                    }
                if decision.get('evidence_available') is False:
                    raise ValueError('SOAK_FIXTURE_EVIDENCE_UNAVAILABLE:' + issue)
                reason = ";".join(reports.codes(decision.get("reason")) or ["OUTCOME_UNAVAILABLE"])
                raise AssertionError("Known fixture entry failed: " + reason)


def save(path, value):
    temporary = path.with_suffix(".pending")
    with temporary.open("w") as stream:
        json.dump(value, stream, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    temporary.chmod(0o600)
    os.replace(temporary, path)


def tree_sample(root):
    """Sample this process and descendants, not unrelated host processes."""
    processes = {}
    for item in Path("/proc").iterdir():
        if not item.name.isdigit():
            continue
        try:
            fields = (item / "stat").read_text().rsplit(")", 1)[1].split()
            processes[int(item.name)] = (
                int(fields[1]),
                int(fields[21]),
                int(fields[11]) + int(fields[12]),
            )
        except (OSError, ValueError, IndexError):
            continue
    owned = {root}
    while True:
        found = {pid for pid, (parent, _, _) in processes.items() if parent in owned}
        if found <= owned:
            break
        owned.update(found)
    return {
        "processes": len(owned),
        "rss_bytes": sum(processes[p][1] for p in owned if p in processes)
        * os.sysconf("SC_PAGE_SIZE"),
        "cpu_seconds": sum(processes[p][2] for p in owned if p in processes)
        / os.sysconf("SC_CLK_TCK"),
    }


def cpu_sample():
    worker = resource.getrusage(resource.RUSAGE_SELF)
    children = resource.getrusage(resource.RUSAGE_CHILDREN)
    return (time.monotonic(), worker.ru_utime, worker.ru_stime, children.ru_utime, children.ru_stime)


def cpu_window(start, end, cpus):
    elapsed, user, system, child_user, child_system = (b - a for a, b in zip(start, end, strict=True))
    if elapsed <= 0 or min(user, system, child_user, child_system) < 0:
        raise ValueError("CPU accounting requires an increasing observation window")
    busy = (user + system + child_user + child_system) / elapsed
    return {
        "elapsed_seconds": round(elapsed, 6),
        "worker_user_seconds": round(user, 6), "worker_system_seconds": round(system, 6),
        "reaped_child_user_seconds": round(child_user, 6),
        "reaped_child_system_seconds": round(child_system, 6),
        "average_busy_cores": round(busy, 6),
        "average_allocated_cpu_percent": round(100 * busy / cpus, 3),
    }


def decision_coverage(db, start, seconds):
    """Count expected fixture slots against both native slot and strategy originals."""
    first = int(start.timestamp()) // 300
    last = (int(start.timestamp()) + seconds - 1) // 300
    expected = set(range(first, last + 1))
    statuses = dict(db.execute(
        "SELECT slot,status FROM execution_option_runtime_slots WHERE slot BETWEEN ? AND ?",
        (first, last),
    ))
    # The fixture always uses the enrolled portfolio strategy. A protection-only
    # completion or a persisted gap does not prove that the strategy evaluated.
    scans = {}
    for key, symbol, evaluated_at in db.execute(
        "SELECT cycle_key,json_extract(s.value,'$.symbol'),json_extract(s.value,'$.evaluated_at') "
        "FROM execution_option_opportunities AS o, "
        "json_each(CASE WHEN json_valid(o.result_json) THEN o.result_json END,'$.scans') AS s "
        "WHERE o.started_at>=? AND o.started_at<? AND o.status='COMPLETE' AND s.type='object' "
        "AND json_extract(s.value,'$.version')='degen-completed-bars-v1'",
        (start.isoformat(), (start + timedelta(seconds=seconds)).isoformat()),
    ):
        try:
            at = datetime.fromisoformat(evaluated_at)
            if at.utcoffset() is None:
                continue
            slot = int(at.timestamp()) // 300
        except (TypeError, ValueError, OverflowError):
            continue
        if key == f"degen:{slot}:portfolio:0":
            scans.setdefault(slot, set()).add(symbol)
    evaluated = {slot for slot in expected if statuses.get(slot) == "COMPLETE"
                 and scans.get(slot) == {"SPY", "QQQ"}}
    missing = sorted(expected - evaluated)
    return {"expected": len(expected), "evaluated": len(evaluated),
            "coverage_percent": round(100 * len(evaluated) / len(expected), 3),
            "unmeasured_slots": [{"slot": slot, "runtime_status": statuses.get(slot, "MISSING")}
                                 for slot in missing],
            "target_met": 100 * len(evaluated) >= 99 * len(expected)}


def seed_capacity(journal, mib):
    """Labeled diagnostic padding, not fabricated measured or accounting history."""
    if not mib:
        return 0
    def payload(index):
        # Distinct small records exercise the encoding-cache capacity. Repeating
        # one large string gives unrealistically cheap scans of a grown journal.
        return json.dumps({"version": "synthetic-capacity-padding-v2", "sequence": index,
                           "padding": f"{index:08x}" * 480})
    # Even disposable diagnostic writes must advance the original restore fence.
    with journal.write() as db:
        db.execute('CREATE TABLE IF NOT EXISTS execution_runtime_timings('
                   'id INTEGER PRIMARY KEY,started_at TEXT NOT NULL,payload_json TEXT NOT NULL)')
        db.execute('CREATE INDEX IF NOT EXISTS runtime_timings_started ON execution_runtime_timings(started_at)')
        before = db.execute("SELECT COUNT(*) FROM execution_runtime_timings").fetchone()[0]
        for index in range((mib * 1024 * 1024) // len(payload(0).encode()) + 1):
            db.execute(
                "INSERT INTO execution_runtime_timings(started_at,payload_json) VALUES(?,?)",
                ((BASE - timedelta(days=1)).isoformat(), payload(index)),
            )
        return db.execute("SELECT COUNT(*) FROM execution_runtime_timings").fetchone()[0] - before


def published_pair(app, dashboard, binding, live_clock, metrics):
    """The HTTP and financial reads keep their separate clocks and guards."""
    with TestClient(app) as client:
        client.auth = ("trader", PASSWORD)
        response = client.get("/api/mixed")
        if response.status_code != 200:
            failure = {"http_status": response.status_code}
            body = response.json()
            if isinstance(body, dict):
                if body.get("detail") == "Dashboard snapshot unavailable or not updating":
                    failure["reason"] = "SNAPSHOT_GUARD_UNAVAILABLE"
                elif body.get("reason") == "STORED_EVIDENCE_UNAVAILABLE":
                    failure["reason"] = "STORED_EVIDENCE_UNAVAILABLE"
            metrics["dashboard_failure"] = failure
            raise ValueError("SOAK_DASHBOARD_UNAVAILABLE")
        if response.json().get("accounting") != "VERIFIED":
            raise ValueError("SOAK_ACCOUNTING_UNVERIFIED")
    return reports.published_report(
        dashboard, binding, BASE.isoformat(), expected_source=str(dashboard.parent / 'owner/options.db'),
        expected_destination=str(dashboard), clock_source=live_clock)


REPORT_BYTES = 16 * 1024**2  # Same bound as the retained session report reader.


def serve_activity_reader(dashboard):
    """Disposable fixture reader. The parent owns the original monotonic start."""
    from app.options.observer import OptionObserver

    binding = json.loads((dashboard / 'binding.json').read_text())
    started = None

    def clock():
        return BASE if started is None else BASE + timedelta(seconds=time.monotonic() - started)

    app = create_app(dashboard, binding, str(dashboard.parent / 'password'),
                     clock_source=clock, allow_degraded=True)
    pid = os.getpid()
    print(json.dumps({'status': 'READY', 'pid': pid, 'binding': fingerprint(binding)}), flush=True)
    scratch = dashboard.parent / 'report-copies/observation.json'
    sequence = 0
    while raw := sys.stdin.buffer.readline(512):
        request = json.loads(raw)
        sequence += 1
        if started is None:
            started = request['start']
        if (not raw.endswith(b'\n') or not 0 < started <= time.monotonic()
                or request != {'sequence': sequence, 'start': started}):
            raise ValueError('SOAK_READER_REQUEST')
        reply = {'pid': pid, 'sequence': sequence}
        diagnostics = {}

        def handled(code, _offset, exc):
            if code is OptionObserver.report.__code__:
                diagnostics['observer_failure'] = failure_details(exc)

        monitor = sys.monitoring
        monitor.use_tool_id(3, 'soak-observer-failure')
        try:
            monitor.register_callback(3, monitor.events.EXCEPTION_HANDLED, handled)
            monitor.set_events(3, monitor.events.EXCEPTION_HANDLED)
            report = published_pair(app, dashboard, binding, clock, diagnostics)
            data = json.dumps(report, allow_nan=False).encode()
            if len(data) > REPORT_BYTES:
                raise ValueError('SOAK_READER_REPORT_SIZE')
            with scratch.open('xb') as stream:
                stream.write(data)
            reply.update(status='RECORDED', sha256=hashlib.sha256(data).hexdigest())
        except Exception as exc:
            reply.update(status='FAILED', failure=failure_details(exc), **diagnostics)
        finally:
            monitor.set_events(3, 0)
            monitor.register_callback(3, monitor.events.EXCEPTION_HANDLED, None)
            monitor.free_tool_id(3)
        print(json.dumps(reply), flush=True)
        if reply['status'] == 'FAILED':
            return


class ActivityReader(DashboardWorker):
    """One installed reader per activity run. Never reuse a previous report."""

    def __init__(self, directory, binding, metrics):
        super().__init__(directory, binding)
        proof = Path(__file__).resolve().parents[1] / 'scripts/paper-soak-proof.py'
        bootstrap = ("import runpy,sys;from pathlib import Path;"
                     "runpy.run_path(sys.argv[1])['fixture_imports']();"
                     "from soak_worker import serve_activity_reader;"
                     "serve_activity_reader(Path(sys.argv[2]))")
        env = {k: os.environ[k] for k in ('PATH', 'LANG', 'LC_ALL') if k in os.environ}
        env.update(TRADER_LIVE_ENABLED='false', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1',
                   PYTEST_DISABLE_PLUGIN_AUTOLOAD='1')
        before = time.monotonic()
        try:
            self.process = subprocess.Popen(
                [sys.executable, '-IB', '-W', 'error', '-c', bootstrap, str(proof), str(directory)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                start_new_session=True, bufsize=0, env=env)
            os.set_blocking(self.process.stdin.fileno(), False)
            os.set_blocking(self.process.stdout.fileno(), False)
            ready = self.exchange(b'', before + STARTUP_SECONDS)
            if ready != {'status': 'READY', 'pid': self.process.pid, 'binding': fingerprint(binding)}:
                raise ValueError('SOAK_READER_IDENTITY')
            metrics['reader_process'] = {'pid': self.process.pid, 'owner_pid': os.getpid(),
                                         'startup_seconds': time.monotonic() - before,
                                         'pairs': 0, 'max_pair_seconds': 0, 'reaped': False}
        except BaseException:
            self.close()
            raise

    def inspect(self, start, metrics):
        record = metrics['reader_process']
        if self.process is None or self.process.poll() is not None:
            raise ValueError('SOAK_READER_EXITED')
        sequence = record['pairs'] + 1
        request = json.dumps({'sequence': sequence, 'start': start}).encode() + b'\n'
        before = time.monotonic()
        # Outer transport only. Both two-second observers and the report SQL
        # budget remain in force inside the reader, including during contention.
        reply = self.exchange(request, before + 15)
        if (type(reply.get('pid')) is not int or reply['pid'] != self.process.pid
                or type(reply.get('sequence')) is not int
                or reply['sequence'] != sequence):
            raise ValueError('SOAK_READER_IDENTITY')
        if reply.get('status') == 'FAILED':
            metrics['reader_failure'] = reply['failure']
            if 'observer_failure' in reply:
                metrics['observer_failure'] = reply['observer_failure']
            if 'dashboard_failure' in reply:
                metrics['dashboard_failure'] = reply['dashboard_failure']
                raise ValueError('SOAK_DASHBOARD_UNAVAILABLE')
            raise ValueError('SOAK_READER_FAILED')
        if set(reply) != {'status', 'pid', 'sequence', 'sha256'} or reply['status'] != 'RECORDED':
            raise ValueError('SOAK_READER_PROTOCOL')
        scratch = self.directory.parent / 'report-copies/observation.json'
        with os.fdopen(os.open(scratch, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
            info = os.fstat(stream.fileno())
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid()
                    or not 0 < info.st_size <= REPORT_BYTES):
                raise ValueError('SOAK_READER_FILE')
            data = stream.read(REPORT_BYTES + 1)
        if len(data) > REPORT_BYTES or hashlib.sha256(data).hexdigest() != reply['sha256']:
            raise ValueError('SOAK_READER_DIGEST')
        report = json.loads(data)
        if (report.get('accounting') != 'VERIFIED' or report.get('report_source') != 'PUBLISHED_DASHBOARD'
                or report['publication']['publication_state'] != 'CURRENT'
                or report['publication']['binding_sha256'] != fingerprint(self.binding)):
            raise ValueError('SOAK_READER_UNVERIFIED')
        if time.monotonic() - before > 15:
            raise TimeoutError('SOAK_READER_TRANSPORT')
        scratch.unlink()
        record.update(pairs=sequence, max_pair_seconds=max(record['max_pair_seconds'], time.monotonic() - before))
        return report


def run(output, seconds, seed_mib, *, memory_limit_bytes=1024**3, max_feed_recoveries=0,
        profile_opening_restore=False, qualification_contract=None, trial=None):
    if type(memory_limit_bytes) is not int or memory_limit_bytes not in (1024**3, 2 * 1024**3):
        raise ValueError('EXPLICIT_WORKER_MEMORY_LIMIT_REQUIRED')
    from types import SimpleNamespace

    from app.options import engine as engine_module

    proof_spec = importlib.util.spec_from_file_location(
        'soak_proof', Path(__file__).resolve().parents[1] / 'scripts/paper-soak-proof.py')
    proof = importlib.util.module_from_spec(proof_spec)
    proof_spec.loader.exec_module(proof)
    settings, policy = proof.fixture_settings(output)
    activity = (qualification_contract or {}).get('activity_profile')
    activity_slots = proof.module('paper-soak-host').activity_slots(qualification_contract['profile']) if activity else ()
    schema = schemas.__wrapped__(SimpleNamespace())
    if activity:
        asyncio.run(check_activity_market(output, settings, policy, schema, activity_slots))
    owner, collector, dashboard = (output / p for p in ("owner", "collector", "dashboard"))
    # Host /evidence is a disk bind; /tmp is a 256-MiB tmpfs charged to the
    # same 1-GiB worker. A full report copy must not duplicate the growing
    # journal in RAM. Keep both source and all report queries unchanged.
    report_scratch = output / 'report-copies'
    report_scratch.mkdir(mode=0o700)
    key, password = output / "synthetic-key", output / "password"
    for path, value in ((key, "offline-never-transmitted"), (password, PASSWORD)):
        path.write_text(value)
        path.chmod(0o600)
    now = [BASE - timedelta(minutes=5)]
    def clock():
        return now[0]
    initialize(owner, settings, clock=clock)
    ContinuousFeed(collector, policy, schema, create=True).close()
    policy_file, schema_file = output / "policy.json", output / "schemas.json"
    for path, value in ((policy_file, policy), (schema_file, schema)):
        path.write_text(value.model_dump_json())
        path.chmod(0o600)
    with connected.existing_runtime(owner, clock=clock) as (initial, _):

        async def prepare():
            stop, ready = asyncio.Event(), asyncio.Event()
            task = asyncio.create_task(initial.run(stop, ready=ready))
            await asyncio.wait_for(ready.wait(), 15)
            stop.set()
            await task

        asyncio.run(prepare())
        seed_rows = seed_capacity(initial.c.engine.journal, seed_mib)
    if qualification_contract is not None:
        from app.execution.telemetry_store import migrate_stopped

        migrate_stopped(owner / 'options.db', now=clock())
        if activity:
            from app.execution import incremental_restore, packet_history
            packet_history.migrate_stopped(owner / 'options.db', now=clock())
            incremental_restore.migrate_stopped(owner / 'options.db', now=clock())
    initial_bytes = (owner / "options.db").stat().st_size
    now[0] = BASE
    publisher = DashboardPublisher(
        owner, dashboard, os.getuid(), os.getgid(), create=True, clock_source=clock
    )
    try:
        publisher.publish()
        binding = publisher.binding
    finally:
        publisher.close()
    initial_publication = file_identity(dashboard / 'options.db', os.getuid(), os.getgid())

    cpu_count = len(os.sched_getaffinity(0))
    metrics = {
        "version": "paper-soak-result-v1",
        "status": "RUNNING",
        "synthetic": True,
        "provider_calls": False,
        "model_service_calls": False,
        "report_copy_storage": "EVIDENCE_DIRECTORY",
        "live_enabled": False,
        "planned_seconds": seconds,
        "nominal_worker_seconds": NOMINAL_SECONDS,
        "wall_clock_full_duration": "PENDING" if seconds >= NOMINAL_SECONDS else "NOT_REQUESTED",
        "nominal_cpu_profile": cpu_count == 1,
        "source_seed": {
            "kind": "labeled diagnostic padding, not month-history proof",
            "rows": seed_rows,
            "initial_database_bytes": initial_bytes,
        },
        "memory_enforcement": "sampled aggregate RSS ceiling; not a kernel cgroup",
        "memory_limit_bytes": memory_limit_bytes,
        "logical_cpus": cpu_count,
        "max_feed_recoveries": max_feed_recoveries,
        "native_snapshot_calls": 0,
        "native_snapshot_failures": 0,
        "native_snapshot_max_seconds": 0,
        "capture_attempts": 0,
        "entry_model_calls": 0,
        "fixture_entry_cycle": None,
        "management_model_calls": 0,
        "dashboard_reads": 0,
        "report_reads": 0,
        "startup_publication_waits": 0,
        "peak_tree_rss_bytes": 0,
        "peak_processes": 0,
        "children_reaped_count": 0,
    }
    save(output / "progress.json", metrics)
    children, native_times = [], []
    original_open, original_loop = connected.existing_runtime, ContinuousFeed.run
    native_read, spawn = engine_module.run_option_process, asyncio.create_subprocess_exec
    started = [None]
    active, target = [None], [None]
    requested_entries = []
    profile = None
    if profile_opening_restore:
        from soak_restore_profile import OpeningRestoreProfile

        profile = OpeningRestoreProfile(BASE, started)

    def live_clock():
        return (
            BASE + timedelta(seconds=time.monotonic() - started[0])
            if started[0] is not None
            else now[0]
        )

    async def forbidden(*args, **kwargs):
        raise AssertionError("External transport forbidden in disposable soak")

    async def tracked_spawn(*args, **kwargs):
        child = await spawn(*args, **kwargs)
        children.append(child)
        return child

    async def measured_native(*args, **kwargs):
        before = time.monotonic()
        metrics["native_snapshot_calls"] += 1
        try:
            return await native_read(*args, **kwargs)
        except BaseException:
            metrics["native_snapshot_failures"] += 1
            raise
        finally:
            elapsed = time.monotonic() - before
            native_times.append(elapsed)
            metrics["native_snapshot_max_seconds"] = max(
                metrics["native_snapshot_max_seconds"], elapsed
            )

    async def model(request, _secret, *, broad):
        metrics["entry_model_calls"] += 1
        slot = int(request.packet.as_of.timestamp()) // 300 - int(BASE.timestamp()) // 300
        entering = slot in activity_slots if activity else metrics['entry_model_calls'] == 1
        if not entering:
            plan = entry_judgment.hold(request.packet)
        else:
            if request.packet.cycle_key in requested_entries:
                raise ValueError('ACTIVITY_DUPLICATE_ENTRY_REQUEST')
            requested_entries.append(request.packet.cycle_key)
            if metrics['fixture_entry_cycle'] is None:
                metrics["fixture_entry_cycle"] = request.packet.cycle_key
            item = request.packet.opportunities[0]
            stop = item.candidate.proposal.underlying_invalidation
            anchor = item.underlying.ask
            target[0] = {'symbol': item.underlying.symbol, 'price': str(anchor + 2 * (anchor - stop))}
            plan = plan_class(request.packet.policy)(
                decision_id=request.packet.decision_id,
                packet_hash=fingerprint(request.packet),
                action="ENTER",
                stock=False,
                scope=False,
                candidate_id=item.candidate.candidate_id,
                condition="NOW",
                underlying_invalidation=stop,
                underlying_target=anchor + 2 * (anchor - stop),
                horizon_seconds=600,
                evidence_ids=item.evidence_ids,
                thesis="Synthetic soak entry",
                uncertainty="Offline fixture",
            )
        return entry_judgment.result_for(
            request,
            plan=plan,
            count=100,
            usage=UsageEvidence(
                request_id="soak-entry-" + str(metrics["entry_model_calls"]),
                model=request.configuration.costs.model,
                input_tokens=100,
                output_tokens=20,
            ),
        )

    async def management(request, _secret):
        metrics["management_model_calls"] += 1
        return position_judgment.result_for(
            request,
            plan=position_judgment.maintain(request.packet),
            count=100,
            usage=UsageEvidence(
                request_id="soak-management-" + str(metrics["management_model_calls"]),
                model=request.configuration.costs.model,
                input_tokens=100,
                output_tokens=20,
            ),
        )

    @contextmanager
    def opened(*args, **kwargs):
        with original_open(*args, **kwargs) as pair:
            active[0] = pair[0]
            pair[0].c._model_run = model
            yield pair

    async def collect(self, stop, **kwargs):
        async def capture(capture_policy, **request):
            at = live_clock()
            metrics["capture_attempts"] += 1
            if activity:
                positions = active[0].c.engine.venue.snapshot(at).positions
                reader = activity_reader(at, policy, target[0] if positions else None)
            else:
                reader = market_reader(at, policy, exit_symbol='SPY' if (at - BASE).total_seconds() >= 30 else None)
            response = await reader(capture_policy, **request)
            # Real elapsed time, never advance the runtime clock to fit a response.
            await asyncio.sleep(max(0, (response.collected_at - live_clock()).total_seconds()))
            return response

        await original_loop(self, stop, **kwargs, reader=capture)

    async def exercise(reader):
        stop = asyncio.Event()
        args = owner, collector, policy_file, schema_file
        revision = connected.check(*args, clock_source=live_clock)[0]["owner_state"][
            "owner_revision"
        ]
        cpu_start = cpu_sample()
        started[0] = cpu_start[0]
        resource_start = resources()
        task = asyncio.create_task(
            connected.run(
                *args,
                stop,
                clock_source=live_clock,
                snapshot_directory=dashboard,
                reader_uid=os.getuid(),
                reader_gid=os.getgid(),
                resume_flat_reviewed_revision=revision,
                max_feed_recoveries=max_feed_recoveries,
            )
        )
        if reader is None:
            app = create_app(
                dashboard, binding, str(password), clock_source=live_clock, allow_degraded=True
            )

        def inspect():
            if (not metrics['report_reads'] and awaiting_initial_publication(
                    dashboard, binding, initial_publication, time.monotonic() - started[0])):
                return None
            if reader is not None:
                return reader.inspect(started[0], metrics)
            return published_pair(app, dashboard, binding, live_clock, metrics)

        next_report = 5
        diagnostic_complete = False
        def diagnostic():
            nonlocal diagnostic_complete
            if diagnostic_complete:
                return  # Retain the first completed decision's resource window.
            value = entry_diagnostic(owner / 'options.db', metrics['fixture_entry_cycle'], profile)
            value['resources'] = resource_window(resource_start, resources())
            save(output / 'entry-diagnostic.json', value)
            diagnostic_complete = (value.get('stored_status') == 'COMPLETE'
                                   and (value.get('cycle_timing') or {}).get('status') == 'COMPLETE')

        def finalize():
            if reader is not None:
                exited = reader.process.poll() is not None
                reader.close()  # Reap before sampling child CPU and final memory.
                metrics['reader_process']['reaped'] = True
                if exited and not metrics.get('failure_evidence'):
                    raise ValueError('SOAK_READER_EXITED')
            metrics["worker_window_cpu"] = cpu_window(cpu_start, cpu_sample(), cpu_count)
            metrics['worker_resource_window'] = resource_window(resource_start, resources())
            diagnostic()

        async with observed_worker(task, stop, metrics, finalize=finalize):
            while time.monotonic() - started[0] < seconds:
                if task.done():
                    await task
                    raise ValueError("SOAK_WORKER_STOPPED_EARLY")
                if reader is not None and reader.process.poll() is not None:
                    raise ValueError('SOAK_READER_EXITED')
                sample = tree_sample(os.getpid())
                metrics["children_reaped_count"] += sum(
                    child.returncode is not None for child in children
                )
                children[:] = [child for child in children if child.returncode is None]
                metrics["peak_tree_rss_bytes"] = max(
                    metrics["peak_tree_rss_bytes"], sample["rss_bytes"]
                )
                metrics["peak_processes"] = max(metrics["peak_processes"], sample["processes"])
                if sample["rss_bytes"] > metrics["memory_limit_bytes"]:
                    raise ValueError("SOAK_MEMORY_CEILING_EXCEEDED")
                elapsed = time.monotonic() - started[0]
                metrics["elapsed_seconds"] = elapsed
                metrics["cgroup_memory"] = cgroup_memory()
                metrics["source_database_bytes"] = (owner / "options.db").stat().st_size
                if elapsed >= next_report:
                    report = await asyncio.to_thread(inspect)
                    if report is None:
                        metrics['startup_publication_waits'] += 1
                        next_report = elapsed + 1
                    else:
                        metrics.setdefault('first_current_report_seconds', time.monotonic() - started[0])
                        metrics["dashboard_reads"] += 1
                        metrics["report_reads"] += 1
                        save(output / "latest-report.json", report)
                        diagnostic()  # Save the failed original clocks before the guard raises.
                        reject_recorded_failure(report, fixture_entry_cycle=metrics["fixture_entry_cycle"], metrics=metrics)
                        if activity:
                            for key in requested_entries:
                                reject_recorded_failure(report, fixture_entry_cycle=key, metrics=metrics)
                            elapsed_slots = sum(elapsed >= min((slot + 1) * 300, seconds) for slot in activity_slots)
                            if report['run_execution']['completed_round_trips'] < elapsed_slots:
                                raise ValueError('ACTIVITY_SCHEDULED_ROUND_TRIP_MISSING')
                        next_report = elapsed + 30
                save(output / "progress.json", metrics)
                await asyncio.sleep(min(1, max(0, seconds - (time.monotonic() - started[0]))))
        if reader is not None and not (
            metrics['reader_process']['reaped'] and metrics['reader_process']['pairs']
            == metrics['dashboard_reads'] == metrics['report_reads'] > 0
        ):
            raise ValueError('SOAK_READER_COVERAGE')
        metrics["elapsed_seconds"] = time.monotonic() - started[0]
        final = await asyncio.to_thread(
            reports.stopped_report, output, BASE.isoformat(), live_clock().isoformat(),
            scratch_directory=report_scratch,
        )
        save(output / "report.json", final)
        with closing(sqlite3.connect((owner / "options.db").as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("BEGIN")
            metrics["decision_coverage"] = decision_coverage(db, BASE, seconds)
            if profile is not None:
                metrics["opening_restore_profile"] = profile.report(db, final["entry_freshness"])
        assert not any(child.returncode is None for child in children), "Unreaped native child"
        assert not metrics["native_snapshot_failures"], "Native snapshot deadline/read failure"
        reject_recorded_failure(final, fixture_entry_cycle=metrics["fixture_entry_cycle"], metrics=metrics)
        assert final["run_execution"]["completed_round_trips"] >= 1, (
            "Known fixture lifecycle did not complete"
        )
        require_entry_diagnostic(json.loads((output / 'entry-diagnostic.json').read_text()))
        if qualification_contract is not None:
            window = {'start': final['window_start'], 'end': final['window_end']}
            sealed = proof.seal(output, qualification_contract, window, trial=trial)
            metrics['terminal'] = sealed
            require_supported_timing_proof(final, verifier=lambda: proof.verify(
                output, qualification_contract, expected_pin=sealed['receipt_sha256'],
                expected_window=window, trial=trial))
            if activity:
                metrics['activity_evidence'] = proof.activity_evidence(output, qualification_contract, window)
        else:
            require_supported_timing_proof(final)
        assert final["runtime_timing"]["missing_or_invalid"] == 0
        assert final["collection_timing"]["missing_or_invalid"] == 0
        assert not final["collection_timing"]["by_status"].get("FAILED"), "Capture failures"
        metrics["execution"] = final["run_execution"]
        from app.mixed.observer import MixedObserver

        view = MixedObserver(
            owner / "options.db",
            settings.limits.population_id,
            clock=live_clock,
            native_journal=True,
        ).report(limit=100)
        assert view["accounting"] == "VERIFIED" and not view["positions"], (
            "Final account not verified flat"
        )
        metrics["final_accounting"] = "VERIFIED_FLAT"
        metrics["runtime_timing"] = final["runtime_timing"]
        metrics["source_growth_bytes"] = (owner / "options.db").stat().st_size - initial_bytes
        metrics["projected_22_sessions_growth_bytes"] = round(
            max(0, metrics["source_growth_bytes"]) * NOMINAL_SECONDS / seconds * 22
        )
        metrics["projection_note"] = "Linear extrapolation only, not a month-growth pass"
        metrics["native_snapshot_p99_seconds"] = sorted(native_times)[
            max(0, __import__("math").ceil(len(native_times) * 0.99) - 1)
        ]
        metrics["native_deadline_seconds"] = settings.execution.process_timeout_seconds
        metrics["native_headroom_target_met"] = (
            metrics["native_snapshot_p99_seconds"] < settings.execution.process_timeout_seconds / 2
        )
        if not metrics["decision_coverage"]["target_met"]:
            raise AssertionError("Insufficient scheduled decision coverage")

    try:
        with pytest.MonkeyPatch.context() as patch:
            if profile is not None:
                patch.setattr("app.execution.restore._digest", profile.digest)
            patch.setattr(connected, "existing_runtime", opened)
            patch.setattr(ContinuousFeed, "run", collect)
            patch.setattr(engine_module, "run_option_process", measured_native)
            patch.setattr(asyncio, "create_subprocess_exec", tracked_spawn)
            patch.setattr("app.options.read_capture._collect_owned", forbidden)
            patch.setattr(entry_judgment, "run_entry_process", forbidden)
            patch.setattr(position_judgment, "run_position_process", management)
            with (closing(ActivityReader(dashboard, binding, metrics)) if activity
                  else nullcontext(None)) as reader:
                asyncio.run(exercise(reader))
        metrics["status"] = "PASSED"
        metrics["wall_clock_full_duration"] = completed_duration(seconds, metrics['elapsed_seconds'])
    except BaseException as exc:
        if not metrics.get('failure_evidence'):
            retain_failure(metrics, exc, 'RESULT')
        metrics.update(status="FAILED", failure_class=type(exc).__name__, failure=str(exc)[:200])
        raise
    finally:
        metrics["cgroup_memory"] = cgroup_memory()
        metrics["cpu_user_seconds"] = resource.getrusage(resource.RUSAGE_SELF).ru_utime
        metrics["cpu_system_seconds"] = resource.getrusage(resource.RUSAGE_SELF).ru_stime
        metrics["children_reaped"] = all(child.returncode is not None for child in children)
        save(output / "progress.json", metrics)
    return metrics
