# Current PAPER operator procedure

Updated December 2, 2026. The operator's [post-resize output](PAPER_HOST_RESIZE_20261130.json)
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

The [terminal timing verifier](PAPER_TERMINAL_EVIDENCE_20261130.md) now seals and
rechecks stopped evidence against caller-retained pins and artifact expectations.
The [offline artifact handoff](PAPER_QUALIFICATION_HANDOFF_20261130.md) now requires
independent stopped verification before reusing the same image for repeated-entry
trials. Docker orchestration has local simulated fault checks; no new host proof
is claimed. [Bounded same-owner development checks](PAPER_LOADED_RECOVERY_20261202.md)
now complete three paid synthetic entry/exit lifecycles in each of two accounts
(CALL/child crash and PUT/lost response), with two abrupt owner restarts per
account, exactly-once recovery and independently verified flat accounting. They
use actual ticks/native children and concurrent publication, with declared flat
idle gaps. They are not continuous controller or host qualification; incomplete
diagnostic writer history stays visible.

The [production-image handoff](PAPER_RUNTIME_ARTIFACT_20261202.md) is now implemented:
new v4 qualification builds `Dockerfile.shadow`, repeated-entry checks reuse its
immutable image, and release read preflight consumes that same image without a
rebuild. The 490 local checks include actual native CALL/PUT lifecycles, but Docker
orchestration is simulated. Historical receipts remain readable; they cannot
be relabeled as new production-artifact evidence. Next establish the supported
financial-history envelope and host Docker behavior under the original deadlines
and approved resources. The old `paper-release.py deploy` path is now blocked
until full qualification is implemented; short entry repetition cannot authorize it.
Migration is not exposed as an operator command by this change.

New host duration starts remain blocked until promotion prerequisites exist.
No new soak, deployment or resume is requested by this procedure. Zero fills alone
does not establish failure; a running container alone does not establish a healthy
feed. Real-provider and strategy operation remain separately unverified.

The December 2 dashboard text (controller checked 09:30:02 AM ET) still names
`daily-20261123`, stopped after 177m 39s on November 23. The current controller-check
timestamp is not a new worker start or a new failure. The failed/stale banner
remains consistent with the preserved review hold and last confirmed installed
release. No host inspection beyond operator-supplied output is claimed.
