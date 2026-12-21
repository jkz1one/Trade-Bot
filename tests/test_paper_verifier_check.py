"""Reconstruct R3 with simulated inspect responses and disposable file pins."""

import copy
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest
from test_paper_soak_harness import overlaid

spec = importlib.util.spec_from_file_location('check', Path(__file__).resolve().parents[1]
                                             / 'scripts/paper-verifier-check.py')
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)
host = check.host


@pytest.fixture
def stopped(tmp_path, monkeypatch):
    pin = json.loads((check.ROOT / 'docs/PAPER_DURATION_R3_HOST_20261219.json').read_text())
    folder = tmp_path / Path(pin['duration_evidence']).name
    folder.mkdir()
    f = overlaid.__wrapped__(folder, monkeypatch)
    prior = tmp_path / Path(pin['evidence_directory']).name
    prior.mkdir()
    pin.update(evidence_directory=str(prior), duration_evidence=str(folder), helper_release='a' * 40,
               release=f.receipt['release'], image_id=f.receipt['image_id'])
    host.save(prior / 'follow.json', pin)
    f.manifest.update(profile='duration', run_id=folder.name, activity_profile=host.ACTIVITY_PROFILE,
                      prerequisites_sha256='0' * 64)
    f.manifest['workload_sha256'] = host.workload(f.manifest)
    f.receipt.update(profile='duration', name=folder.name, activity_profile=host.ACTIVITY_PROFILE,
                     seconds=host.SECONDS, prerequisites_sha256='0' * 64, helper_release=pin['helper_release'],
                     synthetic=True, live_enabled=False, manifest_sha256=host.digest(f.manifest))
    host.save(folder / 'host.json', f.receipt)
    host.save(folder / 'manifest.json', f.manifest)
    f.item['Name'] = '/' + folder.name
    args = host.run_args('duration', host.resources.PAPER, activity_profile=host.ACTIVITY_PROFILE)
    f.item['Config']['Cmd'] = ['-I', '-W', 'error', '/opt/trade-bot/scripts/paper-soak.py',
                               *args, '--qualification-contract', '/qualification.json']
    f.verifier = copy.deepcopy(f.item)
    f.log = folder / (folder.name + '-verify-abc12345.log')
    f.log.write_text('  File "/opt/trade-bot/scripts/paper-soak-proof.py", line 171, in activity_evidence\n'
                     '    raise ValueError("private text")\nValueError: ACTIVITY_FLAT_ACCOUNTING_REQUIRED\n')
    f.verifier.update(Name='/' + f.log.stem, Id='e' * 64)
    f.verifier['Mounts'][0]['RW'] = False
    f.verifier['State'].update(ExitCode=1, Error='private', StartedAt='2026-12-19T13:22:17.789123456Z',
                               FinishedAt='2026-12-19T13:22:23.014123456Z')
    window = {'start': '2026-10-28T14:00:00+00:00', 'end': '2026-10-28T19:58:03+00:00'}
    sources = host.source_pins(folder, f.receipt)
    names = dict(journal='options.db', authority='options.db.authority.db', telemetry='options.db.timings.db')
    host.save(f.root / 'terminal.json', {'files': {k: sources['data/run/owner/' + v] for k, v in names.items()}})
    digest = hashlib.sha256((f.root / 'terminal.json').read_bytes()).hexdigest()
    f.verifier['Config']['Cmd'] = ['-I', '-W', 'error', '/opt/trade-bot/scripts/paper-soak-proof.py',
        '--output', '/evidence/run', '--manifest', '/qualification.json', '--pin', digest,
        '--start', window['start'], '--end', window['end']]
    progress = dict(pin['current']['progress'], terminal=dict(window=window, receipt_sha256=digest),
                    reader_process=pin['stages'][1]['reader_process'], dashboard_reads=13, report_reads=13)
    host.save(f.root / 'progress.json', progress)
    f.pin = pin
    f.missing = False
    def inspect(args):
        assert args[:3] == ['docker', 'container', 'inspect']
        if args[3] == f.item['Id']:
            return json.dumps([f.item])
        assert args[3] == f.log.stem
        if f.missing:
            raise ValueError('private')
        return json.dumps([f.verifier])
    monkeypatch.setattr(host, 'command', inspect)
    monkeypatch.setattr(host, 'EVIDENCE', tmp_path)
    return f


def test_stopped_diagnosis_only(stopped):
    f = stopped
    def files():
        return {p: p.read_bytes() for p in f.output.parent.rglob('*') if p.is_file()}
    original = files()
    result = {}
    check.diagnose(f.pin, result)
    v = result['verifier']
    assert v['isolation_matches'] and v['exit_code'] == 1 and v['elapsed_seconds'] == 5.225
    assert v['log']['errors'] == [dict(exception='ValueError', cause='ACTIVITY_FLAT_ACCOUNTING_REQUIRED')]
    assert v['log']['frames'] == [dict(file='scripts/paper-soak-proof.py', line=171)]
    assert result['reader']['pairs'] == 13 and result['worker_progress_matches']
    assert not result['qualification_recorded'] and result['receipt_digest_matches']
    assert all(entry['matches'] for entry in result['sealed_files'].values())
    assert 'private' not in str(result) and files() == original


@pytest.mark.parametrize('issue', ['oom', 'mount', 'exit-zero', 'missing', 'restart', 'changed', 'receipt', 'multiple', 'absent'])
def test_distinguish_verifier_failures(stopped, issue):
    f = stopped
    if issue == 'oom':
        f.verifier['State']['OOMKilled'] = True
    elif issue == 'mount':
        f.verifier['Mounts'][0]['RW'] = True
    elif issue == 'exit-zero':
        f.verifier['State']['ExitCode'] = 0
    elif issue == 'missing':
        f.missing = True
    elif issue == 'restart':
        f.verifier['RestartCount'] = 1
    elif issue == 'changed':
        (f.root / 'owner/options.db').write_bytes(b'changed')
    elif issue == 'receipt':
        with (f.root / 'terminal.json').open('ab') as stream:
            stream.write(b' ')
    elif issue == 'multiple':
        f.log.with_name(f.log.name.replace('abc12345', 'ba123456')).touch()
    else:
        f.log.unlink()
    result = {}
    check.diagnose(f.pin, result)
    v = result['verifier']
    assert {'oom': v.get('oom_killed'), 'mount': v.get('isolation_matches') is False,
            'exit-zero': v.get('exit_code') == 0, 'missing': v.get('container') == 'UNAVAILABLE',
            'restart': v.get('restarts') == 1, 'changed': not result['sealed_files']['journal']['matches'],
            'receipt': not result['receipt_digest_matches'], 'multiple': v['matching_logs'] == 2,
            'absent': v['matching_logs'] == 0}[issue]
    assert not result['qualification_recorded']


@pytest.mark.parametrize('issue', ['symlink', 'worker-running', 'foreign', 'large', 'wrong-scope'])
def test_no_substitute_or_running_source(stopped, issue):
    f = stopped
    if issue == 'symlink':
        f.log.unlink()
        f.log.symlink_to(f.root / 'progress.json')
    elif issue == 'large':
        with f.log.open('wb') as stream:
            stream.truncate(2 * 1024**2 + 1)
    elif issue == 'worker-running':
        f.item['State']['Running'] = True
    elif issue == 'foreign':
        f.pin['image_id'] = 'other'
    else:
        host.save(Path(f.pin['evidence_directory']) / 'follow.json', f.pin | {'offline_only': False})
    with pytest.raises(ValueError):
        check.diagnose(f.pin, {})


def test_unknown_log_and_private_data_are_filtered():
    raw = (b'  File "/private/place.py", line 9\nValueError: ACTIVITY_PRIVATE_TOKEN\n'
           b'sqlite3.OperationalError: interrupted\nTimeoutError: Checkpoint deadline exceeded\n')
    info = check.log_summary(raw)
    assert not info['frames'] and 'PRIVATE' not in str(info)
    assert [x['cause'] for x in info['errors']] == ['UNCLASSIFIED', 'SQLITE_INTERRUPT', 'CHECKPOINT_DEADLINE']


@pytest.mark.parametrize('lock_state', ['held', 'available', 'after-reboot'])
def test_cli_never_creates_runtime_files_or_qualifies(stopped, monkeypatch, capsys, lock_state):
    f = stopped
    root = f.output.parent
    (root / 'docs').mkdir()
    host.save(root / 'docs/PAPER_DURATION_R3_HOST_20261219.json', f.pin)
    monkeypatch.setattr(check, 'ROOT', root)
    for name in ('paper-soak-proof', 'paper-terminal-evidence', 'paper-soak-host', 'paper-soak-harness'):
        (root / 'scripts').mkdir(exist_ok=True)
        path = 'scripts/' + name + '.py'
        (root / path).write_bytes((host.ROOT / path).read_bytes())
    (Path(f.pin['evidence_directory']) / 'controller.lock').touch()
    monkeypatch.setattr(host, 'LOCK', root / 'service.lock')
    if lock_state != 'after-reboot':
        host.LOCK.touch()
    before = set(root.rglob('*'))
    if lock_state == 'held':
        with host.LOCK.open('rb') as held:
            check.fcntl.flock(held, check.fcntl.LOCK_EX)
            assert check.main() == 1
    else:
        assert check.main() == 0
    result = json.loads(capsys.readouterr().out)
    assert result.get('stopped') == ('BlockingIOError' if lock_state == 'held' else None)
    assert result['qualified'] is False and 'private' not in str(result)
    assert before == set(root.rglob('*'))
