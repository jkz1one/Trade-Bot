# Current PAPER operator procedure

December 16, 2026, New York. The [second attempt](PAPER_RECOVERY_MEMORY_HOST_20261216.json)
ended flat in the financial check and failed before recovery. The checker
could not load its host helper. Lifetime memory headroom was 11.21% against
the required 20%. Both earlier runs remain failed. Preserve their evidence
including the runtime worktree. Prior launch commands are withdrawn.

Use [repaired harness](PAPER_RECOVERY_MEMORY_20261216.md)
`d5c1181d883c587dc31bce1f5a5d2da8241282a8` with the original runtime
`0126433ae39f4e960718caf771af5f3d63afe969` and image
`sha256:ac2738fce3ec56a41743985993341162c3371480d4a59a764fff3f99bca48cec`.
The [local financial check](PAPER_RECOVERY_MEMORY_LOCAL_20261216.json) passed.
Only the server can establish target capacity and recovery on this image.

Run this line **once** in the existing root server terminal. It checks the
pinned commits and starts a detached, offline candidate in new evidence
directories. It leaves the installed checkout at its existing revision.

```bash
(set -euo pipefail; cd /opt/trade-bot-dashboard; h=d5c1181d883c587dc31bce1f5a5d2da8241282a8; r=/var/lib/trade-bot-paper-soak/trade-bot-candidate-fslrvcy6/runtime; git fetch origin slice2/robinhood-read-shadow; git merge-base --is-ancestor "$h" FETCH_HEAD; test "$(git -C "$r" rev-parse HEAD)" = 0126433ae39f4e960718caf771af5f3d63afe969; w=$(mktemp -d); trap 'git worktree remove "$w"' EXIT; git worktree add --detach "$w" "$h"; python3 -I "$w/scripts/paper-candidate-check.py" start --checkout "$PWD" --runtime-checkout "$r" --image-id sha256:ac2738fce3ec56a41743985993341162c3371480d4a59a764fff3f99bca48cec --storage-profile row-checkpoint-v1)
```

Return the short launch JSON with `evidence_directory` and `check_command`.
Use that returned command to observe the same run. It now requests
`--summary`. Full evidence remains available by omitting that option.
If launch is unconfirmed or fails, preserve the output and inspect before any
further launch. The controller continues after disconnect and stops on failure.

Require the full history and all six round trips, the original entry, dashboard
and publication margins, at least 20% cgroup headroom and zero max/OOM events,
both CALL/PUT recoveries, single entry and the three-trial entry series.
Only `BOUNDED_CHECKS_PASSED` with three reverified receipts for the same
image permits progression to reporting, uninterrupted 21,480-second duration
and remaining release gates. Acceptance stays open.

Preserve the original account, $1,000 PAPER bankroll, $1 daily/$5 total AI
budgets, risk limits, enrollment, timer, review hold and deployment.
No daily PAPER resumption or LIVE operation is authorized.
