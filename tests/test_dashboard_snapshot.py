"""Offline native-account snapshot publication; no provider or model attachment."""

import asyncio
import json
import os
import sqlite3
import stat
import threading
from contextlib import closing
from datetime import timedelta
from pathlib import Path

import pytest
from test_connected_runtime import digest
from test_degen_options import AT
from test_portfolio_replay import request

from app.mixed import dashboard_snapshot as snapshot
from app.mixed.observer import MixedObserver
from app.options.runtime_cli import existing_runtime, initialize


def owner(tmp_path, *, positions=False, value=None):
    value = value or request(tmp_path)
    directory = tmp_path / "owner"
    initialize(directory, value.settings, clock=lambda: AT)
    if positions:
        from test_mixed_accounting import changed
        from test_portfolio_controls import get_intent

        with existing_runtime(directory, clock=lambda: AT) as (runtime, _):
            outcome = asyncio.run(runtime.c.cycle(value.packets[0].frame))
            assert [e["status"] for e in outcome["entries"]] == ["OPEN", "OPEN"]
            for entry in outcome["entries"]:
                intent = get_intent(runtime.c.engine, entry["client_id"])
                quote = next(
                    x.quote
                    for x in value.packets[0].frame.stocks
                    if x.quote.instrument == intent.instrument
                )
                runtime.c.engine.venue.fill_stock(
                    intent,
                    intent.quantity,
                    changed(
                        quote,
                        source_at=AT + timedelta(seconds=1),
                        received_at=AT + timedelta(seconds=1),
                    ),
                    AT + timedelta(seconds=1),
                    fill_id=intent.client_id,
                )
            assert runtime.c.engine.reconcile(
                runtime.c.engine.venue.snapshot(AT + timedelta(seconds=1)),
                now=AT + timedelta(seconds=1),
            )["reconciled"]
    return directory, value.settings


def publisher(
    source, destination, *, create=True, at=AT + timedelta(seconds=2), uid=None, gid=None
):
    return snapshot.DashboardPublisher(
        source,
        destination,
        os.getuid() if uid is None else uid,
        os.getgid() if gid is None else gid,
        create=create,
        clock_source=lambda: at,
    )


def view(path, settings, at=AT + timedelta(seconds=2)):
    return MixedObserver(path, settings.limits.population_id, clock=lambda: at).report(limit=100)


def local_capture_for_fault_injection(worker, path, deadline):
    """Transaction-only faults; real worker transport is covered separately."""
    metrics = {}
    checkpoint = snapshot.capture_source(Path(worker.binding['source_journal']), path,
        worker.binding, deadline=deadline, metrics=metrics)
    return {'status': 'CAPTURED', 'pid': worker.process.pid,
            'source_capture': metrics, 'checkpoint': checkpoint}


@pytest.mark.parametrize("positions", [False, True])
def test_consistent_snapshot_keeps_native_account_and_two_plays(tmp_path, monkeypatch, positions):
    source, settings = owner(tmp_path, positions=positions)
    expected = view(source / "options.db", settings)
    before = digest(source)

    def forbidden(*a, **k):
        pytest.fail("Publisher opened execution, model or credential transport")

    monkeypatch.setattr("app.options.runtime_cli.existing_runtime", forbidden)
    monkeypatch.setattr("app.options.coordinator.model_key", forbidden)
    monkeypatch.setattr("app.options.read_capture.collect", forbidden)
    destination = tmp_path / "dashboard"
    p = publisher(source, destination)
    try:
        result = p.publish()
        assert result["status"] == "PUBLISHED"
        assert result["held_plays"] == result["fills"] == (2 if positions else 0)
        assert not result["source_modified"] and not result["execution_authority"]
        assert not result["credentials_opened"] and not result["provider_calls"]
        assert view(destination / "options.db", settings) == expected
        assert digest(source) == before
        assert not (destination / "runtime.json").exists()
        assert not (destination / "venue.db").exists()
        assert not (destination / ".pending.db").exists()
    finally:
        p.close()
    all_before = digest(tmp_path)
    result = snapshot.check(
        source,
        destination,
        os.getuid(),
        os.getgid(),
        clock_source=lambda: AT + timedelta(seconds=12),
    )
    assert result["publication_age_seconds"] == 10
    assert not result["state_modified"] and digest(tmp_path) == all_before
    with pytest.raises(FileNotFoundError), existing_runtime(destination):
        pass
    with pytest.raises(FileExistsError):
        publisher(source, destination)


def test_host_refresh_reuses_native_snapshot_and_preserves_owner(tmp_path, monkeypatch):
    from test_session_host import load, IMAGE
    source, settings = owner(tmp_path, positions=True)
    before = digest(source)
    host = load()
    exports = tmp_path / 'exports'
    exports.mkdir(mode=0o700)
    monkeypatch.setattr(host, 'EXPORTS', exports)
    # Docker is replaced by the native publisher below. Its local export
    # directory belongs to this test user; root mount validation is covered by
    # the separate real-host permission tests, not this refresh behavior test.
    def fixture_parent(path):
        assert path == exports and path.is_dir()
        assert path.stat().st_uid == os.getuid()
        assert stat.S_IMODE(path.stat().st_mode) == 0o700
    monkeypatch.setattr(host, 'parent', fixture_parent)
    monkeypatch.setattr(host, 'bundle', lambda _: {'strategy_amendment_sha256': 'a' * 64})
    monkeypatch.setattr(host, 'config_mounts', lambda **kw: [])
    operations = []
    def execute(image, module, args, mounts, **kw):
        if module == 'app.mixed.connected_runtime':
            return {}
        assert module == 'app.mixed.dashboard_snapshot'
        operations.append(args[0])
        p = publisher(source, exports / 'connected-price-options-v1', create=args[0] == 'create')
        try:
            return p.publish()
        finally:
            p.close()
    monkeypatch.setattr(host, 'execute', execute)
    for _ in range(3):
        result = host.snapshot(IMAGE)
        assert result['status'] == 'PUBLISHED'
        assert result['held_plays'] == result['fills'] == 2
    assert operations == ['create', 'publish', 'publish']
    assert digest(source) == before
    # Refresh must retain a failed temporary and the last complete publication.
    pending = exports / 'connected-price-options-v1' / '.pending.db'
    pending.write_bytes(b'failed evidence')
    old = (pending.parent / 'options.db').read_bytes()
    with pytest.raises(ValueError, match='Retained failed snapshot'):
        host.snapshot(IMAGE)
    assert pending.read_bytes() == b'failed evidence'
    assert (pending.parent / 'options.db').read_bytes() == old


def test_explicit_recovery_after_three_failed_snapshots_keeps_original_evidence(tmp_path, monkeypatch, capsys):
    source, _ = owner(tmp_path, positions=True)
    source_before = digest(source)
    destination = tmp_path / "dashboard"
    with closing(publisher(source, destination)) as first:
        previous = first.publish()
    old_display = (destination / "options.db").read_bytes()
    flags = ["--owner", str(source), "--destination", str(destination),
             "--reader-uid", str(os.getuid()), "--reader-gid", str(os.getgid())]

    def invoke(operation):
        code = snapshot.main([operation, *flags])
        return code, json.loads(capsys.readouterr().out)

    def expired(_db):
        raise TimeoutError("synthetic projection deadline")

    with monkeypatch.context() as fault:
        fault.setattr(snapshot, "copy_display_tables", expired)
        code, result = invoke("publish")
        assert (code, result["reason"], result["stage"]) == (2, "DASHBOARD_SNAPSHOT_DEADLINE", "PROJECT_DISPLAY")
        for _ in range(2):
            assert invoke("publish")[1]["reason"] == "DASHBOARD_PENDING_SNAPSHOT_RETAINED"
        # Retain a failed SQLite companion without interpreting or adopting it.
        journal = destination / ".pending.db-journal"
        journal.write_bytes(b"synthetic retained rollback evidence")
        journal.chmod(0o600)
        originals = {f.name: (f.stat().st_ino, f.read_bytes()) for f in destination.glob(".pending.db*")}
        code, result = invoke("recover")
        assert (code, result["reason"], result["stage"]) == (2, "DASHBOARD_SNAPSHOT_DEADLINE", "PROJECT_DISPLAY")
        assert old_display == (destination / "options.db").read_bytes()
        assert originals == {f.name: (f.stat().st_ino, f.read_bytes()) for f in destination.glob(".pending.db*")}
        assert not list(destination.glob(".retained-snapshot-*"))
    code, result = invoke("recover")
    assert code == 0 and result["status"] == "PUBLISHED"
    assert result["checkpoint"] == previous["checkpoint"]
    assert result["held_plays"] == result["fills"] == 2
    assert not any(result[k] for k in ("source_modified", "execution_authority", "provider_calls", "live_enabled"))
    archived = destination / result["retained_directory"]
    assert stat.S_IMODE(archived.stat().st_mode) == 0o700
    assert originals == {f.name: (f.stat().st_ino, f.read_bytes()) for f in archived.iterdir()}
    assert not list(destination.glob(".pending.db*"))
    code, repeated = invoke("recover")
    assert code == 0 and repeated["retained_directory"] is None
    assert invoke("publish")[1]["status"] == "PUBLISHED"
    assert digest(source) == source_before


def test_interrupted_snapshot_evidence_move_resumes_same_archive(tmp_path, monkeypatch):
    source, _ = owner(tmp_path)
    destination = tmp_path / "dashboard"
    with closing(publisher(source, destination)) as p:
        p.publish()
    for name in snapshot.PENDING_FAMILY:
        path = destination / name
        path.write_bytes(name.encode())
        path.chmod(0o600)
    moving = os.rename

    def interrupt(src, dst):
        if src.name == ".pending.db":
            raise OSError("interrupted before moving marker")
        return moving(src, dst)

    def recover():
        return snapshot.DashboardPublisher(source, destination, os.getuid(), os.getgid(),
                                           clock_source=lambda: AT + timedelta(seconds=3), recover=True)

    with monkeypatch.context() as fault, closing(recover()) as p:
        fault.setattr(snapshot.os, "rename", interrupt)
        with pytest.raises(OSError, match="interrupted before moving marker"):
            p.publish()
        with pytest.raises(BlockingIOError):
            recover()
    archive, = destination.glob(".retained-snapshot-*")
    assert (destination / ".pending.db").read_bytes() == b".pending.db"
    with pytest.raises(ValueError, match="Retained failed"):
        publisher(source, destination, create=False)
    with closing(recover()) as p:
        assert p.publish()["retained_directory"] == archive.name
    assert {f.name: f.read_bytes() for f in archive.iterdir()} == {
        name: name.encode() for name in snapshot.PENDING_FAMILY
    }


@pytest.mark.parametrize("damage", ["symlink", "hardlink", "public", "orphan"])
def test_recovery_rejects_unexpected_pending_files_before_publication(tmp_path, damage):
    source, _ = owner(tmp_path)
    destination = tmp_path / "dashboard"
    with closing(publisher(source, destination)) as p:
        p.publish()
    pending = destination / ".pending.db"
    if damage == "symlink":
        pending.symlink_to(source / "options.db")
    elif damage == "hardlink":
        os.link(source / "options.db", pending)
    else:
        path = pending if damage == "public" else destination / ".pending.db-wal"
        path.touch(mode=0o600)
        path.chmod(0o644 if damage == "public" else 0o600)
    before = digest(tmp_path)
    with pytest.raises(ValueError, match="Retained failed"):
        publisher(source, destination, create=False)
    with closing(snapshot.DashboardPublisher(source, destination, os.getuid(), os.getgid(),
                                            clock_source=lambda: AT, recover=True)) as p:
        with pytest.raises(ValueError, match="Unexpected pending snapshot files"):
            p.publish()
    assert before == digest(tmp_path)


def test_existing_native_owner_lease_does_not_block_stored_snapshot(tmp_path):
    source, settings = owner(tmp_path)
    destination = tmp_path / "dashboard"
    with existing_runtime(source, clock=lambda: AT) as (runtime, _):
        before = digest(source)
        p = publisher(source, destination)
        try:
            p.publish()
        finally:
            p.close()
        assert digest(source) == before
        assert view(destination / "options.db", settings)["status"] == "OK"
        assert not runtime.running


def test_wal_commit_is_copied_without_copying_uncommitted_rows(tmp_path):
    source, settings = owner(tmp_path)
    writer = sqlite3.connect(source / "options.db")
    try:
        writer.execute("PRAGMA journal_mode=WAL")
        writer.execute(
            "INSERT INTO execution_events(occurred_at,kind,payload) VALUES(?,?,?)",
            (AT.isoformat(), "COMMITTED_SNAPSHOT_TEST", "{}"),
        )
        writer.commit()
        committed = writer.execute("SELECT MAX(sequence) FROM execution_events").fetchone()[0]
        writer.execute(
            "INSERT INTO execution_events(occurred_at,kind,payload) VALUES(?,?,?)",
            (AT.isoformat(), "UNCOMMITTED_SNAPSHOT_TEST", "{}"),
        )
        destination = tmp_path / "dashboard"
        p = publisher(source, destination)
        try:
            result = p.publish()
        finally:
            p.close()
        assert result["checkpoint"]["owner_revision"] == committed
        with sqlite3.connect(destination / "options.db") as db:
            assert (
                db.execute(
                    "SELECT COUNT(*) FROM execution_events WHERE kind='UNCOMMITTED_SNAPSHOT_TEST'"
                ).fetchone()[0]
                == 0
            )
            assert db.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
        assert view(destination / "options.db", settings)["status"] == "OK"
    finally:
        writer.rollback()
        writer.close()


def test_atomic_replace_leaves_existing_open_reader_on_complete_old_snapshot(tmp_path):
    source, settings = owner(tmp_path)
    destination = tmp_path / "dashboard"
    p = publisher(source, destination)
    try:
        first = p.publish()
        original_inode = (destination / "options.db").stat().st_ino
        old_reader = sqlite3.connect(f"file:{destination / 'options.db'}?mode=ro", uri=True)
        old_reader.execute("BEGIN")
        old_revision = old_reader.execute("SELECT MAX(sequence) FROM execution_events").fetchone()[
            0
        ]
        with sqlite3.connect(source / "options.db") as db:
            db.execute(
                "INSERT INTO execution_events(occurred_at,kind,payload) VALUES(?,?,?)",
                (AT.isoformat(), "NEXT_SNAPSHOT", "{}"),
            )
        second = p.publish()
        assert second["checkpoint"]["owner_revision"] == first["checkpoint"]["owner_revision"] + 1
        assert (destination / "options.db").stat().st_ino != original_inode
        assert (
            old_reader.execute("SELECT MAX(sequence) FROM execution_events").fetchone()[0]
            == old_revision
        )
        old_reader.close()
        assert view(destination / "options.db", settings)["revision"] == old_revision + 1
    finally:
        p.close()


def test_publisher_lease_excludes_second_writer(tmp_path):
    source, _ = owner(tmp_path)
    destination = tmp_path / "dashboard"
    p = publisher(source, destination)
    try:
        p.publish()
        with pytest.raises(BlockingIOError):
            publisher(source, destination, create=False)
    finally:
        p.close()
    reopened = publisher(source, destination, create=False)
    try:
        assert reopened.publish()["status"] == "PUBLISHED"
    finally:
        reopened.close()


@pytest.mark.parametrize("damage", ["revision", "generation", "sequence", "clock"])
def test_backward_source_never_replaces_latest_good_snapshot(tmp_path, damage):
    source, _ = owner(tmp_path)
    destination = tmp_path / "dashboard"
    with sqlite3.connect(source / "options.db") as db:
        db.execute("UPDATE execution_option_runtime SET generation=2,feed_sequence=2")
    p = publisher(source, destination)
    try:
        p.publish()
        before = (destination / "options.db").read_bytes()
        if damage == "clock":
            p.clock = lambda: AT + timedelta(seconds=1)
        else:
            with sqlite3.connect(source / "options.db") as db:
                if damage == "revision":
                    db.execute(
                        "DELETE FROM execution_events WHERE sequence=(SELECT MAX(sequence) FROM execution_events)"
                    )
                else:
                    db.execute(
                        "UPDATE execution_option_runtime SET "
                        + ("generation" if damage == "generation" else "feed_sequence")
                        + "=1"
                    )
        with pytest.raises(ValueError, match="regressed"):
            p.publish()
        assert (destination / "options.db").read_bytes() == before
        assert (destination / ".pending.db").exists()
    finally:
        p.close()
    with pytest.raises(ValueError, match="Retained failed"):
        publisher(source, destination, create=False)


@pytest.mark.parametrize("damage", ["frozen", "binding", "symlink", "public", "reader"])
def test_invalid_bindings_fail_before_publication(tmp_path, damage):
    source, _ = owner(tmp_path)
    destination = tmp_path / "dashboard"
    p = publisher(source, destination)
    try:
        p.publish()
    finally:
        p.close()
    if damage == "frozen":
        with sqlite3.connect(source / "options.db") as db:
            db.execute("UPDATE execution_control SET halt_reason='FROZEN_OFFLINE_REPLAY'")
    elif damage == "binding":
        (destination / "binding.json").write_text("{}")
    elif damage == "public":
        (destination / "options.db").chmod(0o644)
    elif damage == "symlink":
        (destination / "options.db").rename(destination / "retained.db")
        (destination / "options.db").symlink_to(destination / "retained.db")
    before = digest(tmp_path)
    with pytest.raises(ValueError):
        publisher(
            source, destination, create=False, uid=os.getuid() + 1 if damage == "reader" else None
        )
    assert digest(tmp_path) == before


def test_failed_validation_preserves_last_good_snapshot_and_partial_evidence(tmp_path, monkeypatch):
    source, _ = owner(tmp_path)
    destination = tmp_path / "dashboard"
    p = publisher(source, destination)
    try:
        p.publish()
        before = (destination / "options.db").read_bytes()
        copy = snapshot.copy_display_tables

        def damaged_copy(db):
            copy(db)
            db.execute("UPDATE main.execution_portfolio_control SET snapshot_json='{}'")

        monkeypatch.setattr(snapshot, "copy_display_tables", damaged_copy)
        with pytest.raises(ValueError, match="accounting unavailable"):
            p.publish()
        assert (destination / "options.db").read_bytes() == before
        assert (destination / ".pending.db").exists()
    finally:
        p.close()


def test_shutdown_stops_only_the_publisher(tmp_path):
    source, _ = owner(tmp_path)
    p = publisher(source, tmp_path / "dashboard")
    before = digest(source)

    class Stop:
        stopped = False

        def is_set(self):
            return self.stopped

        def wait(self, _seconds):
            self.stopped = True

    try:
        result = snapshot.run(p, Stop(), seconds=10)
        assert result["snapshots_published"] == 1
        stop = threading.Event()
        stop.set()
        assert snapshot.run(p, stop, seconds=10)["snapshots_published"] == 0
        assert digest(source) == before
    finally:
        p.close()


def test_cross_uid_snapshot_is_readable_by_unprivileged_dashboard_without_auth_copy(tmp_path):
    if os.getuid() != 0:
        pytest.skip("Cross-UID publication requires root")
    for kind in ("uid", "gid"):
        mapping = Path(f"/proc/self/{kind}_map")
        if mapping.exists() and not any(
            int(start) <= 10001 < int(start) + int(count)
            for start, _outside, count in (
                line.split() for line in mapping.read_text().splitlines()
            )
        ):
            pytest.skip(f"Reader 10001 is not mapped in this environment: {kind}")
    source, settings = owner(tmp_path, positions=True)
    destination = tmp_path / "dashboard"
    p = publisher(source, destination, uid=10001, gid=10001)
    try:
        p.publish()
        p.publish()  # Existing reader-owned snapshot can be checked and replaced.
    finally:
        p.close()
    info = (destination / "options.db").stat()
    assert (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (10001, 10001, 0o600)
    assert stat.S_IMODE(destination.stat().st_mode) == 0o711
    assert (destination / "binding.json").stat().st_uid == 0
    # A child inherits the directory descriptor to model a Docker directory bind
    # without opening up pytest's private ancestor directories.
    fd = os.open(destination, os.O_RDONLY | os.O_DIRECTORY)
    read_fd, write_fd = os.pipe()
    pid = os.fork()
    if pid == 0:
        try:
            os.close(read_fd)
            os.fchdir(fd)
            os.close(fd)
            os.setgroups([])
            os.setgid(10001)
            os.setuid(10001)
            report = view(Path("/proc/self/cwd/options.db"), settings)
            out = {
                "uid": os.getuid(),
                "status": report["status"],
                "plays": len(report["positions"]),
                "fills": report["fill_count"],
            }
            os.write(write_fd, json.dumps(out).encode())
            os._exit(0)
        except BaseException:  # noqa: BLE001 -- forked child must not reenter pytest
            os._exit(1)
    os.close(write_fd)
    os.close(fd)
    payload = os.read(read_fd, 4096)
    os.close(read_fd)
    _, status = os.waitpid(pid, 0)
    assert status == 0 and json.loads(payload) == {
        "uid": 10001,
        "status": "OK",
        "plays": 2,
        "fills": 2,
    }


@pytest.mark.parametrize("failure", ["deadline", "ownership", "replace"])
def test_failed_publication_retains_last_complete_snapshot(tmp_path, monkeypatch, failure):
    source, _ = owner(tmp_path)
    destination = tmp_path / "dashboard"
    p = publisher(source, destination)
    try:
        p.publish()
        original = (destination / "options.db").read_bytes()
        before = digest(source)

        def fail(*_args, **_kwargs):
            raise PermissionError("injected publication failure")

        if failure == "deadline":
            monkeypatch.setattr(snapshot, "BACKUP_SECONDS", -1)
        elif failure == "ownership":
            monkeypatch.setattr(snapshot.os, "fchown", fail)
        else:
            monkeypatch.setattr(snapshot.os, "replace", fail)
        with pytest.raises(OSError):
            p.publish()
        assert (destination / "options.db").read_bytes() == original
        assert (destination / ".pending.db").exists()
        assert digest(source) == before
    finally:
        p.close()


def test_publish_after_owner_outgrows_display_with_two_verified_plays(tmp_path):
    from app.mixed.dashboard_reader import guard
    from app.options.engine import fingerprint

    value = request(tmp_path)
    source, settings = owner(tmp_path, positions=True, value=value)
    directory = tmp_path / "dashboard"
    journal = source / "options.db"
    at = AT + timedelta(seconds=2)
    p = publisher(source, directory)
    try:
        first = p.publish()
    finally:
        p.close()

    with sqlite3.connect(journal) as db:
        # Grow the original append-only input table. JSON whitespace is ignored
        # by the canonical packet hash. Each packet has its own native sequence.
        db.execute(
            "CREATE TABLE IF NOT EXISTS execution_option_scope_runtime_inputs("
            "sequence INTEGER PRIMARY KEY,packet_hash TEXT NOT NULL,packet_json TEXT NOT NULL,"
            "accepted_at TEXT NOT NULL,action_key TEXT UNIQUE,status TEXT NOT NULL,result_json TEXT)"
        )
        for seq in range(1, 1026):
            packet = value.packets[1].model_copy(update={"sequence": seq})
            fields = (seq, fingerprint(packet), packet.model_dump_json().ljust(65536),
                      packet.recorded_at.isoformat())
            db.execute("INSERT INTO execution_mixed_runtime_inputs VALUES (?,?,?,?,?)",
                       (*fields, "DELIVERED"))
            db.execute("INSERT INTO execution_option_scope_runtime_inputs VALUES (?,?,?,?,?,?,?)",
                       (*fields, None, "OBSERVED", None))
        db.execute("UPDATE execution_option_runtime SET feed_sequence=?,frame_hash=?,"
                   "status='STOPPED',reason='OPTION_RUNTIME_STOPPED'", (seq, fingerprint(packet)))
        db.execute("UPDATE execution_control SET halted=1,halt_reason='OPTION_RUNTIME_STOPPED'")
        db.execute("INSERT INTO execution_events(occurred_at,kind,payload) VALUES(?,?,?)",
                   (at.isoformat(), "OPTION_RUNTIME_STOPPED", "{}"))
    before = digest(source)
    assert journal.stat().st_size > 64 * 1024 * 1024
    p = publisher(source, directory, create=False, at=at)
    try:
        result = p.publish()
    finally:
        p.close()
    assert result["checkpoint"]["owner_revision"] > first["checkpoint"]["owner_revision"]
    assert result["checkpoint"]["feed_sequence"] == seq
    assert result["held_plays"] == result["fills"] == 2
    assert guard(directory, p.binding, clock_source=lambda: at + timedelta(hours=2))[
        "publication_state"] == "STOPPED_RECORDS"
    assert (directory / "options.db").stat().st_size < 64 * 1024 * 1024
    assert view(directory / "options.db", settings) == MixedObserver(
        journal, settings.limits.population_id, clock=lambda: at, native_journal=True,
    ).report(limit=100)
    with sqlite3.connect(directory / "options.db") as db:
        assert db.execute("SELECT sequence FROM execution_mixed_runtime_inputs").fetchall() == [(seq,)]
        assert db.execute(
            "SELECT COUNT(*),COUNT(DISTINCT packet_hash),MAX(length(packet_json)) "
            "FROM execution_option_scope_runtime_inputs WHERE status='OBSERVED'"
        ).fetchone() == (seq, seq, 0)
    assert digest(source) == before


def test_projected_database_is_rejected_as_native_owner(tmp_path):
    from app.mixed.connected_runtime import inspect_owner

    source, settings = owner(tmp_path)
    directory = tmp_path / "dashboard"
    p = publisher(source, directory)
    try:
        p.publish()
    finally:
        p.close()
    os.replace(directory / "options.db", source / "options.db")
    with pytest.raises(ValueError, match="cannot be used as an execution source"):
        inspect_owner(source, settings, clock_source=lambda: AT)


def test_large_native_journal_still_requires_private_mode(tmp_path):
    source, _ = owner(tmp_path)
    (source / "options.db").chmod(0o644)
    with pytest.raises(ValueError, match="JOURNAL_MODE_UNSAFE"):
        publisher(source, tmp_path / "dashboard")
    assert not (tmp_path / "dashboard").exists()


@pytest.mark.parametrize('positions', [False, True])
def test_accounting_publication_does_not_render_slow_dashboard_history(tmp_path, monkeypatch, positions):
    from types import SimpleNamespace
    from app.mixed import observer
    source, settings = owner(tmp_path, positions=positions)
    before = digest(source)
    destination = tmp_path / 'dashboard'
    p = publisher(source, destination)
    elapsed = [0.0]
    real_clock = snapshot.time.monotonic
    original_stream = observer.stored_stream

    def slow_stream(*args, **kwargs):
        elapsed[0] += snapshot.BACKUP_SECONDS + 1
        return original_stream(*args, **kwargs)

    try:
        with monkeypatch.context() as patch:
            patch.setattr(snapshot, 'time', SimpleNamespace(monotonic=lambda: real_clock() + elapsed[0]))
            patch.setattr(observer, 'stored_stream', slow_stream)
            result = p.publish()
        assert result['status'] == 'PUBLISHED'
        assert elapsed[0] == 0
        assert result['held_plays'] == result['fills'] == (2 if positions else 0)
        assert view(destination / 'options.db', settings) == view(source / 'options.db', settings)
        assert digest(source) == before
    finally:
        p.close()


@pytest.mark.parametrize('damage', ['cash', 'incomplete', 'unresolved'])
def test_accounting_only_publication_still_rejects_damaged_account(tmp_path, monkeypatch, damage):
    source, _ = owner(tmp_path)
    destination = tmp_path / 'dashboard'
    p = publisher(source, destination)
    try:
        p.publish()
        before = digest(source)
        published = (destination / 'options.db').read_bytes()
        original = snapshot.copy_display_tables

        def damaged_projection(db):
            original(db)
            if damage == 'unresolved':
                db.execute("UPDATE main.execution_control SET issues_json='[\"UNRESOLVED\"]'")
            else:
                value = json.loads(db.execute('SELECT snapshot_json FROM main.execution_portfolio_control').fetchone()[0])
                if damage == 'cash':
                    value['cash'] = str(int(value['cash']) + 1)
                else:
                    value['complete'] = False
                db.execute('UPDATE main.execution_portfolio_control SET snapshot_json=?', (json.dumps(value),))

        monkeypatch.setattr(snapshot, 'copy_display_tables', damaged_projection)
        with pytest.raises(ValueError, match='accounting unavailable'):
            p.publish()
        assert digest(source) == before
        assert (destination / 'options.db').read_bytes() == published
        assert (destination / '.pending.db').exists()
    finally:
        p.close()


def test_projection_never_copies_full_source_and_releases_owner_before_accounting(tmp_path, monkeypatch):
    from app.mixed.dashboard_worker import DashboardWorker
    source, settings = owner(tmp_path, positions=True)
    before = digest(source)
    original_copy = snapshot._copy_selected_tables
    original_capture = DashboardWorker.capture
    original_verify = DashboardWorker.verify
    stages = []

    def forbidden(*args, **kwargs):
        pytest.fail('Display publication copied the full retained database')

    def project(db, **kwargs):
        owner_file = next(r[2] for r in db.execute('PRAGMA database_list') if r[1] == 'owner')
        native = Path(owner_file) == source / 'options.db'
        with closing(sqlite3.connect(source / 'options.db', timeout=0)) as contender:
            if native:
                with pytest.raises(sqlite3.OperationalError, match='locked'):
                    contender.execute('BEGIN EXCLUSIVE')
            else:
                contender.execute('BEGIN EXCLUSIVE')
                contender.rollback()
        assert not native
        result = original_copy(db, **kwargs)
        stages.append('projected')
        return result

    def capture(self, *args, **kwargs):
        result = original_capture(self, *args, **kwargs)
        with closing(sqlite3.connect(source / 'options.db', timeout=0)) as contender:
            contender.execute('BEGIN EXCLUSIVE')
            contender.rollback()
        stages.append('captured')
        return result

    def verify(self, *args, **kwargs):
        # Expensive accounting must not retain a native read lock.
        with closing(sqlite3.connect(source / 'options.db', timeout=0)) as contender:
            contender.execute('BEGIN EXCLUSIVE')
            contender.rollback()
        stages.append('accounting')
        return original_verify(self, *args, **kwargs)

    monkeypatch.setattr(snapshot, 'copy_source', forbidden)
    monkeypatch.setattr(snapshot, '_copy_selected_tables', project)
    monkeypatch.setattr(DashboardWorker, 'capture', capture)
    monkeypatch.setattr(DashboardWorker, 'verify', verify)
    destination = tmp_path / 'dashboard'
    with closing(publisher(source, destination)) as p:
        assert p.publish()['status'] == 'PUBLISHED'
    assert stages == ['captured', 'projected', 'accounting']
    assert digest(source) == before
    assert view(destination / 'options.db', settings) == view(source / 'options.db', settings)


def test_projection_read_lock_deadline_releases_owner_and_preserves_display(tmp_path, monkeypatch):
    from types import SimpleNamespace
    from app.mixed.dashboard_worker import DashboardWorker
    source, _ = owner(tmp_path)
    destination = tmp_path / 'dashboard'
    with closing(publisher(source, destination)) as p:
        p.publish()
        previous = (destination / 'options.db').read_bytes()
        before = digest(source)
        original = snapshot._capture_selected_tables
        real = snapshot.time.monotonic
        elapsed = [0.0]

        def expired(db, **kwargs):
            result = original(db, **kwargs)
            elapsed[0] += 1.0
            return result

        with monkeypatch.context() as patch:
            patch.setattr(snapshot, 'time', SimpleNamespace(monotonic=lambda: real() + elapsed[0], sleep=lambda _seconds: None))
            patch.setattr(snapshot, '_capture_selected_tables', expired)
            patch.setattr(DashboardWorker, 'capture', local_capture_for_fault_injection)
            with pytest.raises(TimeoutError, match='read-lock bound'):
                p.publish()
        with closing(sqlite3.connect(source / 'options.db', timeout=0)) as contender:
            contender.execute('BEGIN EXCLUSIVE')
            contender.rollback()
        assert (destination / 'options.db').read_bytes() == previous
        assert (destination / '.pending.db').exists()
        assert digest(source) == before


@pytest.mark.parametrize('release', [False, True])
def test_projection_retries_only_before_acquiring_snapshot(tmp_path, release):
    from concurrent.futures import ThreadPoolExecutor
    import time
    source, _ = owner(tmp_path)
    with closing(publisher(source, tmp_path / 'dashboard')) as p:
        binding = p.binding
    writer = sqlite3.connect(source / 'options.db')
    writer.execute('BEGIN EXCLUSIVE')

    def copy():
        with closing(sqlite3.connect((tmp_path / 'projected.db').as_uri(), uri=True, timeout=0)) as target:
            return snapshot.project_source(source / 'options.db', target, binding,
                                           deadline=time.monotonic() + (1 if release else .05))
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            result = pool.submit(copy)
            if release:
                time.sleep(.05)
                assert not result.done()
                writer.rollback()
                assert result.result(timeout=2)['owner_revision'] >= 0
            else:
                with pytest.raises(TimeoutError, match='projection exceeded'):
                    result.result(timeout=1)
    finally:
        writer.rollback()
        writer.close()


@pytest.mark.parametrize('failure', ['post_copy', 'sql_interrupt'])
def test_timed_out_capture_retries_fresh_without_holding_native_reader(tmp_path, monkeypatch, failure):
    from types import SimpleNamespace
    import time
    from app.mixed.dashboard_worker import DashboardWorker
    source, settings = owner(tmp_path, positions=True)
    before = digest(source)
    original = snapshot._capture_selected_tables
    elapsed, captures, pauses, interrupted = [0.0], [], [], []
    real = time.monotonic

    def delayed_once(db, **kwargs):
        native = next(r[2] for r in db.execute('PRAGMA database_list') if r[1] == 'owner') == str(source / 'options.db')
        if native:
            captures.append(True)
            if len(captures) == 1 and failure == 'sql_interrupt':
                elapsed[0] += 1.0
        try:
            if native and len(captures) == 1 and failure == 'sql_interrupt':
                db.execute("WITH RECURSIVE n(x) AS (VALUES(1) UNION ALL SELECT x+1 FROM n WHERE x<10000) SELECT sum(x) FROM n").fetchone()
            result = original(db, **kwargs)
        except sqlite3.OperationalError as exc:
            assert exc.sqlite_errorcode == sqlite3.SQLITE_INTERRUPT
            interrupted.append(True)
            raise
        if native and len(captures) == 1 and failure == 'post_copy':
            elapsed[0] += 1.0
        return result

    def pause(_seconds):
        # The expired capture is completely rolled back before yielding.
        with closing(sqlite3.connect(source / 'options.db', timeout=0)) as writer:
            writer.execute('BEGIN EXCLUSIVE')
            writer.rollback()
        pauses.append(True)

    monkeypatch.setattr(snapshot, '_capture_selected_tables', delayed_once)
    monkeypatch.setattr(DashboardWorker, 'capture', local_capture_for_fault_injection)
    monkeypatch.setattr(snapshot, 'time', SimpleNamespace(monotonic=lambda: real() + elapsed[0], sleep=pause))
    destination = tmp_path / 'dashboard'
    with closing(publisher(source, destination)) as p:
        result = p.publish()
    assert {k: result['source_capture'][k] for k in ('attempts', 'retries')} == {'attempts': 2, 'retries': 1}
    assert 0 < result['source_capture']['selected_bytes'] <= snapshot.MAX_CAPTURE_BYTES
    assert result['source_capture']['selected_rows'] > 0
    assert captures == [True, True] and pauses == [True]
    assert bool(interrupted) == (failure == 'sql_interrupt')
    assert digest(source) == before
    assert view(destination / 'options.db', settings) == view(source / 'options.db', settings)


def test_memory_capture_is_read_only_consistent_and_detached_before_disk(tmp_path, monkeypatch):
    import time
    source, settings = owner(tmp_path, positions=True)
    before = digest(source)
    with closing(publisher(source, tmp_path / 'dashboard')) as p:
        binding = p.binding
    selected, materialize = snapshot._capture_selected_tables, snapshot._materialize_selected_tables
    stages = []

    def capture(db, **kwargs):
        assert next(row[2] for row in db.execute('PRAGMA database_list') if row[1] == 'main') == ''
        with pytest.raises(sqlite3.OperationalError, match='readonly'):
            db.execute('UPDATE owner.execution_control SET halted=0')
        with closing(sqlite3.connect(source / 'options.db', timeout=0)) as writer:
            with pytest.raises(sqlite3.OperationalError, match='locked'):
                writer.execute('BEGIN EXCLUSIVE')
        stages.append('consistent_read_only_capture')
        return selected(db, **kwargs)

    def build(target, capture, **kwargs):
        assert not any(row[1] == 'owner' for row in capture.execute('PRAGMA database_list'))
        with closing(sqlite3.connect(source / 'options.db', timeout=0)) as writer:
            writer.execute('BEGIN EXCLUSIVE')
            writer.rollback()
        stages.append('released_before_disk')
        return materialize(target, capture, **kwargs)

    monkeypatch.setattr(snapshot, '_capture_selected_tables', capture)
    monkeypatch.setattr(snapshot, '_materialize_selected_tables', build)
    metrics = {}
    target = tmp_path / 'captured.db'
    snapshot.capture_source(source / 'options.db', target, binding,
                            deadline=time.monotonic() + 5, metrics=metrics)
    assert stages == ['consistent_read_only_capture', 'released_before_disk']
    assert metrics['phase'] == 'COMPLETE' and 0 < metrics['selected_bytes'] <= snapshot.MAX_CAPTURE_BYTES
    assert view(target, settings) == view(source / 'options.db', settings)
    assert digest(source) == before


def test_memory_capture_page_limit_fails_without_changing_native_owner(tmp_path, monkeypatch):
    import time
    source, _ = owner(tmp_path)
    before = digest(source)
    with closing(publisher(source, tmp_path / 'dashboard')) as p:
        binding = p.binding
    monkeypatch.setattr(snapshot, 'MAX_CAPTURE_BYTES', 4096)
    with pytest.raises(sqlite3.Error):
        snapshot.capture_source(source / 'options.db', tmp_path / 'bounded.db', binding,
                                deadline=time.monotonic() + 5)
    assert digest(source) == before
