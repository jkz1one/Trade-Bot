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
