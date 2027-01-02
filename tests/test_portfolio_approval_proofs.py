"""Exact original proof reuse never substitutes for current native accounting."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from types import SimpleNamespace

import pytest
from test_portfolio_controls import NOW, owned
from test_portfolio_history_reads import prepare

from app.mixed import governor, portfolio_store


def count_replays(engine, monkeypatch):
    calls = []
    original = governor._admit_validated_history
    engine._portfolio_approval_proofs = portfolio_store._ApprovalProofCache()

    def tracked(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(governor, '_admit_validated_history', tracked)
    return calls


def test_identical_proofs_survive_transactions_but_current_history_is_rebuilt(tmp_path, monkeypatch):
    with owned(tmp_path) as (engine, _):
        prepare(engine, 'SPY')
        calls = count_replays(engine, monkeypatch)
        with engine.journal.write() as db:
            first = portfolio_store.history(engine, db, engine.portfolio_policy, NOW)
        with engine.journal.read() as db:
            second = portfolio_store.history(engine, db, engine.portfolio_policy, NOW)
        assert first == second and first is not second and len(calls) == 1
        assert first.reservations[0].intent is not second.reservations[0].intent


@pytest.mark.parametrize('damage', ['approval', 'intent', 'event', 'duplicate', 'missing', 'status'])
def test_changed_sql_evidence_cannot_reuse_a_successful_proof(tmp_path, damage):
    with owned(tmp_path) as (engine, _):
        client, _ = prepare(engine, 'SPY')
        with engine.journal.write() as db:
            portfolio_store.history(engine, db, engine.portfolio_policy, NOW)
            db.execute('SAVEPOINT damage')
            if damage in ('approval', 'intent'):
                column = 'approval_json' if damage == 'approval' else 'intent_json'
                db.execute(f'UPDATE execution_portfolio_orders SET {column}=? WHERE client_id=?', ('{}',client))
            elif damage == 'event':
                db.execute("UPDATE execution_events SET payload='{}' WHERE client_id=? AND kind='PORTFOLIO_RESERVED'",(client,))
            elif damage == 'duplicate':
                db.execute("INSERT INTO execution_events(occurred_at,kind,client_id,payload) SELECT occurred_at,kind,client_id,payload FROM execution_events WHERE client_id=? AND kind='PORTFOLIO_RESERVED'",(client,))
            elif damage == 'missing':
                db.execute("DELETE FROM execution_events WHERE client_id=? AND kind='PORTFOLIO_RESERVED'",(client,))
            else:
                db.execute("UPDATE execution_portfolio_orders SET status='FILLED' WHERE client_id=?",(client,))
            with pytest.raises((ValueError, KeyError)):
                portfolio_store.history(engine, db, engine.portfolio_policy, NOW)
            db.execute('ROLLBACK TO damage')
            db.execute('RELEASE damage')
            restored = portfolio_store.history(engine, db, engine.portfolio_policy, NOW)
            assert restored.reservations[0].intent.client_id == client


def test_new_engine_replays_and_policy_or_owner_identity_changes_invalidate(tmp_path, monkeypatch):
    with owned(tmp_path) as (engine, _):
        prepare(engine, 'SPY')
        calls = count_replays(engine, monkeypatch)
        with engine.journal.read() as db:
            portfolio_store.history(engine, db, engine.portfolio_policy, NOW)
            fresh = SimpleNamespace(limits=engine.limits, policy=engine.policy, venue=engine.venue)
            portfolio_store.history(fresh, db, engine.portfolio_policy, NOW)
            assert len(calls) == 2
            changed = engine.portfolio_policy.model_copy(update={'index_exposure_limit': Decimal(1)})
            row = db.execute('SELECT * FROM execution_portfolio_orders').fetchone()
            with pytest.raises(ValueError, match='PORTFOLIO_ORIGINAL_ACCOUNT_CHANGED'):
                portfolio_store.verify_order(engine, db, changed, row)
            old = engine.venue.venue_id
            try:
                engine.venue.venue_id = 'another-venue'
                with pytest.raises(ValueError, match='PORTFOLIO_ORIGINAL_ACCOUNT_CHANGED'):
                    portfolio_store.verify_order(engine, db, engine.portfolio_policy, row)
            finally:
                engine.venue.venue_id = old


def test_rollback_cannot_leave_cached_financial_state(tmp_path):
    with owned(tmp_path) as (engine, _):
        first, _ = prepare(engine, 'SPY')
        second, _ = prepare(engine, 'QQQ')
        with pytest.raises(RuntimeError, match='rollback'), engine.journal.write() as db:
            portfolio_store.history(engine, db, engine.portfolio_policy, NOW)
            db.execute('DELETE FROM execution_portfolio_orders WHERE client_id=?', (second,))
            assert len(portfolio_store.history(engine, db, engine.portfolio_policy, NOW).reservations) == 1
            raise RuntimeError('rollback')
        with engine.journal.read() as db:
            restored = portfolio_store.history(engine, db, engine.portfolio_policy, NOW)
            assert {r.intent.client_id for r in restored.reservations} == {first, second}


def test_returned_models_cannot_poison_proofs_or_hide_current_limits_and_reservations(tmp_path):
    with owned(tmp_path) as (engine, _):
        first_id, _ = prepare(engine, 'SPY')
        second_id, _ = prepare(engine, 'QQQ')
        with engine.journal.write() as db:
            first = portfolio_store.history(engine, db, engine.portfolio_policy, NOW)
            original_quantity = first.reservations[0].intent.quantity
            object.__setattr__(first.reservations[0].intent, 'quantity', Decimal(999))
            db.execute('SAVEPOINT current_state')
            db.execute('UPDATE execution_portfolio_control SET limit_value=1')
            db.execute('DELETE FROM execution_portfolio_orders WHERE client_id=?', (second_id,))
            current = portfolio_store.history(engine, db, engine.portfolio_policy, NOW)
            assert current.policy.max_plays == 1 and first.policy.max_plays == 2
            assert len(current.reservations) == 1
            assert current.reservations[0].intent.client_id == first_id
            assert current.reservations[0].intent.quantity == original_quantity
            db.execute('ROLLBACK TO current_state')
            db.execute('RELEASE current_state')
            restored = portfolio_store.history(engine, db, engine.portfolio_policy, NOW)
            assert restored.policy.max_plays == 2 and len(restored.reservations) == 2


@pytest.mark.parametrize('damage', ['missing', 'duplicate', 'time', 'play'])
def test_warm_attempt_proof_is_rechecked_when_native_attempt_evidence_changes(tmp_path, damage):
    with owned(tmp_path) as (engine, _):
        client, quote = prepare(engine, 'SPY')
        assert asyncio.run(engine.dispatch_stock(client, quote, now=NOW)) == 'OPEN'
        with engine.journal.write() as db:
            portfolio_store.history(engine, db, engine.portfolio_policy, NOW)
            db.execute('SAVEPOINT attempt_damage')
            if damage == 'missing':
                db.execute("DELETE FROM execution_events WHERE client_id=? AND kind='PORTFOLIO_ATTEMPT_STARTED'", (client,))
            elif damage == 'duplicate':
                db.execute("INSERT INTO execution_events(occurred_at,kind,client_id,payload) SELECT occurred_at,kind,client_id,payload FROM execution_events WHERE client_id=? AND kind='PORTFOLIO_ATTEMPT_STARTED'", (client,))
            elif damage == 'time':
                db.execute("UPDATE execution_events SET occurred_at='2026-01-01T00:00:00+00:00' WHERE client_id=? AND kind='PORTFOLIO_ATTEMPT_STARTED'", (client,))
            else:
                db.execute("UPDATE execution_events SET payload='{}' WHERE client_id=? AND kind='PORTFOLIO_ATTEMPT_STARTED'", (client,))
            with pytest.raises((ValueError, KeyError)):
                portfolio_store.history(engine, db, engine.portfolio_policy, NOW)
            db.execute('ROLLBACK TO attempt_damage')
            db.execute('RELEASE attempt_damage')


@pytest.mark.parametrize('capacity', ['none', 'one-proof'])
def test_cache_overflow_and_eviction_preserve_full_replay_and_bound_memory(tmp_path, monkeypatch, capacity):
    with owned(tmp_path) as (engine, _):
        prepare(engine, 'SPY')
        prepare(engine, 'QQQ')
        with engine.journal.read() as db:
            portfolio_store.history(engine, db, engine.portfolio_policy, NOW)
        weights = [value[1] for value in engine._portfolio_approval_proofs.proofs.values()]
        assert len(weights) == 2
        allowance = 0 if capacity == 'none' else max(weights)
        calls = count_replays(engine, monkeypatch)
        monkeypatch.setattr(portfolio_store, '_MAX_REPLAY_BYTES', allowance)
        with engine.journal.read() as db:
            first = portfolio_store.history(engine, db, engine.portfolio_policy, NOW)
            second = portfolio_store.history(engine, db, engine.portfolio_policy, NOW)
            assert first == second and len(calls) == 4
            assert engine._portfolio_approval_proofs.size <= allowance
            if not allowance:
                assert not engine._portfolio_approval_proofs.proofs


def test_concurrent_readers_share_only_immutable_proofs(tmp_path, monkeypatch):
    with owned(tmp_path) as (engine, _):
        prepare(engine, 'SPY')
        calls = count_replays(engine, monkeypatch)
        with engine.journal.read() as db:
            first = portfolio_store.history(engine, db, engine.portfolio_policy, NOW)

        def read():
            with engine.journal.read() as db:
                return portfolio_store.history(engine, db, engine.portfolio_policy, NOW)

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: read(), range(2)))
        assert all(h == first and h is not first for h in results)
        assert len(calls) == 1
