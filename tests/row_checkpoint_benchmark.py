"""Finite comparison of v3 full scans and v4 changed-row writes on copied history."""
import argparse
import json
import os
import resource
import shutil
import statistics
import time
from pathlib import Path

import packet_history_benchmark as legacy
from app.execution import incremental_restore, packet_history


def measure(path):
    started = time.monotonic()
    writer = incremental_restore.Writer(path)
    opened = time.monotonic() - started
    samples = []
    try:
        for n in range(8):
            wall, cpu = time.monotonic(), time.process_time()
            with writer.transaction() as db:
                db.execute('UPDATE execution_control SET halt_reason=? WHERE id=1', (f'DISPOSABLE_CHECKPOINT_SAMPLE_{n}',))
            samples.append({'wall_seconds': time.monotonic() - wall, 'cpu_seconds': time.process_time() - cpu})
        with legacy.connection(path) as db:
            from app.execution import restore
            db.execute('BEGIN')
            assert restore.status(db, restore.authority_path(path))['status'] == 'VERIFIED'
    finally:
        writer.close()
    return {'full_open_verification_seconds': opened, 'samples': samples,
            'median_write_seconds': statistics.median(s['wall_seconds'] for s in samples)}


def run(output):
    if not output.is_absolute() or output.exists():
        raise ValueError('NEW_ABSOLUTE_OUTPUT_REQUIRED')
    affinity = sorted(os.sched_getaffinity(0))[:2]
    if len(affinity) != 2:
        raise ValueError('TWO_CPU_PROFILE_REQUIRED')
    os.sched_setaffinity(0, affinity)
    resource.setrlimit(resource.RLIMIT_AS, (2 * 1024**3, 2 * 1024**3))
    native, now = legacy.prepare(output)
    result = {'version': 'row-checkpoint-comparison-v1', 'synthetic': True,
              'provider_calls': False, 'live_enabled': False, 'qualification_ready': False,
              'scope': 'Generated native packet/snapshot shapes; not native ingestion or trading latency',
              'cpu_affinity': affinity, 'address_space_limit_bytes': 2 * 1024**3, 'cases': []}
    for count in (100, 2500, 5000):
        case = output / str(count)
        before, after = case / 'full_scan', case / 'checkpoint'
        shutil.copytree(native, before)
        legacy.generated_volume(before / 'options.db', count, now)
        packet_history.migrate_stopped(before / 'options.db', now=now)
        shutil.copytree(before, after)
        started = time.monotonic()
        migration = incremental_restore.migrate_stopped(after / 'options.db', now=now)
        seconds = time.monotonic() - started
        assert legacy.logical_hash(before / 'options.db') == legacy.logical_hash(after / 'options.db')
        order = ('checkpoint', 'full_scan') if count == 2500 else ('full_scan', 'checkpoint')
        measured = {name: (measure if name == 'checkpoint' else legacy.measure)(case / name / 'options.db') for name in order}
        result['cases'].append({'inputs_per_table': count, 'added_snapshots': count * 4,
                                'migration_seconds': seconds, 'migration': migration,
                                'logical_packet_history_equal': True, 'measurements': measured})
        (output / 'result.json').write_text(json.dumps(result, indent=2)+'\n')
        shutil.rmtree(case)  # Disposable generated copies only; retain measurements/native base.
    result['peak_rss_bytes'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    (output / 'result.json').write_text(json.dumps(result, indent=2)+'\n')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    print(json.dumps(run(parser.parse_args().output), indent=2))
