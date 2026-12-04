# Current PAPER operator procedure

Updated December 4 New York, 2026. The user authorizes finishing Trade-Bot and
resuming daily PAPER after its required evidence. LIVE remains off.

## Current result

The `5438a01` candidate at `trade-bot-candidate-qg_h7b55` is FAILED, not running.
Its retained-history CALL preparation completed in 562.805 seconds; the second
entry then timed out with only 0.619458 seconds left for native handoff. One
round trip completed and the next order remains UNKNOWN/halted in the disposable
fixture. [Exact failure/timings](PAPER_HISTORY_ENTRY_FAILURE_20261204.json).
PUT, fresh entry and entry-series did not run. Do not restart that unchanged image.

Release `616d9981928f0b23d62663621934c8712ff3723c` contains the
[screening repair](PAPER_STOCK_SCREENING_20261204.md): routine portfolio candidate
screening no longer advances the financial restore fence. New loss recognition,
Swing locks, model/order authorization and original deadlines remain enforced.
401 installed tests and the copied-history comparison pass; the host result is open.

## One host action

Run this once. It builds the new application once and checks that exact image
through retained-history CALL/PUT recovery, a fresh entry/exit, and three fresh
entry/exit trials. Each prerequisite must pass before the next starts. The final
reader rechecks every stage and matching artifact identity.

```bash
(
set -euo pipefail
cd /opt/trade-bot-dashboard
release=616d9981928f0b23d62663621934c8712ff3723c
git fetch origin slice2/robinhood-read-shadow
git merge-base --is-ancestor HEAD "$release"
git merge-base --is-ancestor "$release" FETCH_HEAD
test -z "$(git status --porcelain)" || { echo "Checkout has local changes."; exit 1; }
candidate=$(mktemp -d)
trap 'git worktree remove "$candidate"' EXIT
git worktree add --detach "$candidate" "$release"
python3 "$candidate/scripts/paper-candidate-check.py" start --checkout /opt/trade-bot-dashboard
)
```

The helper returns a retained evidence directory and its exact status command.
Use that returned command for progress and the terminal result. The work runs
detached from the terminal and stops on the first failure; there is no automatic
retry. A launch error may conceal a started transient service: inspect its
retained candidate directory before trying another launch.

Expected bounded terminal result is `BOUNDED_CHECKS_PASSED`, with all three stages
passed on one image. A failed or incomplete result remains failed/incomplete.
The outer controller has a two-hour ceiling. Individual history preparation keeps
600 seconds; its last successful host margin was narrow. Preserve all evidence.

The helper does not install code, alter the timer, clear review holds, migrate or
mount the original account, call providers or resume daily PAPER. Disposable
workers retain their 2 CPU/2 GiB allowance, no swap/network and no credentials.

## Remaining release boundary

Even a bounded pass is not full release qualification. Finish repeated active
lifecycle/endurance promotion on this exact image, then real-provider readiness,
original-account backup/migration/install, the exact reviewed retained-timeout
resume and connected daily sessions. The duration launcher and full-release
promotion remain blocked pending that implementation/evidence. Do not substitute
old artifact results or force entries to make an ordinary HOLD day look active.

Earlier `fa21f7a` entry/recovery/migration results and `b6c3b15` provider catalog
results remain historical evidence for those images. The provider's after-hours
freshness flags were false. No newer installation is observed than
`2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`; the original owner remains at the
retained failed `daily-20261123` review boundary. Preserve enrollment, limits,
account, timer, evidence and legacy SHADOW halt.
