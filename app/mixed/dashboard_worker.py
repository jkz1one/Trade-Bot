"""One bounded read-only capture/private verifier process. No native owner."""

import json
import math
import os
import select
import signal
import sqlite3
import subprocess
import sys
import time
import traceback
from contextlib import closing
from datetime import datetime
from decimal import Context, localcontext
from pathlib import Path

from app.mixed.dashboard_projection import PRIVATE_KEY, key_bytes, record
from app.mixed.observer import PortfolioAccountingObserver
from app.options.observer import journal_identity

MAX_MESSAGE_BYTES = 8192
# Import/schema initialization is a separately measured startup step, before a
# publisher captures native rows. It never extends a publication or entry deadline.
STARTUP_SECONDS = 10


class DashboardWorker:
    def __init__(self, directory, binding):
        self.directory, self.binding = directory, binding
        self.process = None
        self.failed = False
        self.failure = None
        self.startup_seconds = None

    def start(self):
        if self.failed or self.process is not None:
            raise ValueError('Display worker requires a new explicit publisher')
        started = time.monotonic()
        try:
            env = {key: os.environ[key] for key in ('PATH', 'LANG', 'LC_ALL') if key in os.environ}
            env.update(OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1')
            self.process = subprocess.Popen([sys.executable, '-I', '-m', __name__],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                bufsize=0, start_new_session=True, env=env)
            os.set_blocking(self.process.stdin.fileno(), False)
            os.set_blocking(self.process.stdout.fileno(), False)
            ready = self.exchange(b'', started + STARTUP_SECONDS)
            if ready != {'status': 'READY', 'pid': self.process.pid}:
                raise ValueError('Display worker readiness unavailable')
            self.startup_seconds = time.monotonic() - started
        except BaseException as exc:
            self.fail(exc, 'WORKER_STARTUP')
            raise

    def exchange(self, request, deadline):
        response, sent = bytearray(), 0
        while b'\n' not in response:
            left = deadline - time.monotonic()
            if left <= 0:
                raise TimeoutError('Dashboard verification worker exceeded its deadline')
            readers, writers, _ = select.select([self.process.stdout],
                [self.process.stdin] if sent < len(request) else [], [], left)
            if writers:
                sent += os.write(self.process.stdin.fileno(), request[sent:])
            if readers:
                chunk = os.read(self.process.stdout.fileno(), MAX_MESSAGE_BYTES + 1)
                if not chunk:
                    raise ValueError('Dashboard verification worker exited')
                response.extend(chunk)
                if len(response) > MAX_MESSAGE_BYTES:
                    raise ValueError('Dashboard verification response exceeds its bound')
        if sent != len(request):
            raise ValueError('Unexpected display worker response')
        value = json.loads(response)
        if not isinstance(value, dict):
            raise ValueError('Display worker response object required')
        return value

    def fail(self, exc, stage):
        if self.failure is None:
            self.failure = {'status': 'FAILED', 'error_class': type(exc).__name__,
                            'stage': stage, 'frames': []}
        self.failed = True
        self.close()

    def close(self):
        process, self.process = self.process, None
        if process is None:
            return
        try:
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                process.wait(timeout=.5)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait(timeout=1)
        finally:
            process.stdin.close()
            process.stdout.close()

    def verify(self, path, at, deadline):
        if self.failed or self.process is None:
            raise ValueError('Failed display worker requires explicit publisher recovery')
        try:
            request = json.dumps({'operation': 'VERIFY', 'directory': str(self.directory), 'path': str(path),
                'binding': self.binding, 'at': at.isoformat(), 'deadline': deadline}).encode() + b'\n'
            if len(request) > MAX_MESSAGE_BYTES:
                raise ValueError('Bounded display worker request required')
            value = self.exchange(request, deadline)
            if value.get('status') != 'VERIFIED':
                self.failure = value
                raise ValueError('Native snapshot accounting unavailable: ' + str(value.get('error_class')))
            if (set(value) != {'status', 'pid', 'seconds', 'held_plays', 'fills'}
                    or type(value['pid']) is not int or value['pid'] != self.process.pid
                    or type(value['seconds']) not in (int, float)
                    or not math.isfinite(value['seconds']) or value['seconds'] < 0
                    or type(value['held_plays']) is not int or not 0 <= value['held_plays'] <= 2
                    or type(value['fills']) is not int or value['fills'] < 0):
                raise ValueError('Display worker verification receipt changed')
            return value
        except BaseException as exc:
            self.fail(exc, 'WORKER_TRANSPORT')
            raise

    def capture(self, path, deadline):
        if self.failed or self.process is None:
            raise ValueError('Failed display worker requires explicit publisher recovery')
        try:
            from app.mixed.dashboard_snapshot import MAX_CAPTURE_BYTES, MAX_CAPTURE_ATTEMPTS

            request = json.dumps({'operation': 'CAPTURE', 'directory': str(self.directory),
                'path': str(path), 'binding': self.binding, 'deadline': deadline}).encode() + b'\n'
            if len(request) > MAX_MESSAGE_BYTES:
                raise ValueError('Bounded display worker request required')
            value = self.exchange(request, deadline)
            if value.get('status') != 'CAPTURED':
                self.failure = value
                if value.get('error_class') == 'TimeoutError':
                    raise TimeoutError('Snapshot projection exceeded its read-lock bound')
                raise ValueError('Native snapshot capture unavailable: ' + str(value.get('error_class')))
            metrics, checkpoint = value.get('source_capture'), value.get('checkpoint')
            if (set(value) != {'status', 'pid', 'source_capture', 'checkpoint'}
                    or type(value['pid']) is not int or value['pid'] != self.process.pid
                    or not isinstance(checkpoint, dict)
                    or set(checkpoint) != {'owner_revision', 'runtime_generation', 'feed_sequence'}
                    or any(type(v) is not int or v < 0 for v in checkpoint.values())
                    or not isinstance(metrics, dict) or metrics.get('phase') != 'COMPLETE'
                    or type(metrics.get('attempts')) is not int
                    or not 1 <= metrics['attempts'] <= MAX_CAPTURE_ATTEMPTS
                    or type(metrics.get('retries')) is not int
                    or metrics['retries'] != metrics['attempts'] - 1
                    or type(metrics.get('selected_bytes')) is not int
                    or not 0 < metrics['selected_bytes'] <= MAX_CAPTURE_BYTES
                    or type(metrics.get('selected_rows')) is not int or metrics['selected_rows'] <= 0
                    or any(type(metrics.get(k)) not in (int, float)
                           or not math.isfinite(metrics[k]) or metrics[k] < 0
                           for k in ('read_seconds', 'materialize_seconds'))):
                raise ValueError('Display worker capture receipt changed')
            return value
        except BaseException as exc:
            self.fail(exc, 'WORKER_CAPTURE_TRANSPORT')
            raise


class VerificationObserver(PortfolioAccountingObserver):
    def _portfolio_verification(self, owner, db, policy, now):
        value = super()._portfolio_verification(owner, db, policy, now)
        self.verified = value
        return value


def capture(request, metrics):
    from app.mixed.dashboard_snapshot import bound_directory, capture_source

    directory, path = Path(request['directory']), Path(request['path'])
    binding = request['binding']
    if (not directory.is_absolute() or directory.resolve() != directory
            or path.resolve() != path or path.parent.parent != directory
            or not path.parent.name.startswith('.source-') or path.name != 'source.db'
            or str(directory) != binding['destination']):
        raise ValueError('Private source capture destination required')
    bound_directory(directory, binding)
    source = Path(binding['source_journal'])
    identity = journal_identity(source, native_journal=True)
    # capture_source attaches this exact native journal using mode=ro. It never
    # opens an execution owner or writes to the source connection.
    checkpoint = capture_source(source, path, binding, deadline=request['deadline'], metrics=metrics)
    if journal_identity(source, native_journal=True) != identity:
        raise ValueError('Source journal identity changed during capture')
    return {'status': 'CAPTURED', 'pid': os.getpid(), 'checkpoint': checkpoint,
            'source_capture': metrics}


def verify(request):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    from app.mixed.dashboard_snapshot import bound_directory, checkpoint

    directory, path = Path(request['directory']), Path(request['path'])
    binding, deadline = request['binding'], request['deadline']
    if (not directory.is_absolute() or directory.resolve() != directory
            or path.resolve() != path or not path.is_relative_to(directory)
            or path.name not in ('.pending.db', 'candidate.db')
            or path == Path(binding['source_journal'])
            or str(directory) != binding['destination']):
        raise ValueError('Private pending display required')
    bound_directory(directory, binding)
    identity = journal_identity(path)
    at = datetime.fromisoformat(request['at'])
    key = Ed25519PrivateKey.from_private_bytes(key_bytes(directory / PRIVATE_KEY, uid=os.getuid(), mode=0o600))
    observer = VerificationObserver(path, binding['population_id'], clock=lambda: at)
    started = time.monotonic()
    with closing(sqlite3.connect(path.as_uri() + '?mode=rw', uri=True, timeout=0)) as db, localcontext(Context(prec=192)):
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA trusted_schema=OFF')
        db.set_progress_handler(lambda: int(time.monotonic() >= deadline), 1000)
        db.execute('BEGIN')
        receipt = json.loads(db.execute('SELECT payload FROM dashboard_snapshot WHERE id=1').fetchone()[0])
        if receipt['checkpoint'] != checkpoint(db, binding) or receipt['published_at'] != at.isoformat():
            raise ValueError('Private display receipt changed')
        view = observer._snapshot(db, at, 100, None, 'ALL')
        if view.get('status') != 'OK' or view.get('accounting') != 'VERIFIED':
            raise ValueError('Private display accounting unavailable')
        record(db, binding, at, observer.verified, key)
        if time.monotonic() >= deadline or journal_identity(path) != identity:
            raise TimeoutError('Private display verification deadline or identity changed')
        db.commit()
    return {'status': 'VERIFIED', 'pid': os.getpid(), 'seconds': time.monotonic() - started,
            'held_plays': len(view['positions']), 'fills': view['fill_count']}


def main():
    # Load the same pure accounting/schema dependencies used by each job before
    # READY. No native account, credentials or network are opened at startup.
    from app.mixed.dashboard_snapshot import checkpoint  # noqa: F401
    from app.mixed.portfolio_observer import verified_portfolio  # noqa: F401

    print(json.dumps({'status': 'READY', 'pid': os.getpid()}), flush=True)
    while raw := sys.stdin.buffer.readline(MAX_MESSAGE_BYTES + 1):
        metrics, stage = {}, 'WORKER_REQUEST'
        try:
            if len(raw) > MAX_MESSAGE_BYTES or not raw.endswith(b'\n'):
                raise ValueError('Bounded display worker request required')
            request = json.loads(raw)
            if request.get('operation') == 'CAPTURE':
                stage = 'CAPTURE_SOURCE'
                value = capture(request, metrics)
            elif request.get('operation') == 'VERIFY':
                stage = 'VERIFY_ACCOUNTING'
                value = verify(request)
            else:
                raise ValueError('Known display worker operation required')
        except Exception as exc:  # noqa: BLE001 -- bounded worker failure receipt, never success
            value = {'status': 'FAILED', 'error_class': type(exc).__name__,
                     'stage': stage, 'source_capture': metrics,
                     'frames': [{'file': f.filename.split('/site-packages/')[-1], 'line': f.lineno}
                                for f in traceback.extract_tb(exc.__traceback__)[-8:]]}
            print(json.dumps(value), flush=True)
            return 1
        print(json.dumps(value), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
