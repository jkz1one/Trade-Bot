# Current PAPER operator procedure

Updated November 29, 2026. The operator approved the proposed hosting change:
**2 vCPU / 4 GiB host, up to $35/month for the Droplet, excluding backups/tax**.
The next worker allowance is **2 vCPU / 2 GiB**. This page is the only current
operator procedure. [Work order](DELIVERY_PLAN.md) and
[resource implementation and review](PAPER_RESOURCES_20261129.md).

Last confirmed installed connected release is
`2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`. Preserve its account, enrollment,
risk/AI limits and review hold. The resource patch is not installed on the server.
Resizing does not qualify the runtime or raise the installed container limits.
No deployment, new test, resume, halt reset or evidence cleanup is requested.
No host check or resize is claimed without operator output.

## Resize the existing host

1. In DigitalOcean, inspect this Droplet's resize options. Choose the compatible
   **Basic Premium AMD, 2-vCPU/4-GiB** option within the approved monthly limit.
   Use CPU/RAM-only resizing (keep disk size fixed); the target plan must still
   allow at least the current approximately 50-GB disk. Do not select a rebuild
   or migration to a different configuration family. If that plan is unavailable
   or above the approved limit, report the actual options before shutting down.
2. Run the block below in Termius. It requires the known installed release, a clean
   checkout, the existing enabled/active timer, a persisted pause/review hold and
   no outstanding launch or active PAPER/soak worker. It temporarily stops the
   timer, waits for the controller lock and shuts down gracefully. A failed check
   restores the timer; it does not create or clear a pause/hold. Successful shutdown
   disconnects SSH. The timer remains enabled for boot, when the retained hold
   still prevents launch.
3. With the Droplet off, take a snapshot and wait for completion. Then apply the
   selected CPU/RAM-only resize and power on. Keep the snapshot through verification.
   Allow a maintenance window; DigitalOcean notes that a move to another hypervisor
   can take time even when the disk size stays fixed. Do not upgrade Ubuntu or
   change the bot release during this maintenance.

```bash
(
  set -euo pipefail
  cd /opt/trade-bot-dashboard
  test "$(git rev-parse HEAD)" = 2d538b7f32afa7b6df09e7af0d3534e9e27f71e5
  test -z "$(git status --porcelain)"
  timer=trade-bot-paper-daily.timer
  test "$(systemctl is-enabled "$timer")" = enabled
  systemctl is-active --quiet "$timer"
  trap 'systemctl start "$timer"' EXIT
  systemctl stop "$timer"
  test -f /var/lib/trade-bot-paper-daily/controller.lock
  exec 9<>/var/lib/trade-bot-paper-daily/controller.lock
  flock -w 45 9
  python3 scripts/paper-daily.py status | python3 -c '
import json, sys
d = json.load(sys.stdin)
o = d.get("operation") or {}
held = d.get("paused") is True or o.get("attention") == "SESSION_STOPPED_REVIEW_REQUIRED"
pending = any((x.get("launch_attempted") and not x.get("done")) or x.get("awaiting_container") for x in (o.get("days") or {}).values())
if (d.get("config") or {}).get("release") != "2d538b7f32afa7b6df09e7af0d3534e9e27f71e5" or not held or pending:
    sys.exit("STOP: installed release/hold/launch state needs review; no shutdown.")
print(json.dumps({"release": d["config"]["release"], "paused": d.get("paused"), "attention": o.get("attention"), "status": o.get("status")}))
'
  for label in trade-bot.connected-session-v1 trade-bot.offline-soak-v1; do
    active=$(docker ps --filter "label=$label" --format '{{.Names}}')
    test -z "$active" || { echo "Active worker: $active; no shutdown."; exit 1; }
  done
  shutdown -h now
  trap - EXIT
)
```

This uses the installed scheduler's persisted `attention`/pause semantics, reviewed
at the exact installed commit. It does not rely on the cached `reasons` field alone.
The controller lock remains held through the checks and shutdown request. If a
guard stops this block, paste its output; do not bypass the guard with `resume`.

## Verify after power-on

Reconnect in Termius, run this read-only block and paste its output. Expected:
two CPUs, roughly 4 GiB RAM, the same checkout/installed release, the original
pause/review hold, an active timer and the existing dashboard/shadow containers.
If a service did not return, diagnose its saved state before changing it.

```bash
cd /opt/trade-bot-dashboard
date -u '+UTC: %Y-%m-%d %H:%M:%S'
nproc
free -h
git rev-parse HEAD
systemctl is-active trade-bot-paper-daily.timer
python3 scripts/paper-daily.py status | python3 -c 'import json,sys; d=json.load(sys.stdin); o=d.get("operation") or {}; print(json.dumps({"installed_release":(d.get("config") or {}).get("release"),"paused":d.get("paused"),"attention":o.get("attention"),"status":o.get("status"),"reasons":o.get("reasons"),"observed_at":d.get("observed_at")},indent=2))'
docker ps --format 'Container={{.Names}} Status={{.Status}}'
```

[DigitalOcean resize documentation](https://docs.digitalocean.com/products/droplets/how-to/resize/)
documents the graceful shutdown, backup, CPU/RAM-only and disk-compatibility rules.
[Docker resource documentation](https://docs.docker.com/engine/containers/resource_constraints/)
explains why host resizing alone does not change a worker's configured limits.

## Engineering work after capacity is available

The next proof is repeated entry, protective exit and recovery in one long-lived
owner, with representative history/load, original deadlines and measured acceptance
margin on one immutable artifact. The existing three-fresh-process entry profile
does not meet that contract. Resolve the entry/protection architecture and implement
artifact promotion before requesting this proof. New host duration starts are now
blocked in code until promotion prerequisites are implemented; old results remain
readable. Hardware confirmation alone is not an instruction to launch endurance.

Zero fills alone does not establish failure; a running container alone does not
establish a healthy feed. Connected provider/strategy operation remains unverified.
