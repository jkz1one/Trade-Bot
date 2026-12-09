# Current PAPER operator procedure

Updated December 9 New York, 2026, under the approved delivery plan.

The retained duration `trade-bot-offline-soak-fd360222adbe-1ge305zk` is **FAILED**,
not running. Its release gate `trade-bot-release-gate-nvym1n63` stopped at that
prerequisite. Preserve both directories and their original results.

The [repair](PAPER_DURATION_REPAIR_20261209.md) corrects the duration tape and a
reproduced stock-source crash at the entry cutoff. The application change requires
a new image. Earlier `fd36022` recovery and entry passes remain evidence for that
older image; they cannot qualify new application bytes.

## Next action: build and check the repaired candidate

Run this block once. It builds one pinned production image, then checks loaded
CALL/PUT recovery, entry and repeated entry sequentially. No market-hours window
or provider credentials are needed for these offline checks. The server's original
account, deployed checkout, scheduler and review hold remain unchanged.

```bash
(
set -euo pipefail
cd /opt/trade-bot-dashboard
release=e88cb0623529d3f106744de66681f5a852e833fa
git fetch origin slice2/robinhood-read-shadow
git merge-base --is-ancestor HEAD "$release"
git merge-base --is-ancestor "$release" FETCH_HEAD
test -z "$(git status --porcelain)" || { echo "Checkout has local changes."; exit 1; }
candidate=$(mktemp -d)
trap 'git worktree remove "$candidate"' EXIT
git worktree add --detach "$candidate" "$release"
python3 "$candidate/scripts/paper-candidate-check.py" start --checkout /opt/trade-bot-dashboard --storage-profile row-checkpoint-v1
)
```

Keep the printed `evidence_directory` and `check_command`. The detached service
continues after SSH disconnects, and its retained source survives removal of the
temporary checkout. Use that exact status command after reconnecting. Successful
completion reports `BOUNDED_CHECKS_PASSED` and the new immutable `image_id`.
This is a bounded candidate check, not a duration, deployment or resume command.
The prior candidate took about 69 minutes; that is an observation, not a promised
completion time. Its controller has a 7,800-second bound. If a stage fails, retain
its specific failure and evidence; do not restart unchanged code.

## Subsequent gates on that exact image

After the new candidate passes, bind its image ID and stage receipts to one short
activity/reporting check. That check must verify two entries/exits, flat accounting
and independent stopped proof with the repaired harness. Then the duration gate
reuses the same image and matching candidate/reporting evidence for its 21,480-second
measured workload. Its new fixture-screening receipt must pass before the measured
loop begins. Neither the input screen nor the local accelerated 72-slot test is
a six-hour pass.

A successful stopped duration is independently qualified before the existing
release controller can validate production-image/helper compatibility, sealed
migration on an account copy, and three authentic DEGEN SPY/QQQ input samples
plus enrolled-model metadata authentication. Provider checks must use the current
market-session window and original source timestamps. A closed window performs
no provider calls; it does not require rerunning completed offline proof.

Do not substitute the old failed duration or its image in these gates. Completed
checks can be reused only when their artifact, configuration, workload and source
receipts still match. [Release gate contract](PAPER_RELEASE_GATES_20261207.md).

## What remains paused

A passing release bundle supports a separately reviewed paused installation.
Original-account migration/install and PAPER resume are separate actions.
No authentic structured model response, connected trading session, profitability
or approximately $200 live pilot is established by these offline checks.
Preserve the original enrollment, bankroll, model budgets, risk limits, timer and
review hold. LIVE stays disabled. No newer deployment is established than
`2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`.
