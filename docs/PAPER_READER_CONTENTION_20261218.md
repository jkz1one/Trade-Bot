# December 18 • isolate the dashboard read under load

## Decision before implementation

[Duration](PAPER_DURATION_R2_HOST_20261218.json) stopped at an HTTP 503
from the stored observer. [Retained evidence](PAPER_DURATION_R2_READER_HOST_20261218.json)
on pinned runtime `0126433`, image `ac2738fce3ec` and harness `91a6e57`
shows 545 complete dashboard/report pairs. The last report at sequence
1,659 records 56 cycles, 56 decisions and five round trips. The terminal
display at sequence 1,663 verified ten fills and no open positions. It
is a later generation. There is no stopped native reconciliation or
evidence of the sixth scheduled entry. The original exception is unavailable.

Peak container headroom was 42.2%. No restart, memory max, OOM or publisher
incident was recorded. CPU throttling totaled 0.146084 seconds. These are
lifetime counters. They cannot locate a stall or exclude a scheduling or
storage problem during the failed call. Isolated default reads of the
19,443,712-byte display took 0.701 and 0.744 seconds and returned 205,366
bytes. The accounting control took 0.384 seconds. There is no evidence
for more memory, relaxed deadlines, a larger response limit or a cache.

The [duration fixture](../tests/soak_worker.py) runs TestClient in the
trading interpreter via asyncio.to_thread. The signed digest iterates
SQLite rows and encodes their values in Python. A busy competing thread
can stretch wall time without exhausting the two-CPU quota. Deployment
and the [combined check](PAPER_INTEGRATED_RELIABILITY_20261215.md) use
separate processes. The combined check bypasses the authenticated HTTP
route and uses limit 100. Reusing it unchanged would lose coverage.

## Discriminating experiment

Use the actual authenticated default GET /api/mixed on a fixed synthetic
publication. Hold input, clock, reader code, CPU set and limits constant.
Compare idle, competing Python work in the same interpreter and identical
work in a separate interpreter. Alternate order within pairs. Measure the
observer thread's CPU and monotonic duration, overlap with load, HTTP status,
sanitized exception location and agreement of successful responses. A fixed
synthetic load tests susceptibility. It cannot identify the missing original
exception or measure the actual load at that instant.

Use a small signed local fixture for wiring and mechanism first. If it shows
a shared-only timeout, validate the comparison on the exact stopped R2
display. Cap each comparison at 45 seconds inside the reader and 75 seconds
for its isolated invocation. No provider, live journal, credentials from the
server, new candidate or endurance run. On bad identity, missing control,
unverified data or unexpected errors stop. Only a repeated shared deadline
failure with passing split controls supports isolating the harness reader.
Otherwise examine the observed alternative or retain the result as
inconclusive. A split reader still needs bounded transport, failure and
shutdown coverage and new same-image reporting before endurance.

[Python 3.12 to_thread](https://docs.python.org/3.12/library/asyncio-task.html#asyncio.to_thread)
shares the interpreter's GIL. [Thread CPU time](https://docs.python.org/3.12/library/time.html#time.thread_time)
excludes waiting. [Monitoring events](https://docs.python.org/3.12/library/sys.monitoring.html)
let the diagnostic see the exception handled by the installed observer
without modifying its public error. The [SQLite progress handler](https://docs.python.org/3.12/library/sqlite3.html#sqlite3.Connection.set_progress_handler)
can abort an executing query. The observer separately checks elapsed time
after the read. Preserve both conditions.

Use two idle HTTP controls around two reversed pairs at each of 50% and
100% requested Python duty over 2.4 seconds. These are synthetic bursts,
not a reconstruction of the host CPU trace. Start the competitor on entry
to the observer. Measure overlap and actual competing CPU. The only
intentional change within a pair is moving the same competitor from a
thread to a [spawned interpreter](https://docs.python.org/3.12/library/multiprocessing.html#contexts-and-start-methods).
Spawn initializes a fresh interpreter. Start it before the request and
exchange bounded bytes. Require matching response hashes on every HTTP 200.
Count a missed deadline only with a matching 503, the stored-observer reason,
a deadline location or SQLite interruption and at least two seconds elapsed.
A missing baseline or split failure stops the comparison.

## Local mechanism result and candidate decision

With the installed runtime and the local 390-second signed fixture,
[the first comparison](PAPER_READER_CONTENTION_LOCAL_20261218.json)
reproduced the stored HTTP 503 twice under continuous shared Python
work. Both exceptions were SQLITE_INTERRUPT during the signed raw-row
digest. The two default reads spent 2.403 and 2.017 seconds on the clock
but only 0.057 and 0.059 seconds on the reading thread. All four split
reads, both idle controls and both half-duty shared reads verified identical
responses. This supports building a candidate in the fixture overlay.
It does not establish the original host cause.

Keep the production runtime and trading owner unchanged. Move both the
authenticated HTTP request and its subsequent published report into
one persistent reader process for the two activity workloads. A dashboard
alone would leave the report's second signed scan exposed. Reuse the existing
bounded worker protocol. Return a small receipt for the complete report
with process, request and byte identity. Keep original clock, first publication
check, both accounting checks, failure stop, CPU and memory limits, full
stopped reconciliation and every entry/exit requirement. Retain sanitized
observer failures before shutdown. Missing replies or a dead reader fail
the run. Never serve a previous report or automatically restart.

This adds one reader to the existing two-CPU allocation. Include its RSS
and CPU in measurements. Test the protocol and failure cases before one
bounded local 390-second reporting check. Stop on failure. Keep both
host failures. A changed overlay requires new reporting and duration
evidence together. No duration launch until the separate same-image
comparison on the retained host display and the targeted checks support
this candidate. The Git revision identifies the fixture bytes. There is
no change to the installed application's artifact or the prior bounded checks.

## Size and transport check

The first local display was 2,961,408 bytes and the server's was
19,443,712 bytes. A second local experiment checks the risk that the new
reader transport works only on a small display. Bound it to 100 seconds,
a new disposable synthetic owner and one two-CPU affinity set. Add a
clearly labeled, nonfinancial display table with roughly 9,500 rows to
bring the signed digest into the target size range. Test a current
published pair with a busy parent and the revised comparison CLI against
a stopped publication. Require correct accounting, distinct reader,
fresh receipt and clean child exit. The new table exercises the digest
and does not represent the real history mix. Stop for unexpected reader
failure or changed signed inputs. No claim of host qualification.

The first size fixture was invalid. I inserted the padding directly into
its disposable SQLite file. The read pair completed in 0.291 seconds, but
the original restore check correctly rejected the external change on the
next open with `RESTORED_OR_CHANGED_EXECUTION_JOURNAL`. Discard that
result. Start fresh with the fixture's own guarded journal write, as in
`seed_capacity`, so the original restore authority advances consistently.
Keep the same bounds and require a successful reopen and native shutdown.

The guarded write preserved the restore check, but the engine's schema
allowlist rejected the added table on reopen. The corresponding 0.292-second
pair is also excluded. Use the built-in journal event writer for explicitly
labeled diagnostic padding in an approved table on another fresh fixture.
Make no changes to production schema validation, restoration or evidence.

The approved write path succeeded with 9,500 labeled test events. On that
19,927,040-byte publication, a real separate reader verified the dashboard
and current financial report in 0.269 seconds while the parent used 2.377
CPU seconds during the 2.4-second burst. The reader was reaped and the
display hashes were unchanged. The owner reopened and stopped. The signed
terminal publication was 19,939,328 bytes. Both continuous shared loads
again produced HTTP 503 and SQLITE_INTERRUPT inside the display digest.
The corresponding split controls verified in 0.158 and 0.096 seconds.
Half-duty reads and both idle controls succeeded. All successes returned
identical responses on the same generation. The size control is flat with
zero fills. The smaller local display had four fills. Neither is the host's
five-round-trip display.

## Scope and implementation review

Only [the activity fixture](../tests/soak_worker.py) changes within the
six pinned overlay files. The owner still checks for replacement of the
initial stopped publication. It passes the original monotonic session
start to the new reader, which uses the installed TestClient route and
the same published financial report with a continuously advancing clock.
The original observers each retain two seconds. An outer 15-second pipe
deadline covers the complete pair, including the reporter's SQL work and
its possible publication replacement. It grants no extra observer time.
The subprocess has no provider environment. [Python 3.12 subprocess](https://docs.python.org/3.12/library/subprocess.html#subprocess.Popen)
starts a new session for the reader. The existing bounded display worker
transport closes and reaps the owned process group. The worker retains
a signed-display binding, per-request sequence and private one-use report
whose bytes must match the reply digest. A dead reader, stale reply, bad
accounting, wrong binding or missing report stops observation. The child
opens no native trading journal. It shares the fixture container filesystem
and CPU and memory limits. Process isolation here is for scheduling.

The implementing agent reviewed process start, failure propagation,
cross-process clock consistency, startup fencing, cleanup, no duplicate
accounting, exact artifact identity and exposure of synthetic data.
The signed view, quote validity, risk, costs, provider behavior and
session duration are unchanged. There is no cache, fallback to an older
report, observer retry or bypass of the stopped native audit.

The local installed regression selection passed 1,138 of 1,138 across
21 modules. Earlier 8- and 71-case selections overlap. A real child
verified two read pairs while the native journal was exclusively locked.
A subsequent bad signature failed with 503 and retained the application
location. Reply corruption, stale sequence, wrong process, bad binding,
terminal publication and transport timeout failed closed. Docker launch
arguments were tested using a simulated CLI. Local Python is 3.12.16
versus 3.12.15 in the pinned image. The host comparison is still required.
The [measurement script](../scripts/paper-reader-load.py) matches the two
endpoints of the sensitivity comparison by switching only the load's
interpreter. It does not run the new activity worker on the server.

## Local reporting and stopped proof

One [installed activity run](PAPER_READER_CONTENTION_LOCAL_20261218.json)
completed the 390-second test. The separate reader started in 3.839
seconds and completed 13 authenticated dashboard/report pairs with a
maximum observed pair time of 0.2363 seconds. The first current report
arrived at 5.368 seconds. The owner completed both decisions and two
round trips with all four fills in the last running report. The second
exit preceded cutoff by 55.913 seconds. No failures occurred in 331
native snapshot calls. The reader was reaped. The stopped audit verified
flat accounting. A fresh interpreter verified the timing seal and the
same running-report and fill evidence with all 29 retained files unchanged.

The installed test used two CPU affinities and a sampled aggregate RSS
ceiling. Cgroup measurements were unavailable. This supports the candidate
fixture change only. No new host status, uninterrupted endurance or
connected operation follows from it.
