# Current PAPER operator procedure

Runtime/helper release: `d2bbcb729c19161062c1b6d0bc1da817c7bd2399`.

The latest [host candidate](PAPER_ACCUMULATED_MARGIN_HOST_20261214.json) completed
all six native entries/exits but failed the sixth timing margin: 1.471569 seconds
remaining for 0.794689 seconds transport, below the unchanged 2:1 requirement.
Preserve that failed candidate and the earlier duration/uncertain order evidence.
The [targeted repair](PAPER_ENTRY_REVIEW_REUSE_20261214.md) removes repeated packet
preflights within each execution review and hardens private SDK child completion.
[Final installed evidence](PAPER_ENTRY_REVIEW_VALIDATION_20261214.json) passes six
round trips, twelve fills, 72 slots, 66 charges, all timing margins and flat/cold
verification in 146.65 seconds. The smallest ratio is 2.274. This is local
accelerated evidence; the new server image and continuous duration remain unqualified.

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
release=d2bbcb729c19161062c1b6d0bc1da817c7bd2399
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

The stored Scope observer's two-second read limit also fails on a retained test
database in both prior and repaired builds. That remains an open capacity issue;
there is no all-green suite or Scope readiness claim. This candidate is DEGEN only.
