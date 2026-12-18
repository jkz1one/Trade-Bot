"""Host resource contracts. These do not change trading or model-spending limits."""

import os
from pathlib import Path

BASELINE = 'baseline-1cpu-1g-v1'
PAPER = 'paper-2cpu-2g-v1'
PROFILES = (BASELINE, PAPER)


def limits(profile):
    if profile not in PROFILES:
        raise ValueError('KNOWN_RESOURCE_PROFILE_REQUIRED')
    cpus = 1 if profile == BASELINE else 2
    memory = cpus * 1024**3
    return {'profile': profile, 'cpus': cpus, 'memory_bytes': memory,
            'memory_swap_bytes': memory, 'pids_limit': 128}


def checked(value):
    if not isinstance(value, dict):
        raise ValueError('RESOURCE_CONTRACT_REQUIRED')
    expected = limits(value.get('profile'))
    if value != expected or any(type(value[k]) is not type(v) for k, v in expected.items()):
        raise ValueError('RESOURCE_CONTRACT_MISMATCH')
    return expected


def require_capacity(profile):
    """Preflight the host; the instantaneous available figure is not a reservation."""
    contract = limits(profile)
    available_cpus = len(os.sched_getaffinity(0))
    if available_cpus < contract['cpus']:
        raise ValueError('REQUESTED_HOST_CPUS_UNAVAILABLE')
    memory = {}
    for line in Path('/proc/meminfo').read_text().splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[0] in ('MemTotal:', 'MemAvailable:') and fields[2] == 'kB':
            memory[fields[0][:-1]] = int(fields[1]) * 1024
    # A nominal 4-GiB VM exposes less than 4 GiB to Linux. Leave at least
    # 512 MiB of currently available memory beyond the 2-GiB worker ceiling.
    if profile == PAPER and (memory.get('MemTotal', 0) < 3 * 1024**3
                            or memory.get('MemAvailable', 0) < 2560 * 1024**2):
        raise ValueError('HOST_MEMORY_HEADROOM_REQUIRED')
    return {'available_logical_cpus': available_cpus,
            'total_memory_bytes': memory.get('MemTotal'),
            'available_memory_bytes': memory.get('MemAvailable')}
