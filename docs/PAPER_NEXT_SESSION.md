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

The January 1 operator results confirm the December 31 container exited 0,
the unfinished daily record still has a CURRENT_SESSION_REPORT, and the
controller retries with CalledProcessError. The standalone stopped report
returned REPORT_SOURCE_COPY_CAPACITY. The collector is 594,173,952 bytes,
above the 512 MiB private-copy limit. Do not delete evidence or repeat the
same report. Run the fetched, pinned `paper-close-reconcile.py` once before
January 4 09:00 ET. It excludes the scheduler via its existing lock, checks the
installed bindings, reads the exact stopped session with bounded native read
transactions and verifies the signed flat stopped account. It then uses the
installed controller's stopped reconciliation to save the report and day
state. No provider requests, launch, resume, checkout or installation.
Keep the timer and existing approval unchanged. Return the PAPER_RECOVERY
line. RECONCILED is required before planning maintenance; a blocked receipt
is not a close. The permanent reporter change is not yet installed and
requires qualification as part of the next helper release.

Only after reviewing that close, a clean detached helper can run
`scripts/paper-clock-offline.py --check-only`. It verifies the staged
image, stopped account, storage, next preparation and maintenance window.
PREFLIGHT_ONLY reports the full required window and any planned delay.
It cannot wait for maintenance, pause, reserve, start a worker or qualify the image.
Retain any BLOCKED reason and stop. Do not run --pause-and-qualify as
part of this review. Preserve the existing approval and installed checkout.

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
