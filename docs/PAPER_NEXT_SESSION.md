# Current PAPER operator procedure

## December 21 • one input diagnostic on the verified image

The [saved plan](PAPER_SCHEMA_REPLAY_HOST_20261221.json) passed. Keep
`/root/paper-schema-1221`, the R3 backup and all previous evidence.
The long qualification is short of space. Do not rebuild, start the old
watcher, prune Docker or lower the reserve.

### One optional authorization in the usual root SSH terminal

Run the command **only if you authorize one provider check**. Choose
December 21 or 22 between 10:05 a.m. and 3:45 p.m. New York time, with the
end time excluded. There is one attempt total across those dates. There
is no automatic reservation for tomorrow. Outside the window a fresh
request stops before authorization and returns a storage summary.

This reads Robinhood's market catalog, requests up to three SPY/QQQ
input samples and may refresh the stored OAuth token. It checks the
original observations offline and can request model metadata once.
No model generation, orders, migration, installation or daily PAPER
resume. The separate disk check reports estimates and deletes nothing.

```bash
(set +x; set -euo pipefail; umask 077; ulimit -c 0; cd /opt/trade-bot-dashboard; h=13957ee1699f7b869a108c19e617ea87ef539a80; git fetch -q --no-tags --no-auto-maintenance origin slice2/robinhood-read-shadow; git merge-base --is-ancestor "$h" FETCH_HEAD; w=$(mktemp -d); git worktree add -q --detach "$w" "$h"; trap 'git worktree remove "$w"' EXIT; python3 -IB "$w/scripts/paper-schema-provider.py" authorize-once)
```

Keep the terminal open. The provider service has a 13-minute limit and
the terminal can take a little longer to finish reporting. Return just
the JSON. Protect any private credentials, files and service logs.
If disconnected, change the final argument from `authorize-once` to
`status` to check the existing request without authorizing a new one.
For storage figures alone, the final argument `storage` never starts a job.

### Stop at the result

- `PROVIDER_INPUTS_OBSERVED` requires verified original samples and model
  metadata. It grants no installation or trading authority.
- `BLOCKED`, `NOT_TESTED`, `INTERRUPTED`, `INCOMPLETE` or
  `HANDOFF_UNCONFIRMED` requires review. Keep the attempt directory.
- `candidate_storage` includes the new deficit and cache estimates. No
  estimate counts as available space. The next history/recovery run requires
  a fresh passing forecast.

[Diagnostic design and tests](PAPER_SCHEMA_PROVIDER_20261221.md)
