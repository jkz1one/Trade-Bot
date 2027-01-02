# December 14 duration failure investigation

The [supplied server receipt](PAPER_DURATION_FAILURE_HOST_20261214.json) is a failed
run, not completion: 14,447.33 of 21,480 seconds, then the observation assertion
`Known fixture entry failed: OUTCOME_UNAVAILABLE`. It reports 8,313 native snapshot
calls with zero failures and 1,443 captures. Its missing final execution, coverage
and accounting fields do not constitute a stopped-account audit. The subsequent
saved-report excerpt below establishes four reported round trips. Peak tree RSS
alone does not establish container memory pressure. The production-image,
migration and provider stages were never reached by this follow run.

Runtime `e88cb0623529d3f106744de66681f5a852e833fa`, image
`sha256:905a55cccd0b23936a87c62c35c611f2e450686f653da120839082e9e5f77334`
and reporting helper `c26cb4a6b0814fceb8e57be9ec3e9e3c7c638a57` remain the
investigation identities. Earlier bounded and short reporting passes remain
evidence for their exact artifacts; they do not qualify this failed duration.

## Confirmed native cause (latest operator evidence)

The retained order event now identifies `FixtureProcessTimeout`. The fifth entry
spent 2.818087 seconds in settlement/reservation and spawned its native child with
only **0.115401 seconds** remaining. Native transport failed after 0.166970 seconds;
the child recorded imports only. This supersedes the unresolved discriminator
below. The order remains UNKNOWN: absence of a later trace is not proof of no
acceptance. The [targeted repair and short reproduction](PAPER_ENTRY_DEADLINE_REPAIR_20261214.md)
remove repeated original approval validation while preserving the original
five-second lease, durable charge/attempt, reservation and reconciliation rules.
No further operator diagnostic read is required for this cause.

## Reproduced diagnostic defect

`paper-session-report.py:decision_evidence` already distinguishes missing JSON,
invalid JSON and JSON above its 16 MiB reporting bound. It deliberately returns
`evidence_available=false`, a specific `evidence_issue` and byte length without
inventing an outcome. The soak's observer discarded that distinction: a completed
requested entry without an `OPEN` summary raised the same generic assertion as
a rejected trade. The selected host status also omitted the affected decision.

A small reproduction using the actual reporter and SQLite produced the exact
server error for all three unavailable-evidence cases. The oversized case held
a valid `OPEN` result; this demonstrates that the assertion alone does not prove
a trade was rejected. It does **not** establish that the host record was oversized.
The first operator read requested the retained decision summaries, worker
traceback and six latest result byte lengths. That read is now supplied: the
record is readable and reports `UNKNOWN`, so missing, invalid or oversized JSON
is not the cause of this host decision.

The diagnostic correction retains a bounded summary containing the native DEGEN
cycle key, stored and reported status, machine reasons, evidence availability,
specific issue and byte count. The host status carries that summary through to
the follow status. Missing/invalid/oversized evidence raises
`SOAK_FIXTURE_EVIDENCE_UNAVAILABLE:<issue>` and still stops qualification. Genuine
rejections continue to fail; pending entries and unrelated HOLDs remain allowed.
No raw decision payload, private path or arbitrary prose enters this metadata.

No timeout, size bound, execution rule, fixture schedule, financial write or
qualification criterion changes. This harness correction cannot repair or pass
the retained run. Changed reporting bytes would require their own matching short
reporting evidence before any later duration launch. That diagnostic-only change
did not request a new host run; the confirmed-cause repair above supersedes it.

## Validation and decision

The implementing agent reviewed the diff for fail-closed behavior, status
propagation, privacy, unchanged accounting and absence of new I/O on the live
reporting path. This is not an independent audit. Local checks use Python 3.12.16
and SQLite 3.55.0 with the installed application; they are not target-image or
host-capacity qualification. The [validation record](PAPER_DURATION_DIAGNOSTIC_VALIDATION_20261214.json)
retains the bounded reproductions and results.

The final soak/host regression selection passes 225 checks without skips. A
separate accelerated native session passes all six round trips, all 72 decision
slots and cold reopen; each scheduled entry is also passed through the actual
reporter and fixture guard. Its six result sizes range from 36,183 to 115,299
bytes, and all report `OPEN`. That 219.10-second experiment uses sparse captures,
so it does not reproduce the host's continuous four-hour accumulation or close
the host failure. All 346 tracked application files match the installed package.

## Earlier fifth-entry outcome and discriminator

The subsequent operator output records four entry fills, four exit fills and four
completed round trips. The fifth scheduled entry, `degen:5977368:portfolio:0`,
started at synthetic `2026-10-28T18:00:08.444567+00:00`; its native stored state is
`COMPLETE`, its 99,319-byte result is readable, and its decision is `UNKNOWN` with
no reason code. The six recent results range from 94,131 to 99,319 bytes. Neither
the 16 MiB reporting bound nor missing JSON explains this failure. This supersedes
the earlier unresolved missing-evidence hypothesis; the prior diagnostic repair
remains valid for its own tested cases but is not a host repair.

The request had two option candidates, timely model output, no scope-admission
reasons and 2.828020 seconds left at option review. These are not remaining time
at native spawn and do not establish that an acknowledgement met its deadline.
The contract-exclusion entry coexists with two eligible candidates and an actual
submission outcome; it is not evidence that all contracts were rejected.

`app/mixed/portfolio_execution.py:submit` returns `UNKNOWN` after an exception in
either native acceptance or acknowledgement recording. It retains the attempted
order and reservation, halts entries and records `ATTEMPT_UNCERTAIN.error_class`.
A completed opportunity means its decision was recorded; it does not mean its
order was accepted. Reconciliation, not another submission, must resolve an
uncertain attempt. The 8,313 successful native snapshot reads count a separate
path and cannot prove acceptance succeeded. The live published report defers the
full timing audit, so empty live timing counts do not exclude acceptance failure.

Two bounded local fault-injection checks pass in 12.10 seconds with networking
isolated. Lost acknowledgement yields `FixtureProcessFailed` and a failed
`NATIVE_ACCEPT` span; failure committing the received acknowledgement yields
`OperationalError` and a completed native span. Both produce the actual reporter's
readable `UNKNOWN` decision with no reason. Both retain capacity, reconcile one
accepted order without resubmission and preserve the entry halt. Their source and
results are in the existing [validation record](PAPER_DURATION_DIAGNOSTIC_VALIDATION_20261214.json).
These injected failures distinguish evidence, not the unknown host cause. No
runtime or test-harness behavior was changed in this follow-up.

The preceding read-only operator procedure requested the exact
attempted order, its recorded exception class, recovery events and cycle timing.
A native timeout/child failure calls for a focused acceptance/deadline reproduction;
a completed native trace with a failed journal commit calls for the transaction
path instead. The event and trace are necessary before choosing either repair.
After that evidence, reproduce the confirmed path with accumulated state before
another duration run. Keep this failed evidence and earlier passes under their
original identities. Production-image, migration and authentic-provider checks
remain pending; stopped final accounting is not independently verified.

Python's [3.12 SQLite URI documentation](https://docs.python.org/3.12/library/sqlite3.html#how-to-work-with-sqlite-uris)
specifies `mode=ro` for read-only database access; the operator block uses that
mode. SQLite's [JSON function documentation](https://www.sqlite.org/json1.html#the_json_valid_function)
states that single-argument `json_valid` checks strict JSON, returns zero for
invalid text and NULL for SQL NULL. The actual reporter's SQL size check and
three-case reproduction establish the behavior relied on here. No dependency
upgrade or unsupported newer JSON feature is introduced.
