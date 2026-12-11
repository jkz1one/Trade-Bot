#!/usr/bin/env python3
"""Pinned, reviewed first simulation setup and bounded host sessions. Never run implicitly."""

import argparse
import fcntl
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "dashboard_host", Path(__file__).with_name("connected-dashboard-host.py")
)
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)
_resource_spec = importlib.util.spec_from_file_location(
    'paper_resources', Path(__file__).with_name('paper-resources.py'))
paper_resources = importlib.util.module_from_spec(_resource_spec)
_resource_spec.loader.exec_module(paper_resources)
STATE = Path("/var/lib/trade-bot-connected")
EXPORTS = Path("/var/lib/trade-bot-dashboard-publish")
AUTH = Path("/var/lib/trade-bot-read-auth")
LOCK = Path("/run/lock/trade-bot-connected-host.lock")
LABEL = "trade-bot.connected-session-v1"
PROFILE_HOME = Path("/etc/trade-bot-connected")
MODEL_SOURCE = Path("/etc/trade-bot/openai_api_key")
MODEL_SOURCE_UID = 10001
PUBLIC_ERROR_CLASSES = frozenset({
    "ValueError", "TypeError", "KeyError", "RuntimeError", "TimeoutError", "OSError",
    "PermissionError", "FileNotFoundError", "MemoryError", "FixtureProcessTimeout",
    "FixtureProcessFailed", "FixtureProcessProtocolError", "OperationalError", "DatabaseError",
    "IntegrityError", "ProgrammingError", "ExecutionBlocked", "OTHER_ERROR", "ExceptionGroup",
    "SchemaContractChanged", "ReadAuthorizationRequired", "HTTPStatusError", "ConnectError",
    "ConnectTimeout", "ReadTimeout", "ValidationError",
})


class SnapshotFailure(RuntimeError):
    def __init__(self, reason, stage):
        super().__init__(reason)
        self.stage = stage


class HostCommandFailure(RuntimeError):
    def __init__(self, reason, module, exit_code, failure=None):
        super().__init__(reason)
        self.module = module
        self.exit_code = exit_code
        self.failure = None
        if isinstance(failure, dict):
            kind = failure.get("error_class")
            if not isinstance(kind, str) or kind not in PUBLIC_ERROR_CLASSES:
                kind = "OTHER_ERROR"
            frames = failure.get("frames")
            self.failure = {"error_class": kind, "frames": []}
            for frame in frames[:8] if isinstance(frames, list) else []:
                if (isinstance(frame, dict) and isinstance(frame.get("file"), str)
                        and len(frame["file"]) <= 256
                        and re.fullmatch(r"app/(?:[a-zA-Z_][a-zA-Z_0-9]*/)*[a-zA-Z_][a-zA-Z_0-9]*\.py", frame["file"])
                        and type(frame.get("line")) is int and 0 < frame["line"] < 1000000):
                    self.failure["frames"].append({"file": frame["file"], "line": frame["line"]})


def capture_failure(stdout):
    """Keep fixed child diagnostics in the service journal without raw output."""
    failure = {}
    if len(stdout) > 65536:
        return failure
    for line in stdout.splitlines():
        try:
            report = json.loads(line)
        except ValueError:
            continue
        if not isinstance(report, dict) or report.get("status") != "FAILED":
            continue
        detail = report.get("failure")
        if not isinstance(detail, dict):
            continue
        stage = detail.get("stage")
        if stage not in ("PRIVATE_AUTH", "CONNECT", "SDK_IMPORTS", "OAUTH_SETUP", "MCP_INITIALIZE", "DISCOVER", "VALIDATE_PLAN",
                         "MARKET_READ", "CLOSE", "PARENT", "SESSION_SETUP", "CONTEXT_REVIEW",
                         "CONTRACT_PROBE", "STRIKE_DISCOVERY", "CONTRACT_REVIEW", "QUOTE_REVIEW",
                         "CAPTURE_ARTIFACT_WRITE"):
            continue
        failure = {"stage": stage, "error_classes": [], "http_statuses": []}
        if report.get('reason') in {
                'CONTRACT_PROBE_INVALID', 'STRIKE_LISTING_INVALID', 'STRIKE_LISTING_EMPTY',
                'STRIKE_LISTING_PAGE_LIMIT', 'STRIKE_LISTING_CURSOR_REPEATED',
                'SELECTED_CONTRACT_UNAVAILABLE', 'CATALOG_VALIDATION_FAILED'}:
            failure['reason'] = report['reason']
        causes = detail.get("causes")
        for cause in causes[:16] if isinstance(causes, list) else []:
            if not isinstance(cause, dict):
                continue
            kind = cause.get("error_class")
            failure["error_classes"].append(kind if isinstance(kind, str) and kind in PUBLIC_ERROR_CLASSES else "OTHER_ERROR")
            status = cause.get("http_status")
            if type(status) is int and 100 <= status <= 599:
                failure["http_statuses"].append(status)
        for key in ("schema_sha256", "schema_contract_sha256"):
            value = report.get(key)
            if isinstance(value, str) and re.fullmatch("[a-f0-9]{64}", value):
                failure[key] = value
        count = report.get("completed_reads")
        if type(count) is int and 0 <= count <= 8:
            failure["completed_reads"] = count
        changes = report.get('schema_changes')
        if isinstance(changes, dict):
            rows = changes.get('changes')
            safe = []
            for row in rows[:20] if isinstance(rows, list) else []:
                path = row.get('path') if isinstance(row, dict) else None
                if (isinstance(path, list) and 1 <= len(path) <= 24
                        and all(isinstance(k, str) and re.fullmatch(r'[A-Za-z_$][A-Za-z_0-9$-]{0,63}', k) for k in path)
                        and row.get('change') in ('ADDED', 'REMOVED', 'CHANGED')):
                    safe.append({'path': path, 'change': row['change']})
            failure['schema_changes'] = {'changes': safe, 'limit_reached': changes.get('limit_reached') is True,
                                         'compatible': changes.get('compatible') is True}
    return failure


# Explicit operator-only login. The enclosing host lock excludes connected
# launches; the native OAuth lease also excludes other credential readers.
READ_LOGIN = r'''
import contextlib, os, runpy, signal
from pathlib import Path
from app.execution.market_reads import market_read_lease, private_oauth
os.umask(0o077)
signal.alarm(600)  # Container-side bound survives loss of the host terminal.
with market_read_lease('/auth/robinhood-oauth.json'):
    private_oauth('/auth/robinhood-oauth.json')
    with Path('/out/oauth-before.json').open('xb') as backup:
        backup.write(Path('/auth/robinhood-oauth.json').read_bytes())
    with Path('/out/login-stderr.log').open('x') as errors, contextlib.redirect_stderr(errors):
        runpy.run_module('app.robinhood.cli', run_name='__main__')
'''


def read_auth(image_id, *, login=False):
    """Schema discovery only, independent of market dates and enrolled state."""
    if login and not sys.stdin.isatty():
        raise ValueError("Interactive server terminal required for read login")
    no_active_session()
    private(AUTH, True)
    for name in ("robinhood-oauth.json", "discovery.json"):
        private(AUTH / name)
    destination = Path(tempfile.mkdtemp(prefix="trade-bot-read-auth-", dir="/root"))
    name = destination.name
    command = ["run", "--rm", "--name", name, "--network", "bridge", *isolation(),
               *mount(AUTH, "/auth", False),
               *mount(AUTH / "discovery.json", "/auth/discovery.json"),
               *mount(destination, "/out", False)]
    if login:
        command += ["-it", "-e", "TRADER_ROBINHOOD_INTERACTIVE_AUTH=true",
                    "-e", "TRADER_ROBINHOOD_OAUTH_STORAGE=/auth/robinhood-oauth.json",
                    image_id, "python", "-I", "-W", "error", "-c", READ_LOGIN,
                    "discover", "--output", "/out/login-schemas.json",
                    "--required-output", "/out/login-required-schemas.json"]
        print("Complete Robinhood login in your browser; paste its callback URL only into this terminal.",
              flush=True)
        try:
            with (destination / "docker-stderr.log").open("x") as errors:
                os.chmod(errors.name, 0o600)
                result = h.subprocess.run(["docker", *command], stderr=errors, timeout=600)
        finally:
            # Also stop a still-running login after interrupt/timeout.
            h.docker("stop", "--time", "5", name, timeout=15, allow_failure=True)
        if result.returncode:
            return {"status": "READ_LOGIN_FAILED", "private_directory": str(destination),
                    "live_enabled": False, "trading_ready": False}
        return read_auth(image_id)  # Independent bounded headless discovery after login.
    command += [image_id, "python", "-I", "-W", "error", "-m", "app.options.read_cli",
                "discover", "--oauth-file", "/auth/robinhood-oauth.json",
                "--output", "/out/headless-discovery.json", "--timeout-seconds", "30"]
    try:
        result = h.docker(*command, timeout=45, allow_failure=True)
    finally:
        h.docker("stop", "--time", "5", name, timeout=15, allow_failure=True)
    try:
        summary = json.loads(result.stdout)
    except (ValueError, TypeError):
        summary = {}
    if not isinstance(summary, dict):
        summary = {}
    failure = summary.get("failure")
    causes = failure.get("causes", []) if isinstance(failure, dict) else []
    causes = causes[:16] if isinstance(causes, list) else []
    requires_login = any(isinstance(c, dict) and c.get("error_class") == "ReadAuthorizationRequired"
                         for c in causes)
    schema = summary.get("schema_sha256")
    verified = (result.returncode == 0 and summary.get("status") == "COMPLETE"
                and summary.get("completed_reads") == 0 and isinstance(schema, str)
                and re.fullmatch("[a-f0-9]{64}", schema))
    status = ("READ_AUTH_VERIFIED" if verified else
              "READ_AUTHORIZATION_REQUIRED" if requires_login else "READ_AUTH_CHECK_FAILED")
    return {"status": status, "schema_sha256": schema if verified else None,
            "private_directory": str(destination), "market_reads": 0, "model_calls": 0,
            "execution_authority": False, "live_enabled": False, "trading_ready": False,
            "next_command": "python3 scripts/connected-session-host.py login-read-auth"
            if requires_login else None}


def prepare_model_key():
    """Explicit host-only copy; leave the original SHADOW key and permissions intact."""
    if MODEL_SOURCE.resolve() != MODEL_SOURCE:
        raise ValueError("Canonical existing model key required")
    fd = os.open(MODEL_SOURCE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        if (
            not stat.S_ISREG(before.st_mode)
            or before.st_uid != MODEL_SOURCE_UID
            or stat.S_IMODE(before.st_mode) != 0o600
            or before.st_nlink != 1
            or not 1 <= before.st_size <= 513
        ):
            raise ValueError("Private existing SHADOW model key required")
        value = stream.read(514)
        after = os.fstat(stream.fileno())
        if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
            after.st_size,
            after.st_mtime_ns,
            after.st_ctime_ns,
        ) or len(value) != before.st_size:
            raise ValueError("Model key changed during copy")
    # Exactly the native model-key format, without loading application dependencies.
    secret = value.removesuffix(b"\n").decode("ascii")
    if not 1 <= len(secret) <= 512 or any(
        c.isspace() or ord(c) < 33 or ord(c) > 126 for c in secret
    ):
        raise ValueError("Single-line existing model key required")
    parent(PROFILE_HOME)
    destination = PROFILE_HOME / "model_key"
    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "wb") as output:
        output.write(value)
        output.flush()
        os.fsync(output.fileno())
    fd = os.open(PROFILE_HOME, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    return {
        "status": "MODEL_KEY_STAGED",
        "destination": str(destination),
        "source_unchanged": True,
        "model_calls": 0,
    }


def private(path, directory=False):
    path = Path(path)
    info = path.lstat()
    if path.resolve() != path or any(c in str(path) for c in (",", "\n", "\x00")):
        raise ValueError("Canonical mount path required")
    if (
        info.st_uid != 0
        or stat.S_IMODE(info.st_mode) != (0o700 if directory else 0o600)
        or not (stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode))
    ):
        raise ValueError("Private root-owned host input required")


def parent(path):
    if not path.exists() and not path.is_symlink():
        path.mkdir(mode=0o700)
    private(path, True)


def image(release):
    return h.release_image(release)['Id']


def mount(source, target, readonly=True):
    return ["--mount", f"type=bind,src={source},dst={target}" + (",readonly" if readonly else "")]


def session_resources():
    # Runtime, collector and publisher (including children) share this quota.
    # It is a ceiling, not reserved host capacity; review and launch also check
    # the host's actual capacity. Auxiliary read commands keep their old limit.
    return {**paper_resources.limits(paper_resources.PAPER),
            "available_logical_cpus": len(os.sched_getaffinity(0))}


def isolation(*, cpus=1, memory_bytes=1024**3, memory_swap_bytes=None):
    return [
        "--init",
        "--read-only",
        "--user",
        "0:0",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges:true",
        "--memory",
        str(memory_bytes),
        *(["--memory-swap", str(memory_swap_bytes)] if memory_swap_bytes is not None else []),
        "--cpus",
        str(cpus),
        "--pids-limit",
        "128",
        "--tmpfs",
        "/tmp:size=128m,mode=1777",
        "-e",
        "TRADER_LIVE_ENABLED=false",
    ]


def config_mounts(writable=False, *, source=False, exports=False, amend_strategy=False):
    if amend_strategy and not writable:
        raise ValueError("Strategy amendment requires writable state")
    private(STATE, True)
    private(STATE / "config", True)
    args = mount(STATE, "/state", not writable)
    if writable and not amend_strategy:
        args += mount(STATE / "config", "/state/config")
    if amend_strategy:
        # Only the reviewed offline amendment publishes runtime.json/manifest.json.
        # Normal sessions retain the read-only directory overlay. Market policy
        # and discovered schemas remain read-only even during this amendment.
        for name in ("policy.json", "schemas.json"):
            private(STATE / "config" / name)
            args += mount(STATE / "config" / name, "/state/config/" + name)
    if source:
        private(STATE / "owner", True)
        args += mount(STATE / "owner", "/source", not writable)
    if exports:
        private(EXPORTS, True)
        args += mount(EXPORTS, "/exports", not writable)
    return args


def execute(image_id, module, args, mounts, *, copies=False):
    caps = ["--cap-add", "CHOWN", "--cap-add", "DAC_READ_SEARCH"] if copies else []
    result = h.docker(
        "run",
        "--rm",
        "--network",
        "none",
        *isolation(),
        *caps,
        *mounts,
        image_id,
        "python",
        "-I",
        "-W",
        "error",
        "-m",
        module,
        *args,
        timeout=60,
        allow_failure=True,
    )
    if result.returncode:
        # Only fixed public reason codes cross this boundary, never raw stderr.
        if module == "app.mixed.preopen_replay" and len(result.stdout) <= 65536:
            report = json.loads(result.stdout)
            if (report.get("status") == "UNAVAILABLE"
                    and report.get("reason") == "SAVED_PREOPEN_REPLAY_UNAVAILABLE"):
                return report
        try:
            public = json.loads(result.stdout) if len(result.stdout) <= 65536 else {}
            reason = public.get("reason")
            if module == "app.mixed.connected_runtime" and reason == "CONNECTED_RUNTIME_UNAVAILABLE":
                reason = public.get("journal_issue") or reason
        except (ValueError, AttributeError):
            reason = None
        if not isinstance(reason, str):
            reason = None
        if module == "app.mixed.feed_rollover" and reason in {
            "SESSION_CLOSED", "FEED_ROLLOVER_UNAVAILABLE"
        }:
            raise RuntimeError(reason)
        if module == "app.mixed.daily_plan" and reason == "DAILY_INFO_UNAVAILABLE":
            raise HostCommandFailure(reason, module, result.returncode, public.get("failure"))
        if module in {"app.mixed.connected_runtime", "app.mixed.daily_plan", "app.mixed.dashboard_snapshot"} and reason in (
            "JOURNAL_NOT_REGULAR", "JOURNAL_OWNER_MISMATCH", "JOURNAL_MODE_UNSAFE",
            "JOURNAL_EMPTY", "DISPLAY_DATABASE_SIZE_LIMIT",
        ):
            raise RuntimeError(reason)
        if module == "app.mixed.dashboard_snapshot" and reason in (
            "DASHBOARD_SNAPSHOT_UNAVAILABLE", "DASHBOARD_SNAPSHOT_STORAGE_FULL",
            "DASHBOARD_SNAPSHOT_DEADLINE", "DASHBOARD_PENDING_SNAPSHOT_RETAINED", "DASHBOARD_PENDING_SNAPSHOT_UNSAFE",
        ):
            stage = public.get("stage")
            if stage in ("OPEN_PUBLISHER", "INSPECT_PENDING", "VERIFY_BINDING", "COPY_SOURCE",
                         "PROJECT_DISPLAY", "VERIFY_ACCOUNTING", "INSTALL_DISPLAY", "RETAIN_PENDING"):
                raise SnapshotFailure(reason, stage)
            raise RuntimeError(reason)
        raise HostCommandFailure("Host command failed: docker run", module, result.returncode)
    return json.loads(result.stdout)


def bundle(image_id):
    return execute(
        image_id,
        "app.mixed.host_bundle",
        ["verify", "--directory", "/state/config"],
        config_mounts(),
    )


def secrets(manifest):
    args = []
    for role, path in sorted(manifest["binding"]["secret_files"].items()):
        if role not in ("model", "operator"):
            raise ValueError("Unexpected secret role")
        private(Path(path))
        args += mount(path, "/run/secrets/" + role)
    return args


def owner_args():
    return [
        "--directory",
        "/state/owner",
        "--feed-directory",
        "/state/collector",
        "--settings",
        "/state/config/runtime.json",
        "--policy",
        "/state/config/policy.json",
        "--schemas",
        "/state/config/schemas.json",
    ]


def snapshot_name(manifest):
    # The amendment changes the frozen owner identity. Preserve the original
    # publication and create a separate publisher with the new exact binding.
    return "connected-price-options-v1" if manifest.get("strategy_amendment_sha256") else "connected-v1"


def runtime_args(snapshot="connected-v1"):
    if snapshot not in {"connected-v1", "connected-price-options-v1"}:
        raise ValueError("Unknown reviewed snapshot destination")
    return [
        "--directory",
        "/state/owner",
        "--snapshot-owner",
        "/source",
        "--feed-directory",
        "/state/collector",
        "--policy",
        "/state/config/policy.json",
        "--schemas",
        "/state/config/schemas.json",
        "--snapshot-directory",
        "/exports/" + snapshot,
        "--reader-uid",
        "10001",
        "--reader-gid",
        "10001",
    ]


def no_active_session():
    if h.docker("ps", "--filter", "label=" + LABEL, "--format", "{{.ID}}").stdout.strip():
        raise ValueError("A connected session is already running")


def review(image_id, phase, seconds=None, run_id=None, *, resume_flat=False, max_feed_recoveries=0):
    if (type(max_feed_recoveries) is not int or not 0 <= max_feed_recoveries <= 3
            or (max_feed_recoveries and (phase != "run" or not resume_flat))):
        raise ValueError("Bounded feed recovery requires a reviewed flat run")
    manifest = bundle(image_id)
    no_active_session()
    before = h.workers()
    if phase == "enroll":
        if (EXPORTS / "connected-v1").exists() or (EXPORTS / "connected-v1").is_symlink():
            raise ValueError("Publisher already exists; preserve enrolled state")
        native = execute(
            image_id, "app.mixed.connected_owner", ["review", *owner_args()], config_mounts()
        )
        binding = {"native_review_sha256": native["review_sha256"]}
    else:
        paper_resources.require_capacity(paper_resources.PAPER)
        if (
            type(seconds) is not int
            or not 1 <= seconds <= 86400
            or not re.fullmatch("[a-z0-9][a-z0-9-]{0,39}", run_id or "")
        ):
            raise ValueError("Explicit bounded duration and unique session ID required")
        name = "trade-bot-connected-" + run_id
        if h.container(name, missing=True) is not None:
            raise ValueError("Session name already exists; retain evidence and choose a new ID")
        native = execute(
            image_id,
            "app.mixed.connected_runtime",
            ["check", *runtime_args(snapshot_name(manifest))],
            config_mounts(source=True, exports=True),
            copies=True,
        )
        binding = {
            "owner_state": native["owner_state"],
            "policy_sha256": native["effective_policy_sha256"],
            "snapshot_binding_sha256": native["dashboard_snapshot"]["binding_sha256"],
            "snapshot_directory": "/exports/" + snapshot_name(manifest),
            "seconds": seconds,
            "container_name": name,
            "resources": session_resources(),
        }
        if native['dashboard_snapshot'].get('startup_mode') == 'PROTECTION_ONLY':
            if resume_flat or max_feed_recoveries:
                raise ValueError('Display failure permits held-position protection only')
            binding['startup_mode'] = 'PROTECTION_ONLY'
    if resume_flat:
        if phase != "run" or native["owner_state"]["halt_reason"] not in {
            "OPTION_RUNTIME_STOPPED", "OPTION_RUNTIME_FAILED",
        }:
            raise ValueError("Reviewed runtime stop/failure required for flat restart")
        binding["resume_flat_reviewed_revision"] = native["owner_state"]["owner_revision"]
    if max_feed_recoveries:
        binding["max_feed_recoveries"] = max_feed_recoveries
    plan = {
        "version": "connected-host-review-v1",
        "phase": phase,
        "image_id": image_id,
        "bundle_sha256": manifest["review_sha256"],
        "configuration": {
            "population_id": manifest["population_id"],
            "initial_virtual_capital": manifest["initial_virtual_capital"],
            "maximum_plays": manifest["maximum_plays"],
            "families": manifest["families"],
            "model_configured": "model" in manifest["binding"]["secret_files"],
            "operator_configured": "operator" in manifest["binding"]["secret_files"],
        },
        "binding": binding,
        "workers": before,
        "entry_blockers": native["entry_blockers"],
        "degen_option_configuration_ready": native.get("degen_option_configuration_ready", False),
        "degen_option_blockers": native.get("degen_option_blockers", []),
        "trading_ready": False,
        "live_enabled": False,
    }
    if before != h.workers():
        raise ValueError("Existing SHADOW identities changed")
    return plan | {"review_sha256": h.digest(plan)}


def snapshot(image_id, *, recover=False):
    manifest = bundle(image_id)
    name = snapshot_name(manifest)
    if manifest.get("strategy_amendment_sha256"):
        # Verify the completed owner amendment and enrolled collector before
        # creating a replacement. This check deliberately has no snapshot input.
        execute(image_id, "app.mixed.connected_runtime", [
            "check", "--directory", "/state/owner", "--feed-directory", "/state/collector",
            "--policy", "/state/config/policy.json", "--schemas", "/state/config/schemas.json",
        ], config_mounts())
    if recover:
        private(EXPORTS, True)
        operation = "recover"
    else:
        parent(EXPORTS)
        # A dangling symlink is existing evidence too, never create over it.
        destination = EXPORTS / name
        operation = "publish" if destination.exists() or destination.is_symlink() else "create"
    mounts = config_mounts(source=True) + mount(EXPORTS, "/exports", False)
    return execute(
        image_id,
        "app.mixed.dashboard_snapshot",
        [
            operation,
            "--owner",
            "/source",
            "--destination",
            "/exports/" + name,
            "--reader-uid",
            "10001",
            "--reader-gid",
            "10001",
        ],
        mounts,
        copies=True,
    )


def apply(plan):
    image_id = plan["image_id"]
    manifest = bundle(image_id)
    if manifest["review_sha256"] != plan["bundle_sha256"]:
        raise ValueError("Bundle changed")
    if plan["phase"] == "enroll":
        result = execute(
            image_id,
            "app.mixed.connected_owner",
            ["enroll", *owner_args(), "--expected-review", plan["binding"]["native_review_sha256"]],
            config_mounts(True) + secrets(manifest),
        )
        snapshot(image_id)
        if plan["workers"] != h.workers():
            raise ValueError("Existing SHADOW identities changed")
        return result | {"dashboard_snapshot_created": True}
    name = snapshot_name(manifest)
    if plan["binding"]["snapshot_directory"] != "/exports/" + name:
        raise ValueError("Reviewed snapshot destination changed")
    private(AUTH, True)
    private(AUTH / "robinhood-oauth.json")
    private(AUTH / "discovery.json")
    resources = session_resources()
    if plan["binding"]["resources"] != resources:
        raise ValueError("Reviewed session resources changed")
    paper_resources.require_capacity(paper_resources.PAPER)
    args = config_mounts(True, source=True, exports=True) + secrets(manifest)
    # OAuth directory is writable only for existing token refresh/read leases.
    # Discovery is protected; gateway exposes only the six fixed market-read tools.
    args += mount(AUTH, "/auth", False) + mount(AUTH / "discovery.json", "/auth/discovery.json")
    name = plan["binding"]["container_name"]
    result = h.docker(
        "run",
        "-d",
        "--name",
        name,
        "--restart",
        "no",
        "--stop-timeout",
        "45",
        "--network",
        "bridge",
        "--label",
        LABEL + "=" + plan["review_sha256"],
        "--log-opt",
        "max-size=10m",
        "--log-opt",
        "max-file=3",
        *isolation(cpus=resources["cpus"], memory_bytes=resources['memory_bytes'],
                   memory_swap_bytes=resources['memory_swap_bytes']),
        "--cap-add",
        "CHOWN",
        "--cap-add",
        "DAC_READ_SEARCH",
        *args,
        image_id,
        "python",
        "-I",
        "-W",
        "error",
        "-m",
        "app.mixed.connected_runtime",
        "run",
        *runtime_args(snapshot_name(manifest)),
        "--seconds",
        str(plan["binding"]["seconds"]),
        *(["--resume-flat-reviewed-revision", str(plan["binding"]["resume_flat_reviewed_revision"])]
          if "resume_flat_reviewed_revision" in plan["binding"] else []),
        *(["--max-feed-recoveries", str(plan["binding"]["max_feed_recoveries"])]
          if plan["binding"].get("max_feed_recoveries") else []),
    )
    container_id = result.stdout.strip()
    item = h.container(name)
    if item["Id"] != container_id or item["Image"] != image_id or not item["State"]["Running"]:
        raise RuntimeError("Session did not remain running; inspect retained container")
    expected_limits = {'NanoCpus': resources['cpus'] * 1000000000,
                       'Memory': resources['memory_bytes'],
                       'MemorySwap': resources['memory_swap_bytes'],
                       'PidsLimit': resources['pids_limit']}
    if any(item.get('HostConfig', {}).get(k) != v for k, v in expected_limits.items()):
        h.docker('stop', '--time', '45', container_id, timeout=55)
        raise RuntimeError('Session resource limits differ from review; new session stopped')
    if h.workers() != plan["workers"]:
        h.docker("stop", "--time", "45", container_id, timeout=55)
        raise RuntimeError("Existing SHADOW identities changed; new session stopped")
    return {
        "status": "SESSION_STARTED",
        "resources": resources,
        "container_name": name,
        "container_id": container_id,
        "seconds": plan["binding"]["seconds"],
        "automatic_resume": bool(plan["binding"].get("max_feed_recoveries")),
        "max_feed_recoveries": plan["binding"].get("max_feed_recoveries", 0),
        "trading_ready": False,
        "live_enabled": False,
    }


def run(args, release):
    if args.operation == "daily-info":
        image_id = image(release)
        bundle(image_id)
        return execute(image_id, "app.mixed.daily_plan", [
            "--directory", "/state/owner", "--feed-directory", "/state/collector",
            "--policy", "/state/config/policy.json", "--schemas", "/state/config/schemas.json",
        ], config_mounts())
    if args.operation == "prepare-model-key":
        return prepare_model_key()
    if args.operation == "build":
        if os.environ.get(h.artifact.PIN_ENV) is not None:
            raise ValueError('PINNED_ARTIFACT_REBUILD_REFUSED')
        root = Path(__file__).resolve().parents[1]
        output = Path(tempfile.mkdtemp(prefix='trade-bot-build-'))
        image_id = h.artifact.build(root, output, release,
                                   command=lambda args: h.command(args).stdout.strip())
        item, = json.loads(h.docker('image', 'inspect', image_id).stdout)
        h.artifact.check(item, release, expected=image_id, qualification=True)
        h.docker('tag', image_id, 'trade-bot-dashboard:' + release)
        return {"status": "IMAGE_BUILT", "image_id": image_id, "evidence_directory": str(output)}
    if args.operation in ("review-strategy-upgrade", "apply-strategy-upgrade"):
        no_active_session()
        image_id = image(release)
        apply_upgrade = args.operation == "apply-strategy-upgrade"
        command = ["apply" if apply_upgrade else "review", "--state", "/state"]
        if apply_upgrade:
            command += ["--expected-review", args.expected_review]
        return execute(image_id, "app.mixed.strategy_upgrade", command,
                       config_mounts(writable=apply_upgrade, amend_strategy=apply_upgrade))
    if args.operation in ("status", "stop", "history-report"):
        if not re.fullmatch("[a-z0-9][a-z0-9-]{0,39}", args.run_id or ""):
            raise ValueError("Session ID required")
        item = h.container("trade-bot-connected-" + args.run_id)
        if not (item["Config"].get("Labels") or {}).get(LABEL):
            raise ValueError("Not a connected session")
        if args.operation == "history-report":
            if item["State"]["Status"] != "exited":
                raise ValueError("Saved history report requires a finished session")
            return execute(image(release), "app.mixed.history_clock_replay", [
                "--owner", "/state/owner", "--since", item["State"]["StartedAt"],
                "--until", item["State"]["FinishedAt"],
            ], mount(STATE / "owner", "/state/owner"))
        if args.operation == "stop":
            if item["Id"] != args.expected_container:
                raise ValueError("Exact inspected container ID required")
            h.docker("stop", "--time", "45", item["Id"], timeout=55)
            item = h.container("trade-bot-connected-" + args.run_id)
        return {
            "container_id": item["Id"],
            "state": item["State"],
            "restarts": item["RestartCount"],
            "live_enabled": False,
            "trading_ready": False,
        }
    image_id = image(release)
    if args.operation in ("check-read-auth", "login-read-auth"):
        return read_auth(image_id, login=args.operation == "login-read-auth")
    if args.operation == 'check-degen-inputs':
        from datetime import date
        target = date.fromisoformat(args.target_session).isoformat()
        no_active_session()
        captures = Path(args.capture_directory or '')
        if not captures.is_absolute():
            raise ValueError('Absolute original catalog directory required')
        private(captures, True)
        for name in ('contracts.json', 'quotes-1.json', 'quotes-2.json', 'quotes-3.json'):
            private(captures / name)
        for path in (STATE / 'config/policy.json', STATE / 'config/schemas.json',
                     AUTH / 'robinhood-oauth.json'):
            private(path)
        private(AUTH, True)
        destination = Path(tempfile.mkdtemp(prefix='trade-bot-readiness-', dir='/root'))
        name = destination.name
        try:
            result = h.docker(
                'run', '--name', name, '--network', 'bridge', *isolation(),
                *mount(AUTH, '/auth', False), *mount(captures, '/catalog'),
                *mount(STATE / 'config/policy.json', '/config/policy.json'),
                *mount(STATE / 'config/schemas.json', '/config/schemas.json'),
                *mount(destination, '/out', False), image_id,
                'python', '-I', '-W', 'error', '-m', 'app.mixed.feed_readiness',
                '--policy', '/config/policy.json', '--schemas', '/config/schemas.json',
                '--capture-directory', '/catalog', '--target-session', target,
                '--directory', '/out', timeout=240, allow_failure=True,
            )
        except subprocess.TimeoutExpired:
            return {'status': 'INPUTS_UNAVAILABLE', 'reason': 'HOST_READINESS_TIMEOUT',
                    'evidence_directory': str(destination), 'image_id': image_id,
                    'release': release, 'live_enabled': False, 'trading_ready': False,
                    'owner_modified': False}
        finally:
            # A CLI timeout must not leave a detached provider reader running.
            h.docker('rm', '--force', name, timeout=30, allow_failure=True)
        path = destination / 'report.json'
        if not path.is_file() or path.stat().st_size > 65536:
            return {'status': 'INPUTS_UNAVAILABLE', 'reason': 'READINESS_REPORT_UNAVAILABLE',
                    'evidence_directory': str(destination), 'exit_code': result.returncode,
                    'failure': capture_failure(result.stdout), 'live_enabled': False}
        private(path)
        report = json.loads(path.read_text())
        if (not isinstance(report, dict) or report.get('version') != 'degen-input-readiness-v1'
                or report.get('target_session') != target
                or report.get('status') not in {'INPUTS_OBSERVED', 'INPUTS_UNAVAILABLE', 'NOT_TESTED'}
                or report.get('live_enabled') is not False
                or report.get('trading_ready') is not False
                or report.get('owner_modified') is not False
                or (result.returncode == 0) != (report['status'] == 'INPUTS_OBSERVED')
                or (report['status'] == 'INPUTS_OBSERVED' and (
                    any(report.get(key) != 3 for key in ('planned_samples', 'attempted_samples', 'usable_samples'))
                    or not isinstance(report.get('samples'), list) or len(report['samples']) != 3
                    or any(not isinstance(s, dict) or s.get('inputs_observed') is not True for s in report['samples'])))):
            raise RuntimeError('READINESS_REPORT_INVALID')
        return report | {'evidence_directory': str(destination), 'image_id': image_id, 'release': release}
    if args.operation == "capture-session":
        from datetime import date
        target = date.fromisoformat(args.target_session).isoformat()
        no_active_session()
        private(AUTH, True)
        private(AUTH / "robinhood-oauth.json")
        private(AUTH / "discovery.json")
        destination = Path(tempfile.mkdtemp(prefix="trade-bot-options-proof-", dir="/root"))
        try:
            result = h.docker(
                "run", "--rm", "--name", destination.name, "--network", "bridge", *isolation(),
                *mount(AUTH, "/auth", False), *mount(AUTH / "discovery.json", "/auth/discovery.json"),
                *mount(destination, "/out", False), image_id,
                "python", "-I", "-W", "error", "-m", "app.mixed.session_capture",
                "--target-session", target, "--directory", "/out", "--schemas", "/auth/discovery.json",
                "--oauth-file", "/auth/robinhood-oauth.json", timeout=210, allow_failure=True,
            )
        except subprocess.TimeoutExpired:
            return {'status': 'CAPTURE_FAILED', 'reason': 'HOST_CATALOG_TIMEOUT',
                    'evidence_directory': str(destination), 'image_id': image_id, 'release': release,
                    'owner_modified': False, 'live_enabled': False}
        finally:
            # The client timing out does not stop its container in the daemon.
            h.docker('rm', '--force', destination.name, timeout=30, allow_failure=True)
        report_path = destination / "report.json"
        if result.returncode or not report_path.is_file() or report_path.stat().st_size > 65536:
            return {"status": "CAPTURE_FAILED", "evidence_directory": str(destination),
                    "exit_code": result.returncode, "failure": capture_failure(result.stdout),
                    "live_enabled": False}
        private(report_path)
        report = json.loads(report_path.read_text())
        if report.get("status") != "CATALOG_CAPTURED" or report.get("target_session") != target:
            raise RuntimeError("CAPTURE_REPORT_UNAVAILABLE")
        return report | {"evidence_directory": str(destination)}
    if args.operation == "preopen-report":
        if type(args.sequence) is not int or args.sequence < 1:
            raise ValueError("Positive saved collector sequence required")
        return execute(image_id, "app.mixed.preopen_replay", [
            "--feed-directory", "/state/collector", "--policy", "/state/config/policy.json",
            "--schemas", "/state/config/schemas.json", "--sequence", str(args.sequence),
        ], config_mounts())
    if args.operation == "preopen-inputs":
        from datetime import date
        target = date.fromisoformat(args.target_session).isoformat()
        bundle(image_id)
        no_active_session()
        private(STATE / "collector", True)
        sequence = getattr(args, "sequence", None)
        auth_mounts = []
        if sequence is None:
            private(AUTH, True)
            private(AUTH / "robinhood-oauth.json")
            private(AUTH / "discovery.json")
            auth_mounts = [*mount(AUTH, "/auth", False), *mount(AUTH / "discovery.json", "/auth/discovery.json")]
        elif type(sequence) is not int or sequence < 1:
            raise ValueError("Positive saved collector sequence required")
        result = h.docker(
            "run", "--rm", "--network", "none" if sequence is not None else "bridge", *isolation(),
            *config_mounts(), *mount(STATE / "collector", "/state/collector", False),
            *auth_mounts,
            image_id, "python", "-I", "-W", "error", "-m", "app.mixed.preopen_inputs",
            "--directory", "/state/owner", "--feed-directory", "/state/collector",
            "--policy", "/state/config/policy.json", "--schemas", "/state/config/schemas.json",
            "--target-session", target, *(["--sequence", str(sequence)] if sequence is not None else []),
            timeout=180, allow_failure=True,
        )
        if len(result.stdout) > 65536:
            raise RuntimeError("PREOPEN_REPORT_UNAVAILABLE")
        report = json.loads(result.stdout)
        if report.get("status") not in ("PREOPEN_INPUTS_PREPARED", "PREOPEN_INPUTS_BLOCKED", "UNAVAILABLE"):
            raise RuntimeError("PREOPEN_REPORT_UNAVAILABLE")
        return report
    if args.operation in ("review-profile", "prepare-profile"):
        private(AUTH / "discovery.json")
        mounts = mount(AUTH / "discovery.json", "/input/schemas.json")
        flags = ["--schemas", "/input/schemas.json"]
        operation = "review"
        if args.operation == "prepare-profile":
            parent(PROFILE_HOME)
            parent(PROFILE_HOME / "profiles")
            mounts += mount(PROFILE_HOME / "profiles", "/profiles", False)
            flags += ["--directory", "/profiles/initial", "--expected-review", args.expected_review]
            operation = "create"
        return execute(image_id, "app.mixed.simulation_profile", [operation, *flags], mounts)
    if args.operation in ("review-config", "prepare"):
        if not args.settings or not args.policy:
            raise ValueError("Supplied native settings and policy required")
        for p in (args.settings, args.policy, AUTH / "discovery.json"):
            private(Path(p))
        mounts = (
            mount(args.settings, "/input/runtime.json")
            + mount(args.policy, "/input/policy.json")
            + mount(AUTH / "discovery.json", "/input/schemas.json")
        )
        flags = [
            "--settings",
            "/input/runtime.json",
            "--policy",
            "/input/policy.json",
            "--schemas",
            "/input/schemas.json",
        ]
        if args.operation == "review-config":
            return execute(image_id, "app.mixed.host_bundle", ["review", *flags], mounts)
        parent(STATE)
        return execute(
            image_id,
            "app.mixed.host_bundle",
            [
                "create",
                *flags,
                "--directory",
                "/state/config",
                "--expected-review",
                args.expected_review,
            ],
            mounts + mount(STATE, "/state", False),
        )
    if args.operation in ("prepare-session", "review-session", "enroll-session", "review-scope-setup"):
        bundle(image_id)
        setup_review = args.operation == 'review-scope-setup'
        if not setup_review:
            no_active_session()
        if not args.target_session or (not setup_review and not args.next_policy):
            raise ValueError("Explicit target session and next policy path required")
        destination = Path(args.next_policy) if not setup_review else None
        if destination is not None and not destination.is_absolute():
            raise ValueError("Absolute next policy path required")
        if args.operation == "prepare-session" or setup_review:
            captures = Path(args.capture_directory or "")
            if not captures.is_absolute():
                raise ValueError("Absolute original capture directory required")
            private(captures, True)
            for name in ("contracts.json", "quotes-1.json", "quotes-2.json", "quotes-3.json"):
                private(captures / name)
            if destination is not None:
                parent(destination.parent)
            earnings_flags, earnings_mounts = [], []
            swing_flags, swing_mounts = [], []
            scope_flags, scope_mounts = [], []
            if getattr(args, "scope_binding", None):
                scope_file = Path(args.scope_binding)
                if not scope_file.is_absolute():
                    raise ValueError("Absolute reviewed Scope binding required")
                private(scope_file)
                scope_flags = ["--scope-binding", "/scope/binding.json"]
                scope_mounts = mount(scope_file, "/scope/binding.json")
            for name in ('scope_contract_capture', 'scope_input'):
                value = getattr(args, name, None)
                if value:
                    path = Path(value)
                    if not path.is_absolute():
                        raise ValueError('Absolute original Scope evidence required')
                    private(path)
                    target = '/scope/' + name + '.json'
                    scope_flags += ['--' + name.replace('_', '-'), target]
                    scope_mounts += mount(path, target)
            if getattr(args, "swing_capture_directory", None):
                swing = Path(args.swing_capture_directory)
                if not swing.is_absolute() or not getattr(args, "observed_swing_history", False):
                    raise ValueError("Absolute Swing captures and explicit observed history required")
                private(swing, True)
                for name in ("contracts.json", "quotes-1.json", "quotes-2.json", "quotes-3.json"):
                    private(swing / name)
                swing_flags = ["--swing-capture-directory", "/swing-captures"]
                swing_mounts = mount(swing, "/swing-captures")
            if getattr(args, "earnings_probe", None):
                earnings = Path(args.earnings_probe)
                if not earnings.is_absolute():
                    raise ValueError("Absolute original earnings probe path required")
                private(earnings)
                earnings_flags = ["--earnings-probe", "/earnings/probe.json"]
                earnings_mounts = mount(earnings, "/earnings/probe.json")
            return execute(image_id, 'app.mixed.scope_setup' if setup_review else "app.mixed.simulation_catalog", [
                "--policy", "/state/config/policy.json", "--contracts", "/captures/contracts.json",
                "--sample", "/captures/quotes-1.json", "--sample", "/captures/quotes-2.json",
                "--sample", "/captures/quotes-3.json", "--target-session", args.target_session,
                *([] if setup_review else ['--output', '/proposal/' + destination.name,
                   '--report', '/proposal/' + destination.name + '.review.json']),
                *['--candidate-id=' + i for i in (getattr(args, 'candidate_id', None) or [])],
                *earnings_flags,
                *swing_flags,
                *scope_flags,
                *(["--observed-swing-history"] if getattr(args, "observed_swing_history", False) else []),
            ], config_mounts() + mount(captures, "/captures")
               + ([] if setup_review else mount(destination.parent, "/proposal", False))
               + earnings_mounts + swing_mounts + scope_mounts)
        private(destination)
        flags = ["apply" if args.operation == "enroll-session" else "review",
                 "--directory", "/state/owner", "--feed-directory", "/state/collector",
                 "--policy", "/state/config/policy.json", "--schemas", "/state/config/schemas.json",
                 "--next-policy", "/proposal/policy.json", "--target-session", args.target_session]
        if args.operation == "enroll-session":
            flags += ["--expected-review", args.expected_review]
        return execute(image_id, "app.mixed.feed_rollover", flags,
                       config_mounts(args.operation == "enroll-session")
                       + mount(destination, "/proposal/policy.json"))
    if args.operation in ("snapshot", "recover-snapshot"):
        no_active_session()
        return snapshot(image_id, recover=args.operation == "recover-snapshot")
    phase = "enroll" if args.operation in ("review-enroll", "enroll") else "run"
    plan = review(image_id, phase, args.seconds, args.run_id, resume_flat=getattr(args, "resume_flat", False),
                  max_feed_recoveries=getattr(args, "max_feed_recoveries", 0))
    if args.operation.startswith("review-"):
        return plan
    if plan["review_sha256"] != args.expected_review:
        raise ValueError("Host review changed")
    if review(image_id, phase, args.seconds, args.run_id, resume_flat=getattr(args, "resume_flat", False),
                  max_feed_recoveries=getattr(args, "max_feed_recoveries", 0)) != plan:
        raise ValueError("Host review changed before action")
    return apply(plan)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "operation",
        choices=(
            "daily-info",
            "build",
            "check-read-auth",
            "login-read-auth",
            "review-profile",
            "prepare-profile",
            "prepare-model-key",
            "review-config",
            "review-strategy-upgrade",
            "apply-strategy-upgrade",
            "prepare",
            "review-enroll",
            "enroll",
            "snapshot",
            "recover-snapshot",
            "preopen-inputs",
            "preopen-report",
            "prepare-session",
            "review-scope-setup",
            "capture-session",
            "check-degen-inputs",
            "review-session",
            "enroll-session",
            "review-run",
            "run",
            "status",
            "history-report",
            "stop",
        ),
    )
    for name in ("settings", "policy", "expected-review", "run-id", "expected-container",
                 "capture-directory", "target-session", "next-policy", "earnings-probe", "swing-capture-directory", "scope-binding", "scope-contract-capture", "scope-input"):
        p.add_argument("--" + name)
    p.add_argument('--candidate-id', action='append')
    p.add_argument("--resume-flat", action="store_true")
    p.add_argument("--max-feed-recoveries", type=int, default=0, choices=range(4))
    p.add_argument("--observed-swing-history", action="store_true")
    p.add_argument("--seconds", type=int)
    p.add_argument("--sequence", type=int)
    a = p.parse_args(argv)
    if a.operation == 'check-degen-inputs' and (not a.capture_directory or not a.target_session):
        p.error('check-degen-inputs requires --capture-directory and --target-session')
    if a.operation == "preopen-report" and a.sequence is None:
        p.error("preopen-report requires --sequence")
    if a.sequence is not None and a.operation not in ("preopen-report", "preopen-inputs"):
        p.error("--sequence is only for preopen-report or preopen-inputs")
    if (a.scope_binding is not None or a.candidate_id is not None) and a.operation not in {'prepare-session', 'review-scope-setup'}:
        p.error('Scope binding/candidate selection is only for session preparation or Scope review')
    if a.scope_contract_capture and a.operation not in {'review-scope-setup', 'prepare-session'}:
        p.error('Original Scope contract evidence requires session preparation or Scope review')
    if a.scope_input and a.operation != 'review-scope-setup':
        p.error('Original Scope evidence is only for read-only Scope setup review')
    if a.earnings_probe is not None and a.operation != "prepare-session":
        p.error("--earnings-probe is only for prepare-session")
    if a.observed_swing_history and a.operation not in {'prepare-session', 'review-scope-setup'}:
        p.error("--observed-swing-history is only for preparation or Scope review")
    if a.swing_capture_directory and (a.operation not in {'prepare-session', 'review-scope-setup'} or not a.observed_swing_history):
        p.error("--swing-capture-directory requires preparation/review --observed-swing-history")
    if (a.operation in ("prepare-profile", "prepare", "enroll", "run", "enroll-session", "apply-strategy-upgrade")) != (
        a.expected_review is not None
    ):
        p.error("Only prepare-profile/prepare/enroll/run require --expected-review")
    if (a.operation == "stop") != (a.expected_container is not None):
        p.error("Only stop requires --expected-container")
    if a.seconds is not None and a.operation not in ("review-run", "run"):
        p.error("Duration is only for session review/run")
    if a.resume_flat and a.operation not in ("review-run", "run"):
        p.error("--resume-flat requires review-run or run")
    if a.max_feed_recoveries and (a.operation not in ("review-run", "run") or not a.resume_flat):
        p.error("--max-feed-recoveries requires a reviewed --resume-flat run")
    fd = None
    try:
        if os.geteuid() != 0:
            raise ValueError("Root host operator required")
        fd = os.open(LOCK, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
        private(LOCK)
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.chdir(Path(__file__).resolve().parents[1])
        if h.command(["git", "status", "--porcelain"]).stdout:
            raise ValueError("Clean release checkout required")
        release = h.command(["git", "rev-parse", "HEAD"]).stdout.strip()
        release = h.artifact.runtime_release(release)
        if not re.fullmatch("[a-f0-9]{40}", release):
            raise ValueError("Pinned release required")
        result = run(a, release)
        print(json.dumps(result, sort_keys=True))
        return 2 if ((a.operation == "preopen-inputs" and result.get("status") != "PREOPEN_INPUTS_PREPARED")
                     or (a.operation == 'check-degen-inputs' and result.get('status') != 'INPUTS_OBSERVED')
                     or (a.operation == "preopen-report" and result.get("status") != "SAVED_PREOPEN_REPLAY")
                     or result.get("status") == "CAPTURE_FAILED"
                     or (a.operation in ("check-read-auth", "login-read-auth")
                         and result.get("status") != "READ_AUTH_VERIFIED")) else 0
    except (
        OSError,
        ValueError,
        RuntimeError,
        KeyError,
        TypeError,
        h.subprocess.SubprocessError,
    ) as exc:
        reason = (
            str(exc) if type(exc) in (ValueError, RuntimeError) else "HOST_INSPECTION_UNAVAILABLE"
        )
        report = {"status": "UNAVAILABLE", "reason": reason, "live_enabled": False}
        if isinstance(exc, SnapshotFailure):
            report.update(reason=str(exc), stage=exc.stage)
        if isinstance(exc, HostCommandFailure):
            report.update(reason=str(exc), module=exc.module, exit_code=exc.exit_code)
            if exc.failure is not None:
                report["failure"] = exc.failure
        print(json.dumps(report), file=sys.stderr)
        return 2
    finally:
        if fd is not None:
            os.close(fd)


if __name__ == "__main__":
    raise SystemExit(main())
