# Current PAPER operator procedure

Updated December 4 UTC / December 3 New York, 2026. The user authorizes finishing
Trade-Bot and resuming daily PAPER after its required evidence. LIVE remains off.

## Current result

`trade-bot-recovery-check-geavq1pf` [failed](PAPER_HISTORY_TIMEOUT_HOST_20261204.json)
at 600.208 seconds in CALL preparation, before any trade/recovery phase. No OOM
or restart was observed. Do not repeat that unchanged image/workload.

Candidate `5438a0119871612d112d44457b14f08bce509283` removes duplicate response
mapping and parser construction. [Local measurements and review](PAPER_HISTORY_PREPARATION_20261204.md):
full native 2,500-packet/10,000-snapshot preparation completed in 226.125 seconds;
776 focused regressions passed. The host timeout is not yet closed.

## One host action

Run this block once. It preserves the installed checkout and original account.
It retains its own exact source, builds one new production image, then runs:

1. Retained-history CALL/PUT recovery, using the unchanged 600-second preparation
   ceiling and normal trading deadlines.
2. A fresh entry/exit and stopped terminal verification.
3. Three fresh entry/exit trials and stopped terminal verification.

The controller advances only after the prior stage passes and stops on the first
failure. It runs detached from your terminal with a two-hour outer limit, retains
all evidence, and prints one status command. It does not modify the daily timer,
clear holds, call the provider, install code, migrate the account or resume PAPER.
The disposable workload containers retain 2 CPU/2 GiB, no swap/network and no
credentials or original account mount.

```bash
(
set -euo pipefail
cd /opt/trade-bot-dashboard
release=5438a0119871612d112d44457b14f08bce509283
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

Expected immediate result: `STARTED`, evidence directory and `check_command`.
Use that printed command to inspect progress or the terminal result. Preparation
now reports input/snapshot counts and whether the owner's history transaction
committed. Expected bounded terminal result: `BOUNDED_CHECKS_PASSED` with three
passed stages. `FAILED` or `INTERRUPTED` requires inspection of the saved result;
there is no automatic retry. A launch error may conceal a started transient
service; inspect its retained candidate directory before any new launch.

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
