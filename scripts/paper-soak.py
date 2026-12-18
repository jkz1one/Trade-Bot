#!/usr/bin/env python3
"""Credential-free PAPER soak in a new directory, never an existing account."""

import argparse
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import signal
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOMINAL_SECONDS = 21480
_memory_spec = importlib.util.spec_from_file_location('paper_soak_memory', ROOT / 'tests/soak_memory.py')
_memory = importlib.util.module_from_spec(_memory_spec)
_memory_spec.loader.exec_module(_memory)


def validate(output, seconds, seed_mib):
    if not sys.flags.isolated:
        raise ValueError("ISOLATED_PYTHON_REQUIRED")
    if type(seconds) is not int or not 60 <= seconds <= 23400:
        raise ValueError("DURATION_MUST_BE_60_TO_23400_SECONDS")
    if type(seed_mib) is not int or not 0 <= seed_mib <= 256:
        raise ValueError("SEED_MUST_BE_0_TO_256_MIB")
    if not output.is_absolute() or output.resolve() != output or output.is_relative_to(ROOT):
        raise ValueError("NEW_ABSOLUTE_OUTPUT_OUTSIDE_CHECKOUT_REQUIRED")
    if output.exists() or output.is_symlink():
        raise ValueError("EXISTING_OUTPUT_OR_ACCOUNT_REFUSED")
    interfaces = [
        line.split(":")[0].strip() for line in Path("/proc/net/dev").read_text().splitlines()[2:]
    ]
    if any(name != "lo" for name in interfaces):
        raise ValueError("NETWORK_NAMESPACE_WITH_LOOPBACK_ONLY_REQUIRED")
    if int(Path('/proc/self/stat').read_text().split(' ', 1)[0]) != os.getpid():
        raise ValueError("PID_NAMESPACE_REQUIRES_MATCHING_PROC_MOUNT")
    import app

    installed = Path(app.__file__).resolve().parent
    if installed.is_relative_to(ROOT):
        raise ValueError("NONEDITABLE_INSTALLED_PACKAGE_REQUIRED")
    manifest = {}
    for path in sorted((ROOT / "app").rglob("*")):
        if not path.is_file() or "__pycache__" in path.parts:
            continue
        relative = path.relative_to(ROOT / "app")
        if path.read_bytes() != (installed / relative).read_bytes():
            raise ValueError("SOURCE_INSTALL_MISMATCH")
        manifest[str(relative)] = hashlib.sha256(path.read_bytes()).hexdigest()
    pins = [
        line.split("==")
        for line in (ROOT / "requirements-runtime.lock").read_text().splitlines()
        if line and not line.startswith("#")
    ]
    if not all(importlib.metadata.version(name) == version for name, version in pins):
        raise ValueError("RUNTIME_PIN_MISMATCH")
    return {
        "application_files": len(manifest),
        "runtime_pins": len(pins),
        "application_manifest_sha256": hashlib.sha256(
            json.dumps(manifest, sort_keys=True).encode()
        ).hexdigest(),
    }


def memory_bytes(memory_mib):
    if type(memory_mib) is not int or memory_mib not in (1024, 2048):
        raise ValueError('MEMORY_MUST_BE_1024_OR_2048_MIB')
    return memory_mib * 1024**2


def run(output, seconds, seed_mib, *, cpus=1, memory_mib=1024, max_feed_recoveries=0,
        profile_opening_restore=False, qualification_contract=None, trial=None):
    memory_limit = memory_bytes(memory_mib)
    identity = validate(output, seconds, seed_mib)
    if qualification_contract is not None:
        proof_spec = importlib.util.spec_from_file_location('soak_proof', ROOT / 'scripts/paper-soak-proof.py')
        proof = importlib.util.module_from_spec(proof_spec)
        proof_spec.loader.exec_module(proof)
        host = proof.module('paper-soak-host')
        host.checked_manifest(qualification_contract)
        host.verify_runtime_inputs(ROOT, qualification_contract)
        if (qualification_contract['application_manifest_sha256'] != identity['application_manifest_sha256']
                or qualification_contract['resources']['cpus'] != cpus
                or qualification_contract['resources']['memory_bytes'] != memory_limit
                or seed_mib != 112 or max_feed_recoveries != 0 or not profile_opening_restore
                or seconds != (335 if trial else host.workload_seconds(
                    qualification_contract['profile'], qualification_contract.get('activity_profile')))):
            raise ValueError('QUALIFICATION_LAUNCH_CONTRACT_MISMATCH')
    if type(profile_opening_restore) is not bool:
        raise ValueError("BOOLEAN_OPENING_PROFILE_REQUIRED")
    if type(max_feed_recoveries) is not int or not 0 <= max_feed_recoveries <= 3:
        raise ValueError("FEED_RECOVERY_ALLOWANCE_MUST_BE_0_TO_3")
    available = sorted(os.sched_getaffinity(0))
    if type(cpus) is not int or cpus not in (1, 2) or len(available) < cpus:
        raise ValueError("REQUESTED_CPU_AFFINITY_UNAVAILABLE")
    affinity = available[:cpus]
    output.mkdir(mode=0o700)
    result = {
        "version": "paper-soak-launch-v1",
        "status": "RUNNING",
        **identity,
        "seconds": seconds,
        "seed_mib": seed_mib,
        "logical_cpus": cpus,
        "memory_limit_bytes": memory_limit,
        "max_feed_recoveries": max_feed_recoveries,
        "worker_cpu_affinity": affinity,
        "network": "ISOLATED",
        "host_acceptance": "UNVERIFIED",
        "wall_clock_soak": "PENDING",
        "synthetic": True,
        "provider_calls": False,
        "model_service_calls": False,
        "live_enabled": False,
    }
    summary = output / "summary.json"
    summary.write_text(json.dumps(result, indent=2) + "\n")
    bootstrap = (
        f"import os,sys,importlib.util;os.sched_setaffinity(0,{affinity!r});"
        # Tests are immutable in the image. Do not add ROOT (which would shadow
        # the noneditable installed application) or copy executable code into RW evidence.
        "sys.path[:0]=" + repr([str(ROOT / "tests")]) + ";"
        "s=importlib.util.spec_from_file_location('soak_proof',"
        + repr(str(ROOT / 'scripts/paper-soak-proof.py')) + ");"
        "p=importlib.util.module_from_spec(s);s.loader.exec_module(p);p.fixture_imports();"
        "from pathlib import Path;from soak_worker import run;run(Path("
        + repr(str(output))
        + "),"
        + str(seconds)
        + ","
        + str(seed_mib)
        + f",memory_limit_bytes={memory_limit},max_feed_recoveries={max_feed_recoveries},profile_opening_restore={profile_opening_restore}"
        + (f",qualification_contract={qualification_contract!r},trial={trial!r}" if qualification_contract else '') + ")"
    )
    env = {key: os.environ[key] for key in ("PATH", "LANG", "LC_ALL") if key in os.environ}
    env.update(
        PYTEST_DISABLE_PLUGIN_AUTOLOAD="1",
        OPENBLAS_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
        TRADER_LIVE_ENABLED="false",
    )
    child = None

    def interrupted(_signal, _frame):
        raise KeyboardInterrupt

    previous_sigterm = signal.signal(signal.SIGTERM, interrupted)
    try:
        with (output / "worker.log").open("w") as log:
            child = subprocess.Popen(
                [sys.executable, "-I", "-W", "error", "-c", bootstrap],
                cwd=output,
                env=env,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
            )
            result["worker_pid"] = child.pid
            result["worker_start_ticks"] = (
                Path(f"/proc/{child.pid}/stat").read_text().rsplit(")", 1)[1].split()[19]
            )
            summary.write_text(json.dumps(result, indent=2) + "\n")
            code = child.wait(timeout=seconds + 180)
        result["child_exit_code"] = code
        progress = (
            json.loads((output / "progress.json").read_text())
            if (output / "progress.json").exists()
            else {}
        )
        result["status"] = (
            "PASSED" if code == 0 and progress.get("status") == "PASSED" else "FAILED"
        )
        result["wall_clock_soak"] = progress.get("wall_clock_full_duration", "NOT_COMPLETED")
    except (subprocess.TimeoutExpired, KeyboardInterrupt):
        result.update(status="FAILED", reason="SOAK_RUNNER_INTERRUPTED_OR_TIMED_OUT")
    except (OSError, ValueError) as exc:
        result.update(status="FAILED", reason="SOAK_RUNNER_FAILURE", error_class=type(exc).__name__)
    finally:
        if child is not None and child.poll() is None:
            os.killpg(child.pid, signal.SIGTERM)
            try:
                child.wait(timeout=30)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait(timeout=5)
        signal.signal(signal.SIGTERM, previous_sigterm)
        result['cgroup_memory'] = _memory.cgroup_memory()
        summary.write_text(json.dumps(result, indent=2) + "\n")
    return result


def repeat(output, seconds, seed_mib, *, cpus=1, memory_mib=1024, profile_opening_restore=False,
           qualification_contract=None):
    """Three fresh worker processes/accounts; retain every attempt and fail fast."""
    memory_limit = memory_bytes(memory_mib)
    identity = validate(output, seconds, seed_mib)
    if seconds > 335:
        raise ValueError('REPEATED_ENTRY_MAXIMUM_335_SECONDS')
    output.mkdir(mode=0o700)
    result = {'version': 'paper-entry-series-v1', 'status': 'RUNNING', **identity,
              'repetitions': 3, 'seconds_each': seconds, 'seed_mib': seed_mib,
              'logical_cpus': cpus, 'memory_limit_bytes': memory_limit,
              'trials': [], 'provider_calls': False, 'live_enabled': False}

    def save_series():
        pending = output / 'series.pending'
        with pending.open('w') as stream:
            json.dump(result, stream, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(pending, output / 'series.json')

    save_series()
    try:
        for index in range(1, 4):
            result['active_trial'] = index
            save_series()
            value = run(output / f'trial-{index}', seconds, seed_mib, cpus=cpus, memory_mib=memory_mib,
                        profile_opening_restore=profile_opening_restore,
                        **({'qualification_contract': qualification_contract, 'trial': index}
                           if qualification_contract else {}))
            result['trials'].append({'trial': index, 'status': value['status'],
                                     'child_exit_code': value.get('child_exit_code')})
            if value['status'] != 'PASSED':
                result['status'] = 'FAILED'
                return result
            spec = importlib.util.spec_from_file_location('entry_qualification', ROOT / 'scripts/paper-soak-host.py')
            qualification = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(qualification)
            diagnostic = json.loads((output / f'trial-{index}/entry-diagnostic.json').read_text())
            margin = qualification.entry_margin(diagnostic)
            result['trials'][-1]['entry_margin'] = margin
            if margin['status'] != 'MET':
                result.update(status='FAILED', reason='ENTRY_MARGIN_NOT_QUALIFIED')
                return result
            memory = qualification.memory_pressure(value.get('cgroup_memory'))
            if (memory['status'] not in ('UNAVAILABLE', 'NO_LIMIT_EVENT_RECORDED')
                    or (memory['status'] == 'NO_LIMIT_EVENT_RECORDED'
                        and memory.get('headroom_target_met') is not True)):
                result.update(status='FAILED', reason='MEMORY_HEADROOM_NOT_QUALIFIED')
                return result
        result['status'] = 'PASSED'
    except BaseException:
        result['status'] = 'FAILED'
        raise
    finally:
        save_series()
    return result


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--seconds", type=int, default=NOMINAL_SECONDS)
    parser.add_argument("--seed-mib", type=int, default=68)
    parser.add_argument("--cpus", type=int, choices=(1, 2), default=1,
                        help="Logical CPUs for the worker and children (nominal profile: 1)")
    parser.add_argument('--memory-mib', type=int, choices=(1024, 2048), default=1024,
                        help='Sampled worker-tree RSS ceiling; Docker separately enforces its cgroup limit')
    parser.add_argument("--max-feed-recoveries", type=int, choices=range(4), default=0,
                        help="Reviewed flat feed recoveries in this disposable run")
    parser.add_argument("--profile-opening-restore", action="store_true",
                        help="Measure journal verification CPU and elapsed time during the first approved opening")
    parser.add_argument('--repeat-entry', action='store_true',
                        help='Run three fresh short lifecycles sequentially; retain and stop on failure')
    parser.add_argument('--qualification-contract', type=Path,
                        help='Host-owned read-only artifact manifest; migrate only this new disposable owner')
    args = parser.parse_args()
    try:
        manifest = json.loads(args.qualification_contract.read_text()) if args.qualification_contract else None
        if args.repeat_entry:
            if args.max_feed_recoveries:
                raise ValueError('REPEATED_ENTRY_RECOVERY_MUST_BE_ZERO')
            value = repeat(args.output, args.seconds, args.seed_mib, cpus=args.cpus, memory_mib=args.memory_mib,
                           profile_opening_restore=args.profile_opening_restore, qualification_contract=manifest)
        else:
            value = run(args.output, args.seconds, args.seed_mib, cpus=args.cpus, memory_mib=args.memory_mib,
                        max_feed_recoveries=args.max_feed_recoveries, profile_opening_restore=args.profile_opening_restore,
                        qualification_contract=manifest)
    except (OSError, ValueError) as exc:
        value = {"status": "UNAVAILABLE", "reason": str(exc), "live_enabled": False}
    print(json.dumps(value, sort_keys=True))
    raise SystemExit(0 if value["status"] == "PASSED" else 1)
