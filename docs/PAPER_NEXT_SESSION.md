# Current PAPER operator procedure

Updated December 3, 2026. The user has authorized completing the remaining work
and resuming daily PAPER. [Retained-account migration rehearsal and read
authentication now pass on the host](PAPER_MIGRATION_HOST_20261203.json). The
original account is unchanged; [continuous recovery now passes](PAPER_RECOVERY_HOST_20261203.json)
in the same qualified image. Do not repeat completed entry, recovery, migration-copy or auth checks
without a changed source/artifact or a new failure.

The first failed helper directory `trade-bot-migration-check-ha7c2rva` remains
historical evidence. Its [startup repair](PAPER_MIGRATION_STARTUP_20261203.md)
was followed by the successful host rehearsal at
`trade-bot-migration-check-w1hft2a1`.

## Verified short-test result

Candidate `fa21f7a812e8937dba2d9072c653543269ce5e77` used image
`sha256:70319495246ed723eacc0e1f3ba21f83ef5e583d3484fa89057fd660bdee530b`
for both the single entry and the three-trial series under `paper-2cpu-2g-v1`.
The saved checker independently verified stopped evidence in that same image.
[Exact operator-supplied evidence](PAPER_ENTRY_SERIES_HOST_20261203.json).

| Proof | Evidence directory suffix | Verified status |
| --- | --- | --- |
| Single entry | `trade-bot-offline-soak-fa21f7a812e8-ph239vmz` | `ENTRY_GATE_PASSED` |
| Three fresh-account trials | `trade-bot-offline-soak-fa21f7a812e8-6f3xo21b` | `ENTRY_SERIES_PASSED` |

Both directories remain under `/var/lib/trade-bot-paper-soak`. Preserve them and
the failed `40859aa` evidence; do not rebuild, overwrite or relabel those proofs.
All three series trials completed one entry and exit, verified flat accounting and
met their recorded native timing margin. The series ran from 18:32:17 to 18:50:15
UTC, exited 0 and had no restart/OOM. Container-lifetime peak memory reached
1,601,036,288 of 2,147,483,648 bytes, without memory-limit events. This does not
establish steady-state demand or a full trading day.

The older `INCOMPLETE/DETACHED_TELEMETRY_TERMINAL_PROOF_REQUIRED` observations
preceded the successful `qualify` operations. Saved report fields marked
`LIVE_OBSERVATION_NOT_TERMINAL_PROOF` and `qualification_ready=false` describe that
report boundary; they do not override the separately pinned qualification receipt.
A historical report's wall-clock age is not a new feed failure after clean shutdown.

## Preserve the installed service

Last confirmed connected release remains
`2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`. The timer was active, `paused=false`,
with `SESSION_STOPPED_REVIEW_REQUIRED`; no newer deployment is established.
The dashboard still refers to the failed `daily-20261123` session. Its current
controller-check time is not a new worker start or a new failure. Preserve account,
enrollment, limits, timer, review hold, worker evidence and LIVE-disabled state.

The [host resize](PAPER_HOST_RESIZE_20261130.json) and
[legacy SHADOW halt](PAPER_SHADOW_HEALTH_20261130.json) observations are complete.
Do not repeat inventory, clear either halt or restart the legacy SHADOW service.
The candidate resource contract has been used for these disposable offline tests;
it has not been installed for connected PAPER.

## Current host action

Recovery is complete: both CALL and PUT cases finished three paid round trips,
exactly six submissions and verified flat accounting, with no unresolved orders.
The worker exited 0 without restart/OOM. Container-lifetime peak memory reached
1,546,031,104 bytes under the 2-GiB limit, without memory-limit events.

Run provider preflight using the already published handoff helper and the exact
qualified runtime checkout. This reads the saved timeout evidence, temporarily
quiesces/restores the timer, captures real provider catalogs and refreshes the
derived account display. It does not migrate the original account, clear the
review hold, launch a daily worker or resume scheduling. It can run independently
of the remaining history/capacity work.

```bash
(
set -euo pipefail
cd /opt/trade-bot-dashboard
helper=908fa96eb1f2cf4fa78acbb3c59de96aa87b00a8
release=fa21f7a812e8937dba2d9072c653543269ce5e77
proof=/var/lib/trade-bot-paper-soak/trade-bot-offline-soak-fa21f7a812e8-6f3xo21b
git fetch origin slice2/robinhood-read-shadow
git merge-base --is-ancestor HEAD "$release"
git merge-base --is-ancestor "$release" "$helper"
git merge-base --is-ancestor "$helper" FETCH_HEAD
test -z "$(git status --porcelain)" || { echo "Checkout has local changes."; exit 1; }
candidate=$(mktemp -d)
trap 'git worktree remove "$candidate/runtime" 2>/dev/null || true; git worktree remove "$candidate/helper" 2>/dev/null || true; rmdir "$candidate" 2>/dev/null || true' EXIT
git worktree add --detach "$candidate/helper" "$helper"
git worktree add --detach "$candidate/runtime" "$release"
python3 "$candidate/helper/scripts/paper-release.py" preflight --runtime-checkout "$candidate/runtime" --checkout /opt/trade-bot-dashboard --qualification "$proof" --after-read-timeout daily-20261123
)
```

Expected success is `CANDIDATE_READ_CHECKED`, with a retained evidence directory.
Supply the final JSON if it fails; do not retry unchanged or clear the saved hold.
Authentication alone did not establish these market catalog reads. A successful
preflight still does not establish sustained fresh quotes or strategy readiness.
The dashboard continues to refer to the old installed session until deployment
and a new daily worker are separately verified.

The source entry series is
`/var/lib/trade-bot-paper-soak/trade-bot-offline-soak-fa21f7a812e8-6f3xo21b`.
The passed migration-copy receipt is
`/var/lib/trade-bot-paper-soak/trade-bot-migration-check-w1hft2a1`.
Provider authentication was verified, but market reads have not yet been tested.

## Next source and host boundary

The [paused account handoff](PAPER_ACCOUNT_HANDOFF_20261203.md) now implements a
verified durable backup and explicit migration without an unsafe old-code rollback.
It accepts a separate clean runtime checkout so the original qualified image can
be retained. It also checks the exact saved timeout before provider preflight and
again after migration, without clearing the review hold. Successful installation
will remain paused until the explicit existing resume operation succeeds.

`paper-release.py preflight` is not read-only: it quiesces/restores the timer,
captures provider inputs and publishes a derived display. An active offline
qualification blocks it. Its exact `--after-read-timeout daily-20261123` review
can accept only the retained stopped, flat owner with that specific timeout and
saved worker identity. It cannot approve other errors or reset daily history.
The consolidated command above is the current host action after recovery passed.

Supported financial-history/load and full-day behavior remain unverified. The
real retained account's 9,412 events and 7,577 snapshots are now observed, but
migration/publication success does not establish their effect on active admission.
A [bounded local history measurement](PAPER_HISTORY_BOUNDARY_20261203.md) confirms
that retained snapshots increase transaction cost; it is not a loaded entry pass.
Keep intentional crash-related diagnostic gaps distinct from clean terminal proof.
New duration starts and deployment still fail closed at their unfinished promotion
contracts. The new installation/migration implementation does not bypass them.

Remaining sequence: finish the declared history and endurance promotion contract
while checking authentic provider inputs, then install/migrate
the original account, apply exact saved-timeout resume, and observe a new daily
worker and current dashboard records. Current installed state remains the old
failure until host evidence establishes otherwise. Preserve LIVE-disabled mode,
bankroll, limits and all prior evidence throughout. Source work is tracked in
[DELIVERY_PLAN.md](DELIVERY_PLAN.md).
