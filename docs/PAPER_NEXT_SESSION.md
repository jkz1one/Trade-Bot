# Current PAPER operator procedure

December 20, 2026, New York. [R3](PAPER_DURATION_R3_HOST_20261219.json)
finished the 21,480-second workload and all six planned round trips.
The controller failed at independent verification. Keep the original
worker, verifier container, logs, timing records and earlier attempts.

## Inspect the stopped R3 verifier once

Run this line on the trade-bot server and return only its JSON. The
[diagnostic](PAPER_DURATION_R3_20261220.md) checks retained container
state, extracts filtered errors and compares saved hashes. It has a
105-second outer limit. It uses a temporary detached checkout and leaves
the deployed version and worker evidence in place.

```bash
(set +x; set -euo pipefail; cd /opt/trade-bot-dashboard; h=9d5f4388d3cfd4f199bb3bc0a5c3db47d138bbe9; git fetch -q --no-tags --no-auto-maintenance origin slice2/robinhood-read-shadow; git merge-base --is-ancestor "$h" FETCH_HEAD; w=$(mktemp -d); git worktree add -q --detach "$w" "$h"; trap 'git worktree remove "$w"' EXIT; timeout 105s python3 -IB "$w/scripts/paper-verifier-check.py")
```

`INSPECTED` means the diagnostic completed. Qualification remains
incomplete even if all file hashes match. If the check stops early,
return the step and error class. Preserve evidence and wait for review.
Do not repeat the workload or run qualification again.

Keep daily PAPER paused, LIVE disabled, enrollment unchanged and the
$1,000 PAPER balance, $1 daily and $5 total AI budgets and risk limits
intact. No deployment, provider calls, broker writes or OS changes.
[Prior authentication findings](PAPER_CONFIGDRIVE_AUTH_HOST_20261218.json)
remain open before connected work. Keep provisioning secrets private.
