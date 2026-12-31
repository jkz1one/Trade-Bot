# Current PAPER operator procedure

## December 31 • overnight alternative before 08:00 ET

Only if the operator chooses qualification over the morning session, run
paper-clock-offline.py --pause-and-qualify once as a detached root service
from a clean pinned checkout. Inspect PAPER_OFFLINE in the service journal.
A maintenance wait may precede the pause. A pause invalidates approval.
Leave the timer installed. While paused, expect no morning preparation,
probe coverage or connected session. Keep all receipts, including partial
ones. If interrupted inspect the recorded child services before any action.
Require OFFLINE_RELEASE_CHECKS_PASSED with offline_verified true before
planning a separate provider check. Never treat this as installation or
permission to resume. The scheduled procedure below applies only when
the original schedule remains enabled.

## December 31 • scheduled PAPER session

[The operator receipt](PAPER_INTRADAY_HOST_20261228.json) confirms
PAPER_SCHEDULE_RESUMED with 47e15b5. The timer was active, the pause
cleared and the dashboard waiting. Keep 247bdcf and runtime 8c2890c.
Do not reinstall, issue another resume or manually launch a worker.

DEGEN PAPER on SPY and QQQ prepares at 09:00 ET. The earliest worker
start is 10:00 ET after six completed bars. HOLD is valid. LIVE stays off.
The existing model limits remain $1 daily and $5 total.

[December 29 closed](PAPER_CLOSE_HOST_20261229.json) with 72 of 72 scheduled
decisions completed and zero trades. The six opening slots were warm-up.
Keep the timer and original catalog unchanged. The rotating comparison is
offline only. Do not issue provider requests alongside the active feed.

[December 30](PAPER_CLOSE_HOST_20261230.json) ended flat with 55/72
decisions, eight skipped and nine absent. Do not count it as uninterrupted.
The first replay accounted for all 73 clock failures and b7e4c04
passed the image rehearsal. The ordered comparison cleared 2137 of 2137 attempts on 6af426b.
The [clock image](PAPER_CLOCK_BUILD_HOST_20261231.json) is staged. Do not
repeat the build. Keep the original worker and the separate observation below.
At 09:55 ET inspect paper-strike-1231.service journal lines beginning with
PAPER_STRIKE and check the daily dashboard. Never rerun the probe.

After 16:10 ET use paper-contract-check.py --after-close --session 2026-12-31
--verify-account against the saved report. Confirm the worker exited and
account is flat before planning maintenance. Keep the schedule unchanged
if evidence is incomplete. The new image still requires offline qualification
and fresh market-hours provider evidence before installation.

To pause the schedule, use the installed controller from the project checkout.
Run `python3 -IB /opt/trade-bot-dashboard/scripts/paper-daily.py pause`. A new pause invalidates approval.
Keep the timer available to reconcile an active worker. Pausing alone
does not establish a flat account. Verify the saved terminal report.

Keep the rollback tree at `/var/lib/trade-bot-paper-soak.root-1223`.
The volume is authoritative for new writes. Never replace it with stale
data. The [prior procedure](https://github.com/jkz1one/Trade-Bot/blob/97848d202145e737041695368af616ba2e07cc15/docs/PAPER_NEXT_SESSION.md)
records rollback precautions only.

After the workers stop, plan a separate volume snapshot and restore check
before relying on new evidence for promotion. Keep the original until
explicit retirement approval. No reboot test or snapshot is established.

## December 31 • conditional read-only coverage

Use the rehearsed b7e4c04 revision for --observe-1231 once. The confirmed separate
[transient calendar timer](https://www.freedesktop.org/software/systemd/man/latest/systemd-run.html)
can dispatch at 14:50:22 UTC (09:50:22 ET) away from the minute tick.
A reboot can lose the transient timer. Retain the service journal. It requires READY before launch and may
refresh read OAuth. It briefly holds the controller and host locks.
No changes to the daily timer. Preserve /root/paper-strike-20261231 including any
partial results. On failure or missed window leave the scheduled worker
alone. No retry, deployment, activation or risk changes. Review counts,
same-strike overlap, both sides and missing deltas. No trade inference.
