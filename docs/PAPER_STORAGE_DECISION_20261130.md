# PAPER storage decision — November 30, 2026

Status: **architecture direction selected; opt-in migration/writer/report code
implemented, not host-qualified or deployed**. Initial reviewed source was
`b47447c7d5475cd3d5463cf1f7cfdc4c7921fb46`.
[Implementation and fault evidence](PAPER_TELEMETRY_IMPLEMENTATION_20261130.md) updates
the delivery state; the prototype measurements below remain historical evidence.
[Terminal timing sealing and re-verification](PAPER_TERMINAL_EVIDENCE_20261130.md)
are also implemented. The [offline artifact handoff](PAPER_QUALIFICATION_HANDOFF_20261130.md)
now consumes that API; host attestation and production promotion remain open.
This closes the choice of the next repair, not the complete execution architecture
or the failed connected session. The review is by the implementing assistant.

## Decision and evidence

Separate non-authoritative runtime timing telemetry from the financially
authoritative SQLite journal. Keep original quote/plan deadlines, durable
reservation before native handoff, single ownership, unknown-outcome recovery,
paid-model costs, cash/quantity conservation and rollback detection unchanged.
Do not add another cache layer, prewarm a stateful child or switch databases as
the next repair. Do not exempt existing v1 rows from verification in place.

The failed `9c8161e` duration opening had only 1.309 seconds left for native
acceptance and no recorded memory-limit event. The supplied profiling attributed
4.689 owner-thread CPU seconds to restore work in a 7.893-second pre-review window.
The old soak seeded 112 MiB of timing records into `execution_runtime_timings`.
The current `ExecutionJournal.write` checks every `execution_*` table before a
mutation and hashes again before commit. `restore_transaction.TimingSnapshot`
reduces one scan, but retains a full precheck and additional tracking/fallback paths.
The timing table therefore competes directly with the original acceptance deadline.

The [finite local comparison](PAPER_STORAGE_BOUNDARY_20261130.json) compares that
current code against a disposable prototype retaining timing rows in a separate
SQLite file. It uses an actual synthetic option entry/exit to generate order,
fill, fee, event and snapshot rows; financial volume is held constant. Both arms
use the same canonical v1 financial integrity implementation. Five state updates
are measured at each diagnostic volume; total time includes the alternative's
separate diagnostic append/commit.

| Diagnostic padding | Current owner update median | Detached owner update median | Detached total including append |
| --- | --- | --- | --- |
| 0 MiB | 5.72 ms | 4.93 ms | 6.03 ms |
| 112 MiB / 30,006 rows | 317.90 ms | 6.49 ms | 7.71 ms |
| 256 MiB / 68,584 rows | 1,364.11 ms | 5.17 ms | 6.37 ms |

All six cases completed, with five updates each. Every case independently verified
the canonical v1 fence, retained row count and paired financial contents (excluding
only each copy's authority identity/binding event). The larger case exceeds the
old 160-MiB timing-snapshot/cache bounds; retaining the current implementation as
the comparison avoids comparing only against a deliberately slow strawman.

This demonstrates removal of **diagnostic-volume dependence in this storage
experiment**. It does not bound growing financial history or prove an entry
deadline, p95/p99, concurrent publication, crash recovery, host memory or provider
operation. Local Python is 3.12.14, SQLite 3.53.1, two-CPU affinity; it is not the
operator's Docker artifact. The genuine financial fixture is small (two orders,
two fills, three venue snapshots). No financial scaling claim follows from it.

Harness setup initially needed the repository import path and both files of the
stopped fixture's restore pair. A later attempt completed four cases then hit
SQLITE_FULL on the local workspace. Those attempts and their resolutions are
recorded. The final protocol seeds telemetry directly into its intended store,
retains result receipts and releases only regenerated disposable databases between
cases. All six cases were rerun under that protocol. No operator evidence was
deleted. This is a bounded mechanism experiment, not repeated attempts to qualify
the same failed entry.

## Source/consumer boundary

| Data | Actual consumers inspected | Decision |
| --- | --- | --- |
| `execution_runtime_timings` | `app/execution/timing_journal.py`; `app/options/runtime_timing.py`; `scripts/paper-session-report.py:runtime_timing_evidence`; `app/mixed/dashboard_snapshot.py:copy_display_tables`; restore optimization and schema allowlist | Separate telemetry. No strategy, reservation, admission, protection or recovery reads of these rows were found in the current app. Reports and qualification must explicitly account for missing or unauthenticated traces. |
| `execution_orders`, `execution_fills`, receipts, current controls, portfolio orders | `app/options/engine.py`; `app/mixed/portfolio_execution.py`; `app/mixed/portfolio_store.py` | Keep authoritative. Includes terminal order identity and fills needed for replay/idempotence; not just currently held positions. |
| Model calls, costs, loss state, commands, retired keys | `app/execution/economics.py`; `app/mixed/paid_costs.py`; `app/options/loss_control.py`; operator/recovery code | Keep authoritative. Paid usage, settled/unsettled calls, key revocation and spending limits survive crashes. |
| Events and opportunities/decisions | `app/execution/cycle_recovery.py`; `app/options/entry_lineage.py`; `app/mixed/selection.py`; `app/mixed/position.py`; `app/mixed/paid_costs.py` | **Do not classify as disposable logs.** They supply source identity, model reconciliation, original entry lineage and management evidence. |
| Feed receipts, runtime slots and original strategy inputs | `app/mixed/runtime.py`; `app/options/runtime.py`; Scope/Swing readers | Keep authoritative until an explicit equivalence proof identifies replaceable material. Sequence identities, interrupted work and original-source evidence matter. |
| Display projection/report copies | `app/mixed/dashboard_snapshot.py`; session report readers | Derived views, not execution authority. Join verified ledger commitments to bounded telemetry without copying all diagnostics into every financial snapshot. |

This is a scoped consumer review, not a proof that every retained financial table
can be bounded today. In particular, old event, receipt and opportunity rows cannot
be dropped merely because a position closed. The next financial scaling decision
needs a declared retained-history envelope and consumer-equivalent checkpoints.
It does not justify postponing the isolated telemetry repair.

## Rejected alternatives

- **Capacity alone:** the approved resized host and 2-CPU/2-GiB worker allowance
  address demonstrated headroom problems. The current storage cost still grows
  with irrelevant telemetry; latest entry failure was not an observed OOM.
- **More hash/row/transaction caches:** current caches are already the comparison.
  They preserve all-history scanning, memory retention and invalidation machinery.
  Removing irrelevant work is preferable to another larger cache.
- **Skip verification using revision or data_version:** a revision does not detect
  same-revision edits. SQLite data_version is connection-local and only meaningful
  across observations on that same connection; `ExecutionJournal.write` opens a
  new connection each time. It is not an authentication or rollback guarantee.
- **Async financial commits, generic event-log compaction or WAL:** financial
  reservation must commit before handoff. Existing history has active recovery
  consumers. WAL changes the attached journal/authority crash-atomicity guarantee.
- **Keep a native child warm:** may reduce startup variance later, but adds lease,
  restart and isolation obligations while leaving owner history hashing intact.

## Implementation contract

1. **Explicit version boundary.** The opt-in format uses a versioned telemetry binding
   and separate diagnostic store. Existing v1 owners continue exact old verification
   until an explicit, stopped-owner migration passes. Old code must reject the new
   schema/authority version; never silently reopen it without telemetry support.
   Do not weaken v1 digest equality or change original source timestamps. New owners
   also remain v1 by default in this candidate; qualification must explicitly migrate
   its disposable fixture. Automatic activation awaits terminal/promotion evidence.
2. **Migration preserves evidence.** Verify the complete old journal and independent
   authority first. Under the existing exclusive owner lease, attach a newly reserved
   diagnostic file alongside journal and authority, verify the old fence again,
   copy/hash the diagnostic rows and install the versioned binding in **one**
   disk-backed DELETE/FULL transaction. SQLite's documented multi-file atomicity
   avoids a custom two-step archive/install recovery protocol. The retained prefix
   is protected from ordinary update/delete and its manifest is financially bound.
   A crash before commit leaves the old pair; an unreferenced file is not adoption
   authority and retries refuse to overwrite it. This refines the initial staged
   archive proposal using the existing attached-transaction mechanism. A committed
   migration must not reset account, owner generation,
   protective latches, unknown attempts, paid usage or original lineage.
3. **Diagnostic failure is not financial failure.** Use a bounded queue and separate
   writer. Every trace carries owner identity/generation, slot/model source key,
   original clocks and storage version. Loss, overflow, unfinished records, identity
   mismatch or failed writes are visible evidence gaps. They cannot roll back a
   valid financial commit, authorize an order or stop valid protection.
4. **Qualification still requires trustworthy diagnostics.** Reports derive their
   denominator from committed slots/model calls in the financial journal. A terminal
   proof binds immutable telemetry content and ledger/artifact identities, including
   completeness and failures; changing/removing telemetry invalidates that proof.
   Running snapshots are observations, not qualification receipts. Historical v1
   reports stay readable without relabeling their integrity or clocks.
5. **Keep financial atomicity.** Journal and independent authority retain their
   disk-backed rollback-journal transaction. Telemetry is deliberately outside that
   atomic financial commit; do not pretend a second diagnostic commit is atomic
   with it. A missing post-commit trace remains missing, not a rollback or invented
   completion. Remove the TEMP timing-trigger/cache machinery only once v1
   compatibility and the new write/read boundary are covered.
6. **Bound the remaining work before promotion.** The repair is not accepted solely
   because the empty-telemetry comparison is fast. Exercise varied financial,
   model, feed and strategy history, repeat full lifecycles in one owner, and
   measure original source-to-acceptance margin, protection and publisher/report
   contention on the same immutable image at the declared 2-CPU/2-GiB allowance.
   Size for legitimate demand; retained-history growth remains an explicit limit.

Required regressions: v1 same-revision tamper and journal-only rollback refusal;
unchanged cash/positions/orders/unknown outcomes/charges across migration; interrupted
migration before and after the atomic switch; stale or foreign telemetry identity;
missing/unfinished diagnostics and queue overflow; diagnostic disk-full while
protecting a held position; downgrade refusal; current and historical report
coverage; legitimate HOLD/expired input; lost acknowledgment and exact recovery.
These are implementation obligations, not assertions that the prototype passed them.
The linked implementation record identifies completed checks and the remaining
terminal-proof integration, loaded-history and host qualification boundaries.

The independent authority's existing threat model detects journal-only restore
while the authority survives. It does not resist restoring both files together or
a hostile filesystem administrator. Separation must not claim stronger security.
Financial same-revision tampering remains fail-closed. Altered diagnostics instead
invalidate diagnostic/audit evidence; that distinction is explicit and versioned.

## Official documentation checked

- [SQLite transactions](https://www.sqlite.org/lang_transaction.html): one concurrent
  writer and BEGIN IMMEDIATE behavior support serialized journal/authority mutation.
- [ATTACH](https://www.sqlite.org/lang_attach.html): cross-file crash atomicity
  requires the documented main-database/journal conditions; main must not be
  `:memory:` and WAL cannot be substituted for the existing rollback-journal pair.
- [PRAGMA data_version](https://www.sqlite.org/pragma.html#pragma_data_version):
  same-connection change observation is not a reusable cross-connection fence.
- [Python 3.12 SQLite backup](https://docs.python.org/3.12/library/sqlite3.html#sqlite3.Connection.backup):
  backup copies one database, not an atomic pair of independent backups. This
  experiment closes the fixture owner before copying both files. Production
  migration must enforce the stronger ownership/transaction steps above.

The documented semantics were matched to the current code, not used to infer
operator-host behavior. No database replacement or new external service is chosen.

## Verification and separate diff review

The implementing assistant separately reviewed the source/decision diff for
boundary correctness, ownership, history consumers, migration atomicity, downgrade,
diagnostic gaps and the scope of performance claims. The prototype accepts only a
new output directory, refuses network-enabled execution, closes the fixture owner
before copying its journal/authority pair and deletes only its generated case
databases. The final experiment completed six cases/30 state updates; earlier
harness failures remain in its receipt. No app/runtime code changed in that
prototype step; the linked subsequent implementation has its own verification.

Ruff, Python parsing, receipt/data consistency, local links and `git diff --check`
pass. The probe's import order was normalized after measurement; executed and
checked-in hashes are retained, and all non-import AST nodes are identical. The
remaining source-of-truth product contract is unchanged. The operator block passed
shell syntax and a stubbed unhealthy-result extraction, including output limits
and exclusion of configuration/environment fields. Its health semantics were also
read at the exact installed `2d538b7` release. This is not independent human review
or a claim that a host health check, migration or repaired lifecycle has run.
