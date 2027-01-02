# PAPER publisher repair — December 15, 2026

This continues the approved delivery plan. The required outcome remains a complete
simulated session with reconciled trades and preserved recovery, followed by the
remaining image, migration and authentic-provider gates. It is not a deployment
or a claim that connected trading is ready.

## Failure and decision

The supplied duration evidence for `d2bbcb729c19161062c1b6d0bc1da817c7bd2399`, image
`sha256:6ef9af42bba7a3399ca642cf9cf4a3481c01a6e8b59a4be2f7199c68e9b02ab6`, now
includes the missing detail: dashboard HTTP 503, `SNAPSHOT_GUARD_UNAVAILABLE`, and a
publisher `TimeoutError` whose original source line exhausts the bounded capture
retries. Destination table/index/insertion work ran inside the native source
transaction's half-second allowance. The last successful report records six
round trips and twelve fills. It predates the failure and is not a stopped audit.
Cgroup peak memory was 1,116,233,728 of 2,147,483,648 bytes, with no limit/OOM events.
The evidence identifies the failed boundary; it does not identify the exact
source table or divide host latency into CPU, disk and lock waiting.

The repair reads the same selected native rows into bounded disposable memory
under one consistent source transaction, then rolls back and detaches the source
before destination DDL, indexes and inserts. All accounting checks, checkpoint
comparison, source identity checks, fsync and atomic installation remain. No rows
from a failed attempt or a previous publication become a new capture. Read retries
release the source transaction before yielding. The original half-second read,
three-attempt and five-second publication bounds remain.

Selected-row memory is charged for Python values, tuples, retained metadata and
container allowance, with a 64 MiB limit. This is an estimated retained capture
bound, not a whole-process RSS promise: decoding a row and SQLite buffers also
consume memory. The 64 MiB display and 512 MiB source limits remain. Publication
failure preserves the previous installed display and pending evidence; native
entry authority is halted and protection remains available as before.

| Alternative | Decision |
| --- | --- |
| SQLite online backup of the entire owner | Keep as a diagnostic, not the live publisher. It copies unused pages and repeated source writes can restart backup. |
| Change the authority databases to WAL | Outside this repair: the existing attached authority/checkpoint protocol relies on its declared transaction and durability conditions. |
| Raise read/publication deadlines or add another cache | Rejected here. Destination work does not need a source lock; the failure should be fixed at that boundary. |
| Increase host capacity | A legitimate separate measured decision, but no hardware change is needed to remove destination writes from the source lease. Local results do not establish host capacity. |
| Selected rows in one transaction, materialization after release | Selected. Preserves a coherent generation and bounds memory and elapsed work. |

## Cold validation found before a host launch

The combined local fixture then exposed a separate cold-reader deadline: a new
process revalidating six trades and their paid-entry history exceeded the unchanged
two-second observer allowance. The direct diagnostic reported
`Database identity/deadline changed`; profiling attributes most work to paid-entry
replay. Profiling deliberately omitted that deadline only to measure the complete
call graph; that diagnostic is not acceptance evidence.

Entry replay now reconstructs a portfolio once, builds its common account once,
and performs each candidate's own quote/risk/admission checks from that call-local
projection. JSON-mode Pydantic validation has already parsed nested history fields;
Python-mode inputs still receive the full defensive history reparse because model
instances may have been built with unchecked `model_copy`. A freshly calculated
packet hash is reused for the original request and receipt comparisons in the
same call. No canonical hash, stored schema, risk policy, model-cost check,
quote/plan deadline or cache capacity changes.

## Earlier failure detection

The candidate's existing short financial-history gate now additionally publishes
its six completed native lifecycles from a source padded to at least 256 MiB.
Padding is explicitly synthetic diagnostic storage, not authentic market history.
Each of three publications injects 0.6 seconds of private destination work while
proving an exclusive native transaction can proceed. A fresh child must verify
the published accounting and twelve fills. The parent rejects missing or invalid
publication evidence before retained-history recovery and any endurance launch.
Original entry deadlines and the 2:1 native transport-margin gate remain.

Failures now retain publication stage, capture phase/table, attempts, selected
rows/bytes and read/build timings. Host incident extraction uses a bounded
whitelist. This permits the next failed boundary to be diagnosed from stored
evidence instead of rerunning a long session to recover hidden details.

## Sources and behavior relied on

- [SQLite isolation](https://www.sqlite.org/isolation.html): readers see committed
  transactions, and rollback-journal readers can delay writers. Keep one source
  transaction for consistency and release it before private write work.
- [SQLite backup](https://www.sqlite.org/backup.html): an intervening source write
  from another connection can restart incremental backup. Whole-file backup is
  not a bounded cure for an actively changing journal.
- [Python 3.12 sqlite3](https://docs.python.org/3.12/library/sqlite3.html): progress
  handlers interrupt SQLite VM work, not arbitrary Python work. Explicit elapsed
  and memory checks therefore also bound row capture and materialization.
- [Pydantic validation modes](https://docs.pydantic.dev/latest/concepts/validators/#validation-info)
  and [model validation](https://docs.pydantic.dev/latest/concepts/models/#validating-data):
  `ValidationInfo.mode` distinguishes JSON from Python input; Python model
  instances are not recursively revalidated by default. The installed pinned
  Pydantic 2.13.5 regressions exercise both paths and unchecked nested copies.

## Validation and limits

Validation results and the implementing-agent review are recorded in
[the validation receipt](PAPER_PUBLISHER_REPAIR_VALIDATION_20261215.json).
The affected suite passes 665 checks with one UID-mapping skip; 81 additional
Scope/Swing/replay checks pass, including twenty checks repeated after test-only
lint corrections. That is 726 distinct passing checks and one distinct skip.

The final combined fixture passes in 78.42 seconds: six native round trips,
twelve fills, 66 model calls, 72/72 decision slots, verified flat accounting and
unchanged-file cold checkpoint verification. Its source is 284,676,096 bytes with
explicit synthetic padding; the display is 19,288,064 bytes. Three publications
finish in 0.826–0.929 seconds, each including the injected 0.6-second private delay,
with no capture retries. Selected-row read measurements are 0.009–0.013 seconds;
these exclude initial checkpoint acquisition and are not whole-lock-duration
measurements. All three exclusive-writer probes pass. The new parent gate accepts
the complete receipt, including a fresh verified reader.

Three separate fresh processes reproduce the complete original accounting view
from the retained earlier fixture in 1.665–1.850 seconds, below the unchanged
two-second bound: twelve fills, 69 cost records and known cost `1.00132`. This
small local sample has limited deadline headroom and does not establish host
performance. A proposed primitive-hash formatting change measured slower and was
fully reverted; the final implementation retains original canonical hashes.

The deterministic slow-destination regression failed against the original
implementation and passed with the source released. Initial fixture failures,
local scratch-storage exhaustion and the cold-reader failure remain in the record;
they are not counted as successful runs. Generated local test files were archived
with verified file hashes before reclaiming scratch space. No server evidence or
account was removed.

The installed local package uses pinned dependencies and isolated Python with
network disabled. Loaded timing work uses two CPU affinities. These checks are
not the Docker host's 2-CPU/2-GiB qualification, a full continuous session,
authentic-provider validation or a reliability percentile. Both source changes
and the expanded harness require a new image and fresh host qualification.
The old candidate's bounded passes remain historical under their exact bytes.
