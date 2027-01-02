"""Read the original R3 verifier log, container states and sealed file digests. No qualification."""

import fcntl
import hashlib
import importlib.util
import json
import re
import subprocess
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('follow', ROOT / 'scripts/paper-follow.py')
follow = importlib.util.module_from_spec(spec)
spec.loader.exec_module(follow)
host = follow.host

# Do not return exception messages, arbitrary file names, Docker errors or source lines.
CAUSES = {'interrupted': 'SQLITE_INTERRUPT', 'database is locked': 'SQLITE_BUSY',
          'attempt to write a readonly database': 'SQLITE_READONLY',
          'database or disk is full': 'SQLITE_FULL', 'unable to open database file': 'SQLITE_CANTOPEN',
          'disk I/O error': 'SQLITE_IOERR', 'Checkpoint deadline exceeded': 'CHECKPOINT_DEADLINE',
          'Database identity/deadline changed': 'OBSERVER_IDENTITY_OR_DEADLINE'}
ERRORS = {'ValueError', 'TypeError', 'KeyError', 'AssertionError', 'TimeoutError', 'MemoryError',
          'RuntimeError', 'ImportError', 'ModuleNotFoundError', 'FileNotFoundError', 'PermissionError',
          'OSError', 'OperationalError', 'DatabaseError', 'IntegrityError', 'JSONDecodeError',
          'ResourceWarning', 'DeprecationWarning'}


def log_summary(raw, *, cost_audit=False):
    # Only literal error codes and source locations from this pinned checkout.
    files = ('scripts/paper-soak-proof.py', 'scripts/paper-terminal-evidence.py',
             'scripts/paper-soak-host.py', 'scripts/paper-soak-harness.py')
    if cost_audit:
        files += ('scripts/paper-cost-audit.py',)
    codes = set()
    for path in files:
        codes.update(re.findall(r"raise ValueError\('([A-Z0-9_]+)'\)", (ROOT / path).read_text()))
    frames, errors = [], []
    for line in raw.decode('utf-8', errors='replace').splitlines():
        match = re.match(r'  File ".*?/(scripts|app|tests)/([\w/-]{1,180}\.py)", line ([0-9]{1,6})\b', line)
        if match:
            path = match[1] + '/' + match[2]
            if path in files or (ROOT / path).is_file():
                frames.append({'file': path, 'line': int(match[3])})
        kind, _, message = line.partition(': ')
        name = kind.rsplit('.', 1)[-1]
        if name in ERRORS:
            cause = message if message in codes else CAUSES.get(message, 'UNCLASSIFIED')
            errors.append({'exception': name, 'cause': cause})
    return {'bytes': len(raw), 'frames': frames[-10:], 'errors': errors[-3:],
            'printed_receipt': b'"status": "TERMINAL_TIMING_VERIFIED"' in raw}


def verifier_info(output, receipt, terminal):
    pattern = re.compile(re.escape(output.name) + r'-verify-[0-9a-f]{8}\.log')
    logs = [p for p in output.iterdir() if pattern.fullmatch(p.name)]
    if len(logs) != 1:
        return {'matching_logs': len(logs)}
    log, = logs
    result = {'matching_logs': 1, 'log': log_summary(host.harness_module().read(log))}
    try:
        item, = json.loads(host.command(['docker', 'container', 'inspect', log.stem]))
    except (OSError, ValueError, subprocess.SubprocessError):
        return result | {'container': 'UNAVAILABLE'}
    cli = ['-I', '-W', 'error', '/opt/trade-bot/scripts/paper-soak-proof.py',
           '--output', '/evidence/run', '--manifest', '/qualification.json',
           '--pin', terminal['receipt_sha256'], '--start', terminal['window']['start'],
           '--end', terminal['window']['end']]
    link = dict(receipt, name=log.stem, container_id=item['Id'])
    state = item['State']
    result.update(isolation_matches=host.isolation_matches(item, link, verification=cli),
                  exited=state['Status'] == 'exited', running=state['Running'], exit_code=state['ExitCode'],
                  oom_killed=state['OOMKilled'], restarts=item['RestartCount'], engine_error=bool(state.get('Error')))
    if state['Status'] == 'exited' and state.get('StartedAt') and state.get('FinishedAt'):
        start, end = (datetime.fromisoformat(state[k]) for k in ('StartedAt', 'FinishedAt'))
        result['elapsed_seconds'] = round((end - start).total_seconds(), 3)
    return result


def diagnose(pin, result):
    read = host.harness_module().read
    output = Path(pin['duration_evidence'])
    prior = Path(pin['evidence_directory'])
    if (output.parent != host.EVIDENCE or prior.parent != host.EVIDENCE
            or not re.fullmatch(r'trade-bot-offline-soak-[0-9a-f]{12}-[a-z0-9_]{8}', output.name)):
        raise ValueError('RETAINED_R3_REQUIRED')
    record = json.loads(read(prior / 'follow.json'))
    if (any(record.get(k) != pin[k] for k in ('status', 'reason', 'active_stage', 'release', 'image_id',
            'helper_release', 'duration_evidence', 'reporting_evidence', 'prior_duration_sha256', 'stages'))
            or record.get('offline_only') is not True or record.get('live_enabled') is not False):
        raise ValueError('R3_FOLLOW_CHANGED')
    receipt = json.loads(read(output / 'host.json'))
    if (any(receipt.get(k) != pin[k] for k in ('release', 'image_id', 'helper_release'))
            or receipt['name'] != output.name or receipt['profile'] != 'duration'
            or receipt.get('synthetic') is not True or receipt.get('live_enabled') is not False
            or receipt.get('activity_profile') != host.ACTIVITY_PROFILE
            or receipt['harness']['release'] != pin['helper_release']):
        raise ValueError('R3_WORKER_CHANGED')
    result['step'] = 'STOPPED_WORKER'
    host.bound_manifest(output, receipt)
    item, = json.loads(host.command(['docker', 'container', 'inspect', receipt['container_id']]))
    state = item['State']
    if (not host.isolation_matches(item, receipt) or state['Status'] != 'exited' or state['Running']
            or state['ExitCode'] != 0 or state['OOMKilled'] or item['RestartCount']):
        raise ValueError('STOPPED_WORKER_REQUIRED')
    root = output / 'data/run'
    progress = json.loads(read(root / 'progress.json'))
    result['step'] = 'VERIFIER_LOG'
    result['verifier'] = verifier_info(output, receipt, progress['terminal'])
    result['worker_progress_matches'] = all(progress.get(k) == v for k, v in pin['current']['progress'].items())
    result['qualification_recorded'] = bool(receipt.get('qualification_sha256'))
    try:
        result['reader'] = follow.verified_reader(progress)
    except ValueError:
        result['reader'] = 'UNVERIFIED'
    result['worker_memory'] = host.memory_pressure(json.loads(read(root / 'summary.json')).get('cgroup_memory'))
    result['step'] = 'RETAINED_FILE_DIGESTS'
    raw = read(root / 'terminal.json')
    result['receipt_digest_matches'] = hashlib.sha256(raw).hexdigest() == progress['terminal']['receipt_sha256']
    files = json.loads(raw)['files']
    measured = host.source_pins(output, receipt)
    result['sealed_files'] = {}
    for key, name in [('journal', 'options.db'), ('authority', 'options.db.authority.db'),
                      ('telemetry', 'options.db.timings.db')]:
        actual = measured['data/run/owner/' + name]
        result['sealed_files'][key] = {'bytes': actual['bytes'], 'matches': actual == files[key]}
    result['step'] = 'INSPECTED'


def main():
    result = {'scope': 'R3_STOPPED_DIAGNOSIS_ONLY', 'qualified': False, 'step': 'R3_IDENTITY'}
    try:
        pin = json.loads((ROOT / 'docs/PAPER_DURATION_R3_HOST_20261219.json').read_text())
        with ExitStack() as stack:
            # /run may have been cleared on reboot. Never create files for diagnosis.
            controller = Path(pin['evidence_directory']) / 'controller.lock'
            for path in (controller, host.LOCK):
                try:
                    lock = stack.enter_context(path.open('rb'))
                except FileNotFoundError:
                    if path == host.LOCK:
                        continue
                    raise
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            diagnose(pin, result)
    except (OSError, KeyError, TypeError, ValueError, subprocess.SubprocessError) as error:
        result['stopped'] = type(error).__name__
    print(json.dumps(result, indent=2))
    return int('stopped' in result)


if __name__ == '__main__':
    raise SystemExit(main())
