"""Candidate screening is read-only; entry authorization still consumes losses."""

import asyncio
from datetime import datetime, timedelta

import pytest
from test_degen_options import AT
from test_mixed_entry import owner as paid_owner
from test_mixed_selection import quote, stock_frame
from test_mixed_venue import q
from test_portfolio_controls import NOW, get_intent, open_pair, owned
from test_portfolio_selection import coordinator, two_symbols

from app.execution.engine import ExecutionBlocked
from app.mixed import portfolio_loss
from app.mixed.selection import collect
from app.options.engine import EntryModelBlocked


def test_portfolio_candidate_screening_requires_no_writer(tmp_path, monkeypatch):
    with owned(tmp_path, at=AT) as (engine, _):
        frame = two_symbols()
        c = coordinator(engine, [AT], frame)
        before = engine.journal.path.read_bytes()

        def forbidden():
            raise AssertionError("Candidate screening acquired financial writer")

        monkeypatch.setattr(engine.journal, "write", forbidden)
        evidence = {}
        collect(c, "screen", frame, evidence, evaluated_at=AT)
        assert len(evidence["stock_candidates"]) == 2, evidence
        assert engine.journal.path.read_bytes() == before


def close_losses(engine, venue):
    entries, at = open_pair(engine, venue)
    at += timedelta(seconds=1)
    quotes = tuple(q(i, at, bid="89", ask="89.01") for i in entries)
    result = asyncio.run(engine.protective_tick(now=at, stock_quotes=quotes))
    at += timedelta(seconds=1)
    for entry in entries:
        closing = get_intent(engine, result["plays"][entry.client_id]["client_id"])
        venue.fill_stock(
            closing,
            closing.quantity,
            q(closing, at, bid="89", ask="89.01"),
            at,
            fill_id="loss-" + entry.client_id,
        )
    assert engine.reconcile(venue.snapshot(at), now=at)["reconciled"]
    return at


def test_preview_blocks_unconsumed_losses_without_writing_and_refresh_consumes_once(tmp_path):
    with owned(tmp_path) as (engine, venue):
        at = close_losses(engine, venue)
        before = engine.journal.path.read_bytes()
        with engine.journal.read() as db:
            assert (
                db.execute("SELECT count(*) FROM execution_option_loss_outcomes").fetchone()[0] == 0
            )
            for _ in range(2):
                with pytest.raises(
                    ExecutionBlocked, match="NATIVE_LOSS_COOLDOWN.*NATIVE_LOSS_LOCKED"
                ):
                    portfolio_loss.preview_guard(engine, db, engine.portfolio_policy, at, "DEGEN")
        assert engine.journal.path.read_bytes() == before
        for _ in range(2):
            state = engine.refresh_loss_control(now=at)
            assert state["locked"]
        with engine.journal.read() as db:
            assert db.execute("SELECT count(*) FROM execution_model_calls").fetchone()[0] == 0
            assert (
                db.execute("SELECT count(*) FROM execution_option_loss_outcomes").fetchone()[0] == 2
            )
            assert (
                db.execute(
                    "SELECT count(*) FROM execution_events WHERE kind='NATIVE_LOSS_OUTCOME_CONSUMED'"
                ).fetchone()[0]
                == 2
            )
            saved = portfolio_loss.stored_state(db)
            assert saved["consumed_entries"] == 2 and saved["locked"]
            assert datetime.fromisoformat(saved["cooldown_until"]) == at + timedelta(seconds=1800)


def test_preview_rejects_rewound_clock(tmp_path):
    with (
        owned(tmp_path) as (engine, _),
        engine.journal.read() as db,
        pytest.raises(ExecutionBlocked, match="NATIVE_LOSS_CLOCK_REWOUND"),
    ):
        portfolio_loss.preview_guard(
            engine, db, engine.portfolio_policy, NOW - timedelta(seconds=1), "DEGEN"
        )


def test_loss_recognition_event_failure_rolls_back_outcomes_and_state(tmp_path, monkeypatch):
    with owned(tmp_path) as (engine, venue):
        at = close_losses(engine, venue)
        before = engine.journal.path.read_bytes()
        event = engine.journal.event

        def fail(db, now, kind, payload, *args):
            if kind == "NATIVE_LOSS_OUTCOME_CONSUMED":
                raise OSError("injected loss receipt failure")
            return event(db, now, kind, payload, *args)

        monkeypatch.setattr(engine.journal, "event", fail)
        with pytest.raises(OSError, match="loss receipt failure"):
            engine.refresh_loss_control(now=at)
        assert engine.journal.path.read_bytes() == before
        with engine.journal.read() as db:
            assert portfolio_loss.loss_recognition_pending(engine, db, engine.portfolio_policy, at)


def test_preview_rejects_changed_consumed_outcome(tmp_path):
    with owned(tmp_path) as (engine, venue):
        at = close_losses(engine, venue)
        engine.refresh_loss_control(now=at)
        with engine.journal.write() as db:
            db.execute("UPDATE execution_option_loss_outcomes SET outcome_hash='changed'")
        with (
            engine.journal.read() as db,
            pytest.raises(ValueError, match="PORTFOLIO_LOSS_OUTCOME_CHANGED"),
        ):
            portfolio_loss.preview_guard(engine, db, engine.portfolio_policy, at, "DEGEN")


def test_screen_after_profitable_round_trip_stays_read_only(tmp_path, monkeypatch):
    with paid_owner(tmp_path, monkeypatch, portfolio=True) as (c, venue, times, _):
        engine = c.engine
        result = asyncio.run(c.cycle(stock_frame()))
        entry = get_intent(engine, result["entries"][0]["client_id"])
        times[0] += timedelta(seconds=1)
        venue.fill_stock(entry, entry.quantity, quote(times[0]), times[0], fill_id="entry")
        assert engine.reconcile(venue.snapshot(times[0]), now=times[0])["reconciled"]
        times[0] += timedelta(seconds=1)
        target = entry.original_target
        target_quote = quote(times[0], bid=target, ask=target + 1)
        result = asyncio.run(engine.protective_tick(now=times[0], stock_quotes=(target_quote,)))
        closing = get_intent(engine, result["plays"][entry.client_id]["client_id"])
        times[0] += timedelta(seconds=1)
        target_quote = quote(times[0], bid=target, ask=target + 1)
        venue.fill_stock(closing, closing.quantity, target_quote, times[0], fill_id="profit")
        assert engine.reconcile(venue.snapshot(times[0]), now=times[0])["reconciled"]
        with engine.journal.read() as db:
            assert not portfolio_loss.loss_recognition_pending(
                engine, db, engine.portfolio_policy, times[0]
            )
            assert (
                db.execute("SELECT count(*) FROM execution_option_loss_outcomes").fetchone()[0] == 0
            )
        before = engine.journal.path.read_bytes()

        def forbidden():
            raise AssertionError("Profitable round trip does not require screening write")

        with monkeypatch.context() as patch:
            patch.setattr(engine.journal, "write", forbidden)
            evidence = {}
            collect(
                c, "screen-after-profit", stock_frame(at=times[0]), evidence, evaluated_at=times[0]
            )
            assert evidence["stock_candidates"], evidence
        assert engine.journal.path.read_bytes() == before
        assert engine.refresh_loss_control(now=times[0])["consumed_entries"] == 1
        with engine.journal.read() as db:
            record = db.execute(
                "SELECT record_json FROM execution_option_loss_outcomes"
            ).fetchone()[0]
            assert '"outcome": "WIN"' in record


@pytest.mark.parametrize("recognize_at_screen", [False, True])
def test_completed_paid_loss_is_recognized_once_and_blocks_new_model(
    tmp_path, monkeypatch, recognize_at_screen
):
    with paid_owner(tmp_path, monkeypatch, portfolio=True) as (c, venue, times, _):
        engine = c.engine
        result = asyncio.run(c.cycle(stock_frame()))
        entry = get_intent(engine, result["entries"][0]["client_id"])
        times[0] += timedelta(seconds=1)
        venue.fill_stock(entry, entry.quantity, quote(times[0]), times[0], fill_id="entry")
        assert engine.reconcile(venue.snapshot(times[0]), now=times[0])["reconciled"]
        times[0] += timedelta(seconds=1)
        loss_quote = quote(
            times[0], bid=entry.original_invalidation - 1, ask=entry.original_invalidation
        )
        result = asyncio.run(engine.protective_tick(now=times[0], stock_quotes=(loss_quote,)))
        closing = get_intent(engine, result["plays"][entry.client_id]["client_id"])
        times[0] += timedelta(seconds=1)
        loss_quote = quote(
            times[0], bid=entry.original_invalidation - 1, ask=entry.original_invalidation
        )
        venue.fill_stock(closing, closing.quantity, loss_quote, times[0], fill_id="loss")
        assert engine.reconcile(venue.snapshot(times[0]), now=times[0])["reconciled"]
        before = engine.journal.path.read_bytes()
        with engine.journal.read() as db:
            assert portfolio_loss.loss_recognition_pending(
                engine, db, engine.portfolio_policy, times[0]
            )
            with pytest.raises(ExecutionBlocked, match="NATIVE_LOSS_COOLDOWN"):
                portfolio_loss.preview_guard(engine, db, engine.portfolio_policy, times[0], "DEGEN")
        assert engine.journal.path.read_bytes() == before
        if recognize_at_screen:
            evidence = {}
            collect(
                c, "screen-after-loss", stock_frame(at=times[0]), evidence, evaluated_at=times[0]
            )
            assert not evidence["stock_candidates"]
            assert "NATIVE_LOSS_COOLDOWN" in str(evidence["stock_rejections"]), evidence
            with engine.journal.read() as db:
                assert (
                    db.execute("SELECT count(*) FROM execution_option_loss_outcomes").fetchone()[0]
                    == 1
                )
        for _ in range(2):
            with pytest.raises(EntryModelBlocked, match="NATIVE_LOSS_COOLDOWN"):
                engine.begin_model_attempt("unpaid", "a" * 64, now=times[0])
        with engine.journal.read() as db:
            assert db.execute("SELECT count(*) FROM execution_model_calls").fetchone()[0] == 1
            assert (
                db.execute("SELECT count(*) FROM execution_option_loss_outcomes").fetchone()[0] == 1
            )
            assert (
                db.execute(
                    "SELECT count(*) FROM execution_events WHERE kind='NATIVE_LOSS_OUTCOME_CONSUMED'"
                ).fetchone()[0]
                == 1
            )
