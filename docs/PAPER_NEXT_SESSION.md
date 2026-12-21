# Current PAPER operator procedure

December 20, 2026, New York. The [R3 worker](PAPER_DURATION_R3_HOST_20261219.json)
completed all 72 decisions, six round trips and flat accounting.
The separate [stopped verifier](PAPER_COST_AUDIT_HOST_20261220.json)
passed and reconciled all 66 charges. Keep the failed controller and
every prior receipt. No additional duration run is needed.

## Check the pinned image and rehearse migration offline

Run this line on the trade-bot server. Paste the JSON only. The command
waits for a saved result. If the connection drops, use the same line to
check the existing reservation. It never repeats a claimed job.

```bash
(set +x; set -euo pipefail; cd /opt/trade-bot-dashboard; h=7b86a34ac768474b925749cba64a863a582959e1; git fetch -q --no-tags --no-auto-maintenance origin slice2/robinhood-read-shadow; git merge-base --is-ancestor "$h" FETCH_HEAD; w=$(mktemp -d); git worktree add -q --detach "$w" "$h"; trap 'git worktree remove "$w"' EXIT; python3 -IB "$w/scripts/paper-release-gate.py" offline-r3 --checkout "$PWD")
```

The [offline checks](PAPER_OFFLINE_RELEASE_20261220.md) reuse the
qualified image. The migration worker mounts the original PAPER account
read-only and migrates a disposable copy. A separate verifier audits the
copy. The controller has a 30-minute limit. Success requires
`OFFLINE_RELEASE_CHECKS_PASSED` and `offline_verified` set to true.
Stop for review on any other result. Preserve evidence and logs.

Leave daily PAPER paused, LIVE disabled, enrollment unchanged and the
$1,000 PAPER balance, $1 daily and $5 total AI budgets and risk limits
intact. No deployment, provider calls, broker writes or OS changes.
[Authentication findings](PAPER_CONFIGDRIVE_AUTH_HOST_20261218.json)
remain open before connected work. Keep provisioning secrets private.
