# Published monitoring for daily PAPER and the soak harness

December 7 New York, 2026. Base `d1452cf8bdd8b9f365e2f9e3690574b0ac99c19b`.
This completes the remaining reporting-consumer repair under
[DELIVERY_PLAN.md](DELIVERY_PLAN.md). Application files and runtime dependency
pins are unchanged from `fd360222adbe05d5ac6fbfc3aebccf1a749efdae`.

## Observed failure and decision

The [supplied host traceback](PAPER_PREFLIGHT_HOST_20261207.json) identifies
`REPORT_SOURCE_COPY_DEADLINE` while a live observer copies the native owner.
The prior lifecycle repair separated its live observation from its stopped audit.
Inspection found the same full-copy call still in the daily report command and
the older soak worker's 30-second observation loop. No separate daily failure is
claimed. The user has now started the fixed entry/history candidate; its
[launch receipt](PAPER_ENTRY_HISTORY_HOST_20261207.json) establishes STARTED only.

The simpler established design is already present: a verified published database
for observers. Reusing it removes direct reporting reads of the trading owner.
Increasing copy time or CPU would retain the source contention; a new reporting
cache or service would duplicate publication and freshness machinery. Choose the
existing publication reader plus a full audit after shutdown. No entry, quote,
copy or publication-age deadline is extended.

[SQLite's backup documentation](https://www.sqlite.org/backup.html), section 3.1,
explains that writes through other connections can restart incremental backup;
frequent restarts can prevent completion. The code still uses SQLite copying for
the stopped audit, while the live path never opens a native owner/collector/
telemetry source. This addresses the observed mechanism, not every possible
source of trading latency.

## Implementation and boundaries

`paper-session-report.py` shares its existing sanitized owner projections between
the full stopped report and a new published report. The live path uses installed
`read_publication` and `MixedObserver`: binding, file identity/replacement retry,
the existing 30-second age check, current-session timestamp and verified financial
accounting all remain required. Missing, stale, foreign, terminal or invalid
publication returns unavailable; it never falls back to the owner. The report
explicitly defers complete collector and detached timing evidence until shutdown.
Missing evidence is not converted into zero failures or qualification success.

On the stdlib-only host, the command runs a bounded reader in the inspected
worker's immutable image. It mounts only that worker's published directory and
the reporting script, both read-only. It runs as the existing reader UID/GID
10001, with no network, dropped capabilities, a read-only root filesystem,
256 MiB memory/swap limit, half a CPU, 32 processes and a small temporary directory.
There is a 15-second reader alarm, a 20-second Docker reply timeout and bounded
cleanup of only the uniquely named reader. Docker's
[run reference](https://docs.docker.com/reference/cli/docker/container/run/)
documents the read-only root and mount controls; its
[none driver](https://docs.docker.com/engine/network/drivers/none/) provides only
loopback. These settings are command-contract checks locally, not an executed
Docker resource claim.

The daily controller passes its saved image and inspected container ID. The
report command compares image, container, command and lifecycle state before and
after the read; the controller saves only a matching report. A lost reader reply
or transition is unavailable evidence, not authority to restart trading. The
stopped path acquires the existing exclusive owner runtime lease for the entire
full audit, including when another session could otherwise open that owner.

The soak worker uses the same published projection during operation. Its existing
full stopped report, entry diagnostic, timing/collector failure checks, exact
flat-account verification and required detached terminal proof remain. Deferred
live timing is not terminal timing proof. Native failure events and completed
rejected fixture decisions can still stop the loop early; complete detached
telemetry and collector auditing takes place after shutdown.

The first bounded local workload exposed a startup distinction: the prepared
fixture publishes a stopped snapshot before the controller opens its owner. At
14.70 seconds, rejecting that snapshot as a current report stopped the first
attempt before capture or trading. That attempt remains failed. The harness now
recognizes only that exact initial file identity while waiting for replacement,
for less than the existing 30-second publication allowance. It records startup
waits separately, without a successful report count or resetting the workload
clock. Every replacement goes through all live checks, including terminal-state
rejection. Failure to publish within the bound still stops the workload.

The second attempt reached two verified live reports, then correctly stopped at
the fixture's completed `ORIGINAL_PLAN_DEADLINE_EXPIRED` rejection. Its legacy
inline telemetry setup was not the host entry harness's configuration: the latter
explicitly migrates the 112 MiB telemetry seed before trading. The retained trace
shows 9.92 of the 10.69 seconds from original evidence to review spent with a
restore digest running. The test setup was corrected to use the existing
qualification contract, which performs that migration and requires a detached
terminal seal/verification. No trading code or deadline changed for this third
attempt. Its all-zero release/image fields are declared test sentinels, never a
Docker artifact or promotion receipt; real application/harness hashes are bound
separately. The two earlier local attempts remain failed, including the legacy
performance limitation.

## Validation, review and next boundary

[Validation receipt](PAPER_LIVE_CONSUMERS_VALIDATION_20261207.json) retains all
test iterations, including three obsolete test-double failures corrected to
provide the newly required worker identity/arguments. The final focused suite
passes 243 checks; 537 checks pass against the noneditable installed application.
A subsequent CLI-error/cleanup review is covered by 33 focused checks. After the
observed startup correction, all 252 affected installed checks pass. The bounded
335-second local workload tests the changed consumer, one synthetic entry/exit
and its mandatory stopped audit; all attempts and the actual environment are
recorded in the receipt. It is not loaded recovery, Docker or duration acceptance.

The final migrated-telemetry run passes: 335.42 measured trading seconds, 11
verified live reads, one entry fill, one exit fill, one completed round trip,
both expected decision slots evaluated and verified flat final accounting.
There are no native snapshot failures, missing/invalid runtime or collector
timing records, dropped timing records, timing write failures or unclosed timing
writers. The full stopped report and detached terminal seal/verification pass.
Measured live process-tree RSS peaks at 473,223,168 bytes; that sample is not a
Docker cgroup peak or a duration/capacity claim. This is one pass after the two
documented failures, not a reliability percentage or an unchanged-run campaign.

Review is by the implementing agent. It covers native-source exclusion during
live reads, replacement and worker races, no fabricated collector/timing totals,
owner exclusion during the stopped audit, retained accounting and terminal
failure checks, resource/timeout limits and preserving the primary error when
reader cleanup fails. Existing full-report projections remain covered by their
regression suite. No deployment, account migration, timer change or PAPER resume
is included.

The already running host candidate retains its own source, harness and image;
these edits do not change its evidence. The updated scripts/fixtures change the
complete build-input hash even though application bytes do not change. Current
host results cannot be relabelled as exercising this newer harness. The later
duration/release work must explicitly bind and validate the helper/harness used
with its chosen image; the existing duration and full-release refusals remain.
Do not rebuild or launch a duplicate while the present candidate is pending.
The only operator action remains [PAPER_NEXT_SESSION.md](PAPER_NEXT_SESSION.md).
