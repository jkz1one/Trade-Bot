# Current PAPER operator procedure

December 11, 2026, New York. The [maintenance probe passed](PAPER_MAINTENANCE_PASS_HOST_20261211.json).
The expected SIGTERM and nonzero exit belong to disposable probe `dp2p5kvm`.
Candidate `nkxb6ltu` started separately on the existing image. Its result is pending.
Leave the candidate running. The server also displayed a restart-required banner.

## Queue the remaining checks once

Run this on the Trade-Bot server. It accepts the existing active or completed
candidate. It stops on an interrupted, failed or mismatched candidate. The only
future diagnostic requested here is for Monday, December 14, 2026, at 10:05 a.m.
New York time if the offline gates finish before that session and calendar checks
prevent immediate observation. No service installation or daily resume occurs.

```bash
(
set -euo pipefail
cd /opt/trade-bot-dashboard
run=/var/lib/trade-bot-paper-soak/trade-bot-candidate-nkxb6ltu
helper=c26cb4a6b0814fceb8e57be9ec3e9e3c7c638a57
image=sha256:905a55cccd0b23936a87c62c35c611f2e450686f653da120839082e9e5f77334
git fetch origin slice2/robinhood-read-shadow
git merge-base --is-ancestor "$helper" FETCH_HEAD
test -z "$(git status --porcelain)" || { echo "Checkout has local changes."; exit 1; }
work=$(mktemp -d)
trap 'git worktree remove "$work"' EXIT
git worktree add --detach "$work" "$helper"
python3 -I "$work/scripts/paper-follow.py" start --checkout "$PWD" --candidate-evidence "$run" --image-id "$image" --provider-session 2026-12-14
)
```

Keep the printed `check_command`. You can disconnect after the start receipt.
A second invocation finds the same reservation. If launch is unconfirmed, inspect
the receipt before any other action. A server reboot loses transient services and
timers. The scoped maintenance rule leaves security updates enabled. If a restart
is required during this work, preserve the evidence and check the resulting state.

## Read progress after reconnecting

```bash
run=/var/lib/trade-bot-paper-soak/trade-bot-follow-nkxb6ltu
python3 -I "$run/source/scripts/paper-follow.py" status --evidence "$run"
```

| Result | Meaning |
| --- | --- |
| `RUNNING` | See `active_stage` and `current`. The previous comparable bounded run took about 69 minutes. Once it passes, allow 335 measured seconds for reporting and 21,480 for duration, plus startup and verification. |
| `PROVIDER_SCHEDULED` | The offline gate reached a closed or premature window. The `BLOCKED` receipt inside `offline_release` is retained. Check the same command after the designated session diagnostic. |
| `FAILED`, `INTERRUPTED`, `INCOMPLETE`, `BLOCKED`, unconfirmed or unavailable | Stop and preserve the exact status, phase, evidence paths and controller log. The original candidate retains its own status reader. If the command failed before creating a follow receipt, retain the original launch error. Never repeat a workload to fill in unknown evidence. |
| `PAPER_RELEASE_GATES_PASSED` | Review the independently verified bundle and current provider freshness before any paused installation. A historical diagnostic expires. |

The [handoff review](PAPER_FOLLOW_20261211.md) covers the guards and local results.
The existing owner, enrollment, $1,000 PAPER bankroll, $1 daily and $5 total AI
budgets, risk limits, daily timer and review hold stay in place. Installation,
connected PAPER operation and any live pilot remain separate. The last confirmed
deployment is `2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`. LIVE stays disabled.
