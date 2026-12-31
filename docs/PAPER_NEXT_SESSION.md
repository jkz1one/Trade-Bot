# Current PAPER operator procedure

## December 30 • review the second scheduled close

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
Use paper-clock-build.py once before 08:00 ET on December 31. It requires
WAITING_NEXT_SESSION and the verified evidence mount. Retain PAPER_BUILD
from the paper-clock-build-1231 service journal. Inspect retained evidence
before retrying a failed or interrupted build. IMAGE_BUILT_TESTED only
stages the image. No install, rollout or schedule change is implied.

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
