# Current PAPER operator procedure

December 17, 2026, New York. **Review hold. Check the existing candidate only.**

The [16:27:42 New York observation](PAPER_PUBLICATION_RUNNING_HOST_20261217.json)
confirmed RUNNING for `trade-bot-candidate-txlcy3pb`. Financial history and
CALL were verified flat. PUT was preparing at 371 of 2,500 inputs and
1,484 of 10,000 snapshots. These counters belong to PUT. The [launch](PAPER_PUBLICATION_LAUNCH_HOST_20261217.json)
used the one authorized start. Do not start another candidate, restart
a service or repeat the previous launch command.

## Read the existing candidate

For one combined result, check around 17:25 New York or later. Completion
time can vary. The command fetches the branch
and uses a temporary detached Git worktree at `e702795`, which includes
the [stronger verifier](PAPER_ENTRY_MARGINS_20261217.md). It removes only
its own temporary worktree on exit. Git metadata changes. The installed
files, active candidate, original helper and evidence stay in place.

```bash
(set -euo pipefail; cd /opt/trade-bot-dashboard; h=e702795e887399b10729e00cd12b578172de4273; git fetch -q --no-tags --no-auto-maintenance origin slice2/robinhood-read-shadow; git merge-base --is-ancestor "$h" FETCH_HEAD; w=$(mktemp -d); git worktree add -q --detach "$w" "$h"; trap 'git worktree remove "$w"' EXIT; python3 -IB "$w/scripts/paper-candidate-check.py" status --summary --evidence /var/lib/trade-bot-paper-soak/trade-bot-candidate-txlcy3pb; python3 -IB "$w/scripts/paper-storage.py" --forecast reporting)
```

Return all output even if the command exits nonzero. A failed, interrupted
or incomplete candidate stops the command after the first JSON. Otherwise
the second JSON previews [reporting space](PAPER_STORAGE_20261217.md#before-reporting-and-duration).
While the candidate is running, more evidence can still accumulate.
A space shortfall is separate from the candidate verdict. Keep any errors.
The controller has a 9,000-second outer limit and stops at the first failure.

Match the reported unit `trade-bot-candidate-txlcy3pb.service`, runtime
`0126433ae39f4e960718caf771af5f3d63afe969`, harness
`4555787eabd0a439fcf7e330afbea040f2e6c9dd`, selection `PINNED_IMAGE` and
`row-checkpoint-v1`. The operator command specified
`sha256:ac2738fce3ec56a41743985993341162c3371480d4a59a764fff3f99bca48cec`.
The first status confirmed this image ID. The candidate was created
at 15:49:15 New York. The disk sample at 15:49:16 belongs to the start of
history and recovery. Use each forecast's own timestamp, stage and scope.

## Before progressing

Require verified current reads within the original startup deadline for
both CALL and PUT, all history, accounting and latency checks, at least 20%
cgroup memory headroom with zero limit/OOM events, single entry and the
three-trial series. The [local results](PAPER_CALL_PUBLICATION_20261217.md#full-continuous-recovery)
do not qualify the host. A fresh BOUNDED_CHECKS_PASSED read must include
three matching `verified_stages` and [history measurements](PAPER_RECEIPT_VALIDATION_20261217.md#operator-measurements)
including startup times for both sides.

Require `entry_measurements` for one entry and all three repeat trials.
The command above rechecks the same stopped receipts on an apparent
pass. A pass from the launch helper alone remains provisional. Missing
or inconsistent evidence keeps the gate closed. Stop after the read
even if both results are positive. Reporting under load, uninterrupted
duration and the release gates remain separate.

Preserve the new evidence, the [previous failure](PAPER_SPLIT_RECOVERY_HOST_20261217.json),
[CALL child evidence](PAPER_CALL_PUBLICATION_HOST_20261217.json), all earlier
runs, logs, images and worktrees. Keep the $1,000 PAPER account, $1 daily
and $5 total AI budgets, risk limits, enrollment, scheduler pause, review
hold and deployment unchanged. No daily PAPER resumption, broker writes,
LIVE activation or removal of retained evidence.
