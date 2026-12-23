"""The two-slot probe must publish both exits before its fixed stop."""
from datetime import UTC, datetime, timedelta
import json

import pytest

from test_paper_soak_promotion import host, proof


START = datetime(2026, 10, 28, 14, tzinfo=UTC)


def at(seconds):
    return START + timedelta(seconds=seconds)


def test_host_cutoff_is_too_short_to_prove_publication():
    observed = json.loads((host.ROOT / 'docs/PAPER_REPORTING_CUTOFF_HOST_20261218.json').read_text())['report']
    last = observed['latest_packet']
    assert (at(335) - datetime.fromisoformat(last['started_at'])).total_seconds() == 0.807009
    assert last['sequence'] == 34 and observed['accepted_packet']['sequence'] == 33
    assert observed['run_execution']['completed_round_trips'] == 1
    with pytest.raises(ValueError, match='RUNNING_REPORT'):
        proof.running_report(observed, START, at(334), 390)


@pytest.mark.parametrize('profile,activity,expected', [
    ('entry', None, 335), ('entry-repeat', None, 335),
    ('entry', host.ACTIVITY_PROFILE, 390), ('duration', host.ACTIVITY_PROFILE, 21480),
])
def test_fixed_clocks(profile, activity, expected):
    args = host.run_args(profile, host.resources.PAPER, activity_profile=activity)
    assert args[args.index('--seconds') + 1] == str(expected)


def current():
    return dict(accounting='VERIFIED', report_source='PUBLISHED_DASHBOARD',
                publication=dict(publication_state='CURRENT', published_at=at(381).isoformat()),
                window_start=START.isoformat(), window_end=at(382).isoformat(),
                account_total_fills=4, run_execution=dict(status='RECORDED', entry_fills=2,
                exit_fills=2, completed_round_trips=2, carry_in_exits=0))


@pytest.mark.parametrize('damage', [
    {'account_total_fills': 3}, {'accounting': 'UNKNOWN'}, {'report_source': 'STOPPED'},
    {'publication': {'publication_state': 'STOPPED_RECORDS', 'published_at': at(381).isoformat()}},
    {'publication': {'publication_state': 'CURRENT', 'published_at': at(379).isoformat()}},
    {'window_start': at(1).isoformat()}, {'window_end': at(390).isoformat()},
    {'run_execution': current()['run_execution'] | {'exit_fills': 1}},
    {'run_execution': current()['run_execution'] | {'completed_round_trips': 1}},
])
def test_running_report_rejects_incomplete_or_mismatched_proof(damage):
    with pytest.raises(ValueError, match='RUNNING_REPORT'):
        proof.running_report(current() | damage, START, at(380), 390)


def test_last_fill_reserves_one_poll_even_on_a_reported_close():
    assert proof.running_report(current(), START, at(380), 390)['exit_margin_seconds'] == 10
    with pytest.raises(ValueError, match='EXIT_MARGIN'):
        proof.running_report(current(), START, at(380.000001), 390)
