#!/usr/bin/env python3
"""Run continuous CALL/PUT recovery checks against an explicitly pinned image.

Explicitly hashed, read-only test files extend the diagnostic harness only.
Application code, dependencies, image, original accounts and entry proofs remain
unchanged. This is a bounded recovery check, not endurance or release approval.
History diagnostics may pin an unqualified image; they never inherit entry proof.
"""

import argparse
import fcntl
import hashlib
import importlib.util
import json
import math
import os
import re
import signal
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OVERLAYS = {'runner.py': '/opt/trade-bot/scripts/paper-lifecycle-check.py',
            'workload.py': '/opt/trade-bot/tests/continuous_lifecycle.py',
            'integrated.py': '/opt/trade-bot/tests/integrated_history_check.py',
            'activity.py': '/opt/trade-bot/tests/test_paper_activity_market.py'}
CHECK_FILES = ('check.py', 'paper-soak-host.py', 'paper-resources.py', 'paper-artifact.py')
COMMAND = ['-I', '-W', 'error', '/workload/check.py', 'worker']
STORED_FILES = set(CHECK_FILES).union(OVERLAYS)
HISTORY_PROFILE = 'retained-flat-history-v1'
STORAGE_PROFILE = 'row-checkpoint-v1'
OBSERVATION_PROFILE = 'published-live-terminal-audit-v1'
FIRST_PUBLICATION_DEADLINE_SECONDS = 30
FINANCIAL_PROFILE = 'six-lifecycle-integrated-history-v5'
SETUP_SAMPLES = ('preflight_memory', 'seed_memory', 'preparation_memory')
FINANCIAL_FILES = ('tests/accumulated_entry_check.py', 'tests/test_paper_activity_market.py',
                   'tests/integrated_history_check.py', 'tests/continuous_lifecycle.py',
                   'tests/published_reader_check.py')
# The added 2,500 real packet pairs/10,000 snapshots require preparation time.
# Publication, reader and all native entry/quote deadlines remain unchanged.
FINANCIAL_TIMEOUT_SECONDS = 1200
WORKER_TIMEOUT_SECONDS = 3900 + FINANCIAL_TIMEOUT_SECONDS  # Existing cases plus a separate short accumulation check.


def module(name):
    spec = importlib.util.spec_from_file_location(name.replace('-', '_'), Path(__file__).with_name(name + '.py'))
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save(path, value):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n')
    temporary.replace(path)


def mounts(output):
    return {str(output / 'data'): ('/evidence', True),
            **{str(output / name): ('/workload/' + name, False) for name in CHECK_FILES},
            str(output / 'manifest.json'): ('/workload/manifest.json', False),
            **{str(output / name): (target, False) for name, target in OVERLAYS.items()}}


def create_args(host, output, receipt):
    args = host.create_args(output.name, receipt['release'], receipt['image_id'], output / 'data',
                            profile='entry', resource_profile=host.resources.PAPER, artifact_kind=host.artifact.KIND)
    args = args[:args.index(receipt['image_id'])]
    for source, (target, writable) in mounts(output).items():
        if not writable:
            args += ['--mount', f'type=bind,src={source},dst={target},readonly']
    return [*args, receipt['image_id'], *COMMAND]


def isolation(host, item, receipt, output):
    contract = host.resources.limits(host.resources.PAPER)
    config, resource = item['Config'], item['HostConfig']
    actual = {m['Source']: (m['Destination'], m['RW']) for m in item['Mounts'] if m['Type'] == 'bind'}
    return (item['Id'] == receipt['container_id'] and item['Image'] == receipt['image_id']
        and item['Name'] == '/' + output.name and config['Image'] == receipt['image_id']
        and config['Cmd'] == COMMAND and config['Entrypoint'] == ['python'] and config['User'] == '0:0'
        and config['Labels'].get(host.LABEL) == 'true'
        and config['Labels'].get('trade-bot.offline-soak.release') == receipt['release']
        and 'TRADER_RELEASE_SHA=' + receipt['release'] in config['Env']
        and 'TRADER_LIVE_ENABLED=false' in config['Env']
        and resource['NetworkMode'] == 'none' and resource['ReadonlyRootfs'] and resource['Init'] is True
        and resource['NanoCpus'] == contract['cpus'] * 1000000000
        and resource['Memory'] == contract['memory_bytes'] and resource['MemorySwap'] == contract['memory_swap_bytes']
        and resource['PidsLimit'] == contract['pids_limit'] and resource['RestartPolicy']['Name'] == 'no'
        and not resource['Privileged'] and not resource.get('CapAdd') and resource['CapDrop'] == ['ALL']
        and any(x in ('no-new-privileges', 'no-new-privileges:true') for x in resource['SecurityOpt'])
        and resource['Tmpfs'] == {'/tmp': 'size=128m,mode=1777'} and actual == mounts(output)
        and len(item['Mounts']) == len(actual) + sum(m['Type'] == 'tmpfs' for m in item['Mounts']))


def pinned_runtime(host, runtime_checkout, image_id):
    if runtime_checkout is None or not isinstance(image_id, str) or not re.fullmatch('sha256:[0-9a-f]{64}', image_id):
        raise ValueError('EXACT_RUNTIME_CHECKOUT_AND_IMAGE_REQUIRED')
    root = runtime_checkout.resolve(strict=True)
    if host.command(['git', '-C', str(root), 'status', '--porcelain']):
        raise ValueError('CLEAN_RUNTIME_CHECKOUT_REQUIRED')
    release = host.command(['git', '-C', str(root), 'rev-parse', 'HEAD'])
    helper = host.command(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'])
    if not re.fullmatch('[0-9a-f]{40}', release):
        raise ValueError('COMMIT_ID_REQUIRED')
    host.command(['git', '-C', str(ROOT), 'merge-base', '--is-ancestor', release, helper])
    files = {str(p.relative_to(root / 'app')): sha(p) for p in sorted((root / 'app').rglob('*'))
             if p.is_file() and '__pycache__' not in p.parts}
    if not files:
        raise ValueError('RUNTIME_APPLICATION_REQUIRED')
    prior = {'version': 'paper-soak-host-v4', 'artifact_kind': host.artifact.KIND,
             'release': release, 'image_id': image_id,
             'artifact_inputs_sha256': host.artifact_inputs(root, kind=host.artifact.KIND),
             'application_manifest_sha256': hashlib.sha256(json.dumps(files, sort_keys=True).encode()).hexdigest(),
             'resources': host.resources.limits(host.resources.PAPER)}
    host.inspect_image(prior)
    return prior


def profiles(history_profile, storage_profile):
    if history_profile not in (None, HISTORY_PROFILE):
        raise ValueError('KNOWN_HISTORY_PROFILE_REQUIRED')
    if storage_profile not in (None, STORAGE_PROFILE) or (storage_profile and not history_profile):
        raise ValueError('HISTORY_STORAGE_PROFILE_REQUIRED')


def full_history_contract(receipt, harness_release, storage_profile):
    """Standalone probes may omit workloads. Candidate and preflight require both."""
    return (receipt.get('version') == 'paper-continuous-host-v1'
            and receipt.get('harness_release') == harness_release
            and receipt.get('history_profile') == HISTORY_PROFILE
            and receipt.get('financial_history_profile') == FINANCIAL_PROFILE
            and receipt.get('observation_profile') == OBSERVATION_PROFILE
            and receipt.get('storage_profile') == storage_profile)


def checkpoint_proof(output):
    """Independently reopen the stopped pair; never trust a migration flag alone."""
    from app.execution import incremental_restore, restore

    journal = output / 'owner/options.db'
    paths = (journal, restore.authority_path(journal))
    def hashes():
        values = {}
        for path in paths:
            with path.open('rb') as stream:
                values[path.name] = hashlib.file_digest(stream, 'sha256').hexdigest()
        return values
    before = hashes()
    with closing(sqlite3.connect(journal.as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute('BEGIN')
        binding = incremental_restore.binding(db)
        verified = restore.status(db, paths[1])
        if binding is None or verified['status'] != 'VERIFIED':
            raise ValueError('ROW_CHECKPOINT_COLD_VERIFICATION_REQUIRED')
    if hashes() != before:
        raise ValueError('STOPPED_RECOVERY_PAIR_CHANGED')
    return {'version': incremental_restore.VERSION, 'restore': verified,
            'source_unchanged': True, 'files_sha256': before}


def start(evidence, checkout, *, history_profile=None, storage_profile=None, runtime_checkout=None, image_id=None):
    host = module('paper-soak-host')
    profiles(history_profile, storage_profile)
    if evidence is None and history_profile is None:
        raise ValueError('VERIFIED_RUNTIME_SERIES_REQUIRED')
    if evidence is not None and (runtime_checkout is not None or image_id is not None):
        raise ValueError('ONE_ARTIFACT_SOURCE_REQUIRED')
    if os.geteuid() != 0:
        raise ValueError('ROOT_HOST_OPERATOR_REQUIRED')
    evidence = evidence.resolve(strict=True) if evidence is not None else None
    checkout = checkout.resolve(strict=True)
    with host.LOCK.open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if host.command(['git', '-C', str(ROOT), 'status', '--porcelain']):
            raise ValueError('CLEAN_RECOVERY_HARNESS_REQUIRED')
        if evidence is None:
            prior = pinned_runtime(host, runtime_checkout, image_id)
        else:
            prior = json.loads((evidence / 'host.json').read_text())
            if (prior.get('version') != 'paper-soak-host-v4' or prior.get('artifact_kind') != host.artifact.KIND
                    or prior.get('resources') != host.resources.limits(host.resources.PAPER)
                    or host.status(evidence)['status'] != 'ENTRY_SERIES_PASSED'):
                raise ValueError('VERIFIED_RUNTIME_SERIES_REQUIRED')
            host.bound_manifest(evidence, prior)
            host.inspect_image(prior)
        host.idle(checkout)
        capacity = host.resources.require_capacity(host.resources.PAPER)
        output = Path(tempfile.mkdtemp(prefix='trade-bot-recovery-check-', dir=host.EVIDENCE))
        (output / 'data').mkdir(mode=0o700)
        files = {name: Path(__file__) if name == 'check.py' else Path(__file__).with_name(name)
                 for name in CHECK_FILES}
        files.update({name: ROOT / Path(path).relative_to('/opt/trade-bot') for name, path in OVERLAYS.items()})
        for name, source in files.items():
            (output / name).write_bytes(source.read_bytes())
        manifest = {'version': 'paper-continuous-host-v1', 'image_id': prior['image_id'],
                    'release': prior['release'], 'application_manifest_sha256': prior['application_manifest_sha256'],
                    'resources': prior['resources'], 'files': {name: sha(output / name) for name in files},
                    'source_qualification': str(evidence) if evidence else None, 'application_overlay': False,
                    'history_profile': history_profile,
                    'storage_profile': storage_profile,
                    'observation_profile': OBSERVATION_PROFILE,
                    'first_publication_deadline_seconds': FIRST_PUBLICATION_DEADLINE_SECONDS,
                    'financial_history_profile': FINANCIAL_PROFILE,
                    'financial_history_files': {name: sha(ROOT / name) for name in FINANCIAL_FILES},
                    'artifact_inputs_sha256': prior['artifact_inputs_sha256'],
                    'artifact_selection': 'QUALIFIED_SERIES' if evidence else 'PINNED_IMAGE_DIAGNOSTIC',
                    'harness_overlay': OVERLAYS, 'qualification_ready': False, 'live_enabled': False,
                    'harness_release': host.command(['git', '-C', str(ROOT), 'rev-parse', 'HEAD'])}
        save(output / 'manifest.json', manifest)
        receipt = {**manifest, 'status': 'CREATING', 'manifest_sha256': sha(output / 'manifest.json'),
                   'host_capacity': capacity, 'evidence_directory': str(output)}
        save(output / 'host.json', receipt)
        container = None
        try:
            container = host.command(create_args(host, output, receipt))
            if not re.fullmatch('[a-f0-9]{64}', container):
                raise ValueError('NEW_CONTAINER_ID_REQUIRED')
            receipt['container_id'] = container
            item, = json.loads(host.command(['docker', 'container', 'inspect', container]))
            if not isolation(host, item, receipt, output):
                raise ValueError('RECOVERY_CONTAINER_ISOLATION_CHANGED')
            host.command(['docker', 'start', container])
            receipt['status'] = 'STARTED'
        except BaseException as exc:
            receipt.update(status='START_FAILED', error_class=type(exc).__name__)
            if container and re.fullmatch('[a-f0-9]{64}', container):
                host.command(['docker', 'stop', '--time', '5', container])
            raise
        finally:
            save(output / 'host.json', receipt)
    return {'status': receipt['status'], 'evidence_directory': str(output), 'image_id': receipt['image_id'],
            'check_command': f'python3 {output}/check.py status --evidence {output}',
            'scope': 'Continuous history/recovery diagnostic only; daily PAPER is not resumed', 'live_enabled': False}


def publication_passed(value):
    try:
        trials = value['publications']
        return (value['profile'] == 'financial-publication-v1'
            and value['status'] == 'FINANCIAL_PUBLICATION_PASSED'
            and value['source_unchanged'] is True
            and value['source_padding_kind'] == 'SYNTHETIC_DIAGNOSTIC_NOT_MARKET_HISTORY'
            and value['source_padding_mib'] == 256 and value['source_padding_rows'] > 0
            and 256 * 1024**2 <= value['source_bytes'] <= 512 * 1024**2
            and value['writer_probes'] == 3 and value['injected_private_delay_seconds'] == .6
            and value['cold_reader']['status'] == 'OK'
            and value['cold_reader']['accounting'] == 'VERIFIED'
            and value['cold_reader']['fill_count'] == 12
            and len(trials) == 3 and [t['trial'] for t in trials] == [1, 2, 3]
            and all(t['status'] == 'PUBLISHED' and t['fills'] == 12 and t['held_plays'] == 0
                and 0 < t['elapsed_seconds'] <= 5 and 0 < t['display_bytes'] <= 64 * 1024**2
                and t['source_capture']['phase'] == 'COMPLETE'
                and 0 < t['source_capture']['selected_bytes'] <= 64 * 1024**2
                and t['source_capture']['selected_rows'] > 0
                and 0 < t['source_capture']['read_seconds'] < .5
                and .6 <= t['source_capture']['materialize_seconds'] < 5
                and t['source_capture']['attempts'] in (1, 2, 3)
                and t['source_capture']['retries'] == t['source_capture']['attempts'] - 1
                for t in trials))
    except (KeyError, TypeError, ValueError):
        return False


def memory_passed(memory):
    measured = module('paper-soak-host').memory_pressure(memory)
    return measured.get('limit_bytes') == 2 * 1024**3 and measured.get('headroom_target_met') is True


def preparation_passed(financial):
    reader = financial['reader_process']
    pids = (financial['preparation_pid'], financial['migration_pid'], reader['pid'], reader['owner_pid'])
    samples = [financial[key] for key in (*SETUP_SAMPLES, 'cgroup_memory')]
    return (all(type(pid) is int and pid > 0 for pid in pids) and len(set(pids)) == 4
            and financial['archive_count'] == financial['publication_padding_rows']
            == financial['publication_check']['source_padding_rows'] == 68584
            and all(memory_passed(sample) for sample in samples)
            and all(a['peak_bytes'] <= b['peak_bytes'] for a, b in zip(samples, samples[1:])))


def financial_passed(financial):
    """Reject an incomplete short proof before spending time on retained history."""
    try:
        entries, proof, coverage = financial['entries'], financial['checkpoint_proof'], financial['decision_coverage']
        return not (financial['profile'] != FINANCIAL_PROFILE
                    or not publication_passed(financial['publication_check'])
                    or not integrated_passed(financial)
                    or not measured_overlap(financial)
                    or not preparation_passed(financial)
                    or financial['status'] != 'INTEGRATED_HISTORY_PASSED'
                    or financial['clock'] != 'REAL_ELAPSED_WITH_SYNTHETIC_INTERSLOT_JUMPS'
                    or financial['continuous_duration_qualified'] is not False
                    or financial['provider_calls'] is not False or financial['live_enabled'] is not False
                    or financial['orders'] != {'FILLED': 12} or financial['model_calls'] != 66
                    or financial['decision_slots'] != 72 or financial['entry_halted_after_reopen'] != 1
                    or coverage['expected'] != 72 or coverage['evaluated'] != 72
                    or coverage['target_met'] is not True or coverage['unmeasured_slots'] != []
                    or financial['completed_round_trips'] != 6 or financial['final_accounting'] != 'VERIFIED_FLAT'
                    or len(entries) != 6 or [e['slot'] for e in entries] != [5977320 + 12*i for i in range(6)]
                    or any(e['transport_status'] != 'COMPLETE' or not (0 < e['transport_seconds']
                           <= e['remaining_at_spawn_seconds'] / 2 < 5) for e in entries)
                    or proof['version'] != 'execution-row-checkpoint-v1'
                    or proof['restore']['status'] != 'VERIFIED' or proof['source_unchanged'] is not True
                    or set(proof['files_sha256']) != {'options.db', 'options.db.authority.db'}
                    or any(not re.fullmatch('[a-f0-9]{64}', h) for h in proof['files_sha256'].values()))
    except (KeyError, TypeError, ValueError, OverflowError):
        return False


def measured_overlap(value):
    """Recompute both counters after the child has flushed the final native trace."""
    started, elapsed = value['started_monotonic'], value['elapsed_seconds']
    if (value['phase'] != 'COMPLETE' or type(started) not in (int, float)
            or not math.isfinite(started) or type(elapsed) not in (int, float)
            or not 0 < elapsed <= FINANCIAL_TIMEOUT_SECONDS):
        return False
    previous = started
    overlap = reader_overlap = 0
    for index, (step, row) in enumerate(zip(value['native_steps'], value['observations'], strict=True)):
        # Each of six groups contains one entry cycle, three follow-ups and eleven cycles.
        cycle = index % 15 not in (1, 2, 3)
        if step['cycle'] is not cycle:
            return False
        native_start, native_end = step['started_monotonic'], step['finished_monotonic']
        begin, end = row['started_monotonic'], row['finished_monotonic']
        read, done = row['reader_started_monotonic'], row['reader_finished_monotonic']
        publish, duration = row['publication_seconds'], row['read_seconds']
        if (any(type(n) not in (int, float) or not math.isfinite(n)
                for n in (native_start, native_end, begin, end, read, done, publish, duration))
                or not previous <= native_start < native_end or not previous <= begin <= read < done <= end
                or publish > read - begin or done - read > duration or publish + duration > end - begin):
            return False
        # Both tasks drain before the next delivery. Touching endpoints don't overlap.
        previous = max(native_end, end)
        overlap += max(native_start, begin) < min(native_end, end)
        reader_overlap += max(native_start, read) < min(native_end, done)
    return (previous - started <= elapsed and overlap == value['overlapping_steps']
            and reader_overlap == value['reader_overlapping_steps'])


def integrated_passed(value):
    """The combined workload must retain real overlap and operating headroom."""
    try:
        counts, observations = value['counts'], value['observations']
        reader = value['reader_process']
        return (value['history_inputs'] == 2500 and value['history_snapshots'] == 10000
            and type(reader['pid']) is int and reader['pid'] > 0
            and type(reader['owner_pid']) is int and reader['owner_pid'] > 0
            and reader['pid'] != reader['owner_pid']
            and counts['execution_snapshots'] >= 10000
            and counts['execution_mixed_runtime_inputs'] >= 2500
            and counts['execution_option_scope_runtime_inputs'] >= 2500
            and len(observations) == 90 and value['overlapping_steps'] >= 6
            and value['reader_overlapping_steps'] >= 6
            and all(row['status'] == 'VERIFIED' and row['dashboard_status'] == 'OK'
                and row['reader_pid'] == reader['pid']
                and 0 < row['publication_seconds'] <= 4
                and 0 < row['read_seconds'] <= 1.6
                and row['source_capture']['phase'] == 'COMPLETE'
                and row['source_capture']['attempts'] == 1
                and row['source_capture']['retries'] == 0
                and 0 < row['source_capture']['read_seconds'] <= .4
                for row in observations)
            and value['cold_reader']['status'] == 'OK'
            and value['cold_reader']['accounting'] == 'VERIFIED'
            and value['cold_reader']['fill_count'] == 12)
    except (KeyError, TypeError, ValueError):
        return False


def startup_measured(case):
    first = case.get('first_current_report_seconds')
    waits = case.get('startup_publication_waits')
    return (type(first) in (int, float) and 5 <= first < FIRST_PUBLICATION_DEADLINE_SECONDS
            and type(waits) is int and 0 <= waits <= 100)


def trade_matches(directory, case):
    if directory.is_symlink() or directory.parent.is_symlink():
        return False
    fd = os.open(directory / 'trade.json', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            return False
        raw = stream.read(512 * 1024 + 1)
    if len(raw) > 512 * 1024:
        return False
    trade = json.loads(raw)
    expected = {'phase': 'trade', 'status': 'EXPECTED_OWNER_CRASH_READY',
                'right': case['right'], 'fault': case['fault'],
                'report_reads': case['live_reports']['trade'],
                'startup_publication_waits': case['startup_publication_waits'],
                'first_current_report_seconds': case['first_current_report_seconds']}
    return isinstance(trade, dict) and all(type(trade.get(k)) is type(v) and trade[k] == v
                                           for k, v in expected.items())


def passed(result, manifest):
    try:
        if manifest.get('financial_history_profile') is not None:
            financial = result['financial_history']
            if (manifest['financial_history_profile'] != FINANCIAL_PROFILE
                    or result['financial_phase'] != 'complete' or result['active_case'] is not None
                    or any(result[key] is not False for key in ('qualification_ready', 'provider_calls', 'live_enabled'))
                    or any(result[key] != financial[key] for key in SETUP_SAMPLES)
                    or not financial_passed(financial)):
                return False
        history_profile = manifest.get('history_profile')
        storage_profile = manifest.get('storage_profile')
        observation_profile = manifest.get('observation_profile')
        if observation_profile not in (None, OBSERVATION_PROFILE):
            return False
        # Old manifests predate first-publication measurements. Keep their original scope.
        measured = 'first_publication_deadline_seconds' in manifest
        if measured and (observation_profile != OBSERVATION_PROFILE
                         or manifest['first_publication_deadline_seconds'] != FIRST_PUBLICATION_DEADLINE_SECONDS):
            return False
        profiles(history_profile, storage_profile)
        phases = ['prepare', 'trade', 'recover', 'protect'] if history_profile else ['trade', 'recover', 'protect']
        exits = [0, 86, 87, 0] if history_profile else [86, 87, 0]
        cases = result['cases']
        if result['status'] != ('HISTORY_RECOVERY_PASSED' if history_profile else 'CONTINUOUS_RECOVERY_PASSED') or len(cases) != 2:
            return False
        previous_peak = (result['financial_history']['cgroup_memory']['peak_bytes']
                         if manifest.get('financial_history_profile') is not None else None)
        for case, right, fault in zip(cases, ('CALL', 'PUT'), ('CRASH_AFTER_ACCEPT', 'LOST_ACK'), strict=True):
            final, memory = case['final'], case['cgroup_memory']
            if (case['right'] != right or case['fault'] != fault or case['controller'] != 'CONTINUOUS'
                    or case['status'] != 'LOCAL_CONTINUOUS_RECOVERY_PASSED'
                    or case['application_manifest_sha256'] != manifest['application_manifest_sha256']
                    or case['final_accounting'] != 'VERIFIED_FLAT' or final['positions'] != 0
                    or final['unresolved_orders'] != 0 or final['submit_count'] != 6 or not final['entry_halted']
                    or final['execution'] != {'status': 'RECORDED', 'entry_fills': 3, 'exit_fills': 3,
                                             'completed_round_trips': 3, 'carry_in_exits': 0}
                    or len(final['model_costs']) != 3 or any(Decimal(cost) <= 0 for cost in final['model_costs'])
                    or case.get('history_profile') != history_profile
                    or case.get('storage_profile') != storage_profile
                    or case.get('observation_profile') != observation_profile
                    or [p['exit_code'] for p in case['phases']] != exits
                    or [p['phase'] for p in case['phases']] != phases
                    or memory['status'] != 'OBSERVED' or memory['max_bytes'] != 2 * 1024**3
                    or memory['events']['oom'] != 0 or memory['events']['oom_kill'] != 0):
                return False
            if previous_peak is not None:
                if not memory_passed(memory) or memory['peak_bytes'] < previous_peak:
                    return False
                previous_peak = memory['peak_bytes']
            if observation_profile:
                audit, reads = case['terminal_audit'], case['live_reports']
                if measured and not startup_measured(case):
                    return False
                if (set(reads) != {'trade', 'recover', 'protect'}
                        or any(type(v) is not int or v < 0 for v in reads.values()) or reads['trade'] < 2
                        or audit['status'] != 'TERMINAL_AUDIT_PASSED'
                        or audit['source'] != 'STOPPED_NATIVE_FILES'
                        or not re.fullmatch('[0-9a-f]{64}', audit['report_sha256'])
                        or audit['execution'] != final['execution'] or audit['account_total_fills'] != 6
                        or audit['storage']['archive'] != 'CONTENT_VERIFIED'
                        or audit['storage']['kind'] != 'DETACHED'
                        or audit['storage']['dropped'] != 0 or audit['storage']['write_failures'] != 0
                        or audit['storage']['writers_not_closed'] != 2):
                    return False
            if storage_profile:
                proof = case['checkpoint_proof']
                if (proof['version'] != 'execution-row-checkpoint-v1'
                        or proof['restore']['status'] != 'VERIFIED' or proof['source_unchanged'] is not True
                        or set(proof['files_sha256']) != {'options.db', 'options.db.authority.db'}
                        or any(not re.fullmatch('[0-9a-f]{64}', v) for v in proof['files_sha256'].values())
                        or final['counts']['execution_model_calls'] != 3):
                    return False
            if history_profile:
                seed = case['history_seed']
                counts = seed['counts']
                if (seed['profile'] != history_profile or seed['source_account_used'] is not False
                        or seed['provider_calls'] is not False or seed['collector_attempts'] != 2500
                        or counts['execution_snapshots'] < 10000 or counts['execution_events'] < 10000
                        or counts['execution_mixed_runtime_inputs'] != 2500
                        or counts['execution_option_scope_runtime_inputs'] != 2500
                        or counts['execution_portfolio_orders'] != 0 or counts['execution_model_calls'] != 0
                        or final['counts']['execution_events'] < counts['execution_events']):
                    return False
        return True
    except (KeyError, TypeError, ValueError, InvalidOperation):
        return False


def financial_files_match(manifest):
    """The declared test inputs must include the exact read-only overlay contents."""
    if manifest.get('financial_history_profile') is None:
        return True
    inputs = manifest.get('financial_history_files')
    if not isinstance(inputs, dict) or set(inputs) != set(FINANCIAL_FILES):
        return False
    if not all(isinstance(v, str) and re.fullmatch('[0-9a-f]{64}', v) for v in inputs.values()):
        return False
    for alias, target in OVERLAYS.items():
        name = target.removeprefix('/opt/trade-bot/')
        if name in inputs and inputs[name] != manifest['files'][alias]:
            return False
    return True


def status(output):
    host = module('paper-soak-host')
    output = output.resolve(strict=True)
    receipt = json.loads((output / 'host.json').read_text())
    manifest = json.loads((output / 'manifest.json').read_text())
    if (receipt['version'] != 'paper-continuous-host-v1' or set(receipt['files']) != STORED_FILES
            or receipt['harness_overlay'] != OVERLAYS or sha(output / 'manifest.json') != receipt['manifest_sha256']
            or any(receipt.get(key) != manifest.get(key) for key in (
                'harness_release', 'history_profile', 'storage_profile', 'observation_profile',
                'financial_history_profile', 'financial_history_files', 'first_publication_deadline_seconds'))
            or any(receipt.get(key) != value for key, value in manifest.items())
            or not financial_files_match(manifest)
            or any(sha(output / name) != value for name, value in receipt['files'].items())):
        raise ValueError('RECOVERY_HARNESS_CHANGED')
    item, = json.loads(host.command(['docker', 'container', 'inspect', receipt['container_id']]))
    if not isolation(host, item, receipt, output):
        raise ValueError('RECOVERY_CONTAINER_ISOLATION_CHANGED')
    result = host.load_optional(output / 'data/result.json')
    active = result.get('active_case')
    folder = {'CALL': 'call', 'PUT': 'put', 'FINANCIAL_HISTORY': 'financial-history'}.get(active)
    result_name = 'integrated-result.json' if active == 'FINANCIAL_HISTORY' else 'result.json'
    active_result = host.load_optional(output / 'data' / folder / result_name) if folder else None
    history_progress = host.load_optional(output / 'data' / folder / 'history-progress.json') if folder else None
    outcome = 'RUNNING' if item['State']['Running'] else 'INCOMPLETE'
    if item['State']['Status'] == 'exited':
        complete = (item['State']['ExitCode'] == 0 and not item['State']['OOMKilled'] and item['RestartCount'] == 0
                    and passed(result, receipt))
        if complete and receipt.get('storage_profile'):
            try:
                complete = all(sha(output / 'data' / case['right'].lower() / 'owner' / name) == digest
                               for case in result['cases']
                               for name, digest in case['checkpoint_proof']['files_sha256'].items())
            except OSError:
                complete = False
        if complete and receipt.get('observation_profile'):
            try:
                complete = all(sha(output / 'data' / case['right'].lower() / 'terminal-report.json')
                               == case['terminal_audit']['report_sha256'] for case in result['cases'])
                if complete and 'first_publication_deadline_seconds' in manifest:
                    complete = all(trade_matches(output / 'data' / case['right'].lower(), case)
                                   for case in result['cases'])
            except (OSError, ValueError, RecursionError):
                complete = False
        if complete and receipt.get('financial_history_profile'):
            try:
                directory = output / 'data/financial-history'
                financial = result['financial_history']
                # Only the parent can supply the cross-process lifetime samples.
                child = host.load_optional(directory / 'integrated-result.json')
                publication = host.load_optional(directory / 'publication-check.json')
                expected = {k: v for k, v in financial.items() if k not in (*SETUP_SAMPLES, 'cgroup_memory')}
                complete = (host.digest(child) == host.digest(expected)
                            and host.digest(publication) == host.digest(financial['publication_check'])
                            and all(sha(directory / 'owner' / name) == digest
                                    for name, digest in financial['checkpoint_proof']['files_sha256'].items()))
            except (OSError, ValueError):
                complete = False
        outcome = ('HISTORY_RECOVERY_PASSED' if receipt.get('history_profile') else 'CONTINUOUS_RECOVERY_PASSED') if complete else 'FAILED'
    return {'status': outcome, 'image_id': receipt['image_id'], 'worker': item['State'],
            'restart_count': item['RestartCount'], 'result': result, 'active_case_result': active_result,
            'history_progress': history_progress,
            'live_enabled': False,
            'connected_health': 'UNVERIFIED', 'qualification_ready': False}


def advise_closed_files(directory, *, collector_only=False):
    """Hint only for stopped, disposable fixture files. Never reset cgroup counters."""
    advised = {}
    names = ('collector/collector.db',)
    if not collector_only:
        names += ('owner/options.db', 'owner/options.db.timings.db', 'owner/options.db.authority.db',
                  'dashboard/options.db', 'publication/options.db')
    for name in names:
        try:
            fd = os.open(directory / name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            try:
                info = os.fstat(fd)
                if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                    raise ValueError('REGULAR_FIXTURE_FILE_REQUIRED')
                os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
                advised[name] = {'advised_bytes': info.st_size}
            finally:
                os.close(fd)
        except FileNotFoundError:
            continue
        except OSError as exc:
            advised[name] = {'advice_errno': exc.errno}
    return advised


def worker():
    manifest = json.loads(Path('/workload/manifest.json').read_text())
    profiles(manifest.get('history_profile'), manifest.get('storage_profile'))
    siblings = {name: '/workload/' + name for name in CHECK_FILES}
    for name, path in {**siblings, **OVERLAYS}.items():
        if sha(Path(path)) != manifest['files'][name]:
            raise ValueError('RECOVERY_HARNESS_CHANGED')
    spec = importlib.util.spec_from_file_location('recovery_runner', OVERLAYS['runner.py'])
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    soak = runner.module('paper-soak')
    # Resolve the sampler from the pinned image before doing expensive work.
    # The isolated financial child exposes fixtures only in its own interpreter;
    # its sys.path does not make soak_memory importable in this parent.
    cgroup_memory = soak._memory.cgroup_memory
    checked = soak.validate(Path('/evidence/validation'), 335, 112)
    if checked['application_manifest_sha256'] != manifest['application_manifest_sha256']:
        raise ValueError('QUALIFIED_APPLICATION_CHANGED')
    result = {'status': 'RUNNING', 'cases': [], 'image_id': manifest['image_id'],
              'qualification_ready': False, 'provider_calls': False, 'live_enabled': False}
    output = Path('/evidence')
    try:
        if manifest.get('financial_history_profile') is not None:
            if (manifest['financial_history_profile'] != FINANCIAL_PROFILE
                    or set(manifest['financial_history_files']) != set(FINANCIAL_FILES)
                    or any(sha(Path('/opt/trade-bot') / name) != digest
                           for name, digest in manifest['financial_history_files'].items())):
                raise ValueError('FINANCIAL_HISTORY_HARNESS_CHANGED')
            result['active_case'] = 'FINANCIAL_HISTORY'
            result['preflight_memory'] = cgroup_memory()
            if not memory_passed(result['preflight_memory']):
                raise ValueError('PREFLIGHT_MEMORY_MARGIN_REQUIRED')
            # All setup and native activity share one container, one lifetime
            # peak and one deadline. No fixture builder survives into trading.
            deadline = time.monotonic() + FINANCIAL_TIMEOUT_SECONDS
            with (output / 'financial-history.log').open('x') as log:
                for action in ('seed', 'migrate_seeded', 'run_prepared'):
                    result['financial_phase'] = action
                    save(output / 'result.json', result)
                    bootstrap = ("import importlib.util;from pathlib import Path;"
                        "s=importlib.util.spec_from_file_location('proof','/opt/trade-bot/scripts/paper-soak-proof.py');"
                        "p=importlib.util.module_from_spec(s);s.loader.exec_module(p);p.fixture_imports();"
                        "import os;os.sched_setaffinity(0,sorted(os.sched_getaffinity(0))[:2]);"
                        f"from integrated_history_check import {action};{action}(Path('/evidence/financial-history'))")
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError('FINANCIAL_HISTORY_DEADLINE')
                    subprocess.run([sys.executable, '-I', '-W', 'error', '-c', bootstrap],
                        env={k: os.environ[k] for k in ('PATH', 'LANG', 'LC_ALL') if k in os.environ},
                        stdout=log, stderr=subprocess.STDOUT, check=True, timeout=remaining)
                    if action == 'seed':
                        result['seed_memory'] = cgroup_memory()
                        if not memory_passed(result['seed_memory']):
                            raise ValueError('SEED_MEMORY_MARGIN_REQUIRED')
                        if result['seed_memory']['peak_bytes'] < result['preflight_memory']['peak_bytes']:
                            raise ValueError('LIFETIME_MEMORY_PEAK_DECREASED')
                        # Only the collector stays closed for all three migrations.
                        result['seed_file_advice'] = advise_closed_files(
                            output / 'financial-history', collector_only=True)
                    elif action == 'migrate_seeded':
                        result['preparation_memory'] = cgroup_memory()
                        if not memory_passed(result['preparation_memory']):
                            raise ValueError('PREPARATION_MEMORY_MARGIN_REQUIRED')
                        if result['preparation_memory']['peak_bytes'] < result['seed_memory']['peak_bytes']:
                            raise ValueError('LIFETIME_MEMORY_PEAK_DECREASED')
                        result['preparation_file_advice'] = advise_closed_files(output / 'financial-history')
            # Process creation can consume time outside subprocess.run's timeout.
            if time.monotonic() >= deadline:
                raise TimeoutError('FINANCIAL_HISTORY_DEADLINE')
            result['financial_phase'] = 'verify'
            financial = json.loads((output / 'financial-history/integrated-result.json').read_text())
            for key in SETUP_SAMPLES:
                financial[key] = result[key]
            if financial.get('checkpoint_proof') != checkpoint_proof(output / 'financial-history'):
                raise ValueError('FINANCIAL_CHECKPOINT_CHANGED')
            financial['cgroup_memory'] = cgroup_memory()
            result['financial_history'] = financial
            save(output / 'result.json', result)
            if not memory_passed(financial['cgroup_memory']):
                raise ValueError('FINANCIAL_HISTORY_MEMORY_MARGIN_REQUIRED')
            if not financial_passed(financial):
                raise ValueError('FINANCIAL_HISTORY_COMPLETION_REQUIRED')
            result['financial_file_advice'] = advise_closed_files(output / 'financial-history')
            result['financial_phase'] = 'complete'
        for right, fault in [('CALL', 'CRASH_AFTER_ACCEPT'), ('PUT', 'LOST_ACK')]:
            result['active_case'] = right
            save(output / 'result.json', result)
            case = runner.run(output / right.lower(), right=right, fault=fault, continuous=True,
                              history_profile=manifest.get('history_profile'),
                              storage_profile=manifest.get('storage_profile'))
            if case['application_manifest_sha256'] != manifest['application_manifest_sha256']:
                raise ValueError('QUALIFIED_APPLICATION_CHANGED')
            protected = json.loads((output / right.lower() / 'protect.json').read_text())
            case['final'] = protected['history'][-1]
            case['final_accounting'] = protected['final_accounting']
            if manifest.get('storage_profile'):
                case['checkpoint_proof'] = checkpoint_proof(output / right.lower())
            case['cgroup_memory'] = cgroup_memory()
            result['cases'].append(case)
            save(output / 'result.json', result)
            if manifest.get('financial_history_profile') is not None and not memory_passed(case['cgroup_memory']):
                raise ValueError('RECOVERY_MEMORY_MARGIN_REQUIRED')
            if right == 'CALL':
                case['file_advice'] = advise_closed_files(output / 'call')
        result.update(status='HISTORY_RECOVERY_PASSED' if manifest.get('history_profile') else 'CONTINUOUS_RECOVERY_PASSED', active_case=None)
        if not passed(result, manifest):
            raise ValueError('RECOVERY_COMPLETION_EVIDENCE_REQUIRED')
    except BaseException as exc:
        result.update(status='FAILED', error_class=type(exc).__name__)
        if isinstance(exc, (ValueError, TimeoutError)) and re.fullmatch('[A-Z_]{1,80}', str(exc)):
            result['reason'] = str(exc)
        result['failure_memory'] = cgroup_memory()
        raise
    finally:
        save(output / 'result.json', result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    launch = sub.add_parser('start')
    launch.add_argument('--evidence', type=Path)
    launch.add_argument('--checkout', type=Path, required=True)
    launch.add_argument('--history-profile', choices=(HISTORY_PROFILE,))
    launch.add_argument('--storage-profile', choices=(STORAGE_PROFILE,))
    launch.add_argument('--runtime-checkout', type=Path)
    launch.add_argument('--image-id')
    sub.add_parser('status').add_argument('--evidence', type=Path, required=True)
    sub.add_parser('worker')
    args = parser.parse_args()
    os.umask(0o077)
    if args.operation == 'worker':
        signal.alarm(WORKER_TIMEOUT_SECONDS)
        result = worker()
    else:
        result = start(args.evidence, args.checkout, history_profile=args.history_profile,
                       storage_profile=args.storage_profile,
                       runtime_checkout=args.runtime_checkout, image_id=args.image_id) if args.operation == 'start' else status(args.evidence)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['status'] in {'STARTED', 'RUNNING', 'CONTINUOUS_RECOVERY_PASSED', 'HISTORY_RECOVERY_PASSED'} else 1)
