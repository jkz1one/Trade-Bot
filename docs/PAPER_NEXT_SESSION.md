# Current PAPER operator procedure

## December 21, 2026 • one SPY and QQQ diagnostic

The [offline receipt](PAPER_OFFLINE_RELEASE_HOST_20261221.json) passed.
The [local access check](PAPER_ACCESS_REVIEW_HOST_20261221.json) matched
the SSH address policy, password lock, package and private paths. The
operator reports sole access and recalls SSH keys. Historical password
reuse and login method remain unconfirmed. If the setup password may
still be in use elsewhere or there is any suspected unexpected access,
hold here for separate review. Never share passwords, keys or raw logs.

**Running the line grants permission for this one check only.** It
uses the staged Robinhood market reader, which may refresh its OAuth
file. It checks the session catalog and up to three DEGEN input samples,
replays all three if available and requests enrolled-model metadata once
if replay passes. No generated responses, orders, installation, account
migration or daily resume. Leave LIVE disabled.

Use the usual root SSH terminal. Before 10:05 a.m. New York time the
line reserves a one-time timer for 10:05 a.m. Later it requests a start
about 30 seconds ahead. Submit before 3:24 p.m. on December 21. The
[administrative helper](PAPER_PROVIDER_R3_20261221.md) retains its own
copy and invokes the already verified 7b86a34 release helper. Keep
the existing checkout, image, hold and all evidence.

```bash
(set +x; set -euo pipefail; ulimit -c 0; cd /opt/trade-bot-dashboard; h=ce1a0bc83553285c8598bc6892bd20443c6676f4; git fetch -q --no-tags --no-auto-maintenance origin slice2/robinhood-read-shadow; git merge-base --is-ancestor "$h" FETCH_HEAD; w=$(mktemp -d); git worktree add -q --detach "$w" "$h"; trap 'git worktree remove "$w"' EXIT; python3 -IB "$w/scripts/paper-r3-provider.py" authorize-once)
```

Return the JSON. PROVIDER_SCHEDULED acknowledges the timer only. The
phone can disconnect. Once reserved, the same command reads status.
To check without authorizing anything after scheduling, use the retained
status reader.

```bash
python3 -IB /var/lib/trade-bot-paper-soak/trade-bot-release-gate-86zxncqk/provider-20261221/source/scripts/paper-r3-provider.py status
```

HANDOFF_RUNNING, CREATED or RUNNING means the attempt is still active.
An unconfirmed, blocked, failed, interrupted or incomplete result needs
review. Do not delete the reservation or launch another controller.
A verified PAPER_RELEASE_GATES_PASSED can support a separate paused
installation review. Check the reported freshness separately. The
five-minute limit starts at the last sample. No automatic installation,
trading or claim of sustained connected health follows.
