"""Bounded diagnostic writer; no connection or commit on the financial path."""

from threading import Event, Lock, Thread
import sqlite3
import time
from uuid import uuid4

from app.execution.telemetry_store import connect_store
from app.execution.timing_journal import RuntimeTimings


class DetachedTimings(RuntimeTimings):
    def __init__(self, path, binding):
        super().__init__()
        self.path, self.binding = path, dict(binding)
        self.storage_metadata = {
            "trace_storage": "DETACHED",
            "telemetry_version": binding["version"],
            "authority_id": binding["authority_id"],
            "telemetry_id": binding["telemetry_id"],
        }
        self._writer_id = str(uuid4())
        self._wake, self._closing = Event(), Event()
        self._lifecycle = Lock()
        self._thread = None
        self._dropped = self._failures = 0
        self._last_error = None

    def _failure(self, name):
        with self._lock:
            self._failures += 1
            self._last_error = name

    def _notify(self):
        if self._thread is None:
            self._thread = Thread(target=self._run, name="paper-timings", daemon=True)
            try:
                self._thread.start()
            except (RuntimeError, OSError) as exc:
                self._thread = None
                self._failure(type(exc).__name__)
        self._wake.set()

    def start(self, at, value):
        with self._lifecycle:
            record = None if self._closing.is_set() else super().start(at, value)
            if record is None:
                with self._lock:
                    self._dropped += 1
            if not self._closing.is_set():
                self._notify()
            return record

    def finish(self, record, value):
        if record is None:  # A rejected start was counted once already.
            return False
        with self._lifecycle:
            accepted = not self._closing.is_set() and super().finish(record, value)
            if not accepted:
                with self._lock:
                    self._dropped += 1
            if not self._closing.is_set():
                self._notify()
            return accepted

    def flush(self, db):
        # ExecutionJournal calls this inside its financial transaction. Deliberately
        # no diagnostics I/O, acknowledgement or trigger creation occurs there.
        return ()

    def _write_once(self, *, closing=False):
        # DELETE-mode readers may temporarily prevent COMMIT. Retry the rolled
        # back diagnostic transaction for at most one second, off the financial
        # thread. A still-busy store remains a recorded failure; nothing is
        # acknowledged until its commit succeeds. The existing close bound is 2s.
        deadline = time.monotonic() + 1
        while True:
            try:
                self._write_transaction(closing=closing, deadline=deadline)
                return
            except Exception as exc:  # noqa: BLE001 -- diagnostics cannot cancel protection
                code = getattr(exc, 'sqlite_errorcode', 0)
                remaining = deadline - time.monotonic()
                if isinstance(exc, sqlite3.OperationalError) and code & 255 == sqlite3.SQLITE_BUSY and remaining > 0:
                    time.sleep(min(0.01, remaining))
                    continue
                cause, label = exc, type(exc).__name__
                for _ in range(8):
                    label = getattr(cause, "sqlite_errorname", label)
                    cause = cause.__cause__ or cause.__context__
                    if cause is None:
                        break
                self._failure(label)
                if time.monotonic() < deadline:
                    try:
                        self._write_transaction(closing=closing, deadline=deadline, health_only=True)
                    except Exception:  # noqa: BLE001 -- missing/unclosed health still fails qualification
                        pass
                return

    def _write_transaction(self, *, closing, deadline, health_only=False):
        acknowledged = ()
        try:
            with connect_store(self.path, self.binding, writable=True) as db:
                db.set_progress_handler(lambda: int(time.monotonic() >= deadline), 1000)
                if not health_only:
                    acknowledged = super().flush(db, propagate_errors=True)
                with self._lock:
                    completed = {record for record, version, _ in acknowledged
                                 if record.version == version}
                    pending = len(self._pending.keys() - completed)
                    status = ("INCOMPLETE" if pending else "CLOSED") if closing else "RUNNING"
                    state = (self._writer_id, status, self._dropped, self._failures,
                             self._last_error, pending)
                db.execute("INSERT INTO telemetry_writers VALUES(?,?,?,?,?,?) "
                           "ON CONFLICT(id) DO UPDATE SET status=excluded.status,dropped=excluded.dropped,"
                           "failures=excluded.failures,last_error=excluded.last_error,pending=excluded.pending", state)
                db.commit()
                self.committed(acknowledged)
        except BaseException:
            self.rolled_back(acknowledged)
            raise

    def _run(self):
        while True:
            # Idle diagnostics do no periodic writes. Failed pending work gets
            # a bounded retry interval; new/finished records explicitly wake us.
            self._wake.wait(0.25 if self.pending else None)
            self._wake.clear()
            closing = self._closing.is_set()
            self._write_once(closing=closing)
            if closing:
                return
            # Bound retry/write frequency even when concurrent roots notify us.
            self._closing.wait(0.1)

    def close(self):
        with self._lifecycle:
            self._closing.set()
            self._wake.set()
            thread = self._thread
        if thread is not None:
            thread.join(timeout=2)
        return self.health()

    def health(self):
        with self._lock:
            return {"pending": len(self._pending), "dropped": self._dropped,
                    "failures": self._failures, "last_error": self._last_error,
                    "writer_alive": bool(self._thread and self._thread.is_alive())}
