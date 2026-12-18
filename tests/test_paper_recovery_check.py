"""Host handoff rejects changed isolation and incomplete/ambiguous recovery proof."""

import copy
import hashlib
import importlib.util
import json
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location('recovery_host', Path(__file__).resolve().parents[1] /
                                            'scripts/paper-recovery-check.py')
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


def observed(output):
    host = probe.module('paper-soak-host')
    receipt = {'image_id': 'sha256:' + 'a' * 64, 'release': 'b' * 40, 'container_id': 'c' * 64}
    item = {'Id': receipt['container_id'], 'Image': receipt['image_id'], 'Name': '/' + output.name,
            'Config': {'Image': receipt['image_id'], 'Cmd': probe.COMMAND, 'Entrypoint': ['python'], 'User': '0:0',
                       'Labels': {host.LABEL: 'true', 'trade-bot.offline-soak.release': receipt['release']},
                       'Env': ['TRADER_RELEASE_SHA=' + receipt['release'], 'TRADER_LIVE_ENABLED=false']},
            'HostConfig': {'NetworkMode': 'none', 'ReadonlyRootfs': True, 'Init': True, 'NanoCpus': 2000000000,
                           'Memory': 2147483648, 'MemorySwap': 2147483648, 'PidsLimit': 128,
                           'RestartPolicy': {'Name': 'no'}, 'Privileged': False, 'CapDrop': ['ALL'],
                           'SecurityOpt': ['no-new-privileges:true'], 'Tmpfs': {'/tmp': 'size=128m,mode=1777'}},
            'Mounts': [{'Type': 'bind', 'Source': source, 'Destination': target, 'RW': writable}
                       for source, (target, writable) in probe.mounts(output).items()]}
    return host, receipt, item


@pytest.mark.parametrize('change', ['none', 'network', 'application', 'writable_harness', 'credentials',
                                  'memory', 'restart', 'image', 'cmd', 'init'])
def test_exact_image_isolated_harness_and_resources_are_required(tmp_path, change):
    host, receipt, item = observed(tmp_path)
    if change == 'network':
        item['HostConfig']['NetworkMode'] = 'bridge'
    elif change == 'application':
        item['Mounts'][2]['Destination'] = '/opt/trade-bot/app/options/runtime.py'
    elif change == 'writable_harness':
        item['Mounts'][1]['RW'] = True
    elif change == 'credentials':
        item['Mounts'].append({'Type': 'bind', 'Source': '/auth', 'Destination': '/auth', 'RW': True})
    elif change == 'memory':
        item['HostConfig']['Memory'] = 1024**3
    elif change == 'restart':
        item['HostConfig']['RestartPolicy']['Name'] = 'always'
    elif change == 'image':
        item['Image'] = 'sha256:' + 'd' * 64
    elif change == 'cmd':
        item['Config']['Cmd'] = ['-m', 'app.robinhood.cli']
    elif change == 'init':
        item['HostConfig']['Init'] = False
    assert probe.isolation(host, item, receipt, tmp_path) is (change == 'none')


def test_create_command_mounts_only_disposable_data_and_fixed_readonly_test_files(tmp_path):
    host, receipt, _ = observed(tmp_path)
    args = probe.create_args(host, tmp_path, receipt)
    assert args[args.index(receipt['image_id']) + 1:] == probe.COMMAND
    assert args[args.index('--entrypoint') + 1] == 'python'
    assert args[args.index('--network') + 1] == 'none'
    assert args[args.index('--log-driver') + 1] == 'local'
    assert [args[i + 1] for i, arg in enumerate(args) if arg == '--log-opt'] == ['max-size=10m', 'max-file=2']
    assert args[args.index('--memory') + 1] == args[args.index('--memory-swap') + 1] == str(2 * 1024**3)
    mounts = [args[i + 1] for i, arg in enumerate(args) if arg == '--mount']
    assert mounts == [f'type=bind,src={source},dst={target}' + ('' if writable else ',readonly')
                      for source, (target, writable) in probe.mounts(tmp_path).items()]
    assert '/source' not in str(mounts) and '/auth' not in str(mounts)


def test_stopped_file_advice_is_narrow_read_only_and_optional(tmp_path, monkeypatch):
    owner = tmp_path / 'owner'
    owner.mkdir()
    journal = owner / 'options.db'
    journal.write_bytes(b'stopped source')
    other = owner / 'unrelated.db'
    other.write_bytes(b'retained')
    (owner / 'options.db.authority.db').symlink_to(other)
    seen = []
    def advise(fd, offset, length, kind):
        assert (offset, length, kind) == (0, 0, probe.os.POSIX_FADV_DONTNEED)
        assert probe.fcntl.fcntl(fd, probe.fcntl.F_GETFL) & probe.os.O_ACCMODE == probe.os.O_RDONLY
        seen.append(probe.os.read(fd, 100))
        raise OSError(95, 'unsupported')
    monkeypatch.setattr(probe.os, 'posix_fadvise', advise)
    result = probe.advise_closed_files(tmp_path)
    assert result['owner/options.db'] == {'advice_errno': 95}
    assert seen == [b'stopped source']
    assert journal.read_bytes() == b'stopped source' and other.read_bytes() == b'retained'


def test_actual_file_advice_preserves_stopped_journal(tmp_path):
    (tmp_path / 'owner').mkdir()
    path = tmp_path / 'owner/options.db'
    path.write_bytes(b'x' * 16384)
    assert probe.advise_closed_files(tmp_path) == {'owner/options.db': {'advised_bytes': 16384}}
    assert path.read_bytes() == b'x' * 16384


def completed():
    case = {'controller': 'CONTINUOUS', 'status': 'LOCAL_CONTINUOUS_RECOVERY_PASSED',
            'application_manifest_sha256': 'a' * 64, 'final_accounting': 'VERIFIED_FLAT',
            'final': {'positions': 0, 'unresolved_orders': 0, 'submit_count': 6, 'entry_halted': 1,
                      'model_costs': ['0.00002'] * 3,
                      'execution': {'status': 'RECORDED', 'entry_fills': 3, 'exit_fills': 3,
                                    'completed_round_trips': 3, 'carry_in_exits': 0}},
            'phases': [{'phase': p, 'exit_code': c} for p, c in [('trade', 86), ('recover', 87), ('protect', 0)]],
            'cgroup_memory': {'status': 'OBSERVED', 'max_bytes': 2 * 1024**3, 'peak_bytes': 1500 * 1024**2,
                              'events': {'max': 0, 'oom': 0, 'oom_kill': 0}}}
    cases = [{**copy.deepcopy(case), 'right': r, 'fault': f}
             for r, f in [('CALL', 'CRASH_AFTER_ACCEPT'), ('PUT', 'LOST_ACK')]]
    return {'status': 'CONTINUOUS_RECOVERY_PASSED', 'cases': cases}, {'application_manifest_sha256': 'a' * 64}


def with_observation(result, manifest):
    from test_lifecycle_observation import good_report
    report = good_report()
    manifest['observation_profile'] = probe.OBSERVATION_PROFILE
    for case in result['cases']:
        case.update(observation_profile=probe.OBSERVATION_PROFILE,
                    live_reports={'trade': 20, 'recover': 1, 'protect': 1},
                    terminal_audit={'status': 'TERMINAL_AUDIT_PASSED', 'source': 'STOPPED_NATIVE_FILES',
                        'report_sha256': hashlib.sha256(b'{}').hexdigest(),
                        'execution': copy.deepcopy(report['run_execution']), 'account_total_fills': 6,
                        'storage': copy.deepcopy(report['runtime_timing']['storage'])})
    return result, manifest


@pytest.mark.parametrize('damage', ['none', 'missing', 'early', 'late', 'extended', 'boolean', 'nan', 'put'])
def test_startup_measurement_recheck_for_new_manifests(damage):
    result, manifest = with_observation(*history_completed())
    manifest['first_publication_deadline_seconds'] = 30
    for case in result['cases']:
        case.update(first_current_report_seconds=5.25, startup_publication_waits=1)
    case = result['cases'][0]
    if damage == 'missing': del case['first_current_report_seconds']
    if damage == 'early': case['first_current_report_seconds'] = 4.99
    if damage == 'late': case['first_current_report_seconds'] = 30
    if damage == 'extended': manifest['first_publication_deadline_seconds'] = 31
    if damage == 'boolean': case['startup_publication_waits'] = False
    if damage == 'nan': case['first_current_report_seconds'] = float('nan')
    if damage == 'put': del result['cases'][1]['startup_publication_waits']
    assert probe.passed(result, manifest) is (damage == 'none')


@pytest.mark.parametrize('damage', ['none', 'profile', 'live_reads', 'report', 'fills', 'archive', 'dropped'])
def test_live_observation_requires_full_terminal_audit(damage):
    result, manifest = with_observation(*completed())
    case = result['cases'][0]
    if damage == 'profile': case['observation_profile'] = None
    elif damage == 'live_reads': case['live_reports']['trade'] = 0
    elif damage == 'report': case['terminal_audit']['status'] = 'FAILED'
    elif damage == 'fills': case['terminal_audit']['account_total_fills'] = 0
    elif damage == 'archive': case['terminal_audit']['storage']['archive'] = 'UNVERIFIED'
    elif damage == 'dropped': case['terminal_audit']['storage']['dropped'] = 1
    assert probe.passed(result, manifest) is (damage == 'none')


@pytest.mark.parametrize('change', ['none', 'missing_case', 'same_case', 'application', 'positions', 'unknown',
                                  'duplicate', 'unpaid', 'crash', 'oom', 'memory_unknown', 'not_flat'])
def test_no_pass_from_missing_cases_changed_application_or_incomplete_financial_recovery(change):
    result, manifest = completed()
    case = result['cases'][-1]
    if change == 'missing_case':
        result['cases'].pop()
    elif change == 'same_case':
        case['right'] = 'CALL'
    elif change == 'application':
        case['application_manifest_sha256'] = 'b' * 64
    elif change == 'positions':
        case['final']['positions'] = 1
    elif change == 'unknown':
        case['final']['unresolved_orders'] = 1
    elif change == 'duplicate':
        case['final']['submit_count'] = 7
    elif change == 'unpaid':
        case['final']['model_costs'][-1] = '0'
    elif change == 'crash':
        case['phases'][-1]['exit_code'] = 1
    elif change == 'oom':
        case['cgroup_memory']['events']['oom_kill'] = 1
    elif change == 'memory_unknown':
        case['cgroup_memory'] = {'status': 'UNAVAILABLE'}
    elif change == 'not_flat':
        case['final_accounting'] = None
    assert probe.passed(result, manifest) is (change == 'none')


def history_completed():
    result, manifest = completed()
    manifest['history_profile'] = probe.HISTORY_PROFILE
    result['status'] = 'HISTORY_RECOVERY_PASSED'
    for case in result['cases']:
        case['history_profile'] = probe.HISTORY_PROFILE
        case['phases'].insert(0, {'phase': 'prepare', 'exit_code': 0})
        case['history_seed'] = {'profile': probe.HISTORY_PROFILE, 'source_account_used': False,
            'provider_calls': False, 'collector_attempts': 2500,
            'counts': {'execution_snapshots': 10001, 'execution_events': 10008,
                       'execution_mixed_runtime_inputs': 2500, 'execution_option_scope_runtime_inputs': 2500,
                       'execution_portfolio_orders': 0, 'execution_model_calls': 0}}
        case['final']['counts'] = {'execution_events': 10600}
    return result, manifest


def financial_completed():
    return {'profile': probe.FINANCIAL_PROFILE, 'status': 'INTEGRATED_HISTORY_PASSED',
        'clock': 'REAL_ELAPSED_WITH_SYNTHETIC_INTERSLOT_JUMPS', 'continuous_duration_qualified': False,
        'provider_calls': False, 'live_enabled': False, 'orders': {'FILLED': 12}, 'model_calls': 66,
        'decision_slots': 72, 'entry_halted_after_reopen': 1, 'completed_round_trips': 6, 'final_accounting': 'VERIFIED_FLAT',
        'decision_coverage': {'expected': 72, 'evaluated': 72, 'unmeasured_slots': [], 'target_met': True},
        'entries': [{'slot': 5977320 + 12*i, 'transport_status': 'COMPLETE',
                     'transport_seconds': .6, 'remaining_at_spawn_seconds': 2.1} for i in range(6)],
        'checkpoint_proof': {'version': 'execution-row-checkpoint-v1',
                            'restore': {'status': 'VERIFIED'}, 'source_unchanged': True,
                            'files_sha256': {n: 'e'*64 for n in ('options.db', 'options.db.authority.db')}},
        'publication_check': publication_completed(),
        'cgroup_memory': {'status': 'OBSERVED', 'max_bytes': 2 * 1024**3, 'peak_bytes': 1500 * 1024**2,
                          'events': {'max': 0, 'oom': 0, 'oom_kill': 0}},
        'preparation_pid': 11, 'migration_pid': 12,
        'publication_padding_rows': 68584, 'archive_count': 68584,
        'preflight_memory': {'status': 'OBSERVED', 'max_bytes': 2 * 1024**3, 'peak_bytes': 30 * 1024**2,
                             'events': {'max': 0, 'oom': 0, 'oom_kill': 0}},
        'seed_memory': {'status': 'OBSERVED', 'max_bytes': 2 * 1024**3, 'peak_bytes': 1100 * 1024**2,
                        'events': {'max': 0, 'oom': 0, 'oom_kill': 0}},
        'preparation_memory': {'status': 'OBSERVED', 'max_bytes': 2 * 1024**3, 'peak_bytes': 1200 * 1024**2,
                               'events': {'max': 0, 'oom': 0, 'oom_kill': 0}},
        'phase': 'COMPLETE', 'started_monotonic': 10., 'elapsed_seconds': 780.,
        'history_inputs': 2500, 'history_snapshots': 10000, 'overlapping_steps': 90,
        'native_steps': [{'cycle': i % 15 not in (1, 2, 3), 'started_monotonic': 500. + 3*i,
                          'finished_monotonic': (501.25 if i < 10 else 502.) + 3*i}
                         for i in range(90)],
        'reader_overlapping_steps': 80,
        'reader_process': {'pid': 19, 'owner_pid': 1},
        'counts': {'execution_snapshots': 10500, 'execution_mixed_runtime_inputs': 2600,
                   'execution_option_scope_runtime_inputs': 2600},
        'observations': [{'status': 'VERIFIED', 'dashboard_status': 'OK', 'reader_pid': 19,
            'started_monotonic': 500. + 3*i, 'finished_monotonic': 502. + 3*i,
            'reader_started_monotonic': 501.5 + 3*i, 'reader_finished_monotonic': 501.75 + 3*i,
            'publication_seconds': 1.2, 'read_seconds': .4,
            'source_capture': {'phase': 'COMPLETE', 'read_seconds': .04,
                               'attempts': 1, 'retries': 0}} for i in range(90)],
        'cold_reader': {'status': 'OK', 'accounting': 'VERIFIED', 'fill_count': 12}}


@pytest.mark.parametrize('damage', ['missing', 'short', 'cycle', 'claimed_overlap', 'no_overlap',
    'claimed_reader', 'reader_outside', 'underreported', 'reordered', 'negative', 'nan', 'bool',
    'elapsed', 'late', 'unfinished'])
def test_saved_overlap_requires_ordered_measured_pairs(damage):
    value = financial_completed()
    steps, rows = value['native_steps'], value['observations']
    if damage == 'missing': del value['native_steps']
    elif damage == 'short': steps.pop()
    elif damage == 'cycle': steps[1]['cycle'] = True
    elif damage == 'claimed_overlap': value['overlapping_steps'] -= 1
    elif damage == 'no_overlap': steps[0].update(started_monotonic=502., finished_monotonic=502.25)
    elif damage == 'claimed_reader': value['reader_overlapping_steps'] += 1
    elif damage == 'reader_outside': rows[1]['reader_finished_monotonic'] = 505.01
    elif damage == 'underreported': rows[0]['read_seconds'] = .1
    elif damage == 'reordered': rows[2], rows[3] = rows[3], rows[2]
    elif damage == 'negative': steps[0]['finished_monotonic'] = 499.
    elif damage == 'nan': steps[0]['finished_monotonic'] = float('nan')
    elif damage == 'bool': rows[0]['publication_seconds'] = True
    elif damage == 'elapsed': value['elapsed_seconds'] = 759. - .01
    elif damage == 'late': value['elapsed_seconds'] = probe.FINANCIAL_TIMEOUT_SECONDS + .01
    elif damage == 'unfinished': value['phase'] = 'LIFECYCLE'
    assert not probe.financial_passed(value)


@pytest.mark.parametrize('damage', ['none', 'missing', 'overlap', 'volume', 'observation',
    'publication_margin', 'read_margin', 'source_margin', 'failed', 'nan', 'cold',
    'reader_missing', 'reader_same', 'reader_changed', 'reader_overlap', 'capture_retry'])
def test_combined_history_requires_all_observations_and_twenty_percent_headroom(damage):
    financial = financial_completed()
    if damage == 'missing': del financial['observations']
    elif damage == 'overlap': financial['overlapping_steps'] = 5
    elif damage == 'volume': financial['counts']['execution_snapshots'] = 9999
    elif damage == 'observation': financial['observations'].pop()
    elif damage == 'publication_margin': financial['observations'][0]['publication_seconds'] = 4.01
    elif damage == 'read_margin': financial['observations'][0]['read_seconds'] = 1.61
    elif damage == 'source_margin': financial['observations'][0]['source_capture']['read_seconds'] = .401
    elif damage == 'capture_retry': financial['observations'][0]['source_capture'].update(attempts=2, retries=1)
    elif damage == 'failed': financial['observations'][0]['status'] = 'FAILED'
    elif damage == 'nan': financial['observations'][0]['read_seconds'] = float('nan')
    elif damage == 'cold': financial['cold_reader']['fill_count'] = 10
    elif damage == 'reader_missing': del financial['reader_process']
    elif damage == 'reader_same': financial['reader_process']['pid'] = 1
    elif damage == 'reader_changed': financial['observations'][0]['reader_pid'] = 20
    elif damage == 'reader_overlap': financial['reader_overlapping_steps'] = 5
    assert probe.financial_passed(financial) is (damage == 'none')


def publication_completed():
    return {'profile': 'financial-publication-v1', 'status': 'FINANCIAL_PUBLICATION_PASSED',
        'source_unchanged': True, 'source_padding_kind': 'SYNTHETIC_DIAGNOSTIC_NOT_MARKET_HISTORY',
        'source_padding_mib': 256, 'source_padding_rows': 68584, 'source_bytes': 280 * 1024**2,
        'writer_probes': 3, 'injected_private_delay_seconds': .6,
        'cold_reader': {'status': 'OK', 'accounting': 'VERIFIED', 'fill_count': 12},
        'publications': [{'trial': index, 'status': 'PUBLISHED', 'fills': 12, 'held_plays': 0,
            'elapsed_seconds': 1.2, 'display_bytes': 20 * 1024**2,
            'source_capture': {'phase': 'COMPLETE', 'selected_bytes': 20 * 1024**2,
                'selected_rows': 1000, 'read_seconds': .04, 'materialize_seconds': .7,
                'attempts': 1, 'retries': 0}} for index in (1, 2, 3)]}


@pytest.mark.parametrize('damage', ['none', 'missing', 'limit_event', 'headroom', 'zero', 'wrong_limit',
                                    'setup_absent', 'same_owner', 'peak_reset', 'target_host', 'seed_reset',
                                    'migration_peak', 'migration_reused', 'seed_absent', 'archive_short',
                                    'preflight_reset', 'migration_absent', 'padding_short'])
def test_combined_financial_host_gate_requires_measured_memory_margin(damage):
    value = financial_completed()
    memory = value['cgroup_memory']
    if damage == 'missing': del value['cgroup_memory']
    elif damage == 'limit_event': memory['events']['max'] = 1
    elif damage == 'headroom': memory['peak_bytes'] = 1800 * 1024**2
    elif damage == 'zero': memory['peak_bytes'] = 0
    elif damage == 'wrong_limit': memory['max_bytes'] = 3 * 1024**3
    elif damage == 'setup_absent': del value['preparation_memory']
    elif damage == 'seed_absent': del value['seed_memory']
    elif damage == 'preflight_reset': value['seed_memory']['peak_bytes'] = 1
    elif damage == 'seed_reset': value['preparation_memory']['peak_bytes'] = 50 * 1024**2
    elif damage == 'migration_peak': value['preparation_memory']['peak_bytes'] = 1810714624
    elif damage == 'migration_absent': del value['migration_pid']
    elif damage == 'migration_reused': value['migration_pid'] = value['preparation_pid']
    elif damage == 'archive_short': value['archive_count'] -= 1
    elif damage == 'padding_short':
        value['archive_count'] = value['publication_padding_rows'] = value['publication_check']['source_padding_rows'] = 1
    elif damage == 'same_owner': value['preparation_pid'] = value['reader_process']['owner_pid']
    elif damage == 'peak_reset': memory['peak_bytes'] = 1100 * 1024**2
    elif damage == 'target_host': memory['peak_bytes'] = 1906663424
    assert probe.financial_passed(value) is (damage == 'none')


def attach_financial(result):
    financial = result['financial_history'] = financial_completed()
    result.update(financial_phase='complete', active_case=None, provider_calls=False,
                  qualification_ready=False, live_enabled=False)
    for key in ('preflight_memory', 'seed_memory', 'preparation_memory'):
        result[key] = copy.deepcopy(financial[key])
    return financial


@pytest.mark.parametrize('damage', ['phase', 'memory', 'absent', 'active', 'live', 'provider', 'qualified'])
def test_financial_parent_must_agree_with_its_stopped_results(damage):
    result, manifest = history_completed()
    manifest['financial_history_profile'] = probe.FINANCIAL_PROFILE
    attach_financial(result)
    if damage == 'phase': result['financial_phase'] = 'verify'
    elif damage == 'memory': result['preparation_memory']['peak_bytes'] = 1810714624
    elif damage == 'absent': del result['seed_memory']
    elif damage == 'active': result['active_case'] = 'PUT'
    elif damage == 'live': result['live_enabled'] = True
    elif damage == 'provider': result['provider_calls'] = True
    elif damage == 'qualified': result['qualification_ready'] = True
    assert not probe.passed(result, manifest)


def test_new_candidate_recovery_cannot_discard_lifetime_memory_pressure():
    result, manifest = history_completed()
    manifest['financial_history_profile'] = probe.FINANCIAL_PROFILE
    attach_financial(result)
    assert probe.passed(result, manifest)
    result['cases'][1]['cgroup_memory']['peak_bytes'] = 1300 * 1024**2
    assert not probe.passed(result, manifest)
    result['cases'][1]['cgroup_memory']['peak_bytes'] = 1800 * 1024**2
    assert not probe.passed(result, manifest)


@pytest.mark.parametrize('damage', ['none', 'missing', 'failed', 'source', 'cold', 'fills',
    'writer', 'padding', 'trial', 'read_deadline', 'build_deadline', 'memory', 'nan'])
def test_publication_is_required_before_retained_recovery_and_duration(damage):
    financial = financial_completed()
    value = financial['publication_check']
    if damage == 'missing': del financial['publication_check']
    elif damage == 'failed': value['status'] = 'FAILED'
    elif damage == 'source': value['source_unchanged'] = False
    elif damage == 'cold': value['cold_reader']['status'] = 'UNAVAILABLE'
    elif damage == 'fills': value['publications'][0]['fills'] = 10
    elif damage == 'writer': value['writer_probes'] = 2
    elif damage == 'padding': value['source_bytes'] = 200 * 1024**2
    elif damage == 'trial': value['publications'].pop()
    elif damage == 'read_deadline': value['publications'][0]['source_capture']['read_seconds'] = .51
    elif damage == 'build_deadline': value['publications'][0]['elapsed_seconds'] = 5.1
    elif damage == 'memory': value['publications'][0]['source_capture']['selected_bytes'] = 65 * 1024**2
    elif damage == 'nan': value['publications'][0]['source_capture']['read_seconds'] = float('nan')
    assert probe.financial_passed(financial) is (damage == 'none')


@pytest.mark.parametrize('damage', ['none', 'missing', 'profile', 'unknown', 'charges', 'slots', 'halt',
    'incomplete', 'clock', 'missing_entry', 'duplicate_slot', 'late', 'nan', 'infinity', 'cold', 'source',
    'coverage_missing', 'coverage_expected', 'coverage_evaluated', 'coverage_target', 'coverage_gap'])
def test_financial_history_check_is_required_and_cannot_replace_duration(damage):
    result, manifest = history_completed()
    manifest['financial_history_profile'] = probe.FINANCIAL_PROFILE
    financial = attach_financial(result)
    if damage == 'missing': del result['financial_history']
    elif damage == 'profile': manifest['financial_history_profile'] = 'other'
    elif damage == 'unknown': financial['orders']['UNKNOWN'] = 1
    elif damage == 'charges': financial['model_calls'] = 65
    elif damage == 'slots': financial['decision_slots'] = 71
    elif damage == 'halt': financial['entry_halted_after_reopen'] = 0
    elif damage == 'incomplete': financial['completed_round_trips'] = 5
    elif damage == 'clock': financial['clock'] = 'FROZEN'
    elif damage == 'missing_entry': financial['entries'].pop()
    elif damage == 'duplicate_slot': financial['entries'][-1]['slot'] = financial['entries'][0]['slot']
    elif damage == 'late': financial['entries'][-1]['remaining_at_spawn_seconds'] = .115401
    elif damage == 'nan': financial['entries'][-1]['transport_seconds'] = float('nan')
    elif damage == 'infinity': financial['entries'][-1]['remaining_at_spawn_seconds'] = float('inf')
    elif damage == 'cold': financial['checkpoint_proof']['restore']['status'] = 'BLOCKED'
    elif damage == 'source': financial['checkpoint_proof']['source_unchanged'] = False
    elif damage == 'coverage_missing': del financial['decision_coverage']
    elif damage == 'coverage_expected': financial['decision_coverage']['expected'] = 71
    elif damage == 'coverage_evaluated': financial['decision_coverage']['evaluated'] = 71
    elif damage == 'coverage_target': financial['decision_coverage']['target_met'] = False
    elif damage == 'coverage_gap': financial['decision_coverage']['unmeasured_slots'] = [{'slot': 5977320}]
    assert probe.passed(result, manifest) is (damage == 'none')
    assert financial['continuous_duration_qualified'] is False


@pytest.mark.parametrize('damage', ['none', 'volume', 'sequence', 'orders', 'model_calls', 'source', 'prepare', 'profile', 'final_history'])
def test_history_pass_requires_declared_native_history_and_preparation(damage):
    result, manifest = history_completed()
    case = result['cases'][1]
    seed = case['history_seed']
    if damage == 'volume':
        seed['counts']['execution_snapshots'] = 7577
    elif damage == 'sequence':
        seed['collector_attempts'] = 0
    elif damage in ('orders', 'model_calls'):
        seed['counts']['execution_portfolio_orders' if damage == 'orders' else 'execution_model_calls'] = 1
    elif damage == 'source':
        seed['source_account_used'] = True
    elif damage == 'prepare':
        case['phases'].pop(0)
    elif damage == 'profile':
        case['history_profile'] = None
    elif damage == 'final_history':
        case['final']['counts']['execution_events'] = 600
    assert probe.passed(result, manifest) is (damage == 'none')


@pytest.mark.parametrize('damage', ['none', 'legacy', 'missing', 'blocked', 'changed', 'hash', 'charges', 'profile'])
def test_checkpoint_profile_requires_full_cold_verification(damage):
    result, manifest = history_completed()
    manifest['storage_profile'] = probe.STORAGE_PROFILE
    for case in result['cases']:
        case['storage_profile'] = probe.STORAGE_PROFILE
        case['final']['counts']['execution_model_calls'] = 3
        case['checkpoint_proof'] = {'version': 'execution-row-checkpoint-v1',
            'restore': {'status': 'VERIFIED'}, 'source_unchanged': True,
            'files_sha256': {n: 'e' * 64 for n in ('options.db', 'options.db.authority.db')}}
    case = result['cases'][-1]
    if damage == 'legacy':
        case['storage_profile'] = None
    elif damage == 'missing':
        del case['checkpoint_proof']
    elif damage == 'blocked':
        case['checkpoint_proof']['restore']['status'] = 'BLOCKED'
    elif damage == 'changed':
        case['checkpoint_proof']['source_unchanged'] = False
    elif damage == 'hash':
        case['checkpoint_proof']['files_sha256']['options.db'] = 'not-a-digest'
    elif damage == 'charges':
        case['final']['counts']['execution_model_calls'] = 4
    elif damage == 'profile':
        manifest['storage_profile'] = 'unknown'
    assert probe.passed(result, manifest) is (damage == 'none')


def test_storage_profile_cannot_run_without_retained_history(tmp_path):
    with pytest.raises(ValueError, match='HISTORY_STORAGE_PROFILE_REQUIRED'):
        probe.start(None, tmp_path, storage_profile=probe.STORAGE_PROFILE)


@pytest.mark.parametrize('damage', ['none', 'legacy', 'row', 'authority'])
def test_cold_checkpoint_proof_reads_real_stopped_pair_without_modifying_it(tmp_path, damage):
    import shutil
    import sqlite3
    from contextlib import closing

    from test_detached_timings import NOW
    from test_packet_history import history

    from app.execution import incremental_restore, packet_history, restore
    source = tmp_path / 'seed'
    source.mkdir(mode=0o700)
    state = history.__wrapped__(source)
    packet_history.migrate_stopped(state.journal.path, now=NOW)
    if damage != 'legacy':
        incremental_restore.migrate_stopped(state.journal.path, now=NOW)
    owner = tmp_path / 'owner'
    owner.mkdir(mode=0o700)
    journal = owner / 'options.db'
    shutil.copy2(state.journal.path, journal)
    shutil.copy2(restore.authority_path(state.journal.path), restore.authority_path(journal))
    if damage in ('row', 'authority'):
        path = journal if damage == 'row' else restore.authority_path(journal)
        with closing(sqlite3.connect(path)) as db:
            db.execute("UPDATE execution_control SET halt_reason='changed'" if damage == 'row'
                       else "UPDATE restore_rows SET row_hash=printf('%064d',0)")
            db.commit()
    before = {p.name: p.read_bytes() for p in owner.iterdir()}
    if damage == 'none':
        result = probe.checkpoint_proof(tmp_path)
        assert result['restore']['status'] == 'VERIFIED' and result['source_unchanged']
    else:
        with pytest.raises(ValueError, match='ROW_CHECKPOINT_COLD_VERIFICATION_REQUIRED'):
            probe.checkpoint_proof(tmp_path)
    assert before == {p.name: p.read_bytes() for p in owner.iterdir()}


@pytest.mark.parametrize('financial', ['absent', 'passed', 'failed', 'changed', 'incomplete', 'memory',
                                      'seed_memory', 'setup_memory', 'active_memory', 'call_memory',
                                      'expired', 'expired_migration', 'late_return', 'migration_failure', 'reset',
                                      'changed_pair'])
def test_worker_passes_checkpoint_profile_to_both_cases(tmp_path, monkeypatch, financial):
    result, manifest = history_completed()
    manifest.update(storage_profile=probe.STORAGE_PROFILE, image_id='sha256:' + 'a' * 64)
    for case in result['cases']:
        case['storage_profile'] = probe.STORAGE_PROFILE
        case['final']['counts']['execution_model_calls'] = 3
    fail_sample = {'memory': 1, 'seed_memory': 2, 'setup_memory': 3, 'active_memory': 4,
                   'call_memory': 5, 'reset': 3}.get(financial)
    runner = tmp_path / 'runner.py'
    runner.write_text('''import importlib.util, json
from pathlib import Path
CASES=json.loads(''' + repr(json.dumps(result['cases'])) + ''')
SOAK=''' + repr(str(probe.ROOT / 'scripts/paper-soak.py')) + '''
MEMORY=''' + repr({'status': 'OBSERVED', 'max_bytes': 2 * 1024**3,
                  'peak_bytes': 1500 * 1024**2,
                  'events': {'max': 0, 'oom': 0, 'oom_kill': 0}}) + '''
def module(name):
    assert name=='paper-soak'
    spec=importlib.util.spec_from_file_location('worker_soak', SOAK)
    loaded=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(loaded)
    loaded.validate=lambda *a: {'application_manifest_sha256':'a'*64}
    samples=iter(range(1,10))
    def sample():
        if next(samples) == ''' + repr(fail_sample) + ''':
            MEMORY['peak_bytes']=''' + repr(1400 * 1024**2 if financial == 'reset' else 1810714624) + '''
        return dict(MEMORY)
    loaded._memory.cgroup_memory=sample
    return loaded
def run(output, *, right, fault, continuous, history_profile, storage_profile):
    assert continuous and history_profile=='retained-flat-history-v1'
    assert storage_profile=='row-checkpoint-v1'
    case=next(c for c in CASES if c['right']==right)
    assert case['fault']==fault
    output.mkdir(parents=True)
    (output/'protect.json').write_text(json.dumps({'history':[case['final']], 'final_accounting':'VERIFIED_FLAT'}))
    return case
''')
    workload, checker = tmp_path / 'workload.py', tmp_path / 'check.py'
    workload.write_text('fixture')
    source = Path(probe.__file__)
    checker.write_bytes(source.read_bytes())
    # Recreate only the read-only /workload Python mounts. A helper present
    # in the checkout must not hide a missing worker bind mount.
    for src, (target, writable) in probe.mounts(tmp_path).items():
        if target.startswith('/workload/') and target.endswith('.py'):
            assert not writable
            path = Path(target)
            assert Path(src).name == path.name
            if path.name != 'check.py':
                Path(src).write_bytes(source.with_name(path.name).read_bytes())
    monkeypatch.setattr(probe, '__file__', str(checker))
    monkeypatch.setattr(probe, 'OVERLAYS', {'runner.py': str(runner), 'workload.py': str(workload)})
    manifest['files'] = {p.name: probe.sha(p) for p in tmp_path.glob('*.py')}
    helper = tmp_path / 'helper'
    if financial != 'absent':
        for name in probe.FINANCIAL_FILES:
            path = helper / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('immutable child workload')
        manifest.update(financial_history_profile=probe.FINANCIAL_PROFILE,
                        financial_history_files={n: probe.sha(helper / n) for n in probe.FINANCIAL_FILES})
        if financial == 'changed':
            (helper / probe.FINANCIAL_FILES[0]).write_text('changed child workload')
    launches = []
    from types import SimpleNamespace
    times = iter([10, 10, 1211 if financial == 'expired' else 410,
                  1210 if financial == 'expired_migration' else 810, 1210.01 if financial == 'late_return' else 1200])
    monkeypatch.setattr(probe, 'time', SimpleNamespace(monotonic=lambda: next(times)))
    def child(args, **kwargs):
        launches.append(args)
        action = ('seed', 'migrate_seeded', 'run_prepared')[len(launches) - 1]
        assert f'from integrated_history_check import {action};{action}(' in args[-1]
        assert kwargs['timeout'] == probe.FINANCIAL_TIMEOUT_SECONDS - 400 * (len(launches) - 1)
        assert kwargs['check'] is True and args[1:4] == ['-I', '-W', 'error']
        if financial == 'failed' or (financial == 'migration_failure' and action == 'migrate_seeded'):
            raise probe.subprocess.CalledProcessError(1, args)
        folder = tmp_path / 'evidence/financial-history'
        if action == 'seed':
            folder.mkdir()
            return
        if action == 'migrate_seeded':
            return
        value = financial_completed()
        if financial == 'incomplete':
            value['decision_slots'] = 71
        if financial == 'changed_pair':
            value['checkpoint_proof']['files_sha256']['options.db'] = 'f' * 64
        (folder / 'integrated-result.json').write_text(json.dumps(value))
    monkeypatch.setattr(probe.subprocess, 'run', child)
    manifest_path = tmp_path / 'manifest.json'
    manifest_path.write_text(json.dumps(manifest))
    def mapped(path):
        if str(path).startswith('/workload/'):
            return tmp_path / Path(path).name
        return {'/evidence': tmp_path / 'evidence', '/opt/trade-bot': helper}.get(str(path), Path(path))
    monkeypatch.setattr(probe, 'Path', mapped)
    monkeypatch.setattr(probe, 'checkpoint_proof', lambda p: {
        'version': 'execution-row-checkpoint-v1', 'restore': {'status': 'VERIFIED'}, 'source_unchanged': True,
        'files_sha256': {n: 'e' * 64 for n in ('options.db', 'options.db.authority.db')}})
    (tmp_path / 'evidence').mkdir()
    if financial not in ('absent', 'passed'):
        with pytest.raises((probe.subprocess.CalledProcessError, ValueError, TimeoutError)):
            probe.worker()
        saved = json.loads((tmp_path / 'evidence/result.json').read_text())
        assert saved['status'] == 'FAILED'
        assert len(saved['cases']) == int(financial == 'call_memory')
        assert len(launches) == {'changed': 0, 'memory': 0, 'seed_memory': 1, 'failed': 1, 'expired': 1,
                                 'setup_memory': 2, 'expired_migration': 2, 'migration_failure': 2,
                                 'reset': 2}.get(financial, 3)
        if financial == 'reset':
            assert saved['reason'] == 'LIFETIME_MEMORY_PEAK_DECREASED'
        if financial == 'changed_pair':
            assert saved['reason'] == 'FINANCIAL_CHECKPOINT_CHANGED'
        assert not (tmp_path / 'evidence/put').exists()
        assert (tmp_path / 'evidence/call').exists() == (financial == 'call_memory')
        if 'memory' in financial:
            assert saved['reason'] == {'memory': 'PREFLIGHT_MEMORY_MARGIN_REQUIRED',
                                       'seed_memory': 'SEED_MEMORY_MARGIN_REQUIRED',
                                       'setup_memory': 'PREPARATION_MEMORY_MARGIN_REQUIRED',
                                       'active_memory': 'FINANCIAL_HISTORY_MEMORY_MARGIN_REQUIRED',
                                       'call_memory': 'RECOVERY_MEMORY_MARGIN_REQUIRED'}[financial]
        if financial in ('expired', 'expired_migration', 'late_return'):
            assert saved['reason'] == 'FINANCIAL_HISTORY_DEADLINE'
        if financial == 'incomplete':
            assert saved['financial_history']['decision_slots'] == 71
        return
    finished = probe.worker()
    assert len(launches) == (3 if financial == 'passed' else 0)
    assert finished['status'] == 'HISTORY_RECOVERY_PASSED'
    assert [case['storage_profile'] for case in finished['cases']] == [probe.STORAGE_PROFILE] * 2


def test_financial_completion_keeps_memory_import_inside_isolated_worker(tmp_path):
    """Exercise the actual parent worker without pytest's tests-directory imports.

    The workload and cgroup values are bounded fixtures. Loading the memory
    helper and completing the financial-to-recovery transition are real.
    """
    import subprocess
    import sys

    code = '''import importlib.util, runpy, sys
from pathlib import Path
import pytest
assert sys.flags.isolated
assert importlib.util.find_spec('soak_memory') is None
namespace=runpy.run_path(sys.argv[1])
with pytest.MonkeyPatch.context() as patch:
    namespace['test_worker_passes_checkpoint_profile_to_both_cases'](Path(sys.argv[2]), patch, 'passed')
assert importlib.util.find_spec('soak_memory') is None
print('ISOLATED_FINANCIAL_TO_RECOVERY_PASSED')
'''
    completed = subprocess.run([sys.executable, '-I', '-W', 'error', '-c', code,
                                str(Path(__file__).resolve()), str(tmp_path)],
                               cwd=tmp_path, text=True, capture_output=True, timeout=20, check=False)
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == 'ISOLATED_FINANCIAL_TO_RECOVERY_PASSED'


def test_diagnostic_pin_is_explicit_and_cannot_substitute_a_series(tmp_path):
    with pytest.raises(ValueError, match='VERIFIED_RUNTIME_SERIES_REQUIRED'):
        probe.start(None, tmp_path, image_id='sha256:' + 'a' * 64, runtime_checkout=tmp_path)
    with pytest.raises(ValueError, match='ONE_ARTIFACT_SOURCE_REQUIRED'):
        probe.start(tmp_path, tmp_path, history_profile=probe.HISTORY_PROFILE,
                    image_id='sha256:' + 'a' * 64, runtime_checkout=tmp_path)


@pytest.mark.parametrize('damage', ['none', 'dirty', 'ancestry', 'image', 'tag'])
def test_existing_image_requires_clean_ancestor_and_production_identity(tmp_path, monkeypatch, damage):
    host = probe.module('paper-soak-host')
    app = tmp_path / 'app'
    app.mkdir()
    (app / '__init__.py').write_text('native application')
    commands, inspected = [], []
    def command(args):
        commands.append(args)
        if '--porcelain' in args:
            return ' M app/__init__.py' if damage == 'dirty' else ''
        if 'merge-base' in args:
            if damage == 'ancestry':
                raise ValueError('NOT_ANCESTOR')
            return ''
        return 'a' * 40
    def inspect(receipt):
        inspected.append(receipt)
        if damage == 'image':
            raise ValueError('ARTIFACT_IMAGE_IDENTITY_MISMATCH')
    monkeypatch.setattr(host, 'command', command)
    monkeypatch.setattr(host, 'inspect_image', inspect)
    monkeypatch.setattr(host, 'artifact_inputs', lambda root, **kwargs: 'b' * 64)
    image = 'latest' if damage == 'tag' else 'sha256:' + 'c' * 64
    if damage != 'none':
        with pytest.raises(ValueError):
            probe.pinned_runtime(host, tmp_path, image)
    else:
        identity = probe.pinned_runtime(host, tmp_path, image)
        assert inspected == [identity] and identity['image_id'] == image
        assert identity['release'] == 'a' * 40 and identity['artifact_inputs_sha256'] == 'b' * 64
        assert any('merge-base' in c for c in commands)
        assert not any('build' in c or 'create' in c or 'resume' in c for c in commands)


@pytest.mark.parametrize('storage_profile', [None, probe.STORAGE_PROFILE])
def test_history_diagnostic_launch_retains_bound_checker_and_original_account(tmp_path, monkeypatch, storage_profile):
    host = probe.module('paper-soak-host')
    runtime, installed = tmp_path / 'runtime', tmp_path / 'installed'
    (runtime / 'app').mkdir(parents=True)
    (runtime / 'app/__init__.py').write_text('native application')
    installed.mkdir()
    (installed / 'account').write_bytes(b'original retained account')
    evidence = tmp_path / 'evidence'
    evidence.mkdir()
    monkeypatch.setattr(host, 'EVIDENCE', evidence)
    monkeypatch.setattr(host, 'LOCK', tmp_path / 'host.lock')
    monkeypatch.setattr(host, 'idle', lambda checkout: None)
    monkeypatch.setattr(host.resources, 'require_capacity', lambda profile: {'status': 'SUFFICIENT'})
    monkeypatch.setattr(host, 'artifact_inputs', lambda root, **kwargs: 'd' * 64)
    monkeypatch.setattr(host, 'inspect_image', lambda receipt: None)
    monkeypatch.setattr(probe, 'module', lambda name: host)
    monkeypatch.setattr(probe.os, 'geteuid', lambda: 0)
    commands = []
    def command(args):
        commands.append(args)
        if args[0] == 'git':
            if '--porcelain' in args or 'merge-base' in args:
                return ''
            return 'b' * 40
        if args[:2] == ['docker', 'create']:
            return 'c' * 64
        if args[:3] == ['docker', 'container', 'inspect']:
            output, = evidence.iterdir()
            _, _, item = observed(output)
            item.update(State={'Status': 'running', 'Running': True}, RestartCount=0)
            return json.dumps([item])
        if args[:2] == ['docker', 'start']:
            return 'c' * 64
        raise AssertionError(args)
    monkeypatch.setattr(host, 'command', command)
    result = probe.start(None, installed, history_profile=probe.HISTORY_PROFILE,
                         storage_profile=storage_profile, runtime_checkout=runtime, image_id='sha256:' + 'a' * 64)
    assert result['status'] == 'STARTED' and result['live_enabled'] is False
    output = Path(result['evidence_directory'])
    manifest = json.loads((output / 'manifest.json').read_text())
    assert manifest['source_qualification'] is None and manifest['qualification_ready'] is False
    assert manifest['artifact_selection'] == 'PINNED_IMAGE_DIAGNOSTIC'
    assert manifest['storage_profile'] == storage_profile
    assert manifest['observation_profile'] == probe.OBSERVATION_PROFILE
    assert manifest['first_publication_deadline_seconds'] == 30
    assert set(manifest['files']) == probe.STORED_FILES
    for name in ('tests/integrated_history_check.py', 'tests/test_paper_activity_market.py'):
        alias, = [key for key, path in manifest['harness_overlay'].items() if path == '/opt/trade-bot/' + name]
        assert manifest['files'][alias] == manifest['financial_history_files'][name] == probe.sha(probe.ROOT / name)
    assert all(probe.sha(output / name) == digest for name, digest in manifest['files'].items())
    assert (installed / 'account').read_bytes() == b'original retained account'
    assert not any('build' in c or 'archive' in c or 'resume' in c for c in commands)
    # The stored checker validates its real manifest and exposes active-case diagnostics.
    (output / 'data/call').mkdir()
    (output / 'data/result.json').write_text(json.dumps({'status': 'RUNNING', 'active_case': 'CALL'}))
    (output / 'data/call/result.json').write_text(json.dumps({'status': 'RUNNING', 'phases': ['prepare']}))
    observed_status = probe.status(output)
    assert observed_status['status'] == 'RUNNING'
    assert observed_status['active_case_result']['phases'] == ['prepare']
    if not storage_profile:
        # Recomputing the manifest digest cannot make a missing or mismatched workload valid.
        receipt = json.loads((output / 'host.json').read_text())
        for damage in ('missing', 'overlay', 'malformed'):
            changed = copy.deepcopy(manifest)
            files = changed['financial_history_files']
            if damage == 'missing':
                del files['tests/accumulated_entry_check.py']
            elif damage == 'overlay':
                files['tests/integrated_history_check.py'] = 'e' * 64
            else:
                files['tests/published_reader_check.py'] = 'bad'
            probe.save(output / 'manifest.json', changed)
            probe.save(output / 'host.json', receipt | changed | {
                'manifest_sha256': probe.sha(output / 'manifest.json')})
            with pytest.raises(ValueError, match='RECOVERY_HARNESS_CHANGED'):
                probe.status(output)
    if storage_profile:
        completed_result, _ = with_observation(*history_completed())
        for case in completed_result['cases']:
            case['application_manifest_sha256'] = manifest['application_manifest_sha256']
            case['storage_profile'] = storage_profile
            case['final']['counts']['execution_model_calls'] = 3
            owner = output / 'data' / case['right'].lower() / 'owner'
            owner.mkdir(parents=True)
            (owner.parent / 'terminal-report.json').write_text('{}')
            case.update(first_current_report_seconds=8.25, startup_publication_waits=12)
            probe.save(owner.parent / 'trade.json', {
                'status': 'EXPECTED_OWNER_CRASH_READY', 'phase': 'trade',
                'right': case['right'], 'fault': case['fault'], 'report_reads': case['live_reports']['trade'],
                'first_current_report_seconds': 8.25, 'startup_publication_waits': 12})
            for name in ('options.db', 'options.db.authority.db'):
                (owner / name).write_bytes(b'controlled verification source')
            case['checkpoint_proof'] = {'version': 'execution-row-checkpoint-v1',
                'restore': {'status': 'VERIFIED'}, 'source_unchanged': True,
                'files_sha256': {p.name: probe.sha(p) for p in owner.iterdir()}}
        financial = attach_financial(completed_result)
        owner = output / 'data/financial-history/owner'
        owner.mkdir(parents=True)
        for name in financial['checkpoint_proof']['files_sha256']:
            (owner / name).write_bytes(b'controlled accumulation source')
        financial['checkpoint_proof']['files_sha256'] = {p.name: probe.sha(p) for p in owner.iterdir()}
        child_path = owner.parent / 'integrated-result.json'
        child = {k: v for k, v in financial.items() if not k.endswith('_memory')}
        child_path.write_text(json.dumps(child))
        publication = owner.parent / 'publication-check.json'
        publication.write_text(json.dumps(child['publication_check']))
        (output / 'data/result.json').write_text(json.dumps(completed_result))
        def stopped(args):
            result = command(args)
            if args[:3] == ['docker', 'container', 'inspect']:
                item, = json.loads(result)
                item['State'] = {'Status': 'exited', 'Running': False, 'ExitCode': 0, 'OOMKilled': False}
                return json.dumps([item])
            return result
        monkeypatch.setattr(host, 'command', stopped)
        assert probe.status(output)['status'] == 'HISTORY_RECOVERY_PASSED'
        trade = output / 'data/put/trade.json'
        original = json.loads(trade.read_text())
        for change in ({'first_current_report_seconds': 9}, {'startup_publication_waits': 1},
                       {'status': 'FAILED'}, {'right': 'CALL'}, {'report_reads': 2}):
            probe.save(trade, original | change)
            assert probe.status(output)['status'] == 'FAILED'
        for broken in (b'{', b'[]', b'[' * 1500, b'x' * (512 * 1024 + 1)):
            trade.write_bytes(broken)
            assert probe.status(output)['status'] == 'FAILED'
        other = trade.with_name('other.json')
        probe.save(other, original)
        trade.rename(trade.with_name('malformed.json'))
        trade.symlink_to(other)
        assert probe.status(output)['status'] == 'FAILED'
        trade.rename(trade.with_name('linked.json'))
        trade.hardlink_to(other)
        assert probe.status(output)['status'] == 'FAILED'
        probe.save(trade, original)
        assert probe.status(output)['status'] == 'HISTORY_RECOVERY_PASSED'
        child_path.write_text(json.dumps(child | {'status': 'FAILED'}))
        assert probe.status(output)['status'] == 'FAILED'
        child_path.write_text(json.dumps(child))
        publication.write_text(json.dumps(child['publication_check'] | {'writer_probes': 0}))
        assert probe.status(output)['status'] == 'FAILED'
        publication.write_text(json.dumps(child['publication_check']))
        report = output / 'data/call/terminal-report.json'
        report.write_text('{"changed":true}')
        assert probe.status(output)['status'] == 'FAILED'
        report.write_text('{}')
        assert probe.status(output)['status'] == 'HISTORY_RECOVERY_PASSED'
        (output / 'data/call/owner/options.db').write_bytes(b'changed after verification')
        assert probe.status(output)['status'] == 'FAILED'


@pytest.mark.parametrize('damage', ['already_started', 'failed', 'short_history', 'no_padding', 'prior_reads'])
def test_reused_or_incomplete_setup_rejected_before_native_execution(tmp_path, damage):
    from integrated_history_check import run_prepared

    state = {'profile': probe.FINANCIAL_PROFILE, 'archive_count': 68584, 'phase': 'PREPARED', 'status': 'RUNNING', 'history_inputs': 2500, 'history_snapshots': 10000,
             'publication_padding_rows': 68584, 'history_seed': {'collector_attempts': 2500}, 'observations': []}
    if damage == 'already_started':
        state['phase'] = 'LIFECYCLE'
    elif damage == 'failed':
        state['status'] = 'FAILED'
    elif damage == 'short_history':
        state['history_seed']['collector_attempts'] -= 1
    elif damage == 'no_padding':
        state['publication_padding_rows'] = 0
    elif damage == 'prior_reads':
        state['observations'].append({})
    path = tmp_path / 'integrated-result.json'
    path.write_text(json.dumps(state))
    with pytest.raises(ValueError, match='FRESH_PREPARED_HISTORY_REQUIRED'):
        run_prepared(tmp_path)
    assert json.loads(path.read_text()) == state and not (tmp_path / 'owner').exists()


def test_stopped_migration_import_does_not_retain_the_market_fixture():
    """An isolated migration must work without importing the trader or test frameworks."""
    command = """
import runpy, sys
runpy.run_path('scripts/paper-soak-proof.py')['fixture_imports']()
import integrated_history_check as check
assert not {'pytest', 'soak_worker', 'test_paper_activity_market', 'app.options.runtime',
            'app.mixed.dashboard_snapshot', 'pandas', 'numpy'}.intersection(sys.modules)
assert callable(check.migrate_seeded)
"""
    probe.subprocess.run([probe.sys.executable, '-I', '-W', 'error', '-c', command],
                         cwd=probe.ROOT, timeout=25, check=True)


@pytest.mark.parametrize('damage', ['none', 'interrupted', 'wrong_count', 'wrong_profile', 'wrong_phase'])
def test_seeded_marker_consumed_once_and_migration_failure_blocks_trading(tmp_path, monkeypatch, damage):
    import integrated_history_check as check
    import time
    from datetime import datetime, timedelta, timezone
    at = datetime(2026, 12, 16, 15, tzinfo=timezone.utc)
    state = {'profile': probe.FINANCIAL_PROFILE, 'history_inputs': 2500, 'history_snapshots': 10000,
             'history_seed': {'collector_attempts': 2500}, 'publication_padding_rows': 68584,
             'phase': 'SEEDED', 'status': 'RUNNING', 'observations': [], 'seeded_at': at.isoformat(),
             'started_monotonic': time.monotonic()}
    if damage == 'wrong_profile':
        state['profile'] = 'six-lifecycle-integrated-history-v4'
    if damage == 'wrong_phase':
        state['phase'] = 'MIGRATING'
    marker = tmp_path / 'integrated-result.json'
    marker.write_text(json.dumps(state))
    calls = []

    def migrate(path, now):
        calls.append(now)
        assert path == tmp_path and now == at
        assert json.loads(marker.read_text())['phase'] == 'MIGRATING'
        if damage == 'interrupted':
            raise OSError('interrupted')
        return at + timedelta(microseconds=3), 68583 if damage == 'wrong_count' else 68584

    monkeypatch.setattr(check, 'migrate_market', migrate)
    if damage == 'none':
        check.migrate_seeded(tmp_path)
        record = json.loads(marker.read_text())
        assert record['phase'] == 'PREPARED' and record['archive_count'] == 68584
        assert record['prepared_at'] == (at + timedelta(microseconds=3)).isoformat()
        assert record['migration_pid'] > 0 and record['migration_peak_rss_kib'] > 0
    else:
        with pytest.raises((OSError, ValueError)):
            check.migrate_seeded(tmp_path)
        if damage in ('interrupted', 'wrong_count'):
            assert json.loads(marker.read_text())['status'] == 'FAILED'
        with pytest.raises(ValueError, match='FRESH_PREPARED_HISTORY_REQUIRED'):
            check.run_prepared(tmp_path)
    with pytest.raises(ValueError, match='FRESH_PREPARED_HISTORY_REQUIRED'):
        check.migrate_seeded(tmp_path)
    assert calls == ([] if damage in ('wrong_profile', 'wrong_phase') else [at])


def test_seed_advice_does_not_touch_owner_before_migration(tmp_path):
    for name in ('collector/collector.db', 'owner/options.db'):
        path = tmp_path / name
        path.parent.mkdir()
        path.write_bytes(b'stopped')
    assert probe.advise_closed_files(tmp_path, collector_only=True) == {
        'collector/collector.db': {'advised_bytes': 7}}
