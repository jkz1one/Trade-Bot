"""No deletion, no mount traversal, no credit for possibly disposable bytes."""
import importlib.util
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

spec = importlib.util.spec_from_file_location(
    'storage', Path(__file__).resolve().parents[1] / 'scripts/paper-storage.py')
storage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(storage)


def completed(root, suffix='12345678', *, state='BOUNDED_CHECKS_PASSED'):
    job = root / ('trade-bot-candidate-' + suffix)
    scripts = job / 'source/scripts'
    cache = scripts / '__pycache__/paper-soak.cpython-312.pyc'
    cache.parent.mkdir(parents=True)
    (scripts / 'paper-soak.py').write_text('fixture')
    cache.write_bytes(b'derived')
    (job / 'candidate.json').write_text(json.dumps({'version': 'paper-candidate-check-v1',
        'unit': job.name + '.service', 'status': state, 'runtime_checkout': str(job / 'runtime')}))
    return job, cache


def test_inventory_only_suggests_unreferenced_derived_cache_and_reads_no_financial_data(tmp_path):
    finished, candidate = completed(tmp_path)
    prior, _ = completed(tmp_path, '2_______')
    active, _ = completed(tmp_path, '3_______', state='RUNNING')
    failed, _ = completed(tmp_path, '4_______', state='FAILED')
    (active / 'manifest.json').write_text(json.dumps({'stages': [{'evidence_directory': str(prior)}]}))
    (finished / 'controller.log').write_text('sensitive')
    (finished / 'owner').mkdir()
    source = finished / 'owner/options.db'
    source.write_bytes(b'financial')
    with source.open('ab') as stream:
        stream.truncate(64 * 1024**2)
    before = {p: (p.stat().st_size, p.stat().st_mtime_ns) for p in tmp_path.rglob('*')}
    result = storage.inventory(tmp_path, details=True)
    assert result['status'] == 'SCANNED' and result['mode'] == 'DRY_RUN'
    assert result['holds'] == {'REFERENCED': 1, 'ACTIVE_FAILED_OR_UNVERIFIED': 2, 'RETAINED_EVIDENCE': 1}
    assert result['review_only'] == [{'path': str(candidate.relative_to(tmp_path)),
                                     'allocated_bytes': candidate.stat().st_blocks * 512}]
    assert result['log_bytes'] == (finished / 'controller.log').stat().st_blocks * 512
    assert result['allocated_bytes'] == sum(p.stat().st_blocks * 512 for p in before)
    assert result['allocated_bytes'] < source.stat().st_size and result['reclaimable_bytes'] == 0
    assert 'sensitive' not in json.dumps(result)
    assert before == {p: (p.stat().st_size, p.stat().st_mtime_ns) for p in tmp_path.rglob('*')}


@pytest.mark.parametrize('damage', ['broken', 'oversize', 'linked', 'interrupted', 'unknown',
                                    'symlink', 'fifo', 'mount'])
def test_incomplete_inventory_keeps_everything(tmp_path, monkeypatch, damage):
    job, cache = completed(tmp_path)
    marker = job / 'candidate.json'
    if damage == 'broken':
        marker.write_text('{')
    if damage == 'oversize':
        marker.write_text(' ' * (storage.MAX_RECEIPT + 1))
    if damage == 'linked':
        os.link(cache, job / 'owner.db')
    if damage in ('interrupted', 'unknown'):
        (tmp_path / ('.quarantine' if damage == 'interrupted' else 'unknown')).mkdir()
    if damage == 'symlink':
        (job / 'escape').symlink_to(tmp_path.parent)
    if damage == 'fifo':
        os.mkfifo(job / 'follow.json')
    if damage == 'mount':
        monkeypatch.setattr(storage, '_mount', lambda fd:
            2 if Path(f'/proc/self/fd/{fd}').resolve().name == 'scripts' else 1)
    result = storage.inventory(tmp_path, details=True)
    assert result['status'] == 'INCOMPLETE' and result['issues']
    assert result['review_only'] == [] and result['reclaimable_bytes'] == 0
    assert cache.read_bytes() == b'derived'


def test_bounded_traversal_and_root_ownership(tmp_path, monkeypatch):
    job, _ = completed(tmp_path)
    monkeypatch.setattr(storage, 'MAX_ENTRIES', 3)
    with pytest.raises(TimeoutError, match='STORAGE_SCAN_BOUND'):
        storage.inventory(tmp_path)
    job.chmod(0o755)
    with pytest.raises(ValueError, match='PRIVATE_EVIDENCE_DIRECTORY'):
        storage.inventory(job)
    link = tmp_path / 'link'
    link.symlink_to(job)
    with pytest.raises(ValueError, match='CANONICAL_EVIDENCE_DIRECTORY'):
        storage.inventory(link)


@pytest.mark.parametrize('change', ['none', 'one_block', 'one_inode', 'unsupported', 'misreported'])
def test_capacity_never_counts_privileged_reserve_or_reclamation(tmp_path, monkeypatch, change):
    n = 8 * 1024**3 // 4096
    sample = SimpleNamespace(f_frsize=4096, f_blocks=n * 4, f_bfree=n + 100000, f_bavail=n,
                             f_files=100000, f_ffree=50000, f_favail=24576)
    if change == 'one_block':
        sample.f_bavail -= 1
    elif change == 'one_inode':
        sample.f_favail -= 1
    elif change == 'unsupported':
        sample.f_files = 0
    elif change == 'misreported':
        sample.f_bfree = n - 1
    monkeypatch.setattr(storage.os, 'statvfs', lambda path: sample)
    if change in ('unsupported', 'misreported'):
        with pytest.raises(ValueError, match='COUNTERS_UNAVAILABLE'):
            storage.forecast(tmp_path)
        return
    value = storage.forecast(tmp_path)
    assert (value['status'] == 'SCENARIO_FITS') == (change == 'none')
    assert value['projected_available_bytes'] == sample.f_bavail * 4096 - 6 * 1024**3
    assert storage.forecast(tmp_path, 'entry')['planned_growth_bytes'] == 2560 * 1024**2
    assert storage.forecast(tmp_path, 'entry-repeat')['planned_growth_bytes'] == 2048 * 1024**2
    with pytest.raises(ValueError):
        storage.forecast(tmp_path, 'unknown')


@pytest.mark.parametrize('stage,mib', [('reporting', 6144), ('duration', 5632),
                                       ('release', 2560), ('provider', 1024)])
def test_follow_forecast_only_counts_remaining_follow_stages(tmp_path, monkeypatch, stage, mib):
    blocks = (mib + 2048) * 1024**2 // 4096
    sample = SimpleNamespace(f_frsize=4096, f_blocks=blocks * 2, f_bfree=blocks + 12, f_bavail=blocks,
                             f_files=100000, f_ffree=50000, f_favail=24576)
    monkeypatch.setattr(storage.os, 'statvfs', lambda path: sample)
    value = storage.forecast(tmp_path, stage)
    assert value['status'] == 'SCENARIO_FITS' and value['stage'] == stage
    assert value['planned_growth_bytes'] == mib * 1024**2
    assert value['projected_available_bytes'] == value['reserve_bytes'] == 2 * 1024**3
    assert value['projected_available_inodes'] == value['reserve_inodes'] == 16384
    sample.f_bavail -= 1
    assert storage.forecast(tmp_path, stage)['status'] == 'INSUFFICIENT_SPACE'
    sample.f_bavail += 1
    sample.f_favail -= 1
    assert storage.forecast(tmp_path, stage)['status'] == 'INSUFFICIENT_SPACE'


@pytest.mark.parametrize('case,verdict', [('fits', 'SCENARIO_FITS'), ('short', 'INSUFFICIENT_SPACE'),
                                          ('missing', 'UNAVAILABLE')])
def test_forecast_only_never_scans_or_opens_evidence(tmp_path, monkeypatch, capsys, case, verdict):
    import sys

    def read(path):
        assert path == tmp_path
        if case == 'missing':
            raise OSError('private')
        return SimpleNamespace(f_frsize=4096, f_blocks=3000000, f_bfree=3000000, f_bavail=2**21,
                               f_files=100000, f_ffree=50000, f_favail=24575 if case == 'short' else 24576)

    monkeypatch.setattr(storage, 'EVIDENCE', tmp_path)
    monkeypatch.setattr(storage.os, 'statvfs', read)
    monkeypatch.setattr(storage.os, 'nice', lambda n: pytest.fail('no inventory work'))
    monkeypatch.setattr(sys, 'argv', ['paper-storage.py', '--forecast', 'reporting'])
    assert storage.main() == (0 if case == 'fits' else 1)
    result = json.loads(capsys.readouterr().out)
    assert result['status'] == verdict and result['stage'] == 'reporting'
    assert 'private' not in str(result) and not list(tmp_path.iterdir())
    monkeypatch.setattr(sys, 'argv', ['paper-storage.py', '--forecast', 'reporting', '--details'])
    with pytest.raises(SystemExit) as exc:
        storage.main()
    assert exc.value.code == 2


def test_cli_is_read_only_and_reports_deferred_work(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(storage, 'EVIDENCE', tmp_path)
    monkeypatch.setattr(storage.os, 'nice', lambda _: 10)
    import sys
    monkeypatch.setattr(sys, 'argv', ['paper-storage.py', '--delete'])
    with pytest.raises(SystemExit) as exc:
        storage.main()
    assert exc.value.code == 2
    monkeypatch.setattr(sys, 'argv', ['paper-storage.py'])
    (tmp_path / 'unexpected').mkdir()
    assert storage.main() == 1
    report = json.loads(capsys.readouterr().out)
    assert 'jobs' not in report and report['mode'] == 'DRY_RUN'
    assert report['status'] == 'INCOMPLETE'


@pytest.mark.parametrize('kind', ['no_primary', 'duplicate_status', 'unknown_job', 'unresolved_reference',
                                   'external_link', 'invalid_receipt', 'no_source'])
def test_ambiguous_jobs_never_release_cache(tmp_path, kind):
    tmp_path = tmp_path / 'private'
    tmp_path.mkdir(mode=0o700)
    job, cache = completed(tmp_path)
    if kind == 'duplicate_status':
        path = job / 'candidate.json'
        path.write_text('{"status":"FAILED",' + path.read_text()[1:])
    if kind == 'no_primary':
        (tmp_path / 'trade-bot-recovery-check-a__b_123').mkdir()
        (tmp_path / 'trade-bot-recovery-check-a__b_123/manifest.json').write_text('{}')
    if kind == 'unknown_job':
        (tmp_path / 'trade-bot-unknown-33333333').mkdir()
        (tmp_path / 'trade-bot-unknown-33333333/check.json').write_text('{}')
    if kind == 'unresolved_reference':
        (job / 'manifest.json').write_text(json.dumps(
            {'candidate': str(tmp_path / 'trade-bot-candidate-99999999')}))
    if kind == 'external_link':
        os.link(cache, tmp_path.parent / 'external')
    if kind == 'invalid_receipt':
        (job / 'manifest.json').write_text('[]')
    if kind == 'no_source':
        (job / 'source/scripts/paper-soak.py').rename(job / 'source/scripts/other.py')
    result = storage.inventory(tmp_path, details=True)
    assert result['review_only'] == [] and result['reclaimable_bytes'] == 0
    if kind != 'no_source':
        assert result['status'] == 'INCOMPLETE'
    assert cache.read_bytes() == b'derived'
