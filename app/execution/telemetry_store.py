"""Versioned, non-authoritative timing storage; no trader imports for readers.

Only explicit stopped-owner migration changes the journal's storage contract.
The financial restore fence binds the archive manifest, not new diagnostic rows.
Live reads are observations, never authenticated terminal qualification proofs.
"""

import hashlib
import json
import os
import sqlite3
import stat
import time
from contextlib import closing, contextmanager
from pathlib import Path
from urllib.parse import quote
from uuid import UUID, uuid4

VERSION = "execution-telemetry-v1"
AUTHORITY_SCHEMA = "execution-restore-authority-v2"
TABLE = "execution_telemetry_binding"
TIMINGS = "execution_runtime_timings"
TIMING_COLUMNS = "(id INTEGER PRIMARY KEY,started_at TEXT NOT NULL,payload_json TEXT NOT NULL)"


def store_path(journal_path):
    return Path(str(journal_path) + ".timings.db")


def private_file(path):
    path = Path(path).expanduser().absolute()
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o600):
        raise ValueError("TELEMETRY_PRIVATE_FILE_REQUIRED")
    return path


def binding(db):
    """Validate the small manifest, without opening diagnostics on an owner write."""
    if not db.execute("SELECT 1 FROM main.sqlite_master WHERE type='table' AND name=?", (TABLE,)).fetchone():
        return None
    rows = db.execute(f"SELECT * FROM main.{TABLE}").fetchmany(2)
    if len(rows) != 1:
        raise ValueError("TELEMETRY_BINDING_INVALID")
    value = dict(rows[0])
    required = {"id", "version", "authority_id", "telemetry_id", "migrated_at",
                "archive_count", "archive_max_id", "archive_sha256"}
    if (set(value) != required or value["id"] != 1 or value["version"] != VERSION
            or type(value["archive_count"]) is not int or value["archive_count"] < 0
            or type(value["archive_max_id"]) is not int or value["archive_max_id"] < 0
            or not isinstance(value["archive_sha256"], str)
            or len(value["archive_sha256"]) != 64
            or any(c not in "0123456789abcdef" for c in value["archive_sha256"])):
        raise ValueError("TELEMETRY_BINDING_INVALID")
    try:
        for key in ("authority_id", "telemetry_id"):
            if str(UUID(value[key])) != value[key]:
                raise ValueError
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValueError("TELEMETRY_BINDING_INVALID") from exc
    if db.execute("SELECT 1 FROM main.sqlite_master WHERE name=?", (TIMINGS,)).fetchone():
        raise ValueError("TELEMETRY_INLINE_TABLE_FORBIDDEN")
    return value


def archive_manifest(db, *, schema="main", max_id=None, deadline=None):
    if schema not in {"main", "telemetry"}:
        raise ValueError("TELEMETRY_SCHEMA_INVALID")
    digest, count, largest = hashlib.sha256(), 0, 0
    where, args = ("", ()) if max_id is None else (" WHERE id<=?", (max_id,))
    for row in db.execute(f"SELECT id,started_at,payload_json FROM {schema}.{TIMINGS}{where} ORDER BY id", args):
        if deadline is not None and time.monotonic() >= deadline:
            raise TimeoutError("TELEMETRY_ARCHIVE_READ_DEADLINE")
        if type(row[0]) is not int or row[0] < 1:
            raise ValueError("TELEMETRY_ARCHIVE_ID_INVALID")
        digest.update(json.dumps(list(row), ensure_ascii=True, separators=(",", ":")).encode())
        digest.update(b"\n")
        count += 1
        largest = row[0]
    return {"archive_count": count, "archive_max_id": largest,
            "archive_sha256": digest.hexdigest()}


def check_identity(db, expected):
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if tables != {TIMINGS, "telemetry_identity", "telemetry_writers"}:
        raise ValueError("TELEMETRY_SCHEMA_INVALID")
    rows = db.execute("SELECT version,authority_id,telemetry_id FROM telemetry_identity").fetchmany(2)
    if len(rows) != 1 or tuple(rows[0]) != tuple(expected[k] for k in ("version", "authority_id", "telemetry_id")):
        raise ValueError("TELEMETRY_IDENTITY_MISMATCH")


@contextmanager
def connect_store(journal_path, expected, *, writable=False):
    path = private_file(store_path(journal_path))
    db = sqlite3.connect("file:" + quote(str(path)) + ("?mode=rw" if writable else "?mode=ro"),
                         uri=True, timeout=0.1, isolation_level=None)
    db.row_factory = sqlite3.Row
    try:
        if db.execute("PRAGMA journal_mode").fetchone()[0] != "delete":
            raise ValueError("TELEMETRY_REQUIRES_DELETE_JOURNAL")
        if writable:
            db.execute("PRAGMA synchronous=FULL")
        else:
            db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN IMMEDIATE" if writable else "BEGIN")
        check_identity(db, expected)
        yield db
    finally:
        # Callers explicitly commit writes; a read or failed write always closes.
        db.close()


def _stopped(db):
    config = db.execute("SELECT config_json FROM execution_control WHERE id=1").fetchone()
    if not config or json.loads(config[0]).get("schema") != "option-paper-execution-v1":
        raise ValueError("TELEMETRY_OPTION_OWNER_REQUIRED")
    for table in ("execution_option_runtime", "execution_runtime", "execution_supervisor"):
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
            rows = db.execute(f"SELECT status FROM {table}").fetchall()
            stopped = {"STOPPED", "FAILED", "HALTED"}
            if table == "execution_option_runtime":
                stopped.add("ENROLLED")
            if table == "execution_supervisor":
                # Option protection persists its last assessment, not a service
                # lifecycle. The exclusive owner lease proves it is not active.
                stopped |= {"HEALTHY", "BLOCKED"}
                if db.execute("SELECT 1 FROM execution_supervisor WHERE owner IS NOT NULL").fetchone():
                    raise ValueError("TELEMETRY_MIGRATION_REQUIRES_STOPPED_OWNER")
            if any(row[0] not in stopped for row in rows):
                raise ValueError("TELEMETRY_MIGRATION_REQUIRES_STOPPED_OWNER")


def migrate_stopped(journal_path, *, now):
    """Explicit offline operation. Never called by open, report, deploy or resume.

    The archive, financial binding and independent authority switch in one
    disk-backed DELETE/FULL attached-database transaction. An interrupted attempt
    can leave an unreferenced file; never adopt or overwrite that file implicitly.
    """
    import fcntl

    from app.execution import restore

    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("Execution clock must be timezone-aware")
    path = private_file(journal_path)
    authority = private_file(restore.authority_path(path))
    lock = private_file(Path(str(path) + ".runtime.lock"))
    fd = os.open(lock, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with closing(sqlite3.connect("file:" + quote(str(path)) + "?mode=ro", uri=True)) as check:
            check.row_factory = sqlite3.Row
            check.execute("BEGIN")
            verified = restore.status(check, authority)
            if verified["status"] != "VERIFIED":
                raise ValueError(verified.get("reason", "TELEMETRY_REQUIRES_RESTORE_FENCE"))
            _stopped(check)
            existing = binding(check)
        if existing is not None:
            with connect_store(path, existing) as db:
                manifest = archive_manifest(db, max_id=existing["archive_max_id"])
                if any(existing[k] != v for k, v in manifest.items()):
                    raise ValueError("TELEMETRY_ARCHIVE_CHANGED")
            return {"status": "ALREADY_MIGRATED", **existing}

        target = store_path(path)
        target.touch(mode=0o600, exist_ok=False)
        directory = os.open(target.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        db = sqlite3.connect("file:" + quote(str(path)) + "?mode=rw", uri=True,
                             isolation_level=None, timeout=1)
        db.row_factory = sqlite3.Row
        try:
            restore._attach(db, authority, writable=True)
            db.execute("ATTACH DATABASE ? AS telemetry", ("file:" + quote(str(target)) + "?mode=rw",))
            for schema in ("main", "authority", "telemetry"):
                if db.execute(f"PRAGMA {schema}.journal_mode").fetchone()[0] != "delete":
                    raise ValueError("TELEMETRY_REQUIRES_DELETE_JOURNAL")
                db.execute(f"PRAGMA {schema}.synchronous=FULL")
            db.execute("BEGIN IMMEDIATE")
            owner = restore._check(db)
            _stopped(db)
            if binding(db) is not None:
                raise ValueError("TELEMETRY_ALREADY_BOUND")
            db.execute(f"CREATE TABLE telemetry.{TIMINGS}{TIMING_COLUMNS}")
            db.execute(f"CREATE INDEX telemetry.runtime_timings_started ON {TIMINGS}(started_at)")
            old = db.execute("SELECT 1 FROM main.sqlite_master WHERE type='table' AND name=?", (TIMINGS,)).fetchone()
            if old:
                columns = [(r[1], r[2], r[3], r[5]) for r in db.execute(f"PRAGMA main.table_info({TIMINGS})")]
                if columns != [("id", "INTEGER", 0, 1), ("started_at", "TEXT", 1, 0), ("payload_json", "TEXT", 1, 0)]:
                    raise ValueError("TELEMETRY_LEGACY_SCHEMA_UNSUPPORTED")
                if db.execute("SELECT 1 FROM main.sqlite_master WHERE type='trigger' AND tbl_name=?", (TIMINGS,)).fetchone():
                    raise ValueError("TELEMETRY_LEGACY_TRIGGER_UNSUPPORTED")
                manifest = archive_manifest(db)
                db.execute(f"INSERT INTO telemetry.{TIMINGS} SELECT id,started_at,payload_json FROM main.{TIMINGS}")
                if archive_manifest(db, schema="telemetry") != manifest:
                    raise ValueError("TELEMETRY_ARCHIVE_COPY_MISMATCH")
                db.execute(f"DROP TABLE main.{TIMINGS}")
            else:
                manifest = archive_manifest(db, schema="telemetry")
            identifier = str(uuid4())
            db.execute(f"CREATE TABLE main.{TABLE}(id INTEGER PRIMARY KEY CHECK(id=1),"
                       "version TEXT NOT NULL,authority_id TEXT NOT NULL,telemetry_id TEXT NOT NULL,"
                       "migrated_at TEXT NOT NULL,archive_count INTEGER NOT NULL,"
                       "archive_max_id INTEGER NOT NULL,archive_sha256 TEXT NOT NULL)")
            db.execute(f"INSERT INTO main.{TABLE} VALUES(1,?,?,?,?,?,?,?)",
                       (VERSION, owner["authority_id"], identifier, now.isoformat(),
                        manifest["archive_count"], manifest["archive_max_id"], manifest["archive_sha256"]))
            db.execute("CREATE TABLE telemetry.telemetry_identity(version TEXT NOT NULL,"
                       "authority_id TEXT NOT NULL,telemetry_id TEXT NOT NULL)")
            db.execute("INSERT INTO telemetry.telemetry_identity VALUES(?,?,?)", (VERSION, owner["authority_id"], identifier))
            db.execute("CREATE TABLE telemetry.telemetry_writers(id TEXT PRIMARY KEY,status TEXT NOT NULL,"
                       "dropped INTEGER NOT NULL,failures INTEGER NOT NULL,last_error TEXT,pending INTEGER NOT NULL)")
            for action in ("UPDATE", "DELETE"):
                db.execute(f"CREATE TRIGGER telemetry.archive_no_{action.lower()} BEFORE {action} ON {TIMINGS} "
                           f"WHEN OLD.id<={manifest['archive_max_id']} BEGIN SELECT RAISE(ABORT,'Retained timing archive'); END")
            db.execute("UPDATE authority.restore_authority SET schema=? WHERE id=1", (AUTHORITY_SCHEMA,))
            restore.advance(db)
            result = binding(db)
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()
        return {"status": "MIGRATED", **result}
    finally:
        os.close(fd)
