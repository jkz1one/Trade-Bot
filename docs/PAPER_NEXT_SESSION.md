# Current PAPER operator procedure

## December 21, 2026 • check the existing reservation

The [host receipt](PAPER_PROVIDER_R3_SCHEDULED_HOST_20261221.json) confirms
a one-time timer for 10:05 a.m. New York time. The phone can disconnect.
The [offline checks](PAPER_OFFLINE_RELEASE_HOST_20261221.json) passed and
the [local access checks](PAPER_ACCESS_REVIEW_HOST_20261221.json) matched.
The timer receipt leaves dispatch, provider access and input quality open.

Around 10:10 a.m. New York time, run this read-only command in the usual
server terminal and return just the JSON. Keep credentials and raw logs private.

```bash
python3 -IB /var/lib/trade-bot-paper-soak/trade-bot-release-gate-86zxncqk/provider-20261221/source/scripts/paper-r3-provider.py status
```

- If the timer is still pending or the reader reports HANDOFF_RUNNING,
  CREATED or RUNNING, wait and use the same status command again.
- For a missing, unconfirmed, interrupted, blocked, incomplete or failed
  attempt, preserve the evidence for review. Never reauthorize or relaunch.
- A verified PAPER_RELEASE_GATES_PASSED supports a separate review for
  paused installation. Check freshness separately. The five-minute window
  starts at the last sample. Historical verification can outlast that window.

The [diagnostic](PAPER_PROVIDER_R3_20261221.md) checks SPY and QQQ inputs,
replay and model metadata. It generates no model responses and submits no
orders. Leave the installation, review hold and reservation intact.
Daily PAPER stays paused and LIVE stays disabled.
