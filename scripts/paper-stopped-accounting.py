"""Recover stopped R3 through the mounted verifier after the recorded cold-cost interruption."""

import fcntl
import importlib.util
import json
import subprocess
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('verifier_check', ROOT / 'scripts/paper-verifier-check.py')
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)
host, gate = check.host, check.follow.gate
read = host.harness_module().read
FAILURES = (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError)


def inspect(container):
    item, = json.loads(host.command(['docker', 'container', 'inspect', container]))
    return item


def probe(output, receipt, window, folder, result):
    # This v4 image already uses the isolated Python entrypoint. Replace only
    # its arguments and the writable evidence bind. Never mount new code.
    name = receipt['name'] + '-accounting-' + uuid.uuid4().hex[:8]
    args = host.create_args(name, receipt['release'], receipt['image_id'], output / 'data',
                            profile='duration', resource_profile=receipt['resources']['profile'],
                            activity_profile=receipt['activity_profile'], manifest=output / 'manifest.json',
                            artifact_kind=receipt['artifact_kind'], harness=receipt['harness'])
    args = args[:args.index(receipt['image_id']) + 1]
    bind = f"type=bind,src={output / 'data'},dst=/evidence"
    args[args.index(bind)] = bind + ',readonly'
    code = read(ROOT / 'scripts/paper-accounting-probe.py').decode()
    cli = ['-I', '-W', 'error', '-c', code, window['start'], window['end']]
    container = host.command([*args, *cli])
    link = dict(receipt, name=name, container_id=container)
    if not host.isolation_matches(inspect(container), link, verification=cli):
        raise ValueError('PROBE_ISOLATION')
    log = folder / 'probe.log'
    result['step'] = 'ACTIVITY_PROBE'
    with log.open('xb') as stream:
        try:
            client = subprocess.run(['docker', 'start', '-a', container], stdout=stream,
                                    stderr=subprocess.STDOUT, timeout=60, check=False)
        except (OSError, subprocess.SubprocessError, KeyboardInterrupt):
            host.command(['docker', 'stop', '--time', '1', container])
            raise
    item = inspect(container)
    state = item['State']
    if (client.returncode or state['Status'] != 'exited' or state['Running'] or state['ExitCode']
            or state['OOMKilled'] or state['Error'] or item['RestartCount']
            or not host.isolation_matches(item, link, verification=cli)):
        result['probe_failure'] = check.log_summary(read(log))
        raise ValueError('PROBE_FAILED')
    return json.loads(read(log))


def require_match(sample, expected, result):
    first = sample['first']
    result['first'] = first
    if 'warm_diagnostic_only' in sample:
        result['warm_diagnostic_only'] = sample['warm_diagnostic_only']
    result['activity_matches'] = host.digest(sample.get('activity')) == host.digest(expected)
    if (set(sample) != {'first', 'activity'} or not result['activity_matches']
            or expected['status'] != 'VERIFIED' or expected['completed_round_trips'] != 6
            or any(type(first.get(k)) is not int for k in ('calls', 'positions', 'fills'))
            or first.get('calls') != 1 or first.get('verified') is not True or first.get('status') != 'OK'
            or first.get('positions') != 0 or first.get('fills') != 12 or first.get('same_file') is not True
            or 'handled' in first or 'failure' in first):
        raise ValueError('FIRST_RECONSTRUCTION_REQUIRED')


def preflight(pin, expected, prior, output, result):
    result['step'] = 'ORIGINAL_FOLLOW'
    follow = json.loads(read(prior / 'follow.json'))
    if (any(follow.get(k) != v for k, v in pin.items() if k not in ('source', 'evidence_directory', 'current'))
            or any(k in follow for k in ('release_evidence', 'provider_unit'))
            or (output / 'qualification.json').exists() or (output / 'qualification.json').is_symlink()):
        raise ValueError('ORIGINAL_FAILED_R3_REQUIRED')
    result['step'] = 'ORIGINAL_DIAGNOSIS'
    measured = {}
    check.diagnose(pin, measured)
    if measured != {k: v for k, v in expected.items() if k not in ('scope', 'qualified')}:
        raise ValueError('ORIGINAL_DIAGNOSIS_CHANGED')
    result['step'] = 'PREDECESSORS'
    check.follow.check_successor(prior, follow, True)
    receipt = json.loads(read(output / 'host.json'))
    links = receipt['duration_prerequisites']
    if (receipt['checkout'] != pin['checkout'] or links['candidate'] != pin['candidate_evidence']
            or links['reporting'] != pin['reporting_evidence']):
        raise ValueError('ORIGINAL_LINKS_REQUIRED')
    result['step'] = 'PREREQUISITES'
    host.verify_duration_prerequisites(receipt)
    result['step'] = 'IDLE_AND_CAPACITY'
    host.idle(Path(pin['checkout']))
    host.resources.require_capacity(host.resources.PAPER)
    result['step'] = 'STOPPED_RUNTIME'
    artifact = gate.recovery.pinned_runtime(host, Path(pin['runtime_checkout']), pin['image_id'])
    if any(receipt[k] != artifact[k] for k in gate.IDENTITY):
        raise ValueError('RUNTIME_CHANGED')
    return receipt


def interrupted(prior, evidence):
    """The warm comparison is evidence of the problem only, never a receipt."""
    folder = prior / 'stopped-accounting-v1'
    original = json.loads(read(folder / 'result.json'))
    sample = json.loads(read(folder / 'probe.log'))
    if (host.digest(original) != host.digest(evidence)
            or host.digest(sample) != host.digest({k: evidence[k] for k in ('first', 'warm_diagnostic_only')})):
        raise ValueError('ORIGINAL_COST_INTERRUPT_REQUIRED')


def failure_log(raw):
    summary = check.log_summary(raw, cost_audit=True)
    for line in raw.splitlines():
        if line.startswith(b'COST_AUDIT '):
            numbers = json.loads(line[len(b'COST_AUDIT '):])
            summary['measurements'] = {k: numbers[k] for k in ('calls', 'audit_seconds', 'report_seconds')
                                       if type(numbers.get(k)) in (int, float) and 0 <= numbers[k] <= 2000}
    return summary


def run(pin, expected, prior, output, folder, result, after_interrupt):
    result['step'] = 'SOAK_LOCK'
    with host.LOCK.open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        receipt = preflight(pin, expected, prior, output, result)
        if after_interrupt is not None:
            result['step'] = 'PRIOR_COST_INTERRUPT'
            interrupted(prior, after_interrupt)
        result['step'] = 'SOURCE_PINS'
        before = host.source_pins(output, receipt)
        worker = host.worker_identity(inspect(receipt['container_id']))
        progress = json.loads(read(output / 'data/run/progress.json'))
        folder.mkdir(mode=0o700)
        result['claimed'] = True
        if after_interrupt is None:
            sample = probe(output, receipt, progress['terminal']['window'], folder, result)
            result['step'] = 'ACCOUNTING'
            require_match(sample, pin['current']['progress']['activity_evidence'], result)
        logs = set(output.glob('*-verify-*.log'))
    # qualify takes its own exclusive soak lock and rechecks isolation, worker,
    # prerequisites, activity, terminal evidence and all source pins.
    result['step'] = 'COST_AUDIT_AND_VERIFIER'
    host.save(folder / 'observation.json', result)
    try:
        verified = host.qualify(output, stopped_inputs=(receipt, worker, before))
    except FAILURES:
        new = set(output.glob('*-verify-*.log')) - logs
        if len(new) == 1:
            result['verifier_log'] = failure_log(read(new.pop()))
        raise
    if verified.get('status') != 'PASSED':
        raise ValueError('STOPPED_PROOF_REQUIRED')
    result['step'] = 'DURATION_RECHECK'
    result['standard_verifier'] = 'PASSED'
    qualification = json.loads(read(output / 'qualification.json'))
    trial, = qualification['trials']
    audit = dict(trial['cost_audit'])
    source = read(ROOT / 'scripts/paper-cost-audit.py')
    audit.pop('verifier_sha256')
    checked = host.checked_cost_audit(audit, pin['current']['progress']['activity_evidence'], source)
    if trial['cost_audit'] != checked or trial['activity_evidence'] != progress['activity_evidence']:
        raise ValueError('COST_AUDIT_SOURCE_MISMATCH')
    result['cost_audit'] = checked
    proof = gate.duration_evidence(output, Path(pin['runtime_checkout']), pin['image_id'], allow_qualification=False)
    gate.matching(pin, proof['artifact'])
    if (any(proof[k] != pin[k] for k in ('candidate_evidence', 'reporting_evidence', 'duration_evidence'))
            or before != qualification['sources'] or worker != qualification['worker']
            or host.digest(qualification) != proof['duration_qualification_sha256']
            or check.follow.verified_reader(progress) != expected['reader']):
        raise ValueError('ORIGINAL_EVIDENCE_REQUIRED')
    result.update(step='COMPLETE', duration='DURATION_VERIFIED',
                  duration_qualification_sha256=proof['duration_qualification_sha256'])


def once(pin, expected, *, after_interrupt=None):
    prior, output = Path(pin['evidence_directory']), Path(pin['duration_evidence'])
    folder = prior / ('stopped-accounting-v1' if after_interrupt is None else 'stopped-cost-audit-v1')
    result = {'scope': 'R3_STOPPED_OFFLINE_ONLY', 'duration': 'UNVERIFIED',
              'step': 'LOCKS', 'live_enabled': False, 'full_release_qualified': False}
    try:
        with (prior / 'controller.lock').open('rb') as controller, gate.locked():
            fcntl.flock(controller, fcntl.LOCK_EX | fcntl.LOCK_NB)
            result['step'] = 'CLAIM'
            if folder.exists():
                return dict(json.loads(read(folder / 'result.json')), historical=True)
            try:
                run(pin, expected, prior, output, folder, result, after_interrupt)
            except FAILURES as error:
                result['stopped'] = type(error).__name__
            if result.get('claimed'):
                host.save(folder / 'result.json', result)
    except FAILURES as error:
        result['stopped'] = type(error).__name__
    return result


if __name__ == '__main__':
    response = once(json.loads(read(ROOT / 'docs/PAPER_DURATION_R3_HOST_20261219.json')),
                    json.loads(read(ROOT / 'docs/PAPER_DURATION_R3_VERIFIER_HOST_20261220.json')),
                    after_interrupt=json.loads(read(ROOT / 'docs/PAPER_STOPPED_ACCOUNTING_HOST_20261220.json')))
    print(json.dumps(response, indent=2))
    raise SystemExit(int('stopped' in response))
