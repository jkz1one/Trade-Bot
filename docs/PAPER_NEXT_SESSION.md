# Current PAPER operator procedure

December 18, 2026, New York. The [bounded checks](PAPER_PUBLICATION_PASSED_HOST_20261217.json)
and [revised reporting check](PAPER_DURATION_R2_HOST_20261218.json) passed.
Reporting recorded two entries and two exits. The R2 duration worker stopped
after 4 hours 37 minutes 26 seconds with HTTP 503 and
`STORED_EVIDENCE_UNAVAILABLE`. Duration and release remain unqualified.
Preserve both attempts, the candidate and stopped workers. Do not relaunch.

## Inspect the stopped run once

Run this line on the trade-bot server and return the JSON, including any
failure. The [diagnostic](PAPER_DURATION_R2_20261218.md) checks the stopped
worker and its last report. A temporary reader uses the original local image
with networking disabled. It receives a read-only copy of three display
files. The reader process has a 45-second limit. The command removes the
temporary worktree and display copy on exit.

```bash
(set +x; set -euo pipefail; cd /opt/trade-bot-dashboard; h=27bc7252e5ca399802e3c2c447943d0bc6880e14; git fetch -q --no-tags --no-auto-maintenance origin slice2/robinhood-read-shadow; git merge-base --is-ancestor "$h" FETCH_HEAD; w=$(mktemp -d); git worktree add -q --detach "$w" "$h"; trap 'git worktree remove "$w"' EXIT; python3 -IB "$w/scripts/paper-dashboard-check.py")
```

The display may have been replaced during shutdown. A successful read
cannot qualify the failed duration run. Keep the original session length,
risk settings and reader deadlines. Resolve the cause before another
endurance attempt or separate release checks.

Keep the scheduler paused, review hold, original enrollment, $1,000 PAPER
balance, $1 daily and $5 total AI budgets and risk controls. No deployment,
provider calls, broker writes, credentials or OS changes, daily resumption
or LIVE activity. [Prior authentication findings](PAPER_CONFIGDRIVE_AUTH_HOST_20261218.json)
remain open before connected work. Keep provisioning secrets private.
