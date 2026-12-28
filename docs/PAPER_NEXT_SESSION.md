# Current PAPER operator procedure

## December 28 • install the checked daily helper while paused

[The host receipt](PAPER_INTRADAY_HOST_20261228.json) confirms
PAUSED_DAILY_CHECKS_PASSED on 247bdcf after the dashboard repair.
The account and backups matched. The installed helper is still 93b315c.
The earlier provider pass cannot authorize a new installation.

Use the [handoff](../scripts/paper-daily-handoff.py) from the pinned
administrative worktree at `/root/paper-follow-1228/handoff-source`.
Only `--install-paused` requests a single installation. Keep the checked
`daily-source` and its evidence. The helper reuses the production image
and six-hour run, audits a disposable copy, then requires three fresh
DEGEN samples for SPY and QQQ and an authenticated model metadata request.
OAuth may refresh. No model generation or orders.

Between 10:05 New York and 36½ minutes before the exchange close the
command waits for a one-time service. Otherwise it schedules one attempt
for 10:05 on the next eligible session. The timer is transient. A missed
wake or reboot never authorizes a catch-up install. A repeat paste after
reservation only reads status. Return the PAPER_HANDOFF line.

- SCHEDULED or RUNNING means wait for the existing attempt.
- DAILY_HELPER_INSTALLED_PAUSED requires the installed binding, unchanged
  account, both backups, stopped projection, worker identities, inactive
  timer and all holds to match. Review this receipt before a separate
  PAPER resume decision. Connected performance remains unverified.
- Any other result requires inspection. Keep the job at
  `/root/paper-follow-1228/daily-handoff`, including the previous
  installation, progress and gate reference if present. Never delete a
  claim, rerun the original INSTALL, migrate again or clear a hold by hand.

Keep the rollback tree at `/var/lib/trade-bot-paper-soak.root-1223`.
The volume is authoritative for new writes. Never replace it with stale
data. The [prior procedure](https://github.com/jkz1one/Trade-Bot/blob/97848d202145e737041695368af616ba2e07cc15/docs/PAPER_NEXT_SESSION.md)
records rollback precautions only.

After the workers stop, plan a separate volume snapshot and restore check
before relying on new evidence for promotion. Keep the original until
explicit retirement approval. No reboot test or snapshot is established.

Preserve evidence, images, backups, accounts and the review hold. Daily PAPER stays paused.
LIVE stays disabled. Offline success alone cannot authorize installation.
