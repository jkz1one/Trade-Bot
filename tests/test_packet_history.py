"""Exact history, restore fencing and native consumers across explicit compaction."""

import asyncio
import base64
import json
import sqlite3
import subprocess
import sys
import zlib
from datetime import timedelta

import pytest
from test_detached_timings import NOW, seed
from test_paper_soak_promotion import initialized as initialized  # noqa: PLC0414
from test_robinhood_read_mapping import schemas as schemas  # noqa: PLC0414

from app.execution import packet_history as packets, restore, telemetry_store


def rows(journal):
    with journal.read(verify_restore=True) as db:
        result = {}
        for table in packets.TABLES:
            result[table] = packets.portable_rows(
                db, table, "sequence packet_hash packet_json accepted_at status",
                db.execute(f"SELECT * FROM {table} ORDER BY sequence"))
        return result


@pytest.fixture
def history(tmp_path):
    state = seed(tmp_path)
    with state.journal.write() as db:
        for table in packets.TABLES:
            db.execute(f"CREATE TABLE {table}(sequence INTEGER PRIMARY KEY,packet_hash TEXT NOT NULL,"
                       "packet_json TEXT NOT NULL,accepted_at TEXT NOT NULL,status TEXT NOT NULL)")
            for i in range(3):
                # Retain exact whitespace and Unicode, not just JSON equivalence.
                raw = json.dumps({"sequence": i + 1, "evidence": ["original-évidence"] * 100},
                                 ensure_ascii=False, indent=1)
                db.execute(f"INSERT INTO {table} VALUES(?,?,?,?,?)",
                           (i + 1, str(i) * 64, raw, NOW.isoformat(), "DELIVERED"))
    telemetry_store.migrate_stopped(state.journal.path, now=NOW)
    return state


def test_explicit_migration_preserves_exact_packets_and_metadata_and_deduplicates(history):
    before = rows(history.journal)
    with history.journal.read() as db:
        money = tuple(db.execute("SELECT * FROM execution_control").fetchone())
        original_hash = restore._digest(db)
    result = packets.migrate_stopped(history.journal.path, now=NOW)
    assert result["unique_payloads"] == 3
    assert result["rows"] == dict.fromkeys(packets.TABLES, 3)
    assert result["encoded_bytes"] < result["original_packet_bytes"]
    assert rows(history.journal) == before
    with history.journal.read(verify_restore=True) as db:
        assert tuple(db.execute("SELECT * FROM execution_control").fetchone()) == money
        assert packets.binding(db)["source_state_hash"] == original_hash
    pair = [history.journal.path, restore.authority_path(history.journal.path)]
    unchanged = [p.read_bytes() for p in pair]
    assert packets.migrate_stopped(history.journal.path, now=NOW)["status"] == "ALREADY_MIGRATED"
    assert [p.read_bytes() for p in pair] == unchanged


def test_legacy_reads_and_new_writes_remain_inline_until_explicit_migration(history):
    with history.journal.write() as db:
        assert packets.store(db, '{"legacy":true}') == '{"legacy":true}'
        assert packets.resolve(db, '{"legacy":true}') == '{"legacy":true}'
        assert packets.binding(db) is None
    packets.migrate_stopped(history.journal.path, now=NOW)
    with history.journal.write() as db:
        raw = '{"sequence":4,"kind":"MARKET"}'
        reference = packets.store(db, raw)
        for table in packets.TABLES:
            db.execute(f"INSERT INTO {table} VALUES(4,?,?,?,'DELIVERED')",
                       ("a" * 64, packets.store(db, raw), NOW.isoformat()))
        assert reference.startswith(packets.PREFIX)
    with history.journal.read(verify_restore=True) as db:
        assert db.execute(f"SELECT COUNT(*) FROM {packets.PAYLOADS}").fetchone()[0] == 4
        assert packets.resolve(db, reference) == raw


@pytest.mark.parametrize("change", ["payload", "reference", "delete_payload", "binding", "metadata"])
def test_out_of_band_mutation_still_blocks_every_financial_write(history, change):
    packets.migrate_stopped(history.journal.path, now=NOW)
    queries = {
        "payload": f"UPDATE {packets.PAYLOADS} SET encoded=encoded || 'AAAA'",
        "reference": f"UPDATE {packets.TABLES[0]} SET packet_json='{{}}' WHERE sequence=1",
        "delete_payload": f"DELETE FROM {packets.PAYLOADS} WHERE rowid=1",
        "binding": f"UPDATE {packets.BINDING} SET source_state_hash='{('f' * 64)}'",
        "metadata": f"UPDATE {packets.TABLES[0]} SET status='BLOCKED' WHERE sequence=1",
    }
    with sqlite3.connect(history.journal.path) as raw:
        raw.execute(queries[change])
    before = restore.authority_path(history.journal.path).read_bytes()
    with pytest.raises(ValueError, match="RESTORED_OR_CHANGED"):
        with history.journal.write():
            pytest.fail("A changed history cannot admit a write")
    assert restore.authority_path(history.journal.path).read_bytes() == before


@pytest.mark.parametrize("which", ["migration", "later_write"])
def test_journal_only_rollback_cannot_undo_migration_or_a_later_write(history, which):
    if which == "later_write":
        packets.migrate_stopped(history.journal.path, now=NOW)
    previous = history.journal.path.read_bytes()
    if which == "migration":
        packets.migrate_stopped(history.journal.path, now=NOW)
    else:
        with history.journal.write() as db:
            packets.store(db, '{"later":true}')
    history.journal.path.write_bytes(previous)
    with pytest.raises(ValueError, match="RESTORE_AUTHORITY_BINDING_MISMATCH|RESTORED_OR_CHANGED"):
        with history.journal.read(verify_restore=True):
            pass


def test_older_runtime_cannot_adopt_new_authority(history, monkeypatch):
    packets.migrate_stopped(history.journal.path, now=NOW)
    monkeypatch.setattr(packets, "binding", lambda db: None)
    with pytest.raises(ValueError, match="RESTORE_AUTHORITY_BINDING_MISMATCH"):
        with history.journal.read(verify_restore=True):
            pass


def test_failed_authority_update_rolls_back_all_migration_changes(history):
    before = rows(history.journal)
    authority = restore.authority_path(history.journal.path)
    with sqlite3.connect(authority) as db:
        db.execute("CREATE TRIGGER stop BEFORE UPDATE ON restore_authority "
                   "BEGIN SELECT RAISE(ABORT,'injected authority failure'); END")
    with pytest.raises(sqlite3.IntegrityError, match="injected authority failure"):
        packets.migrate_stopped(history.journal.path, now=NOW)
    assert rows(history.journal) == before
    with history.journal.read(verify_restore=True) as db:
        assert packets.binding(db) is None
        assert not db.execute("SELECT 1 FROM sqlite_master WHERE name=?", (packets.PAYLOADS,)).fetchone()


def test_process_crash_before_commit_recovers_original_pair(history):
    before = rows(history.journal)
    script = """
import os,sys
from datetime import datetime
from app.execution import packet_history as p
original=p._migrate
def crash(db, now):
    original(db, now)
    os._exit(86)
p._migrate=crash
p.migrate_stopped(sys.argv[1],now=datetime.fromisoformat(sys.argv[2]))
"""
    result = subprocess.run([sys.executable, "-c", script, str(history.journal.path), NOW.isoformat()],
                            timeout=20, capture_output=True)
    assert result.returncode == 86, result.stderr.decode()
    # A writable connection performs SQLite hot-journal recovery before verify.
    with history.journal.write() as db:
        assert packets.binding(db) is None
    assert rows(history.journal) == before


def test_active_owner_lease_rejects_migration(history):
    import fcntl
    with open(str(history.journal.path) + ".runtime.lock", "rb") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(BlockingIOError):
            packets.migrate_stopped(history.journal.path, now=NOW)
    with history.journal.read(verify_restore=True) as db:
        assert packets.binding(db) is None


@pytest.mark.parametrize("damage", ["missing", "bad_base64", "trailing", "truncated", "length", "codec", "bomb"])
def test_decoder_rejects_damaged_evidence_even_without_a_restore_scan(history, damage):
    packets.migrate_stopped(history.journal.path, now=NOW)
    with history.journal.write() as db:
        reference = db.execute(f"SELECT packet_json FROM {packets.TABLES[0]} WHERE sequence=1").fetchone()[0]
        key = packets.reference_hash(reference)
        if damage == "missing":
            db.execute(f"DELETE FROM {packets.PAYLOADS} WHERE sha256=?", (key,))
        else:
            encoded = db.execute(f"SELECT encoded FROM {packets.PAYLOADS} WHERE sha256=?", (key,)).fetchone()[0]
            compressed = base64.b64decode(encoded)
            updates = {
                "bad_base64": ("encoded", "!invalid"),
                "trailing": ("encoded", base64.b64encode(compressed + b"extra").decode()),
                "truncated": ("encoded", base64.b64encode(compressed[:-1]).decode()),
                "length": ("raw_bytes", 1),
                "codec": ("codec", "unknown"),
                "bomb": ("encoded", base64.b64encode(zlib.compress(b"x" * (packets.MAX_BYTES + 1))).decode()),
            }
            column, value = updates[damage]
            db.execute(f"UPDATE {packets.PAYLOADS} SET {column}=? WHERE sha256=?", (value, key))
        with pytest.raises(ValueError, match="PACKET_HISTORY_PAYLOAD_INVALID"):
            packets.resolve(db, reference)


def test_representation_preserves_existing_packet_size_limit(history):
    from app.options.runtime import MAX_PACKET_BYTES
    assert packets.MAX_BYTES == MAX_PACKET_BYTES
    packets.migrate_stopped(history.journal.path, now=NOW)
    with history.journal.write() as db:
        raw = "x" * MAX_PACKET_BYTES
        assert packets.resolve(db, packets.store(db, raw)) == raw
        with pytest.raises(ValueError, match="SIZE_INVALID"):
            packets.store(db, raw + "x")


def test_native_history_restart_exports_display_and_session_report_are_equivalent(initialized, schemas):
    import continuous_lifecycle as workload
    from app.mixed.continuous_feed import ContinuousFeed
    from app.mixed.dashboard_snapshot import copy_display_tables
    from app.mixed.runtime import stored_inputs
    from app.options.runtime_cli import existing_runtime
    from app.options.scope_runtime import stored_inputs as scope_inputs
    from test_paper_session_report import module as reports

    output, _ = initialized
    settings, policy = workload.proof_module().fixture_settings(output)
    times = [workload.BASE]
    feed = ContinuousFeed(output / "collector", policy, schemas, create=True)
    try:
        with existing_runtime(output / "owner", clock=lambda: times[0]) as (runtime, _):
            asyncio.run(workload.seed_history(runtime, feed, settings, policy, times,
                                              right="CALL", inputs=3, snapshots=12))
            journal = runtime.c.engine.journal
            with journal.read(verify_restore=True) as db:
                original = (stored_inputs(db, times[0]), scope_inputs(db, times[0]))
                packets_before = {table: [r[0] for r in db.execute(f"SELECT packet_json FROM {table} ORDER BY sequence")]
                                  for table in packets.TABLES}
            finances = workload.financial_state(runtime.c.engine, times[0])
    finally:
        feed.close()
    start, end = (workload.BASE - timedelta(seconds=1)).isoformat(), times[0].isoformat()
    report_before = reports.report(output, start, end)
    assert report_before["accepted_packet"] is not None
    telemetry_store.migrate_stopped(journal.path, now=times[0])
    packets.migrate_stopped(journal.path, now=times[0])
    with existing_runtime(output / "owner", clock=lambda: times[0]) as (runtime, _):
        after = workload.financial_state(runtime.c.engine, times[0])
        workload.same_account(finances, after, ("cash", "settled_cash", "positions", "submit_count", "model_costs"))
        with runtime.c.engine.journal.read(verify_restore=True) as db:
            assert (stored_inputs(db, times[0]), scope_inputs(db, times[0])) == original
            for table in packets.TABLES:
                assert [packets.resolve(db, r[0]) for r in db.execute(f"SELECT packet_json FROM {table} ORDER BY sequence")] == packets_before[table]
    report_after = reports.report(output, start, end)
    for key in ("accepted_packet", "account_total_fills", "current_control", "runtime_evidence"):
        assert report_after[key] == report_before[key]
    # The display must retain just its referenced payloads, not the full archive.
    with sqlite3.connect(":memory:") as db:
        db.execute("ATTACH DATABASE ? AS owner", (str(journal.path),))
        copy_display_tables(db)
        db.row_factory = sqlite3.Row
        assert db.execute(f"SELECT COUNT(*) FROM {packets.PAYLOADS}").fetchone()[0] == 1
        reference = db.execute(f"SELECT packet_json FROM {packets.TABLES[0]}").fetchone()[0]
        assert packets.resolve(db, reference) == packets_before[packets.TABLES[0]][-1]
