"""Inspect the stopped R2 synthetic failure. No qualification, recovery or trading."""

import fcntl
import hashlib
import importlib.util
import json
import os
import signal
import stat
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

DISPLAY = Path('/evidence/run/dashboard')
FILES = {'binding.json': (0o600, 4096), 'projection-key.pub': (0o444, 32),
         'options.db': (0o600, 64 * 1024**2)}
CAUSES = {
    'Database identity/deadline changed': 'IDENTITY_OR_DEADLINE',
    'Observer response capacity exceeded': 'RESPONSE_LIMIT',
    'Verified display signature changed': 'SIGNATURE',
    'Verified display content or clock changed': 'CONTENT_OR_CLOCK',
    'Mixed observer history capacity exceeded': 'HISTORY_LIMIT',
    'Future stream event': 'FUTURE_EVENT',
}


def numbers(record, *keys):
    return {k: record[k] for k in keys if type((record or {}).get(k)) in (int, float)}


def probe(directory):
    """Use the installed read path. Preserve its error handling and time/size limits."""
    from app.execution.failure import failure_details
    from app.mixed.dashboard_projection import PublishedAccountingObserver, PublishedObserver
    from app.mixed.dashboard_reader import parse_binding, read_publication
    from app.mixed.dashboard_snapshot import published
    from app.options.observer import MAX_REPORT_BYTES, READ_SECONDS, OptionObserver

    binding = parse_binding((directory / 'binding.json').read_text())
    if directory != Path(binding['destination']):
        raise ValueError('Binding mismatch')
    receipt = published(directory, binding, include_runtime=True)
    at = datetime.fromisoformat(receipt['published_at'])
    runtime = receipt['stored_runtime']
    result = {'clock': 'RETAINED_SYNTHETIC_PUBLICATION', 'published_at': at.isoformat(),
              'terminal': runtime['status'] in ('STOPPED', 'FAILED') and runtime['halted'],
              'checkpoint': numbers(receipt['checkpoint'], 'owner_revision', 'runtime_generation', 'feed_sequence'),
              'read_limit_seconds': READ_SECONDS, 'response_limit_bytes': MAX_REPORT_BYTES, 'reads': []}

    def handled(code, _offset, error):
        if code is OptionObserver.report.__code__ and row is not None:
            row['failure'] = failure_details(error)
            row['cause'] = CAUSES.get(str(error), row['failure'].get('sqlite_errorname', 'OTHER'))
            if error.__cause__ is not None:
                row['underlying'] = failure_details(error.__cause__)

    row = None
    monitor = sys.monitoring
    monitor.use_tool_id(3, 'retained-dashboard-check')
    try:
        monitor.register_callback(3, monitor.events.EXCEPTION_HANDLED, handled)
        monitor.set_events(3, monitor.events.EXCEPTION_HANDLED)
        for label, reader in [('default_first', PublishedObserver), ('default_repeat', PublishedObserver),
                              ('accounting', PublishedAccountingObserver)]:
            row = {'reader': label}
            observer = reader(directory / 'options.db', binding['population_id'], binding=binding, clock=lambda: at)
            start, cpu = time.monotonic(), time.thread_time()
            _, report = read_publication(directory, binding, lambda: at, observer.report)
            row.update(seconds=round(time.monotonic() - start, 6), cpu_seconds=round(time.thread_time() - cpu, 6))
            if report.get('status') == 'OK' and report.get('accounting') == 'VERIFIED':
                row.update(status='VERIFIED', response_bytes=len(json.dumps(report).encode()),
                           positions=len(report['positions']), **numbers(report, 'fill_count'))
            else:
                row['status'] = 'UNAVAILABLE'
            result['reads'].append(row)
    finally:
        monitor.set_events(3, 0)
        monitor.register_callback(3, monitor.events.EXCEPTION_HANDLED, None)
        monitor.free_tool_id(3)
    return result


def copy_display(source, target):
    """Refuse unexpected identities or sidecars. Never copy the signing key."""
    def identity():
        directory = source.lstat()
        if (source.resolve(strict=True) != source or not stat.S_ISDIR(directory.st_mode)
                or directory.st_uid != os.getuid() or stat.S_IMODE(directory.st_mode) != 0o700
                or any(os.path.lexists(source / ('options.db' + s)) for s in ('-journal', '-wal', '-shm'))):
            raise ValueError('Unsafe display')
        return directory.st_dev, directory.st_ino

    original = identity()
    originals = {}
    for name, (mode, bound) in FILES.items():
        path = source / name
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as stream:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid()
                    or info.st_gid != os.getgid() or stat.S_IMODE(info.st_mode) != mode
                    or not 0 < info.st_size <= bound or (name == 'projection-key.pub' and info.st_size != 32)):
                raise ValueError('Unsafe display file')
            data = stream.read(info.st_size + 1)
            if len(data) != info.st_size:
                raise ValueError('Display length changed')
            with (target / name).open('xb') as dest:
                dest.write(data)
                os.fchmod(dest.fileno(), mode)
            with (target / name).open('rb') as copy:
                if hashlib.file_digest(copy, 'sha256').digest() != hashlib.sha256(data).digest():
                    raise ValueError('Display copy changed')
            originals[path] = info
    for path, info in originals.items():
        now = path.lstat()
        if not os.path.samestat(info, now) or now.st_ctime_ns != info.st_ctime_ns:
            raise ValueError('Display changed')
    if identity() != original:
        raise ValueError('Display replaced')
    return {'database_bytes': originals[source / 'options.db'].st_size}


def stopped(host, pin):
    output = Path(pin['duration_evidence'])
    root = output / 'data/run'
    if output.parent != host.EVIDENCE or root.resolve(strict=True) != root:
        raise ValueError('Unexpected retained path')
    read = host.harness_module().read
    receipt = json.loads(read(output / 'host.json'))
    expected = {'version': 'paper-soak-host-v4', 'name': output.name, 'data': str(output / 'data'),
                'profile': 'duration', 'activity_profile': host.ACTIVITY_PROFILE,
                'resources': host.resources.limits(host.resources.PAPER),
                **{k: pin[k] for k in ('release', 'image_id', 'helper_release')}}
    if (any(receipt.get(k) != v for k, v in expected.items())
            or receipt['harness']['release'] != pin['helper_release']
            or receipt['synthetic'] is not True or receipt['live_enabled'] is not False):
        raise ValueError('Unexpected run identity')
    progress = json.loads(read(root / 'progress.json'))
    # status checks the saved harness, manifest, exact worker, image and mount isolation.
    status = host.status(output)
    current = pin['current']
    if (status['status'] != 'FAILED' or status['reason'] != current['reason']
            or status['worker']['Status'] != 'exited' or status['worker']['Running'] is not False
            or any(status['progress'][k] != current['progress'][k]
                   for k in ('status', 'failure', 'dashboard_failure', 'elapsed_seconds'))):
        raise ValueError('Expected stopped dashboard failure')
    report = status['session_report']
    incidents = status['retained_incidents']
    failures = incidents.get('publication_failures')
    worker = status['worker']
    window = status['worker_resource_window'] or {}
    devices = (window.get('io') or {}).get('devices') or {}
    io = [numbers(device.get('counters'), 'rbytes', 'wbytes', 'rios', 'wios') for device in devices.values()]
    errors = [{'phase': e['phase'], **host.failure_detail(e)}
              for e in (status['failure_evidence'] or [])[:3]
              if e.get('phase') in ('OBSERVATION', 'SHUTDOWN', 'FINAL_EVIDENCE')]
    last = {'source': report['source'], 'status': report['status']}
    if report['status'] == 'RECORDED':
        last.update(window_end=datetime.fromisoformat(report['window_end']).isoformat(),
                    **numbers(report, 'cycle_count', 'decision_count'),
                    execution=numbers(report.get('run_execution'), 'entry_fills', 'exit_fills',
                                      'completed_round_trips', 'carry_in_exits'),
                    **numbers(report.get('accepted_packet'), 'sequence'))
    return receipt, {'exit_code': worker['ExitCode'], 'oom_killed': worker['OOMKilled'],
                     'restart_count': status['restart_count'], 'memory_pressure': status['memory_pressure'],
                     'worker_io': {k: sum(d[k] for d in io) for k in ('rbytes', 'wbytes', 'rios', 'wios')
                                   if io and all(k in d for d in io)},
                     'worker_cpu': numbers((window.get('cpu') or {}).get('counters'),
                                           'usage_usec', 'nr_periods', 'nr_throttled', 'throttled_usec'),
                     'errors': errors, 'last_report': last, 'incident_check': incidents['status'],
                     'recent_publication_failures': failures[:2] if failures is not None else None,
                     **numbers(progress, 'dashboard_reads', 'report_reads', 'elapsed_seconds')}


def isolated_reader(directory, image, *, compare=False):
    args = ['docker', 'run', '--rm', '--pull', 'never', '--network', 'none', '--read-only',
            '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--user', '0:0', '--init',
            '--cpus', '2', '--memory', '2147483648', '--memory-swap', '2147483648', '--pids-limit', '128',
            '--tmpfs', '/tmp:rw,nosuid,nodev,noexec,size=128m,mode=1777',
            '--mount', f'type=bind,src={directory},dst={DISPLAY},readonly',
            '-e', 'TRADER_LIVE_ENABLED=false', '-i']
    path = Path(__file__).resolve()
    if compare:
        expected = json.loads((path.parents[1] / 'docs/PAPER_DURATION_R2_READER_HOST_20261218.json').read_text())['result']
        if (directory / 'options.db').stat().st_size != expected['copy']['database_bytes']:
            raise ValueError('Retained display size changed')
        display = expected['display']
        payload = json.dumps({'published_at': display['published_at'], 'checkpoint': display['checkpoint'],
                              'fills': display['reads'][0]['fill_count'], 'positions': display['reads'][0]['positions']
                              }).encode()
        program = path.with_name('paper-reader-load.py')
        if not program.is_file() or program.is_symlink():
            raise ValueError('Comparison script missing')
        target = '/opt/paper-reader-load.py'
        args += ['--mount', f'type=bind,src={program},dst={target},readonly']
        cli = [target]
    else:
        payload = path.read_bytes()
        cli = ['-', '--inside']
    args += ['--entrypoint', 'python', image, '-IB', *cli]
    completed = subprocess.run(args, input=payload, capture_output=True, timeout=75, check=True)
    if len(completed.stdout) > 16384:
        raise ValueError('Reader response too large')
    return json.loads(completed.stdout)


def main(*, compare=False):
    os.umask(0o077)
    result = {'scope': 'STOPPED_SYNTHETIC_DIAGNOSIS_ONLY', 'qualified': False}
    stage = 'LOAD'
    try:
        path = Path(__file__).resolve()
        spec = importlib.util.spec_from_file_location('soak_host', path.with_name('paper-soak-host.py'))
        host = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(host)
        pin = json.loads((path.parents[1] / 'docs/PAPER_DURATION_R2_HOST_20261218.json').read_text())
        stage = 'STOPPED_IDENTITY'
        with host.LOCK.open('rb') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            receipt, result['retained'] = stopped(host, pin)
            stage = 'IMAGE'
            image = host.inspect_image(receipt)
            stage = 'COPY_DISPLAY'
            with tempfile.TemporaryDirectory(dir=host.EVIDENCE, prefix='reader-') as temp:
                result['copy'] = copy_display(Path(receipt['data']) / 'run/dashboard', Path(temp))
                stage = 'ISOLATED_READER'
                if compare:
                    result['comparison'] = isolated_reader(Path(temp), image, compare=True)
                else:
                    result['display'] = isolated_reader(Path(temp), image)
    except Exception as error:
        result.update(stopped_at=stage, error_class=type(error).__name__)
        if isinstance(error, subprocess.CalledProcessError):
            result['reader_exit'] = error.returncode
    if compare and 'comparison' in result:
        # The stopped-worker summary is already recorded. Keep only new observations.
        print(json.dumps(result['comparison'], indent=2, allow_nan=False))
        return int(result['comparison'].get('finding') not in ('SHARED_ONLY_DEADLINE_REPRODUCED', 'INCONCLUSIVE'))
    print(json.dumps(result, indent=2, allow_nan=False))
    return int('stopped_at' in result or 'guard_failure' in result['display']
               or any(row['status'] != 'VERIFIED' for row in result['display']['reads']))


if __name__ == '__main__':
    if sys.argv[1:] == ['--inside']:
        signal.alarm(45)
        try:
            print(json.dumps(probe(DISPLAY), allow_nan=False))
        except Exception as error:
            from app.execution.failure import failure_details
            print(json.dumps({'guard_failure': failure_details(error)}))
    elif sys.argv[1:] == ['--compare']:
        raise SystemExit(main(compare=True))
    elif len(sys.argv) == 1:
        raise SystemExit(main())
    else:
        raise SystemExit(2)
