# Current PAPER operator procedure

December 18, 2026, New York. The original bounded checks and R2 reporting
passed. The [R2 duration failure](PAPER_DURATION_R2_HOST_20261218.json)
stands. The [stopped check](PAPER_DURATION_R2_READER_HOST_20261218.json)
found 545 successful dashboard and report pairs, five completed round
trips and no open positions on the later display. Local tests reproduced
the 503 under sustained shared Python work. The original exception is
unknown. Keep the original worker and evidence.

## Compare the readers on the retained display once

Run the following line on the trade-bot server and return its JSON. The
[comparison](PAPER_READER_CONTENTION_20261218.md) is a bounded diagnostic
on a read-only copy in the original local image. It pins the terminal
publication and checks two idle controls and eight requests with competing
synthetic work. The helper has a 45-second internal limit. There is no
session, model call or trading worker start. It can intentionally reproduce
a 503 during the test. A failed control stops the comparison.

```bash
(set +x; set -euo pipefail; cd /opt/trade-bot-dashboard; h=c753b9d2e8c5f2174e9e7727f0e0f1c59e7ded70; git fetch -q --no-tags --no-auto-maintenance origin slice2/robinhood-read-shadow; git merge-base --is-ancestor "$h" FETCH_HEAD; w=$(mktemp -d); git worktree add -q --detach "$w" "$h"; trap 'git worktree remove "$w"' EXIT; python3 -IB "$w/scripts/paper-dashboard-check.py" --compare)
```

`SHARED_ONLY_DEADLINE_REPRODUCED` supports the process change. It cannot
prove the exact historical cause or qualify a session. Review the output
before any new run. For `STOPPED` or `INCONCLUSIVE`, investigate the
results before changing the test or resource allowance. A new harness
requires a new reporting proof and an uninterrupted 21,480-second test
with matching inputs.

Keep the scheduler paused, review hold, original enrollment, $1,000 PAPER
balance, $1 daily and $5 total AI budgets and risk controls. No deployment,
provider calls, broker writes, credential or OS changes, daily resumption
or LIVE activity. [Prior authentication findings](PAPER_CONFIGDRIVE_AUTH_HOST_20261218.json)
remain open before connected work. Keep provisioning secrets private.
