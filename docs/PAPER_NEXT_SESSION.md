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

## Reboot observation resolved

The operator supplied the [saved SHADOW health result](PAPER_SHADOW_HEALTH_20261130.json)
at 22:46 UTC. The process has a current heartbeat, zero restarts and no reported
OOM. It preserves HALTED with `APITimeoutError`, tied to synthetic cycle 119's
October 13 slot. That slot is not the original error's wall-clock timestamp.
The exact saved SHADOW release preserves halts across startup while heartbeating;
this is sufficient to explain its unhealthy label. It is a separate legacy
service from connected PAPER and does not establish a new resize fault.

**No further server command is requested for this finding.** Retain that halt and
the connected PAPER review hold. Host inventory and this health observation are
complete; don't restart services or rerun a long soak to investigate this label.

## Engineering work

The [storage implementation](PAPER_TELEMETRY_IMPLEMENTATION_20261130.md) now includes
explicit stopped-owner migration, a separate bounded writer and report handling.
Local regressions cover migration interruption, financial tampering/rollback,
paid usage, uncertain orders, protective exit during diagnostic failure and mixed
account publication. This is candidate code, not an installed repair or a loaded
entry-latency qualification. Existing accounts retain v1 until an explicit migration.

Next complete terminal evidence sealing and immutable-artifact promotion checks,
then exercise the migrated format with repeated entry/protective exit/recovery
under representative history, original deadlines and the approved resources.
Migration is not exposed as an operator command by this change.

New host duration starts remain blocked until promotion prerequisites exist.
No new soak, deployment or resume is requested by this procedure. Zero fills alone
does not establish failure; a running container alone does not establish a healthy
feed. Real-provider and strategy operation remain separately unverified.
