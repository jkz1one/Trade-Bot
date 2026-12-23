"""Finite layout comparison; generated volume is not a lifecycle qualification.

Native APIs supply three original packets and flat snapshots. Larger cases vary
their identities while retaining their payload shapes; they are NOT new market
captures or evidence of a complete trading day. Nothing opens a deployed account.
"""

import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
import sqlite3
import statistics
import time
from types import SimpleNamespace

import continuous_lifecycle as workload
from test_paper_soak_promotion import initialized
from test_robinhood_read_mapping import schemas

from app.execution import packet_history, restore, telemetry_store
from app.mixed.continuous_feed import ContinuousFeed
from app.options.evidence import fingerprint
from app.options.runtime_cli import existing_runtime
from app.options.runtime_models import PortfolioRuntimePacket


def connection(path):
    db = sqlite3.connect(path.as_uri() + "?mode=rw", uri=True,
                         isolation_level=None, factory=restore.FencedConnection)
    db.row_factory = sqlite3.Row
    return db


def prepare(output):
    output.mkdir(mode=0o700)
    native, _ = initialized.__wrapped__(output)
    settings, policy = workload.proof_module().fixture_settings(native)
    times = [workload.BASE]
    feed = ContinuousFeed(native / "collector", policy, schemas.__wrapped__(SimpleNamespace()), create=True)
    try:
        with existing_runtime(native / "owner", clock=lambda: times[0]) as (runtime, _):
            asyncio.run(workload.seed_history(runtime, feed, settings, policy, times,
                                              right="CALL", inputs=3, snapshots=12))
    finally:
        feed.close()
    path = native / "owner/options.db"
    telemetry_store.migrate_stopped(path, now=times[0])
    return native / "owner", times[0]


def generated_volume(path, count, now):
    db = connection(path)
    try:
        restore.begin_fenced_write(db, restore.authority_path(path))
        source = db.execute("SELECT packet_json FROM execution_mixed_runtime_inputs ORDER BY sequence DESC LIMIT 1").fetchone()[0]
        original = PortfolioRuntimePacket.model_validate_json(source)
        for table in packet_history.TABLES:
            db.execute(f"DELETE FROM {table}")
        for sequence in range(1, count + 1):
            packet = original.model_copy(update={"sequence": sequence})
            raw, digest = packet.model_dump_json(), fingerprint(packet)
            db.execute("INSERT INTO execution_mixed_runtime_inputs VALUES(?,?,?,?,'DELIVERED')",
                       (sequence, digest, raw, now.isoformat()))
            db.execute("INSERT INTO execution_option_scope_runtime_inputs VALUES(?,?,?,?,NULL,'OBSERVED',NULL)",
                       (sequence, digest, raw, now.isoformat()))
        db.execute("UPDATE execution_option_runtime SET feed_sequence=?,frame_hash=? WHERE id=1", (count, digest))
        snapshot = json.loads(db.execute("SELECT payload FROM execution_snapshots ORDER BY rowid DESC LIMIT 1").fetchone()[0])
        event = db.execute("SELECT occurred_at,kind,client_id,payload FROM execution_events ORDER BY sequence DESC LIMIT 1").fetchone()
        for sequence in range(count * 4):
            identifier = f"layout-snapshot-{sequence}"
            db.execute("INSERT INTO execution_snapshots VALUES(?,?)",
                       (identifier, json.dumps(snapshot | {"snapshot_id": identifier})))
            db.execute("INSERT INTO execution_events(occurred_at,kind,client_id,payload) VALUES(?,?,?,?)", tuple(event))
        restore.advance(db)
        db.commit()
    finally:
        db.close()


def logical_hash(path):
    digest = hashlib.sha256()
    db = connection(path)
    try:
        db.execute("BEGIN")
        assert restore.status(db, restore.authority_path(path))["status"] == "VERIFIED"
        for table in packet_history.TABLES:
            digest.update(table.encode())
            for row in db.execute(f"SELECT * FROM {table} ORDER BY sequence"):
                values = list(row)
                values[2] = packet_history.resolve(db, values[2])
                digest.update(json.dumps(values, separators=(",", ":")).encode())
                digest.update(b"\n")
        return digest.hexdigest()
    finally:
        db.close()


def measure(path):
    restore._TEXT_ENCODINGS = restore._TextEncodingCache(max_bytes=32 * 1024 * 1024)
    restore._ROW_ENCODINGS = restore.RowEncodings()
    restore._prefixes = ()
    samples = []
    for sample in range(3):
        db = connection(path)
        started, cpu = time.monotonic(), time.process_time()
        try:
            restore.begin_fenced_write(db, restore.authority_path(path))
            db.execute("UPDATE execution_control SET halt_reason=? WHERE id=1",
                       (f"DISPOSABLE_LAYOUT_SAMPLE_{sample}",))
            restore.advance(db)
            db.commit()
        finally:
            db.close()
        samples.append({"wall_seconds": time.monotonic() - started,
                        "cpu_seconds": time.process_time() - cpu})
    return {"samples": samples, "warm_median_seconds": statistics.median(s["wall_seconds"] for s in samples[1:])}


def run(output):
    if not output.is_absolute() or output.resolve() != output or output.exists():
        raise ValueError("NEW_ABSOLUTE_OUTPUT_REQUIRED")
    affinity = sorted(os.sched_getaffinity(0))[:2]
    os.sched_setaffinity(0, affinity)
    resource.setrlimit(resource.RLIMIT_AS, (2 * 1024**3, 2 * 1024**3))
    native, now = prepare(output)
    result = {"version": "packet-history-layout-comparison-v1", "synthetic": True,
              "provider_calls": False, "live_enabled": False, "qualification_ready": False,
              "cpu_affinity": affinity, "address_space_limit_bytes": 2 * 1024**3,
              "scope": "Generated native payload shapes; representation/scan comparison, not native ingestion or trading latency",
              "cases": []}
    for count in (100, 2500, 5000):
        case = output / str(count)
        before, after = case / "inline", case / "compact"
        shutil.copytree(native, before)
        generated_volume(before / "options.db", count, now)
        shutil.copytree(before, after)
        migration_started = time.monotonic()
        migration = packet_history.migrate_stopped(after / "options.db", now=now)
        migration_seconds = time.monotonic() - migration_started
        original_hash, compact_hash = logical_hash(before / "options.db"), logical_hash(after / "options.db")
        assert original_hash == compact_hash
        # Alternate which layout is measured first across sizes. Each has its
        # own explicitly cold encoding cache, followed by two warm observations.
        order = ("compact", "inline") if count == 2500 else ("inline", "compact")
        measurements = {name: measure(case / name / "options.db") for name in order}
        result["cases"].append({"inputs_per_table": count, "added_snapshots": count * 4,
                                "added_events": count * 4, "logical_history_sha256": original_hash,
                                "exact_logical_history_matches": True,
                                "migration": migration, "migration_seconds": migration_seconds,
                                "measurements": measurements})
        (output / "result.json").write_text(json.dumps(result, indent=2) + "\n")
        # Preserve the result, not reproducible synthetic hundreds-of-MB copies.
        shutil.rmtree(case)
    result.update(status="RECORDED", peak_process_rss_bytes=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024)
    (output / "result.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.output), indent=2))
