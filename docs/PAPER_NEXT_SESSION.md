# Current PAPER operator procedure

## Inspect the retained December 22 option rejection

The 10:05 a.m. check ran. Its [last stage](PAPER_MAPPING_HOST_20261222.json)
confirms a sample 3 option mapping failure. The operator's digest check
returned `get_option_quotes` and `ValueError`. Keep the attempt closed.

Use the [offline replay](PAPER_MAPPING_20261222.md) once from root SSH.
The privately supplied command includes the selected cache ID as the
optional final argument to the same helper. Use that copy if available.
Only the temporary checkout is removed. Share only the JSON.

```bash
(set +x; set -euo pipefail; umask 077; ulimit -c 0; cd /opt/trade-bot-dashboard; h=c53eaa8e9c8738287db92fe67fb6e304a467265e; git fetch -q --no-tags --no-auto-maintenance origin slice2/robinhood-read-shadow; git merge-base --is-ancestor "$h" FETCH_HEAD; w=$(mktemp -d); git worktree add -q --detach "$w" "$h"; trap 'git worktree remove "$w"' EXIT; GIT_OPTIONAL_LOCKS=0 python3 -IB "$w/scripts/paper-mapping-replay.py")
```

Stop on an unknown code, mismatch or interruption. Do not retry the
provider reservation. This check grants no release approval.

Keep the original account, five-file backup, images, evidence, review hold
and previous installation watcher untouched. No cleanup without explicit
approval. The longer run still requires a fresh passing 8 GiB forecast.
Daily PAPER stays paused. LIVE stays disabled.
