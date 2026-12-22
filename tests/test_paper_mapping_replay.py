"""Failed-input replay on synthetic observations only. Never contacts a provider."""

import json
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from test_contract_catalog import captures as captures  # noqa: PLC0414
from test_paper_provider_check import load, proof, replace
from test_paper_provider_check import sample_evidence as sample_evidence  # noqa: PLC0414
from test_robinhood_read_mapping import schemas as schemas  # noqa: PLC0414

from app.mixed import feed_readiness as native

m = load('paper-mapping-replay')


def rejected(evidence, damage):
    catalog, inputs, config, schema, session = evidence
    report = json.loads((inputs / 'report.json').read_bytes())
    path = inputs / 'sample-3-capture.json'
    capture = native.CaptureResult.model_validate_json(path.read_bytes())
    options = capture.observations[2]
    quotes = options['raw']['structuredContent']['data']['results']
    quote = quotes[0]['quote']
    if damage == 'crossed':
        quote['bid_price'] = '2.00'
    elif damage == 'future':
        quote['updated_at'] = (native.instant(options['received_at']) + timedelta(microseconds=1)).isoformat()
    elif damage == 'december':
        capture.observations[1]['received_at'] = (capture.collected_at - timedelta(milliseconds=100)).isoformat()
        for row in capture.observations:
            row['attempted_at'] = capture.started_at.isoformat()
            row['elapsed_seconds'] = (native.instant(row['received_at']) - capture.started_at).total_seconds() + .002
        for row, ms in zip(quotes[:2], (540, 545), strict=True):
            row['quote']['updated_at'] = (capture.collected_at + timedelta(milliseconds=ms)).isoformat()
    elif damage == 'lead':
        options['received_at'] = (capture.collected_at - timedelta(milliseconds=300)).isoformat()
        quote['updated_at'] = (capture.collected_at - timedelta(milliseconds=200)).isoformat()
    elif damage == 'source':
        quote['updated_at'] = 'private'
    elif damage == 'negative':
        quote['ask_price'] = '-0.01'
    elif damage == 'decimal':
        quote['ask_price'] = 'private'
    elif damage == 'receipt':
        options['received_at'] = 'private'
    elif damage == 'outside':
        options['received_at'] = (capture.started_at - timedelta(microseconds=1)).isoformat()
    elif damage == 'identity':
        quote['instrument_id'] = 'private'
    elif damage == 'duplicate':
        quote['instrument_id'] = quotes[1]['quote']['instrument_id']
    elif damage == 'missing':
        quotes.pop()
    base = native.FeedPolicy.model_validate_json(config.read_bytes())
    artifacts = [json.loads((catalog / name).read_bytes()) for name in
                 ('contracts.json', 'quotes-1.json', 'quotes-2.json', 'quotes-3.json')]
    policy, _ = native.diagnostic_policy(base, artifacts[0], artifacts[1:], native.date.fromisoformat(session),
                                          native.XNYSCalendar())
    result = native.assess(policy, native.ReadSchemas.model_validate_json(schema.read_bytes()), capture.plan,
                           policy.candidates, capture, native.instant(report['samples'][2]['checked_at']))
    assert result['issues'] and result['issues'][0].endswith(':NATIVE_MAPPING_REJECTED')
    report.update(status='INPUTS_UNAVAILABLE', usable_samples=2)
    report['samples'][2] = result
    replace(path, capture.model_dump(mode='json'))
    replace(inputs / 'sample-3-result.json', result)
    replace(inputs / 'report.json', report)
    return catalog, inputs, config.parent, session


@pytest.mark.parametrize('damage,reason', [
    ('crossed', 'CROSSED_OPTION'), ('negative', 'NEGATIVE_ASK'), ('decimal', 'INVALID_DECIMAL'),
    ('future', 'SOURCE_AFTER_RECEIPT'), ('receipt', 'INVALID_RECEIPT'), ('outside', 'RECEIPT_OUTSIDE_CAPTURE'),
    ('source', 'INVALID_SOURCE_CLOCK'), ('lead', 'SOURCE_AFTER_RECEIPT'),
    ('identity', 'UNREQUESTED_ID'), ('duplicate', 'DUPLICATE_ID'), ('missing', 'MISSING_SUBJECT'),
])
def test_reproduce_only_original_rejection(sample_evidence, damage, reason):
    args = rejected(sample_evidence, damage)
    before = {p: p.read_bytes() for p in args[2].rglob('*.json')}
    result = m.replay(*args)
    assert result['reason'] == reason
    assert 'private' not in json.dumps(result)
    if damage == 'future':
        assert result['lead'] == 'UP_TO_10_MS' and result['clock'] == 'AFTER_CHECK'
    if damage == 'lead':
        assert result['lead'] == 'UP_TO_100_MS' and result['clock'] == 'BY_COLLECTION'
    with pytest.raises(ValueError, match='INPUT_REPORT_BINDING_CHANGED'):
        proof.verify(*sample_evidence)
    assert before == {p: p.read_bytes() for p in args[2].rglob('*.json')}


@pytest.mark.parametrize('damage', ['success', 'missing', 'timestamp', 'changed_sample', 'changed_plan',
                                    'duplicate', 'status', 'config', 'report'])
def test_replay_rejects_inconsistent_evidence(sample_evidence, damage):
    catalog, inputs, config, _, session = sample_evidence
    if damage != 'success':
        rejected(sample_evidence, 'future')
    path = inputs / 'sample-3-capture.json'
    if damage == 'missing':
        path.unlink()
    elif damage in ('timestamp', 'changed_sample', 'duplicate'):
        if damage == 'changed_sample':
            path = inputs / 'sample-1-capture.json'
        raw = json.loads(path.read_bytes())
        if damage == 'duplicate':
            raw['request_id'] = json.loads((inputs / 'sample-1-capture.json').read_bytes())['request_id']
        else:
            raw['observations'][2]['received_at'] = raw['started_at']
        replace(path, raw)
    elif damage == 'changed_plan':
        replace(inputs / 'sample-3-plan.json', {})
    elif damage in ('status', 'report'):
        path = inputs / 'report.json'
        report = json.loads(path.read_bytes())
        if damage == 'report':
            report['samples'][2]['reads'][2]['error_class'] = 'wrong'
        else:
            report['orders_submitted'] = False
        replace(path, report)
    elif damage == 'config':
        replace(config, {})
    with pytest.raises((ValueError, OSError)):
        m.replay(catalog, inputs, config.parent, session)


@pytest.fixture
def host_case(tmp_path, monkeypatch):
    admin = load('paper-schema-provider')
    p, h = admin.provider, admin.host
    job, output = tmp_path / 'job', tmp_path / 'trade-bot-provider-12345678'
    config = tmp_path / 'config'
    catalog, inputs = tmp_path / 'trade-bot-options-proof-abcdefgh', tmp_path / 'trade-bot-readiness-abcdefgh'
    for root in (job, output, catalog, inputs, config):
        root.mkdir(mode=0o700)
    monkeypatch.setattr(m, 'CAPTURE_ROOT', tmp_path)
    monkeypatch.setattr(admin, 'JOB', job)
    monkeypatch.setattr(h, 'EVIDENCE', tmp_path)
    monkeypatch.setattr(admin, 'private', Mock())
    monkeypatch.setattr(p.connected, 'private', Mock())
    monkeypatch.setattr(p.connected, 'STATE', tmp_path)
    monkeypatch.setattr(p, 'identities', Mock())
    h.save(job / 'launch.json', {'directory': str(output)})
    files = {}
    for name in ('policy', 'schemas'):
        path = config / (name + '.json')
        h.save(path, {})
        files[str(path)] = p.recovery.sha(path)
    for name in ('contracts', 'quotes-1', 'quotes-2', 'quotes-3'):
        h.save(catalog / (name + '.json'), {})
    for i in (1, 2, 3):
        for name in ('plan', 'capture', 'result'):
            h.save(inputs / f'sample-{i}-{name}.json', {})
    stages = []
    pin = {k: admin.PIN[k] for k in ('image_id', 'release')}
    for stage, status in zip(('window', 'catalog', 'inputs'),
                             ('WINDOW_OPEN', 'CATALOG_CAPTURED', 'INPUTS_UNAVAILABLE'), strict=True):
        data = {'status': status, 'target_session': m.SESSION}
        if stage == 'inputs':
            data['samples'] = [{}, {}, {'reads': [{'reason': 'NATIVE_MAPPING_REJECTED',
                'tool': m.TOOLS[2], 'error_class': 'ValueError', 'raw': 'private detail'}]}]
            h.save(inputs / 'report.json', data)
            data.update(evidence_directory=str(inputs), **pin)
        elif stage == 'catalog':
            h.save(catalog / 'report.json', data)
            data.update(evidence_directory=str(catalog))
        path = output / (stage + '.json')
        h.save(path, data)
        stages.append({'stage': stage, 'status': status, 'sha256': p.recovery.sha(path)})
    record = {'version': 'paper-provider-check-v1', 'unit': output.name + '.service', 'status': 'BLOCKED',
              'target_session': m.SESSION, 'catalog': str(catalog), 'inputs': str(inputs), 'stages': stages,
              'active_stage': 'inputs', 'configuration_sha256': files, 'harness_release': m.HELPER,
              'live_enabled': False, 'trading_ready': False, 'daily_paper_resumed': False, 'owner_modified': False,
              'full_release_qualified': False, 'metadata_requests': 0, 'model_calls': 0, 'orders_submitted': 0, **pin}
    h.save(output / 'provider.json', record)
    docker = Mock(return_value=SimpleNamespace(returncode=0, stdout=json.dumps({
        'reason': 'CROSSED_OPTION', 'body': 'private detail'})))
    monkeypatch.setattr(p.connected.h, 'docker', docker)
    return admin, output, record, docker


def test_read_only_pinned_host(host_case):
    admin, output, record, docker = host_case
    result = m.inspect_saved(admin)
    assert result == {'tool': 'get_option_quotes', 'sample': 3, 'error': 'ValueError',
                      'reason': 'CROSSED_OPTION'}
    admin.provider.identities.assert_called_once_with(output, record)
    docker.assert_called_once()
    args, kwargs = docker.call_args
    assert kwargs == {'timeout': 60}
    assert args[:7] == ('run', '--rm', '--pull=never', '--network', 'none', '--log-driver', 'none')
    mounts = [args[i + 1] for i, arg in enumerate(args) if arg == '--mount']
    assert len(mounts) == 5 and all(s.endswith(',readonly') for s in mounts)
    assert '--read-only' in args and 'TRADER_LIVE_ENABLED=false' in args
    assert all(key not in str(args) for key in ('oauth', 'model_key', '/auth', '/owner', '/data', 'docker.sock'))
    assert args[-7:] == (admin.PIN['image_id'], 'python', '-IB', '-W', 'error', '/replay.py', '--inside')


@pytest.mark.parametrize('change', ['inputs', 'window', 'catalog', 'version', 'target_session',
                                    'image_id', 'harness_release', 'live_enabled', 'metadata_requests',
                                    'config', 'redirect', 'during', 'unknown_code', 'container_error'])
def test_host_refuses_mismatch_or_untrusted_output(host_case, change):
    admin, output, record, docker = host_case
    if change in ('inputs', 'window', 'catalog'):
        replace(output / (change + '.json'), {})
    elif change == 'config':
        replace(output.parent / 'config/policy.json', {'changed': True})
    elif change == 'during':
        def mutate(*args, **kwargs):
            replace(output.parent / 'trade-bot-readiness-abcdefgh/sample-2-capture.json', {'changed': True})
            return docker.return_value
        docker.side_effect = mutate
    elif change == 'unknown_code':
        docker.return_value.stdout = json.dumps({'reason': 'private detail'})
    elif change == 'container_error':
        docker.return_value.returncode = 1
    else:
        if change == 'redirect':
            record['inputs'] = '/unexpected'
        else:
            record[change] = 'wrong'
        replace(output / 'provider.json', record)
    with pytest.raises(ValueError, match='EVIDENCE_MISMATCH'):
        m.inspect_saved(admin)
    assert docker.call_count == int(change in ('during', 'unknown_code', 'container_error'))


def test_sample_clocks_show_all_peers_with_separate_receipts(sample_evidence):
    catalog, inputs, config, session = rejected(sample_evidence, 'december')
    info = m.replay(catalog, inputs, config, session)
    assert info['lead'] == 'UP_TO_1_S' and info['clock'] == 'AFTER_CHECK'
    first, second, third = m.bounded_clocks(info['sample_clocks'])
    assert first == second
    assert first['ahead'] == 0 and first['option_max_ms'] == -1000
    assert first['wall_gap_ms'] is None
    assert third == {'options': 4, 'ahead': 2, 'after_check': 2, 'whole_second': 2,
                     'option_max_ms': 545, 'equity_max_ms': -900, 'wall_gap_ms': 2}
    with pytest.raises(ValueError, match='EVIDENCE_MISMATCH'):
        m.bounded_clocks([first, second, third | {'raw': 'private'}])
    with pytest.raises(ValueError, match='EVIDENCE_MISMATCH'):
        m.bounded_clocks([first, second, third | {'options': 'private'}])


@pytest.mark.parametrize('service,body,expected', [
    ('chrony', 'System time     : 0.001234000 seconds slow of NTP time', {'chrony_abs_correction_ms': 1.234}),
    ('systemd-timesyncd', '         Offset: -353us', {'timesyncd_abs_offset_ms': 0.353}),
    ('systemd-timesyncd', 'Offset: +4.1ms', {'timesyncd_abs_offset_ms': 4.1}),
    ('systemd-timesyncd', 'Offset: +0.2s', {'timesyncd_abs_offset_ms': 200}),
    ('systemd-timesyncd', 'Offset: private', {}),
    ('other', 'private', {}),
])
def test_clock_status_only_discloses_local_metrics(monkeypatch, service, body, expected):
    def run(args, **kwargs):
        assert kwargs['timeout'] == 5 and kwargs['capture_output'] and kwargs['check']
        if args[:2] == ('timedatectl', 'show'):
            assert args[2:] == ('--property=NTPSynchronized', '--value')
            return SimpleNamespace(stdout='yes\n')
        if args[:2] == ('systemctl', 'is-active'):
            return SimpleNamespace(stdout='active' if args[2] == service + '.service' else 'inactive')
        assert args in (('chronyc', '-n', '-h', '/run/chrony/chronyd.sock', 'tracking'),
                        ('timedatectl', '--no-pager', 'timesync-status'))
        return SimpleNamespace(stdout='Server: private\n' + body + '\n')
    monkeypatch.setattr(m.subprocess, 'run', run)
    assert m.current_clock() == {'synchronized': True, **expected}
    monkeypatch.setattr(m.subprocess, 'run', Mock(side_effect=OSError('private')))
    assert m.current_clock() == {'synchronized': None}
