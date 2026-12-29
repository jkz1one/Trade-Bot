# Current PAPER operator procedure

## December 29 • observe the first session after resume

[The operator receipt](PAPER_INTRADAY_HOST_20261228.json) confirms
PAPER_SCHEDULE_RESUMED with 47e15b5. The timer was active, the pause
cleared and the dashboard waiting. Keep 247bdcf and runtime 8c2890c.
Do not reinstall, issue another resume or manually launch a worker.

DEGEN PAPER on SPY and QQQ prepares at 09:00 ET. The earliest worker
start is 10:00 ET after six completed bars. HOLD is valid. LIVE stays off.
The existing model limits remain $1 daily and $5 total.

The 10:57 ET check confirmed automatic launch. The 11:00 ET report showed
no eligible contract across twelve decisions. Leave the schedule running.
The 10:55 SPY put was rejected solely for absolute delta above 0.70.
The six opening slots were warm-up. All twelve following slots completed.

After 16:10 ET on December 29 run [the check](../scripts/paper-contract-check.py)
with `--after-close` from the pinned Git revision under a 30-second timeout.
Return PAPER_CONTRACT. It reads the saved daily report and dashboard copy.
If the report is unavailable, check controller status before any change.
Preserve all claims and evidence. Do not manually launch another worker.

Review issues, decision reasons, coverage by symbol and side, actual
worker exit, model costs, fills and disk space. Check final balances,
positions and outstanding orders against the stopped accounting records
before accepting the session. Preserve unresolved failures including
the earlier CalledProcessError. A matching slot count alone does not
establish accounting or actual connected trading.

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
