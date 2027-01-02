"""Disposable installed reader process matching the deployed process boundary."""

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

from app.mixed.dashboard_worker import DashboardWorker, STARTUP_SECONDS


class PublishedReadProcess(DashboardWorker):
    """Reuse the tested bounded pipe transport/cleanup; never open a native owner."""

    def __init__(self, directory):
        super().__init__(Path(directory), None)
        started = time.monotonic()
        try:
            self.process = subprocess.Popen(
                [sys.executable, '-I', '-W', 'error', str(Path(__file__).resolve()), str(directory)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                start_new_session=True, bufsize=0,
                env={**{k: os.environ[k] for k in ('PATH', 'LANG', 'LC_ALL') if k in os.environ},
                     'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1'})
            os.set_blocking(self.process.stdin.fileno(), False)
            os.set_blocking(self.process.stdout.fileno(), False)
            ready = self.exchange(b'', started + STARTUP_SECONDS)
            if ready != {'status': 'READY', 'pid': self.process.pid}:
                raise ValueError('INTEGRATED_READER_STARTUP_FAILED')
            self.startup_seconds = time.monotonic() - started
        except BaseException:
            self.close()
            raise

    def read(self, at):
        if self.process is None:
            raise ValueError('INTEGRATED_READER_CLOSED')
        started = time.monotonic()
        result = self.exchange(json.dumps({'at': at.isoformat()}).encode() + b'\n', started + 2)
        if result.get('pid') != self.process.pid or result.get('status') != 'OK':
            raise ValueError('INTEGRATED_PROCESS_READ_FAILED')
        return result | {'transport_seconds': time.monotonic() - started}


def serve(directory):
    from app.mixed.dashboard_projection import PublishedObserver
    from app.mixed.dashboard_reader import read_publication

    print(json.dumps({'status': 'READY', 'pid': os.getpid()}), flush=True)
    while raw := sys.stdin.buffer.readline(512):
        if not raw.endswith(b'\n'):
            raise ValueError('BOUNDED_READER_REQUEST_REQUIRED')
        started = time.monotonic()
        at = datetime.fromisoformat(json.loads(raw)['at'])
        clock = lambda: at + timedelta(seconds=time.monotonic() - started)
        binding = json.loads((directory / 'binding.json').read_text())
        observer = PublishedObserver(directory / 'options.db', binding['population_id'],
                                     binding=binding, clock=clock)
        _, report = read_publication(directory, binding, clock, lambda: observer.report(limit=100))
        result = {k: report.get(k) for k in ('status', 'accounting', 'fill_count', 'reason')}
        result.update(pid=os.getpid(), started_monotonic=started,
                      finished_monotonic=time.monotonic())
        print(json.dumps(result), flush=True)


if __name__ == '__main__':
    serve(Path(sys.argv[1]))
