# Same-owner lifecycle and recovery check — December 2, 2026

Base source: `4a2d07d26b540b3b39a49b3cd5406fe74f1df150`. Development evidence;
not installation authority or a replacement for host qualification.

## Question and bounded decision

The old duration workload had one expected entry, then HOLDs. Three fresh short
accounts also cannot prove that retained financial history, a lost acknowledgment
and reopening an owner preserve money, orders and protection. A current controller
timestamp beside the November 23 report supplies no new execution evidence.

Use the existing portfolio engine, raw market mapper, paid model contract, native
acceptance subprocess, original deadlines and dashboard publisher. In one disposable
owner, produce two complete target-exit round trips, then a third native acceptance
whose response is deliberately lost. Terminate the owner without cleanup, reopen in
a fresh interpreter, reconcile/fill the order exactly once, terminate again while
holding it, and reopen to protect/close it. Repeat-delivery must leave fills, paid
usage and cash unchanged. Recovery must retain the entry halt throughout.

No financial history is fabricated or deleted. The 112-MiB seed remains explicitly
labeled diagnostic padding in the separate timing archive. Measure actual
portfolio-order/model/event/decision counts and order payload bytes as trades add
history. The physical financial database contains reclaimed pages after migration;
an unchanged file length does not mean unchanged logical history.

The market clock advances with real monotonic elapsed time inside each active
segment, including interpreter startup and downtime across the two same-host
process restarts. Only flat, fully resolved idle gaps advance to the next five-minute slot;
each gap is recorded. This makes the development check finite without extending an
entry lease or pretending to observe continuous session coverage. Synthetic target
prices are fixture inputs, not a profitable strategy or changed exit authority.
The driver calls actual runtime ticks/cycles and uses the test activation helper;
it is not the continuous connected controller or its operator resume/start path.

Each trade phase is bounded to 240 seconds, pending-order recovery to 60 seconds,
and held-position protection to 90 seconds. The process tree has two-CPU affinity
and a sampled 2-GiB RSS ceiling. These are not Docker cgroup enforcement. Stop at
the first unexpected result; retain both failed and successful attempts. The two
declared scenarios are CALL/child crash and PUT/lost response. Neither is a latency
percentile or general capacity envelope.

## Alternatives and limits

- A larger host alone cannot demonstrate exactly-once accounting or recovery. The
  approved host resize and future worker allowance remain appropriate, unchanged.
- Another six-hour test would spend time on behavior these short checks can expose.
  Long qualification remains blocked until its separate prerequisites are met.
- Reuse existing fixture/engine APIs instead of creating a replacement execution
  engine or broad retry framework. No production execution code changes in this
  work item; faults are existing fixed local venue modes, with no external calls.

Only new directories outside the checkout are accepted by the runner. It requires
isolated Python, a noneditable installed app matching source, locked runtime
dependencies and a loopback-only network namespace. Code stays outside evidence;
the source/harness fingerprint is checked again after all phases. No real credentials,
deployed account, timer or review hold are touched.

Abrupt owner death intentionally leaves incomplete diagnostic writer health.
Financial recovery must succeed without concealing that gap. This workload never
returns a terminal qualification receipt or promotes an image. The separate
terminal verifier must still refuse incomplete evidence.

## Official behavior used

- [Python 3.12 subprocess](https://docs.python.org/3.12/library/subprocess.html):
  waiting with a timeout does not itself terminate a `Popen` child. The runner
  bounds each phase, terminates its own process group on failure/cancellation and
  waits for exit. Native child failure is an uncertain order outcome, not proof
  that no order was accepted.
- [SQLite atomic commit](https://www.sqlite.org/atomiccommit.html): transactions
  can commit before a process loses its response. Reopen the actual surviving
  financial/authority pair; do not infer rollback from a child exit code or restore
  an earlier copy. This test interrupts after acceptance; it is not a power-loss
  test during SQLite commit.
- [SQLite transactions](https://www.sqlite.org/lang_transaction.html): concurrent
  readers and a single writer have real locking behavior. The normal publisher
  runs concurrently; engine accounting uses its existing verified transactions.

## Results and review

The development attempts exposed five harness integration mistakes before a
complete result: seeding a new owner's not-yet-created diagnostic table, selecting
the legacy rather than portfolio order ledger, polling before the persisted
interval after restart, expecting a fill before reconciliation made the UNKNOWN
order observable, and using a size-limited display reader for the native journal.
Each failed result is retained. The fifth attempt completed the financial workload
but failed its final reporting assertion; a read-only native-observer check found
six fills and verified flat accounting. It remains a failed run. The runner now
uses the actual enrolled schema, production collector pacing, actual tick event
order and explicit native-journal observer mode. No production deadline or guard
was changed to accommodate these mistakes.

Review is by the implementing assistant in a separate completed-diff pass, not an
independent audit. It checks the following concrete boundaries:

| Boundary | Check and limit |
| --- | --- |
| Identity | Noneditable installed application matches all 343 source files; all 60 runtime pins match; source/harness fingerprint checked before and after. No Docker image equivalence claim. |
| Original clocks | Each entry retains source/receipt/approval times and 10-second quote, 20-second account and five-second approval/native limits. Restart uses the same monotonic origin; only fully resolved flat gaps skip time. |
| Uncertain acceptance | Native submit count must increase exactly once before the expected child fault; the retained uncertainty must name `FixtureProcessFailed`, not an unexpected acceptance timeout. Re-dispatch cannot submit again. |
| Held restart | A fresh interpreter must recover identical held position, cash, settled cash, costs and fills before protective target handling. No account copy/reset, halt clearance or new model request. |
| Concurrency and cleanup | Actual publisher runs concurrently. Native children are reaped before deliberate owner death; each owner phase has a bounded parent wait and termination path. A publisher failure fails the workload. |
| Accounting | Independent native observer reconstructs all six fills; three paid model records retain their exact hashes. Repeated delivery must preserve cash, fills and charges. |
| Evidence gaps | Two abruptly stopped diagnostic writers remain visibly unclosed. Financial recovery can pass while terminal qualification remains false. |
| Capacity | Six real portfolio orders and three model records per owner demonstrate modest logical growth, not a supported month-sized history. The 112-MiB seed is diagnostic padding. RSS excludes cgroup page-cache/kernel accounting; local tmpfs is not operator disk. |

Final scenario measurements and focused check results are recorded below and in
[the machine-readable record](PAPER_LOADED_RECOVERY_20261202.json).

| Final declared scenario | Actual wall time | Native result and accounting | Sampled peak tree RSS |
| --- | --- | --- | --- |
| CALL / child crash after durable acceptance | 134.614 s | Three round trips; two abrupt owner restarts; one matched uncertain attempt, none unresolved; verified flat | 447,840,256 bytes |
| PUT / response lost after durable acceptance | 134.874 s | Three round trips; two abrupt owner restarts; one matched uncertain attempt, none unresolved; verified flat | 447,746,048 bytes |

Each scenario retained six portfolio orders and three paid model records, with 51
successful concurrent dashboard publications. There were 81 execution events at
the final in-owner comparison and 82 after context cleanup recorded interruption;
this driver does not claim a normal connected-service shutdown. Exact
held position identity and cash survived reopening. Re-dispatch and duplicate
delivery did not create orders, fills or charges. The halt remained set; the two
unclosed diagnostic writers remained visible. The intentionally faulted native
child exited with 95 for CRASH_AFTER_ACCEPT and 1 for LOST_ACK; other children
were reaped normally. No timeout was accepted as the intended fault.

Both final scenarios used application manifest
`a8ae28aa1ecaa2de1fc3eec0f1b5f36948ba9ce12da5cfad3c7310c3adda1d83`
and source/harness fingerprint
`0626fb718f3ee03744e32ac9411f4b2168552929ae9bc8bea209119f3baf0d3f`.
The local interpreter was Python 3.12.16 with SQLite 3.53.1. The final focused
suite passed all 97 cases in 31.96 seconds; the earlier 97-case run also passed
and is retained, not added to inflate the distinct test count. Static checks on
the new files and scoped checks on the three-line seed change passed. These two
selected scenarios do not establish a latency percentile or a reliable full
session. The five earlier harness failures are included; none is relabeled.

The next decisions remain production-image reuse, a declared supported financial
history envelope, representative host latency and then continuous endurance. No
operator command, deployment, migration or resume is requested here.
