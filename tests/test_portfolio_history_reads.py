"""One current evidence read preserves every original approval and attempt check."""

import asyncio
import json

import pytest
from test_portfolio_controls import NOW, owned, stock

from app.mixed import portfolio_store


def prepare(engine, symbol):
    proposal, quote = stock(symbol)
    result = engine.prepare_stock('entry-' + symbol, proposal, quote, now=NOW)
    assert result['status'] == 'PREPARED', result
    return result['client_id'], quote


def test_history_reads_approval_events_once_and_does_not_retain_the_view(tmp_path):
    with owned(tmp_path) as (engine, _):
        first, _ = prepare(engine, 'SPY')
        prepare(engine, 'QQQ')
        with engine.journal.write() as db:
            queries = []
            db.set_trace_callback(queries.append)
            view = portfolio_store.history(engine, db, engine.portfolio_policy, NOW)
            db.set_trace_callback(None)
            assert len(view.reservations) == 2
            proof_reads = [q for q in queries if 'SELECT' in q and 'FROM execution_events' in q
                           and 'PORTFOLIO_RESERVED' in q]
            assert len(proof_reads) == 1
            assert 'PORTFOLIO_ATTEMPT_STARTED' in proof_reads[0]
            rows = db.execute('SELECT * FROM execution_portfolio_orders ORDER BY rowid').fetchall()
            direct = [portfolio_store.verify_order(engine, db, engine.portfolio_policy, r) for r in rows]
            assert [r.intent for r in view.reservations] == direct
            db.execute("UPDATE execution_events SET payload='{}' "
                       "WHERE client_id=? AND kind='PORTFOLIO_RESERVED'", (first,))
            with pytest.raises(ValueError, match='ORIGINAL_APPROVAL_EVIDENCE_CHANGED'):
                portfolio_store.history(engine, db, engine.portfolio_policy, NOW)


@pytest.mark.parametrize('damage', [
    'missing_approval', 'duplicate_approval', 'approval_payload', 'approval_time',
    'missing_attempt', 'duplicate_attempt', 'attempt_time', 'attempt_play', 'history_shape',
])
def test_batched_and_individual_replay_reject_the_same_damaged_evidence(tmp_path, damage):
    with owned(tmp_path) as (engine, _):
        client, quote = prepare(engine, 'SPY')
        assert asyncio.run(engine.dispatch_stock(client, quote, now=NOW)) == 'OPEN'
        with engine.journal.write() as db:
            kind = 'PORTFOLIO_ATTEMPT_STARTED' if 'attempt' in damage else 'PORTFOLIO_RESERVED'
            if damage.startswith('missing_'):
                db.execute('DELETE FROM execution_events WHERE client_id=? AND kind=?', (client, kind))
            elif damage.startswith('duplicate_'):
                db.execute('INSERT INTO execution_events(occurred_at,kind,client_id,payload) '
                           'SELECT occurred_at,kind,client_id,payload FROM execution_events '
                           'WHERE client_id=? AND kind=?', (client, kind))
            elif damage.endswith('_time'):
                db.execute("UPDATE execution_events SET occurred_at='2026-01-01T00:00:00+00:00' "
                           'WHERE client_id=? AND kind=?', (client, kind))
            elif damage == 'attempt_play':
                db.execute('UPDATE execution_events SET payload=? WHERE client_id=? AND kind=?',
                           (json.dumps({'play_id': 'another-play'}), client, kind))
            elif damage == 'history_shape':
                row = db.execute('SELECT approval_json FROM execution_portfolio_orders WHERE client_id=?',
                                 (client,)).fetchone()
                approval = json.loads(row[0]); approval['history']['policy']['capital'] = 'invalid'
                db.execute('UPDATE execution_portfolio_orders SET approval_json=? WHERE client_id=?',
                           (json.dumps(approval), client))
                db.execute('UPDATE execution_events SET payload=? WHERE client_id=? AND kind=?',
                           (json.dumps({'play_id': client, 'approval': approval}), client, kind))
            else:
                db.execute("UPDATE execution_events SET payload='{}' WHERE client_id=? AND kind=?",
                           (client, kind))
            row = db.execute('SELECT * FROM execution_portfolio_orders WHERE client_id=?', (client,)).fetchone()
            with pytest.raises(ValueError) as direct:
                portfolio_store.verify_order(engine, db, engine.portfolio_policy, row)
            with pytest.raises(type(direct.value)) as batched:
                portfolio_store.history(engine, db, engine.portfolio_policy, NOW)
            assert str(batched.value) == str(direct.value)
