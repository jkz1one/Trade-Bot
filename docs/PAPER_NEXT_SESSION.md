# Current PAPER operator procedure

Updated December 3, 2026. The operator's [post-resize output](PAPER_HOST_RESIZE_20261130.json)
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
The failed check and its writer-health extraction are complete. The next action
is one short offline check of the reviewed report fix below; no deployment or resume.
Zero fills alone
does not establish failure; a running container alone does not establish a healthy
feed. Real-provider and strategy operation remain separately unverified.

The December 2 dashboard text (controller checked 09:30:02 AM ET) still names
`daily-20261123`, stopped after 177m 39s on November 23. The current controller-check
timestamp is not a new worker start or a new failure. The failed/stale banner
remains consistent with the preserved review hold and last confirmed installed
release. No host inspection beyond operator-supplied output is claimed.

## Published candidate and one bounded host check

The operator authorized publication on December 2. The GitHub connection published
the reviewed local trees unchanged, with new commit metadata:

| Reviewed local commit | Published commit | Verified tree |
| --- | --- | --- |
| `55229cb0347538736cadd20d4f95d6e3dc37f38e` | `59174436066612671d24f67a46c134d87518ef4e` | `c559a5ff95c1d8a9660f3dad3e4dacdaf8eb24a4` |
| `e1dd38ff3091a664161488d31a56a6ef9ec719dc` | `40859aacd8336f6af99a54a51dbbdaa4da1eef19` | `87100ef21131d8f160f1ae23a2a11dd5243fee26` |

The published **40859aa** check has completed. The operator supplied its result
at December 3, 15:58:53 UTC (10:58:53 AM ET): two decisions, one synthetic entry/exit
round trip, 34 delivered captures, 335.561 seconds observed, then
`TERMINAL_WRITERS_INCOMPLETE`. Peak memory was 962,121,728 of 2,147,483,648 bytes,
with no limit/OOM events or restarts. Final accounting and qualification remain
unavailable. The [report contention investigation](PAPER_REPORT_CONTENTION_20261203.md)
reproduces a real source read-lock conflict and repairs live timing reports to use
a private snapshot. The saved rows subsequently confirmed a single `CLOSED` writer
with `dropped=0`, `pending=0`, `failures=1`, and `last_error=SQLITE_BUSY`. This
identifies the terminal predicate failure and matches the local reproduction;
the original host lock holder was not recorded.

Preserve that failed evidence. The repair is published as
`fa21f7a812e8937dba2d9072c653543269ce5e77` and has 348 relevant passing checks,
including the 112-MiB archive/read-lock regression. The next action is **one
335-second offline entry/exit check** of this changed artifact under the same
2-CPU/2-GiB allowance. It uses a new disposable account, has no network/credentials,
and preserves the installed account, limits, release, timer and review hold.
The image build may fetch its pinned dependencies. The launcher refuses competing
workers or insufficient headroom; do not bypass a refusal.

Run this block once and paste its launch output. Long commands stay on one line
for Termius. The test continues after disconnecting.

```bash
(
  set -euo pipefail
  cd /opt/trade-bot-dashboard
  release=fa21f7a812e8937dba2d9072c653543269ce5e77
  git fetch origin slice2/robinhood-read-shadow
  git merge-base --is-ancestor HEAD "$release"
  git merge-base --is-ancestor "$release" FETCH_HEAD
  test -z "$(git status --porcelain)" || { echo "Checkout has local changes."; exit 1; }
  candidate=$(mktemp -d)
  git worktree add --detach "$candidate" "$release"
  trap 'git worktree remove "$candidate"' EXIT
  python3 "$candidate/scripts/paper-soak-host.py" start --profile entry --resource-profile paper-2cpu-2g-v1 --checkout /opt/trade-bot-dashboard
)
```

After about seven minutes, run the exact `check_command` printed at launch and
paste the result. Acceptance requires entry/exit, final verified flat accounting,
complete terminal evidence, closed writers with zero failed/dropped/pending
records, and no runtime/publication/native failure, restart or OOM. A running
container or launch receipt is not acceptance. On failure retain the new evidence
and investigate; do not repeat unchanged code.

A successful result still needs the saved checker's independent `qualify` operation
before same-image repeated-entry work. Long duration and deployment remain blocked
by their broader prerequisites. A short fixture pass cannot establish connected
feed/strategy behavior or a complete PAPER trading day.
