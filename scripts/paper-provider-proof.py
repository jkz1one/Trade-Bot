#!/usr/bin/env python3
"""Replay retained authentic-input samples using the installed runtime, offline.

This checks an observation at its original clocks. It grants no execution,
entitlement, sustained freshness or current-session authority.
"""

import argparse
import hashlib
import json
import math
from datetime import date, timedelta
from pathlib import Path


def verify(catalog_directory, input_directory, policy_file, schema_file, target_session):
    from app.mixed import feed_readiness as native
    from app.options.operator_inbox import private_directory, read
    from app.options.read_gateway import CapturePlan

    catalog_directory, input_directory = Path(catalog_directory), Path(input_directory)
    for directory in (catalog_directory, input_directory):
        private_directory(directory)

    def value(path, limit=8 * 1024 * 1024):
        return json.loads(read(path, limit))

    def require(ok, reason):
        if not ok:
            raise ValueError(reason)

    target = date.fromisoformat(target_session)
    calendar = native.XNYSCalendar()
    base = native.FeedPolicy.model_validate(value(policy_file, 256 * 1024))
    schemas = native.reviewed_schemas(native.ReadSchemas.model_validate(value(schema_file, 256 * 1024)))
    artifacts = [value(catalog_directory / name) for name in
                 ('contracts.json', 'quotes-1.json', 'quotes-2.json', 'quotes-3.json')]
    policy, hashes = native.diagnostic_policy(base, artifacts[0], artifacts[1:], target, calendar)
    catalog_report = value(catalog_directory / 'report.json', 65536)
    require(catalog_report.get('status') == 'CATALOG_CAPTURED'
            and catalog_report.get('target_session') == target_session
            and catalog_report.get('capture_hashes') == hashes
            and catalog_report.get('live_enabled') is False
            and catalog_report.get('trading_ready') is False, 'CATALOG_REPORT_BINDING_CHANGED')
    report = value(input_directory / 'report.json', 65536)
    expected = {'version': 'degen-input-readiness-v1', 'status': 'INPUTS_OBSERVED',
        'target_session': target_session, 'strategy': 'DEGEN', 'symbols': [s.symbol for s in policy.stocks],
        'option_candidates': [i.instrument_id for i in policy.candidates],
        'policy_sha256': native.digest(policy.model_dump(mode='json')), 'schema_sha256': schemas.sha256,
        'base_policy_sha256': native.digest(base.model_dump(mode='json')), 'catalog_capture_hashes': hashes,
        'planned_samples': 3, 'attempted_samples': 3, 'usable_samples': 3, 'maximum_tool_calls': 9,
        'requested_tool_calls': 9, 'diagnostic_quote_age_seconds': native.QUOTE_AGE_SECONDS,
        'live_enabled': False, 'trading_ready': False, 'owner_modified': False, 'model_calls': 0,
        'orders_submitted': 0, 'entitlement': 'UNKNOWN'}
    require(all(report.get(k) == v and type(report.get(k)) is type(v) for k, v in expected.items()),
            'INPUT_REPORT_BINDING_CHANGED')
    require(isinstance(report.get('samples'), list) and len(report['samples']) == 3
            and type(report.get('elapsed_seconds')) in (int, float)
            and math.isfinite(report['elapsed_seconds']) and report['elapsed_seconds'] >= 0,
            'COMPLETE_SAMPLE_REPORT_REQUIRED')
    require(policy.calls_per_minute >= 9, 'READ_BUDGET_TOO_LOW')
    original, requests, prior_checked, windows = [], set(), None, []
    for index in range(1, 4):
        plan = CapturePlan.model_validate(value(input_directory / f'sample-{index}-plan.json'))
        captured = native.CaptureResult.model_validate(value(input_directory / f'sample-{index}-capture.json'))
        saved = value(input_directory / f'sample-{index}-result.json', 65536)
        checked = native.instant(saved['checked_at'])
        window = calendar.current_window(captured.started_at)
        require(native.window_reason(captured.started_at, window, target) is None
                and native.window_reason(checked, calendar.current_window(checked), target) is None,
                'SAMPLE_OUTSIDE_TARGET_SESSION')
        require(captured.request_id not in requests, 'DUPLICATE_CAPTURE_REQUEST')
        requests.add(captured.request_id)
        require(prior_checked is None or captured.started_at >= prior_checked + timedelta(seconds=policy.poll_seconds),
                'ORIGINAL_SAMPLE_SPACING_REQUIRED')
        # The original probe did not record a plan-created clock. Its bar end is
        # retained. Rebuild the native plan there; allow a startup crossing of one
        # bar boundary, bounded by the existing capture budget, without changing
        # any quote source/receipt/check clock.
        require(tuple(c.tool for c in plan.calls) ==
                ('get_equity_historicals', 'get_equity_quotes', 'get_option_quotes'),
                'COMPLETE_DEGEN_READ_PLAN_REQUIRED')
        end = native.instant(plan.calls[0].arguments['end_time'])
        require(end.timestamp() % 300 == 0 and
                0 <= (captured.started_at - end).total_seconds() < 300 + policy.capture.timeout_seconds,
                'ORIGINAL_HISTORY_WINDOW_REQUIRED')
        expected_plan, instruments = native.planned(policy, (), end, window, cycle=True)
        require(plan == expected_plan, 'NATIVE_READ_PLAN_CHANGED')
        assessed = native.assess(policy, schemas, plan, instruments, captured, checked)
        require(assessed['inputs_observed'] is True and saved == assessed
                and report['samples'][index - 1] == assessed, 'RAW_SAMPLE_REPLAY_MISMATCH')
        original.append(checked)
        prior_checked = checked
        windows.append(window)
    return {'version': 'paper-provider-proof-v1', 'status': 'RAW_INPUTS_REPLAY_VERIFIED',
            'target_session': target_session, 'strategy': 'DEGEN', 'symbols': expected['symbols'],
            'verified_samples': 3, 'requested_tool_calls': 9,
            'first_checked_at': original[0].isoformat(), 'last_checked_at': original[-1].isoformat(),
            'session_open': windows[0].opens_at.isoformat(), 'session_close': windows[-1].closes_at.isoformat(),
            'base_policy_sha256': expected['base_policy_sha256'], 'schema_sha256': schemas.sha256,
            'catalog_capture_hashes': hashes,
            'report_sha256': hashlib.sha256(read(input_directory / 'report.json', 65536)).hexdigest(),
            'plan_clock_boundary': 'RETAINED_BAR_END_NOT_A_RECORDED_PLAN_CREATION_CLOCK',
            'boundary': 'ORIGINAL_THREE_SAMPLE_OBSERVATION_ONLY',
            'provider_calls': False, 'model_calls': 0, 'orders_submitted': 0,
            'live_enabled': False, 'trading_ready': False, 'entitlement': 'UNKNOWN'}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ('catalog', 'inputs', 'policy', 'schemas', 'target-session'):
        parser.add_argument('--' + option, required=True)
    args = parser.parse_args(argv)
    try:
        result = verify(args.catalog, args.inputs, args.policy, args.schemas, args.target_session)
    except Exception as exc:  # noqa: BLE001 -- Public boundary never emits raw provider text.
        result = {'status': 'UNVERIFIED', 'error_class': type(exc).__name__,
                  'reason': 'PROVIDER_PROOF_REJECTED', 'live_enabled': False}
    print(json.dumps(result, sort_keys=True))
    return 0 if result['status'] == 'RAW_INPUTS_REPLAY_VERIFIED' else 1


if __name__ == '__main__':
    raise SystemExit(main())
