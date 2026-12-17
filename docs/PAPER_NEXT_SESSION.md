# Current PAPER operator procedure

December 17, 2026, New York. The server returned `STARTED` for
`trade-bot-candidate-7g8es9kl`. Its terminal result is still unknown.
Use the returned status command on the existing server. Do not launch a
second candidate or remove any retained evidence.

```bash
python3 /var/lib/trade-bot-paper-soak/trade-bot-candidate-7g8es9kl/source/scripts/paper-candidate-check.py status --summary --evidence /var/lib/trade-bot-paper-soak/trade-bot-candidate-7g8es9kl
```

Return the short JSON. If it shows `CREATED` or `RUNNING`, the detached
controller is still in progress. For any failure, interruption, incomplete
verification or unavailable status, preserve the output and inspect the
existing run before taking further action.

The [repaired harness](PAPER_RECOVERY_MEMORY_20261216.md)
`d5c1181d883c587dc31bce1f5a5d2da8241282a8` uses the original runtime
`0126433ae39f4e960718caf771af5f3d63afe969` and image
`sha256:ac2738fce3ec56a41743985993341162c3371480d4a59a764fff3f99bca48cec`
with `row-checkpoint-v1`. Both earlier attempts remain failed. The
[earlier host sample](PAPER_RECOVERY_MEMORY_HOST_20261216.json) had 11.21%
memory headroom and stopped before recovery. The subsequent
[local check](PAPER_RECOVERY_MEMORY_LOCAL_20261216.json) cannot establish
target capacity.

Require the full history and all six round trips, the original entry, dashboard
and publication margins, at least 20% cgroup headroom and zero max/OOM events,
both CALL/PUT recoveries, single entry and the three-trial entry series.
Only `BOUNDED_CHECKS_PASSED` with three reverified receipts for the same
image permits progression to reporting, uninterrupted 21,480-second duration
and remaining release gates. Acceptance stays open.

Preserve the original account, $1,000 PAPER bankroll, $1 daily/$5 total AI
budgets, risk limits, enrollment, timer, review hold and deployment.
No daily PAPER resumption or LIVE operation is authorized.
