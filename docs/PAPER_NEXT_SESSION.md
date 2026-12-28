# Current PAPER operator procedure

## December 28 • one intraday check and optional paused install

The operator ran 68a6758 after the morning cutoff. It returned
`OUTSIDE_RESERVATION_WINDOW`. Leave that trigger closed. Retain the
[offline result](PAPER_OFFLINE_RELEASE_HOST_20261225.json), helper
93b315c, runtime 8c2890c and image 592e1c417cbb. Preserve the December 21
backup. Never rerun the offline workloads or the December 22 attempt.

Use the reviewed admin commit in a **new** private detached worktree at
`/root/paper-follow-1228/source`. From the installed checkout, use the
[installer](../scripts/paper-r3-install.py) with `authorize-once --follow-now`
in an interactive root SSH terminal. Start by 15:15 New York to allow
preparation. Reservation must finish before 15:24 and dispatch before
15:25 on December 28. No rollover. Leave the terminal open.

1. Require R3_INSTALL_PREPARED with a verified extra owner backup, then
   PROVIDER_SCHEDULED. This uses the same exclusive December 28 directory.
   No new attempt if any earlier reservation exists. The timer is transient.
   Do not reboot, replace the timer or dispatch by hand.
2. Wait for the terminal to show the verified result. Require
   PAPER_RELEASE_GATES_PASSED, three original DEGEN SPY/QQQ samples,
   metadata authentication and current eligibility. Only at the interactive
   prompt, type `INSTALL` to approve the paused update or press Enter to
   decline. Eligibility expires 300 seconds after the last input check.
   Existing Swing enrollment may require an additional read-only catalog
   lookup during installation. OAuth can refresh.
3. Require RELEASE_INSTALLED_PAUSED, verified paired backup, migrated
   account, unchanged history and configuration, review hold and no resume.
   A missing acknowledgment or partial migration requires review. Never
   restore old code across a possible migration.
4. If disconnected, use the retained installer with `status --follow-now`.
   Only the same acknowledged reservation can use `watch --follow-now`
   before a request exists. Never rerun authorization or reuse stale proof.
   Stop on rejection and retain all raw evidence. No quote adjustment,
   order submission or model generation.

Keep the rollback tree at `/var/lib/trade-bot-paper-soak.root-1223`.
The volume is authoritative for new writes. Never replace it with stale
data. The [prior procedure](https://github.com/jkz1one/Trade-Bot/blob/97848d202145e737041695368af616ba2e07cc15/docs/PAPER_NEXT_SESSION.md)
records rollback precautions only.

After the workers stop, plan a separate volume snapshot and restore check
before relying on new evidence for promotion. Keep the original until
explicit retirement approval. No reboot test or snapshot is established.

Preserve evidence, images, backups, accounts and the review hold. Daily PAPER stays paused.
LIVE stays disabled. Offline success alone cannot authorize installation.
