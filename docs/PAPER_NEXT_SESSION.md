# Current PAPER operator procedure

## December 21, 2026 • build once and replay the saved plan

The [R3 check](PAPER_SCHEMA_HOST_20261221.json) stopped before the first
market read. No installation window opened. The backup at
`/root/paper-r3-1221` remains in place. Preserve it and the previous gate.
The [repair](PAPER_SCHEMA_20261221.md) needs a new image.

### Run once in the usual root SSH terminal

Keep the connection open. This creates a separate private checkout and
build directory, checks space, then builds the pinned image. Docker may
download build dependencies. The replay has networking disabled and no
host mounts. No new broker or model request, account migration, installation,
timer change, order or daily resume is part of this step.

```bash
(set +x; set -euo pipefail; umask 077; ulimit -c 0; cd /opt/trade-bot-dashboard; h=8c2890c9cf369b08de0655115f5cb25b10ba1ffd; d=/root/paper-schema-1221; git fetch -q --no-tags --no-auto-maintenance origin slice2/robinhood-read-shadow; git merge-base --is-ancestor "$h" FETCH_HEAD; mkdir -m 700 "$d"; git worktree add -q --detach "$d/source" "$h"; test "$(git -C "$d/source" rev-parse HEAD)" = "$h"; python3 -IB "$d/source/scripts/paper-schema-check.py" prepare)
```

The build can take up to 20 minutes. Its log stays private. Return only
the resulting JSON. If the terminal disconnects or reports an existing
directory, leave everything in place and report what happened. Do not
repeat the build or the old provider reservation.

### Interpret the result

- `OFFLINE_SCHEMA_PLAN_VERIFIED` means the new image accepted the saved
  three-call plan against the original discovered schema. Keep the image,
  worktree and receipt. No market call was executed.
- Check `candidate_forecast.status` separately. A shortfall pauses the
  later candidate run. Preserve all evidence and backups.
- `BLOCKED` identifies the step that stopped. Leave the files where they are.

Stop here. The next connected diagnostic needs separate authorization.
Daily PAPER remains paused and LIVE stays disabled.
