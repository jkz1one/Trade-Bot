# Current PAPER operator procedure

## December 28 • check the staged DEGEN controller while paused

[The operator's repair receipt](PAPER_INTRADAY_HOST_20261228.json) confirms
DASHBOARD_READER_UPDATED on 9943b83. The new reader authenticated and served
STOPPED_RECORDS. The old container was retained, the workers were unchanged,
and the account and both backups matched. Preserve the original install
failure, migration, repair evidence and all three holds.

Run [the review helper](../scripts/paper-reader-review.py) with
`--qualify-daily` once in the operator's transient service. Use a clean
detached worktree at `/root/paper-follow-1228/daily-source`. The new
reporter script must be readable by the container's UID 10001. Keep the
enclosing private directory and all non-code files protected. Return only
the PAPER_DAILY line. A disconnect can leave the service running. Check
the existing service journal and `/root/paper-follow-1228/daily-review/`
before taking further action. Never remove a claim or repeat a switch.

PAUSED_DAILY_CHECKS_PASSED verifies the stopped reporter, retained catalog,
November timeout and staged helper on the pinned image. Any other result
requires inspection at the reported step. The installed helper remains
93b315c and still prepares SWING. Keep it paused. Never repeat INSTALL,
migrate again, reuse the expired provider pass or clear the holds by hand.
Bind the checked helper through a reviewed paused handoff before a separate
PAPER resume decision. Connected performance remains unverified.

Keep the rollback tree at `/var/lib/trade-bot-paper-soak.root-1223`.
The volume is authoritative for new writes. Never replace it with stale
data. The [prior procedure](https://github.com/jkz1one/Trade-Bot/blob/97848d202145e737041695368af616ba2e07cc15/docs/PAPER_NEXT_SESSION.md)
records rollback precautions only.

After the workers stop, plan a separate volume snapshot and restore check
before relying on new evidence for promotion. Keep the original until
explicit retirement approval. No reboot test or snapshot is established.

Preserve evidence, images, backups, accounts and the review hold. Daily PAPER stays paused.
LIVE stays disabled. Offline success alone cannot authorize installation.
