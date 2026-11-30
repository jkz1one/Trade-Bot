# Current PAPER operator procedure

Updated November 30, 2026. The operator's [post-resize output](PAPER_HOST_RESIZE_20261130.json)
confirms **2 CPUs, 3.8 GiB total RAM and 3.1 GiB available**. The root filesystem
also grew to 76.45 GB (49.6% used in the login banner). Hardware inventory is now
complete; do not repeat the resize or try to shrink the disk.

Installed connected release remains `2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`.
The daily timer is active, `paused=false`, and persisted attention is
`SESSION_STOPPED_REVIEW_REQUIRED`. No PAPER worker appears in the supplied running
container list. Preserve the account, enrollment, limits, installed release and
review hold. The candidate [2-CPU/2-GiB worker contract](PAPER_RESOURCES_20261129.md)
has not been deployed. Host resizing does not change existing Docker limits or
qualify the trading runtime.

## One remaining reboot check

The dashboard and observer are running, but `trade-bot-shadow-shadow-1` reports
unhealthy. Its health check requires stored status RUNNING and a heartbeat at
most 90 seconds old (`app/robinhood/service.py:service_check`). A retained HALTED
state also fails that check, so this output alone cannot identify a new reboot
fault. Read the saved health result before choosing a repair.

Run this read-only block in Termius and paste the output. It only reads Docker's
saved state; it does not run the service, contact a provider, restart anything,
resume a scheduler or clear a halt. No configuration/environment values are printed.

```bash
date -u '+UTC: %Y-%m-%d %H:%M:%S'
docker inspect trade-bot-shadow-shadow-1 | python3 -c '
import json, sys
d = json.load(sys.stdin)[0]
s = d.get("State") or {}
h = s.get("Health") or {}
print(json.dumps({"state": {k: s.get(k) for k in ("Status", "StartedAt", "OOMKilled", "ExitCode")}, "restarts": d.get("RestartCount"), "health": h.get("Status"), "failing_streak": h.get("FailingStreak"), "last_checks": [{"at": x.get("End"), "exit_code": x.get("ExitCode"), "output": (x.get("Output") or "")[:1800]} for x in (h.get("Log") or [])[-2:]]}, indent=2))
'
```

## Engineering work

The [storage-boundary decision](PAPER_STORAGE_DECISION_20261130.md) selects separate
diagnostic storage while retaining authoritative financial/recovery checks. Its
local experiment is not an installed repair or a representative entry proof.
Complete the versioned migration/reader work and immutable-artifact qualification
contract, then demonstrate repeated entry, protective exit and unknown-outcome
recovery in one owner under load and original deadlines.

New host duration starts remain blocked until promotion prerequisites exist.
No new soak, deployment or resume is requested by this procedure. Zero fills alone
does not establish failure; a running container alone does not establish a healthy
feed. Real-provider and strategy operation remain separately unverified.
