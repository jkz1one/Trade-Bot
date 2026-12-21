# Current PAPER operator procedure

December 21, 2026, New York. The [server result](PAPER_OFFLINE_RELEASE_HOST_20261221.json)
confirms the stopped duration, production image and migration rehearsal
on a disposable copy all passed. Keep the original account, the paused
scheduler or review hold, enrollment, limits, image and all receipts.
No additional soak or migration is needed for this step.

## Review access before using provider credentials

Run this line once in your regular root SSH session on the Trade-Bot server.
Return only the resulting JSON. The [review](PAPER_ACCESS_REVIEW_20261221.md)
checks the installed package, current password lock, SSH configuration
for this connection and private file permissions. It never tries to log
in or read any staged credential contents.

```bash
(set +x; set -euo pipefail; ulimit -c 0; cd /opt/trade-bot-dashboard; h=c8454750962637a53df9ab7b88d011bc9c86042a; git fetch -q --no-tags --no-auto-maintenance origin slice2/robinhood-read-shadow; git merge-base --is-ancestor "$h" FETCH_HEAD; w=$(mktemp -d); git worktree add -q --detach "$w" "$h"; trap 'git worktree remove "$w"' EXIT; timeout 30s python3 -IB "$w/scripts/paper-access-review.py")
```

Stop for review after the result. LOCAL_CHECKS_MATCHED covers only the
current observations. REVIEW_REQUIRED or missing output leaves at least
one item open. Leave access settings unchanged.

For the earlier [cloud-init notice](PAPER_CONFIGDRIVE_AUTH_HOST_20261218.json),
indicate whether the initial setup password was unused, unique and retired,
possibly reused, or unknown. Flag any known unexpected access. Do not
share credentials, addresses, raw logs or configuration.

No provider calls, model requests, deployment, account writes, scheduler
changes or LIVE activity. The next distinct step after review is a bounded
market-data and model metadata check on the previously qualified helper.
