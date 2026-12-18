"""Three read-only DEGEN input samples; no owner, model or execution authority."""

import argparse
import asyncio
import json
import os
import time
from datetime import date, timedelta
from pathlib import Path

from jsonschema.exceptions import ValidationError as SchemaError

from app.domain.models import utc_now
from app.mixed.continuous_feed import FeedPolicy, planned
from app.mixed.contract_catalog import digest, review
from app.mixed.simulation_catalog import instruments
from app.options.operator_inbox import private_directory, read, save
from app.options.read_capture import (
    CaptureProgress, CaptureResult, CaptureTiming, collect, failure_evidence, policy_digest,
)
from app.options.read_gateway import ReadSchemas, same_schema_contract
from app.options.read_mapping import (
    equity_and_stock_quotes, equity_history, instant, option_quotes_and_metadata, reviewed_schemas,
)
from app.robinhood.schedule import XNYSCalendar

SAMPLES = 3
# A diagnostic at receipt/check time, not an admission-age percentile or new risk limit.
QUOTE_AGE_SECONDS = 5


def diagnostic_policy(base, contracts, samples, target, calendar):
    """Derive a declared DEGEN-only read plan without editing enrollment."""
    base = FeedPolicy.model_validate(base.model_dump())
    catalog = review(contracts, samples, retain_future_quotes=True)
    selected = instruments(base, catalog, target, calendar.calendar)
    if (not 1 <= len(selected) <= 6 or
            {i.contract.underlying for i in selected} != {s.symbol for s in base.stocks}):
        raise ValueError('COMPLETE_DEGEN_CATALOG_REQUIRED')
    policy = FeedPolicy(
        population_id=base.population_id, stocks=base.stocks, candidates=tuple(selected),
        observed_simulation='robinhood-observed-v1', poll_seconds=base.poll_seconds,
        calls_per_minute=base.calls_per_minute, capture=base.capture,
    )
    return policy, catalog['capture_hashes']


def window_reason(now, window, target):
    if window is None or not window.is_open(now):
        return 'MARKET_CLOSED'
    if window.session_date != target.isoformat():
        return 'TARGET_SESSION_MISMATCH'
    if now < window.opens_at + timedelta(minutes=5):
        return 'FIRST_COMPLETED_BAR_PENDING'
    return None


def assess(policy, schemas, plan, catalog, captured, checked_at):
    """Use native identity/clock/bar mapping; retain no inferred executable inputs."""
    captured = CaptureResult.model_validate(captured.model_dump())
    if (captured.operation != 'CAPTURE' or captured.plan != plan or
            captured.policy_sha256 != policy_digest(policy.capture) or
            not captured.started_at <= captured.collected_at <= checked_at or
            captured.elapsed_seconds > policy.capture.timeout_seconds or
            captured.schemas is None or not same_schema_contract(captured.schemas, schemas)):
        raise ValueError('CAPTURE_BINDING_CHANGED')
    result = {'capture_status': captured.status, 'request_id': captured.request_id,
              'started_at': captured.started_at.isoformat(),
              'collected_at': captured.collected_at.isoformat(), 'checked_at': checked_at.isoformat(),
              'capture_seconds': captured.elapsed_seconds, 'reads': [], 'issues': [],
              'inputs_observed': False}
    if captured.timing is not None:
        result['timing'] = captured.timing.model_dump(mode='json')
    if captured.failure is not None:
        result['failure'] = captured.failure.model_dump(mode='json')
    if captured.status != 'COMPLETE':
        result['issues'].append('CAPTURE_FAILED')
    if len(captured.observations) != len(plan.calls):
        result['issues'].append('READ_COVERAGE_INCOMPLETE')
    for index, call in enumerate(plan.calls):
        item = {'label': call.label, 'tool': call.tool, 'status': 'UNAVAILABLE'}
        result['reads'].append(item)
        receipt = captured.observations[index] if index < len(captured.observations) else None
        if (not receipt or receipt.get('label') != call.label or receipt.get('tool') != call.tool
                or receipt.get('completed') is not True):
            item['reason'] = 'ORIGINAL_READ_INCOMPLETE'
            result['issues'].append(call.label + ':ORIGINAL_READ_INCOMPLETE')
            continue
        try:
            # Require the original per-read clock; never replace it with check time.
            received = instant(receipt['received_at'])
            if not captured.started_at <= received <= captured.collected_at:
                raise ValueError('RECEIPT_CLOCK_OUTSIDE_CAPTURE')
            item['received_at'] = received.isoformat()
            args = (captured.schemas, call, receipt['raw'])
            if call.tool == 'get_equity_historicals':
                histories = equity_history(*args, received_at=received)
                item['histories'] = [
                    {'symbol': h.symbol, 'bars': len(h.bars), 'complete': h.complete,
                     'first_bar_at': h.bars[0].begins_at.isoformat(),
                     'completed_through': h.source_at.isoformat(),
                     'received_at': h.received_at.isoformat()} for h in histories
                ]
                if not all(h.complete for h in histories):
                    result['issues'].append('history:INCOMPLETE_OR_INTERPOLATED_BARS')
            else:
                if call.tool == 'get_equity_quotes':
                    quotes, _ = equity_and_stock_quotes(*args, received_at=received,
                                                        instruments=policy.stocks)
                elif call.tool == 'get_option_quotes':
                    quotes, _ = option_quotes_and_metadata(*args, received_at=received,
                                                           instruments=catalog)
                else:
                    raise ValueError('UNREVIEWED_READ')
                item['quotes'] = [
                    {'identity': q.symbol if call.tool == 'get_equity_quotes' else q.instrument.instrument_id,
                     'source_at': q.source_at.isoformat(), 'received_at': q.received_at.isoformat(),
                     'source_age_at_receipt_seconds': (q.received_at - q.source_at).total_seconds(),
                     'source_age_at_check_seconds': (checked_at - q.source_at).total_seconds()}
                    for q in quotes
                ]
                if any(q['source_age_at_check_seconds'] > QUOTE_AGE_SECONDS for q in item['quotes']):
                    result['issues'].append(call.label + ':QUOTE_AGE_EXCEEDS_DIAGNOSTIC_TARGET')
            item['status'] = 'MAPPED'
        except (ValueError, TypeError, KeyError, ArithmeticError, SchemaError) as exc:
            item.update(reason='NATIVE_MAPPING_REJECTED', error_class=type(exc).__name__)
            result['issues'].append(call.label + ':NATIVE_MAPPING_REJECTED')
    result['inputs_observed'] = not result['issues']
    return result


async def probe(policy, schemas, target, directory, *, calendar=None, reader=collect,
                clock_source=utc_now, pause=asyncio.sleep, retain=save):
    """At most nine read calls, three attempts and the existing capture deadlines."""
    calendar = calendar or XNYSCalendar()
    schemas = reviewed_schemas(schemas)
    started = time.monotonic()
    report = {'version': 'degen-input-readiness-v1', 'status': 'INPUTS_UNAVAILABLE',
              'target_session': target.isoformat(), 'strategy': 'DEGEN',
              'symbols': [s.symbol for s in policy.stocks],
              'option_candidates': [i.instrument_id for i in policy.candidates],
              'policy_sha256': digest(policy.model_dump(mode='json')), 'schema_sha256': schemas.sha256,
              'planned_samples': SAMPLES, 'attempted_samples': 0, 'usable_samples': 0,
              'maximum_tool_calls': 9, 'requested_tool_calls': 0,
              'diagnostic_quote_age_seconds': QUOTE_AGE_SECONDS, 'samples': [],
              'live_enabled': False, 'trading_ready': False, 'owner_modified': False,
              'model_calls': 0, 'orders_submitted': 0, 'entitlement': 'UNKNOWN'}
    for index in range(SAMPLES):
        now = instant(clock_source())
        window = calendar.current_window(now)
        reason = window_reason(now, window, target)
        if reason:
            report.update(status='NOT_TESTED' if index == 0 else 'INPUTS_UNAVAILABLE', reason=reason)
            break
        plan, catalog = planned(policy, (), now, window, cycle=True)
        if (tuple(c.tool for c in plan.calls) != ('get_equity_historicals', 'get_equity_quotes', 'get_option_quotes')
                or {i.contract.underlying for i in catalog} != {s.symbol for s in policy.stocks}
                or any(i.contract.expiration != target for i in catalog)):
            raise ValueError('COMPLETE_DEGEN_READ_PLAN_REQUIRED')
        # Even instantaneous responses cannot exceed the enrolled one-minute quota.
        if len(plan.calls) * SAMPLES > policy.calls_per_minute:
            report['reason'] = 'READ_BUDGET_TOO_LOW'
            break
        report['attempted_samples'] += 1
        report['requested_tool_calls'] += len(plan.calls)
        retain(directory / f'sample-{index + 1}-plan.json', plan.model_dump(mode='json'))
        try:
            captured = await reader(policy.capture, schemas=schemas, plan=plan)
            retain(directory / f'sample-{index + 1}-capture.json', captured.model_dump(mode='json'))
            checked = instant(clock_source())
            sample = assess(policy, schemas, plan, catalog, captured, checked)
            if window_reason(checked, calendar.current_window(checked), target):
                sample['inputs_observed'] = False
                sample['issues'].append('CAPTURE_FINISHED_OUTSIDE_SESSION')
        except Exception as exc:  # bounded diagnostics; never provider text or credentials
            sample = {'inputs_observed': False, 'issues': ['CAPTURE_OR_VALIDATION_FAILED'],
                      'failure': failure_evidence(exc, 'PARENT').model_dump(mode='json')}
            for key, kind in (('capture_progress', CaptureProgress), ('capture_timing', CaptureTiming)):
                value = getattr(exc, key, None)
                if isinstance(value, kind):
                    sample[key] = value.model_dump(mode='json')
        report['samples'].append(sample)
        report['usable_samples'] += int(sample['inputs_observed'])
        retain(directory / f'sample-{index + 1}-result.json', sample)
        # Stop on first unavailable sample. More identical reads will not resolve it.
        if not sample['inputs_observed']:
            break
        if index + 1 < SAMPLES:
            await pause(policy.poll_seconds)
    if report['usable_samples'] == SAMPLES:
        report['status'] = 'INPUTS_OBSERVED'
    report['elapsed_seconds'] = time.monotonic() - started
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('policy', 'schemas', 'capture-directory', 'target-session', 'directory'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args(argv)
    os.umask(0o077)
    directory = None
    try:
        candidate = Path(args.directory)
        private_directory(candidate)
        if any(candidate.iterdir()):
            raise ValueError('EMPTY_EVIDENCE_DIRECTORY_REQUIRED')
        directory = candidate
        calendar, target = XNYSCalendar(), date.fromisoformat(args.target_session)
        base = FeedPolicy.model_validate_json(read(args.policy, 256 * 1024))
        schemas = ReadSchemas.model_validate_json(read(args.schemas, 256 * 1024))
        source = Path(args.capture_directory)
        private_directory(source)
        artifacts = [json.loads(read(source / name, 8 * 1024 * 1024)) for name in
                     ('contracts.json', 'quotes-1.json', 'quotes-2.json', 'quotes-3.json')]
        policy, hashes = diagnostic_policy(base, artifacts[0], artifacts[1:], target, calendar)
        report = asyncio.run(probe(policy, schemas, target, directory, calendar=calendar))
        report['catalog_capture_hashes'] = hashes
        report['base_policy_sha256'] = digest(base.model_dump(mode='json'))
        save(directory / 'report.json', report)
    except Exception as exc:  # fixed codes only, including setup before auth access
        report = {'version': 'degen-input-readiness-v1', 'status': 'INPUTS_UNAVAILABLE',
                  'reason': 'READINESS_CHECK_FAILED', 'live_enabled': False, 'trading_ready': False,
                  'owner_modified': False, 'failure': failure_evidence(exc, 'PARENT').model_dump(mode='json')}
        if directory is not None:
            save(directory / 'failure.json', report)
    print(json.dumps(report, sort_keys=True))
    return 0 if report['status'] == 'INPUTS_OBSERVED' else 2


if __name__ == '__main__':
    raise SystemExit(main())
