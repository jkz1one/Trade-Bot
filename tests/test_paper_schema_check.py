"""Offline December 21 host handoff. No Docker daemon or credential access."""
import hashlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_read_schema_contract import (
    bar_limit_schemas as bar_limit_schemas,
    date_and_chain_schemas as date_and_chain_schemas,
    description_schemas as description_schemas,
    interval_description_schemas as interval_description_schemas,
    notice_schemas as notice_schemas,
    quote_not_found_schemas as quote_not_found_schemas,
    quote_symbol_schemas as quote_symbol_schemas,
)


def module(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).parents[1] / 'scripts' / (name + '.py'))
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


check = module('paper-schema-check')


@pytest.fixture
def payload(quote_not_found_schemas):
    from app.mixed.session_capture import collect

    class Captured(Exception):
        pass

    value = {'schemas': quote_not_found_schemas.model_dump(mode='json')}

    def stop(name, plan):
        assert name == 'context'
        value['plan'] = plan
        raise Captured

    with pytest.raises(Captured):
        collect(None, stop)
    return value


def test_validate_exact_plan_and_preserve_distinct_raw_pin(monkeypatch, payload):
    # Synthetic metadata has the same structure but different descriptions.
    with pytest.raises(ValueError, match='schema identity'):
        check.replay(payload)
    monkeypatch.setattr(check, 'RAW', payload['schemas']['sha256'])
    assert check.replay(payload) == check.PASSED
    payload['plan']['calls'][1]['arguments']['underlying_symbol'] = 'QQQ'
    with pytest.raises(ValueError, match='context plan'):
        check.replay(payload)


@pytest.mark.parametrize('damage', [None, 'receipt', 'wrong_stage', 'read', 'changed_context', 'wrong_path'])
def test_private_evidence_chain_only_passes_schema_and_plan(tmp_path, monkeypatch, payload, damage):
    monkeypatch.setattr(check, 'RAW', payload['schemas']['sha256'])
    provider = tmp_path / 'trade-bot-provider-12345678'
    context = '/root/trade-bot-options-proof-abcdefgh'
    failure = dict(stage='VALIDATE_PLAN', completed_reads=0, schema_sha256=check.RAW,
                   schema_contract_sha256=check.CONTRACT)
    if damage == 'read':
        failure['completed_reads'] = 1
    if damage == 'wrong_stage':
        failure['stage'] = 'MARKET_READ'
    catalog = json.dumps(dict(evidence_directory='/other' if damage == 'wrong_path' else context,
                              failure=failure)).encode()
    last = dict(stage='catalog', sha256=hashlib.sha256(catalog).hexdigest())
    result = dict(status='FAILED', observations=[], **payload,
                  failure=dict(stage='VALIDATE_PLAN', causes=[dict(error_class='SchemaContractChanged')]))
    if damage == 'changed_context':
        result['schemas']['sha256'] = 'f' * 64
    files = {
        tmp_path / check.GATE / 'gate.json': json.dumps(dict(status='BLOCKED', release=check.PRIOR,
                                                             provider_evidence=str(provider))).encode(),
        provider / 'provider.json': json.dumps(dict(status='BLOCKED', release=check.PRIOR,
            target_session='2026-12-21', stages=[last])).encode(),
        provider / 'catalog.json': catalog + (b' ' if damage == 'receipt' else b''),
        Path(context) / 'context.json': json.dumps(dict(result=result, extra='never forward')).encode(),
    }
    checked = []
    preflight = SimpleNamespace(host=SimpleNamespace(EVIDENCE=tmp_path),
        connected=SimpleNamespace(private=lambda p, directory=False: checked.append(p)))
    monkeypatch.setattr(Path, 'stat', lambda path: SimpleNamespace(st_size=len(files[path])))
    monkeypatch.setattr(Path, 'read_bytes', lambda path: files[path])
    if damage:
        with pytest.raises(ValueError):
            check.retained(preflight)
    else:
        assert check.retained(preflight) == payload
        assert set(files) <= set(checked)


@pytest.mark.parametrize('code,stdout', [(0, check.PASSED), (1, check.PASSED), (0, 'OTHER')])
def test_networkless_installed_check(monkeypatch, code, stdout):
    def run(args, **kwargs):
        assert {'--network=none', '--read-only', '--cap-drop=ALL', '--pull=never',
                '--user=10001:10001', '--security-opt=no-new-privileges:true'} <= set(args)
        assert not any(a.startswith(('--mount', '--volume', '-v', '--env')) for a in args)
        assert args[-5:] == ['image', 'python', '-IB', '/opt/trade-bot/scripts/paper-schema-check.py', 'replay']
        assert kwargs['timeout'] == 45 and json.loads(kwargs['input']) == {'plan': 3}
        return SimpleNamespace(returncode=code, stdout=stdout)
    monkeypatch.setattr(check.subprocess, 'run', run)
    if code or stdout != check.PASSED:
        with pytest.raises(ValueError):
            check.isolated('image', {'plan': 3})
    else:
        check.isolated('image', {'plan': 3})


@pytest.mark.parametrize('low', [False, True])
def test_capacity_and_no_rebuild(tmp_path, monkeypatch, low):
    preflight = module('paper-preflight')
    host = preflight.host
    monkeypatch.setattr(check, 'ROOT', tmp_path / 'source')
    monkeypatch.setattr(check, 'STAGE', tmp_path)
    monkeypatch.setattr(check, 'retained', lambda p: {'plan': 3})
    monkeypatch.setattr(check.os, 'geteuid', lambda: 0)
    monkeypatch.setattr(preflight.connected, 'private', lambda *_: None)
    monkeypatch.setattr(preflight.candidate, 'source_identity', lambda path: 'a' * 40)
    monkeypatch.setattr(host, 'command', lambda args: str(tmp_path))
    monkeypatch.setattr(host, 'idle', lambda _: None)
    monkeypatch.setattr(host.resources, 'require_capacity', lambda _: None)
    monkeypatch.setattr(host, 'EVIDENCE', tmp_path)
    fs = SimpleNamespace(f_frsize=1024, f_bavail=(4 * 1024**2) - int(low),
        f_bfree=5 * 1024**2, f_blocks=15 * 1024**2, f_favail=50000, f_ffree=60000, f_files=70000)
    monkeypatch.setattr(check.os, 'statvfs', lambda _: fs)
    calls = []
    monkeypatch.setattr(host.artifact, 'build', lambda *a, **k: calls.append('build') or 'image')
    monkeypatch.setattr(preflight.recovery, 'pinned_runtime',
                        lambda h, root, img: dict(release='a' * 40, image_id=img))
    monkeypatch.setattr(check, 'isolated', lambda img, payload: calls.append((img, payload['plan'])))
    if low:
        with pytest.raises(ValueError, match='Insufficient build space'):
            check.prepare(preflight, {})
        assert not calls
    else:
        check.prepare(preflight, {})
        receipt = json.loads((tmp_path / 'build/check.json').read_bytes())
        assert receipt['status'] == check.PASSED
        assert receipt['candidate_forecast']['status'] == 'INSUFFICIENT_SPACE'
        with pytest.raises(FileExistsError):
            check.prepare(preflight, {})
        assert calls == ['build', ('image', 3)]
