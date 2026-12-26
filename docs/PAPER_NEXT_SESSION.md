# Current PAPER operator procedure

## Reserve one December 28 provider diagnostic

[The operator result](PAPER_OFFLINE_RELEASE_HOST_20261225.json) verifies
the stopped duration, production image and migration on a disposable
copy. Keep 8c2890c, image 592e1c417cbb and release helper 93b315c.
No more offline launches. Preserve the original account and enrollment.

Use the pinned [provider scheduler](../scripts/paper-r3-provider.py) from
a detached worktree with `authorize-once --follow` in the installed
checkout before Monday 10:04 New York. Verify PROVIDER_SCHEDULED for
December 28 at 10:05 EST. Only the operator's server can confirm this.
The timer is transient. Do not reboot or replace a missing timer.

- If SSH drops, use `status --follow` on the same admin revision. Retain
  any incomplete reservation or unconfirmed launch. Do not dispatch by hand.
- Prepare the backup and paused installation review separately after
  confirming the reservation. The December 21 installer targets an older
  release and must not be used. No automatic installation or resume.
- Check status near 10:05 on Monday. The five-minute diagnostic freshness
  limit starts at the last input check. Require fresh verified proof
  before any separate paused install. An expired result is historical.
- Stop on any rejection. Preserve all three original sample clocks where
  available, including rejected reads. Never adjust quotes or repeat a
  consumed reservation. No model generation or trading orders.
- Keep the rollback tree at `/var/lib/trade-bot-paper-soak.root-1223`.
  The volume is authoritative for new writes. Never replace it with stale
  data. The [prior procedure](https://github.com/jkz1one/Trade-Bot/blob/97848d202145e737041695368af616ba2e07cc15/docs/PAPER_NEXT_SESSION.md)
  records rollback precautions only.

After the workers stop, plan a separate volume snapshot and restore check
before relying on new evidence for promotion. Keep the original until
explicit retirement approval. No reboot test or snapshot is established.

Keep the December 22 provider attempt closed. Preserve evidence, images,
backups, accounts, timers and review hold. Daily PAPER stays paused.
LIVE stays disabled. Offline success alone cannot authorize installation.
