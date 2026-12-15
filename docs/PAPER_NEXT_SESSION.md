# Current PAPER operator procedure

December 15, 2026, New York. Build one repaired candidate and complete its bounded
checks. Runtime and harness: `88eb887e3d1475a8a2e62986e20031ab30578323`.
The [repair](PAPER_PUBLISHER_REPAIR_20261215.md) releases the native read lock before
private dashboard construction and removes repeated cold-reader validation work.
[Local validation](PAPER_PUBLISHER_REPAIR_VALIDATION_20261215.json) passes; the new
application still needs its own target-host image and results.

The failed `d2bbcb7` duration's last successful report shows six round trips, but
the publisher timed out later. Its old image and results remain historical; do
not reuse its image or launch the old follow again. This procedure supersedes the
previous diagnostic-only command and any earlier provider-date handoff.

Run this single block in the existing root server terminal:

```bash
(
set -euo pipefail
cd /opt/trade-bot-dashboard
release=88eb887e3d1475a8a2e62986e20031ab30578323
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

The detached service keeps its own pinned checkout and evidence, so disconnecting
the terminal does not stop it. Save the returned `evidence_directory` and exact
`check_command`. Check that command after about ten minutes for the early result;
the full candidate also runs dense recovery and repeated-entry checks and takes
longer. Return the final status from that same evidence directory.

The first gate now requires six native round trips, original entry margins,
publication from a source padded to at least 256 MiB, three unlocked-writer probes,
a fresh verified dashboard reader and unchanged-file cold checkpoint verification.
Padding is explicitly synthetic capacity data. The later CALL/PUT gate separately
exercises dense retained market history and forced recovery. Missing or failed
publication proof stops the candidate before another endurance attempt.

Success is `BOUNDED_CHECKS_PASSED` with all verified stage receipts. A failure or
`LAUNCH_UNCONFIRMED` requires inspection of the returned evidence, not another
launch. Do not begin the six-hour follow until this new image passes. Then reuse
that exact image for reporting/duration and the remaining release gates; provide
a current provider-session date at that later handoff.

The original account, enrollment, $1,000 PAPER bankroll, $1 daily/$5 total AI
budgets, risk limits, daily timer and review hold remain. Last confirmed deployment
is `2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`. This candidate does not deploy,
resume daily PAPER or enable LIVE. Full-release and connected operation remain
unverified.
