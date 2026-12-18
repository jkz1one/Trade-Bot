# Current PAPER operator procedure

December 18, 2026, New York. The [bounded checks](PAPER_PUBLICATION_PASSED_HOST_20261217.json)
passed. The [first follow](PAPER_REPORTING_CUTOFF_HOST_20261218.json) failed with
two entries and one exit. Duration never started. Preserve its original
directory, stopped worker, source and candidate. The [revised reporting check](PAPER_REPORTING_CUTOFF_20261218.md)
requires both round trips in a running publication before shutdown and
independent flat reconciliation after shutdown.

## One offline run on the existing image

Run once in the server terminal as root. The command fetches the reviewed
helper into a temporary worktree, verifies the saved failure and reserves
one separate offline run. Only the temporary worktree is removed on exit.

```bash
(set +x; set -euo pipefail; cd /opt/trade-bot-dashboard; h=91a6e575e78a5e3db0f2e835273619e537d9ebd7; d=/var/lib/trade-bot-paper-soak; exec 9<"$d"; flock -n 9; git fetch -q --no-tags --no-auto-maintenance origin slice2/robinhood-read-shadow; git merge-base --is-ancestor "$h" FETCH_HEAD; w=$(mktemp -d); git worktree add -q --detach "$w" "$h"; trap 'git worktree remove "$w"' EXIT; python3 -IB "$w/scripts/paper-follow.py" start --offline-only --after-reporting-failure --checkout "$PWD" --candidate-evidence "$d/trade-bot-candidate-txlcy3pb" --image-id sha256:ac2738fce3ec56a41743985993341162c3371480d4a59a764fff3f99bca48cec)
```

- `STARTED` means the controller launched. Allow about 6 hours 5 minutes
  after activation plus setup and verification.
- `OFFLINE_SCHEDULED` means the controller is waiting for a maintenance window.
  Use the printed earliest start time. Closing the terminal is safe.
- `ALREADY_QUEUED`, `LAUNCH_UNCONFIRMED` or a lost reply calls for inspecting
  the existing reservation. Never delete the claim or launch another copy.
- On a failed preflight or test, return the error or status and keep all evidence.

Use the printed status command or the following equivalent after activation
and the expected elapsed time.

```bash
(cd /var/lib/trade-bot-paper-soak/trade-bot-follow-txlcy3pb-r2 && python3 -IB source/scripts/paper-follow.py status --evidence .)
```

The controller rechecks the original candidate without replay. It runs a
fixed 390-second reporting test. Only a verified pass can launch 21,480
uninterrupted seconds on the same runtime, image and reporting harness.
Require `OFFLINE_CHECKS_PASSED` and fresh `verified_offline` results for
both stages before separate release checks. No automatic retry.

Keep the scheduler paused, review hold, original enrollment, $1,000 PAPER
balance, $1 daily and $5 total AI budgets and risk controls. No deployment,
provider calls, broker writes, credentials or OS changes, daily resumption
or LIVE activity. [Prior authentication findings](PAPER_CONFIGDRIVE_AUTH_HOST_20261218.json)
remain open before connected work. Keep provisioning secrets private.
