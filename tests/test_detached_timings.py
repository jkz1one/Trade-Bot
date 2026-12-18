"""Stopped migration, non-authoritative failures and unchanged financial guards."""

import asyncio
import multiprocessing
import os
import shutil
import sqlite3
from threading import Event, Thread
import time
from contextlib import closing, contextmanager
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest
from test_option_execution import NOW, enter, intent_for, ledger, owned, underlying_at
from test_paper_session_report import module as reports
from test_timing_journal import generation, runtime

from app.execution import restore, telemetry_writer
from app.execution import telemetry_store as store
from app.execution.economics import CostPolicy, UsageEvidence
from app.execution.engine import ExecutionBlocked
from app.execution.telemetry_writer import DetachedTimings
from app.execution.timing_journal import MAX_PENDING
from app.options import runtime_timing as timing
from app.options.engine import OptionExecution
from app.options.models import OptionProposal


def financial(journal):
    with journal.read(verify_restore=True) as db:
        names = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
                 if r[0] not in {store.TIMINGS, store.TABLE, "execution_restore_binding"}]
        return {name: [tuple(r) for r in db.execute(f'SELECT * FROM "{name}" ORDER BY rowid')]
                for name in names}


def seed(path):
    with owned(path) as (engine, venue, data):
        journal = engine.journal
        with journal.write() as db:
            db.execute("CREATE TABLE execution_option_runtime_slots(slot INTEGER PRIMARY KEY,"
                       "session TEXT NOT NULL,status TEXT NOT NULL,reason TEXT,started_at TEXT NOT NULL,completed_at TEXT)")
            db.execute("INSERT INTO execution_option_runtime_slots VALUES(7,'fixture','COMPLETE',NULL,?,?)",
                       (NOW.isoformat(), NOW.isoformat()))
        with timing.root(runtime(engine), 'CYCLE', slot=7):
            pass
    return SimpleNamespace(journal=journal, venue=venue, data=data,
                           limits=engine.limits, policy=engine.policy)


def observe(journal):
    with journal.read(verify_restore=True) as db:
        return reports.stored_runtime_timing_evidence(db, journal.path, NOW.isoformat(), NOW.isoformat())


def test_atomic_migration_keeps_all_financial_rows_and_archived_clocks(tmp_path):
    s = seed(tmp_path)
    before, revision = financial(s.journal), generation(s.journal)
    with s.journal.read() as db:
        original = [tuple(r) for r in db.execute('SELECT * FROM execution_runtime_timings')]
    receipt = store.migrate_stopped(s.journal.path, now=NOW)
    assert receipt['status'] == 'MIGRATED' and receipt['archive_count'] == 1
    assert financial(s.journal) == before and generation(s.journal) == revision + 1
    with store.connect_store(s.journal.path, receipt) as db:
        assert [tuple(r) for r in db.execute('SELECT * FROM execution_runtime_timings')] == original
    result = observe(s.journal)
    assert result['measured'] == 1 and result['storage']['archive'] == 'CONTENT_VERIFIED'
    assert result['coverage']['cycles']['matched'] == 1
    assert result['storage']['qualification_ready'] is False
    assert store.migrate_stopped(s.journal.path, now=NOW)['status'] == 'ALREADY_MIGRATED'
    assert generation(s.journal) == revision + 1
    with closing(sqlite3.connect(restore.authority_path(s.journal.path))) as db:
        assert db.execute('SELECT schema FROM restore_authority').fetchone()[0] != restore.AUTHORITY_SCHEMA


@pytest.mark.parametrize('damage', [None, 'archive', 'identity', 'wrong-lease', 'active-owner'])
def test_stopped_timing_audit_requires_owner_lease_and_full_original_archive(tmp_path, monkeypatch, damage):
    import fcntl
    s = seed(tmp_path)
    binding = store.migrate_stopped(s.journal.path, now=NOW)
    path = store.store_path(s.journal.path)
    if damage in ('archive', 'identity'):
        with closing(sqlite3.connect(path)) as db:
            if damage == 'archive':
                db.execute('DROP TRIGGER archive_no_update')  # Inject a damaged retained copy.
                db.execute("UPDATE execution_runtime_timings SET payload_json='{}'")
            else:
                db.execute("UPDATE telemetry_identity SET telemetry_id='changed'")
            db.commit()
    before = {p: p.read_bytes() for p in (s.journal.path, path)}
    lock = s.journal.path.with_name(s.journal.path.name + '.runtime.lock')
    lock.touch(exist_ok=True)
    other = tmp_path / 'unrelated.lock'
    other.touch()
    with lock.open('rb') as holder, (other if damage == 'wrong-lease' else lock).open('rb') as lease:
        if damage == 'active-owner':
            fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
        def no_copy(*args, **kwargs):
            pytest.fail('Stopped telemetry must not use the private-copy path')
        monkeypatch.setattr(reports, 'connection', no_copy)
        with s.journal.read(verify_restore=True) as db:
            value = reports.stored_runtime_timing_evidence(
                db, s.journal.path, NOW.isoformat(), NOW.isoformat(), stopped_lease=lease.fileno())
        if damage is None:
            assert value['status'] == 'OBSERVED'
            assert value['storage']['archive'] == 'CONTENT_VERIFIED'
            assert value['storage']['read_view'] == 'STOPPED_NATIVE_READ_TRANSACTION'
            assert value['storage']['telemetry_id'] == binding['telemetry_id']
            with pytest.raises(BlockingIOError):
                fcntl.flock(holder, fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:
            assert value['status'] == 'UNAVAILABLE'
    assert all(p.read_bytes() == raw for p, raw in before.items())


def test_detached_trace_never_uses_a_financial_commit(tmp_path):
    s = seed(tmp_path)
    receipt = store.migrate_stopped(s.journal.path, now=NOW)
    with OptionExecution.open(s.journal.path, s.limits, s.policy, s.venue, now=NOW) as engine:
        before = generation(engine.journal)
        with timing.root(runtime(engine), 'TICK'):
            pass
        engine.journal.flush_timings()
        assert generation(engine.journal) == before
        assert isinstance(engine.journal.runtime_timings, DetachedTimings)
        assert engine.journal.runtime_timings.health() == {
            'pending': 0, 'dropped': 0, 'failures': 0, 'last_error': None, 'writer_alive': False}
        with engine.journal.read(verify_restore=True) as db:
            assert not db.execute("SELECT 1 FROM sqlite_master WHERE name='execution_runtime_timings'").fetchone()
    with store.connect_store(s.journal.path, receipt) as db:
        assert db.execute("SELECT status FROM telemetry_writers").fetchone()[0] == 'CLOSED'
    result = observe(s.journal)
    assert result['trace_storage'] == {'DETACHED': 1, 'COALESCED': 1}
    assert result['measured'] == 2 and result['storage']['writers_not_closed'] == 0


@pytest.mark.parametrize('release_reader', [True, False])
def test_diagnostic_reader_contention_is_bounded_without_acknowledging_uncommitted_rows(
        tmp_path, monkeypatch, release_reader):
    s = seed(tmp_path)
    binding = store.migrate_stopped(s.journal.path, now=NOW)
    writer = DetachedTimings(s.journal.path, binding)
    monkeypatch.setattr(writer, '_notify', lambda: None)
    record = writer.start(NOW.isoformat(), {'status': 'COMPLETE', **writer.storage_metadata})
    busy = Event()
    original = telemetry_writer.connect_store

    @contextmanager
    def observed(*args, **kwargs):
        try:
            with original(*args, **kwargs) as db:
                yield db
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorcode == sqlite3.SQLITE_BUSY:
                busy.set()
            raise

    monkeypatch.setattr(telemetry_writer, 'connect_store', observed)
    with store.connect_store(s.journal.path, binding) as reader:
        # This genuine read transaction blocks the writer's DELETE-mode commit.
        assert reader.execute('SELECT COUNT(*) FROM execution_runtime_timings').fetchone()[0] == 1
        worker = Thread(target=writer._write_once, kwargs={'closing': True})
        started = time.monotonic()
        worker.start()
        assert busy.wait(2), 'Expected an actual SQLite lock conflict'
        assert record.row_id is None  # Never acknowledge a failed COMMIT.
        if not release_reader:
            worker.join(2)
            assert not worker.is_alive()
            assert 0.5 <= time.monotonic() - started < 2
            assert writer.health()['failures'] == 1 and writer.pending
    worker.join(2)
    assert not worker.is_alive()
    if release_reader:
        assert writer.health()['failures'] == 0
        assert not writer.pending and record.row_id is not None
        with store.connect_store(s.journal.path, binding) as db:
            assert db.execute('SELECT COUNT(*) FROM execution_runtime_timings').fetchone()[0] == 2
            assert tuple(db.execute('SELECT status,failures,pending FROM telemetry_writers').fetchone()) == ('CLOSED', 0, 0)
    else:
        writer._write_once(closing=True)
        # Later persistence cannot erase the earlier exhausted write budget.
        with store.connect_store(s.journal.path, binding) as db:
            assert tuple(db.execute('SELECT status,failures,pending FROM telemetry_writers').fetchone()) == ('CLOSED', 1, 0)


@pytest.mark.parametrize('change', ['financial', 'rollback', 'binding', 'downgrade'])
def test_new_version_keeps_tamper_rollback_and_downgrade_guards(tmp_path, change):
    s = seed(tmp_path)
    store.migrate_stopped(s.journal.path, now=NOW)
    backup = tmp_path / 'older.db'
    shutil.copyfile(s.journal.path, backup)
    with (OptionExecution.open(s.journal.path, s.limits, s.policy, s.venue, now=NOW) as engine,
          engine.journal.write()):
        pass
    if change == 'rollback':
        shutil.copyfile(backup, s.journal.path)
    elif change == 'downgrade':
        with sqlite3.connect(restore.authority_path(s.journal.path)) as db:
            db.execute('UPDATE restore_authority SET schema=?', (restore.AUTHORITY_SCHEMA,))
    else:
        with sqlite3.connect(s.journal.path) as db:
            db.execute("UPDATE execution_control SET halt_reason='changed'" if change == 'financial'
                       else "UPDATE execution_telemetry_binding SET archive_count=0")
    with pytest.raises(ValueError), OptionExecution.open(s.journal.path, s.limits, s.policy, s.venue, now=NOW):
        pass


def test_migration_refuses_active_owner_and_live_runtime_without_writes(tmp_path):
    with owned(tmp_path) as (engine, _, _):
        with pytest.raises(BlockingIOError):
            store.migrate_stopped(engine.journal.path, now=NOW)
        assert not store.store_path(engine.journal.path).exists()
        with engine.journal.write() as db:
            db.execute("CREATE TABLE execution_option_runtime(status TEXT)")
            db.execute("INSERT INTO execution_option_runtime VALUES('RUNNING')")
    before = financial(engine.journal)
    with pytest.raises(ValueError, match='STOPPED_OWNER'):
        store.migrate_stopped(engine.journal.path, now=NOW)
    assert financial(engine.journal) == before
    assert not store.store_path(engine.journal.path).exists()


def test_interrupted_transaction_retains_old_pair_and_does_not_adopt_orphan(tmp_path, monkeypatch):
    s = seed(tmp_path)
    before, revision = financial(s.journal), generation(s.journal)
    def fail(db):
        raise sqlite3.OperationalError('injected commit preparation failure')
    monkeypatch.setattr(restore, 'advance', fail)
    with pytest.raises(sqlite3.OperationalError):
        store.migrate_stopped(s.journal.path, now=NOW)
    assert financial(s.journal) == before and generation(s.journal) == revision
    assert store.store_path(s.journal.path).exists()
    with pytest.raises(FileExistsError):
        store.migrate_stopped(s.journal.path, now=NOW)


@pytest.mark.parametrize('change', ['missing', 'foreign', 'archive'])
def test_bad_diagnostics_cannot_change_financial_state_or_erase_denominator(tmp_path, change):
    s = seed(tmp_path)
    store.migrate_stopped(s.journal.path, now=NOW)
    before = financial(s.journal)
    path = store.store_path(s.journal.path)
    if change == 'missing':
        path.unlink()
    else:
        with sqlite3.connect(path) as db:
            if change == 'foreign':
                db.execute("UPDATE telemetry_identity SET telemetry_id='foreign'")
            else:
                db.execute('DROP TRIGGER archive_no_update')
                db.execute("UPDATE execution_runtime_timings SET payload_json='{}'")
    result = observe(s.journal)
    assert result['status'] == 'UNAVAILABLE'
    assert result['coverage']['cycles']['committed'] == 1
    assert result['coverage']['cycles']['without_matched_trace'] == 1
    assert financial(s.journal) == before


def test_bounded_queue_and_unfinished_records_are_explicit(tmp_path, monkeypatch):
    s = seed(tmp_path)
    receipt = store.migrate_stopped(s.journal.path, now=NOW)
    writer = DetachedTimings(s.journal.path, receipt)
    monkeypatch.setattr(writer, '_notify', lambda: None)
    for _ in range(MAX_PENDING + 1):
        writer.start(NOW.isoformat(), {'status': 'RUNNING', **writer.storage_metadata})
    assert writer.health()['pending'] == MAX_PENDING and writer.health()['dropped'] == 1
    writer._write_once(closing=True)
    result = observe(s.journal)
    assert result['status'] == 'PARTIAL' and result['missing_or_invalid'] == MAX_PENDING
    assert result['storage']['dropped'] == 1


def test_diagnostic_write_failure_preserves_paid_usage_latch_and_protective_exit(tmp_path):
    cost = CostPolicy(total_budget='1', daily_budget='.1', max_call_cost='.01')
    with owned(tmp_path, cost_policy=cost) as (engine, venue, data):
        engine.begin_model_attempt('paid-hold', 'a' * 64, now=NOW)
        usage = UsageEvidence(request_id='test-request', model='gpt-6-luna', input_tokens=1000, output_tokens=100)
        engine.record_model_usage('paid-hold', usage, OptionProposal(action='HOLD', thesis='No setup'), now=NOW)
        buy = enter(engine, venue, data)
        crossed = underlying_at(data, bid='598.8', ask='598.9')
        assert engine.assess(data['quote'], crossed, now=NOW)['exit_reason'] == 'UNDERLYING_INVALIDATION'
        path, limits, policy = engine.journal.path, engine.limits, engine.policy
    before = financial(engine.journal)
    store.migrate_stopped(path, now=NOW)
    assert financial(engine.journal) == before
    with sqlite3.connect(store.store_path(path)) as db:
        db.execute("CREATE TRIGGER injected_full BEFORE INSERT ON execution_runtime_timings "
                   "BEGIN SELECT RAISE(ABORT,'database or disk is full'); END")
    with OptionExecution.open(path, limits, policy, venue, now=NOW) as restarted:
        assert restarted.journal.report(now=NOW)['economics']['known_cost'] == '0.00015'
        with timing.root(runtime(restarted), 'TICK'):
            exited = asyncio.run(restarted.protective_tick(data['quote'], data['underlying'], now=NOW))
        assert exited['status'] == 'OPEN', exited
        sell = intent_for(restarted, exited['client_id'])
        venue.fill(sell, sell.quantity, data['quote'], NOW, fill_id='protective')
        assert restarted.reconcile(venue.snapshot(NOW), now=NOW)['reconciled']
        assert ledger(restarted).position is None and sell.quantity == buy.quantity
        restarted.journal.flush_timings()
        assert restarted.journal.runtime_timings.health()['failures'] > 0
        assert restarted.journal.runtime_timings.health()['pending'] == 1
    result = observe(restarted.journal)
    assert result['status'] == 'PARTIAL' and result['storage']['write_failures'] > 0
    assert result['storage']['writers_not_closed'] == 1


def _crash_migration(path, after_commit):
    if not after_commit:
        original = restore.advance
        def crash(db):
            original(db)
            os._exit(71)
        restore.advance = crash
    store.migrate_stopped(path, now=NOW)
    os._exit(72)


@pytest.mark.parametrize('after_commit', [False, True])
def test_process_death_at_migration_switch_keeps_one_verifiable_version(tmp_path, after_commit):
    s = seed(tmp_path)
    before = financial(s.journal)
    child = multiprocessing.get_context('fork').Process(target=_crash_migration, args=(s.journal.path, after_commit))
    child.start()
    child.join(10)
    assert child.exitcode == (72 if after_commit else 71)
    # Writable open lets SQLite recover hot rollback journals after process death.
    with (OptionExecution.open(s.journal.path, s.limits, s.policy, s.venue, now=NOW) as engine,
          engine.journal.read(verify_restore=True) as db):
        assert bool(store.binding(db)) is after_commit
    # Engine open may add recovery observations, so compare before reopening too
    # narrowly would miss the important invariants: original accounting/controls.
    after = financial(s.journal)
    for name in ('execution_control', 'execution_orders', 'execution_fills', 'execution_model_calls'):
        assert after[name] == before[name]
    if after_commit:
        assert store.migrate_stopped(s.journal.path, now=NOW)['status'] == 'ALREADY_MIGRATED'
        assert observe(s.journal)['storage']['archive'] == 'CONTENT_VERIFIED'
    else:
        with pytest.raises(FileExistsError):
            store.migrate_stopped(s.journal.path, now=NOW)


def test_actual_sqlite_full_does_not_roll_back_a_financial_commit(tmp_path, monkeypatch):
    s = seed(tmp_path)
    store.migrate_stopped(s.journal.path, now=NOW)
    with OptionExecution.open(s.journal.path, s.limits, s.policy, s.venue, now=NOW) as engine:
        writer = engine.journal.runtime_timings
        monkeypatch.setattr(writer, '_notify', lambda: None)
        writer._write_once()  # Persist writer identity before the injected capacity loss.
        original = telemetry_writer.connect_store
        @contextmanager
        def full(*args, **kwargs):
            with original(*args, **kwargs) as db:
                pages = db.execute('PRAGMA page_count').fetchone()[0]
                assert db.execute(f'PRAGMA max_page_count={pages}').fetchone()[0] == pages
                yield db
        monkeypatch.setattr(telemetry_writer, 'connect_store', full)
        before = generation(engine.journal)
        with timing.root(runtime(engine), 'TICK'):
            timing.CURRENT.get()['padding'] = 'x' * 60000
            with engine.journal.write() as db:
                engine.journal.event(db, NOW, 'FULL_DISK_FINANCIAL_MARKER', {})
        writer._write_once(closing=True)
        assert writer.health()['last_error'] == 'SQLITE_FULL'
        assert writer.pending and generation(engine.journal) == before + 1
        with engine.journal.read(verify_restore=True) as db:
            assert db.execute("SELECT COUNT(*) FROM execution_events WHERE kind='FULL_DISK_FINANCIAL_MARKER'").fetchone()[0] == 1
    result = observe(s.journal)
    assert result['storage']['writers_not_closed'] == 1
    assert result['storage']['qualification_ready'] is False


def test_unsettled_cost_survives_migration_and_settles_once(tmp_path):
    cost = CostPolicy(total_budget='1', daily_budget='.1', max_call_cost='.01')
    with owned(tmp_path, cost_policy=cost) as (engine, venue, _):
        engine.begin_model_attempt('unsettled', 'a' * 64, now=NOW)
        path, limits, policy = engine.journal.path, engine.limits, engine.policy
    store.migrate_stopped(path, now=NOW)
    with OptionExecution.open(path, limits, policy, venue, now=NOW) as engine:
        assert engine.journal.report(now=NOW)['economics']['unknown_calls'] == 1
        with pytest.raises(ExecutionBlocked):
            engine.begin_model_attempt('another', 'b' * 64, now=NOW)
        usage = UsageEvidence(request_id='test-request', model='gpt-6-luna', input_tokens=1000, output_tokens=100)
        hold = OptionProposal(action='HOLD', thesis='No setup')
        for _ in range(2):
            assert engine.record_model_usage('unsettled', usage, hold, now=NOW) == Decimal('.00015')
        assert engine.journal.report(now=NOW)['economics']['known_cost'] == '0.00015'


def test_unknown_native_ack_survives_version_switch_and_never_resubmits(tmp_path):
    with owned(tmp_path) as (engine, venue, data):
        venue.fault = 'LOST_ACK'
        prepared = engine.prepare('uncertain', data['proposal'], data['quote'], data['underlying'], now=NOW)
        client = prepared['client_id']
        at = NOW + timedelta(seconds=3.5)
        assert asyncio.run(engine.dispatch(client, data['quote'], data['underlying'], now=at)) == 'UNKNOWN'
        path, limits, policy = engine.journal.path, engine.limits, engine.policy
    assert venue.submit_count == 1
    store.migrate_stopped(path, now=NOW)
    with OptionExecution.open(path, limits, policy, venue, now=at) as engine:
        assert asyncio.run(engine.dispatch(client, data['quote'], data['underlying'], now=at)) == 'UNKNOWN'
        venue.fault = 'NONE'
        assert engine.reconcile(venue.snapshot(at), now=at)['reconciled']
        assert engine.journal.report(now=at)['halted']
        assert venue.submit_count == 1


def test_migrated_mixed_owner_publishes_two_plays_without_diagnostic_authority(tmp_path):
    from test_connected_runtime import digest
    from test_dashboard_snapshot import AT, owner, publisher, view

    source, settings = owner(tmp_path, positions=True)
    store.migrate_stopped(source / 'options.db', now=AT + timedelta(seconds=2))
    expected, before = view(source / 'options.db', settings), digest(source)
    destination = tmp_path / 'display'
    p = publisher(source, destination)
    try:
        result = p.publish()
    finally:
        p.close()
    assert result['status'] == 'PUBLISHED' and result['held_plays'] == 2
    assert not result['execution_authority'] and not result['source_modified']
    assert view(destination / 'options.db', settings) == expected
    assert digest(source) == before
    assert not store.store_path(destination / 'options.db').exists()
