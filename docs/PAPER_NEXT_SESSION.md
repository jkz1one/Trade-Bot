# Current PAPER operator procedure

The [server receipt](PAPER_READER_R3_SCHEDULED_HOST_20261218.json) confirms
**OFFLINE_SCHEDULED** for `trade-bot-follow-txlcy3pb-r3`. The server
accepted the timer on December 18. It can activate no earlier than
02:15:42 New York time on Saturday, December 19, 2026. Activation and
both test results remain unconfirmed. Leave the timer and workers alone.

## Check the existing R3 reservation

Check around 08:45 New York time and return the JSON. The earliest
possible finish is 08:20:12 before setup and verification. This command
only reads the status of the reserved run.

```bash
(cd /var/lib/trade-bot-paper-soak/trade-bot-follow-txlcy3pb-r3 && python3 -IB source/scripts/paper-follow.py status --evidence .)
```

- `OFFLINE_SCHEDULED` means the timer is waiting. `RUNNING` means the
  controller is active. Check `active_stage` and `current` for progress.
- [R3](PAPER_READER_FOLLOW_20261218.md) rechecks maintenance, the original
  candidate and both earlier attempts. The 390-second reporting test must
  verify two round trips, flat accounting, paired reads and reader shutdown
  before the full 21,480-second duration test can start.
- `OFFLINE_CHECKS_PASSED` requires a fresh `verified_offline` result.
  Stop for review before later release gates. For any failure, interruption
  or incomplete evidence, preserve the output and all workers. Do not
  repeat the launch or delete earlier evidence.

Keep daily PAPER paused, LIVE disabled, enrollment unchanged and the
$1,000 PAPER balance, $1 daily and $5 total AI budgets and risk limits
intact. No deployment, provider calls, broker writes or OS changes.
[Prior authentication findings](PAPER_CONFIGDRIVE_AUTH_HOST_20261218.json)
remain open before connected work. Keep provisioning secrets private.
