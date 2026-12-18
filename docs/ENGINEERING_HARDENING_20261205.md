# Trade-Bot hardening review — December 5, 2026

Reviewed baseline: `5c98833377436feb58e37510a8a6667c713d6d0a`, on
`slice2/robinhood-read-shadow`. This is a code and retained-evidence review by the
implementing assistant, not an independent audit or a new server observation.
The user requested a general review after repeated host failures. This supersedes
the recommendation to immediately launch another candidate check.

## Conclusion and changed approach

The bot has substantial accounting, admission and recovery safeguards, but it is
not a completed, qualified daily PAPER product. Many focused tests passing did
not establish a dependable connected session. The earlier telemetry separation
removed diagnostic work from financial transactions; it did **not** make the
remaining financial work independent of retained history. Another local speedup
or longer timeout cannot close that design obligation.

The selected next engineering task is the financial-history boundary: define a
bounded working ledger and verified historical checkpoints, preserving every
active accounting/recovery consumer. Retain one execution owner and SQLite;
do not add services, another cache layer or a permanently warm acceptance worker.
This is a design/implementation task, not permission to skip integrity checks.
The present all-history verification stays in place until its replacement proves
equivalent behavior under tamper, rollback, unknown acceptance and crash tests.
If the same before-every-write historical-integrity guarantee cannot be preserved
with bounded work, document that incompatibility explicitly instead of silently
weakening it. More hardware can improve a measured bound but cannot eliminate
history-dependent work.

## Findings

| Priority | Finding and evidence | Disposition |
| --- | --- | --- |
| Blocking | `ExecutionJournal.write` calls `restore.begin_fenced_write`, then `restore.advance`; `restore._scan` reads retained `execution_*` tables. The journal also permits up to 10 seconds of SQLite lock waiting. Several such operations share an entry's original quote lifetime. The earlier host second-entry attempt had only 0.619458 seconds remaining for native acceptance. | Open architecture/capacity blocker. The read-only stock screening repair removes redundant writes but does not bound retained-history work. No further cache or blanket timeout patch is selected. |
| Blocking | `paper-soak-host.start(profile='duration')` raises `DURATION_PROMOTION_GATE_NOT_IMPLEMENTED`; `paper-release` rejects deployment with `FULL_RELEASE_QUALIFICATION_NOT_IMPLEMENTED`. | These are unfinished implementation, not merely waiting for a passing test. Keep the refusal until prerequisites, active lifecycle coverage, artifact/configuration identity and terminal verification are wired into promotion. |
| High | Supplied connected evidence includes provider CONNECT failures; later successful catalog/schema reads explicitly say `trading_ready=false`. Synthetic market delivery does not exercise the authenticated provider. | Open. Pinned MCP 2.3.0, HTTPX2 2.13.1 and existing restart-refresh tests were reviewed. No new provider call or claim of sustained feed availability was made. Fresh input coverage/latency remains a separate acceptance step. |
| High | Shared subprocess cleanup drained stdout only and stopped signalling an owned process group once its leader exited. | Fixed. A real fork/pipe regression reproduced a cleanup stall; a separate stderr-backpressure regression reproduced cleanup returning with unread data. Both failed before repair. These defects are not established causes of the supplied preparation/entry failures. |
| High | OAuth replacement was atomic but did not sync the new token file and containing directory before reporting success. | Fixed for the existing POSIX credential directory: private mode, file flush/fsync, replacement, directory fsync. File-sync and replace failures retain the old file; a directory-sync failure reports uncertainty while preserving the newly installed file. No invented rollback to an invalidated refresh token. |
| Medium | Continuous lifecycle results discarded `ComponentFailure.details`; the outer phase checker rejected the exit code before surfacing the phase's failure record. The operator had to extract another file manually. | Fixed. Component and shutdown causes survive; status includes a bounded, sanitized phase failure with component, class, application frames and recognized SQLite codes. Raw exception text and arbitrary paths are excluded from the added status fields. |
| Medium | Two mocked dashboard switch tests failed under a non-root development user before reaching their intended second-review behavior; three related CLI checks were skipped. | Fixed the fake host identity/lock fixture, added explicit non-root and foreign-lock rejection tests. Actual root-owned filesystem tests remain separately skipped here. Production permission checks were not relaxed. A launcher assertion also mistook `resume` inside a temporary path for an action; it now checks exact command arguments. |
| Medium | A parent-crash fixture imported `tests` from its child process, so it failed outside the checkout before testing the installed application. | Fixed by passing the synthetic packet as serialized input. The child now imports only application modules; native orphan/recovery assertions remain. |
| Open | Strategy input feasibility/economics, UI acceptance and complete connected-day operation remain distinct from engine correctness. | No profitability, browser acceptance, deployment, account migration or daily resume is claimed. Existing HOLD/rejection behavior stays valid. |

## Review scope and limits

Static checks covered application and script Python files. Manual inspection
followed the current connected path through `connected_runtime`,
`continuous_feed`, `scope_refresh`, `read_capture`, `read_worker`, Robinhood
client/auth, `entry_coordination`, portfolio execution/protection, journal/restore,
dashboard publication and release/candidate helpers. Existing retained host
evidence supplied the incident timelines and resource observations.

The selected installed-package regression set spans 58 test files: data/schema
handling, SDK refresh behavior, ownership/startup, concurrent feed/publication,
entry and native-process failures, protection, portfolio cash/loss/capacity,
restore/tamper/recovery, and candidate/release boundaries. Results and exclusions
are recorded in [the validation record](ENGINEERING_HARDENING_VALIDATION_20261205.json):
**1,088 final passing outcomes, 12 root-owned filesystem checks skipped, no
unresolved failures/errors**, across 1,100 unique cases. All 343 installed
application files/resources match the reviewed source, and all 60 runtime pins
match. These are correctness checks, not host latency or reliability statistics.
The first broad pass was stopped after a cancellation test exposed a wrapper
compatibility issue in the cleanup change. The default cleanup call shape was
restored, that regression was checked, and the corrected installed build was
rerun with per-test progress records and fail-fast behavior. The initial pass is
not counted as completed validation. A subsequent fail-fast pass completed 300
checks and 12 skips before exposing the installed crash-fixture import issue.
After repairing that test, only the failed and unrun checks continued; completed
results on the same application manifest were retained. All intermediate failures
and final outcomes remain in the validation record.

There were no provider requests, paid model calls, real orders, Docker host
acceptance checks or endurance runs in this review.

The full-tree undefined-name/syntax scan passed. The wider selected lint scan
reported 25 findings, mostly unused imports, blocking filesystem calls, and
exception chaining. These were triaged rather than automatically rewritten.
The reported loop closure in `ContinuousFeed.run` is awaited through
`ConnectedScopeRefresh.collect` before advancing the loop; no escaped closure
was found in that path. An AST scan found no `await` inside an explicit `.write()`
context in application Python. That narrow scan is not proof that synchronous
database work cannot block the event loop. No repository GitHub Actions workflow
was present; external CI availability was not established.

## Why these fixes, and what remains bounded

The cleanup repair reuses the existing ownership model. It streams and discards
remaining output instead of accumulating it, lets the existing diagnostic reader
finish, then drains after parser failure/cancellation. The caller still receives
its timeout, cancellation or protocol failure; cleanup does not convert an
uncertain attempt to a rejected order or replay it. It retains TERM/KILL escalation,
reaping and repeated-cancellation shielding. It assumes the fixed worker and its
descendants remain in their owned process group; this is not arbitrary-process
containment. Container isolation remains a separate requirement.

OAuth durability adds sync work only when credentials are written, not to every
quote or financial transaction. Sync errors are propagated. These tests verify
system-call ordering, data preservation and error handling; they are not a physical
power-loss test and cannot remove the provider/local persistence gap if a token
rotates remotely before it can be saved locally.

Failure projection is bounded to 512 KiB of source evidence, eight component rows
per failure list and eight validated application frames per component. Missing,
malformed, overlarge and excessively nested JSON cannot mask the original phase
failure. Passing status, expected exit codes and qualification rules are unchanged.

## Official guidance used

- [Python 3.12 subprocesses](https://docs.python.org/3.12/library/asyncio-subprocess.html):
  waiting with unread pipes can deadlock; `communicate` drains both pipes but
  buffers output. The repair uses bounded streaming because output is untrusted.
- [Python 3.12 cancellation/timeouts](https://docs.python.org/3.12/library/asyncio-task.html):
  `wait_for` waits for cancellation to finish and can exceed its nominal timeout.
  A timeout value alone is not a hard process/resource boundary; cleanup must
  actually finish before ownership is released.
- [Python flush/fsync](https://docs.python.org/3.12/library/os.html#os.fsync) and
  [Linux fsync](https://man7.org/linux/man-pages/man2/fsync.2.html): buffered file
  contents must be flushed before fsync, and syncing a file does not also sync its
  directory entry. Atomic replacement and durable persistence are separate.
- [SQLite transactions](https://www.sqlite.org/lang_transaction.html) and
  [attached-database atomicity](https://www.sqlite.org/lang_attach.html): there is
  one writer; the current disk-backed journal/authority transaction depends on
  rollback-journal atomicity. A casual WAL change would change the crash guarantee.

The actual integration and failure cases were inspected; documentation is not
treated as evidence that the provider, filesystem or host passed an operational test.

## Work order recorded at review time

The user subsequently approved [DELIVERY_PLAN.md](DELIVERY_PLAN.md) as the
authoritative sequence: authentic provider readiness now proceeds alongside the
financial-history work, and the first connected PAPER release qualifies one
existing strategy before evaluation and a separately reviewed approximately $200
live pilot. The original review sequence below is retained as history, not a
competing work order. Follow the approved plan and its evidence-based change rule.

1. Complete the bounded financial-state/history design and its consumer map. Prove
   migration/recovery equivalence on copies before touching the original account.
   Specify the supported retained workload and latency budget before benchmarking.
2. Demonstrate original-deadline entry, independent protective exit and uncertain
   acceptance recovery at that workload with report/publication activity. Reuse
   immutable artifacts and record failures and elapsed time; do not infer tail
   reliability from three fresh accounts.
3. Finish the duration/full-release gate implementation. It must consume the
   exact artifact's supported-history and lifecycle evidence, not rebuild or
   reinterpret an old pass. Duration then tests accumulation, not basic entry.
4. Establish actual provider freshness and each enrolled strategy's required
   inputs, then complete the retained-account handoff, UI checks and connected
   PAPER acceptance. Keep current bankroll, model budgets and risk enrollment.

No new operator launch is requested by this change. If an earlier diagnostic is
already running, preserve its evidence; this review does not stop or relabel it.
The latest supplied server result remains the `616d998` preparation timeout.

## Separate review of the completed diff

The implementing assistant reviewed correctness, complexity, concurrency,
accounting/recovery, performance and observability after implementation. Changes
do not alter strategy selection, financial schema, quote/plan clocks, capital,
loss limits, model budgets, unresolved-order reservations or LIVE authority.
The main concurrency concern was two readers competing for stderr; caller-owned
diagnostic tasks are now explicitly passed to cleanup and tested both succeeding
and failing. The main durability concern was falsely rolling back after replacement;
the new code retains the new file and raises when directory sync fails. The
status projection does not grant any new promotion authority.
