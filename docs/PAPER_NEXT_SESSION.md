# Current PAPER operator procedure

December 17, 2026, New York. **Review hold. Status only.**

The [operator's launch reply](PAPER_SPLIT_LAUNCH_HOST_20261217.json) for
`trade-bot-candidate-7ujqcjsv` says STARTED. Execution and all stage outcomes
are unconfirmed. Do not run the launch command again, including after a
disconnect. Do not edit either retained checkout or restart the service.

## Read the existing candidate

For one useful progress sample, allow about 20 minutes from launch if it
just started. This covers the configured budget for the first financial
workload. Recovery and entry checks may still be in progress. The outer
controller limit is 9,000 seconds. The launcher did not report the start time.

```bash
(cd /var/lib/trade-bot-paper-soak/trade-bot-candidate-7ujqcjsv && python3 -IB source/scripts/paper-candidate-check.py status --summary --evidence .)
```

Send the returned JSON, including failures. This calls the retained checker
in isolated mode without writing Python bytecode. If the command fails,
preserve the error. An unreadable result or missing controller does not
authorize a retry. The pinned reader can [miss a final update](PAPER_CANDIDATE_STATUS_20261217.md)
if the controller exits during the query. Report any conflicting output
without restarting. A RUNNING result or a nested PREPARED marker cannot
establish a pass.

Confirm runtime `0126433ae39f4e960718caf771af5f3d63afe969`, harness
`65cebcf94994b8b8231fe786b845ee761fb00dee`, storage `row-checkpoint-v1`
and the requested image
`sha256:ac2738fce3ec56a41743985993341162c3371480d4a59a764fff3f99bca48cec`.
The first status must confirm the image ID. Preserve the storage forecast,
seed and migration peaks, financial result and CALL/PUT evidence as available.
The preceding [failed preparation](PAPER_PREPARATION_HOST_20261217.json)
measured 15.68% headroom. Retain `trade-bot-candidate-7g8es9kl`,
`trade-bot-recovery-check-_6xuy8vn`, this candidate and all earlier evidence.
No pruning, deletion, cleanup or retirement of retained worktrees is authorized.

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
