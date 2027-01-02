"""Exercise the retained-only reader with actual signed publications and no provider."""

import importlib.util
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest
from test_dashboard_reader import setup as publish_fixture

from app.options import observer

spec = importlib.util.spec_from_file_location('display_check', Path(__file__).resolve().parents[1]
                                             / 'scripts/paper-dashboard-check.py')
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


def test_reads_signed_display_and_classifies_swallowed_errors(tmp_path, monkeypatch):
    _, directory, _, _ = publish_fixture(tmp_path)
    db = directory / 'options.db'
    before = db.read_bytes()
    good = check.probe(directory)
    assert [r['status'] for r in good['reads']] == ['VERIFIED'] * 3
    assert good['reads'][0]['response_bytes'] > good['reads'][-1]['response_bytes']
    assert 'account_id' not in json.dumps(good)
    with monkeypatch.context() as patch:
        patch.setattr(observer, 'MAX_REPORT_BYTES', good['reads'][-1]['response_bytes'] + 64)
        oversized = check.probe(directory)['reads']
        assert [r.get('cause') for r in oversized] == ['RESPONSE_LIMIT', 'RESPONSE_LIMIT', None]
        assert oversized[-1]['status'] == 'VERIFIED'
    assert before == db.read_bytes()
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute('UPDATE dashboard_projection SET signature=zeroblob(64)')
    failed = check.probe(directory)['reads']
    assert all(r['status'] == 'UNAVAILABLE' and r['cause'] == 'SIGNATURE' for r in failed)
    assert all(r['failure']['frames'][-1]['file'] == 'app/mixed/dashboard_projection.py' for r in failed)
    assert sys.monitoring.get_tool(3) is None


def test_deadline_and_unrecognized_errors_never_return_messages(tmp_path, monkeypatch):
    from app.mixed.dashboard_projection import PublishedObserver

    _, directory, _, _ = publish_fixture(tmp_path)
    for message, cause in [('Database identity/deadline changed', 'IDENTITY_OR_DEADLINE'),
                           ('private value', 'OTHER')]:
        def fail(*args):
            raise ValueError(message)

        monkeypatch.setattr(PublishedObserver, '_snapshot', fail)
        reads = check.probe(directory)['reads']
        assert message not in json.dumps(reads)
        assert all(r['cause'] == cause for r in reads)


@pytest.mark.parametrize('damage', ['symlink', 'bad_mode', 'hardlink', 'wal', 'short_key', 'oversize', None])
def test_only_copies_the_three_bound_files(tmp_path, damage):
    source, target = tmp_path / 'old', tmp_path / 'copy'
    for p in (source, target):
        p.mkdir(mode=0o700)
    (source / '.projection-key').write_bytes(b'must never be mounted')
    for name, (mode, _) in check.FILES.items():
        path = source / name
        path.write_bytes(b'1' * 32)
        path.chmod(mode)
    db = source / 'options.db'
    if damage == 'symlink':
        db.unlink()
        db.symlink_to(source / '.projection-key')
    elif damage == 'bad_mode':
        db.chmod(0o644)
    elif damage == 'hardlink':
        os.link(db, source / 'other')
    elif damage == 'wal':
        (source / 'options.db-wal').touch()
    elif damage == 'short_key':
        (source / 'projection-key.pub').chmod(0o600)
        (source / 'projection-key.pub').write_bytes(b'short')
        (source / 'projection-key.pub').chmod(0o444)
    elif damage == 'oversize':
        db.open('wb').close()
        os.truncate(db, 64 * 1024**2 + 1)
    if damage:
        with pytest.raises((OSError, ValueError)):
            check.copy_display(source, target)
        return
    assert check.copy_display(source, target)['database_bytes'] == 32
    assert set(p.name for p in target.iterdir()) == set(check.FILES)
    for p in target.iterdir():
        assert p.read_bytes() == (source / p.name).read_bytes()
        assert p.stat().st_mode == (source / p.name).stat().st_mode
        assert not p.samefile(source / p.name)


def test_reader_is_bounded_disposable_and_offline(tmp_path, monkeypatch):
    image = 'sha256:' + 'a' * 64

    def run(args, *, input, capture_output, timeout, check):
        assert args[:3] == ['docker', 'run', '--rm']
        assert args[-4:] == [image, '-IB', '-', '--inside']
        assert args.count('--mount') == 1
        assert '--read-only' in args and 'TRADER_LIVE_ENABLED=false' in args
        for name, expected in {'--pull': 'never', '--network': 'none', '--entrypoint': 'python',
                               '--cap-drop': 'ALL', '--memory': '2147483648', '--cpus': '2',
                               '--mount': f'type=bind,src={tmp_path},dst=/evidence/run/dashboard,readonly'}.items():
            assert args[args.index(name) + 1] == expected
        assert b'signal.alarm(45)' in input and timeout == 75 and capture_output and check
        raise subprocess.TimeoutExpired(args, timeout)

    monkeypatch.setattr(subprocess, 'run', run)
    with pytest.raises(subprocess.TimeoutExpired):
        check.isolated_reader(tmp_path, image)


def test_requires_the_stopped_failed_worker_and_projects_only_safe_fields(tmp_path, monkeypatch):
    from test_paper_soak_harness import host, overlaid

    state = overlaid.__wrapped__(tmp_path, monkeypatch)
    monkeypatch.setattr(host, 'EVIDENCE', tmp_path.parent)
    manifest, receipt, item = state.manifest, state.receipt, state.item
    manifest.update(profile='duration', activity_profile=host.ACTIVITY_PROFILE, run_id=tmp_path.name)
    manifest['workload_sha256'] = host.workload(manifest)
    receipt.update(profile='duration', activity_profile=host.ACTIVITY_PROFILE, name=tmp_path.name,
                   helper_release='a' * 40, seconds=host.SECONDS, synthetic=True, live_enabled=False,
                   manifest_sha256=host.digest(manifest))
    item['Name'] = '/' + tmp_path.name
    cmd = item['Config']['Cmd']
    cmd[cmd.index('--seconds') + 1] = str(host.SECONDS)
    item['State'].update(ExitCode=1, Error='private value')
    host.save(tmp_path / 'host.json', receipt)
    host.save(tmp_path / 'manifest.json', manifest)
    pin = json.loads((host.ROOT / 'docs/PAPER_DURATION_R2_HOST_20261218.json').read_text())
    pin.update(duration_evidence=str(tmp_path), **{k: receipt[k] for k in ('release', 'image_id', 'helper_release')})
    host.save(state.root / 'progress.json', pin['current']['progress'] | {
        'dashboard_reads': 500, 'report_reads': 500,
        'failure_evidence': [{'phase': 'OBSERVATION', 'message': 'private value', 'error_class': 'ValueError'}]})
    (state.root / 'report.json').unlink()
    host.save(state.root / 'latest-report.json', {
        'window_start': '2026-10-28T14:00:00Z', 'window_end': '2026-10-28T18:37:00Z',
        'run_execution': {'completed_round_trips': 4, 'secret': 'private value'}})
    original, summary = check.stopped(host, pin)
    assert original == receipt and 'private value' not in json.dumps(summary)
    assert summary['dashboard_reads'] == 500
    assert summary['last_report']['execution'] == {'completed_round_trips': 4}
    assert summary['last_report']['source'] == 'latest-report.json'
    with pytest.raises(ValueError):
        check.stopped(host, pin | {'image_id': 'sha256:' + 'f' * 64})
    item['State'].update(Running=True, Status='running')
    with pytest.raises(ValueError):
        check.stopped(host, pin)
    item['State'].update(Running=False, Status='exited')
    item['HostConfig']['NetworkMode'] = 'host'
    with pytest.raises(ValueError):
        check.stopped(host, pin)
    assert all(c[:3] == ['docker', 'container', 'inspect'] for c in state.calls)


def test_copy_works_at_original_binding_without_private_key_and_detects_interrupt(tmp_path, monkeypatch):
    _, directory, _, _ = publish_fixture(tmp_path)
    # Move only this freshly generated test fixture. Use its original absolute
    # name for the private copy, as a read-only bind would do on the host.
    original = directory.rename(tmp_path / 'retained')
    directory.mkdir(mode=0o700)
    check.copy_display(original, directory)
    assert not (directory / '.projection-key').exists()
    assert all(row['status'] == 'VERIFIED' for row in check.probe(directory)['reads'])
    monkeypatch.setattr(observer, 'READ_SECONDS', 0)
    rows = check.probe(directory)['reads']
    assert all(row['status'] == 'UNAVAILABLE' for row in rows)
    assert all(row['cause'] in ('SQLITE_INTERRUPT', 'IDENTITY_OR_DEADLINE') for row in rows)
    assert sys.monitoring.get_tool(3) is None


def test_comparison_is_pinned_to_the_stopped_display_and_mounts_no_private_inputs(tmp_path, monkeypatch):
    docs = Path(check.__file__).resolve().parents[1] / 'docs'
    previous = json.loads((docs / 'PAPER_DURATION_R2_READER_HOST_20261218.json').read_text())['result']
    expected_image = json.loads((docs / 'PAPER_DURATION_R2_HOST_20261218.json').read_text())['image_id']
    db = tmp_path / 'options.db'
    db.touch()

    def run(args, *, input, capture_output, timeout, check):
        assert args[:3] == ['docker', 'run', '--rm']
        assert args[-3:] == [expected_image, '-IB', '/opt/paper-reader-load.py']
        assert args[args.index('--network') + 1] == 'none'
        assert args[args.index('--pull') + 1] == 'never'
        assert '--read-only' in args and 'TRADER_LIVE_ENABLED=false' in args
        mounts = [args[i + 1] for i, arg in enumerate(args) if arg == '--mount']
        assert len(mounts) == 2
        assert mounts[0] == f'type=bind,src={tmp_path},dst=/evidence/run/dashboard,readonly'
        assert mounts[1].endswith('/scripts/paper-reader-load.py,dst=/opt/paper-reader-load.py,readonly')
        assert json.loads(input) == dict(checkpoint=previous['display']['checkpoint'],
                                        published_at=previous['display']['published_at'], fills=10, positions=0)
        assert check and timeout == 75 and capture_output
        return subprocess.CompletedProcess(args, 0, b'{"qualified":false,"finding":"INCONCLUSIVE"}')

    monkeypatch.setattr(subprocess, 'run', run)
    with pytest.raises(ValueError, match='size changed'):
        check.isolated_reader(tmp_path, expected_image, compare=True)
    os.truncate(db, previous['copy']['database_bytes'])
    result = check.isolated_reader(tmp_path, expected_image, compare=True)
    assert result == {'qualified': False, 'finding': 'INCONCLUSIVE'}
