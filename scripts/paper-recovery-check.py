#!/usr/bin/env python3
"""Run continuous CALL/PUT recovery checks against the already qualified image.

Two explicitly hashed, read-only test files extend the diagnostic harness only.
Application code, dependencies, image, original accounts and entry proofs remain
unchanged. This is a bounded recovery check, not endurance or release approval.
"""

import argparse
import fcntl
import hashlib
import importlib.util
import json
import os
import re
import signal
import tempfile
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OVERLAYS = {'runner.py': '/opt/trade-bot/scripts/paper-lifecycle-check.py',
            'workload.py': '/opt/trade-bot/tests/continuous_lifecycle.py'}
COMMAND = ['-I', '-W', 'error', '/workload/check.py', 'worker']
STORED_FILES = {'check.py', 'runner.py', 'workload.py', 'paper-soak-host.py', 'paper-resources.py', 'paper-artifact.py'}


def module(name):
    spec = importlib.util.spec_from_file_location(name.replace('-', '_'), Path(__file__).with_name(name + '.py'))
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n')
    temporary.replace(path)


def mounts(output):
    return {str(output / 'data'): ('/evidence', True),
            str(output / 'check.py'): ('/workload/check.py', False),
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


def start(evidence, checkout):
    host = module('paper-soak-host')
    if os.geteuid() != 0:
        raise ValueError('ROOT_HOST_OPERATOR_REQUIRED')
    evidence, checkout = evidence.resolve(strict=True), checkout.resolve(strict=True)
    with host.LOCK.open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        prior = json.loads((evidence / 'host.json').read_text())
        if (prior.get('version') != 'paper-soak-host-v4' or prior.get('artifact_kind') != host.artifact.KIND
                or prior.get('resources') != host.resources.limits(host.resources.PAPER)
                or host.status(evidence)['status'] != 'ENTRY_SERIES_PASSED'):
            raise ValueError('VERIFIED_RUNTIME_SERIES_REQUIRED')
        host.bound_manifest(evidence, prior)
        host.inspect_image(prior)
        if host.command(['git', '-C', str(ROOT), 'status', '--porcelain']):
            raise ValueError('CLEAN_RECOVERY_HARNESS_REQUIRED')
        host.idle(checkout)
        capacity = host.resources.require_capacity(host.resources.PAPER)
        output = Path(tempfile.mkdtemp(prefix='trade-bot-recovery-check-', dir=host.EVIDENCE))
        (output / 'data').mkdir(mode=0o700)
        files = {'check.py': Path(__file__), 'runner.py': ROOT / 'scripts/paper-lifecycle-check.py',
                 'workload.py': ROOT / 'tests/continuous_lifecycle.py'}
        files.update({name + '.py': Path(__file__).with_name(name + '.py')
                      for name in ('paper-soak-host', 'paper-resources', 'paper-artifact')})
        for name, source in files.items():
            (output / name).write_bytes(source.read_bytes())
        manifest = {'version': 'paper-continuous-host-v1', 'image_id': prior['image_id'],
                    'release': prior['release'], 'application_manifest_sha256': prior['application_manifest_sha256'],
                    'resources': prior['resources'], 'files': {name: sha(output / name) for name in files},
                    'source_qualification': str(evidence), 'application_overlay': False,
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
            'scope': 'Continuous recovery workload only; daily PAPER is not resumed', 'live_enabled': False}


def passed(result, manifest):
    try:
        cases = result['cases']
        if result['status'] != 'CONTINUOUS_RECOVERY_PASSED' or len(cases) != 2:
            return False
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
                    or [p['exit_code'] for p in case['phases']] != [86, 87, 0]
                    or [p['phase'] for p in case['phases']] != ['trade', 'recover', 'protect']
                    or memory['status'] != 'OBSERVED' or memory['max_bytes'] != 2 * 1024**3
                    or memory['events']['oom'] != 0 or memory['events']['oom_kill'] != 0):
                return False
        return True
    except (KeyError, TypeError, ValueError, InvalidOperation):
        return False


def status(output):
    host = module('paper-soak-host')
    output = output.resolve(strict=True)
    receipt = json.loads((output / 'host.json').read_text())
    manifest = json.loads((output / 'manifest.json').read_text())
    if (receipt['version'] != 'paper-continuous-host-v1' or set(receipt['files']) != STORED_FILES
            or receipt['harness_overlay'] != OVERLAYS or sha(output / 'manifest.json') != receipt['manifest_sha256']
            or any(receipt.get(key) != value for key, value in manifest.items())
            or any(sha(output / name) != value for name, value in receipt['files'].items())):
        raise ValueError('RECOVERY_HARNESS_CHANGED')
    item, = json.loads(host.command(['docker', 'container', 'inspect', receipt['container_id']]))
    if not isolation(host, item, receipt, output):
        raise ValueError('RECOVERY_CONTAINER_ISOLATION_CHANGED')
    result = host.load_optional(output / 'data/result.json')
    outcome = 'RUNNING' if item['State']['Running'] else 'INCOMPLETE'
    if item['State']['Status'] == 'exited':
        complete = (item['State']['ExitCode'] == 0 and not item['State']['OOMKilled'] and item['RestartCount'] == 0
                    and passed(result, receipt))
        outcome = 'CONTINUOUS_RECOVERY_PASSED' if complete else 'FAILED'
    return {'status': outcome, 'image_id': receipt['image_id'], 'worker': item['State'],
            'restart_count': item['RestartCount'], 'result': result, 'live_enabled': False,
            'connected_health': 'UNVERIFIED', 'qualification_ready': False}


def worker():
    manifest = json.loads(Path('/workload/manifest.json').read_text())
    for name, path in {'check.py': '/workload/check.py', **OVERLAYS}.items():
        if sha(Path(path)) != manifest['files'][name]:
            raise ValueError('RECOVERY_HARNESS_CHANGED')
    spec = importlib.util.spec_from_file_location('recovery_runner', OVERLAYS['runner.py'])
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    checked = runner.module('paper-soak').validate(Path('/evidence/validation'), 335, 112)
    if checked['application_manifest_sha256'] != manifest['application_manifest_sha256']:
        raise ValueError('QUALIFIED_APPLICATION_CHANGED')
    result = {'status': 'RUNNING', 'cases': [], 'image_id': manifest['image_id'],
              'qualification_ready': False, 'provider_calls': False, 'live_enabled': False}
    output = Path('/evidence')
    try:
        for right, fault in [('CALL', 'CRASH_AFTER_ACCEPT'), ('PUT', 'LOST_ACK')]:
            result['active_case'] = right
            save(output / 'result.json', result)
            case = runner.run(output / right.lower(), right=right, fault=fault, continuous=True)
            if case['application_manifest_sha256'] != manifest['application_manifest_sha256']:
                raise ValueError('QUALIFIED_APPLICATION_CHANGED')
            protected = json.loads((output / right.lower() / 'protect.json').read_text())
            case['final'] = protected['history'][-1]
            case['final_accounting'] = protected['final_accounting']
            from soak_memory import cgroup_memory
            case['cgroup_memory'] = cgroup_memory()
            result['cases'].append(case)
            save(output / 'result.json', result)
        result.update(status='CONTINUOUS_RECOVERY_PASSED', active_case=None)
        if not passed(result, manifest):
            raise ValueError('RECOVERY_COMPLETION_EVIDENCE_REQUIRED')
    except BaseException as exc:
        result.update(status='FAILED', error_class=type(exc).__name__)
        raise
    finally:
        save(output / 'result.json', result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='operation', required=True)
    launch = sub.add_parser('start')
    launch.add_argument('--evidence', type=Path, required=True)
    launch.add_argument('--checkout', type=Path, required=True)
    sub.add_parser('status').add_argument('--evidence', type=Path, required=True)
    sub.add_parser('worker')
    args = parser.parse_args()
    os.umask(0o077)
    if args.operation == 'worker':
        signal.alarm(1800)  # Independent container-lifetime bound after SSH disconnect.
        result = worker()
    else:
        result = start(args.evidence, args.checkout) if args.operation == 'start' else status(args.evidence)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result['status'] in {'STARTED', 'RUNNING', 'CONTINUOUS_RECOVERY_PASSED'} else 1)
