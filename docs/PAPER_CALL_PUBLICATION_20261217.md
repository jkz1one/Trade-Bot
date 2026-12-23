# Waiting for the first current CALL publication

December 17, 2026, New York. [Operator page](PAPER_NEXT_SESSION.md) · [Candidate summary](PAPER_SPLIT_RECOVERY_HOST_20261217.json) · [Child diagnostic](PAPER_CALL_PUBLICATION_HOST_20261217.json)

## Finding

The stopped child evidence resolves the [earlier uncertainty](PAPER_SPLIT_RECOVERY_20261217.md). On `7ujqcjsv`, preparation returned 0 after 692.524 seconds within its 900-second allowance. The CALL trade child returned 1 after 18.602 seconds. The expected exit 86 occurs only after the third simulated entry's post-accept crash checkpoint. The child failed on its first live report, long before the 720-second phase deadline. It recorded one capture attempt, zero verified reports and two completed publisher calls by shutdown.

The authoritative error is `LIFECYCLE_CURRENT_PUBLICATION_REQUIRED` in [the pinned observer](https://github.com/jkz1one/Trade-Bot/blob/65cebcf94994b8b8231fe786b845ee761fb00dee/tests/continuous_lifecycle.py#L67). The extra `59` in one extracted label comes from joining the error and log tail without a delimiter. The structured failure and the other labels agree. The [reader](../app/mixed/dashboard_reader.py) returns only CURRENT or STOPPED_RECORDS at this point. The latter means the stored runtime was stopped or failed with entry halted. An old running publication, future timestamp or missing file fails elsewhere.

### How startup could be mistaken for a live failure

1. Preparation stops the native owner, commits history, migrates the stopped files and installs a verified dashboard showing the halted owner.
2. The [connected controller](../app/mixed/connected_runtime.py) checks the owner and feed, acquires the leases, restores state and waits for the runtime's first tick before publishing. [Cooperative scheduling](https://docs.python.org/3.12/library/asyncio-task.html#task-object) does not guarantee that a publisher has finished when a timer becomes due.
3. The old observer attempted a live read five seconds after starting observation, even when the only dashboard available was the prepared file. Rejecting that display triggered a shutdown. An in-flight publisher can finish while the supervisor drains. A final publication can follow after the owner stops. The final count does not identify what was readable at the failure instant.

The server diagnostic lacks the identity and timestamp of the rejected publication. The stopped state is established. Its identification as the original prepared file is supported by the reproduction below and the [same failure in the duration fixture](PAPER_LIVE_CONSUMERS_20261207.md). It is not a direct host measurement. The host's time spent in restore, publisher startup and other operations remains unknown. No finding here establishes that the separate CALL account was flat.

## Discriminating test

Use the installed application matching `0126433`, pinned fixture files, two CPUs by affinity, loopback only, new synthetic owners, SQLite 3.55.0, Python 3.12.16 and tmpfs. Match the server's CALL, row-checkpoint profile and 112 MiB of diagnostic padding. Reduce only this comparison to 25 input pairs and 100 added snapshots. In each arm use separate preparation and trade interpreters with 90 seconds each. Insert a single six-second asynchronous delay **before** the first call to the original connected publisher. Do not modify the publisher's actual work budget, the read result or either clock. Stop at the first error or deliberately after two current reads. Record the reader's state and file identity and when each publisher returns.

| One attempt per observer | Original | Revised |
| --- | --- | --- |
| First sampled display | Prepared file, STOPPED_RECORDS at age 5.149915 s | Replacement, CURRENT at age 0.248066 s |
| Verified reads | 0 | 2 |
| First verified read since trade clock start | None | 8.506604 s |
| Initial waits charged as successes | 0 | 0 of 13 |
| Shutdown | First report raised ValueError | Deliberate stop after second verified read |

In the original arm the read returned at 6.273 seconds on the diagnostic process timer. Publication calls returned at 9.353 and 9.396 seconds on that timer. The failure matched the server's operation, class, reason, all four workload traceback locations and all three counters. In the corrected arm both reads were of replacement files. The controller drained in both arms. Retain the second arm's deliberate `SampleStop` failure separately from qualification. Neither arm establishes the precise host delay.

## Correction

The [continuous fixture](../tests/continuous_lifecycle.py) retains the prepared dashboard's device and inode while holding the publisher lease. At the original first five-second check, only the initial trade phase may defer a read while that exact file remains and no publication has completed. It uses the existing [duration check](../tests/soak_worker.py) and the existing 250 ms controller poll. The first wait is saved immediately. Further wait counts are retained at the next save, including failure. No wait increments report counts, refreshes a timestamp or creates a live report.

The [publisher](../app/mixed/dashboard_snapshot.py) builds a separate file and [replaces the destination atomically](https://docs.python.org/3.12/library/os.html#os.replace). A [file's device and inode](https://docs.python.org/3.12/library/os.html#os.stat_result.st_ino) distinguish it from the staged replacement on this filesystem. This is a narrow startup signal inside a private directory. Once a publication completes the identity exception is disabled, including possible subsequent inode reuse. This is not an authenticity check against a privileged writer. Every replacement goes through the production reader, including binding, stability, terminal-state, age and accounting checks. Recovery and protection have no exception.

The first **completed** current read must be at least five and less than 30 seconds into the original trade clock. This includes owner checks before observation. The [monotonic clock](https://docs.python.org/3.12/library/time.html#time.monotonic) never restarts on replacement or waiting. Expiry before or during the read fails the case. Later checks remain spaced 30 seconds from the previous verified report. A fixed delay could still race. Retrying rejected reports could hide a real terminal or stale display. More RAM would not impose ordering.

New [runner](../scripts/paper-lifecycle-check.py) and [host](../scripts/paper-recovery-check.py) records require startup measurements for both sides. The host rechecks the matching trade record on stopped success, including the intended crash status, side, fault, reads, elapsed time and waits. Each extra read is [bounded before JSON decoding](https://docs.python.org/3.12/library/json.html) to 512 KiB. [Nonblocking, no-follow open](https://man7.org/linux/man-pages/man2/open.2.html) and a descriptor check require a regular, single-link file. Earlier manifests retain their original scope. The [candidate summary](../scripts/paper-candidate-check.py) reports measured startup times after all three stages reverify. Failed phases can report the deadline and selected counters without disclosing messages. No order, strategy, quote, risk, publisher, freshness, financial or session limit changed.

## Regression evidence and review

[Controlled measurements, hashes and module counts](PAPER_CALL_PUBLICATION_LOCAL_20261217.json) retain both outcomes. Five of seven observer checks failed with the old behavior. The recovery and protective cases already rejected a terminal display immediately. Additional negative checks cover a replacement that finishes verification at 30 seconds, the first deadline without any replacement and a previously completed publication. The first runner checks also caught two missing diagnostics. Three damaged trade fixtures had unintentionally damaged the later terminal audit too. Isolating each mutation exposed all five failures in 24 tests. Ten of eleven host and summary checks failed before the host measured and compared startup evidence. All focused selections passed after correction. These selections overlap.

The installed selection with warnings as errors passed **916 of 916** across 17 modules with no skips in 70.60 seconds. Each selection had a 360-second limit. A separate five-second check exposed that the initial extra receipt reader would follow matching symbolic and hard links. The reviewed reader accepted the regular receipt and rejected both link cases. All controlled inputs were local to the tests. No server checks have been run by the revised code.

The implementing agent reviewed the diff separately for scheduling, file replacement, shutdown, budgets, information disclosure and accounting. The wait reuses the original controller poll, so child failure and entry faults still take priority. Only the first wait causes an extra progress save. No code retries the publisher or authorizes trading based on a receipt. The stopped host comparison reads at most two additional small files. It assumes the existing trusted evidence root. The fixed clock still measures startup work. Both real process failures and a genuinely slow start can fail the test. This review does not establish performance or recovery on the target server.

## Full continuous recovery

[Local phase measurements, ledger rows and hashes](PAPER_PUBLICATION_RECOVERY_LOCAL_20261217.json) record the follow-up to the small comparison. The decision was whether to take the revised harness to the operator for same-image qualification or investigate a downstream failure first.

Each case starts with a separate $1,000 synthetic owner, retained flat history of 2,500 input pairs and 10,000 added snapshots, 112 MiB of diagnostic padding and stopped migration to `row-checkpoint-v1`. Each exercised the continuous controller with three synthetic decision opportunities, one declared fault on the third entry and two abrupt owner exits. The clock advances throughout trading and both restarts. There is no injected publisher delay in these full runs. The runner stops on the first unexpected exit, missed deadline, failed check or sampled tree RSS over 2 GiB. The outer guard is 1,880 seconds per case.

The local fixture used an archive of runtime `0126433ae39f4e960718caf771af5f3d63afe969` with the same four test files that the recovery harness mounts. These were copied from `4555787eabd0a439fcf7e330afbea040f2e6c9dd`. Their digests and the five declared financial source digests matched. The installed application had 349 files and 60 runtime pins. The tests ran with Python 3.12.16, SQLite 3.55.0, tmpfs, loopback and two CPUs by affinity. The reporting checks overlapped part of CALL on separate CPUs. Do not infer a performance difference between sides. The local artifact input digest describes the overlaid test tree. The server image digest and lifetime cgroup margin still require a host measurement. The accelerated financial stage and the entry gates are separate.

| Observation, one attempt each | CALL after acceptance | PUT lost acknowledgment |
| --- | ---: | ---: |
| Full local case result | Passed | Passed |
| Preparation, seconds of 900 | 261.722 | 254.386 |
| First verified current read, seconds | 5.262967 | 5.118583 |
| Startup waits | 0 | 0 |
| Trade, seconds of 720 | 610.258 | 611.871 |
| Recover, seconds of 75 | 10.650 | 10.728 |
| Protect, seconds of 90 | 24.906 | 25.013 |
| Verified reads in trade / recover / protect | 20 / 0 / 1 | 20 / 1 / 1 |
| Elapsed in lifecycle runner, seconds | 907.598 | 902.066 |
| Peak sampled tree RSS, bytes | 1,104,379,904 | 772,509,696 |
| Cold restore generation verified | 664 | 670 |

Both runs verified a current replacement on the first check. The earlier controlled comparison exercised waiting. Recovery in CALL ended at its intended crash checkpoint before a verified recovery read. Each protection process read a current display, closed the held position and verified the final report against stopped native files. In local checks of both runs, the host receipt comparison accepted the matching trade records and rejected copies of the case metadata with a changed side or first-read time. No combined host verdict was supplied or inferred.

### Recovering the same order

In each case the [option worker](../app/options/worker.py) accepted the fifth submission. Its nonzero exit was 95 in CALL and 1 in PUT. These are distinct from the owner phase exits of 0, 86, 87 and 0 in both cases. The journal showed one attempt, one uncertainty and one recovery for the affected client. Owner exit 86 left one unresolved order with entries halted. On reopening, the same order was recovered OPEN with zero fills, then filled once. Owner exit 87 preserved the held position with five submissions and zero unresolved orders. The next process reopened that state. Only the protective sale raised the submission count to six. The three model records and $0.00006 total simulated charge per owner did not change after exit 86.

Each terminal report showed three completed round trips, six fills, zero working orders, zero positions, a stopped owner and verified flat accounting. Both recorded two interrupted telemetry writers, a verified archive and zero dropped records or write failures. Each recorded zero runtime or publication failures. The six `RUNTIME_SLOT_NOT_OBSERVED` rows per case had slot numbers 5977314–5977319. The [runtime](../app/options/runtime.py) records these earlier slots on startup. All three slots in the synthetic window, 5977320–5977322, completed. These short runs do not establish session coverage.

For each owner, three purchases at $1.02 and three sales at $1.34, each for one contract with a 100 multiplier and $1.65 fee, reconciled to $1,086.10 cash, $689.05 settled and $9.90 in fees. Those prices reflect [fixture inputs](../tests/loaded_lifecycle.py). No external model or provider was called. These results have no profitability interpretation.

The ten ordinary acknowledgments all used the attempt timestamp. The twelve fill quotes had source timestamps later than the recorded attempts by 6.922 to 10.385 seconds. The records cannot measure actual handoff time. Preserve the [separate finding on pre-handoff quotes and partial fills](PAPER_FILL_TIMING_20261217.md). The harness change does not repair that behavior.

### Accounting checks

After each stopped run the implementing agent separately checked the records using only the Python standard library. The check took the [owner lock](https://docs.python.org/3.12/library/fcntl.html#fcntl.flock) exclusively, rejected transaction sidecars, opened the [SQLite files read-only](https://docs.python.org/3.12/library/sqlite3.html#how-to-work-with-sqlite-uris) and checked the journal and venue with [quick_check](https://www.sqlite.org/pragma.html#pragma_quick_check). This initial check omits uniqueness and index consistency. The separate calculation compared the order payloads, instruments, positions, settlements, balances and exposures. It verified uniqueness of client IDs, orders, fills, fill sequences and model requests. It priced each fill using quantity and multiplier, recomputed order and contract fees and matched sales to held contracts and plays. With no settlement receipts, entry debits reduce settled cash while sale proceeds remain unsettled. An integer-cent calculation also matched the decimal balances. All four owner database hashes remained unchanged. The checks had 60 seconds per ledger, 90 per cold restore and 40 for the cross-check.

For full cases, a separate check took both owner and collector locks after all processes exited. It ran the complete [SQLite integrity check](https://www.sqlite.org/pragma.html#pragma_integrity_check) on the journal, authority, timing store, venue and collector under a 60-second limit per case. It required exactly one `ok` row per file, checked declared foreign keys separately and compared hashes before and after. All ten files passed and remained byte-for-byte unchanged. Only the two journals declared foreign keys. These checks establish local file consistency. Off-host backup and disaster recovery remain open.

As controls, the original small delayed case stopped with zero submissions and $1,000 cash. The revised delayed case stopped deliberately after two current reads with one buy filled, one working sell, one position and $896.35 cash. Neither completed a round trip. These are local records only. The server's CALL balances remain unverified.

### Additional reporting checks

With a 360-second cap, the four adjacent modules covering publication, dashboard snapshots, reading and session reporting produced 137 passes, four failures and one skip out of 142 checks in 267.78 seconds. UID 1000 failed the [root-owned directory requirement](../scripts/paper-session-report.py) before the simulated Docker calls. With [the local user mapped to root inside a test namespace](https://man7.org/linux/man-pages/man1/unshare.1.html), eight selected checks passed in 7.15 seconds under an 80-second cap, including the four previous failures. The same cross-user test skipped again because the namespace could not represent the reader at UID 10001. These selections overlap. Docker, actual cross-user access and the server remain unverified. No host permissions or production checks changed.

The implementing agent checked the timing, side and fault bindings, model costs, withdrawal of entry authority, protective sale, stopped files and test isolation. Independent review and target verification remain outstanding. The next decision is whether to authorize one bounded same-image candidate with harness `4555787`. Keep the review hold and all earlier evidence.
