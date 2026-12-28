# Current PAPER operator procedure

## December 28 • reconcile the existing install request

[The operator's output](PAPER_INTRADAY_HOST_20261228.json) confirms a
verified five-file backup, the 13:23 Eastern reservation, three successful
DEGEN samples, authenticated model metadata and PAUSED_INSTALL_REQUESTED.
The operator already entered INSTALL. Keep the SSH watcher open until it
prints the next result. Never repeat authorization, dispatch or installation.

If disconnected or if the watcher returns INSTALL_RUNNING, use only the
retained [installer](../scripts/paper-r3-install.py) to read the saved result.

```bash
GIT_OPTIONAL_LOCKS=0 python3 -IB /root/paper-follow-1228/source/scripts/paper-r3-install.py status --follow-now
```

- Require RELEASE_INSTALLED_PAUSED with BACKUP_VERIFIED, ACCOUNT_MIGRATED,
  unchanged history and configuration, review hold true, scheduler resumed
  false and LIVE false. Preserve the previous and paired backups.
- If unresolved, inspect the existing request, release and migration records
  before taking action. Do not infer failure from the SSH timeout or the
  diagnostic expiring after submission. Do not restore old code over a
  possibly migrated account.
- Keep helper 93b315c, runtime 8c2890c and image 592e1c417cbb. No rebuild,
  retest or resume. Check installed state and actual strategy eligibility
  before a separate PAPER decision. The release check isolated DEGEN
  inputs for SPY and QQQ. The enrolled account also uses Swing history.

Keep the rollback tree at `/var/lib/trade-bot-paper-soak.root-1223`.
The volume is authoritative for new writes. Never replace it with stale
data. The [prior procedure](https://github.com/jkz1one/Trade-Bot/blob/97848d202145e737041695368af616ba2e07cc15/docs/PAPER_NEXT_SESSION.md)
records rollback precautions only.

After the workers stop, plan a separate volume snapshot and restore check
before relying on new evidence for promotion. Keep the original until
explicit retirement approval. No reboot test or snapshot is established.

Preserve evidence, images, backups, accounts and the review hold. Daily PAPER stays paused.
LIVE stays disabled. Offline success alone cannot authorize installation.
