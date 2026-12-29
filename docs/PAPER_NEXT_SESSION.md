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
Run [the contract check](../scripts/paper-contract-check.py) from a detached
worktree with python3 -IB. It reads only the December 28 handoff binding
and published database. Return PAPER_CONTRACT. If unavailable, retain
the reason and wait for the stopped audit. Do not query the active owner.

The following status command was used for the initial worker observation.
The top-level resume receipt reflects the handoff. Its connected health
field does not measure the running session.

```bash
(set -eo pipefail; export GIT_OPTIONAL_LOCKS=0; python3 -IB /root/paper-follow-1228/resume-source/scripts/paper-daily-resume.py; python3 -IB /opt/trade-bot-dashboard/scripts/paper-daily.py status | python3 -IB -c 'import sys,json; s=json.load(sys.stdin).get("operation",{}); d=s.get("days",{}).get("2026-12-29",{}); print("DEC29",json.dumps({k:v for a in (s,d) for k,v in a.items() if k in "status reasons attention updated_at run_id launch_attempted failures last_error done run_execution".split()}))')
```

If blocked, retain both lines and inspect the reported reason and saved
worker evidence. Preserve all claims, including the daily-resume directory.
After 16:00 ET verify the terminal report, closing positions, fills, model
costs, missed decisions, failures and remaining owner disk space.

To pause, use the installed controller from the project checkout.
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
