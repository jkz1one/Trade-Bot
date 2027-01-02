"""Offline Docker command/state boundary for the actual host session launcher."""

import copy
import importlib.util
import json
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/connected-session-host.py"
IMAGE = "sha256:" + "a" * 64
RELEASE = "b" * 40


def test_history_report_is_offline_read_only_without_restart(monkeypatch):
    m = load()
    monkeypatch.setattr(m, "image", lambda _: IMAGE)
    monkeypatch.setattr(m.h, "container", lambda _: {
        "Config": {"Labels": {m.LABEL: "yes"}},
        "State": {"Status": "exited", "StartedAt": "2026-10-30T18:30:22Z",
                  "FinishedAt": "2026-10-30T18:40:34Z"},
    })
    calls = []
    def docker(*args, **kwargs):
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, '{}', '')
    monkeypatch.setattr(m.h, "docker", docker)
    m.run(SimpleNamespace(operation="history-report", run_id="paper-oct30-4"), RELEASE)
    assert len(calls) == 1
    command = calls[0]
    assert command[command.index("--network") + 1] == "none"
    assert "app.mixed.history_clock_replay" in command
    assert "type=bind,src=/var/lib/trade-bot-connected/owner,dst=/state/owner,readonly" in command
    assert not any('/auth' in item or '/run/secrets' in item for item in command)


def test_execute_reports_only_fixed_rollover_failure_codes(monkeypatch):
    m = load()
    for payload, expected in (({"reason": "SESSION_CLOSED"}, "SESSION_CLOSED"),
                              ({"reason": "private-token"}, "Host command failed")):
        def docker(*args, **kwargs):
            assert kwargs["allow_failure"] is True
            return subprocess.CompletedProcess(args, 2, json.dumps(payload), "private-stderr")
        monkeypatch.setattr(m.h, "docker", docker)
        with pytest.raises(RuntimeError, match=expected) as caught:
            m.execute(IMAGE, "app.mixed.feed_rollover", [], [])
        assert "private" not in str(caught.value)


def test_preopen_failure_returns_native_bounded_diagnostic_without_stderr(monkeypatch):
    m = load()
    payload = {'status': 'UNAVAILABLE', 'reason': 'SAVED_PREOPEN_REPLAY_UNAVAILABLE',
               'binding_checks': {'schema_contract': False}, 'live_enabled': False}
    monkeypatch.setattr(m.h, 'docker', lambda *a, **k:
        subprocess.CompletedProcess(a, 2, json.dumps(payload), 'private-stderr'))
    assert m.execute(IMAGE, 'app.mixed.preopen_replay', [], []) == payload


def load():
    spec = importlib.util.spec_from_file_location("session_under_test", SCRIPT)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


@pytest.mark.parametrize('outcome', ['INPUTS_OBSERVED', 'INPUTS_UNAVAILABLE', 'NOT_TESTED', 'timeout',
                                     'incomplete_report', 'exit_mismatch'])
def test_readiness_mounts_no_owner_or_model_and_always_cleans_up(tmp_path, monkeypatch, outcome):
    m = load()
    source, output, state, auth = [tmp_path / name for name in ('catalog', 'output', 'state', 'auth')]
    for path in (source, output, state, auth):
        path.mkdir(mode=0o700)
    config = state / 'config'
    config.mkdir(mode=0o700)
    for path in [*(source / name for name in ('contracts.json', 'quotes-1.json', 'quotes-2.json', 'quotes-3.json')),
                 config / 'policy.json', config / 'schemas.json', auth / 'robinhood-oauth.json']:
        path.write_text('{}')
        path.chmod(0o600)
    monkeypatch.setattr(m, 'STATE', state)
    monkeypatch.setattr(m, 'AUTH', auth)
    monkeypatch.setattr(m, 'image', lambda _: IMAGE)
    monkeypatch.setattr(m, 'no_active_session', lambda: None)
    # Ownership is covered by existing host tests; these fixtures are local-user files.
    monkeypatch.setattr(m, 'private', lambda *args: None)
    monkeypatch.setattr(m.tempfile, 'mkdtemp', lambda **kwargs: str(output))
    calls = []
    def docker(*args, **kwargs):
        calls.append((args, kwargs))
        if args[0] == 'run':
            if outcome == 'timeout':
                raise subprocess.TimeoutExpired('docker', 240)
            observed = outcome in ('INPUTS_OBSERVED', 'incomplete_report', 'exit_mismatch')
            (output / 'report.json').write_text(json.dumps({
                'version': 'degen-input-readiness-v1', 'target_session': '2026-10-28',
                'status': 'INPUTS_OBSERVED' if observed else outcome,
                'planned_samples': 3, 'attempted_samples': 3, 'usable_samples': 3,
                'samples': [{'inputs_observed': True}] * (2 if outcome == 'incomplete_report' else 3),
                'live_enabled': False, 'trading_ready': False, 'owner_modified': False}))
            return subprocess.CompletedProcess(args, 0 if observed and outcome != 'exit_mismatch' else 2, '', '')
        return subprocess.CompletedProcess(args, 0, '', '')
    monkeypatch.setattr(m.h, 'docker', docker)
    command = SimpleNamespace(operation='check-degen-inputs', target_session='2026-10-28',
                              capture_directory=str(source))
    if outcome in ('incomplete_report', 'exit_mismatch'):
        with pytest.raises(RuntimeError, match='READINESS_REPORT_INVALID'):
            m.run(command, RELEASE)
    else:
        result = m.run(command, RELEASE)
        assert result['status'] == ('INPUTS_UNAVAILABLE' if outcome == 'timeout' else outcome)
        assert result['evidence_directory'] == str(output)
    args, kwargs = calls[0]
    assert kwargs['timeout'] == 240 and 'app.mixed.feed_readiness' in args
    assert args[args.index('--network') + 1] == 'bridge'
    mounts = [v for v in args if v.startswith('type=bind')]
    assert len(mounts) == 5
    assert f'type=bind,src={source},dst=/catalog,readonly' in mounts
    assert f'type=bind,src={auth},dst=/auth' in mounts  # token refresh/lease only
    assert all('/owner' not in v and '/run/secrets' not in v and '/collector' not in v for v in args)
    assert calls[-1][0] == ('rm', '--force', output.name)


def test_readiness_rejects_running_session_before_provider_or_output(monkeypatch):
    m = load()
    monkeypatch.setattr(m, 'image', lambda _: IMAGE)
    def blocked():
        raise ValueError('ACTIVE_SESSION')
    monkeypatch.setattr(m, 'no_active_session', blocked)
    monkeypatch.setattr(m.h, 'docker', lambda *a, **k: pytest.fail('Unexpected provider command'))
    with pytest.raises(ValueError, match='ACTIVE_SESSION'):
        m.run(SimpleNamespace(operation='check-degen-inputs', target_session='2026-10-28'), RELEASE)


@pytest.mark.parametrize('extra', [[], ['--target-session', '2026-10-28'], ['--capture-directory', '/catalog']])
def test_readiness_cli_requires_target_and_catalog_before_host_access(extra):
    with pytest.raises(SystemExit) as caught:
        load().main(['check-degen-inputs', *extra])
    assert caught.value.code == 2


@pytest.mark.parametrize('operation', ['review-strategy-upgrade', 'apply-strategy-upgrade'])
def test_strategy_upgrade_mounts_only_apply_configuration_writable(tmp_path, monkeypatch, operation):
    m = load()
    state = tmp_path / 'state'; state.mkdir(mode=0o700)
    config = state / 'config'; config.mkdir(mode=0o700)
    for name in ('policy.json', 'schemas.json'):
        path = config / name; path.write_text('{}'); path.chmod(0o600)
    monkeypatch.setattr(m, 'STATE', state)
    monkeypatch.setattr(m, 'image', lambda _: IMAGE)
    monkeypatch.setattr(m, 'no_active_session', lambda: None)
    calls = []
    def docker(*args, **kwargs):
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, '{}', '')
    monkeypatch.setattr(m.h, 'docker', docker)
    review = 'c' * 64
    m.run(SimpleNamespace(operation=operation, expected_review=review), RELEASE)
    invocation = calls[0]
    assert invocation[invocation.index('--network') + 1] == 'none'
    assert not any('/auth' in x or '/run/secrets' in x for x in invocation)
    if operation == 'apply-strategy-upgrade':
        assert f'type=bind,src={state},dst=/state' in invocation
        assert not any('dst=/state/config,' in x for x in invocation)
        for name in ('policy.json', 'schemas.json'):
            assert f'type=bind,src={config / name},dst=/state/config/{name},readonly' in invocation
        assert invocation[-2:] == ('--expected-review', review)
    else:
        assert f'type=bind,src={state},dst=/state,readonly' in invocation
    # Ordinary writable runtime/enrollment operations still cannot alter config.
    assert f'type=bind,src={config},dst=/state/config,readonly' in m.config_mounts(True)
    with pytest.raises(ValueError, match='requires writable'):
        m.config_mounts(amend_strategy=True)


def test_session_preparation_mounts_optional_original_earnings_read_only(tmp_path, monkeypatch):
    m = load()
    captures = tmp_path / 'captures'; captures.mkdir(mode=0o700)
    for name in ('contracts.json', 'quotes-1.json', 'quotes-2.json', 'quotes-3.json'):
        path = captures / name; path.write_text('{}'); path.chmod(0o600)
    earnings = tmp_path / 'probe.json'; earnings.write_text('{}'); earnings.chmod(0o600)
    monkeypatch.setattr(m, 'image', lambda release: IMAGE)
    monkeypatch.setattr(m, 'bundle', lambda image: None)
    monkeypatch.setattr(m, 'no_active_session', lambda: None)
    monkeypatch.setattr(m, 'config_mounts', lambda: [])
    seen = []
    monkeypatch.setattr(m, 'execute', lambda *args: seen.append(args) or {})
    args = SimpleNamespace(operation='prepare-session', target_session='2026-10-30',
                           next_policy=str(tmp_path / 'proposal' / 'policy.json'),
                           capture_directory=str(captures), earnings_probe=str(earnings))
    m.run(args, RELEASE)
    call = seen[0]
    assert call[1] == 'app.mixed.simulation_catalog'
    assert call[2][-2:] == ['--earnings-probe', '/earnings/probe.json']
    assert f'type=bind,src={earnings},dst=/earnings/probe.json,readonly' in call[3]
    assert not any('/auth' in x or 'model_key' in x for x in call[3])


@pytest.fixture
def host(tmp_path, monkeypatch):
    m = load()
    monkeypatch.setattr(m.os, 'sched_getaffinity', lambda _: {0, 1})
    original_read = Path.read_text
    monkeypatch.setattr(Path, 'read_text', lambda path, *a, **k:
        'MemTotal: 4000000 kB\nMemAvailable: 3000000 kB\n'
        if str(path) == '/proc/meminfo' else original_read(path, *a, **k))
    calls = []
    containers = {}
    for key in ("STATE", "EXPORTS", "AUTH"):
        path = tmp_path / key.lower()
        path.mkdir(mode=0o700)
        monkeypatch.setattr(m, key, path)
    for path in (m.STATE / "config", m.STATE / "owner"):
        path.mkdir(mode=0o700)
    for path in (m.AUTH / "robinhood-oauth.json", m.AUTH / "discovery.json"):
        path.write_text("synthetic-unused")
        path.chmod(0o600)
    manifest = {
        "review_sha256": "c" * 64,
        "binding": {"secret_files": {}},
        "entry_blockers": ["UNKNOWN"],
        "population_id": "host-test",
        "initial_virtual_capital": "1000",
        "maximum_plays": 2,
        "families": ["DEGEN"],
    }
    workers = {"shadow": "original", "observer": "original"}
    monkeypatch.setattr(m.h, "workers", lambda: copy.deepcopy(workers))
    monkeypatch.setattr(m.h, "container", lambda name, missing=False: containers.get(name))

    def docker(*args, **kwargs):
        calls.append(args)
        if args[0] == "ps":
            out = ""
        elif args[:2] == ("image", "inspect"):
            out = json.dumps([{"Id": IMAGE, "Config": {"Env": ["TRADER_RELEASE_SHA=" + RELEASE]}}])
        elif args[:2] == ("run", "-d"):
            name = args[args.index("--name") + 1]
            containers[name] = {
                "Id": "container-1",
                "Image": IMAGE,
                "State": {"Running": True},
                "Config": {"Labels": {m.LABEL: "review"}},
                "HostConfig": {'NanoCpus': int(args[args.index('--cpus') + 1]) * 1000000000,
                               'Memory': int(args[args.index('--memory') + 1]),
                               'MemorySwap': int(args[args.index('--memory-swap') + 1]),
                               'PidsLimit': int(args[args.index('--pids-limit') + 1])},
                "RestartCount": 0,
            }
            out = "container-1\n"
        elif args[0] == "stop":
            for item in containers.values():
                item["State"]["Running"] = False
            out = "container-1"
        elif "-m" in args:
            module = args[args.index("-m") + 1]
            if module == "app.mixed.host_bundle":
                out = json.dumps(manifest | {"status": "HOST_BUNDLE_VERIFIED"})
            elif module == "app.mixed.connected_owner":
                out = json.dumps(
                    {
                        "review_sha256": "d" * 64,
                        "entry_blockers": ["UNKNOWN"],
                        "status": "OWNER_AND_COLLECTOR_ENROLLED",
                    }
                )
            elif module == "app.mixed.connected_runtime":
                out = json.dumps(
                    {
                        "owner_state": {"owner_revision": 1},
                        "effective_policy_sha256": "e" * 64,
                        "dashboard_snapshot": {"binding_sha256": "f" * 64},
                        "entry_blockers": ["UNKNOWN"],
                    }
                )
            elif module == "app.mixed.dashboard_snapshot":
                out = '{"status":"PUBLISHED"}'
            else:
                pytest.fail(module)
        else:
            pytest.fail(repr(args))
        return subprocess.CompletedProcess(args, 0, out, "")

    monkeypatch.setattr(m.h, "docker", docker)
    return m, calls, containers, workers, manifest


def test_enrollment_and_run_mounts_keep_offline_stages_without_broker_auth(host):
    m, calls, _containers, _, _ = host
    plan = m.review(IMAGE, "enroll")
    assert m.apply(plan)["dashboard_snapshot_created"]
    offline = list(calls)
    assert all(c[c.index("--network") + 1] == "none" for c in offline if c[0] == "run")
    assert all(c[c.index("--cpus") + 1] == "1" for c in offline if c[0] == "run")
    assert all(str(m.AUTH) not in " ".join(c) for c in offline)
    plan = m.review(IMAGE, "run", 60, "session-one")
    result = m.apply(plan)
    assert result["status"] == "SESSION_STARTED" and result["seconds"] == 60
    live = next(c for c in calls if c[:2] == ("run", "-d"))
    assert live[live.index("--restart") + 1] == "no"
    assert live[live.index("--network") + 1] == "bridge"
    assert live[live.index("--cpus") + 1] == str(plan["binding"]["resources"]["cpus"])
    assert live[live.index('--memory') + 1] == str(2 * 1024**3)
    assert live[live.index('--memory-swap') + 1] == str(2 * 1024**3)
    assert result["resources"] == plan["binding"]["resources"]
    assert result["resources"]["cpus"] == min(2, result["resources"]["available_logical_cpus"])
    assert result["resources"]["available_logical_cpus"] >= 1
    assert live[live.index("--stop-timeout") + 1] == "45"
    assert "--publish" not in live and "-p" not in live
    assert live[-2:] == ("--seconds", "60")
    assert live[live.index("--directory") + 1] == "/state/owner"
    assert live[live.index("--snapshot-owner") + 1] == "/source"
    checks = [c for c in calls if "app.mixed.connected_runtime" in c and "check" in c]
    assert checks
    assert all(c[c.index("--directory") + 1] == "/state/owner" for c in checks)
    assert all(c[c.index("--snapshot-owner") + 1] == "/source" for c in checks)
    assert f"type=bind,src={m.STATE}/config,dst=/state/config,readonly" in live
    assert f"type=bind,src={m.AUTH},dst=/auth" in live
    assert f"type=bind,src={m.AUTH}/discovery.json,dst=/auth/discovery.json,readonly" in live
    assert "TRADER_LIVE_ENABLED=false" in live
    with pytest.raises(ValueError, match="already exists"):
        m.review(IMAGE, "run", 60, "session-one")
    assert not any(c[0] in ("rm", "rename", "start") for c in calls)


def test_upgraded_owner_gets_separate_bound_snapshot_for_create_review_and_run(host):
    m, calls, _, _, manifest = host
    manifest['strategy_amendment_sha256'] = '7' * 64
    old = m.EXPORTS / 'connected-v1'
    old.mkdir(mode=0o711)
    evidence = old / 'original'; evidence.write_bytes(b'retain old snapshot')
    m.snapshot(IMAGE)
    create = next(c for c in calls if 'app.mixed.dashboard_snapshot' in c)
    assert create[create.index('--destination') + 1] == '/exports/connected-price-options-v1'
    assert create[create.index('--network') + 1] == 'none'
    assert f'type=bind,src={m.STATE}/owner,dst=/source,readonly' in create
    assert not any('/auth' in a or '/run/secrets' in a for a in create)
    checks = [c for c in calls if 'app.mixed.connected_runtime' in c]
    assert checks and all('--snapshot-directory' not in c for c in checks)
    plan = m.review(IMAGE, 'run', 60, 'upgraded')
    assert plan['binding']['snapshot_directory'] == '/exports/connected-price-options-v1'
    m.apply(plan)
    check = [c for c in calls if 'app.mixed.connected_runtime' in c and 'check' in c][-1]
    live = next(c for c in calls if c[:2] == ('run', '-d'))
    for call in (check, live):
        assert call[call.index('--snapshot-directory') + 1] == plan['binding']['snapshot_directory']
    assert evidence.read_bytes() == b'retain old snapshot'
    assert not any(c[0] in ('rm', 'rename', 'start') for c in calls)


def test_snapshot_destination_change_cannot_reuse_run_review(host):
    m, calls, _, _, manifest = host
    plan = m.review(IMAGE, 'run', 60, 'changed-snapshot')
    manifest['strategy_amendment_sha256'] = '7' * 64
    with pytest.raises(ValueError, match='snapshot destination changed'):
        m.apply(plan)
    assert not any(c[:2] == ('run', '-d') for c in calls)


def test_incomplete_upgraded_owner_does_not_create_snapshot(host, monkeypatch):
    m, calls, _, _, manifest = host
    manifest['strategy_amendment_sha256'] = '7' * 64
    original = m.execute
    def execute(image, module, *args, **kwargs):
        if module == 'app.mixed.connected_runtime':
            raise ValueError('Pending amendment')
        return original(image, module, *args, **kwargs)
    monkeypatch.setattr(m, 'execute', execute)
    with pytest.raises(ValueError, match='Pending amendment'):
        m.snapshot(IMAGE)
    assert not any('app.mixed.dashboard_snapshot' in c for c in calls)


@pytest.mark.parametrize('symlink', [False, True])
def test_existing_snapshot_uses_native_publish_without_recreating(host, symlink):
    m, calls, _, _, manifest = host
    manifest['strategy_amendment_sha256'] = '7' * 64
    destination = m.EXPORTS / 'connected-price-options-v1'
    if symlink:
        destination.symlink_to(m.EXPORTS / 'missing')
    else:
        destination.mkdir(mode=0o711)
        (destination / '.pending.db').write_bytes(b'keep failed evidence')
    m.snapshot(IMAGE)
    command = next(c for c in calls if 'app.mixed.dashboard_snapshot' in c)
    assert command[command.index('app.mixed.dashboard_snapshot') + 1] == 'publish'
    if symlink:
        assert destination.is_symlink()
    else:
        assert (destination / '.pending.db').read_bytes() == b'keep failed evidence'


def test_explicit_snapshot_recovery_excludes_workers_and_mounts_only_readonly_source(host, monkeypatch):
    m, calls, _, _, manifest = host
    manifest['strategy_amendment_sha256'] = '7' * 64
    args = SimpleNamespace(operation="recover-snapshot")
    # This host fixture emulates Docker and the root-owned mount checks.
    result = m.run(args, RELEASE)
    assert result["status"] == "PUBLISHED"
    call, = [c for c in calls if 'app.mixed.dashboard_snapshot' in c]
    assert call[call.index('app.mixed.dashboard_snapshot') + 1] == "recover"
    assert call[call.index('--destination') + 1] == '/exports/connected-price-options-v1'
    assert call[call.index('--network') + 1] == 'none'
    assert [call[i+1] for i, flag in enumerate(call) if flag == '--mount'] == [
        f'type=bind,src={m.STATE},dst=/state,readonly', f'type=bind,src={m.STATE}/owner,dst=/source,readonly',
        f'type=bind,src={m.EXPORTS},dst=/exports',
    ]
    calls.clear()
    original = m.h.docker
    monkeypatch.setattr(m.h, "docker", lambda *a, **kw:
                        subprocess.CompletedProcess(a, 0, "active\n", "") if a[0] == "ps" else original(*a, **kw))
    with pytest.raises(ValueError, match="already running"):
        m.run(args, RELEASE)
    assert not any('app.mixed.dashboard_snapshot' in c for c in calls)


@pytest.mark.parametrize("stage", ["COPY_SOURCE", "private raw detail"])
def test_snapshot_deadline_exposes_only_bounded_stage_names(monkeypatch, stage):
    m = load()
    def failure(*args, **kwargs):
        public = {"status": "UNAVAILABLE", "reason": "DASHBOARD_SNAPSHOT_DEADLINE", "stage": stage}
        return subprocess.CompletedProcess(args, 2, json.dumps(public), "private stderr")
    monkeypatch.setattr(m.h, "docker", failure)
    with pytest.raises(RuntimeError, match="^DASHBOARD_SNAPSHOT_DEADLINE$") as error:
        m.execute(IMAGE, "app.mixed.dashboard_snapshot", [], [])
    assert getattr(error.value, "stage", None) == ("COPY_SOURCE" if stage == "COPY_SOURCE" else None)


def test_saved_preopen_report_is_read_only_and_offline(host, monkeypatch):
    m, calls, _, _, _ = host
    monkeypatch.setattr(m, 'image', lambda _: IMAGE)
    seen = []
    monkeypatch.setattr(m, 'execute', lambda *a, **k: seen.append(a) or {})
    m.run(SimpleNamespace(operation='preopen-report', sequence=132), RELEASE)
    assert len(seen) == 1 and seen[0][1] == 'app.mixed.preopen_replay'
    assert seen[0][2][-2:] == ['--sequence', '132']
    assert seen[0][3] == m.mount(m.STATE, '/state', True)
    assert not any('/auth' in x or '/exports' in x or '/secrets' in x for x in seen[0][3])


def test_changed_cpu_capacity_requires_a_new_review_before_launch(host, monkeypatch):
    m, calls, _, _, _ = host
    monkeypatch.setattr(m.os, "sched_getaffinity", lambda pid: {0, 1})
    original = m.review(IMAGE, "run", 60, "cpu-check")
    assert original["binding"]["resources"] == {
        **m.paper_resources.limits(m.paper_resources.PAPER), 'available_logical_cpus': 2}
    monkeypatch.setattr(m.os, "sched_getaffinity", lambda pid: {0})
    with pytest.raises(ValueError, match='REQUESTED_HOST_CPUS_UNAVAILABLE'):
        m.review(IMAGE, "run", 60, "cpu-check")
    with pytest.raises(ValueError, match="resources changed"):
        m.apply(original)
    assert not any(c[:2] == ("run", "-d") for c in calls)


def test_modified_cpu_quota_cannot_bypass_review(host):
    m, calls, _, _, _ = host
    plan = m.review(IMAGE, "run", 60, "cpu-check")
    plan["binding"]["resources"]["cpus"] = 8
    with pytest.raises(ValueError, match="resources changed"):
        m.apply(plan)
    assert not any(c[:2] == ("run", "-d") for c in calls)


@pytest.mark.parametrize('field,value', [('memory_bytes', 1024**3),
                                        ('memory_swap_bytes', -1), ('profile', 'other')])
def test_resource_changes_require_a_new_connected_review(host, field, value):
    m, calls, _, _, _ = host
    plan = m.review(IMAGE, 'run', 60, 'memory-check')
    plan['binding']['resources'][field] = value
    with pytest.raises(ValueError, match='resources changed'):
        m.apply(plan)
    assert not any(c[:2] == ('run', '-d') for c in calls)


def test_lost_memory_headroom_blocks_launch_after_review(host, monkeypatch):
    m, calls, _, _, _ = host
    plan = m.review(IMAGE, 'run', 60, 'memory-check')
    original_read = Path.read_text
    monkeypatch.setattr(Path, 'read_text', lambda path, *a, **k:
        'MemTotal: 4000000 kB\nMemAvailable: 1000000 kB\n'
        if str(path) == '/proc/meminfo' else original_read(path, *a, **k))
    with pytest.raises(ValueError, match='HOST_MEMORY_HEADROOM_REQUIRED'):
        m.apply(plan)
    assert not any(c[:2] == ('run', '-d') for c in calls)


def test_resource_mismatch_stops_only_the_just_launched_worker(host, monkeypatch):
    m, calls, containers, _, _ = host
    plan = m.review(IMAGE, 'run', 60, 'resource-check')
    def inspect(name, missing=False):
        item = containers.get(name)
        if item:
            item['HostConfig']['Memory'] = 1024**3
        return item
    monkeypatch.setattr(m.h, 'container', inspect)
    with pytest.raises(RuntimeError, match='resource limits differ'):
        m.apply(plan)
    assert [c for c in calls if c[0] == 'stop'] == [('stop', '--time', '45', 'container-1')]
    assert 'trade-bot-connected-resource-check' in containers  # Evidence retained.


@pytest.mark.parametrize(
    "seconds,run_id",
    [(0, "a"), (86401, "a"), (True, "a"), (60, "../a"), (60, "a,readonly"), (60, "")],
)
def test_invalid_bounded_run_is_refused(host, seconds, run_id):
    m, calls, _, _, _ = host
    with pytest.raises(ValueError):
        m.review(IMAGE, "run", seconds, run_id)
    assert not any(c[:2] == ("run", "-d") for c in calls)


def test_stop_requires_exact_container_id_and_retains_it(host):
    m, calls, containers, _, _ = host
    m.apply(m.review(IMAGE, "run", 60, "test"))
    args = SimpleNamespace(operation="stop", run_id="test", expected_container="wrong")
    with pytest.raises(ValueError, match="Exact inspected"):
        m.run(args, RELEASE)
    assert containers["trade-bot-connected-test"]["State"]["Running"]
    args.expected_container = "container-1"
    assert not m.run(args, RELEASE)["state"]["Running"]
    assert "trade-bot-connected-test" in containers
    assert not any(c[0] == "rm" for c in calls)


def test_changed_worker_after_start_stops_only_new_session(host, monkeypatch):
    m, calls, containers, workers, _ = host
    plan = m.review(IMAGE, "run", 60, "test")
    original = m.h.docker

    def change(*args, **kwargs):
        result = original(*args, **kwargs)
        if args[:2] == ("run", "-d"):
            workers["shadow"] = "external-change"
        return result

    monkeypatch.setattr(m.h, "docker", change)
    with pytest.raises(RuntimeError, match="new session stopped"):
        m.apply(plan)
    assert not containers["trade-bot-connected-test"]["State"]["Running"]
    assert ("stop", "--time", "45", "container-1") in calls


def test_existing_active_session_prevents_another_launch(host, monkeypatch):
    m, calls, _, _, _ = host
    original = m.h.docker

    def active(*args, **kwargs):
        if args[0] == "ps":
            return subprocess.CompletedProcess(args, 0, "already-running\n", "")
        return original(*args, **kwargs)

    monkeypatch.setattr(m.h, "docker", active)
    with pytest.raises(ValueError, match="already running"):
        m.review(IMAGE, "run", 60, "new")
    assert not any(c[:2] == ("run", "-d") for c in calls)


def test_private_mount_rejects_symlink_and_public_file(tmp_path):
    if os.getuid() != 0:
        pytest.skip("Root host check")
    m = load()
    p = tmp_path / "input"
    p.write_text("test")
    p.chmod(0o600)
    m.private(p)
    link = tmp_path / "link"
    link.symlink_to(p)
    with pytest.raises(ValueError):
        m.private(link)
    p.chmod(0o644)
    with pytest.raises(ValueError):
        m.private(p)


def test_stop_does_not_require_image_or_configuration(host, monkeypatch):
    m, _, containers, _, _ = host
    m.apply(m.review(IMAGE, "run", 60, "test"))
    monkeypatch.setattr(m, "image", lambda *_a: pytest.fail("Stop inspected release image"))
    monkeypatch.setattr(m, "bundle", lambda *_a: pytest.fail("Stop opened configuration"))
    result = m.run(
        SimpleNamespace(operation="stop", run_id="test", expected_container="container-1"), RELEASE
    )
    assert not result["state"]["Running"] and containers


def test_stale_host_review_refuses_before_launch(host, monkeypatch):
    m, calls, _, _, _ = host
    plan = m.review(IMAGE, "run", 60, "test")
    args = SimpleNamespace(operation="run", seconds=60, run_id="test", expected_review="0" * 64)
    with pytest.raises(ValueError, match="review changed"):
        m.run(args, RELEASE)
    assert not any(c[:2] == ("run", "-d") for c in calls)
    args.expected_review = plan["review_sha256"]
    assert m.run(args, RELEASE)["status"] == "SESSION_STARTED"


def test_resume_requires_review_binding_and_reaches_bounded_container(host, monkeypatch):
    m, calls, _, _, _ = host
    original = m.execute
    def execute(image, module, args, mounts, **kwargs):
        result = original(image, module, args, mounts, **kwargs)
        if module == "app.mixed.connected_runtime":
            result["owner_state"]["halt_reason"] = "OPTION_RUNTIME_STOPPED"
        return result
    monkeypatch.setattr(m, "execute", execute)
    plan = m.review(IMAGE, "run", 600, "resume-test", resume_flat=True)
    assert plan["binding"]["resume_flat_reviewed_revision"] == 1
    ordinary = m.review(IMAGE, "run", 600, "resume-test")
    assert plan["review_sha256"] != ordinary["review_sha256"]
    m.apply(plan)
    invocation = next(c for c in calls if c[:2] == ("run", "-d"))
    assert invocation[invocation.index("--resume-flat-reviewed-revision") + 1] == "1"


@pytest.mark.parametrize('resume,allowance', [(False, 0), (True, 0), (True, 1)])
def test_display_failure_review_binds_protection_only_and_forbids_entry_resume(host, monkeypatch, resume, allowance):
    m, calls, _, _, _ = host
    healthy = m.review(IMAGE, 'run', 600, 'held-protection')
    original = m.execute

    def execute(image, module, args, mounts, **kwargs):
        result = original(image, module, args, mounts, **kwargs)
        if module == 'app.mixed.connected_runtime':
            result['owner_state']['halt_reason'] = 'OPTION_RUNTIME_STOPPED'
            result['dashboard_snapshot'].update(startup_mode='PROTECTION_ONLY', publication_available=False)
            result['entry_blockers'] = ['CONNECTED_PUBLICATION_FAILED']
        return result

    monkeypatch.setattr(m, 'execute', execute)
    if resume:
        with pytest.raises(ValueError, match='protection only'):
            m.review(IMAGE, 'run', 600, 'held-protection', resume_flat=resume, max_feed_recoveries=allowance)
        assert not any(c[:2] == ('run', '-d') for c in calls)
    else:
        plan = m.review(IMAGE, 'run', 600, 'held-protection')
        assert plan['binding']['startup_mode'] == 'PROTECTION_ONLY'
        assert plan['review_sha256'] != healthy['review_sha256']
        m.apply(plan)
        invocation = next(c for c in calls if c[:2] == ('run', '-d'))
        assert '--resume-flat-reviewed-revision' not in invocation
        assert '--max-feed-recoveries' not in invocation


def test_swing_preparation_uses_separate_readonly_capture_mount(tmp_path, monkeypatch):
    m = load()
    captures, swing = tmp_path / 'degen', tmp_path / 'swing'
    for folder in (captures, swing):
        folder.mkdir(mode=0o700)
        for name in ('contracts.json', 'quotes-1.json', 'quotes-2.json', 'quotes-3.json'):
            path = folder / name
            path.write_text('{}')
            path.chmod(0o600)
    monkeypatch.setattr(m, 'image', lambda release: IMAGE)
    monkeypatch.setattr(m, 'bundle', lambda image: None)
    monkeypatch.setattr(m, 'no_active_session', lambda: None)
    monkeypatch.setattr(m, 'config_mounts', lambda: [])
    seen = []
    monkeypatch.setattr(m, 'execute', lambda *args: seen.append(args) or {})
    args = SimpleNamespace(operation='prepare-session', target_session='2026-10-30',
        next_policy=str(tmp_path / 'proposal/policy.json'), capture_directory=str(captures),
        swing_capture_directory=str(swing), observed_swing_history=True)
    m.run(args, RELEASE)
    call = seen[0]
    assert '--observed-swing-history' in call[2]
    assert call[2][call[2].index('--swing-capture-directory')+1] == '/swing-captures'
    assert f'type=bind,src={swing},dst=/swing-captures,readonly' in call[3]
    assert not any('/auth' in value or 'model_key' in value for value in call[3])


def test_scope_setup_review_is_readonly_and_never_requires_stopping_workers(tmp_path, monkeypatch):
    m = load()
    captures = tmp_path/'owner-review-captures'
    captures.mkdir(mode=0o700)
    for name in ('contracts.json','quotes-1.json','quotes-2.json','quotes-3.json'):
        p = captures/name
        p.write_text('{}'); p.chmod(0o600)
    evidence = tmp_path/'scope.json'; evidence.write_text('{}'); evidence.chmod(0o600)
    monkeypatch.setattr(m, 'image', lambda _: IMAGE)
    monkeypatch.setattr(m, 'bundle', lambda _: None)
    monkeypatch.setattr(m, 'no_active_session', lambda: pytest.fail('Read-only review attempted to stop/check workers'))
    monkeypatch.setattr(m, 'config_mounts', lambda: [])
    calls = []
    monkeypatch.setattr(m, 'execute', lambda *args: calls.append(args) or {})
    m.run(SimpleNamespace(operation='review-scope-setup', target_session='2026-11-05',
        capture_directory=str(captures), scope_binding=str(evidence), scope_input=str(evidence),
        scope_contract_capture=str(evidence), candidate_id=['explicit-id']), RELEASE)
    call = calls[0]
    assert call[1]=='app.mixed.scope_setup' and '--candidate-id=explicit-id' in call[2]
    assert '--output' not in call[2] and '--report' not in call[2]
    assert call[3][::2] == ['--mount'] * 4
    assert sorted(call[3][1::2]) == sorted([
        f'type=bind,src={captures},dst=/captures,readonly',
        f'type=bind,src={evidence},dst=/scope/binding.json,readonly',
        f'type=bind,src={evidence},dst=/scope/scope_contract_capture.json,readonly',
        f'type=bind,src={evidence},dst=/scope/scope_input.json,readonly',
    ])


@pytest.mark.parametrize('sequence', [None, 132])
def test_preopen_collection_mounts_owner_read_only_without_model_or_publisher(tmp_path, monkeypatch, sequence):
    m = load()
    state, auth = tmp_path / 'state', tmp_path / 'auth'
    for path in (state, state / 'config', state / 'collector'):
        path.mkdir(mode=0o700)
    if sequence is None:
        auth.mkdir(mode=0o700)
        for name in ('robinhood-oauth.json', 'discovery.json'):
            path = auth / name; path.write_text('{}'); path.chmod(0o600)
    monkeypatch.setattr(m, 'STATE', state)
    monkeypatch.setattr(m, 'AUTH', auth)
    monkeypatch.setattr(m, 'image', lambda _: IMAGE)
    monkeypatch.setattr(m, 'bundle', lambda _: {})
    monkeypatch.setattr(m, 'no_active_session', lambda: None)
    calls = []
    def docker(*args, **kwargs):
        calls.append(args)
        return subprocess.CompletedProcess(args, 2, '{"status":"PREOPEN_INPUTS_BLOCKED","live_enabled":false}', '')
    monkeypatch.setattr(m.h, 'docker', docker)
    result = m.run(SimpleNamespace(operation='preopen-inputs', target_session='2026-11-02', sequence=sequence), RELEASE)
    assert result['status'] == 'PREOPEN_INPUTS_BLOCKED'
    command = calls[0]
    assert command[command.index('--network') + 1] == ('bridge' if sequence is None else 'none')
    if sequence is not None:
        assert not any('/auth' in x for x in command)
        assert command[command.index('--sequence') + 1] == '132'
    assert f'type=bind,src={state},dst=/state,readonly' in command
    assert f'type=bind,src={state / "collector"},dst=/state/collector' in command
    assert not any('/run/secrets' in x or '/exports' in x for x in command)
    assert 'app.mixed.preopen_inputs' in command


@pytest.mark.parametrize('failed', [False, True])
def test_capture_session_retains_private_evidence_without_owner_mount(tmp_path, monkeypatch, failed):
    m = load()
    auth, destination = tmp_path / 'auth', tmp_path / 'captures'
    auth.mkdir(mode=0o700); destination.mkdir(mode=0o700)
    for name in ('robinhood-oauth.json', 'discovery.json'):
        path = auth / name; path.write_text('{}'); path.chmod(0o600)
    monkeypatch.setattr(m, 'AUTH', auth)
    monkeypatch.setattr(m, 'image', lambda _: IMAGE)
    monkeypatch.setattr(m, 'no_active_session', lambda: None)
    monkeypatch.setattr(m.tempfile, 'mkdtemp', lambda **kwargs: str(destination))
    calls = []
    def docker(*args, **kwargs):
        calls.append(args)
        if not failed:
            path = destination / 'report.json'
            path.write_text(json.dumps({'status':'CATALOG_CAPTURED','target_session':'2026-11-02','live_enabled':False}))
            path.chmod(0o600)
        summary = {'status': 'FAILED', 'schema_sha256': 'f' * 64, 'completed_reads': 0,
                   'failure': {'stage': 'VALIDATE_PLAN',
                               'causes': [{'error_class': 'SchemaContractChanged'}]}}
        return subprocess.CompletedProcess(args, 2 if failed else 0,
                                           json.dumps(summary) if failed else '', 'PRIVATE_RAW_ERROR')
    monkeypatch.setattr(m.h, 'docker', docker)
    result = m.run(SimpleNamespace(operation='capture-session', target_session='2026-11-02'), RELEASE)
    assert result['status'] == ('CAPTURE_FAILED' if failed else 'CATALOG_CAPTURED')
    assert result['evidence_directory'] == str(destination)
    if failed:
        assert result['failure']['stage'] == 'VALIDATE_PLAN'
        assert result['failure']['error_classes'] == ['SchemaContractChanged']
        assert result['failure']['schema_sha256'] == 'f' * 64
        assert result['exit_code'] == 2
    assert 'PRIVATE' not in json.dumps(result)
    assert calls[-1] == ('rm', '--force', destination.name)

    # Host fixture directories may themselves contain '/state'. Check the
    # actual container mount destinations and their exact allowed sources.
    command = calls[0]
    mounts = [dict(part.split('=', 1) for part in command[i+1].split(',') if '=' in part)
              for i, value in enumerate(command) if value == '--mount']
    assert [(m['src'], m['dst']) for m in mounts] == [
        (str(auth), '/auth'), (str(auth / 'discovery.json'), '/auth/discovery.json'),
        (str(destination), '/out')]
    assert not any(x in {'-v', '--volume', '--volumes-from'} for x in command)
    assert 'app.mixed.session_capture' in calls[0]

def test_capture_timeout_removes_its_named_container(tmp_path, monkeypatch):
    m = load()
    destination = tmp_path / 'capture'
    destination.mkdir()
    monkeypatch.setattr(m, 'image', lambda _: IMAGE)
    monkeypatch.setattr(m, 'no_active_session', lambda: None)
    monkeypatch.setattr(m, 'private', lambda *a: None)
    monkeypatch.setattr(m.tempfile, 'mkdtemp', lambda **kwargs: str(destination))
    calls = []
    def docker(*args, **kwargs):
        calls.append(args)
        if args[0] == 'run':
            assert args[args.index('--name') + 1] == destination.name
            raise subprocess.TimeoutExpired('docker', 210, output='PRIVATE_PROVIDER_OUTPUT')
        return subprocess.CompletedProcess(args, 0, '', '')
    monkeypatch.setattr(m.h, 'docker', docker)
    result = m.run(SimpleNamespace(operation='capture-session', target_session='2026-12-07'), RELEASE)
    assert result['status'] == 'CAPTURE_FAILED' and result['reason'] == 'HOST_CATALOG_TIMEOUT'
    assert calls[-1] == ('rm', '--force', destination.name)
    assert 'PRIVATE_PROVIDER_OUTPUT' not in json.dumps(result)



@pytest.mark.parametrize('maximum', [0, 1, 3])
def test_feed_recovery_cap_is_in_exact_host_review_and_container(host, monkeypatch, maximum):
    m, calls, _, _, _ = host
    original = m.execute
    def execute(image, module, args, mounts, **kwargs):
        result = original(image, module, args, mounts, **kwargs)
        if module == 'app.mixed.connected_runtime':
            result['owner_state']['halt_reason'] = 'OPTION_RUNTIME_STOPPED'
        return result
    monkeypatch.setattr(m, 'execute', execute)
    plan = m.review(IMAGE, 'run', 600, 'bounded-feed', resume_flat=True, max_feed_recoveries=maximum)
    default = m.review(IMAGE, 'run', 600, 'bounded-feed', resume_flat=True)
    assert (plan['review_sha256'] == default['review_sha256']) is (maximum == 0)
    result = m.apply(plan)
    invocation = next(c for c in calls if c[:2] == ('run', '-d'))
    assert result['automatic_resume'] is bool(maximum)
    assert result['max_feed_recoveries'] == maximum
    if maximum:
        assert invocation[invocation.index('--max-feed-recoveries') + 1] == str(maximum)
    else:
        assert '--max-feed-recoveries' not in invocation


@pytest.mark.parametrize('maximum', [-1, 4, True, 1])
def test_feed_recovery_without_valid_explicit_flat_review_is_refused(host, maximum):
    m, calls, _, _, _ = host
    with pytest.raises(ValueError, match='reviewed'):
        m.review(IMAGE, 'run', 600, 'bad-recovery', max_feed_recoveries=maximum)
    assert not calls


@pytest.mark.parametrize("module,detail,expected", [
    ("app.mixed.connected_runtime", {"reason": "CONNECTED_RUNTIME_UNAVAILABLE",
                                    "journal_issue": "JOURNAL_MODE_UNSAFE"}, "JOURNAL_MODE_UNSAFE"),
    ("app.mixed.daily_plan", {"reason": "JOURNAL_EMPTY"}, "JOURNAL_EMPTY"),
    ("app.mixed.dashboard_snapshot", {"reason": "DASHBOARD_SNAPSHOT_STORAGE_FULL"},
     "DASHBOARD_SNAPSHOT_STORAGE_FULL"),
    ("app.mixed.connected_runtime", {"reason": "CONNECTED_RUNTIME_UNAVAILABLE",
                                    "journal_issue": ["private-token"]}, "Host command failed"),
])
def test_host_reports_bounded_file_diagnostics(module, detail, expected, monkeypatch):
    host = load()
    monkeypatch.setattr(host.h, "docker", lambda *args, **kw: subprocess.CompletedProcess(
        args, 2, json.dumps(detail), "private-stderr"))
    with pytest.raises(RuntimeError, match=expected) as caught:
        host.execute(IMAGE, module, [], [])
    assert "private" not in str(caught.value)


def test_daily_info_failure_survives_host_cli_without_raw_output(tmp_path, monkeypatch, capsys):
    m = load()
    monkeypatch.setattr(m, 'LOCK', tmp_path / 'lock')
    monkeypatch.setattr(m.h, 'command', lambda args: subprocess.CompletedProcess(
        args, 0, RELEASE if 'rev-parse' in args else '', ''))
    private = 'PRIVATE_ACCOUNT_DETAILS'
    payload = {'reason': 'DAILY_INFO_UNAVAILABLE', 'failure': {
        'error_class': 'OperationalError', 'message': private,
        'frames': [{'file': 'app/options/observer.py', 'line': 123, 'locals': private},
                   {'file': '/root/' + private, 'line': 4},
                   {'file': 'app/../private.py', 'line': 5}]}}
    monkeypatch.setattr(m.h, 'docker', lambda *args, **kwargs: subprocess.CompletedProcess(
        args, 2, json.dumps(payload), private))
    monkeypatch.setattr(m, 'run', lambda args, release: m.execute(
        IMAGE, 'app.mixed.daily_plan', [], []))
    assert m.main(['daily-info']) == 2
    output = capsys.readouterr()
    report = json.loads(output.err)
    assert report == {'status': 'UNAVAILABLE', 'reason': 'DAILY_INFO_UNAVAILABLE',
        'module': 'app.mixed.daily_plan', 'exit_code': 2, 'live_enabled': False,
        'failure': {'error_class': 'OperationalError',
                    'frames': [{'file': 'app/options/observer.py', 'line': 123}]}}
    assert private not in output.out + output.err


@pytest.mark.parametrize('module', ['app.mixed.daily_plan', 'app.mixed.host_bundle'])
def test_unstructured_child_failure_identifies_module_and_exit(module, monkeypatch):
    m = load()
    monkeypatch.setattr(m.h, 'docker', lambda *args, **kwargs:
        subprocess.CompletedProcess(args, 137, 'PRIVATE_STDOUT', 'PRIVATE_STDERR'))
    with pytest.raises(m.HostCommandFailure) as caught:
        m.execute(IMAGE, module, [], [])
    assert caught.value.module == module and caught.value.exit_code == 137
    assert caught.value.failure is None and 'PRIVATE' not in str(caught.value)


def test_capture_failure_retains_phase_schema_and_codes_without_raw_provider_text():
    m = load()
    payload = {'status': 'FAILED', 'schema_sha256': 'f' * 64, 'completed_reads': 0,
        'failure': {'stage': 'VALIDATE_PLAN', 'message': 'PRIVATE_PROVIDER_TEXT',
                    'causes': [{'error_class': 'ExceptionGroup'},
                               {'error_class': 'SchemaContractChanged'},
                               {'error_class': 'PRIVATE_TOKEN', 'http_status': 401}]}}
    stream = json.dumps({'status': 'COMPLETE'}) + '\n' + json.dumps(payload) + '\nPRIVATE_STDOUT'
    result = m.capture_failure(stream)
    assert result == {'stage': 'VALIDATE_PLAN', 'schema_sha256': 'f' * 64, 'completed_reads': 0,
                      'error_classes': ['ExceptionGroup', 'SchemaContractChanged', 'OTHER_ERROR'],
                      'http_statuses': [401]}
    assert 'PRIVATE' not in json.dumps(result)
    assert m.capture_failure('x' * 65537) == {}
    assert m.capture_failure('["PRIVATE"]') == {}
