"""Exercise the daily host using native proposals, reviews and collector delivery."""
import asyncio
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

import pytest
from test_combined_session_feed import reader
from test_contract_catalog import captures as captures  # noqa: PLC0414
from test_paper_daily import daily, reviewed_day
from test_robinhood_read_mapping import schemas as schemas  # noqa: PLC0414
from test_swing_binding import original

from app.mixed import daily_plan, feed_rollover
from app.mixed.continuous_feed import ContinuousFeed
from app.mixed.price_options_profile import proposal as upgrade
from app.mixed.simulation_catalog import proposal
from app.mixed.simulation_profile import configuration
from app.mixed.swing_binding import bind_sources
from app.options.runtime import read_packet
from app.options.runtime_cli import initialize
from app.robinhood.schedule import XNYSCalendar

AT = datetime(2026, 10, 28, 15, tzinfo=UTC)


def test_degen_preparation_survives_lost_enrollment_reply(tmp_path, captures, schemas, monkeypatch):
    settings, base = configuration()
    settings = upgrade(settings)[0]
    owner, feed = tmp_path / 'owner', tmp_path / 'feed'
    key = tmp_path / 'fixture'
    key.write_text('unused')
    key.chmod(0o600)
    settings = type(settings).model_validate(settings.model_dump() | {
        'key_file': str(key), 'runtime': settings.runtime.model_dump() | {'feed_file': str(feed / 'feed.json')}})
    initialize(owner, settings, clock=lambda: AT)
    ContinuousFeed(feed, base, schemas, create=True).close()
    paths = (owner, feed, tmp_path / 'base.json', tmp_path / 'schemas.json')
    for path, value in zip(paths[2:], (base, schemas), strict=True):
        daily.save(path, value.model_dump(mode='json'))
    monkeypatch.setattr(daily.host, 'PROFILE_HOME', tmp_path)
    monkeypatch.setattr(daily.host, 'STATE', tmp_path)
    monkeypatch.setattr(daily, 'private', lambda *a: None)
    (tmp_path / 'sessions').mkdir()
    backend = daily.Backend({'image_id': 'pinned', 'max_feed_recoveries': 2}, tmp_path)
    before = daily_plan.inspect(*paths, now=AT)
    day = {'run_id': 'daily-20261028', 'failures': 1, 'degen_capture': '/captures'}
    persisted, operations = [], []

    def invoke(args):
        operations.append(args[0])
        destination = Path(args[args.index('--next-policy') + 1])
        if args[0] == 'prepare-session':
            assert args[5:] == ['--capture-directory', '/captures']
            proposed, report = proposal(base, captures[0], captures[1:], AT.date())
            daily.save(destination, proposed.model_dump(mode='json'))
            return report
        if args[0] == 'review-session':
            return feed_rollover.review(*paths, destination, AT.date(), clock_source=lambda: AT)[0]
        assert args[0] == 'enroll-session' and len(persisted) == 1
        feed_rollover.apply(*paths, destination, AT.date(), expected_review=args[-1], clock_source=lambda: AT)
        raise ConnectionError('lost response')

    monkeypatch.setattr(backend, 'invoke', invoke)
    with pytest.raises(ConnectionError):
        backend.prepare(day, before, lambda: persisted.append(deepcopy(day)))
    assert operations == ['prepare-session', 'review-session', 'enroll-session']
    after = daily_plan.inspect(*paths, now=AT)
    assert after['receipt'] and after['swing_history_enrolled']
    assert persisted[0]['degen_review'] == daily.degen_binding(after, 'pinned', after['receipt'])
    assert after['owner_state'] == before['owner_state']
    collector = ContinuousFeed(feed, base, schemas)
    try:
        result = asyncio.run(collector.tick(now=AT, reader=reader(AT), source_settings=settings,
                                            window=XNYSCalendar().current_window(AT)))
        assert result['status'] == 'DELIVERED'
        packet = read_packet(feed / 'feed.json')
        assert packet.kind == 'CYCLE' and packet.frame.histories
        assert {q.instrument.contract.underlying for q in packet.frame.quotes} == {'SPY', 'QQQ'}
        assert packet.frame.swing_unavailable and not packet.frame.swing_batches and not packet.frame.swing
        assert all(stock.swing is None for stock in packet.frame.stocks)
        assert packet.frame.scope is packet.action is None
    finally:
        collector.close()


def test_complete_positive_dte_batch_is_required_even_with_valid_stock_sources():
    snapshot, policy, _ = original()
    assert bind_sources(snapshot, policy, created_at=snapshot.captured_at).stocks
    items = []
    for item in policy.candidates:
        value = item.model_dump()
        contract = value['contract']
        shift = contract['expiration'] - snapshot.target_session
        for field in ('expiration', 'last_trading_at', 'expires_at', 'settles_at'):
            contract[field] -= shift
        items.append(value)
    same_day = type(policy).model_validate(policy.model_dump() | {'candidates': items})
    blocked = bind_sources(snapshot, same_day, created_at=snapshot.captured_at)
    assert 'SWING_EXACT_REVIEWED_CONTRACT_CHOICE_REQUIRED:SPY' in blocked.blockers
    assert not (blocked.stocks or blocked.seeds or blocked.batches)


@pytest.mark.parametrize('change', ['expiry', 'missing_qqq', 'scope_binding', 'carry_intents', 'swing_observed_simulation',
                                    'company_earnings', 'swing_batch', 'minimum_dte', 'live'])
def test_mixed_or_incomplete_preparation_refused(captures, change):
    settings, base = configuration()
    runtime = upgrade(settings)[0].model_dump(mode='json')
    policy = proposal(base, captures[0], captures[1:], AT.date())[0].model_dump(mode='json')
    if change == 'expiry':
        policy['candidates'][0]['contract']['expiration'] = '2026-11-20'
    elif change == 'missing_qqq':
        policy['candidates'] = [c for c in policy['candidates'] if c['contract']['underlying'] == 'SPY']
    elif change == 'swing_batch':
        runtime['swing_policy']['family_batch'] = None
    elif change == 'minimum_dte':
        runtime['swing_policy']['minimum_dte'] = 0
    elif change == 'live':
        runtime['limits']['mode'] = 'LIVE'
    else:
        policy[change] = 'present'
    with pytest.raises(ValueError, match='DAILY_DEGEN_CATALOG_REQUIRED'):
        daily.require_degen_catalog(runtime, policy, AT.date().isoformat())


@pytest.mark.parametrize('change', ['unreviewed', 'image_id', 'owner_configuration_sha256',
                                    'session_review_sha256', 'policy_sha256'])
def test_never_adopt_unreviewed_or_changed_session(change, tmp_path, monkeypatch):
    info = {'owner_state': {}, 'target_session': '2026-11-09'}
    day = reviewed_day(info)
    if change == 'unreviewed':
        day.pop('degen_review')
    elif change in ('image_id', 'owner_configuration_sha256'):
        day['degen_review'][change] = 'different'
    else:
        day['receipt'][change] = 'b' * 64
    backend = daily.Backend({'image_id': 'pinned'}, tmp_path)
    monkeypatch.setattr(backend, 'invoke', lambda args: pytest.fail('external call'))
    with pytest.raises(ValueError, match='DAILY_DEGEN_RECEIPT_REQUIRED'):
        backend.launch(day, info, AT, lambda: pytest.fail('dispatch'))


@pytest.mark.parametrize('failure', ['native_scope', 'policy_changed', 'save_failed'])
def test_enrollment_requires_stable_proposal_and_saved_review(captures, tmp_path, monkeypatch, failure):
    settings, base = configuration()
    runtime = upgrade(settings)[0].model_dump(mode='json')
    policy = proposal(base, captures[0], captures[1:], AT.date())[0].model_dump(mode='json')
    monkeypatch.setattr(daily.host, 'PROFILE_HOME', tmp_path)
    monkeypatch.setattr(daily.host, 'STATE', tmp_path)
    monkeypatch.setattr(daily, 'private', lambda *a: None)
    (tmp_path / 'sessions').mkdir()
    (tmp_path / 'owner').mkdir()
    daily.save(tmp_path / 'owner/runtime.json', runtime)
    backend = daily.Backend({'image_id': 'pinned'}, tmp_path)
    target = AT.date().isoformat()
    owner = {'owner_configuration_sha256': 'a' * 64}
    info = {'target_session': target, 'owner_state': owner}
    day = {'run_id': 'daily-20261028', 'failures': 1, 'degen_capture': '/captures'}

    def invoke(args):
        assert args[0] in ('prepare-session', 'review-session')
        destination = Path(args[args.index('--next-policy') + 1])
        if args[0] == 'prepare-session':
            daily.save(destination, policy)
            return {}
        if failure == 'policy_changed':
            daily.save(destination, dict(policy, scope_binding='unexpected'))
        return {'status': 'ROLLOVER_REVIEWED_WITH_ENTRY_BLOCKERS', 'degen_option_configuration_ready': True,
                'binding': {'proposed_sha256': 'b' * 64, 'target_session': target, 'owner_state': owner},
                'entry_blockers': [] if failure == 'native_scope' else sorted(daily.REQUIRED_FAMILY_BLOCKERS),
                'review_sha256': 'c' * 64, 'live_enabled': False}

    def persist():
        assert failure == 'save_failed'
        raise OSError('no space')

    monkeypatch.setattr(backend, 'invoke', invoke)
    if failure == 'save_failed':
        with pytest.raises(OSError, match='no space'):
            backend.prepare(day, info, persist)
    else:
        with pytest.raises(ValueError, match='DAILY_DEGEN_REVIEW_REQUIRED'):
            backend.prepare(day, info, persist)
