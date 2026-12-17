# Current PAPER operator procedure

December 17, 2026, New York. **Review hold. One offline run authorized. Awaiting launch receipt.**

The [candidate summary](PAPER_SPLIT_RECOVERY_HOST_20261217.json) and
[CALL child evidence](PAPER_CALL_PUBLICATION_HOST_20261217.json) have been
received. Keep `trade-bot-candidate-7ujqcjsv` and
`trade-bot-recovery-check-evm004a1` stopped. Preserve both checkouts,
the image, worker, original log, receipts, databases and all earlier
evidence. Do not restart that candidate or repeat the phase inspection.

The accelerated fixture completed six round trips with verified flat
accounting. Memory headroom was 30.91% through the failure. In the separate
CALL case, preparation passed. The first live report saw a stopped display.
Trading exited 1 after 18.60 seconds before the intended crash. Neither
recovery case completed. Entry and the three-trial entry series did not run.

## One authorized bounded candidate

The [revised observation check](PAPER_CALL_PUBLICATION_20261217.md) passed
one full local CALL case and one full local PUT case. Each resolved the
uncertain order, survived the second owner exit and reconciled flat.
The operator authorized one new server run with this harness. The
authorization excludes a second candidate, deployment and longer tests.
Keep the original runtime `0126433ae39f4e960718caf771af5f3d63afe969`,
image `sha256:ac2738fce3ec56a41743985993341162c3371480d4a59a764fff3f99bca48cec`
and `row-checkpoint-v1`. The reviewed harness is
`4555787eabd0a439fcf7e330afbea040f2e6c9dd`. Require fresh storage and
resource checks. Keep the original reader and failed receipts.

Paste this line once as root if this authorization has not already been
used. It fetches the working branch, verifies the pinned harness and uses
the retained runtime checkout from `7ujqcjsv`. It removes only the temporary
launcher worktree. The candidate retains its own worktrees and receipts.
The initial forecast requires 8 GiB available and 24,576 available inodes.
The harness also checks host capacity, image identity and idle state.

```bash
(set -euo pipefail; cd /opt/trade-bot-dashboard; h=4555787eabd0a439fcf7e330afbea040f2e6c9dd; d=/var/lib/trade-bot-paper-soak; r=$d/trade-bot-candidate-7ujqcjsv/runtime; exec 9<"$d"; flock -n 9 || { echo LAUNCH_BUSY; exit 1; }; git fetch -q --no-tags origin slice2/robinhood-read-shadow; git merge-base --is-ancestor "$h" FETCH_HEAD; w=$(mktemp -d); git worktree add -q --detach "$w" "$h"; trap 'git worktree remove "$w"' EXIT; p=$w/scripts/paper-candidate-check.py; if f=$(grep -Fl "$h" "$d"/trade-bot-candidate-*/candidate.json); then test -f "$f"; python3 -IB "$p" status --summary --evidence "${f%/*}"; else test "$?" = 1; test "$(git -C "$r" rev-parse HEAD)" = 0126433ae39f4e960718caf771af5f3d63afe969; python3 -IB "$p" start --checkout "$PWD" --runtime-checkout "$r" --image-id sha256:ac2738fce3ec56a41743985993341162c3371480d4a59a764fff3f99bca48cec --storage-profile row-checkpoint-v1; fi)
```

Return the JSON. Save the evidence directory and use only the returned
`check_command` for progress. STARTED confirms launch only. On a refusal,
LAUNCH_BUSY, LAUNCH_UNCONFIRMED, missing output or any failure, stop and
report what appeared. Do not retry. The service has a 9,000-second outer
limit with no automatic restart.

A local rehearsal capped at 35 seconds used Git and a substitute for
the host launch and status actions. A second paste after a simulated lost
response with a saved receipt read status only. The directory lock blocked
a concurrent paste. Wrong runtime, unreadable receipt and multiple matches
all failed closed. The temporary worktrees were removed, with the prior
receipt unchanged. As in the [earlier rehearsal](PAPER_RECEIPT_VALIDATION_20261217.md),
this guard cannot recover missing receipts or coordinate unrelated commands.

## Before progressing

Stop at the first failure. Require a verified current
dashboard within the original 30-second startup window, all financial
and timing checks, full history, at least 20% cgroup headroom with zero
limit/OOM events, both recoveries and both entry gates. Require fresh
[reverification](PAPER_RECEIPT_VALIDATION_20261217.md#operator-measurements)
of the same three receipts before reporting under load, the uninterrupted
21,480-second test and the remaining release gates.

Keep the $1,000 PAPER account, $1 daily and $5 total AI budgets, risk
limits, enrollment, scheduler pause, review hold and deployment unchanged.
No daily PAPER resumption, broker writes, LIVE activation or cleanup.
