# Current PAPER operator procedure

## Inspect the December 24 offline run

[The switch receipt](PAPER_SWITCH_HOST_20261224.json) confirms the volume
switch, retained original and immediate offline launch at 01:51 New York.
Do not repeat staging, switch, cleanup, candidate checks or launch.

At or after 08:25 New York on December 24, check the existing run once.
This is an observation time, not a guaranteed finish. The retained status
reader verifies completed proofs and can report an interrupted worker.

```bash
(set -eu; p=/var/lib/trade-bot-paper-soak; mountpoint -q "$p" && test "$p" -ef /mnt/trade_bot_storage/paper-soak-1223 || { echo MOUNT_MISMATCH; exit 1; }; d="$p/trade-bot-follow-uqox5ypm"; GIT_OPTIONAL_LOCKS=0 python3 -IB "$d/source/scripts/paper-follow.py" status --evidence "$d")
```

- Require OFFLINE_CHECKS_PASSED and verified_offline before proceeding
  to same-image release and copied migration checks.
- If running, leave it alone. On any other result, preserve the journal,
  worker evidence and original. Diagnose the indicated stage before repair.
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
