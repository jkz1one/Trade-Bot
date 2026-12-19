# Current PAPER operator procedure

December 18, 2026, New York. The [host comparison](PAPER_READER_CONTENTION_HOST_20261218.json)
reproduced both shared timeouts. Both full-load split controls verified
in under 0.8 seconds. The earlier [reporting](PAPER_REPORTING_CUTOFF_HOST_20261218.json)
and [duration](PAPER_DURATION_R2_HOST_20261218.json) failures stand.
Preserve the candidate, stopped workers, all earlier evidence and review hold.

## Reserve one offline follow with the separate reader

Run this line once on the trade-bot server. Return the initial JSON,
including the status command. Keep the terminal output private except for
the receipt. [R3](PAPER_READER_FOLLOW_20261218.md) uses runtime `0126433`
and the original pinned image. It checks the previous receipts and the
current upgrade and storage windows before claiming a fresh directory.
The operator checkout stays on its existing revision.

```bash
(set +x; set -euo pipefail; cd /opt/trade-bot-dashboard; h=0a2a497ec33cde2e3935290e8ed47691cbe48edb; d=/var/lib/trade-bot-paper-soak; exec 9<"$d"; flock -n 9; git fetch -q --no-tags --no-auto-maintenance origin slice2/robinhood-read-shadow; git merge-base --is-ancestor "$h" FETCH_HEAD; w=$(mktemp -d); git worktree add -q --detach "$w" "$h"; trap 'git worktree remove "$w"' EXIT; python3 -IB "$w/scripts/paper-follow.py" start --offline-only --after-duration-failure --checkout "$PWD" --candidate-evidence "$d/trade-bot-candidate-txlcy3pb" --image-id sha256:ac2738fce3ec56a41743985993341162c3371480d4a59a764fff3f99bca48cec)
```

- `STARTED` means the controller was launched. `OFFLINE_SCHEDULED` means
  the timer was accepted. Use the returned `earliest_start_ny`. The worker
  checks the timer, shutdown state and available storage again.
- `ALREADY_QUEUED` returns the existing reservation. Use its `check_command`.
  For `LAUNCH_UNCONFIRMED`, inspect the same reservation. Keep any failure
  output and stop. Do not create another attempt or clear evidence.
- The 390-second reporting check needs both round trips, verified flat
  accounting, matching dashboard and report reads and a clean reader exit.
  Only a pass allows a fresh 21,480-second session with the same overlay.
  No elapsed time or trades carry over from R2. A failed stage stops the run.
- `OFFLINE_CHECKS_PASSED` with a fresh `verified_offline` result is the
  offline stopping point. Review the results before later release gates.

Keep daily PAPER paused, LIVE disabled, enrollment unchanged and the
$1,000 PAPER balance, $1 daily and $5 total AI budgets and risk limits
intact. No deployment, provider calls, broker writes or OS changes.
[Prior authentication findings](PAPER_CONFIGDRIVE_AUTH_HOST_20261218.json)
remain open before connected work. Keep provisioning secrets private.
