# Current PAPER operator procedure

The [December 13 server receipt](PAPER_FOLLOW_HOST_20261213.json) confirms that
candidate `nkxb6ltu` passed recovery, entry and repeated entry on runtime `e88cb06`.
Helper `c26cb4a` verified those results and started the reporting check. At the
first observation the worker had yet to publish progress. The missing file
message preceded the successful launch and status read.

**Use only the status command below.** The controller advances automatically.
Leave the worker, retained files and image in place. You can disconnect SSH.
A reboot would interrupt active services and clear the transient provider timer.

## Read progress after reconnecting

```bash
run=/var/lib/trade-bot-paper-soak/trade-bot-follow-nkxb6ltu
python3 -I "$run/source/scripts/paper-follow.py" status --evidence "$run"
```

| Result | Meaning |
| --- | --- |
| `RUNNING` | See `active_stage` and `current`. Reporting needs 335 measured seconds and duration needs 21,480. Allow additional time for startup and verification. While the controller is running, a stopped child may briefly show `INCOMPLETE` as independent verification begins. Let the controller handle that step. |
| `PROVIDER_SCHEDULED` | The offline gate reached a closed or premature window. The `BLOCKED` receipt inside `offline_release` is retained. The one-time check targets Monday, December 14 at 10:05 a.m. Eastern. The requested session date alone does not confirm scheduling. |
| `FAILED`, `INTERRUPTED`, `INCOMPLETE`, `BLOCKED`, unconfirmed or unavailable | Stop and preserve the exact status, phase, evidence paths and controller log. Do not relaunch, retry qualification manually or reset the account. |
| `PAPER_RELEASE_GATES_PASSED` | Review the independently verified bundle and current provider freshness before any paused installation. Check `current.paused_installation_current` separately. Provider observations expire for this purpose after five minutes or at session close. |

The controller started at 10:10 p.m. Eastern on Sunday, December 13. A check
around 10:20 p.m. should show the transition to duration if reporting passed.
The two measured windows alone run until at least 4:14 a.m. Monday. Verification,
image checks and migration on a copy take additional time. Look for
`PROVIDER_SCHEDULED` before the morning session. The same command follows
the new release result after the provider handoff.

The [handoff review](PAPER_FOLLOW_20261211.md) covers the guards and local results.
The existing owner, enrollment, $1,000 PAPER bankroll, $1 daily and $5 total AI
budgets, risk limits, daily timer and review hold stay in place. Installation,
connected PAPER operation and any live pilot remain separate. The last confirmed
deployment is `2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`. LIVE stays disabled.
