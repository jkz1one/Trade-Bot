# Current PAPER operator procedure

Updated December 11 New York, 2026, under the approved delivery plan.

## Current result and one host action

Candidate `trade-bot-candidate-yfqyo5q6` remains interrupted and unqualified. The
[follow-up journal](PAPER_MAINTENANCE_HOST_20261211.json) shows broad service
restarts during unattended upgrades; maintenance is strongly supported as the
trigger, while the exact caller is not captured. The [reviewed repair](PAPER_MAINTENANCE_REPAIR_20261211.md)
protects only finite qualification services and preserves owned launch cleanup.
All 497 affected installed-package checks pass; host operation remains unverified.

Run this block once. It installs one scoped needrestart drop-in, verifies actual
configuration selection, and performs a five-second disposable termination probe.
Only an exact `MAINTENANCE_CHECK_PASSED` allows the fresh bounded candidate to
start. It reuses the existing runtime image; there is no rebuild or deployment.
The diagnostic runs detached and survives your SSH disconnect.

```bash
(
set -euo pipefail
cd /opt/trade-bot-dashboard
helper=14db2106d92da85b7f08611d9d8ae807ca351a2f
release=e88cb0623529d3f106744de66681f5a852e833fa
image_id=sha256:905a55cccd0b23936a87c62c35c611f2e450686f653da120839082e9e5f77334
git fetch origin slice2/robinhood-read-shadow
git merge-base --is-ancestor HEAD "$release"
git merge-base --is-ancestor "$release" "$helper"
git merge-base --is-ancestor "$helper" FETCH_HEAD
test -z "$(git status --porcelain)" || { echo "Checkout has local changes."; exit 1; }
candidate=$(mktemp -d)
trap 'git worktree remove "$candidate/runtime" 2>/dev/null || true; git worktree remove "$candidate/helper" 2>/dev/null || true; rmdir "$candidate" 2>/dev/null || true' EXIT
git worktree add --detach "$candidate/helper" "$helper"
git worktree add --detach "$candidate/runtime" "$release"
python3 "$candidate/helper/scripts/paper-maintenance-check.py" prepare --checkout /opt/trade-bot-dashboard
python3 "$candidate/helper/scripts/paper-candidate-check.py" start --checkout /opt/trade-bot-dashboard --runtime-checkout "$candidate/runtime" --image-id "$image_id" --storage-profile row-checkpoint-v1
)
```

Retain the maintenance receipt and newly printed `check_command`. Use that status
command after about ten minutes to confirm progress. The prior completed bounded
sequence took about 69 minutes; this is a comparison, not a completion guarantee.
The existing 7,800-second controller limit remains. A failed preparation stops the
block before the expensive candidate; supply its output instead of rerunning it.
If launch acknowledgment is unavailable, inspect the printed evidence command
before taking another action. Do not launch duplicates or restart old units.

The scoped policy does not prevent manual restarts, reboot, package-maintainer
restarts, or Docker/container termination. Failed or interrupted receipts never
become successful through replay. Update timers and trading services are unchanged.

## Remaining execution order

The block above verifies host service behavior with a short disposable check and
then runs loaded CALL/PUT recovery, entry and repeated entry on the retained image. Each
attempt gets new evidence; an interrupted workload is never resumed into a pass.
Follow with the matching short activity/reporting proof and the 21,480-second
measured duration. The accelerated session proof is not a six-hour runtime pass.

The existing release controller then verifies production-image/helper compatibility,
sealed migration on an account copy, authentic DEGEN SPY/QQQ observations and
model metadata authentication. A closed market performs no provider calls and does
not invalidate completed offline proof. [Release contract](PAPER_RELEASE_GATES_20261207.md).

The next required evidence is the new maintenance receipt and fresh candidate
result. The earlier failed candidate and recovery evidence must remain intact.

## Paused boundary

The original owner, enrollment, $1,000 PAPER bankroll, model/risk budgets, scheduler
and review hold remain unchanged. Installation and connected PAPER resume remain
separate controlled actions. No authentic structured model response, complete
connected trading session, profitable strategy or $200 live pilot is established.
LIVE remains disabled. The last confirmed deployment remains
`2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`.
