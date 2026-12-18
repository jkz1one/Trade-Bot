"""Row checkpoint equivalence and hostile/failed transaction boundaries."""
import shutil
import sqlite3
import subprocess
import sys

import pytest
from test_packet_history import history as history  # noqa: PLC0414
from test_detached_timings import NOW

from app.execution import incremental_restore as inc, packet_history, restore


@pytest.fixture
def migrated(history):
    packet_history.migrate_stopped(history.journal.path, now=NOW)
    inc.migrate_stopped(history.journal.path, now=NOW)
    yield history
    history.journal.flush_timings()


def records(journal):
    with journal.read(verify_restore=True) as db:
        return {t: [tuple(r) for r in db.execute(f'SELECT rowid,* FROM "{t}" ORDER BY rowid')]
                for t in inc.table_names(inc.schema(db))}


def test_exact_migration_and_full_recovery(history):
    packet_history.migrate_stopped(history.journal.path, now=NOW)
    before = records(history.journal)
    result = inc.migrate_stopped(history.journal.path, now=NOW)
    assert result['status'] == 'MIGRATED'
    assert records(history.journal) == before
    assert inc.migrate_stopped(history.journal.path, now=NOW)['status'] == 'ALREADY_MIGRATED'
    with history.journal.write() as db:
        db.execute("UPDATE execution_control SET halt_reason='bounded writer'")
    with history.journal.read(verify_restore=True) as db:
        assert db.execute('SELECT halt_reason FROM execution_control').fetchone()[0] == 'bounded writer'
    history.journal.flush_timings()
    with history.journal.write() as db:
        db.execute("UPDATE execution_control SET halt_reason='reopened'")
    records(history.journal)
    history.journal.flush_timings()


def test_hot_writes_never_scan_retained_rows(migrated, monkeypatch):
    journal = migrated.journal
    with journal.write():
        pass
    def forbidden(*args, **kwargs):
        pytest.fail('Full history scan during a continuous writer transaction')
    monkeypatch.setattr(inc, 'verify', forbidden)
    monkeypatch.setattr(restore, '_digest', forbidden)
    for i in range(12):
        with journal.write() as db:
            journal.event(db, NOW, 'CHECKPOINT_FIXTURE', {'sequence': i})


@pytest.mark.parametrize('table,statement', [
    ('main', "UPDATE execution_control SET halt_reason='outside'"),
    ('main', "UPDATE execution_packet_payloads SET encoded=encoded||'AAAA'"),
    ('main', "DELETE FROM execution_events WHERE sequence=(SELECT min(sequence) FROM execution_events)"),
    ('main', "UPDATE execution_row_checkpoint_binding SET source_state_hash=printf('%064d',0)"),
    ('main', 'CREATE INDEX unrelated_name ON execution_events(occurred_at)'),
    ('authority', "UPDATE restore_rows SET row_hash=printf('%064d',0) WHERE table_name='execution_control'"),
    ('authority', "UPDATE restore_authority SET state_hash=printf('%064d',0)"),
    ('authority', "CREATE TRIGGER changed AFTER UPDATE ON restore_authority BEGIN SELECT 1; END"),
])
@pytest.mark.parametrize('warm', [False, True])
def test_external_change_cannot_admit_write(migrated, table, statement, warm):
    journal = migrated.journal
    if warm:
        with journal.write():
            pass
    path = journal.path if table == 'main' else restore.authority_path(journal.path)
    with sqlite3.connect(path) as db:
        db.execute(statement)
    with pytest.raises(ValueError, match='RESTORED_OR_CHANGED'):
        with journal.write():
            pytest.fail('Changed pair admitted')
    with pytest.raises(ValueError, match='RESTORED_OR_CHANGED'):
        records(journal)


def test_savepoint_replace_rowid_change_and_delete_keep_exact_index(migrated):
    journal = migrated.journal
    with journal.write() as db:
        db.execute("INSERT INTO execution_commands VALUES('a','one','{}')")
        db.execute("INSERT INTO execution_commands VALUES('b','two','{}')")
        db.execute("INSERT OR REPLACE INTO execution_commands VALUES('a','replace','{}')")
        db.execute("UPDATE execution_commands SET rowid=41 WHERE command_id='b'")
        db.execute('SAVEPOINT inner')
        db.execute("DELETE FROM execution_commands WHERE command_id='a'")
        db.execute('ROLLBACK TO inner')
        db.execute('RELEASE inner')
    records(journal)
    with journal.write() as db:
        db.execute('DELETE FROM execution_commands')
    records(journal)


@pytest.mark.parametrize('sql', [
    'COMMIT', 'ROLLBACK', "ATTACH DATABASE ':memory:' AS bypass", 'PRAGMA recursive_triggers=OFF',
    'PRAGMA writable_schema=ON', 'DROP TABLE execution_events',
    "UPDATE authority.restore_rows SET row_hash='bypass'", 'CREATE TABLE execution_bypass(x)',
    'UPDATE execution_restore_binding SET generation=generation+1',
    "UPDATE execution_row_checkpoint_binding SET head_hash='bypass'",
])
def test_connection_or_schema_bypass_rolls_back(migrated, sql):
    before = records(migrated.journal)
    with pytest.raises(sqlite3.DatabaseError):
        with migrated.journal.write() as db:
            db.execute("UPDATE execution_control SET halt_reason='rolled back'")
            db.execute(sql)
    assert records(migrated.journal) == before


@pytest.mark.parametrize('api', ['executescript','close','set_authorizer','create_function','deserialize','row_factory'])
def test_connection_api_bypass_is_rejected(migrated, api):
    before = records(migrated.journal)
    with pytest.raises(ValueError, match='CONNECTION_CONTROL_FORBIDDEN'):
        with migrated.journal.write() as db:
            if api == 'executescript': db.executescript('COMMIT;')
            elif api == 'close': db.close()
            elif api == 'set_authorizer': db.set_authorizer(None)
            elif api == 'create_function': db.create_function('hidden', 0, lambda: 1)
            elif api == 'deserialize': db.deserialize(b'')
            else: db.row_factory = None
    assert records(migrated.journal) == before


def test_journal_only_rollback_and_path_replacement_block(migrated, tmp_path):
    journal = migrated.journal
    saved = tmp_path / 'old.db'
    shutil.copy2(journal.path, saved)
    with journal.write() as db:
        db.execute("UPDATE execution_control SET halt_reason='current'")
    saved.replace(journal.path)
    with pytest.raises(ValueError, match='RESTORED_OR_CHANGED'):
        with journal.write():
            pass
    with pytest.raises(ValueError, match='RESTORED_OR_CHANGED'):
        records(journal)


@pytest.mark.parametrize('after_commit', [False, True])
def test_crash_at_cross_file_commit_preserves_complete_pair(migrated, after_commit):
    migrated.journal.flush_timings()
    before = records(migrated.journal)
    program = '''import os,sys
from app.execution.incremental_restore import Writer, WriterConnection
original=WriterConnection.commit
def crash(db):
    if db.guard.active:
        if sys.argv[2]=='True': original(db)
        os._exit(86)
    return original(db)
WriterConnection.commit=crash
w=Writer(sys.argv[1])
with w.transaction() as db:
    db.execute("UPDATE execution_control SET halt_reason='crash'")
'''
    child = subprocess.run([sys.executable, '-c', program, str(migrated.journal.path), str(after_commit)],
                           capture_output=True, timeout=15)
    assert child.returncode == 86, child.stderr.decode()
    after = records(migrated.journal)
    if after_commit:
        assert after != before
        with migrated.journal.read(verify_restore=True) as db:
            assert db.execute('SELECT halt_reason FROM execution_control').fetchone()[0] == 'crash'
    else:
        assert after == before


def test_failed_authority_write_rolls_back_changes(migrated):
    journal = migrated.journal
    before = records(journal)
    # Inject at the internal update function without altering either database.
    with pytest.MonkeyPatch.context() as patch:
        original = inc.fingerprint
        def fail(value):
            if isinstance(value, list) and value and value[0] == inc.VERSION:
                raise RuntimeError('injected before commit')
            return original(value)
        patch.setattr(inc, 'fingerprint', fail)
        with pytest.raises(RuntimeError, match='injected'):
            with journal.write() as db:
                db.execute("UPDATE execution_control SET halt_reason='never committed'")
    assert records(journal) == before


def test_overflow_cannot_commit_even_if_statement_error_is_caught(migrated, monkeypatch):
    before = records(migrated.journal)
    monkeypatch.setattr(inc, 'MAX_CHANGED', 1)
    with pytest.raises(ValueError, match='TRANSACTION_BOUND'):
        with migrated.journal.write() as db:
            db.execute("UPDATE execution_control SET halt_reason='first'")
            with pytest.raises(sqlite3.OperationalError):
                migrated.journal.event(db, NOW, 'OVERFLOW', {})
    assert records(migrated.journal) == before


def test_replaced_file_during_write_cannot_be_acknowledged(migrated, tmp_path):
    journal = migrated.journal
    replacement = tmp_path / 'replacement.db'
    shutil.copy2(journal.path, replacement)
    with pytest.raises(ValueError, match='RESTORED_OR_CHANGED'):
        with journal.write() as db:
            db.execute("UPDATE execution_control SET halt_reason='not in new file'")
            replacement.replace(journal.path)


def test_shared_writer_serializes_threads_and_readers(migrated):
    from concurrent.futures import ThreadPoolExecutor
    journal = migrated.journal
    def write(i):
        with journal.write() as db:
            journal.event(db, NOW, 'THREADED_CHECKPOINT', {'i': i})
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(write, range(18)))
    with journal.read(verify_restore=True) as db:
        assert db.execute("SELECT count(*) FROM execution_events WHERE kind='THREADED_CHECKPOINT'").fetchone()[0] == 18


def test_migration_requires_stopped_lease_and_rolls_back_as_pair(history, monkeypatch):
    from app.execution.runtime import runtime_lease
    packet_history.migrate_stopped(history.journal.path, now=NOW)
    before = records(history.journal)
    with runtime_lease(history.journal.path), pytest.raises(BlockingIOError):
        inc.migrate_stopped(history.journal.path, now=NOW)
    original = inc.verify
    def failure(db):
        original(db)
        raise RuntimeError('injected migration failure')
    monkeypatch.setattr(inc, 'verify', failure)
    with pytest.raises(RuntimeError, match='injected migration failure'):
        inc.migrate_stopped(history.journal.path, now=NOW)
    monkeypatch.setattr(inc, 'verify', original)
    assert records(history.journal) == before
    with history.journal.read(verify_restore=True) as db:
        assert inc.binding(db) is None
        assert db.execute('SELECT schema FROM authority.restore_authority').fetchone()[0] == packet_history.AUTHORITY_SCHEMA


def test_older_fence_cannot_open_new_authority(migrated, monkeypatch):
    monkeypatch.setattr(inc, 'binding', lambda db: None)
    with pytest.raises(ValueError, match='AUTHORITY_SCHEMA_INVALID'):
        records(migrated.journal)
