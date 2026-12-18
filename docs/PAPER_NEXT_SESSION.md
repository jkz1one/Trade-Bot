# Current PAPER operator procedure

December 18, 2026, New York. **Bounded checks passed. Ready for one guarded offline handoff.**

Preserve [candidate txlcy3pb](PAPER_PUBLICATION_PASSED_HOST_20261217.json),
its image, worktrees, receipts, original financial evidence and earlier failures.
The [previous invocation](PAPER_CONFIGDRIVE_HOST_20261217.json) stopped before
Git, reservation or scheduling. The [subsequent security observations](PAPER_CONFIGDRIVE_AUTH_HOST_20261218.json)
establish a nonempty private provisioning field, the installed fix, disabled
password and keyboard-interactive SSH settings, enabled public-key settings
and a locked root password. The field's historical exposure and reuse remain
unknown. See the [security decision](PAPER_OFFLINE_FOLLOW_20261217.md#offline-handoff-after-authentication-review).
No credential value is needed, and no security configuration changes are authorized.

## One guarded offline run

Run once from the server terminal as root.

```bash
(set +x; set -euo pipefail; cd /opt/trade-bot-dashboard; h=7d618dd8ab12708731fa9aa8f99a189211e3f344; d=/var/lib/trade-bot-paper-soak; exec 9<"$d"; flock -n 9; git fetch -q --no-tags --no-auto-maintenance origin slice2/robinhood-read-shadow; git merge-base --is-ancestor "$h" FETCH_HEAD; w=$(mktemp -d); git worktree add -q --detach "$w" "$h"; trap 'git worktree remove "$w"' EXIT; python3 -IB "$w/scripts/paper-follow.py" start --offline-only --checkout "$PWD" --candidate-evidence "$d/trade-bot-candidate-txlcy3pb" --image-id sha256:ac2738fce3ec56a41743985993341162c3371480d4a59a764fff3f99bca48cec)
```

The launch reuses the reviewed helper at `7d618dd`, runtime `0126433`
and the same immutable image. It freshly checks capacity, the upgrade
window and the candidate identity. The transient timer is used only if
needed. The existing controller rechecks maintenance and capacity before
each workload. After 335 seconds of successful reporting, it may advance
to 21,480 seconds of uninterrupted duration. The prior bounded run is
reverified without replay. The temporary checkout alone is removed by the exit handler.

- `STARTED` means the controller launched immediately.
- `OFFLINE_SCHEDULED` means one delayed activation is queued.
  Use its `earliest_start_ny` estimate.
- `ALREADY_QUEUED`, a lost reply or disconnect requires inspection of
  the existing reservation. Do not start another copy.
- A failed maintenance, capacity or identity check stops the launch.
  Report that result without changing host settings.

Keep the printed evidence path and status command. A read-only check of
the same reservation is available if the printed command was lost.

```bash
(cd /var/lib/trade-bot-paper-soak/trade-bot-follow-txlcy3pb && python3 -IB source/scripts/paper-follow.py status --evidence .)
```

Require `OFFLINE_CHECKS_PASSED` and fresh `verified_offline` summaries.
No reboot, package or credential changes, evidence removal, installation,
release checks, provider calls, broker writes, daily PAPER resumption or
LIVE activity. Preserve the paused scheduler, review hold, enrollment,
$1,000 PAPER balance, $1 daily and $5 total AI budgets and all risk limits.
Review credential reuse and historical exposure within the existing security
work before connected operation. Do not paste raw metadata or passwords.
