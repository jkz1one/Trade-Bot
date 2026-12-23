"""Authenticated, disposable read model. Never accepted by execution or recovery."""

import hashlib
import json
import os
import stat
from datetime import datetime
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from app.mixed.observer import MixedObserver
from app.mixed.portfolio_accounting import PortfolioHistory, PortfolioProjection
from app.mixed.portfolio_store import control
from app.mixed.portfolio_venue import PortfolioVenueSnapshot
from app.options.engine import fingerprint
from app.options.operator_inbox import sync_directory

VERSION = 'verified-dashboard-projection-v1'
TABLE = 'dashboard_projection'
MAX_PROOF_BYTES = 2 * 1024 * 1024
PRIVATE_KEY = '.projection-key'
PUBLIC_KEY = 'projection-key.pub'


def key_bytes(path, *, uid, mode):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if (not stat.S_ISREG(info.st_mode) or stat.S_IMODE(info.st_mode) != mode
                or info.st_uid != uid or info.st_nlink != 1 or info.st_size != 32):
            raise ValueError('Publisher projection key identity changed')
        data = stream.read(33)
        if len(data) != 32:
            raise ValueError('Publisher projection key unavailable')
        return data


def signing_key(directory):
    """A publisher may create keys for a disposable view, never replace existing keys."""
    private, public = directory / PRIVATE_KEY, directory / PUBLIC_KEY
    if not os.path.lexists(private) and not os.path.lexists(public):
        import sqlite3
        from contextlib import closing

        display = directory / 'options.db'
        if display.exists():
            with closing(sqlite3.connect(display.as_uri() + '?mode=ro', uri=True)) as db:
                if db.execute('SELECT 1 FROM sqlite_schema WHERE name=?', (TABLE,)).fetchone():
                    raise ValueError('Existing verified display requires its original publisher keys')
        key = Ed25519PrivateKey.generate()
        for path, raw, mode in ((private, key.private_bytes_raw(), 0o600),
                                (public, key.public_key().public_bytes_raw(), 0o444)):
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
            with os.fdopen(fd, 'wb') as stream:
                stream.write(raw)
                stream.flush()
                os.fchmod(stream.fileno(), mode)
                os.fsync(stream.fileno())
        sync_directory(directory)
    key = Ed25519PrivateKey.from_private_bytes(key_bytes(private, uid=os.getuid(), mode=0o600))
    if key.public_key().public_bytes_raw() != key_bytes(public, uid=os.getuid(), mode=0o444):
        raise ValueError('Publisher projection key pair changed')
    return key


def content_digest(db):
    """Hash types, lengths, schema and ordered raw rows; no financial proof replay."""
    digest = hashlib.sha256()

    def feed(value):
        if value is None:
            tag, data = b'n', b''
        elif type(value) is str:
            tag, data = b's', value.encode()
        elif type(value) is int:
            tag, data = b'i', str(value).encode()
        elif type(value) is float:
            tag, data = b'f', value.hex().encode()
        elif type(value) is bytes:
            tag, data = b'b', value
        else:
            raise ValueError('Unsupported display value')
        digest.update(tag + len(data).to_bytes(8, 'big'))
        digest.update(data)

    for row in db.execute("SELECT type,name,tbl_name,sql FROM sqlite_schema "
                          "WHERE name NOT LIKE 'sqlite_%' AND tbl_name != ? ORDER BY type,name", (TABLE,)):
        for value in row:
            feed(value)
        if row[0] == 'table':
            name = '"' + row[1].replace('"', '""') + '"'
            for values in db.execute(f'SELECT rowid,* FROM {name} ORDER BY rowid'):
                feed(len(values))
                for value in values:
                    feed(value)
    return digest.hexdigest()


def record(db, binding, at, verified, key):
    _, snap, history, projected = verified
    payload = json.dumps({'version': VERSION, 'binding_sha256': fingerprint(binding),
        'verified_at': at.isoformat(), 'content_sha256': content_digest(db),
        'snapshot': snap.model_dump(mode='json'), 'history': history.model_dump(mode='json'),
        'projection': projected.model_dump(mode='json')}, sort_keys=True, separators=(',', ':'))
    raw = payload.encode()
    if len(raw) > MAX_PROOF_BYTES:
        raise ValueError('Verified display projection exceeds its bound')
    db.execute(f'CREATE TABLE {TABLE}(id INTEGER PRIMARY KEY CHECK(id=1), payload TEXT NOT NULL, signature BLOB NOT NULL)')
    db.execute(f'INSERT INTO {TABLE} VALUES(1,?,?)', (payload, key.sign(raw)))


class PublishedObserver(MixedObserver):
    """Explicit publisher-bound reader; ordinary/native observers still fully replay."""

    def __init__(self, journal, population_id, *, binding, **kwargs):
        super().__init__(journal, population_id, **kwargs)
        self.binding = binding
        if (self.native_journal or self.path != Path(binding['destination']) / 'options.db'
                or population_id != binding['population_id']):
            raise ValueError('Explicit published display binding required')

    def _portfolio_verification(self, owner, db, policy, now):
        directory = self.path.parent
        info = directory.lstat()
        mode = 0o700 if self.binding['publisher_uid'] == self.binding['reader_uid'] else 0o711
        if (not stat.S_ISDIR(info.st_mode) or stat.S_IMODE(info.st_mode) != mode
                or info.st_uid != self.binding['publisher_uid']):
            raise ValueError('Publisher directory identity changed')
        row = db.execute(f'SELECT payload,signature FROM {TABLE} WHERE id=1').fetchone()
        if row is None or not isinstance(row[0], str) or len(row[0].encode()) > MAX_PROOF_BYTES:
            raise ValueError('Verified display projection required')
        try:
            key = Ed25519PublicKey.from_public_bytes(key_bytes(directory / PUBLIC_KEY,
                uid=self.binding['publisher_uid'], mode=0o444))
            key.verify(row[1], row[0].encode())
        except (InvalidSignature, TypeError) as exc:
            raise ValueError('Verified display signature changed') from exc
        proof = json.loads(row[0])
        receipt = json.loads(db.execute('SELECT payload FROM dashboard_snapshot WHERE id=1').fetchone()[0])
        if (proof['version'] != VERSION or proof['binding_sha256'] != fingerprint(self.binding)
                or proof['verified_at'] != receipt['published_at']
                or datetime.fromisoformat(proof['verified_at']) > now
                or proof['content_sha256'] != content_digest(db)):
            raise ValueError('Verified display content or clock changed')
        snap = PortfolioVenueSnapshot.model_validate(proof['snapshot'])
        history = PortfolioHistory.model_validate(proof['history'])
        projected = PortfolioProjection.model_validate(proof['projection'])
        return control(owner, db, policy), snap, history, projected


class PublishedAccountingObserver(PublishedObserver):
    accounting_only = True
