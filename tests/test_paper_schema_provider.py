"""No actual service, credential access, cleanup, Docker or network operations."""
import importlib.util
import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).parents[1]
spec = importlib.util.spec_from_file_location('schema_provider', ROOT / 'scripts/paper-schema-provider.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


@pytest.mark.parametrize('day,hour,minute,eligible', [
    (21, 10, 4, False), (21, 10, 5, True), (21, 15, 44, True),
    (21, 15, 45, False), (22, 10, 5, True), (23, 10, 5, False),
])
def test_bound_session(monkeypatch, day, hour, minute, eligible):
    clock = datetime(2026, 12, day, hour, minute, tzinfo=m.NY)
    monkeypatch.setattr(m, 'datetime', SimpleNamespace(now=lambda tz: clock.astimezone(tz)))
    assert m.session() == (clock.date().isoformat() if eligible else None)


@pytest.fixture
def unit(tmp_path, monkeypatch):
    # Exercise the real provider start, private receipt and detached status paths.
    p, h = m.provider, m.host
    evidence = tmp_path / 'evidence'
    (tmp_path / 'build').mkdir()
    (tmp_path / 'source').mkdir()
    h.save(tmp_path / 'build/check.json', m.PIN)
    monkeypatch.setattr(m, 'STAGE', tmp_path)
    monkeypatch.setattr(m, 'JOB', tmp_path / 'diagnostic')
    monkeypatch.setattr(m, 'CHECKOUT', Path.cwd())
    monkeypatch.setattr(m, 'session', lambda: m.DATES[0])
    monkeypatch.setattr(m.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(m, 'private', Mock())
    monkeypatch.setattr(p.connected, 'private', Mock())
    monkeypatch.setattr(h, 'EVIDENCE', evidence)
    monkeypatch.setattr(h, 'LOCK', tmp_path / 'worker.lock')
    monkeypatch.setattr(p, 'LOCK', tmp_path / 'provider.lock')
    monkeypatch.setattr(h, 'idle', Mock())
    monkeypatch.setattr(h.resources, 'require_capacity', Mock())
    monkeypatch.setattr(p.candidate, 'source_identity',
                        lambda r: m.PIN['release'] if r == tmp_path / 'source' else 'a' * 40)
    monkeypatch.setattr(p.candidate, 'pinned_storage', Mock(return_value={'status': 'SCENARIO_FITS'}))
    monkeypatch.setattr(h.artifact, 'inputs', lambda path: 'f' * 64)
    monkeypatch.delenv(h.artifact.PIN_ENV, raising=False)
    monkeypatch.setattr(p.recovery, 'pinned_runtime', Mock(return_value={'release': m.PIN['release']}))
    state = SimpleNamespace(access='LOCAL_CHECKS_MATCHED', due=10**12, launches=[], lost=False)
    loader = m.load

    def load(name):
        if name == 'paper-access-review':
            return SimpleNamespace(review=lambda: dict(status=state.access))
        if name == 'paper-follow':
            return SimpleNamespace(upgrade_window=lambda: dict(next_upgrade_usec=state.due, observed_usec=1))
        return loader(name)

    def command(args):
        if args[0] == 'git':
            return ''
        assert args[0] == 'systemd-run' and '--property=Restart=no' in args
        assert '--property=RuntimeMaxSec=780' in args
        path = Path(args[-1])
        state.launches.append(path)
        if state.lost:
            raise subprocess.TimeoutExpired('secret', 1)
        rec = json.loads((path / 'provider.json').read_bytes())
        detail = dict(stage='VALIDATE_PLAN', error_classes=['SchemaContractChanged', 'never print'],
                      schema_sha256='c'*64, schema_contract_sha256='bad value', arbitrary='private detail')
        h.save(path / 'catalog.json', dict(status='CAPTURE_FAILED', failure=detail))
        rec.update(status='BLOCKED', active_stage='catalog', stages=[
            dict(stage='catalog', status='CAPTURE_FAILED', sha256=p.recovery.sha(path / 'catalog.json'))])
        h.save(path / 'provider.json', rec)
        return ''

    monkeypatch.setattr(m, 'load', load)
    monkeypatch.setattr(h, 'command', command)
    monkeypatch.setattr(m, 'storage', Mock(return_value={'forecast': 'INSUFFICIENT_SPACE'}))
    return state


def test_provider_capacity_separate_from_history_and_safe_failure(unit):
    report = m.run('authorize-once')
    assert len(unit.launches) == 1 and report['status'] == 'BLOCKED'
    assert report['failure_stage'] == 'VALIDATE_PLAN'
    assert report['error_classes'] == ['SchemaContractChanged'] and report['schema_sha256'] == 'c'*64
    assert not any(s in json.dumps(report) for s in ('never print', 'private detail', 'bad value'))
    assert report['orders_submitted'] == report['model_calls'] == 0
    assert report['candidate_storage']['forecast'] == 'INSUFFICIENT_SPACE'
    m.provider.candidate.pinned_storage.assert_called_once_with(m.host.EVIDENCE, 'provider')
    m.provider.recovery.pinned_runtime.assert_called_once_with(m.host, m.STAGE / 'source', m.PIN['image_id'])
    assert m.run('authorize-once') == m.run('status') == report and len(unit.launches) == 1


def test_duplicate_callers_get_only_one_attempt(unit):
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: m.run('authorize-once'), range(2)))
    assert len(unit.launches) == 1
    assert {r['status'] for r in results} <= {'BLOCKED', 'HANDOFF_UNCONFIRMED'}


def test_interrupted_handoff_never_restarts(unit):
    m.JOB.mkdir()
    assert m.run('authorize-once')['status'] == 'HANDOFF_UNCONFIRMED'
    assert not unit.launches


def test_lost_service_acknowledgement_never_restarts(unit, monkeypatch):
    unit.lost = True
    m.launch()
    monkeypatch.setattr(m.host, 'command', lambda _: 'inactive')
    assert m.run('authorize-once')['status'] == 'INTERRUPTED'
    assert len(unit.launches) == 1


@pytest.mark.parametrize('problem', ['clock', 'access', 'space', 'upgrades', 'wrong-image', 'unverified'])
def test_preconditions(unit, monkeypatch, problem):
    if problem == 'clock':
        monkeypatch.setattr(m, 'session', lambda: None)
    elif problem == 'access':
        unit.access = 'REVIEW_REQUIRED'
    elif problem == 'space':
        m.provider.candidate.pinned_storage.return_value = {'status': 'INSUFFICIENT_SPACE'}
    elif problem == 'upgrades':
        unit.due = 900_000_001
    else:
        change = {'image_id': 'other'} if problem == 'wrong-image' else {'qualified': True}
        m.host.save(m.STAGE / 'build/check.json', dict(m.PIN, **change))
    assert m.run('authorize-once')['status'] == 'BLOCKED'
    assert not unit.launches and not m.JOB.exists()


def test_read_only_actions_never_dispatch(unit):
    assert m.run('status')['status'] == 'NOT_REQUESTED'
    assert m.run('storage')['candidate_storage']['forecast'] == 'INSUFFICIENT_SPACE'
    assert not unit.launches and not m.JOB.exists()


def test_success_requires_receipt_reverification(unit, monkeypatch):
    m.launch()
    path = unit.launches[0]
    rec = json.loads((path / 'provider.json').read_bytes())
    rec.update(status=m.provider.SUCCESS, active_stage=None, metadata_requests=1)
    m.host.save(path / 'provider.json', rec)
    monkeypatch.setattr(m.provider, 'verify', Mock(side_effect=ValueError('secret')))
    assert m.run('status')['status'] == 'INCOMPLETE'
    proof = dict(last_checked_at='2026-12-21T20:22:00+00:00', strategy='DEGEN', symbols=['SPY', 'QQQ'],
                 verified_samples=3, requested_tool_calls=9, session_open='2026-12-21T14:30:00+00:00',
                 session_close='2026-12-21T21:00:00+00:00')
    monkeypatch.setattr(m.provider, 'verify', lambda *args: proof)
    report = m.run('status')
    assert report['verified_samples'] == 3 and report['historical_observation_verified'] is True
    m.host.save(path / 'provider.json', dict(rec, image_id='unexpected'))
    with pytest.raises(ValueError):
        m.run('status')
    assert len(unit.launches) == 1


@pytest.mark.parametrize('error', [False, True])
def test_disk_estimate_never_changes_forecast(tmp_path, monkeypatch, error):
    monkeypatch.setattr(m.host, 'EVIDENCE', tmp_path)
    monkeypatch.setattr(m.provider.candidate, 'pinned_storage', lambda *args: m.PIN['candidate_forecast'])
    original = m.os.scandir
    (tmp_path / 'a.deb').write_text('x')
    (tmp_path / 'b.deb').symlink_to(tmp_path / 'a.deb')
    (tmp_path / 'c.log').write_text('xx')
    monkeypatch.setattr(m.os, 'scandir', lambda path: original(tmp_path))
    def command(argv, **kwargs):
        assert argv[:3] == ['docker', 'system', 'df'] and kwargs['timeout'] == 15
        if error:
            raise subprocess.TimeoutExpired('docker', 15)
        return SimpleNamespace(stdout='Images|secret|secret\nBuild Cache|2.01GB|310.2MB (15%)\n')
    monkeypatch.setattr(m.subprocess, 'run', command)
    data = m.storage()
    assert data['shortfall_bytes'] == 116879360 and data['shortfall_inodes'] == 0
    assert data['apt_archive_bytes'] == (tmp_path / 'a.deb').stat().st_blocks * 512
    assert 'secret' not in json.dumps(data)
    assert data['docker_build_cache'] == (None if error else {'size': '2.01GB', 'docker_estimate': '310.2MB (15%)'})
