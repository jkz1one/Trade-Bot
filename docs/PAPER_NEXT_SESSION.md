# Current PAPER operator procedure

December 17, 2026, New York. **Review hold. Read-only status only.**

The [16:27:42 New York observation](PAPER_PUBLICATION_RUNNING_HOST_20261217.json)
confirmed RUNNING for `trade-bot-candidate-txlcy3pb`. Financial history and
CALL were verified flat. PUT was preparing at 371 of 2,500 inputs and
1,484 of 10,000 snapshots. These counters belong to PUT. The [launch](PAPER_PUBLICATION_LAUNCH_HOST_20261217.json)
used the one authorized start. Do not start another candidate, restart
a service or repeat the previous launch command.

## Read the existing candidate

Use the retained checker from its own evidence directory. This is the
launch receipt's status command with relative paths.

```bash
(cd /var/lib/trade-bot-paper-soak/trade-bot-candidate-txlcy3pb && python3 -IB source/scripts/paper-candidate-check.py status --summary --evidence .)
```

Return the JSON even if the checker exits nonzero. Keep the original error
if the read fails. Do not infer a pass or a safe retry from missing output.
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

**Treat a pass from the retained checker as provisional.** Return its JSON
and stop. Before advancing, recheck the same stopped receipts externally
with [verifier `b05c57f`](PAPER_ENTRY_MARGINS_20261217.md) or a reviewed
successor. Require `entry_measurements` for one entry and all three
repeat trials in addition to the history checks. This needs no new run
or change to the retained source. Missing or inconsistent evidence keeps
the gate closed. Reporting under load, uninterrupted duration and the
release gates remain separate.

Preserve the new evidence, the [previous failure](PAPER_SPLIT_RECOVERY_HOST_20261217.json),
[CALL child evidence](PAPER_CALL_PUBLICATION_HOST_20261217.json), all earlier
runs, logs, images and worktrees. Keep the $1,000 PAPER account, $1 daily
and $5 total AI budgets, risk limits, enrollment, scheduler pause, review
hold and deployment unchanged. No daily PAPER resumption, broker writes,
LIVE activation or cleanup.
