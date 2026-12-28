# Current PAPER operator procedure

## December 28 • resume the installed daily PAPER schedule

[The operator's last result](PAPER_INTRADAY_HOST_20261228.json) confirms
DAILY_HELPER_INSTALLED_PAUSED on 247bdcf with runtime 8c2890c. Preserve the
installation, reader repair, gate mkqeu4ql and all previous evidence.
The timer was inactive and the activation hold remained in place.

Running the pinned [resume helper](../scripts/paper-daily-resume.py) with
`--resume-paper` authorizes recurring DEGEN PAPER on SPY and QQQ. Use a
clean detached worktree at `/root/paper-follow-1228/resume-source`.
Keep the installed checkout at 247bdcf. The account has $1,000 initial
virtual capital and a two-play ceiling. Model calls can incur real costs
under the existing $1 daily and $5 total limits. OAuth may refresh.
The schedule sends no real orders. LIVE stays disabled.

A request during the December 28 session queues one check for 16:02 New
York. A request after the close with at least ten minutes left before
preparation runs immediately. Later requests use the next full session.
For December 29, preparation starts at 09:00 and the first possible worker
launch is 10:00 after six completed five-minute bars. Entry still requires
current inputs, a qualifying setup and all risk checks. HOLD is valid.

Return the PAPER_RESUME line. After reservation the same command only
checks status. A disconnect does not require a new request.

- SCHEDULED or RUNNING means the request is pending. A transient wake can
  be lost on reboot. Check the retained result before any further action.
- PAPER_SCHEDULE_RESUMED requires a confirmed waiting controller and
  dashboard. Review the actual session after 10:00 New York and inspect
  shutdown accounting after the close. Record missed decisions, worker
  failures, model costs, fills and remaining space on the original disk.
- For a hold, interruption, missing acknowledgement or failed check,
  preserve `/root/paper-follow-1228/daily-resume` and inspect the reported
  step. Never delete a claim, force a launch or clear a marker by hand.

To pause or cancel a queued resume, use the installed controller from the project checkout.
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
