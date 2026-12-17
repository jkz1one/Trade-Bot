# Current PAPER operator procedure

December 17, 2026, New York. **Review hold. No new launch confirmed.**
[Candidate `trade-bot-candidate-7g8es9kl`](PAPER_PREPARATION_HOST_20261217.json)
failed the preparation memory check under harness `d5c1181`. The worker
exited 1. Its last inner marker PREPARED was written before the parent
rejected the peak. Trading, CALL, PUT and entry trials did not run.

Retain that candidate and `trade-bot-recovery-check-_6xuy8vn`, their worktrees,
image, containers and databases, and all earlier evidence. Do not rerun the
failed harness. The operator already supplied the
saved phase counters and disk sample. [The offline repair](PAPER_PREPARATION_20261217.md)
requires separate server verification before any claim of improved margin.
The [local workload](PAPER_PREPARATION_20261217.md#full-size-offline-follow-up-failed)
missed timing margins. Its unresolved sixth entry was in a disposable offline
fixture. The server stopped before trading. Keep the review hold in place.
A new bounded diagnostic on the same image requires separate authorization.
The [new disk check](PAPER_STORAGE_20261217.md) cannot authorize launch.
No cleanup, Docker pruning or retirement of retained worktrees is authorized.

The pinned runtime is `0126433ae39f4e960718caf771af5f3d63afe969`, image
`sha256:ac2738fce3ec56a41743985993341162c3371480d4a59a764fff3f99bca48cec`
with `row-checkpoint-v1`, two CPUs and 2 GiB. No image change is approved by
the result. The peak was 1,810,714,624 bytes, 92,727,706 above the ceiling.

## One operator decision

**Only if explicitly approving one new offline diagnostic**, paste the single
line below once as root. Skip it if already issued, another job is active,
or the launch outcome is uncertain. Do not edit a hash or substitute the
branch tip. This selects harness `65cebcf` with split fixture creation and
stopped migration, capacity checks and retained failure diagnostics.
It fetches the working branch, leaves the installed checkout in place and
removes only the temporary launcher it creates. The service retains separate
worktrees and all its results. The initial space check requires 8 GiB and
24,576 available inodes on the evidence filesystem.

```bash
(set -euo pipefail; cd /opt/trade-bot-dashboard; h=65cebcf94994b8b8231fe786b845ee761fb00dee; d=/var/lib/trade-bot-paper-soak; r=$d/trade-bot-candidate-7g8es9kl/runtime; exec 9<"$d"; flock -n 9; git fetch -q origin slice2/robinhood-read-shadow; git merge-base --is-ancestor "$h" FETCH_HEAD; w=$(mktemp -d); git worktree add -q --detach "$w" "$h"; trap 'git worktree remove "$w"' EXIT; p=$w/scripts/paper-candidate-check.py; if f=$(grep -Fl "$h" "$d"/trade-bot-candidate-*/candidate.json); then python3 -I "$p" status --summary --evidence "${f%/*}"; else test "$?" = 1; test "$(git -C "$r" rev-parse HEAD)" = 0126433ae39f4e960718caf771af5f3d63afe969; python3 -I "$p" start --checkout "$PWD" --runtime-checkout "$r" --image-id sha256:ac2738fce3ec56a41743985993341162c3371480d4a59a764fff3f99bca48cec --storage-profile row-checkpoint-v1; fi)
```

Send the returned JSON. Preserve the new evidence directory and
`check_command`. Use only that read-only command for progress. STARTED
confirms launch only. On LAUNCH_UNCONFIRMED, lost output, a refusal, a failed
stage or an interrupted controller, stop and report the response. Do not
start again. The job has a 9,000-second outer limit and stops on failure.

## Before progressing

Even on a reported pass, hold for [reverification](PAPER_RECEIPT_VALIDATION_20261217.md#operator-measurements)
using the current branch verifier against the saved evidence. The launcher
retains its original checker. Only a fresh recheck provides
`history_measurements`. No further run is authorized here.

Require the full history and all six round trips, the original entry, dashboard
and publication margins, at least 20% cgroup headroom and zero max/OOM events,
both CALL/PUT recoveries, single entry and the three-trial entry series.
Only `BOUNDED_CHECKS_PASSED` with three reverified receipts for the same
image permits progression to reporting, uninterrupted 21,480-second duration
and remaining release gates. Acceptance stays open.

Preserve the original account, $1,000 PAPER bankroll, $1 daily/$5 total AI
budgets, risk limits, enrollment, timer, review hold and deployment.
No daily PAPER resumption or LIVE operation is authorized.
