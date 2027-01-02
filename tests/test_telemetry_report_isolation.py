"""Live diagnostic reports must release source locks before expensive analysis."""

import sqlite3
from contextlib import closing
from pathlib import Path
from threading import Event, Thread

import pytest
from test_detached_timings import seed
from test_option_execution import NOW
from test_paper_session_report import module as reports

from app.execution import telemetry_store as store
from app.execution.telemetry_writer import DetachedTimings


@pytest.mark.parametrize('explicit_scratch,seed_mib', [(False, 0), (True, 112)])
def test_archive_analysis_does_not_block_a_diagnostic_commit(tmp_path, monkeypatch, explicit_scratch, seed_mib):
    from soak_worker import seed_capacity

    state = seed(tmp_path)
    padding_rows = seed_capacity(state.journal, seed_mib)
    binding = store.migrate_stopped(state.journal.path, now=NOW)
    writer = DetachedTimings(state.journal.path, binding)
    monkeypatch.setattr(writer, '_notify', lambda: None)
    writer.start(NOW.isoformat(), {'status': 'COMPLETE', **writer.storage_metadata})
    analyzing, release = Event(), Event()
    original = reports._telemetry.archive_manifest
    outcome, errors = [], []
    scratch = tmp_path / 'report-copies'
    scratch.mkdir(mode=0o700)
    monkeypatch.setattr(reports.tempfile, 'tempdir', str(scratch))
    original_financial = state.journal.path.read_bytes()
    views = []

    def archive(db, **kwargs):
        view = Path(db.execute('PRAGMA database_list').fetchone()[2])
        views.append(view)
        value = original(db, **kwargs)
        analyzing.set()
        assert release.wait(4), 'Report analysis was not released'
        return value

    monkeypatch.setattr(reports._telemetry, 'archive_manifest', archive)

    def report():
        try:
            with closing(reports.connection(state.journal.path)) as db:
                outcome.append(reports.stored_runtime_timing_evidence(
                    db, state.journal.path, NOW.isoformat(), NOW.isoformat(),
                    scratch_directory=scratch if explicit_scratch else None))
        except BaseException as exc:  # noqa: BLE001 -- propagate background failures to the test
            errors.append(exc)

    reader = Thread(target=report)
    reader.start()
    try:
        assert analyzing.wait(4), 'Report never reached archive analysis'
        # No simulated SQLite response: this attempts a real DELETE-mode commit
        # while the report is paused inside its expensive verification phase.
        writer._write_once(closing=True)
        assert writer.health()['failures'] == 0, writer.health()
        assert not writer.pending
    finally:
        release.set()
        reader.join(4)
    assert not reader.is_alive() and not errors
    assert outcome[0]['storage']['archive'] == 'CONTENT_VERIFIED'
    assert outcome[0]['records'] == 1  # Concurrent append belongs to the next report.
    assert state.journal.path.read_bytes() == original_financial
    assert all(view.parent.parent == scratch and view != store.store_path(state.journal.path) for view in views)
    assert views and not any(view.exists() for view in views)
    assert not list(scratch.iterdir())
    with store.connect_store(state.journal.path, binding) as db:
        assert tuple(db.execute('SELECT status,failures,pending FROM telemetry_writers').fetchone()) == ('CLOSED', 0, 0)
        assert db.execute('SELECT COUNT(*) FROM execution_runtime_timings').fetchone()[0] == 2 + padding_rows


@pytest.mark.parametrize('failure', ['capacity', 'deadline', 'journal_mode'])
def test_failed_timing_snapshot_preserves_sources_and_commitment_denominators(tmp_path, monkeypatch, failure):
    state = seed(tmp_path)
    store.migrate_stopped(state.journal.path, now=NOW)
    path = store.store_path(state.journal.path)
    if failure == 'journal_mode':
        with closing(sqlite3.connect(path)) as db:
            assert db.execute('PRAGMA journal_mode=WAL').fetchone()[0] == 'wal'
    else:
        monkeypatch.setattr(reports, 'MAX_REPORT_SOURCE_BYTES' if failure == 'capacity' else 'REPORT_COPY_SECONDS', 0)
    original = {p: p.read_bytes() for p in (state.journal.path, path)}
    scratch = tmp_path / 'report-copies'
    scratch.mkdir(mode=0o700)
    with state.journal.read() as db:
        result = reports.stored_runtime_timing_evidence(
            db, state.journal.path, NOW.isoformat(), NOW.isoformat(), scratch_directory=scratch)
    assert result['status'] == 'UNAVAILABLE'
    assert result['coverage']['cycles']['committed'] == 1
    assert result['coverage']['cycles']['without_matched_trace'] == 1
    assert result['storage']['qualification_ready'] is False
    assert not list(scratch.iterdir())
    assert all(p.read_bytes() == raw for p, raw in original.items())
