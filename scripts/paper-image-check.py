#!/usr/bin/env python3
"""Validate an unchanged production image with its separately pinned host helpers.

The bounded child imports installed production code and exercises CLI parsers,
including the reporting consumer, without fixtures, accounts or credentials.
It uses the connected launcher's explicit UID 0, not the image's default UID.
This is compatibility evidence, not lifecycle, market or deployment acceptance.
"""
import argparse
import fcntl
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODULES = ('app.robinhood.cli', 'app.mixed.connected_runtime', 'app.mixed.daily_plan',
           'app.mixed.dashboard_snapshot', 'app.options.read_cli', 'app.options.process')
LABEL = 'trade-bot.paper-image-check-v1'


def module(name, root=ROOT):
    spec = importlib.util.spec_from_file_location(name.replace('-', '_'), root / 'scripts' / (name + '.py'))
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def file_hash(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError('REGULAR_IMAGE_CHECK_INPUT_REQUIRED')
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(root):
    artifact = module('paper-artifact')
    harness = module('paper-soak-harness')
    return harness.inventory(root, artifact.BUILD_INPUTS)


def helper_binding(root, release):
    files = inventory(root)
    return {'helper_release': release,
            'fixed_inputs_sha256': digest({k: v for k, v in files.items()
                                         if not k.startswith(('scripts/', 'tests/'))}),
            # Includes the transitive host-checker/install dependency closure.
            # No copied script may change independently of this receipt.
            'files': {name: value for name, value in files.items() if name.startswith('scripts/')}}


def fixed_inputs(root):
    return digest({k: v for k, v in inventory(root).items()
                   if not k.startswith(('scripts/', 'tests/'))})


def clean_release(root):
    def git(*args):
        return subprocess.run(['git', '-C', str(root), *args], check=True, text=True,
                              capture_output=True, timeout=25).stdout.strip()
    release = git('rev-parse', 'HEAD')
    if git('status', '--porcelain') or not re.fullmatch('[a-f0-9]{40}', release):
        raise ValueError('CLEAN_PINNED_IMAGE_CHECK_CHECKOUT_REQUIRED')
    return release


def child(contract, helper, runtime):
    """Only production dependencies; isolated children never load test helpers."""
    if not sys.flags.isolated or importlib.util.find_spec('pytest') is not None:
        raise ValueError('ISOLATED_PRODUCTION_IMPORTS_REQUIRED')
    import app

    installed = Path(app.__file__).resolve().parent
    if installed.is_relative_to(runtime) or installed.is_relative_to(helper):
        raise ValueError('NONEDITABLE_INSTALLED_PACKAGE_REQUIRED')
    artifact = module('paper-artifact', helper)
    if artifact.inputs(runtime) != contract['artifact_inputs_sha256']:
        raise ValueError('ORIGINAL_RUNTIME_INPUTS_CHANGED')
    if helper_binding(helper, contract['helper_release']) != contract['helper_binding']:
        raise ValueError('PRODUCTION_HELPERS_CHANGED')
    manifest = {}
    for path in sorted((runtime / 'app').rglob('*')):
        if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc':
            relative = str(path.relative_to(runtime / 'app'))
            if path.read_bytes() != (installed / relative).read_bytes():
                raise ValueError('SOURCE_INSTALL_MISMATCH')
            manifest[relative] = file_hash(path)
    application = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
    if application != contract['application_manifest_sha256']:
        raise ValueError('APPLICATION_MANIFEST_CHANGED')
    pins = [line.split('==') for line in (runtime / 'requirements-runtime.lock').read_text().splitlines()
            if line and not line.startswith('#')]
    if any(importlib.metadata.version(name) != version for name, version in pins):
        raise ValueError('RUNTIME_PIN_MISMATCH')
    for name in MODULES:
        importlib.import_module(name)
    # Actual production consumers import their dependencies and parse their CLI.
    # --help exits before root checks, filesystem state, credentials or transports.
    commands = [['-m', 'app.robinhood.cli', '--help'],
                ['-m', 'app.mixed.connected_runtime', '--help'],
                ['-m', 'app.options.read_cli', '--help']]
    commands += [[str(helper / 'scripts' / name), '--help'] for name in
                 ('paper-session-report.py', 'paper-daily.py', 'connected-session-host.py',
                  'connected-dashboard-host.py')]
    commands.append(['-c', ("import app,importlib.util,sys;assert sys.flags.isolated;"
                           "assert importlib.util.find_spec('pytest') is None")])
    for args in commands:
        subprocess.run([sys.executable, '-I', '-W', 'error', *args], check=True,
                       capture_output=True, text=True, timeout=10, cwd=runtime)
    return {'status': 'PRODUCTION_IMPORTS_PASSED', 'binding_sha256': digest(contract),
            'application_manifest_sha256': application, 'application_files': len(manifest),
            'runtime_pins': len(pins), 'cli_checks': len(commands) - 1,
            'native_isolated_child': True, 'fixture_dependencies_visible': False,
            'account_modified': False, 'provider_calls': False, 'live_enabled': False}


def mounts(output):
    return [{'Type': 'bind', 'Source': str(output / source), 'Destination': target, 'RW': False}
            for source, target in (('helper', '/helper'), ('contract.json', '/contract.json'))]


def create_args(output, contract, resources):
    return ['docker', 'create', '--name', output.name, '--label', LABEL + '=true',
            '--network', 'none', '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
            '--user', '0:0', '--init', '--cpus', str(resources['cpus']),
            '--memory', str(resources['memory_bytes']), '--memory-swap', str(resources['memory_swap_bytes']),
            '--pids-limit', str(resources['pids_limit']), '--restart', 'no',
            '--tmpfs', '/tmp:rw,nosuid,nodev,noexec,size=268435456', '-e', 'TRADER_LIVE_ENABLED=false',
            *[part for bind in mounts(output) for part in
              ('--mount', f"type=bind,src={bind['Source']},dst={bind['Destination']},readonly")],
            '--entrypoint', 'python', contract['image_id'], '-I', '-W', 'error',
            '/helper/scripts/paper-image-check.py', 'child', '--contract', '/contract.json',
            '--helper', '/helper', '--runtime', '/opt/trade-bot']


def worker_matches(item, output, record):
    config, host = item.get('Config', {}), item.get('HostConfig', {})
    limits = record['resources']
    expected = {'NetworkMode': 'none', 'ReadonlyRootfs': True, 'Privileged': False, 'Init': True,
                'NanoCpus': limits['cpus'] * 10**9, 'Memory': limits['memory_bytes'],
                'MemorySwap': limits['memory_swap_bytes'], 'PidsLimit': limits['pids_limit']}
    binds = [{k: b.get(k) for k in ('Type', 'Source', 'Destination', 'RW')} for b in item.get('Mounts', [])]
    expected_command = create_args(output, record['contract'], limits)
    command = expected_command[expected_command.index(record['image_id']) + 1:]
    return (item.get('Id') == record['container_id'] and item.get('Image') == record['image_id']
            and config.get('User') == '0:0' and config.get('Entrypoint') == ['python']
            and config.get('Cmd') == command and config.get('WorkingDir') == '/opt/trade-bot'
            and (config.get('Labels') or {}).get(LABEL) == 'true'
            and 'TRADER_LIVE_ENABLED=false' in config.get('Env', [])
            and all(host.get(k) == v for k, v in expected.items())
            and host.get('RestartPolicy', {}).get('Name') == 'no'
            and host.get('CapDrop') == ['ALL'] and not host.get('CapAdd')
            and host.get('SecurityOpt') in (['no-new-privileges'], ['no-new-privileges:true'])
            and host.get('Tmpfs') == {'/tmp': 'rw,nosuid,nodev,noexec,size=268435456'}
            and sorted(binds, key=lambda b: b['Destination']) == sorted(mounts(output), key=lambda b: b['Destination']))


def verify(evidence, helper_root, runtime_root=None):
    output = Path(evidence).resolve(strict=True)
    host = module('paper-soak-host')
    record = json.loads((output / 'check.json').read_text())
    contract = record['contract']
    if (record.get('version') != 'paper-image-check-v1' or record.get('status') != 'IMAGE_CHECK_PASSED'
            or record.get('evidence_directory') != str(output)
            or json.loads((output / 'contract.json').read_text()) != contract
            or any(record.get(k) != contract.get(k) for k in
                   ('release', 'helper_release', 'image_id', 'application_manifest_sha256',
                    'artifact_inputs_sha256', 'helper_binding'))
            or record['resources'] != host.resources.limits(host.resources.PAPER)
            or helper_binding(helper_root, clean_release(helper_root)) != contract['helper_binding']
            or helper_binding(output / 'helper', contract['helper_release']) != contract['helper_binding']):
        raise ValueError('MATCHING_IMAGE_SMOKE_REQUIRED')
    if runtime_root is not None and (clean_release(runtime_root) != contract['release']
            or host.artifact.inputs(runtime_root) != contract['artifact_inputs_sha256']):
        raise ValueError('IMAGE_CHECK_RUNTIME_CHANGED')
    source = Path(record['source_qualification'])
    qualification = json.loads((source / 'host.json').read_text())
    if (digest(qualification) != record['source_qualification_sha256']
            or host.status(source)['status'] != 'ENTRY_SERIES_PASSED'
            or any(qualification.get(k) != contract[k] for k in
                   ('release', 'image_id', 'application_manifest_sha256', 'artifact_inputs_sha256'))):
        raise ValueError('IMAGE_CHECK_QUALIFICATION_CHANGED')
    host.bound_manifest(source, qualification)
    host.inspect_image(qualification)
    item, = json.loads(host.command(['docker', 'container', 'inspect', record['container_id']]))
    state = item.get('State', {})
    result = json.loads((output / 'result.json').read_text())
    if (not worker_matches(item, output, record) or state.get('Status') != 'exited'
            or state.get('ExitCode') != 0 or state.get('Running') is not False
            or state.get('OOMKilled') is not False or item.get('RestartCount') != 0
            or result != record['result'] or result.get('binding_sha256') != digest(contract)
            or result.get('status') != 'PRODUCTION_IMPORTS_PASSED'
            or result.get('application_manifest_sha256') != contract['application_manifest_sha256']
            or result.get('fixture_dependencies_visible') is not False
            or result.get('native_isolated_child') is not True or result.get('cli_checks') != 7
            or type(result.get('application_files')) is not int or result['application_files'] <= 0
            or type(result.get('runtime_pins')) is not int or result['runtime_pins'] <= 0
            or result.get('account_modified') is not False or result.get('provider_calls') is not False
            or result.get('live_enabled') is not False):
        raise ValueError('STOPPED_IMAGE_SMOKE_REQUIRED')
    return record


def start(qualification, runtime_root, checkout):
    host = module('paper-soak-host')
    if os.geteuid() != 0:
        raise ValueError('ROOT_HOST_OPERATOR_REQUIRED')
    source, runtime_root, checkout = (Path(p).resolve(strict=True) for p in (qualification, runtime_root, checkout))
    helper_release, release = clean_release(ROOT), clean_release(runtime_root)
    binding = helper_binding(ROOT, helper_release)
    if binding['fixed_inputs_sha256'] != fixed_inputs(runtime_root):
        raise ValueError('HELPER_RUNTIME_OR_DEPENDENCIES_CHANGED')
    with host.LOCK.open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        receipt = json.loads((source / 'host.json').read_text())
        if (receipt.get('version') != 'paper-soak-host-v4' or receipt.get('profile') != 'entry-repeat'
                or receipt.get('artifact_kind') != host.artifact.KIND or receipt.get('release') != release
                or receipt.get('artifact_inputs_sha256') != host.artifact.inputs(runtime_root)
                or receipt.get('resources') != host.resources.limits(host.resources.PAPER)
                or host.status(source)['status'] != 'ENTRY_SERIES_PASSED'):
            raise ValueError('VERIFIED_MATCHING_RUNTIME_SERIES_REQUIRED')
        host.bound_manifest(source, receipt)
        host.inspect_image(receipt)
        host.idle(checkout)
        host.resources.require_capacity(host.resources.PAPER)
        output = Path(tempfile.mkdtemp(prefix='trade-bot-image-check-', dir=host.EVIDENCE))
        helper = output / 'helper'
        helper.mkdir(mode=0o700)
        for name in host.artifact.BUILD_INPUTS:
            original, destination = ROOT / name, helper / name
            if original.is_dir():
                shutil.copytree(original, destination, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
            else:
                shutil.copyfile(original, destination)
        if helper_binding(helper, helper_release) != binding:
            raise ValueError('HELPER_COPY_CHANGED')
        contract = {k: receipt[k] for k in ('release', 'image_id', 'application_manifest_sha256', 'artifact_inputs_sha256')}
        contract.update(helper_release=helper_release, helper_binding=binding)
        host.save(output / 'contract.json', contract)
        record = {'version': 'paper-image-check-v1', 'status': 'RUNNING', **contract,
                  'contract': contract, 'evidence_directory': str(output), 'resources': receipt['resources'],
                  'source_qualification': str(source), 'source_qualification_sha256': digest(receipt),
                  'live_enabled': False, 'account_modified': False, 'provider_calls': False}
        host.save(output / 'check.json', record)
        container = None
        try:
            container = host.command(create_args(output, contract, receipt['resources']))
            if not re.fullmatch('[a-f0-9]{64}', container):
                raise ValueError('NEW_CONTAINER_ID_REQUIRED')
            record['container_id'] = container
            host.save(output / 'check.json', record)
            completed = subprocess.run(['docker', 'start', '--attach', container], capture_output=True,
                                       text=True, timeout=90, check=False)
            (output / 'worker.log').write_text(completed.stderr[-16384:])
            result = json.loads(completed.stdout) if len(completed.stdout) <= 65536 else {}
            record['result'] = result
            host.save(output / 'result.json', result)
            if completed.returncode:
                raise ValueError('IMAGE_SMOKE_CHILD_FAILED')
            record['status'] = 'IMAGE_CHECK_PASSED'
            host.save(output / 'check.json', record)
            verify(output, ROOT, runtime_root)
        except BaseException as exc:
            record.update(status='FAILED', error_class=type(exc).__name__)
            raise
        finally:
            if container and re.fullmatch('[a-f0-9]{64}', container):
                subprocess.run(['docker', 'stop', '--time', '5', container],
                               capture_output=True, timeout=15, check=False)
            host.save(output / 'check.json', record)
        return record


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('operation', choices=('start', 'verify', 'child'))
    for name in ('qualification', 'runtime-checkout', 'checkout', 'evidence', 'contract', 'helper', 'runtime'):
        p.add_argument('--' + name, type=Path)
    args = p.parse_args()
    if args.operation == 'child':
        result = child(json.loads(args.contract.read_text()), args.helper, args.runtime)
    elif args.operation == 'verify':
        result = verify(args.evidence, ROOT, args.runtime_checkout)
    else:
        result = start(args.qualification, args.runtime_checkout, args.checkout)
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
