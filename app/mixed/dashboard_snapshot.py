"""Consistent read-only dashboard snapshots of one existing native simulation owner.

No credential reads, execution owner, entry resume, provider or model attachment.
"""

import argparse
import errno
import fcntl
import json
import os
import re
import signal
import sqlite3
import stat
import sys
import tempfile
import threading
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from app.domain.models import utc_now
from app.mixed.connected_runtime import inspect_owner
from app.mixed.observer import PortfolioAccountingObserver
from app.mixed.sqlite_copy import private_backup
from app.options.engine import clock, fingerprint
from app.options.observer import JOURNAL_FILE_ERRORS, MAX_DATABASE_BYTES, journal_identity
from app.options.operator_inbox import private_directory, read, save, sync_directory
from app.options.runtime_cli import load
from app.options.venue import private_path

VERSION = "native-dashboard-snapshot-v1"
BACKUP_SECONDS = 5
MAX_CAPTURE_ATTEMPTS = 3
# This bounds disposable diagnostic storage, never the native account journal.
MAX_SOURCE_COPY_BYTES = 512 * 1024 * 1024
# Disposable selected rows only, including Python object overhead. This is not
# a retained cache and never carries authority between publications.
MAX_CAPTURE_BYTES = MAX_DATABASE_BYTES
PENDING = ".pending.db"
PENDING_FAMILY = (PENDING + "-journal", PENDING + "-wal", PENDING + "-shm", PENDING)


def has_pending_snapshot(directory):
    return any(os.path.lexists(directory / name) for name in PENDING_FAMILY)


def pending_files(directory, binding):
    """Identify failed display files without ever opening them as a SQLite database."""
    files = {}
    for name in PENDING_FAMILY:
        try:
            info = (directory / name).lstat()
        except FileNotFoundError:
            continue
        if (not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != 0o600
                or info.st_nlink != 1 or info.st_uid not in (binding["publisher_uid"], binding["reader_uid"])):
            raise ValueError("Unexpected pending snapshot files")
        files[name] = (info.st_dev, info.st_ino, info.st_size, info.st_ctime_ns)
    if files and PENDING not in files:
        raise ValueError("Unexpected pending snapshot files")
    return files


def retain_pending(directory, files):
    # The publisher lock excludes all other publishers. An inode stays allocated
    # when renamed. If the process stopped between moves, the remaining marker
    # selects the same private archive on retry.
    device, inode, _, _ = files[PENDING]
    archive = directory / f".retained-snapshot-{device:x}-{inode:x}"
    archive.mkdir(mode=0o700, exist_ok=True)
    private_directory(archive)
    if any(path.name not in PENDING_FAMILY or path.name in files for path in archive.iterdir()):
        raise ValueError("Unexpected pending snapshot files")
    for name in files.keys() - {PENDING}:
        os.rename(directory / name, archive / name)
    sync_directory(archive)
    sync_directory(directory)
    # Keep normal startup blocked until every companion and the verified new
    # display are durable. The original files retain their bytes and ownership.
    os.rename(directory / PENDING, archive / PENDING)
    sync_directory(archive)
    sync_directory(directory)
    return archive.name


def copy_source(source, destination, deadline):
    fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    os.close(fd)
    with closing(connect_readonly(source)) as original, closing(sqlite3.connect(destination)) as copy:
        private_backup(original, copy, deadline=deadline, max_bytes=MAX_SOURCE_COPY_BYTES,
                       capacity_error="Diagnostic source copy exceeds its storage bound",
                       deadline_error="Snapshot source copy exceeded its bound")


def project_source(source, target, binding, *, deadline, metrics=None):
    """Read selected rows, release the native reader, then build the private DB.

    Each read uses the existing half-second allowance. A timed-out capture
    rolls back and releases its reader before bounded retry within the original
    publication deadline. Destination DDL/index/insertion work never owns the
    source read lock. No partially captured rows are reused.
    """
    from app.mixed.sqlite_copy import PINNED_COPY_SECONDS

    attempts = 0
    if metrics is None:
        metrics = {}
    metrics.update(attempts=0, retries=0, phase='READ_SOURCE', read_seconds=0.0,
                   materialize_seconds=0.0)

    def retry_capture(exc):
        target.set_progress_handler(None, 0)
        target.rollback()
        if attempts >= MAX_CAPTURE_ATTEMPTS or time.monotonic() >= deadline:
            raise TimeoutError("Snapshot projection exceeded its read-lock bound") from exc
        metrics['retries'] += 1
        # Yield with no source transaction so waiting native commits can finish.
        time.sleep(min(.01, max(0, deadline - time.monotonic())))

    while True:
        if time.monotonic() >= deadline:
            raise TimeoutError("Snapshot projection exceeded its bound")
        try:
            target.execute("ATTACH DATABASE ? AS owner", (source.as_uri() + "?mode=ro",))
            break
        except sqlite3.OperationalError as exc:
            if getattr(exc, "sqlite_errorcode", None) not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                raise
            time.sleep(min(.01, max(0, deadline - time.monotonic())))
    try:
        while True:
            captured = None
            acquired = False
            limit = min(deadline, time.monotonic() + PINNED_COPY_SECONDS)
            target.set_progress_handler(lambda: int(time.monotonic() >= limit), 1000)
            try:
                if time.monotonic() >= deadline:
                    raise TimeoutError("Snapshot projection exceeded its bound")
                target.execute("BEGIN")
                original = checkpoint(target, binding, schema="owner")
                acquired = True
                attempts += 1
                metrics['attempts'] = attempts
                pages = target.execute("PRAGMA owner.page_count").fetchone()[0]
                page_size = target.execute("PRAGMA owner.page_size").fetchone()[0]
                if pages * page_size > MAX_SOURCE_COPY_BYTES:
                    raise ValueError("Diagnostic source copy exceeds its storage bound")
                reading = time.monotonic()
                try:
                    captured = _read_selected_tables(target, limit=limit, metrics=metrics)
                finally:
                    metrics['read_seconds'] = round(time.monotonic() - reading, 6)
                if time.monotonic() >= limit:
                    raise TimeoutError("Snapshot projection exceeded its read-lock bound")
                target.rollback()
                break
            except sqlite3.OperationalError as exc:
                target.set_progress_handler(None, 0)
                target.rollback()
                code = getattr(exc, "sqlite_errorcode", None)
                if code == sqlite3.SQLITE_INTERRUPT and time.monotonic() >= limit:
                    if not acquired:
                        attempts += 1
                        metrics['attempts'] = attempts
                    retry_capture(exc)
                    continue
                if acquired or code not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                    raise
                if time.monotonic() >= deadline:
                    raise TimeoutError("Snapshot projection exceeded its bound") from exc
                time.sleep(min(.01, max(0, deadline - time.monotonic())))
            except TimeoutError as exc:
                if not acquired:
                    target.rollback()
                    raise
                retry_capture(exc)
            except BaseException:
                target.rollback()
                raise
    finally:
        target.set_progress_handler(None, 0)
        target.execute("DETACH DATABASE owner")
    # Source is detached before any destination pages or indexes are built.
    metrics['phase'] = 'BUILD_CAPTURE'
    target.set_progress_handler(lambda: int(time.monotonic() >= deadline), 1000)
    try:
        building = time.monotonic()
        target.execute("BEGIN")
        _materialize_selected_tables(target, captured, deadline=deadline, metrics=metrics)
        if checkpoint(target, binding) != original:
            raise ValueError("Snapshot differs from the native owner checkpoint")
        if time.monotonic() >= deadline:
            raise TimeoutError("Snapshot projection exceeded its bound")
        target.commit()
        metrics['phase'] = 'COMPLETE'
        return original
    except BaseException:
        target.rollback()
        raise
    finally:
        target.set_progress_handler(None, 0)
        metrics['materialize_seconds'] = round(time.monotonic() - building, 6)


def capture_source(source, destination, binding, *, deadline, metrics=None):
    """Capture only native rows required by the display into a private staging DB."""
    fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
    os.close(fd)
    with closing(sqlite3.connect(destination.as_uri() + "?mode=rw", uri=True, timeout=0)) as target:
        target.execute("PRAGMA synchronous=OFF")
        target.execute("PRAGMA trusted_schema=OFF")
        page_size = target.execute("PRAGMA page_size").fetchone()[0]
        target.execute(f"PRAGMA max_page_count={MAX_DATABASE_BYTES // page_size}")
        target.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_DATABASE_BYTES)
        return project_source(source, target, binding, deadline=deadline, metrics=metrics)


def binding_for(owner, destination, reader_uid, reader_gid, *, clock_source):
    owner, destination = Path(owner), Path(destination)
    if any(not p.is_absolute() or p.resolve() != p for p in (owner, destination)):
        raise ValueError("Canonical absolute source and snapshot paths required")
    if owner.is_relative_to(destination) or destination.is_relative_to(owner):
        raise ValueError("Separate non-nested source and snapshot directories required")
    if any(type(v) is not int or not 0 <= v < 2**31 for v in (reader_uid, reader_gid)):
        raise ValueError("Explicit numeric dashboard reader UID and GID required")
    settings = load(owner / "runtime.json")
    if settings.execution.mixed_owner is None or settings.execution.mixed_owner.portfolio is None:
        raise ValueError("Native two-play simulation owner required")
    _, state = inspect_owner(owner, settings, clock_source=clock_source)
    return {
        "version": VERSION,
        "source_journal": str(owner / "options.db"),
        "destination": str(destination),
        "population_id": settings.limits.population_id,
        "owner_configuration_sha256": state["owner_configuration_sha256"],
        "publisher_uid": os.getuid(),
        "reader_uid": reader_uid,
        "reader_gid": reader_gid,
    }, state


def directory_mode(binding):
    return 0o700 if binding["reader_uid"] == binding["publisher_uid"] else 0o711


def bound_directory(directory, binding):
    info = directory.lstat()
    if (
        not stat.S_ISDIR(info.st_mode)
        or info.st_uid != os.getuid()
        or stat.S_IMODE(info.st_mode) != directory_mode(binding)
    ):
        raise ValueError("Dedicated publisher-owned snapshot directory required")
    if json.loads(read(directory / "binding.json")) != binding:
        raise ValueError("Snapshot source, population or reader binding changed")


def file_identity(path, uid, gid=None):
    info = path.lstat()
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != uid
        or (gid is not None and info.st_gid != gid)
        or stat.S_IMODE(info.st_mode) != 0o600
        or not 0 < info.st_size <= MAX_DATABASE_BYTES
    ):
        raise ValueError("Bounded private snapshot database required")
    return info.st_dev, info.st_ino


def connect_readonly(path):
    db = sqlite3.connect("file:" + quote(str(path)) + "?mode=ro", uri=True, timeout=0)
    db.execute("PRAGMA query_only=ON")
    db.execute("PRAGMA trusted_schema=OFF")
    return db


def checkpoint(db, binding, *, schema="main"):
    config = json.loads(
        db.execute(f"SELECT config_json FROM {schema}.execution_option_runtime WHERE id=1").fetchone()[0]
    )
    if fingerprint(config) != binding["owner_configuration_sha256"]:
        raise ValueError("Snapshot native owner configuration changed")
    if config["engine"]["limits"]["population_id"] != binding["population_id"]:
        raise ValueError("Snapshot population changed")
    generation, sequence = db.execute(
        f"SELECT generation,feed_sequence FROM {schema}.execution_option_runtime WHERE id=1"
    ).fetchone()
    revision = db.execute(f"SELECT COALESCE(MAX(sequence),0) FROM {schema}.execution_events").fetchone()[0]
    return {"owner_revision": revision, "runtime_generation": generation, "feed_sequence": sequence}


def published(directory, binding, *, include_runtime=False):
    path = directory / "options.db"
    if not path.exists() and not path.is_symlink():
        return None
    identity = file_identity(path, binding["reader_uid"], binding["reader_gid"])
    db = connect_readonly(path)
    deadline = time.monotonic() + BACKUP_SECONDS
    db.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
    try:
        db.execute("BEGIN")
        row = db.execute("SELECT payload FROM dashboard_snapshot WHERE id=1").fetchone()
        if row is None or len(row[0]) > 4096:
            raise ValueError("Bounded snapshot receipt required")
        receipt = json.loads(row[0])
        if (
            receipt["version"] != VERSION
            or receipt["binding_sha256"] != fingerprint(binding)
            or receipt["checkpoint"] != checkpoint(db, binding)
        ):
            raise ValueError("Snapshot publication receipt changed")
        clock(datetime.fromisoformat(receipt["published_at"]))
        if include_runtime:
            # Read terminal state in the same transaction as the verified receipt.
            # This is derived evidence, not a change to the persisted receipt/hash.
            runtime = db.execute("SELECT status FROM execution_option_runtime WHERE id=1").fetchone()
            control = db.execute("SELECT halted FROM execution_control WHERE id=1").fetchone()
            if runtime is None or control is None:
                raise ValueError("Snapshot runtime state unavailable")
            receipt = receipt | {"stored_runtime": {"status": runtime[0], "halted": control[0] == 1}}
        if file_identity(path, binding["reader_uid"], binding["reader_gid"]) != identity:
            raise ValueError("Snapshot changed while reading")
        return receipt
    finally:
        db.close()


def copy_display_tables(db):
    """Project display tables only after the native source has been released."""
    _copy_selected_tables(db)


def _selected_tables(db):
    """One selection contract for capture and the private final projection."""
    from app.execution import packet_history

    if db.execute("SELECT 1 FROM owner.sqlite_schema WHERE name='dashboard_snapshot'").fetchone():
        raise ValueError("A dashboard snapshot cannot be used as an execution source")
    # The v2 desk reads the last market packet for company earnings and the last
    # 100 venue observations for its equity series. All order, cost, decision
    # pagination and event evidence stays available to its native verifier.
    windows = {
        "execution_mixed_runtime_inputs": " ORDER BY sequence DESC LIMIT 1",
        "execution_snapshots": " ORDER BY rowid DESC LIMIT 100",
        "execution_runtime_timings": " ORDER BY id DESC LIMIT 100",
    }
    for name, ddl in db.execute(
        "SELECT name,sql FROM owner.sqlite_schema WHERE type='table' AND name GLOB 'execution_*'"
    ).fetchall():
        if not re.fullmatch(r"execution_[a-z0-9_]+", name) or not ddl.startswith("CREATE TABLE "):
            raise ValueError("Unsupported native display table")
        columns = [r[1] for r in db.execute(f"PRAGMA owner.table_info({name})")]
        names = ",".join('"' + column.replace('"', '""') + '"' for column in columns)
        selected = names
        if name == "execution_option_scope_runtime_inputs":
            # The desk reads receipt metadata for every sequence. The owner
            # retains the full packets. Keep action evidence in the display as well.
            selected = ",".join(
                """CASE WHEN action_key IS NULL AND status='OBSERVED' THEN '' ELSE packet_json END"""
                if column == "packet_json" else '"' + column.replace('"', '""') + '"'
                for column in columns
            )
        query = f"SELECT rowid,{selected} FROM owner.{name}" + windows.get(name, "")
        yield name, ddl, columns, names, query if name != packet_history.PAYLOADS else None


def _read_selected_tables(db, *, limit, metrics):
    from app.execution import packet_history
    from app.mixed.native_store import TRIGGERS

    size, count = 0, 0
    tables, payload_keys = [], set()
    payload_table = None

    def bounded_rows(query, parameters=()):
        nonlocal size, count
        rows = []
        try:
            with closing(db.execute(query, parameters)) as cursor:
                for row in cursor:
                    # Include each tuple, value and a conservative list/pointer allowance.
                    # Charge shared values repeatedly rather than undercounting them.
                    size += sys.getsizeof(row) + sum(sys.getsizeof(v) for v in row) + 64
                    count += 1
                    if size > MAX_CAPTURE_BYTES:
                        raise ValueError("Snapshot selected rows exceed their memory bound")
                    if time.monotonic() >= limit:
                        raise TimeoutError("Snapshot projection exceeded its read-lock bound")
                    rows.append(row)
        finally:
            metrics.update(selected_bytes=size, selected_rows=count)
        return rows

    for name, ddl, columns, names, query in _selected_tables(db):
        metrics['table'] = name
        size += sys.getsizeof(ddl) + sys.getsizeof(names) + 1024
        if size > MAX_CAPTURE_BYTES:
            raise ValueError("Snapshot selected rows exceed their memory bound")
        rows = bounded_rows(query) if query else []
        tables.append((name, ddl, names, rows))
        if name == packet_history.PAYLOADS:
            payload_table = rows
        if name in packet_history.TABLES:
            index = columns.index('packet_json') + 1  # Captured rowid is first.
            payload_keys.update(row[index] for row in rows
                                if isinstance(row[index], str) and row[index].startswith(packet_history.PREFIX))
    if payload_table is not None:
        metrics['table'] = packet_history.PAYLOADS
        for value in sorted(payload_keys):
            payload_table.extend(bounded_rows(
                f"SELECT rowid,* FROM owner.{packet_history.PAYLOADS} WHERE sha256=?",
                (packet_history.reference_hash(value),)))
    for name, ddl in TRIGGERS.items():
        if db.execute("SELECT sql FROM owner.sqlite_schema WHERE type='trigger' AND name=?", (name,)).fetchone() != (ddl,):
            raise ValueError("Native order lock changed")
    metrics.update(selected_bytes=size, selected_rows=sum(len(t[3]) for t in tables))
    return tables


def _materialize_selected_tables(db, tables, *, deadline, metrics):
    from app.mixed.native_store import TRIGGERS

    for name, ddl, names, rows in tables:
        metrics['table'] = name
        if time.monotonic() >= deadline:
            raise TimeoutError("Snapshot projection exceeded its bound")
        db.execute(ddl)
        if rows:
            placeholders = ','.join('?' for _ in rows[0])
            db.executemany(f"INSERT INTO main.{name}(rowid,{names}) VALUES({placeholders})", rows)
    for ddl in TRIGGERS.values():
        db.execute(ddl)


def _copy_selected_tables(db):
    """Project the already-private capture; never called against the native owner."""
    from app.execution import packet_history
    from app.mixed.native_store import TRIGGERS

    for name, ddl, _, names, query in _selected_tables(db):
        db.execute(ddl)
        if query:
            db.execute(f"INSERT INTO main.{name}(rowid,{names}) " + query)
    packet_history.copy_display_payloads(db)
    # The accounting verifier checks the enrolled cross-asset lock definitions.
    for name, ddl in TRIGGERS.items():
        if db.execute(
            "SELECT sql FROM owner.sqlite_schema WHERE type='trigger' AND name=?", (name,)
        ).fetchone() != (ddl,):
            raise ValueError("Native order lock changed")
        db.execute(ddl)


class DashboardPublisher:
    def __init__(
        self, owner, destination, reader_uid, reader_gid, *, create=False, clock_source=utc_now,
        recover=False,
    ):
        if create and recover:
            raise ValueError("Recovery requires an existing snapshot binding")
        self.owner, self.directory = Path(owner), Path(destination)
        self.clock = clock_source
        self.recover = recover
        self.stage = "OPEN_PUBLISHER"
        self.binding, _ = binding_for(
            owner, destination, reader_uid, reader_gid, clock_source=self.clock
        )
        if create:
            self.directory.mkdir(mode=0o700)
            save(self.directory / "binding.json", self.binding)
            self.directory.chmod(directory_mode(self.binding))
            sync_directory(self.directory.parent)
        bound_directory(self.directory, self.binding)
        lock = self.directory / "publisher.lock"
        if not create:
            private_path(lock)
        self.fd = os.open(
            lock, os.O_RDWR | os.O_NOFOLLOW | (os.O_CREAT | os.O_EXCL if create else 0), 0o600
        )
        try:
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            private_path(lock)
            self.previous = published(self.directory, self.binding)
            if recover and self.previous is None:
                raise ValueError("Recovery requires a completed dashboard publication")
            if not recover and has_pending_snapshot(self.directory):
                raise ValueError("Retained failed snapshot requires inspection")
        except BaseException:
            os.close(self.fd)
            raise

    def close(self):
        os.close(self.fd)

    def publish(self):
        if self.recover:
            self.stage = "INSPECT_PENDING"
            files = pending_files(self.directory, self.binding)
            with tempfile.TemporaryDirectory(prefix=".recovery-", dir=self.directory) as staging:
                result = self._publish(Path(staging) / "candidate.db")
            self.stage = "RETAIN_PENDING"
            if files != pending_files(self.directory, self.binding):
                raise ValueError("Unexpected pending snapshot files")
            result["retained_directory"] = retain_pending(self.directory, files) if files else None
            return result
        return self._publish(self.directory / PENDING)

    def _publish(self, temporary):
        self.capture_metrics = {}
        self.stage = "VERIFY_BINDING"
        binding, _ = binding_for(
            self.owner,
            self.directory,
            self.binding["reader_uid"],
            self.binding["reader_gid"],
            clock_source=self.clock,
        )
        if binding != self.binding:
            raise ValueError("Snapshot owner binding changed")
        bound_directory(self.directory, self.binding)
        source = self.owner / "options.db"
        source_identity = journal_identity(source, native_journal=True)
        fd = os.open(temporary, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        os.close(fd)
        deadline = time.monotonic() + BACKUP_SECONDS
        # Capture the small display input set, then release every native read
        # before final projection and accounting. Never copy unused source pages.
        self.stage = "COPY_SOURCE"
        with tempfile.TemporaryDirectory(prefix='.source-', dir=self.directory) as scratch, closing(
            sqlite3.connect(temporary.as_uri() + "?mode=rw", uri=True, timeout=1)
        ) as target_db:
            copied = Path(scratch) / 'source.db'
            capture_metrics = self.capture_metrics
            original = capture_source(source, copied, self.binding, deadline=deadline, metrics=capture_metrics)
            self.stage = "PROJECT_DISPLAY"
            target_db.execute("PRAGMA trusted_schema=OFF")
            target_db.execute("PRAGMA journal_mode=DELETE")
            page_size = target_db.execute("PRAGMA page_size").fetchone()[0]
            target_db.execute(f"PRAGMA max_page_count={MAX_DATABASE_BYTES // page_size}")
            target_db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_DATABASE_BYTES)
            target_db.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
            target_db.execute("ATTACH DATABASE ? AS owner", (copied.as_uri() + "?mode=ro",))
            target_db.execute("BEGIN")
            copy_display_tables(target_db)
            if journal_identity(source, native_journal=True) != source_identity:
                raise ValueError("Source journal identity changed during publication")
            current = checkpoint(target_db, self.binding)
            if current != original:
                raise ValueError("Snapshot differs from the native owner checkpoint")
            at = clock(self.clock())
            if self.previous is not None and (
                at < datetime.fromisoformat(self.previous["published_at"])
                or any(current[k] < self.previous["checkpoint"][k] for k in current)
            ):
                raise ValueError("Snapshot source checkpoint or clock regressed")
            receipt = {
                "version": VERSION,
                "binding_sha256": fingerprint(self.binding),
                "published_at": at.isoformat(),
                "display_history": "portfolio-snapshot-v1",
                "checkpoint": current,
            }
            target_db.execute(
                "CREATE TABLE dashboard_snapshot(id INTEGER PRIMARY KEY CHECK(id=1),payload TEXT NOT NULL)"
            )
            target_db.execute(
                "INSERT INTO dashboard_snapshot VALUES(1,?)", (json.dumps(receipt, sort_keys=True),)
            )
            target_db.commit()
        self.stage = "VERIFY_ACCOUNTING"
        view = PortfolioAccountingObserver(temporary, self.binding["population_id"], clock=lambda: at).report(
            limit=100
        )
        if view.get("status") != "OK" or view.get("accounting") != "VERIFIED":
            raise ValueError("Native snapshot accounting unavailable")
        if time.monotonic() > deadline:
            raise TimeoutError("Snapshot verification exceeded its bound")
        self.stage = "INSTALL_DISPLAY"
        fd = os.open(temporary, os.O_RDONLY | os.O_NOFOLLOW)
        try:
            os.fsync(fd)
            os.fchmod(fd, 0o600)
            os.fchown(fd, self.binding["reader_uid"], self.binding["reader_gid"])
            os.fsync(fd)
        finally:
            os.close(fd)
        os.replace(temporary, self.directory / "options.db")
        sync_directory(self.directory)
        if temporary.parent != self.directory:
            sync_directory(temporary.parent)
        self.previous = receipt
        return {
            "status": "PUBLISHED",
            "source_database_bytes": source.stat().st_size,
            "source_capture": capture_metrics,
            "display_database_bytes": (self.directory / "options.db").stat().st_size,
            "population_id": self.binding["population_id"],
            **receipt,
            "held_plays": len(view["positions"]),
            "fills": view["fill_count"],
            "source_modified": False,
            "provider_calls": False,
            "credentials_opened": False,
            "execution_authority": False,
            "live_enabled": False,
        }


def check(owner, destination, reader_uid, reader_gid, *, clock_source=utc_now):
    binding, state = binding_for(
        owner, destination, reader_uid, reader_gid, clock_source=clock_source
    )
    directory = Path(destination)
    bound_directory(directory, binding)
    receipt = published(directory, binding)
    if receipt is None:
        raise ValueError("No completed dashboard snapshot")
    age = (clock(clock_source()) - datetime.fromisoformat(receipt["published_at"])).total_seconds()
    if age < 0:
        raise ValueError("Snapshot publication clock is in the future")
    return {
        "status": "SNAPSHOT_AVAILABLE",
        "population_id": binding["population_id"],
        **receipt,
        "publication_age_seconds": age,
        "source_owner_revision": state["owner_revision"],
        "state_modified": False,
        "provider_calls": False,
        "credentials_opened": False,
        "execution_authority": False,
        "live_enabled": False,
    }


def run(publisher, stop, *, seconds, interval=5):
    if (
        type(seconds) is not int
        or not 1 <= seconds <= 86400
        or type(interval) is not int
        or not 5 <= interval <= 60
    ):
        raise ValueError("Explicit bounded snapshot duration and cadence required")
    deadline = time.monotonic() + seconds
    count = 0
    while not stop.is_set() and time.monotonic() < deadline:
        publisher.publish()
        count += 1
        stop.wait(min(interval, max(0, deadline - time.monotonic())))
    return {
        "status": "STOPPED",
        "snapshots_published": count,
        "execution_authority": False,
        "live_enabled": False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("create", "publish", "check", "run", "recover"))
    for name in ("owner", "destination"):
        parser.add_argument("--" + name, required=True)
    for name in ("reader-uid", "reader-gid"):
        parser.add_argument("--" + name, required=True, type=int)
    parser.add_argument("--seconds", type=int)
    parser.add_argument("--interval", type=int, default=5)
    args = parser.parse_args(argv)
    if (args.operation == "run") != (args.seconds is not None):
        parser.error("Only run requires an explicit --seconds")
    if args.operation == "run" and not (1 <= args.seconds <= 86400 and 5 <= args.interval <= 60):
        parser.error("Bounded duration and cadence required")
    publisher = None
    try:
        paths = args.owner, args.destination, args.reader_uid, args.reader_gid
        if args.operation == "check":
            result = check(*paths)
        else:
            publisher = DashboardPublisher(*paths, create=args.operation == "create",
                                           recover=args.operation == "recover")
            try:
                if args.operation == "run":
                    stop = threading.Event()
                    prior = {
                        sig: signal.signal(sig, lambda *_: stop.set())
                        for sig in (signal.SIGINT, signal.SIGTERM)
                    }
                    try:
                        result = run(publisher, stop, seconds=args.seconds, interval=args.interval)
                    finally:
                        for sig, handler in prior.items():
                            signal.signal(sig, handler)
                else:
                    result = publisher.publish()
            finally:
                publisher.close()
    except (OSError, ValueError, RuntimeError, sqlite3.Error, KeyError, TypeError) as exc:
        reason = "DASHBOARD_SNAPSHOT_UNAVAILABLE"
        if type(exc) is ValueError and str(exc) in JOURNAL_FILE_ERRORS:
            reason = str(exc)
        elif getattr(exc, "sqlite_errorcode", None) == sqlite3.SQLITE_FULL or getattr(exc, "errno", None) == errno.ENOSPC:
            reason = "DASHBOARD_SNAPSHOT_STORAGE_FULL"
        elif isinstance(exc, TimeoutError) or getattr(exc, "sqlite_errorcode", None) == sqlite3.SQLITE_INTERRUPT:
            reason = "DASHBOARD_SNAPSHOT_DEADLINE"
        elif str(exc) == "Retained failed snapshot requires inspection":
            reason = "DASHBOARD_PENDING_SNAPSHOT_RETAINED"
        elif str(exc) == "Unexpected pending snapshot files":
            reason = "DASHBOARD_PENDING_SNAPSHOT_UNSAFE"
        print(
            json.dumps(
                {
                    "status": "UNAVAILABLE",
                    "reason": reason,
                    **({"stage": publisher.stage if publisher else "OPEN_PUBLISHER"}
                       if args.operation != "check" else {}),
                    "execution_authority": False,
                    "live_enabled": False,
                }
            )
        )
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
