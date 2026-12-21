# Current PAPER operator procedure

December 20, 2026, New York. [R3](PAPER_DURATION_R3_HOST_20261219.json)
completed the workload. Its [independent verifier](PAPER_DURATION_R3_VERIFIER_HOST_20261220.json)
failed the flat-accounting check. The saved hashes matched. The original
log cannot distinguish an unavailable read from an accounting mismatch.

## Check the stopped R3 account once

Run this line on the trade-bot server. Return the JSON only. Leave the
terminal open until it finishes. The [check](PAPER_STOPPED_ACCOUNTING_20261220.md)
uses a temporary worktree and the existing offline image. It starts no
trading workload. Each container start has a 60-second limit. File checks
and Docker inspection take additional time.

```bash
(set +x; set -euo pipefail; cd /opt/trade-bot-dashboard; h=bea81d7a879d8c0627bbb8c6a4d44bc11784e819; git fetch -q --no-tags --no-auto-maintenance origin slice2/robinhood-read-shadow; git merge-base --is-ancestor "$h" FETCH_HEAD; w=$(mktemp -d); git worktree add -q --detach "$w" "$h"; trap 'git worktree remove "$w"' EXIT; python3 -IB "$w/scripts/paper-stopped-accounting.py")
```

The first process reads the original records. It must verify zero open
positions, 12 fills and all six planned round trips with matching activity.
If the read times out, a warm comparison can help diagnose the delay.
That comparison cannot qualify anything. Only a successful first check
allows the standard verifier to run once. It can save a separate proof
and update the duration host receipt. The original failed follow remains
unchanged. Keep all logs, containers, worker data and prior evidence.

`DURATION_VERIFIED` covers this offline duration only. A stopped step
or an unverified result requires review. A historical result is a saved
observation. Do not repeat the workload or start another verification.

Keep daily PAPER paused, LIVE disabled, enrollment unchanged and the
$1,000 PAPER balance, $1 daily and $5 total AI budgets and risk limits
intact. No deployment, provider calls, broker writes or OS changes.
[Prior authentication findings](PAPER_CONFIGDRIVE_AUTH_HOST_20261218.json)
remain open before connected work. Keep provisioning secrets private.
