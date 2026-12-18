import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    'resources_under_test', Path(__file__).resolve().parents[1] / 'scripts/paper-resources.py')
resources = importlib.util.module_from_spec(spec)
spec.loader.exec_module(resources)


@pytest.mark.parametrize('profile,cpus,memory', [
    (resources.BASELINE, 1, 1073741824), (resources.PAPER, 2, 2147483648)])
def test_resource_contract_is_explicit_and_does_not_share_mutable_state(profile, cpus, memory):
    first = resources.limits(profile)
    assert first == {'profile': profile, 'cpus': cpus, 'memory_bytes': memory,
                     'memory_swap_bytes': memory, 'pids_limit': 128}
    assert resources.checked(first) == first
    first['memory_bytes'] = 0
    assert resources.limits(profile)['memory_bytes'] == memory


@pytest.mark.parametrize('field,value', [
    ('profile', 'unlimited'), ('cpus', 2.0), ('memory_bytes', 1024**3),
    ('memory_swap_bytes', -1), ('pids_limit', 256), ('extra', True)])
def test_modified_or_coerced_contracts_are_rejected(field, value):
    value = resources.limits(resources.PAPER) | {field: value}
    with pytest.raises(ValueError):
        resources.checked(value)


@pytest.mark.parametrize('cpus,total,available,reason', [
    (1, 4000000, 3000000, 'CPUS_UNAVAILABLE'),
    (2, 2000000, 1000000, 'MEMORY_HEADROOM'),
    (2, 4000000, 2000000, 'MEMORY_HEADROOM'),
    (2, 4000000, 2621440, None),
])
def test_host_preflight_checks_capacity_and_available_headroom(monkeypatch, cpus, total, available, reason):
    monkeypatch.setattr(resources.os, 'sched_getaffinity', lambda _: set(range(cpus)))
    monkeypatch.setattr(Path, 'read_text', lambda _: f'MemTotal: {total} kB\nMemAvailable: {available} kB\n')
    if reason:
        with pytest.raises(ValueError, match=reason):
            resources.require_capacity(resources.PAPER)
    else:
        assert resources.require_capacity(resources.PAPER) == {
            'available_logical_cpus': cpus, 'total_memory_bytes': total * 1024,
            'available_memory_bytes': available * 1024}


def test_missing_available_memory_is_not_zero_pressure(monkeypatch):
    monkeypatch.setattr(resources.os, 'sched_getaffinity', lambda _: {0, 1})
    monkeypatch.setattr(Path, 'read_text', lambda _: 'MemTotal: 4000000 kB\n\n')
    with pytest.raises(ValueError, match='MEMORY_HEADROOM'):
        resources.require_capacity(resources.PAPER)
