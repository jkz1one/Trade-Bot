"""Host handoff rejects changed isolation and incomplete/ambiguous recovery proof."""

import copy
import importlib.util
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
    assert args[args.index('--memory') + 1] == args[args.index('--memory-swap') + 1] == str(2 * 1024**3)
    mounts = [args[i + 1] for i, arg in enumerate(args) if arg == '--mount']
    assert mounts == [f'type=bind,src={source},dst={target}' + ('' if writable else ',readonly')
                      for source, (target, writable) in probe.mounts(tmp_path).items()]
    assert '/source' not in str(mounts) and '/auth' not in str(mounts)


def completed():
    case = {'controller': 'CONTINUOUS', 'status': 'LOCAL_CONTINUOUS_RECOVERY_PASSED',
            'application_manifest_sha256': 'a' * 64, 'final_accounting': 'VERIFIED_FLAT',
            'final': {'positions': 0, 'unresolved_orders': 0, 'submit_count': 6, 'entry_halted': 1,
                      'model_costs': ['0.00002'] * 3,
                      'execution': {'status': 'RECORDED', 'entry_fills': 3, 'exit_fills': 3,
                                    'completed_round_trips': 3, 'carry_in_exits': 0}},
            'phases': [{'phase': p, 'exit_code': c} for p, c in [('trade', 86), ('recover', 87), ('protect', 0)]],
            'cgroup_memory': {'status': 'OBSERVED', 'max_bytes': 2 * 1024**3, 'events': {'oom': 0, 'oom_kill': 0}}}
    cases = [{**copy.deepcopy(case), 'right': r, 'fault': f}
             for r, f in [('CALL', 'CRASH_AFTER_ACCEPT'), ('PUT', 'LOST_ACK')]]
    return {'status': 'CONTINUOUS_RECOVERY_PASSED', 'cases': cases}, {'application_manifest_sha256': 'a' * 64}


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
