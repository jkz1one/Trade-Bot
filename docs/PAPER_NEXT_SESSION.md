# Current PAPER operator procedure

Runtime/helper release: `30b140d4a48f972ddda3444f00902833a8a71e76`.

The December 14 native event confirms the fifth entry exhausted its original plan:
`FixtureProcessTimeout`, with 0.115401 seconds left at native spawn. Preserve the
failed duration and uncertain order. The [repair](PAPER_ENTRY_DEADLINE_REPAIR_20261214.md)
and [local evidence](PAPER_ENTRY_DEADLINE_VALIDATION_20261214.json) complete six
native round trips with real elapsed entry clocks, all 72 slots and 66 model charges,
flat accounting and cold verification. All six timing margins pass. This is local
accelerated evidence, not server or continuous-duration qualification.

## One bounded server action

Run the complete block once. It builds one new immutable image because application
code changed. It starts six accumulated native entry/exit lifecycles before expensive
retained-history setup. Passing that check advances automatically through loaded
CALL/PUT recovery, single entry and the three-trial entry series. Any failure stops
progress and retains evidence. This candidate does not install or resume daily PAPER.

```bash
(
set -euo pipefail
cd /opt/trade-bot-dashboard
release=30b140d4a48f972ddda3444f00902833a8a71e76
git fetch origin slice2/robinhood-read-shadow
git merge-base --is-ancestor HEAD "$release"
git merge-base --is-ancestor "$release" FETCH_HEAD
test -z "$(git status --porcelain)" || { echo "Checkout has local changes."; exit 1; }
work=$(mktemp -d)
trap 'git worktree remove "$work"' EXIT
git worktree add --detach "$work" "$release"
python3 -I "$work/scripts/paper-candidate-check.py" start --checkout /opt/trade-bot-dashboard --storage-profile row-checkpoint-v1
)
```

The launch prints its evidence directory and exact `check_command`. Use that
command after about five minutes for the first update; this is a progress check,
not a promise that the entire candidate has finished. The first active recovery
case is `FINANCIAL_HISTORY`; its successful receipt must contain six round trips,
72 evaluated decision slots, 66 model calls, twelve fills, all timing margins and
cold verification. Later CALL/PUT and entry-series stages take substantially longer.
The controller's 8,400-second bound includes the new separate check; original
entry/quote deadlines and existing lifecycle phase limits are unchanged.

The server-owned service keeps running after SSH disconnects. Keep the printed
path; do not start a second candidate to recover a disconnected terminal. Final
success is `BOUNDED_CHECKS_PASSED`. On failure, return that same status output;
keep the image and evidence instead of rerunning unchanged code.

After this new candidate passes, bind reporting and duration to its exact image
before production-image validation, copied-account migration and a current
provider-session check. Earlier passes belong to their original images. The old
failed follow must not be resumed or manually marked successful.

Original account, enrollment, $1,000 PAPER bankroll, $1 daily and $5 total AI budgets,
risk limits, daily timer and review hold stay in place. The last confirmed deployment
remains `2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`. LIVE is disabled. Production-image,
copy migration, authentic-provider checks and connected PAPER remain pending.
