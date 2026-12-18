# Observe the live loop through its published view

December 7 New York, 2026. Base `4b2d4c6c1caa23ccaea9bddc340809a409f2f357`.
This is the next correction under [DELIVERY_PLAN.md](DELIVERY_PLAN.md), driven by
the [failed host preflight](PAPER_PREFLIGHT_HOST_20261207.json).
The only operator action is maintained in [PAPER_NEXT_SESSION.md](PAPER_NEXT_SESSION.md).

## Actual failure and scope

The supplied traceback ends at the lifecycle observer's call to
`asyncio.to_thread(reports.report, ...)`, with `REPORT_SOURCE_COPY_DEADLINE`.
Five full reports and 36 dashboard publications had completed. The observer then
raised, and its context manager stopped/drained the controller. No component or
shutdown exception was reported. This was neither the 720-second outer trading
deadline nor the previous setup timeout.

The report copies the owner, telemetry and collector databases. The supplied
exception does not identify which copy failed. The owner file was 261,136,384
bytes. The latest recorded account history had one submitted/unresolved order,
one synthetic model charge, and zero fills. That entry-cycle snapshot is not a
terminal account reconstruction; it cannot establish the final fill count.
The failed run remains failed and the PUT case never started.

Earlier retries made the same full-copy design pass locally but did not establish
server reliability. A fuller report in the test observer was becoming a condition
for letting the actual controller continue. The application already publishes a
smaller, verified view for its real dashboard. Use that existing interface for live
observation, and reserve the complete source audit for stopped files.

## Selected correction

The continuous workload now uses the production dashboard reader's stable
publication logic and `MixedObserver`. It reads only the published directory,
checks its expected owner/population/reader binding, rejects stale or terminal
publications during the live phase, and requires verified accounting. It preserves
the production reader's 30-second freshness rule and atomic-replacement checks.
The workload still samples first after five seconds, then every 30 seconds.
It retains the latest verified live report and counts every completed read.

After protective recovery completes and the controller drains, the workload takes
the existing owner lease nonblockingly. A running owner makes the audit fail;
the audit cannot silently become another live whole-file reader. While holding
that lease it executes the original full session-report code against the native
owner, telemetry and collector files, then releases the lease even on failure.
This preserves all historical data and original copy limits.

Acceptance requires the retained full report to show exactly three round trips,
six fills, no runtime/publication failures, a content-verified telemetry archive,
zero dropped records/write failures, and exactly the two expected interrupted
diagnostic writers. The existing final financial reconstruction, cold restore,
six-submit/three-charge checks and CALL/PUT recovery requirements remain.
The audit runs inside the existing 90-second protective-recovery phase, not an
unbounded extra stage. A terminal audit failure still fails the case.

The new observation profile is `published-live-terminal-audit-v1`. The runner and
host receipt bind this profile, per-phase live-read counts and the terminal report
hash. Exit codes alone cannot pass. Later status reads reject a missing or changed
terminal report. Older receipts keep their older scope and cannot substitute for
this new profile. Failure summaries expose a fixed operation and an allowlisted
reason, so another report failure is not reduced to an unexplained timeout.

This changes the diagnostic workload and its evidence checks. Application bytes,
runtime dependencies, trading rules, model/quote/protection deadlines, publication
cadence and resource limits are unchanged. The already-built production image
can therefore be reused with explicitly hashed, read-only harness overlays; no
provider recapture or image rebuild is needed to test this correction.

## Alternatives and remaining boundaries

Increasing retry counts or deadlines retains work proportional to complete
history under active writes. A faster host could reduce copying time without
removing that dependency. Reimplementing all report projections creates another
schema/accounting surface. Reusing the existing published view is the smallest
established boundary that gives live accounting and preserves a separate full audit.

This does not make the general full-source report safe or cheap during active
trading. `paper-daily.py` still requests that report for active-worker status,
and the older duration harness has a similar reader. Those consumers must adopt
the same live-view/stopped-audit separation before duration qualification or daily
PAPER resume. Do not infer that those release mechanisms are now implemented.
The original account and retained diagnostic evidence are not rewritten or reset.

## Validation

The [validation receipt](PAPER_LIVE_REPORTING_VALIDATION_20261207.json) records
381 passing installed-code checks and one cross-UID privilege skip. All imported
application modules came from the noneditable installed package. The discriminating regression holds an
exclusive lock on the native journal: the old copier reaches its unchanged
deadline, while the published reader still verifies the same stored accounting.
Other regressions reject stale, missing, terminal, misbound or invalid displays;
refuse audit while an owner holds the lease; require the full terminal accounting
and telemetry evidence; and reject changed final report bytes.

The single loaded local CALL attempt **failed**. Preparation completed in 414.41
seconds. During 625.79 trading seconds it completed 21 verified published reads,
116 publications and two round trips. The third entry exhausted native acceptance
with only 1.064807 seconds remaining when the child spawned. Its trace reached
`IMPORTS`; the saved attempt records `FixtureProcessTimeout`, and venue submit
count remained four. The workload correctly rejected this before its expected
crash point (`ENTRY_DID_NOT_ACCEPT_ONCE`). Recovery and protection never started.
The new report-copy path did not fail, but that is not a full lifecycle pass.

After shutdown, the unchanged full-source report completed in 4.32 seconds while
the owner lease was held. The [retained report](PAPER_LIVE_REPORTING_STOPPED_REPORT_20261207.json)
confirms two entries, two exits and four fills. The unresolved third attempt
remains unknown. A separate full cold restore verifies the journal/authority pair
and confirms its bytes were unchanged. This stopped audit of a failed case cannot
substitute for the mandatory three-round-trip completion audit. Its general
runtime/publication failure arrays are empty; the workload's component failure,
uncertain attempt and native timing are retained separately and remain controlling.

A finite read-only profile replayed each of the five retained approvals five
times: original admission replay used 0.453 of 0.790 profiled seconds; SQLite
execution used 0.146 seconds. This identifies duplicated historical approval work
as the next owner-path target under step 1A, without establishing an adequate
latency improvement. An index alone would address only part of that work;
another child-startup workaround would leave the repeated financial work in place.
No cache, index, deadline extension or new runtime is introduced on this profile
alone. The host launch remains held while that entry path is repaired and checked.

Review is by the implementing agent, not an independent audit. Local tests and
local tmpfs lifecycle execution are not Docker, host-disk or sustained connected
PAPER qualification. The host failed run takes precedence over earlier local
passes when describing server readiness.

## Primary behavior references

- [SQLite online backup API](https://www.sqlite.org/c3ref/backup_finish.html):
  another connection's writes can restart an incremental backup. The source is
  locked during a backup step; extending a consistent read can block commits.
- [SQLite backup guide](https://www.sqlite.org/backup.html): sufficiently frequent
  source changes can prevent an incremental copy from completing. A completed
  backup remains consistent; a partial or failed one is not accepted here.
- [SQLite transactions](https://www.sqlite.org/lang_transaction.html): a read
  transaction retains its snapshot until it ends. The existing publisher captures
  selected rows consistently and releases the source before display accounting.
- [Python 3.12 tasks](https://docs.python.org/3.12/library/asyncio-task.html):
  `to_thread` moves blocking work off the event loop but does not change its I/O
  workload or turn its exception into a successful result.
