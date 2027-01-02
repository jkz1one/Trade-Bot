"""Lossless, content-addressed runtime packets inside the financial restore fence.

This is a durable representation, not a cache or an archive trust shortcut. Every
stored byte is still covered by the existing full-journal pre/post-write checks.
Only an explicit stopped-owner migration enables it; ordinary opens never migrate.
"""

import base64
import hashlib
import os
import re
import sqlite3
import zlib
from contextlib import closing
from pathlib import Path
from urllib.parse import quote

VERSION = "execution-packet-history-v1"
AUTHORITY_SCHEMA = "execution-restore-authority-v3"
BINDING = "execution_packet_history_binding"
PAYLOADS = "execution_packet_payloads"
TABLES = ("execution_mixed_runtime_inputs", "execution_option_scope_runtime_inputs")
PREFIX = "@packet-history-v1:"
CODEC = "zlib-base64-v1"
# Matches the existing runtime transport's MAX_PACKET_BYTES. Importing that
# controller here would create a cycle and load the trader into restore readers.
MAX_BYTES = 256 * 1024
MAX_ENCODED = MAX_BYTES * 2


def binding(db):
    if not db.execute("SELECT 1 FROM main.sqlite_master WHERE name=?", (BINDING,)).fetchone():
        return None
    rows = db.execute(f"SELECT * FROM main.{BINDING}").fetchmany(2)
    if len(rows) != 1:
        raise ValueError("PACKET_HISTORY_BINDING_INVALID")
    value = dict(rows[0])
    if (set(value) != {"id", "version", "authority_id", "migrated_at", "source_state_hash"}
            or value["id"] != 1 or value["version"] != VERSION
            or not isinstance(value["source_state_hash"], str)
            or re.fullmatch("[a-f0-9]{64}", value["source_state_hash"]) is None
            or not db.execute("SELECT 1 FROM main.sqlite_master WHERE type='table' AND name=?",
                              (PAYLOADS,)).fetchone()):
        raise ValueError("PACKET_HISTORY_BINDING_INVALID")
    return value


def reference_hash(value):
    if (not isinstance(value, str) or not value.startswith(PREFIX)
            or re.fullmatch("[a-f0-9]{64}", value[len(PREFIX):]) is None):
        raise ValueError("PACKET_HISTORY_REFERENCE_INVALID")
    return value[len(PREFIX):]


def _bytes(value):
    if not isinstance(value, str):
        raise ValueError("PACKET_HISTORY_TEXT_REQUIRED")
    raw = value.encode("utf-8")
    if not 0 < len(raw) <= MAX_BYTES:
        raise ValueError("PACKET_HISTORY_SIZE_INVALID")
    return raw


def resolve(db, value):
    """Recover exact original text; native packet/lineage validation still follows."""
    if binding(db) is None:
        if isinstance(value, str) and value.startswith(PREFIX):
            raise ValueError("PACKET_HISTORY_BINDING_MISSING")
        return value
    key = reference_hash(value)
    row = db.execute(f"SELECT codec,raw_bytes,encoded FROM main.{PAYLOADS} WHERE sha256=?",
                     (key,)).fetchone()
    if (row is None or row[0] != CODEC or type(row[1]) is not int
            or not 0 < row[1] <= MAX_BYTES or not isinstance(row[2], str)
            or len(row[2]) > MAX_ENCODED):
        raise ValueError("PACKET_HISTORY_PAYLOAD_INVALID")
    try:
        compressed = base64.b64decode(row[2], validate=True)
        decoder = zlib.decompressobj()
        raw = decoder.decompress(compressed, row[1] + 1)
        if (not decoder.eof or decoder.unused_data or decoder.unconsumed_tail
                or len(raw) != row[1] or hashlib.sha256(raw).hexdigest() != key):
            raise ValueError("PACKET_HISTORY_PAYLOAD_INVALID")
        return raw.decode("utf-8")
    except (ValueError, UnicodeError, zlib.error) as exc:
        raise ValueError("PACKET_HISTORY_PAYLOAD_INVALID") from exc


def store(db, value):
    """Called in the same fenced transaction as its delivery/action receipt."""
    if binding(db) is None:
        return value
    if not db.in_transaction:
        raise ValueError("PACKET_HISTORY_TRANSACTION_REQUIRED")
    raw = _bytes(value)
    key = hashlib.sha256(raw).hexdigest()
    reference = PREFIX + key
    existing = db.execute(f"SELECT 1 FROM main.{PAYLOADS} WHERE sha256=?", (key,)).fetchone()
    if existing:
        # Never overwrite/adopt a changed payload, including a hash collision.
        if resolve(db, reference) != value:
            raise ValueError("PACKET_HISTORY_IDENTITY_CHANGED")
        return reference
    encoded = base64.b64encode(zlib.compress(raw, level=1)).decode("ascii")
    db.execute(f"INSERT INTO main.{PAYLOADS} VALUES(?,?,?,?)", (key, CODEC, len(raw), encoded))
    return reference


def portable_rows(db, table, columns, rows):
    """Portable exports retain their existing inline schema and exact packet text."""
    index = columns.split().index("packet_json") if table in TABLES else None
    result = []
    for row in rows:
        values = list(row)
        if index is not None:
            values[index] = resolve(db, values[index])
        result.append(values)
    return result


def copy_display_payloads(db):
    """Copy only payloads referenced by the already-selected display windows."""
    if not db.execute("SELECT 1 FROM main.sqlite_master WHERE name=?", (BINDING,)).fetchone():
        return
    for table in TABLES:
        if db.execute("SELECT 1 FROM main.sqlite_master WHERE name=?", (table,)).fetchone():
            db.execute(f"INSERT OR IGNORE INTO main.{PAYLOADS} "
                       f"SELECT * FROM owner.{PAYLOADS} WHERE sha256 IN "
                       f"(SELECT substr(packet_json,?) FROM main.{table} WHERE packet_json LIKE ?)",
                       (len(PREFIX) + 1, PREFIX + "%"))


def _migrate(db, now):
    """Internal transaction body; the caller holds the owner and database locks."""
    from app.execution import restore, telemetry_store

    owner = restore._check(db)
    telemetry_store._stopped(db)
    if binding(db) is not None:
        raise ValueError("PACKET_HISTORY_ALREADY_BOUND")
    if telemetry_store.binding(db) is None:
        raise ValueError("PACKET_HISTORY_REQUIRES_TELEMETRY_MIGRATION")
    source_hash = db.execute("SELECT state_hash FROM authority.restore_authority WHERE id=1").fetchone()[0]
    db.execute(f"CREATE TABLE main.{PAYLOADS}(sha256 TEXT PRIMARY KEY,codec TEXT NOT NULL,"
               "raw_bytes INTEGER NOT NULL,encoded TEXT NOT NULL)")
    db.execute(f"CREATE TABLE main.{BINDING}(id INTEGER PRIMARY KEY CHECK(id=1),"
               "version TEXT NOT NULL,authority_id TEXT NOT NULL,migrated_at TEXT NOT NULL,"
               "source_state_hash TEXT NOT NULL)")
    db.execute(f"INSERT INTO main.{BINDING} VALUES(1,?,?,?,?)",
               (VERSION, owner["authority_id"], now.isoformat(), source_hash))
    counts, original_bytes = {}, 0
    for table in TABLES:
        if not db.execute("SELECT 1 FROM main.sqlite_master WHERE type='table' AND name=?",
                          (table,)).fetchone():
            continue
        if db.execute("SELECT 1 FROM main.sqlite_master WHERE type='trigger' AND tbl_name=?",
                      (table,)).fetchone():
            raise ValueError("PACKET_HISTORY_INPUT_TRIGGER_UNSUPPORTED")
        count = 0
        # Primary keys and all original metadata stay in their existing tables.
        for row in db.execute(f"SELECT sequence,packet_json FROM main.{table} ORDER BY sequence"):
            original = row[1]
            reference = store(db, original)
            if resolve(db, reference) != original:
                raise ValueError("PACKET_HISTORY_COPY_MISMATCH")
            db.execute(f"UPDATE main.{table} SET packet_json=? WHERE sequence=?", (reference, row[0]))
            count += 1
            original_bytes += len(original.encode("utf-8"))
        counts[table] = count
    db.execute("UPDATE authority.restore_authority SET schema=? WHERE id=1", (AUTHORITY_SCHEMA,))
    restore.advance(db)
    return {"status": "MIGRATED", "version": VERSION, "rows": counts,
            "original_packet_bytes": original_bytes,
            "unique_payloads": db.execute(f"SELECT COUNT(*) FROM main.{PAYLOADS}").fetchone()[0],
            "encoded_bytes": db.execute(f"SELECT COALESCE(SUM(length(encoded)),0) FROM main.{PAYLOADS}").fetchone()[0],
            "live_enabled": False}


def migrate_stopped(journal_path, *, now):
    """Explicit migration; no new sidecar and no automatic deploy/resume path.

    Packet representations, their manifest and independent restore authority
    commit together using the existing DELETE/FULL cross-database transaction.
    """
    import fcntl

    from app.execution import restore, telemetry_store

    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("Execution clock must be timezone-aware")
    path = telemetry_store.private_file(journal_path)
    authority = telemetry_store.private_file(restore.authority_path(path))
    lock = telemetry_store.private_file(Path(str(path) + ".runtime.lock"))
    fd = os.open(lock, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with closing(sqlite3.connect("file:" + quote(str(path)) + "?mode=rw", uri=True,
                                     isolation_level=None, timeout=1)) as db:
            db.row_factory = sqlite3.Row
            try:
                if not restore.begin_fenced_write(db, authority):
                    raise ValueError("PACKET_HISTORY_REQUIRES_RESTORE_FENCE")
                telemetry_store._stopped(db)
                if binding(db) is not None:
                    # Idempotence checks the existing payloads, never adopts them.
                    for table in TABLES:
                        if db.execute("SELECT 1 FROM main.sqlite_master WHERE name=?", (table,)).fetchone():
                            for row in db.execute(f"SELECT packet_json FROM main.{table}"):
                                resolve(db, row[0])
                    db.rollback()
                    return {"status": "ALREADY_MIGRATED", "version": VERSION, "live_enabled": False}
                result = _migrate(db, now)
                db.commit()
                return result
            except BaseException:
                db.rollback()
                raise
    finally:
        os.close(fd)
