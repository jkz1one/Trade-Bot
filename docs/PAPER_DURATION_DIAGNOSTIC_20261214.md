# December 14 duration failure investigation

The [supplied server receipt](PAPER_DURATION_FAILURE_HOST_20261214.json) is a failed
run, not completion: 14,447.33 of 21,480 seconds, then the observation assertion
`Known fixture entry failed: OUTCOME_UNAVAILABLE`. It reports 8,313 native snapshot
calls with zero failures and 1,443 captures. Its missing final execution, coverage
and accounting fields cannot establish how many trades completed. Peak tree RSS
alone does not establish container memory pressure. The production-image,
migration and provider stages were never reached by this follow run.

Runtime `e88cb0623529d3f106744de66681f5a852e833fa`, image
`sha256:905a55cccd0b23936a87c62c35c611f2e450686f653da120839082e9e5f77334`
and reporting helper `c26cb4a6b0814fceb8e57be9ec3e9e3c7c638a57` remain the
investigation identities. Earlier bounded and short reporting passes remain
evidence for their exact artifacts; they do not qualify this failed duration.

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
The [operator read](PAPER_NEXT_SESSION.md) requests the retained decision summaries,
worker traceback and six latest result byte lengths to discriminate those causes.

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
reporting evidence before any later duration launch. No new host run is requested.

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

Increasing hardware, extending duration or raising the report limit cannot be
justified from this message. Changing financial storage before examining the
retained result would also be speculative. The next decision depends on whether
the original result is missing/invalid, crosses the report's bound, or records an
actual execution outcome absent from its summary. Reproduce the confirmed cause
with its accumulated input/state before repairing it. Preserve the failed files
and do not repeat the long run unchanged.

Python's [3.12 SQLite URI documentation](https://docs.python.org/3.12/library/sqlite3.html#how-to-work-with-sqlite-uris)
specifies `mode=ro` for read-only database access; the operator block uses that
mode. SQLite's [JSON function documentation](https://www.sqlite.org/json1.html#the_json_valid_function)
states that single-argument `json_valid` checks strict JSON, returns zero for
invalid text and NULL for SQL NULL. The actual reporter's SQL size check and
three-case reproduction establish the behavior relied on here. No dependency
upgrade or unsupported newer JSON feature is introduced.
