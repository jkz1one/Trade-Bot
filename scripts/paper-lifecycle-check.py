#!/usr/bin/env python3
"""Bounded offline development check, never a deployment or duration pass.

Three paid synthetic entries on one owner, two normal target exits, then a
native post-accept failure plus abrupt owner death and fresh-process recovery.
Only a new directory and a loopback-only network namespace are accepted.
"""

import argparse
import importlib.util
import json
import os
import signal
import subprocess
import sys
import time
from contextlib import suppress
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Bulk fixture creation is outside the measured trading lifecycle. Host runs
# reached 562.8 s and 2,477/2,500 inputs at 590.3 s; leave room for commit,
# verification, telemetry migration and display setup without renewing any lease.
HISTORY_PREPARE_SECONDS = 900
OBSERVATION_PROFILE = 'published-live-terminal-audit-v1'


def module(name):
    spec = importlib.util.spec_from_file_location(name.replace('-', '_'), ROOT / 'scripts' / (name + '.py'))
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def phase_failure(output, phase):
    """Keep actionable component evidence in status; never copy raw error text."""
    try:
        with (output / (phase + '.json')).open('rb') as stream:
            raw = stream.read(512 * 1024 + 1)
        if len(raw) > 512 * 1024:
            return None
        value = json.loads(raw)
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(value, dict) or value.get('status') != 'FAILED':
        return None
    project = module('paper-soak-host').failure_detail
    result = {'phase': phase, **project(value)}
    if value.get('active_operation') in ('CONTROLLER', 'LIVE_REPORT', 'FINAL_ACCOUNTING', 'TERMINAL_AUDIT'):
        result['operation'] = value['active_operation']
    if value.get('error') in ('REPORT_SOURCE_COPY_DEADLINE', 'REPORT_SOURCE_COPY_CAPACITY',
                             'TERMINAL_REPORT_REQUIRES_STOPPED_OWNER',
                             'LIFECYCLE_DASHBOARD_BINDING_CHANGED', 'LIFECYCLE_LIVE_ACCOUNTING_UNAVAILABLE',
                             'LIFECYCLE_CURRENT_PUBLICATION_REQUIRED', 'SOAK_FIRST_PUBLICATION_DEADLINE'):
        result['reason'] = value['error']
    for key in ('startup_publication_waits', 'publications', 'capture_attempts', 'report_reads'):
        if type(value.get(key)) is int and 0 <= value[key] <= 2**63 - 1:
            result[key] = value[key]
    for key in ('component_failures', 'shutdown_component_failures'):
        rows = value.get(key)
        if not isinstance(rows, list):
            continue
        result[key] = []
        for row in rows[:8]:
            if (isinstance(row, dict) and row.get('component') in
                    ('RUNTIME', 'COLLECTOR', 'PUBLISHER', 'TERMINAL_PUBLISHER')):
                result[key].append({'component': row['component'], **project(row)})
    return result


def run(output, *, right, fault, continuous=False, history_profile=None, storage_profile=None):
    if right not in ('CALL', 'PUT') or fault not in ('CRASH_AFTER_ACCEPT', 'LOST_ACK'):
        raise ValueError('FIXED_LIFECYCLE_SCENARIO_REQUIRED')
    if type(continuous) is not bool:
        raise ValueError('BOOLEAN_CONTROLLER_MODE_REQUIRED')
    if history_profile not in (None, 'retained-flat-history-v1') or (history_profile and not continuous):
        raise ValueError('CONTINUOUS_HISTORY_PROFILE_REQUIRED')
    if storage_profile not in (None, 'row-checkpoint-v1') or (storage_profile and not history_profile):
        raise ValueError('HISTORY_STORAGE_PROFILE_REQUIRED')
    identity = module('paper-soak').validate(output, 335, 112)
    affinity = sorted(os.sched_getaffinity(0))[:2]
    if len(affinity) != 2:
        raise ValueError('TWO_CPU_PROFILE_REQUIRED')
    proof = module('paper-soak-proof')
    proof.fixture_imports()
    from soak_worker import save, tree_sample

    output.mkdir(mode=0o700)
    result = {'version': 'paper-loaded-lifecycle-v1', 'status': 'RUNNING', **identity,
              'artifact_inputs_sha256': module('paper-soak-host').artifact_inputs(ROOT),
              'right': right, 'fault': fault, 'cpu_affinity': affinity,
              'memory_limit_bytes': 2 * 1024**3, 'memory_enforcement': 'SAMPLED_TREE_RSS_NOT_CGROUP',
              'peak_tree_rss_bytes': 0, 'phases': [], 'seed_mib': 112,
              'controller': 'CONTINUOUS' if continuous else 'MANUAL_TICKS',
              'history_profile': history_profile,
              'storage_profile': storage_profile,
              'observation_profile': OBSERVATION_PROFILE if continuous else None,
              'live_reports': {},
              'connected_health': 'UNVERIFIED', 'host_qualification': 'UNVERIFIED',
              'qualification_ready': False, 'provider_calls': False, 'live_enabled': False}
    save(output / 'result.json', result)
    env = {key: os.environ[key] for key in ('PATH', 'LANG', 'LC_ALL') if key in os.environ}
    env.update(OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', TRADER_LIVE_ENABLED='false',
               PYTEST_DISABLE_PLUGIN_AUTOLOAD='1')
    child = None
    started = time.monotonic()

    def interrupted(_signal, _frame):
        raise KeyboardInterrupt

    previous = signal.signal(signal.SIGTERM, interrupted)
    try:
        phases = ([('prepare', HISTORY_PREPARE_SECONDS, 0)] if history_profile else []) + [
            ('trade', 720 if continuous else 240, 86),
            ('recover', 75 if continuous else 60, 87), ('protect', 90, 0)]
        for phase, bound, expected in phases:
            workload = 'continuous_lifecycle' if continuous else 'loaded_lifecycle'
            bootstrap = (
                f'import os,importlib.util;os.sched_setaffinity(0,{affinity!r});'
                f's=importlib.util.spec_from_file_location("proof",{str(ROOT / "scripts/paper-soak-proof.py")!r});'
                'p=importlib.util.module_from_spec(s);s.loader.exec_module(p);p.fixture_imports();'
                f'from pathlib import Path;from {workload} import run;run(Path({str(output)!r}),'
                f'{phase!r},right={right!r},fault={fault!r}'
                + (f',history_profile={history_profile!r},storage_profile={storage_profile!r}' if continuous else '') + ')')
            receipt = {'phase': phase, 'timeout_seconds': bound, 'expected_exit_code': expected}
            result['phases'].append(receipt)
            save(output / 'result.json', result)
            with (output / (phase + '.log')).open('x') as log:
                child = subprocess.Popen([sys.executable, '-I', '-W', 'error', '-c', bootstrap],
                    cwd=output, env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
                phase_start = time.monotonic()
                receipt['pid'] = child.pid
                while child.poll() is None:
                    rss = tree_sample(child.pid)['rss_bytes']
                    result['peak_tree_rss_bytes'] = max(result['peak_tree_rss_bytes'], rss)
                    if rss > result['memory_limit_bytes']:
                        raise ValueError('LIFECYCLE_MEMORY_CEILING_EXCEEDED')
                    if time.monotonic() - phase_start >= bound:
                        receipt.update(elapsed_seconds=time.monotonic() - phase_start,
                                       timed_out=True)
                        raise TimeoutError('LIFECYCLE_PHASE_DEADLINE')
                    time.sleep(.25)
                receipt.update(exit_code=child.wait(), elapsed_seconds=time.monotonic() - phase_start)
            if receipt['exit_code'] != expected:
                failure = phase_failure(output, phase)
                if failure is not None:
                    result['phase_failure'] = failure
                raise ValueError('UNEXPECTED_LIFECYCLE_PROCESS_EXIT')
            observed = json.loads((output / (phase + '.json')).read_text())
            wanted = {'prepare': 'HISTORY_PREPARED', 'trade': 'EXPECTED_OWNER_CRASH_READY', 'recover': 'EXPECTED_HELD_OWNER_CRASH_READY',
                      'protect': 'RECOVERY_WORKLOAD_PASSED'}[phase]
            if observed['status'] != wanted:
                raise ValueError('LIFECYCLE_PHASE_EVIDENCE_MISSING')
            if continuous and phase != 'prepare':
                if (observed.get('observation_profile') != OBSERVATION_PROFILE
                        or observed.get('report_source') != 'PUBLISHED_DASHBOARD'
                        or type(observed.get('report_reads')) is not int or observed['report_reads'] < 0):
                    raise ValueError('LIVE_OBSERVATION_EVIDENCE_REQUIRED')
                result['live_reports'][phase] = observed['report_reads']
                if phase == 'trade':
                    first = observed.get('first_current_report_seconds')
                    waits = observed.get('startup_publication_waits')
                    # At most 100 quarter-second waits from the first check at 5s to the 30s limit.
                    if (observed['report_reads'] < 2 or type(first) not in (int, float) or not 5 <= first < 30
                            or type(waits) is not int or not 0 <= waits <= 100):
                        raise ValueError('FIRST_PUBLICATION_EVIDENCE_REQUIRED')
                    result.update(first_current_report_seconds=first, startup_publication_waits=waits)
                if phase == 'protect':
                    audit = observed.get('terminal_audit') or {}
                    if audit.get('status') != 'TERMINAL_AUDIT_PASSED' or result['live_reports']['trade'] < 2:
                        raise ValueError('LIVE_AND_TERMINAL_REPORTS_REQUIRED')
                    import hashlib
                    if hashlib.sha256((output / 'terminal-report.json').read_bytes()).hexdigest() != audit['report_sha256']:
                        raise ValueError('TERMINAL_REPORT_CHANGED')
                    result['terminal_audit'] = audit
            if phase == 'prepare':
                result['history_seed'] = json.loads((output / 'history-seed.json').read_text())
        if module('paper-soak-host').artifact_inputs(ROOT) != result['artifact_inputs_sha256']:
            raise ValueError('WORKLOAD_SOURCE_CHANGED_DURING_RUN')
        result.update(status='LOCAL_CONTINUOUS_RECOVERY_PASSED' if continuous else 'LOCAL_RECOVERY_WORKLOAD_PASSED',
                      scope=('Three same-owner lifecycles through the continuous controller, no clock jumps; '
                             + ('declared flat history volume only; no full-day or order-history capacity claim'
                                if history_profile else 'no full-day or history-capacity claim')) if continuous else
                            'Three same-owner lifecycles with skipped flat idle gaps; no full-day or history-capacity claim')
    except BaseException as exc:
        result.update(status='FAILED', error_class=type(exc).__name__, error=str(exc)[:200])
        raise
    finally:
        try:
            if child is not None and child.poll() is None:
                with suppress(ProcessLookupError):
                    os.killpg(child.pid, signal.SIGTERM)
                try:
                    child.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    with suppress(ProcessLookupError):
                        os.killpg(child.pid, signal.SIGKILL)
                    child.wait(timeout=5)
        except BaseException as exc:
            result.update(status='FAILED', cleanup_error=type(exc).__name__)
            raise
        finally:
            signal.signal(signal.SIGTERM, previous)
            if child is not None and result['phases'] and result['phases'][-1].get('pid') == child.pid:
                result['phases'][-1]['exit_code'] = child.poll()
            with suppress(OSError, ValueError):
                result['history_progress'] = json.loads((output / 'history-progress.json').read_text())
            result['elapsed_seconds'] = time.monotonic() - started
            save(output / 'result.json', result)
    return result


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--right', choices=('CALL', 'PUT'), required=True)
    parser.add_argument('--fault', choices=('CRASH_AFTER_ACCEPT', 'LOST_ACK'), required=True)
    parser.add_argument('--continuous', action='store_true', help='Use the actual controller without skipping idle slots')
    parser.add_argument('--history-profile', choices=('retained-flat-history-v1',))
    parser.add_argument('--storage-profile', choices=('row-checkpoint-v1',))
    args = parser.parse_args()
    print(json.dumps(run(args.output, right=args.right, fault=args.fault, continuous=args.continuous,
                         history_profile=args.history_profile, storage_profile=args.storage_profile), indent=2))
