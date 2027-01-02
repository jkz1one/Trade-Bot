"""Display materialization must not spend the native read-lock allowance."""

import sqlite3
from contextlib import closing
from types import SimpleNamespace

import pytest
from test_connected_runtime import digest
from test_dashboard_snapshot import local_capture_for_fault_injection, owner, publisher, view

from app.mixed import dashboard_snapshot as snapshot


def test_private_copy_work_releases_native_owner_before_building_tables(tmp_path, monkeypatch):
    source, settings = owner(tmp_path, positions=True)
    before = digest(source)
    connect = sqlite3.connect
    elapsed, blocked, built = [0.0], [], []
    real = snapshot.time.monotonic

    class SlowDestination(sqlite3.Connection):
        def building(self, sql):
            if not sql.startswith(('CREATE TABLE execution_', 'INSERT INTO main.execution_')):
                return
            with closing(connect(source / 'options.db', timeout=0)) as writer:
                try:
                    writer.execute('BEGIN EXCLUSIVE')
                except sqlite3.OperationalError as exc:
                    assert exc.sqlite_errorcode == sqlite3.SQLITE_BUSY
                    blocked.append(sql.split('(')[0])
                finally:
                    writer.rollback()
            # Deterministic destination latency: it belongs to the five-second
            # publication budget, never the half-second native reader budget.
            elapsed[0] += .01
            built.append(sql.split('(')[0])

        def execute(self, sql, *args, **kwargs):
            self.building(sql)
            return super().execute(sql, *args, **kwargs)

        def executemany(self, sql, *args, **kwargs):
            self.building(sql)
            return super().executemany(sql, *args, **kwargs)

    def monitored(database, *args, **kwargs):
        if str(database).endswith('?mode=rw'):
            kwargs['factory'] = SlowDestination
        return connect(database, *args, **kwargs)

    destination = tmp_path / 'dashboard'
    with closing(publisher(source, destination)) as p, monkeypatch.context() as patch:
        patch.setattr(sqlite3, 'connect', monitored)
        patch.setattr(snapshot, 'time', SimpleNamespace(
            monotonic=lambda: real() + elapsed[0], sleep=lambda _: None))
        assert p.publish()['status'] == 'PUBLISHED'
    assert elapsed[0] > .5 and built and not blocked
    assert digest(source) == before
    assert view(destination / 'options.db', settings) == view(source / 'options.db', settings)


@pytest.mark.parametrize('failure', ['memory', 'build_deadline'])
def test_capture_failure_preserves_previous_display_and_releases_owner(tmp_path, monkeypatch, failure):
    from app.mixed.dashboard_worker import DashboardWorker
    source, _ = owner(tmp_path, positions=True)
    destination = tmp_path / 'dashboard'
    with closing(publisher(source, destination)) as p:
        p.publish()
        previous, before = (destination / 'options.db').read_bytes(), digest(source)
        building, real, elapsed = snapshot._materialize_selected_tables, snapshot.time.monotonic, [0.0]
        builds = []

        def expired(db, tables, **kwargs):
            with closing(sqlite3.connect(source / 'options.db', timeout=0)) as writer:
                writer.execute('BEGIN EXCLUSIVE')
                writer.rollback()
            builds.append(True)
            elapsed[0] += snapshot.BACKUP_SECONDS + 1
            return building(db, tables, **kwargs)

        with monkeypatch.context() as patch:
            patch.setattr(DashboardWorker, 'capture', local_capture_for_fault_injection)
            if failure == 'memory':
                patch.setattr(snapshot, 'MAX_CAPTURE_BYTES', 1)
                expected, reason = ValueError, 'memory bound'
            else:
                patch.setattr(snapshot, 'time', SimpleNamespace(
                    monotonic=lambda: real() + elapsed[0], sleep=lambda _: pytest.fail('Build retried source')))
                patch.setattr(snapshot, '_materialize_selected_tables', expired)
                expected, reason = TimeoutError, 'projection exceeded its bound'
            with pytest.raises(expected, match=reason):
                p.publish()
        with closing(sqlite3.connect(source / 'options.db', timeout=0)) as writer:
            writer.execute('BEGIN EXCLUSIVE')
            writer.rollback()
        assert builds == ([] if failure == 'memory' else [True])
        assert (destination / 'options.db').read_bytes() == previous
        assert (destination / '.pending.db').exists()
        assert digest(source) == before


def test_commit_during_private_build_cannot_mix_capture_generations(tmp_path, monkeypatch):
    source, _ = owner(tmp_path)
    with closing(publisher(source, tmp_path / 'dashboard')) as p:
        binding = p.binding
    build = snapshot._materialize_selected_tables

    def commit(db, tables, **kwargs):
        # Commit a paired synthetic marker after capture. Neither half may leak
        # into the old view; both must appear in the next capture.
        with closing(sqlite3.connect(source / 'options.db', timeout=0)) as writer:
            writer.execute('BEGIN EXCLUSIVE')
            writer.execute('UPDATE execution_option_runtime SET feed_sequence=feed_sequence+1')
            writer.execute("INSERT INTO execution_events(occurred_at,kind,payload) VALUES('2026-01-01','CAPTURE_MARKER','{}')")
            writer.commit()
        return build(db, tables, **kwargs)

    with closing(sqlite3.connect((tmp_path / 'old.db').as_uri(), uri=True)) as old:
        with monkeypatch.context() as patch:
            patch.setattr(snapshot, '_materialize_selected_tables', commit)
            first = snapshot.project_source(source / 'options.db', old, binding,
                                            deadline=snapshot.time.monotonic() + 5)
        assert not old.execute("SELECT 1 FROM execution_events WHERE kind='CAPTURE_MARKER'").fetchall()
        with closing(sqlite3.connect((tmp_path / 'new.db').as_uri(), uri=True)) as new:
            second = snapshot.project_source(source / 'options.db', new, binding,
                                             deadline=snapshot.time.monotonic() + 5)
            assert new.execute("SELECT COUNT(*) FROM execution_events WHERE kind='CAPTURE_MARKER'").fetchone() == (1,)
        assert second == {**first, 'feed_sequence': first['feed_sequence'] + 1,
                          'owner_revision': first['owner_revision'] + 1}
