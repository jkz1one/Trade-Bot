# Current PAPER operator procedure

## Reserve the December 22 input check

The [December 21 request](PAPER_SCHEMA_WINDOW_HOST_20261221.json) arrived
after 3:45 p.m. Eastern and stopped before any provider access. It left
the attempt available. The repaired image passed its [offline replay](PAPER_SCHEMA_REPLAY_HOST_20261221.json).
Keep the image, the R3 backup, all evidence and the review hold.

### One optional action from the usual root SSH terminal

Run this on December 21 after 3:45 p.m. or before **10:04:30 a.m. Eastern
on Tuesday, December 22** to authorize one 10:05 a.m. diagnostic. Allow
time for the Git fetch and prechecks. Wait for the JSON before disconnecting.

This allows a Robinhood market catalog read, up to three SPY/QQQ input
samples, possible staged OAuth refresh, offline replay and at most one
model metadata request. It also reports a Docker cache estimate. There
is no cleanup, model generation, order, installation, migration or daily
PAPER resume. LIVE remains off.

```bash
(set +x; set -euo pipefail; umask 077; ulimit -c 0; cd /opt/trade-bot-dashboard; h=42c80b35a0bd6bceaf4bb3937211cd9dd5f0f654; git fetch -q --no-tags --no-auto-maintenance origin slice2/robinhood-read-shadow; git merge-base --is-ancestor "$h" FETCH_HEAD; w=$(mktemp -d); git worktree add -q --detach "$w" "$h"; trap 'git worktree remove "$w"' EXIT; python3 -IB "$w/scripts/paper-schema-provider.py" schedule-once)
```

Look for `PROVIDER_SCHEDULED` with `2026-12-22T10:05:00-05:00`.
Save the printed `check_command`. SSH can disconnect once scheduled.
A reboot can remove the transient timer. Do not remove the diagnostic
directory or create another reservation.

### Read the result

After about 10:20 a.m. Eastern, use the printed check command. It also
works earlier to inspect the existing request.

```bash
python3 -IB /root/paper-schema-1221/diagnostic/source/scripts/paper-schema-provider.py status
```

If scheduling was never requested and it is already December 22 between
10:05 a.m. and 3:45 p.m. Eastern, ending strictly before 3:45 p.m.,
the same first command with `authorize-once` in place of `schedule-once`
can launch the same single check immediately. Keep SSH open during a
manual check. Both paths share one attempt. Use `status` as the last
argument of the first command for a read-only check after an uncertain
connection. Share only the returned JSON.

- `HANDOFF_RUNNING`, `CREATED` and `RUNNING` are intermediate results.
- `PROVIDER_INPUTS_OBSERVED` verifies the input samples and model metadata
  only. Fresh qualification and the full passing storage forecast remain
  necessary for the subsequent stages.
- A blocked, missing, unconfirmed, incomplete or interrupted result needs
  review. Keep earlier evidence. Do not use the old installation watcher.
- Cache estimates grant no space. Leave Docker and the reserve unchanged.

[Reservation and storage decision](PAPER_SCHEMA_TIMER_20261222.md)
