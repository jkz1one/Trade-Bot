# Current PAPER operator procedure

December 18, 2026, New York. **Bounded checks passed. Offline follow started.**

The [launch response](PAPER_OFFLINE_FOLLOW_START_HOST_20261218.json)
confirms STARTED at about 01:48 Eastern for the existing
`trade-bot-follow-txlcy3pb` reservation. The planned upgrade is
December 19 at about 01:46 Eastern, approximately 23h58m beyond the
sample. No delay was selected. This is a dispatch receipt, not a
reporting or duration pass. Do not launch again.

Preserve the earlier [bounded pass](PAPER_PUBLICATION_PASSED_HOST_20261217.json),
all linked data, image, Git worktrees and earlier failures. The [security
observations](PAPER_CONFIGDRIVE_AUTH_HOST_20261218.json) remain applicable.
Historical exposure and credential reuse are unresolved.

## Existing offline run status

Around 08:00–08:15 Eastern or later, read the existing controller once.
The two measured workloads total 21,815 seconds (6h03m35s), which puts
their earliest nominal finish around 07:52 Eastern before setup,
prerequisite verification and independent stopped checks.

```bash
(cd /var/lib/trade-bot-paper-soak/trade-bot-follow-txlcy3pb && python3 -IB source/scripts/paper-follow.py status --evidence .)
```

Return the result. Closing the terminal does not interrupt the controller.
If it is still running, preserve the reservation and wait for its own
outcome. If it fails, stops or loses evidence, investigate that specific
failure. Never launch a second copy. Require `OFFLINE_CHECKS_PASSED` with
fresh `verified_offline` measurements for both reporting and duration.
Only then prepare the separate release checks.

The controller uses helper `7d618dd`, runtime `0126433` and the same
immutable image. No reboot, package changes, credential changes, evidence
removal, deployment, release checks, provider calls, broker writes,
daily PAPER resumption or LIVE activity. Preserve the paused scheduler,
review hold, enrollment, original $1,000 PAPER balance, $1 daily and
$5 total AI budgets and all risk controls.
