# Current PAPER operator procedure

## Verify the same image and rehearse migration on a copy

[The December 24 follow](PAPER_FOLLOW_HOST_20261224.json) ended with
OFFLINE_CHECKS_PASSED and both verified proofs on 8c2890c. Preserve
uqox5ypm and its workers. Do not repeat the switch or any passed workload.

Use the pinned [release controller](../scripts/paper-release-gate.py)
from a clean detached worktree with `offline-follow --checkout /opt/trade-bot-dashboard`.
The existing offline worker checks stopped evidence, the production image,
and a disposable migration with authentication disabled. No provider call,
installation, original migration, enrollment change or trading. Allow up
to 30 minutes for the controller plus proof verification.

- Require OFFLINE_RELEASE_CHECKS_PASSED and offline_verified true.
- If SSH drops, use the same revision and action. An existing
  offline-release.json reservation selects status only.
  Never remove or replace the reservation. Preserve failures for review.
- On a block inspect its reason. Never substitute the historical offline-r3
  action or the connected start action.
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
