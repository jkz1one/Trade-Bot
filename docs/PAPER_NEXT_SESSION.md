# Current PAPER operator procedure

December 20, 2026, New York. The [R3 worker](PAPER_DURATION_R3_HOST_20261219.json)
finished all 72 decisions and six round trips. The [first accounting
read](PAPER_STOPPED_ACCOUNTING_HOST_20261220.json) was interrupted
during model-cost validation. The diagnostic control verified all 12
fills and no positions. R3 duration remains unverified.

## Verify the stopped duration once

Run this line on the trade-bot server. Return the JSON only. Leave the
terminal open while it runs. It uses the saved image and a temporary
worktree. No trading workload starts.

```bash
(set +x; set -euo pipefail; cd /opt/trade-bot-dashboard; h=8e8c73d582484a9695e18b30924e35ed7b0958d6; git fetch -q --no-tags --no-auto-maintenance origin slice2/robinhood-read-shadow; git merge-base --is-ancestor "$h" FETCH_HEAD; w=$(mktemp -d); git worktree add -q --detach "$w" "$h"; trap 'git worktree remove "$w"' EXIT; python3 -IB "$w/scripts/paper-stopped-accounting.py")
```

The [revised verifier](PAPER_COST_AUDIT_20261220.md) reconstructs the
66 charges from original evidence. One account read must consume the
same costs, verify flat within two seconds and pass the original
activity and timing checks. There is a 60-second limit on the new
verifier container, with additional time for host checks. Only a full
success can publish the duration qualification and update its host
receipt. The failed follow and all previous attempts stay intact.

`DURATION_VERIFIED` applies only to this synthetic workload. A
historical result is a saved observation. Stop for review on any error
or incomplete result. Preserve the worker, containers, logs and seals.
Do not repeat the workload or start another verifier.

Keep daily PAPER paused, LIVE disabled, enrollment unchanged and the
$1,000 PAPER balance, $1 daily and $5 total AI budgets and risk limits
intact. No deployment, provider calls, broker writes or OS changes.
[Prior authentication findings](PAPER_CONFIGDRIVE_AUTH_HOST_20261218.json)
remain open before connected work. Keep provisioning secrets private.
