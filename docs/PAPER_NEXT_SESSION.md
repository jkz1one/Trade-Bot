# Current PAPER operator procedure

December 15, 2026, New York. Candidate `ewgdqr88` reports
`BOUNDED_CHECKS_PASSED`: history/recovery, entry and repeated entry all passed.
[Retained operator output](PAPER_CANDIDATE_HOST_20261215.json) also records the early
six-round-trip financial-history pass, full decision coverage and cold verification.
This closes bounded candidate qualification for the image below. Full duration,
production-image, migration and authentic-provider results are still pending.

Runtime: `d2bbcb729c19161062c1b6d0bc1da817c7bd2399`.
Image: `sha256:6ef9af42bba7a3399ca642cf9cf4a3481c01a6e8b59a4be2f7199c68e9b02ab6`.
Follow helper: `1a89c1ba99676a50da743157a9511c66d9a46c3a`.
Candidate source: `/var/lib/trade-bot-paper-soak/trade-bot-candidate-ewgdqr88/source`.

The [helper correction](PAPER_BUILD_FOLLOW_20261215.md) supports the completed BUILD
candidate's existing `source` layout. Application, dependencies and all six soak
files match the qualified image. This action re-verifies its completed receipts,
reuses the image and launches only the remaining checks. It does not rebuild or
repeat the completed candidate. Keep its source and evidence in place.

Run this once on the server. The provider date is explicitly December 15; if this
procedure is read on a later day, obtain a current session handoff first.

```bash
(
set -euo pipefail
cd /opt/trade-bot-dashboard
helper=1a89c1ba99676a50da743157a9511c66d9a46c3a
run=/var/lib/trade-bot-paper-soak/trade-bot-candidate-ewgdqr88
image=sha256:6ef9af42bba7a3399ca642cf9cf4a3481c01a6e8b59a4be2f7199c68e9b02ab6
git fetch origin slice2/robinhood-read-shadow
git merge-base --is-ancestor "$helper" FETCH_HEAD
test -z "$(git status --porcelain)" || { echo "Checkout has local changes."; exit 1; }
work=$(mktemp -d)
trap 'git worktree remove "$work"' EXIT
git worktree add --detach "$work" "$helper"
python3 -I "$work/scripts/paper-follow.py" start --checkout "$PWD" --candidate-evidence "$run" --image-id "$image" --provider-session 2026-12-15
)
```

The helper retains its own source and starts one server-owned service; SSH may
disconnect after the launch returns. Repeating this exact action returns the
existing reservation, not a second run. `LAUNCH_UNCONFIRMED` is an observation
problem, not permission to relaunch. Preserve its output and inspect the same path.

Check after about ten minutes, then after the duration window:

```bash
run=/var/lib/trade-bot-paper-soak/trade-bot-follow-ewgdqr88
python3 -I "$run/source/scripts/paper-follow.py" status --evidence "$run"
```

Expected sequence: candidate receipt verification, approximately six minutes of
reporting/activity work, then 5 hours 58 minutes of continuous duration plus setup
and terminal verification. The short proof requires two same-owner round trips;
duration requires six scheduled round trips and the full stopped accounting audit.
The production-image and copied-account migration gates follow only on success.
All gates stay bound to this image; no pass transfers from older failed attempts.

If offline gates pass before the provider window, a calendar-only deferral can
show `PROVIDER_SCHEDULED` for **10:05 a.m. Eastern on December 15**. The provider
gate checks the actual session and authentic DEGEN SPY/QQQ inputs. A scheduled
timer is not a pass; it is transient and may be lost at reboot. A failure or
interruption stops advancement. Return the same status output rather than starting
a replacement run or changing timeouts. The old failed follow remains evidence.

Final release status is `PAPER_RELEASE_GATES_PASSED`. The original account,
enrollment, $1,000 PAPER bankroll, $1 daily/$5 total AI budgets, risk limits, daily
timer and review hold remain. The last confirmed deployment is
`2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`. This procedure does not install, resume
daily PAPER or enable LIVE. A release-gate pass authorizes no automatic connected
operation. The pre-existing stored Scope observer deadline remains open; this
qualification is DEGEN only.
