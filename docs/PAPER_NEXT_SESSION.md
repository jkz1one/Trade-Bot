# Current PAPER operator procedure

## December 28 • recover the stopped account's dashboard only

The [inspection](PAPER_INTRADAY_HOST_20261228.json) verified the migrated
account and both backups. The original reader was still running. The new
reader refused the old container path at dashboard_projection.py line 122.
Do not repeat INSTALL, migrate, restore an account or request provider data.

Use the reviewed detached revision of [paper-reader-review.py](../scripts/paper-reader-review.py)
with `--repair-reader` once as root in the transient service. Return only
the PAPER_READER summary. The helper holds the release, controller, session,
dashboard and account locks. It verifies the approval, installed files,
enrollment, stopped owner and both backups. It checks the signed publication
against the migration receipt before stopping the original dashboard.
A new container must pass authentication, accounting and operations reads.
Retain the predecessor. On switch failure the helper attempts to restore
that same container and retains any failed replacement.

On disconnect inspect the service journal and
`/root/paper-follow-1228/reader-repair/`. Never delete or replay a claim.
A claim without a result requires inspection. Stop on any unexpected result.

DASHBOARD_READER_UPDATED records display recovery only. Keep the original
MIGRATION_REVIEW_REQUIRED receipt, activation lockout, pause and timeout
review. Keep installed helper 93b315c, runtime 8c2890c and image 592e1c417cbb.
Before a separate PAPER decision, reconcile the display receipt, qualify
the corrected session reporter on the installed helper path and verify
DEGEN-only selection on SPY and QQQ. The input check covered only DEGEN.
Enrollment also includes Swing history.

Keep the rollback tree at `/var/lib/trade-bot-paper-soak.root-1223`.
The volume is authoritative for new writes. Never replace it with stale
data. The [prior procedure](https://github.com/jkz1one/Trade-Bot/blob/97848d202145e737041695368af616ba2e07cc15/docs/PAPER_NEXT_SESSION.md)
records rollback precautions only.

After the workers stop, plan a separate volume snapshot and restore check
before relying on new evidence for promotion. Keep the original until
explicit retirement approval. No reboot test or snapshot is established.

Preserve evidence, images, backups, accounts and the review hold. Daily PAPER stays paused.
LIVE stays disabled. Offline success alone cannot authorize installation.
