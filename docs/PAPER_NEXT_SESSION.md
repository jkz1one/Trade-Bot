# Current PAPER operator procedure

December 17, 2026, New York. **Bounded checks passed. Review hold remains in force.**

Preserve [candidate txlcy3pb](PAPER_PUBLICATION_PASSED_HOST_20261217.json),
its image, worktrees, all receipts, financial evidence and earlier failures.
There is no observed follow launch yet. Do not start another candidate.

## One guarded offline run

The [server observation](PAPER_UPGRADE_WINDOW_HOST_20261217.json) shows
ConfigDrive, the patched Ubuntu 24.04 package, a pending restart and an
upgrade timer inside the proposed run. Keep the notice and Ubuntu settings.
Do not paste raw cloud metadata or any password.

Run the following once from the server terminal as root. The first check
asks cloud-init to render only a fixed marker. It checks key presence
without printing the value. If the key exists, the metadata is ambiguous
or the query fails, stop before fetching code and report only
`CONFIGDRIVE_REVIEW_REQUIRED`. An absent field today cannot rule out
past exposure.

```bash
(set +x; set -euo pipefail; v=$(cloud-init query --format '{{ "ABSENT" if ds.meta_data is mapping and ds.meta_data and "admin_pass" not in ds.meta_data else "REVIEW" }}' 2>/dev/null) && test "$v" = ABSENT || { echo CONFIGDRIVE_REVIEW_REQUIRED; exit 1; }; cd /opt/trade-bot-dashboard; h=7d618dd8ab12708731fa9aa8f99a189211e3f344; d=/var/lib/trade-bot-paper-soak; exec 9<"$d"; flock -n 9; git fetch -q --no-tags --no-auto-maintenance origin slice2/robinhood-read-shadow; git merge-base --is-ancestor "$h" FETCH_HEAD; w=$(mktemp -d); git worktree add -q --detach "$w" "$h"; trap 'git worktree remove "$w"' EXIT; python3 -IB "$w/scripts/paper-follow.py" start --offline-only --checkout "$PWD" --candidate-evidence "$d/trade-bot-candidate-txlcy3pb" --image-id sha256:ac2738fce3ec56a41743985993341162c3371480d4a59a764fff3f99bca48cec)
```

This fetches the working branch and verifies the pinned helper is on it.
The exit handler removes only the temporary detached checkout. The
[controller](PAPER_OFFLINE_FOLLOW_20261217.md#avoiding-an-upgrade-during-qualification)
keeps its own source and evidence. It reuses runtime `0126433` and the
same image. It reads current storage and maintenance state on the host.

- `OFFLINE_SCHEDULED` means one transient timer is queued. Use
  `earliest_start_ny` for the estimated local start. Closing SSH is fine.
- `STARTED` means the controller was launched immediately in a clear window.
- `ALREADY_QUEUED`, a lost reply, `LAUNCH_UNCONFIRMED` or a disconnect
  calls for inspecting the original reservation. Do not launch again.
- Report the result. Keep the printed `check_command`. If it was lost,
  the same read-only check is available below.

```bash
(cd /var/lib/trade-bot-paper-soak/trade-bot-follow-txlcy3pb && python3 -IB source/scripts/paper-follow.py status --evidence .)
```

The worker rechecks the upgrade trigger, next window, shutdown state
and the existing candidate. Reporting runs for 335 seconds. A verified
pass permits 21,480 uninterrupted seconds with the same reporting harness.
Allow additional time for setup and stopped checks. Require
`OFFLINE_CHECKS_PASSED` and fresh `verified_offline` measurements for both.
Stop on interruption, failed checks, missing evidence or storage shortfall.
Preserve the original reservation for diagnosis.

No reboot, package changes, evidence removal, installation, release checks,
provider calls, broker writes, daily PAPER resumption or LIVE activity.
Preserve the paused scheduler, review hold, enrollment, original $1,000
PAPER balance, $1 daily and $5 total AI budgets and all risk limits.
