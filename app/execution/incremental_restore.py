"""Versioned row checkpoints and a continuously verified SQLite writer.

A new writer/recovery verifies every retained row. During that connection's
lifetime, SQLite data_version plus file identity guard against outside changes;
TEMP triggers identify this writer's changed rows. The authority index and main
commit receipt advance in the same DELETE/FULL transaction. No history is dropped.
"""

import hashlib
import json
import os
import sqlite3
from contextlib import closing, contextmanager
from itertools import zip_longest
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

VERSION = 'execution-row-checkpoint-v1'
AUTHORITY_SCHEMA = 'execution-restore-authority-v4'
BINDING = 'execution_row_checkpoint_binding'
MAX_CHANGED = 8192
EXCLUDED = frozenset({'execution_restore_binding', BINDING})
ERROR = 'RESTORED_OR_CHANGED_EXECUTION_JOURNAL'


def encoded(value):
    return json.dumps(value, separators=(',', ':'), ensure_ascii=True)


def fingerprint(value):
    return hashlib.sha256(encoded(value).encode('ascii')).hexdigest()


def sql_name(value):
    return '"' + value.replace('"', '""') + '"'


def binding(db):
    if not db.execute('SELECT 1 FROM main.sqlite_master WHERE name=?', (BINDING,)).fetchone():
        return None
    rows = db.execute(f'SELECT * FROM main.{BINDING}').fetchall()
    if len(rows) != 1 or rows[0]['id'] != 1 or rows[0]['version'] != VERSION:
        raise ValueError(ERROR)
    return rows[0]


def schema(db):
    return [list(row) for row in db.execute(
        "SELECT type,name,sql FROM main.sqlite_master WHERE (name GLOB 'execution_*' OR tbl_name GLOB 'execution_*') "
        "AND type IN ('table','trigger','index','view') ORDER BY type,name")]


def table_names(definitions):
    return [name for kind, name, _ in definitions if kind == 'table' and name not in EXCLUDED]


def authority_layout(db):
    return fingerprint([list(r) for r in db.execute(
        "SELECT type,name,sql FROM authority.sqlite_master ORDER BY type,name")])


def headers(db):
    b = binding(db)
    root = db.execute('SELECT * FROM authority.restore_authority WHERE id=1').fetchone()
    checkpoint = db.execute('SELECT * FROM authority.restore_checkpoint WHERE id=1').fetchone()
    owner = db.execute('SELECT * FROM main.execution_restore_binding WHERE id=1').fetchone()
    if (b is None or root is None or checkpoint is None or owner is None
            or root['schema'] != AUTHORITY_SCHEMA
            or not root['authority_id'] == owner['authority_id'] == b['authority_id']
            or root['generation'] != owner['generation'] or root['state_hash'] != b['head_hash']
            or any(b[k] != checkpoint[k] for k in ('version', 'source_schema', 'source_state_hash', 'migrated_at', 'authority_schema_hash'))
            or authority_layout(db) != b['authority_schema_hash']
            or db.execute('SELECT count(*) FROM authority.restore_authority').fetchone()[0] != 1
            or db.execute('SELECT count(*) FROM authority.restore_checkpoint').fetchone()[0] != 1):
        raise ValueError(ERROR)
    for field in ('head_hash', 'source_state_hash'):
        value = b[field]
        if not isinstance(value, str) or len(value) != 64 or any(c not in '0123456789abcdef' for c in value):
            raise ValueError(ERROR)
    if type(owner['generation']) is not int or owner['generation'] < 0:
        raise ValueError(ERROR)
    return owner, root, checkpoint


def verify(db):
    """Full streaming comparison for every new writer, report, backup or recovery."""
    tables = {r[0] for r in db.execute("SELECT name FROM authority.sqlite_master WHERE type='table'")}
    if tables != {'restore_authority', 'restore_checkpoint', 'restore_rows'}:
        raise ValueError('RESTORE_AUTHORITY_SCHEMA_INVALID')
    owner, _, checkpoint = headers(db)
    definitions = schema(db)
    if encoded(definitions) != checkpoint['schema_json']:
        raise ValueError(ERROR)
    count = 0
    for table in table_names(definitions):
        actual = db.execute(f'SELECT rowid,* FROM main.{sql_name(table)} ORDER BY rowid')
        expected = db.execute('SELECT row_id,row_hash FROM authority.restore_rows WHERE table_name=? ORDER BY row_id', (table,))
        for a, e in zip_longest(actual, expected):
            if a is None or e is None or a[0] != e[0] or fingerprint(list(a)) != e[1]:
                raise ValueError(ERROR)
            count += 1
    if count != db.execute('SELECT count(*) FROM authority.restore_rows').fetchone()[0]:
        raise ValueError(ERROR)
    return owner


def _migrate(db, now):
    from app.execution import packet_history, restore, telemetry_store

    owner = restore._check(db)
    telemetry_store._stopped(db)
    if binding(db) is not None:
        raise ValueError('ROW_CHECKPOINT_ALREADY_BOUND')
    if packet_history.binding(db) is None:
        raise ValueError('ROW_CHECKPOINT_REQUIRES_PACKET_MIGRATION')
    prior = db.execute('SELECT schema,state_hash FROM authority.restore_authority WHERE id=1').fetchone()
    if prior['schema'] != packet_history.AUTHORITY_SCHEMA:
        raise ValueError('ROW_CHECKPOINT_SOURCE_VERSION_UNSUPPORTED')
    if db.execute("SELECT 1 FROM authority.sqlite_master WHERE type IN ('trigger','view')").fetchone():
        raise ValueError('ROW_CHECKPOINT_AUTHORITY_PROGRAM_UNSUPPORTED')
    db.execute(f'CREATE TABLE main.{BINDING}(id INTEGER PRIMARY KEY CHECK(id=1),version TEXT NOT NULL,'
               'authority_id TEXT NOT NULL,source_schema TEXT NOT NULL,source_state_hash TEXT NOT NULL,'
               'migrated_at TEXT NOT NULL,authority_schema_hash TEXT NOT NULL,head_hash TEXT NOT NULL)')
    definitions = schema(db)
    # The fixed catalog must have ordinary rowid tables and no shadowed rowid.
    for table in table_names(definitions):
        columns = db.execute(f'PRAGMA main.table_xinfo({sql_name(table)})').fetchall()
        if any(r[1].lower() in {'rowid', '_rowid_', 'oid'} or r[6] for r in columns):
            raise ValueError('ROW_CHECKPOINT_TABLE_UNSUPPORTED')
        db.execute(f'SELECT rowid FROM main.{sql_name(table)} LIMIT 0')
    db.execute('CREATE TABLE authority.restore_checkpoint(id INTEGER PRIMARY KEY CHECK(id=1),'
               'version TEXT NOT NULL,source_schema TEXT NOT NULL,source_state_hash TEXT NOT NULL,'
               'migrated_at TEXT NOT NULL,authority_schema_hash TEXT NOT NULL,schema_json TEXT NOT NULL)')
    db.execute('CREATE TABLE authority.restore_rows(table_name TEXT NOT NULL,row_id INTEGER NOT NULL,'
               'row_hash TEXT NOT NULL,PRIMARY KEY(table_name,row_id)) WITHOUT ROWID')
    layout = authority_layout(db)
    head = fingerprint([VERSION, owner['authority_id'], prior['state_hash'], definitions, layout])
    db.execute(f'INSERT INTO main.{BINDING} VALUES(1,?,?,?,?,?,?,?)',
               (VERSION, owner['authority_id'], prior['schema'], prior['state_hash'], now.isoformat(), layout, head))
    db.execute('INSERT INTO authority.restore_checkpoint VALUES(1,?,?,?,?,?,?)',
               (VERSION, prior['schema'], prior['state_hash'], now.isoformat(), layout, encoded(definitions)))
    count = 0
    for table in table_names(definitions):
        for row in db.execute(f'SELECT rowid,* FROM main.{sql_name(table)} ORDER BY rowid'):
            db.execute('INSERT INTO authority.restore_rows VALUES(?,?,?)', (table, row[0], fingerprint(list(row))))
            count += 1
    db.execute('UPDATE main.execution_restore_binding SET generation=generation+1 WHERE id=1')
    db.execute('UPDATE authority.restore_authority SET schema=?,generation=generation+1,state_hash=? WHERE id=1',
               (AUTHORITY_SCHEMA, head))
    verify(db)
    return {'status': 'MIGRATED', 'version': VERSION, 'rows': count, 'live_enabled': False}


def migrate_stopped(journal_path, *, now):
    import fcntl
    from app.execution import restore, telemetry_store

    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError('Execution clock must be timezone-aware')
    path = telemetry_store.private_file(journal_path)
    authority = telemetry_store.private_file(restore.authority_path(path))
    lock = telemetry_store.private_file(Path(str(path) + '.runtime.lock'))
    fd = os.open(lock, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with closing(sqlite3.connect('file:' + quote(str(path)) + '?mode=rw', uri=True,
                                     isolation_level=None, timeout=1)) as db:
            db.row_factory = sqlite3.Row
            try:
                if not restore.begin_fenced_write(db, authority):
                    raise ValueError('ROW_CHECKPOINT_REQUIRES_RESTORE_FENCE')
                telemetry_store._stopped(db)
                if binding(db) is not None:
                    verify(db)
                    db.rollback()
                    return {'status': 'ALREADY_MIGRATED', 'version': VERSION, 'live_enabled': False}
                result = _migrate(db, now)
                db.commit()
                return result
            except BaseException:
                db.rollback()
                raise
    finally:
        os.close(fd)


class WriterConnection(sqlite3.Connection):
    """The journal context owns transaction and connection-control APIs."""
    guard = None

    def protected(self):
        if self.guard is not None and not self.guard.internal:
            raise ValueError('ROW_CHECKPOINT_CONNECTION_CONTROL_FORBIDDEN')

    def __setattr__(self, name, value):
        if name in {'isolation_level', 'autocommit', 'row_factory', 'text_factory'}:
            self.protected()
        super().__setattr__(name, value)

    def close(self):
        self.protected()
        return super().close()

    def executescript(self, *a, **k):
        self.protected()
        return super().executescript(*a, **k)

    def blobopen(self, *a, **k):
        self.protected()
        return super().blobopen(*a, **k)

    def deserialize(self, *a, **k):
        self.protected()
        return super().deserialize(*a, **k)

    def set_authorizer(self, *a, **k):
        self.protected()
        return super().set_authorizer(*a, **k)

    def create_function(self, *a, **k):
        self.protected()
        return super().create_function(*a, **k)

    def create_aggregate(self, *a, **k):
        self.protected()
        return super().create_aggregate(*a, **k)

    def create_window_function(self, *a, **k):
        self.protected()
        return super().create_window_function(*a, **k)

    def enable_load_extension(self, *a, **k):
        self.protected()
        return super().enable_load_extension(*a, **k)

    def load_extension(self, *a, **k):
        self.protected()
        return super().load_extension(*a, **k)

    def setconfig(self, *a, **k):
        self.protected()
        return super().setconfig(*a, **k)


class Writer:
    """One continuously verified connection, serialized by ExecutionJournal."""
    def __init__(self, path):
        from app.execution import restore

        self.paths = (Path(path), restore.authority_path(path))
        self.pid = os.getpid()
        self.internal, self.active, self.changed = True, False, set()
        self.poisoned = False
        original_files = self.file_stamps()
        self.db = sqlite3.connect('file:' + quote(str(path)) + '?mode=rw', uri=True, timeout=10,
                                 isolation_level=None, check_same_thread=False, cached_statements=0,
                                 factory=WriterConnection)
        self.db.guard = self
        self.db.row_factory = sqlite3.Row
        try:
            restore._attach(self.db, self.paths[1], writable=True)
            self.db.execute('PRAGMA foreign_keys=ON')
            self.db.execute('PRAGMA recursive_triggers=ON')
            for name in ('main', 'authority'):
                if self.db.execute(f'PRAGMA {name}.journal_mode').fetchone()[0] != 'delete':
                    raise ValueError('RESTORE_FENCE_REQUIRES_DELETE_JOURNAL')
                self.db.execute(f'PRAGMA {name}.synchronous=FULL')
            self.db.execute('BEGIN IMMEDIATE')
            verify(self.db)
            self.definitions = schema(self.db)
            self.tables = set(table_names(self.definitions))
            self.schema_objects = {(kind, name) for kind, name, _ in self.definitions}
            self.versions = self.data_versions()
            function = 'checkpoint_changed_' + uuid4().hex
            self.db.create_function(function, 3, self.mark)
            for table in self.tables:
                for operation, args in (('INSERT', 'NULL,NEW.rowid'), ('UPDATE', 'OLD.rowid,NEW.rowid'), ('DELETE', 'OLD.rowid,NULL')):
                    literal = "'" + table.replace("'", "''") + "'"
                    self.db.execute(f'CREATE TEMP TRIGGER {sql_name(function + table + operation)} AFTER {operation} '
                                    f'ON main.{sql_name(table)} BEGIN SELECT {sql_name(function)}({literal},{args}); END')
            self.db.commit()
            self.stamps = self.file_stamps()
            if tuple(s[:2] for s in self.stamps) != tuple(s[:2] for s in original_files):
                raise ValueError(ERROR)
            if self.data_versions() != self.versions:
                raise ValueError(ERROR)
            self.db.set_authorizer(self.authorize)
            self.internal = False
        except BaseException:
            self.close()
            raise

    def file_stamps(self):
        from app.execution.telemetry_store import private_file
        result = []
        for path in self.paths:
            private_file(path)
            s = path.lstat()
            result.append((s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_nlink))
        return tuple(result)

    def data_versions(self):
        return tuple(self.db.execute(f'PRAGMA {name}.data_version').fetchone()[0] for name in ('main', 'authority'))

    def mark(self, table, old, new):
        if self.poisoned:
            raise ValueError('ROW_CHECKPOINT_TRANSACTION_BOUND')
        if table not in self.tables:
            raise ValueError('ROW_CHECKPOINT_UNKNOWN_TABLE')
        for identity in (old, new):
            if identity is not None:
                if type(identity) is not int:
                    raise ValueError('ROW_CHECKPOINT_ROWID_REQUIRED')
                self.changed.add((table, identity))
        if len(self.changed) > MAX_CHANGED:
            self.poisoned = True
            raise ValueError('ROW_CHECKPOINT_TRANSACTION_BOUND')

    def authorize(self, action, first, second, database, source):
        if self.internal:
            return sqlite3.SQLITE_OK
        if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_RECURSIVE):
            return sqlite3.SQLITE_OK
        if not self.active:
            return sqlite3.SQLITE_DENY
        if action == sqlite3.SQLITE_FUNCTION:
            return sqlite3.SQLITE_DENY if second == 'load_extension' else sqlite3.SQLITE_OK
        if action in (sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE):
            # SQLite prepares INSERT sqlite_master even for a no-op IF NOT EXISTS.
            # Direct writable_schema/DDL/connection controls remain forbidden.
            return sqlite3.SQLITE_OK if database == 'main' and first in self.tables | {'sqlite_master'} else sqlite3.SQLITE_DENY
        if action == sqlite3.SQLITE_CREATE_TABLE and ('table', first) in self.schema_objects:
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_CREATE_INDEX and ('index', first) in self.schema_objects:
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_SAVEPOINT:
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_PRAGMA and second is None:
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_PRAGMA and first in {'table_info', 'table_xinfo', 'index_list', 'index_info', 'index_xinfo', 'foreign_key_list'}:
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY

    @contextmanager
    def transaction(self):
        if self.db is None or self.active or os.getpid() != self.pid:
            raise ValueError('ROW_CHECKPOINT_WRITER_UNAVAILABLE')
        try:
            self.internal = True
            self.db.execute('BEGIN IMMEDIATE')
            if self.data_versions() != self.versions or self.file_stamps() != self.stamps:
                raise ValueError(ERROR)
            headers(self.db)
            self.changed.clear()
            self.poisoned = False
            self.active, self.internal = True, False
            yield self.db
            self.internal = True
            if not self.db.in_transaction:
                raise ValueError('ROW_CHECKPOINT_TRANSACTION_ENDED')
            if self.poisoned:
                raise ValueError('ROW_CHECKPOINT_TRANSACTION_BOUND')
            if schema(self.db) != self.definitions or self.data_versions() != self.versions:
                raise ValueError(ERROR)
            _, root, _ = headers(self.db)
            changes = []
            for table, identity in sorted(self.changed):
                row = self.db.execute(f'SELECT rowid,* FROM main.{sql_name(table)} WHERE rowid=?', (identity,)).fetchone()
                value = fingerprint(list(row)) if row is not None else None
                if value is None:
                    self.db.execute('DELETE FROM authority.restore_rows WHERE table_name=? AND row_id=?', (table, identity))
                else:
                    self.db.execute('INSERT INTO authority.restore_rows VALUES(?,?,?) ON CONFLICT(table_name,row_id) DO UPDATE SET row_hash=excluded.row_hash',
                                    (table, identity, value))
                changes.append((table, identity, value))
            generation = root['generation'] + 1
            head = fingerprint([VERSION, root['state_hash'], generation, changes])
            self.db.execute('UPDATE main.execution_restore_binding SET generation=? WHERE id=1', (generation,))
            self.db.execute(f'UPDATE main.{BINDING} SET head_hash=? WHERE id=1', (head,))
            self.db.execute('UPDATE authority.restore_authority SET generation=?,state_hash=? WHERE id=1', (generation, head))
            original_files = tuple(s[:2] for s in self.stamps)
            if tuple(s[:2] for s in self.file_stamps()) != original_files:
                raise ValueError(ERROR)
            self.db.commit()
            current_files = self.file_stamps()
            if tuple(s[:2] for s in current_files) != original_files:
                raise ValueError(ERROR)
            self.stamps = current_files
            if self.data_versions() != self.versions:
                raise ValueError(ERROR)
        except BaseException:
            self.internal = True
            if self.db is not None:
                self.db.rollback()
            # Failed/uncertain transactions never leave a reusable trusted session.
            self.close()
            raise
        finally:
            self.active, self.internal = False, False
            self.changed.clear()

    def close(self):
        self.internal = True
        if self.db is not None:
            self.db.close()
            self.db = None
