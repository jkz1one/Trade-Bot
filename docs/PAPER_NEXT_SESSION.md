# Current PAPER operator procedure

December 18, 2026, New York. The [bounded checks](PAPER_PUBLICATION_PASSED_HOST_20261217.json)
passed. The [first follow](PAPER_REPORTING_CUTOFF_HOST_20261218.json) failed with
two entries and one exit. Duration never started. Preserve its original
directory, stopped worker, source and candidate. The [revised reporting check](PAPER_REPORTING_CUTOFF_20261218.md)
requires both round trips in a running publication before shutdown and
independent flat reconciliation after shutdown.

## Check the existing offline run

The [server receipt](PAPER_REPORTING_R2_START_HOST_20261218.json)
confirms that the controller accepted `txlcy3pb-r2` at 09:31 Eastern
on December 18 with no maintenance delay. Reporting and duration are
unverified. Closing the terminal is safe. Do not launch another copy.

The two workloads total 6 hours 4 minutes 30 seconds. Their earliest
nominal finish is 15:35:39 Eastern, before setup and verification.
Around 15:50 Eastern or later, read the existing reservation and return
the result. If it is still running, leave it alone. Preserve the evidence
and investigate the first failure if it stops early.

```bash
(cd /var/lib/trade-bot-paper-soak/trade-bot-follow-txlcy3pb-r2 && python3 -IB source/scripts/paper-follow.py status --evidence .)
```

The controller rechecks the original candidate without replay. It runs a
fixed 390-second reporting test. Only a verified pass can launch 21,480
uninterrupted seconds on the same runtime, image and reporting harness.
Require `OFFLINE_CHECKS_PASSED` and fresh `verified_offline` results for
both stages before separate release checks. No automatic retry.

Keep the scheduler paused, review hold, original enrollment, $1,000 PAPER
balance, $1 daily and $5 total AI budgets and risk controls. No deployment,
provider calls, broker writes, credentials or OS changes, daily resumption
or LIVE activity. [Prior authentication findings](PAPER_CONFIGDRIVE_AUTH_HOST_20261218.json)
remain open before connected work. Keep provisioning secrets private.
