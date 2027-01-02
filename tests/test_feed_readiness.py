"""Native wire mappings with synthetic clocks; never real-provider acceptance."""

import asyncio
import copy
import json
from datetime import UTC, date, datetime, timedelta

import pytest
from test_contract_catalog import captures as captures  # noqa: PLC0414
from test_observed_profile_lifecycle import market_reader
from test_robinhood_read_mapping import schemas as schemas  # noqa: PLC0414

from app.mixed import feed_readiness as m
from app.mixed.simulation_profile import configuration
from app.options.read_capture import CaptureProgress
from app.robinhood.schedule import XNYSCalendar

TARGET = date(2026, 10, 28)
AT = datetime(2026, 10, 28, 14, 15, tzinfo=UTC)


def setup(captures):
    base = configuration()[1]
    before = base.model_dump_json()
    policy, hashes = m.diagnostic_policy(base, captures[0], captures[1:], TARGET, XNYSCalendar())
    assert base.model_dump_json() == before
    assert policy.scope_binding is None and policy.swing_history is None
    return policy, hashes


def run(tmp_path, policy, schemas, *, at=AT, change=None):
    now, calls, pauses = [at], [], []

    async def reader(capture_policy, **request):
        calls.append(request['plan'])
        result = await market_reader(now[0], policy)(capture_policy, **request)
        now[0] += timedelta(seconds=1)
        if change:
            result = change(result)
        return result

    async def pause(seconds):
        pauses.append(seconds)
        now[0] += timedelta(seconds=seconds)

    tmp_path.chmod(0o700)
    result = asyncio.run(m.probe(policy, schemas, TARGET, tmp_path, reader=reader,
                                clock_source=lambda: now[0], pause=pause))
    return result, calls, pauses


def test_three_original_plan_samples_without_owner_or_execution(tmp_path, captures, schemas):
    policy, _ = setup(captures)
    report, calls, pauses = run(tmp_path, policy, schemas)
    assert report['status'] == 'INPUTS_OBSERVED'
    assert report['usable_samples'] == report['attempted_samples'] == report['planned_samples'] == 3
    assert report['requested_tool_calls'] == 9 and len(pauses) == 2
    assert report['owner_modified'] is report['trading_ready'] is report['live_enabled'] is False
    assert report['entitlement'] == 'UNKNOWN'
    assert report['model_calls'] == report['orders_submitted'] == 0
    assert all([c.tool for c in p.calls] ==
               ['get_equity_historicals', 'get_equity_quotes', 'get_option_quotes'] for p in calls)
    reads = report['samples'][0]['reads']
    assert {h['symbol'] for h in reads[0]['histories']} == {'SPY', 'QQQ'}
    assert all(h['complete'] for h in reads[0]['histories'])
    assert len(reads[2]['quotes']) == 4
    assert all(q['source_age_at_check_seconds'] == 1 for r in reads[1:] for q in r['quotes'])
    original = json.loads((tmp_path / 'sample-1-capture.json').read_text())
    assert original['observations'][2]['raw']['structuredContent']['data']['results'][0]['quote']['updated_at'] == AT.isoformat()
    assert len(list(tmp_path.iterdir())) == 9


@pytest.mark.parametrize('at,reason', [
    (AT.replace(hour=12), 'MARKET_CLOSED'),
    (AT.replace(hour=13, minute=32), 'FIRST_COMPLETED_BAR_PENDING'),
    (AT.replace(day=31), 'MARKET_CLOSED'),
    (AT + timedelta(days=1), 'TARGET_SESSION_MISMATCH'),
])
def test_off_session_or_incomplete_first_bar_spends_no_calls(tmp_path, captures, schemas, at, reason):
    report, calls, pauses = run(tmp_path, setup(captures)[0], schemas, at=at)
    assert report['status'] == 'NOT_TESTED' and report['reason'] == reason
    assert report['attempted_samples'] == 0 and calls == pauses == []


@pytest.mark.parametrize('damage,issue', [
    ('stale', 'options:QUOTE_AGE_EXCEEDS_DIAGNOSTIC_TARGET'),
    ('future', 'options:NATIVE_MAPPING_REJECTED'),
    ('identity', 'options:NATIVE_MAPPING_REJECTED'),
    ('missing_quote', 'options:NATIVE_MAPPING_REJECTED'),
    ('missing_bar', 'history:INCOMPLETE_OR_INTERPOLATED_BARS'),
    ('interpolated', 'history:INCOMPLETE_OR_INTERPOLATED_BARS'),
    ('no_receipt_clock', 'equities:NATIVE_MAPPING_REJECTED'),
    ('future_receipt', 'equities:NATIVE_MAPPING_REJECTED'),
    ('missing_read', 'READ_COVERAGE_INCOMPLETE'),
    ('partial', 'CAPTURE_FAILED'),
    ('identity_binding', 'CAPTURE_OR_VALIDATION_FAILED'),
])
def test_first_failure_stops_and_keeps_original_evidence(tmp_path, captures, schemas, damage, issue):
    def change(result):
        value = result.model_dump()
        observations = value['observations']
        options = observations[2]['raw']['structuredContent']['data']['results']
        bars = observations[0]['raw']['structuredContent']['data']['results'][0]['bars']
        if damage in ('stale', 'future'):
            options[0]['quote']['updated_at'] = (AT + timedelta(seconds=-6 if damage == 'stale' else 2)).isoformat()
        elif damage == 'identity':
            options[0]['quote']['instrument_id'] = 'unrequested-option'
        elif damage == 'missing_quote':
            options.pop()
        elif damage == 'missing_bar':
            bars.pop(0)
        elif damage == 'interpolated':
            bars[0].update(interpolated=True, volume=0)
        elif damage == 'no_receipt_clock':
            observations[1].pop('received_at')
        elif damage == 'future_receipt':
            observations[1]['received_at'] = (AT + timedelta(seconds=2)).isoformat()
        elif damage == 'missing_read':
            observations.pop()
        elif damage == 'partial':
            value.update(status='FAILED', error_class='TimeoutError')
        elif damage == 'identity_binding':
            value['policy_sha256'] = 'b' * 64
        return type(result).model_validate(value)
    report, calls, pauses = run(tmp_path, setup(captures)[0], schemas, change=change)
    assert report['status'] == 'INPUTS_UNAVAILABLE'
    assert report['attempted_samples'] == 1 and report['usable_samples'] == 0
    assert len(calls) == 1 and pauses == []
    assert issue in report['samples'][0]['issues']
    assert (tmp_path / 'sample-1-capture.json').exists()


def test_insufficient_quota_or_expired_candidates_never_read(tmp_path, captures, schemas):
    policy, _ = setup(captures)
    limited = policy.model_copy(update={'calls_per_minute': 8})
    report, calls, _ = run(tmp_path, limited, schemas)
    assert report['reason'] == 'READ_BUDGET_TOO_LOW' and not calls
    expired = policy.model_copy(update={'candidates': ()})
    with pytest.raises(ValueError, match='COMPLETE_DEGEN_READ_PLAN_REQUIRED'):
        run(tmp_path, expired, schemas)


def test_native_connect_failure_keeps_stage_without_secret_or_retry(tmp_path, captures, schemas):
    async def reader(*args, **kwargs):
        exc = TimeoutError('private token must not be printed')
        exc.capture_progress = CaptureProgress(request_id='a' * 32, stage='CONNECT', completed_reads=0)
        raise exc
    tmp_path.chmod(0o700)
    report = asyncio.run(m.probe(setup(captures)[0], schemas, TARGET, tmp_path,
                                reader=reader, clock_source=lambda: AT))
    assert report['attempted_samples'] == 1
    assert report['samples'][0]['capture_progress']['stage'] == 'CONNECT'
    assert report['samples'][0]['failure']['causes'][0]['error_class'] == 'TimeoutError'
    assert 'private token' not in json.dumps(report)


def test_cancel_is_not_swallowed_or_retried(tmp_path, captures, schemas):
    async def reader(*args, **kwargs):
        raise asyncio.CancelledError
    tmp_path.chmod(0o700)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(m.probe(setup(captures)[0], schemas, TARGET, tmp_path,
                            reader=reader, clock_source=lambda: AT))


def test_late_capture_is_not_accepted_after_close(tmp_path, captures, schemas):
    report, calls, _ = run(tmp_path, setup(captures)[0], schemas,
                           at=AT.replace(hour=19, minute=59, second=59))
    assert len(calls) == 1 and report['usable_samples'] == 0
    assert 'CAPTURE_FINISHED_OUTSIDE_SESSION' in report['samples'][0]['issues']


def test_proposed_catalog_preserves_base_and_rejects_different_target(captures):
    original = copy.deepcopy(captures)
    setup(captures)
    assert captures == original
    with pytest.raises(ValueError, match='Same-day'):
        m.diagnostic_policy(configuration()[1], captures[0], captures[1:], date(2026, 10, 29), XNYSCalendar())


def test_failure_denominator_includes_prior_success(tmp_path, captures, schemas):
    count = 0
    def change(result):
        nonlocal count
        count += 1
        if count == 2:
            raise TimeoutError('not public')
        return result
    report, calls, pauses = run(tmp_path, setup(captures)[0], schemas, change=change)
    assert report['status'] == 'INPUTS_UNAVAILABLE'
    assert (report['usable_samples'], report['attempted_samples'], report['planned_samples']) == (1, 2, 3)
    assert len(calls) == 2 and len(pauses) == 1


def test_cli_retains_bound_report_and_cannot_overwrite_evidence(tmp_path, captures, schemas, monkeypatch, capsys):
    catalog, output = tmp_path / 'catalog', tmp_path / 'output'
    for path in (tmp_path, catalog, output):
        path.chmod(0o700) if path.exists() else path.mkdir(mode=0o700)
    for name, value in zip(('contracts.json', 'quotes-1.json', 'quotes-2.json', 'quotes-3.json'), captures, strict=True):
        m.save(catalog / name, value)
    base = configuration()[1]
    m.save(tmp_path / 'policy.json', base.model_dump(mode='json'))
    m.save(tmp_path / 'schemas.json', schemas.model_dump(mode='json'))
    before = {p: p.read_bytes() for p in [*catalog.iterdir(), tmp_path / 'policy.json', tmp_path / 'schemas.json']}
    real_probe = m.probe
    async def probe(policy, schemas, target, directory, **kwargs):
        now = [AT]
        async def reader(capture_policy, **request):
            value = await market_reader(now[0], policy)(capture_policy, **request)
            now[0] += timedelta(seconds=1)
            return value
        async def pause(seconds):
            now[0] += timedelta(seconds=seconds)
        return await real_probe(policy, schemas, target, directory, **kwargs, reader=reader,
                                clock_source=lambda: now[0], pause=pause)
    monkeypatch.setattr(m, 'probe', probe)
    args = ['--policy', str(tmp_path / 'policy.json'), '--schemas', str(tmp_path / 'schemas.json'),
            '--capture-directory', str(catalog), '--target-session', TARGET.isoformat(), '--directory', str(output)]
    assert m.main(args) == 0
    report = json.loads(capsys.readouterr().out)
    assert report['catalog_capture_hashes'] and report['base_policy_sha256'] == m.digest(base.model_dump(mode='json'))
    assert report == json.loads((output / 'report.json').read_text())
    saved = {p: p.read_bytes() for p in output.iterdir()}
    assert m.main(args) == 2
    assert json.loads(capsys.readouterr().out)['status'] == 'INPUTS_UNAVAILABLE'
    assert {p: p.read_bytes() for p in output.iterdir()} == saved
    assert {p: p.read_bytes() for p in before} == before


def test_future_option_blocks_entry_preserves_evidence_and_recovers_on_normal_poll(tmp_path, captures, schemas):
    from app.mixed.continuous_feed import ContinuousFeed
    from app.options.runtime import read_packet

    policy, _ = setup(captures)
    directory = tmp_path / 'feed'
    originals = []

    def reader(at, index):
        async def capture(cp, **request):
            result = await market_reader(at, policy)(cp, **request)
            if index == 0:
                options = result.observations[2]
                future = m.instant(options['received_at']) + timedelta(milliseconds=540)
                options['raw']['structuredContent']['data']['results'][0]['quote']['updated_at'] = future.isoformat()
            result = result.model_copy(update={'request_id': str(index + 1) * 32})
            originals.append(result.model_dump(mode='json'))
            return result
        return capture

    for index in (0, 1):
        at = AT + timedelta(seconds=index * policy.poll_seconds)
        feed = ContinuousFeed(directory, policy, schemas, create=index == 0)
        try:
            result = asyncio.run(feed.tick(now=at, reader=reader(at, index), source_settings=configuration()[0],
                                           window=XNYSCalendar().current_window(at)))
            assert result['status'] == 'DELIVERED'
            packet = read_packet(directory / 'feed.json')
            assert packet.kind == ('MARKET' if index == 0 else 'CYCLE')
            assert bool(packet.frame.histories) == bool(index)
            assert all(q.source_at == at for q in packet.frame.quotes)
            assert len(packet.frame.quotes) == len(policy.candidates) - 1 + index
            if index == 0:
                missing = originals[0]['plan']['calls'][2]['arguments']['instrument_ids'][0]
                assert 'UNUSABLE_OPTION:' + missing in packet.coverage_issues
                assert all(q.instrument.instrument_id != missing for q in packet.frame.quotes)
                limited = asyncio.run(feed.tick(now=at + timedelta(seconds=1), reader=reader(at, index)))
                assert limited['status'] == 'RATE_LIMITED'
            else:
                assert len(originals) == 2
                rows = feed.db.execute('SELECT raw_json FROM attempts ORDER BY sequence')
                assert [json.loads(row[0]) for row in rows] == originals
        finally:
            feed.close()
