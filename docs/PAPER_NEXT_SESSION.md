# Current PAPER operator procedure

## December 31 • retained evidence review

The [read-only review](PAPER_REVIEW_HOST_20261231.json) is complete.
The controller blocked during the upgrade, 23 seconds before it finished.
No claim was made. The first SPY page had zero rows and no next page.
Keep both sets of evidence. Do not repeat the review or either launch.
The maintenance and strike changes have only been tested locally.
The next step is the December 31 close check below.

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
repeat the build. Preserve /root/paper-strike-20261231 and the journal.
No retry of the pre-start probe. No change to the daily timer.

January 1: the retained day is reconciled. The operator receipt confirms
72 COMPLETE, six warm-up SKIPPED, zero fills, no run issues, a flat
account with $1,000 cash/settled and zero reserved, zero provider calls.
No recovery repeat. The timer and approval remained intact.

The operator approved permanent reporter maintenance. Run the current
pinned `paper-report-install.py` from the fetched development commit
before January 4 08:50 ET. It must install exactly 6d5cca1, whose only
change from 247bdcf is the already-proven reporter file. It checks the
actual stopped CLI under the scheduler's 40-second bound, retained flat
account, unchanged runtime/image, existing approved evidence, unchanged
units and no active worker before committing the helper binding. Returns
PAPER_REPORT_INSTALL. REPORTER_INSTALLED confirms the patch, not a new
runtime or fresh provider qualification. No pause, resume, data deletion,
manual worker launch or timer restart. A BLOCKED result is not a successful
installation. Retain the receipt and return it before further changes.
Original image and provider approval remain historical and unchanged.

The staged 6af426b image still needs the full offline qualification and
fresh market-hours provider evidence before any runtime installation.
After permanent reporter maintenance, the old staged preflight's exact
247bdcf and ancestry checks need adjustment for the verified reporter-only
lineage. Do not invoke that preflight unchanged. Keep the existing evidence,
schedule and runtime until the next reviewed action.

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
