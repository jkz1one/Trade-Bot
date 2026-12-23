# Accumulated-entry deadline repair

## Confirmed failure and bounded investigation

The stopped host duration used runtime `e88cb0623529d3f106744de66681f5a852e833fa`
and image `sha256:905a55cccd0b23936a87c62c35c611f2e450686f653da120839082e9e5f77334`.
After four round trips, fifth entry `degen:5977368:portfolio:0` recorded
`ATTEMPT_UNCERTAIN`, `FixtureProcessTimeout`, and an UNKNOWN order. The original
five-second plan had **0.115401 seconds** left at native spawn. Settlement consumed
**2.818087 seconds**, including admission of **1.353556 seconds**; transport failed
after **0.166970 seconds**. Only imports were recorded by the child. The budget
was exhausted; this does not establish that the order was never accepted.
Successful snapshots measured a different path. The stopped run remains failed.

A local profile found 93 original-approval replays across 11 history reads in the
fifth entry's settlement transaction, costing 1.662026 seconds with profiling
on. Its intentional stop was caught by the runtime, so the enclosing test failed;
retain it as a profiling experiment, not session acceptance. The same six-entry
fixture with real elapsed entry clocks reproduced an UNKNOWN on old code at the
sixth entry, after five round trips: 115 replays, 0.070835 seconds left at spawn.
The former one-microsecond-per-clock-call test did not exercise this deadline.

Two narrower repairs were rejected before publication. Settlement-only reuse
completed six local round trips, but the sixth entry's 1.134490-second budget was
less than twice its 0.640710-second transport. Adding screening-transaction reuse
improved the fifth entry to 2.471505 seconds remaining, but the next run still
failed on the sixth: 0.392713 seconds remaining, ten filled orders and one UNKNOWN.
A preceding local attempt was interrupted by an execution-environment restart
after two round trips; it has no terminal proof and is not a completed run.

Read-only profiling of that retained owner found warm history calls still spent
0.324–0.344 seconds replaying eleven approvals, out of 0.378–0.380 seconds overall
(profiler overhead included). The paid-cost cache held all 61 charges in 7,812,101
bytes, and approval proof inputs occupied about 1.78 MiB. Pure stock-source
scanning was about 0.035 seconds after calendar imports. Separate transactions
were repeating the same successful original validations; neither cache capacity
nor the stock setup algorithm explained the remaining cost.

## Selected implementation and alternatives

Reuse successful **original approval validation against exact stored inputs** in
one bounded cache per engine instance. This replaces the experimental scope
mechanism and its two special call sites. Every history call still rereads current
SQL order and reservation/attempt events. The key contains the complete raw values,
policy and owner identities. Changed input forces the unchanged full replay body.
Only a successful proof is retained; a hit parses a fresh intent. No history,
projection, balance, current admission or mutable Pydantic model is cached.

Current fills, reservations, costs, limits, loss recognition and admission are
rebuilt from the current transaction. Successful original facts can survive a
commit or rollback because reuse requires identical evidence, not a remembered
transaction result. An 8 MiB retained-input budget uses LRU eviction; oversized
proofs take the full path. New/cold engine objects start empty. Existing restore
fences, native owner lease and commit protocol are unchanged.

| Alternative | Decision |
| --- | --- |
| Repeat original proof only once per transaction | Rejected by the two local experiments above; separate transactions still exhaust the entry budget. |
| Bounded pure-validation cache on one engine | Selected: exact evidence comparison, no mutable financial state, one centralized implementation. This extends the established paid-cost proof pattern without enlarging its allowance. |
| Permanent ledger/checkpoint redesign | Deferred: requires a new migration and recovery contract. The selected repair changes no stored schema or financial authority. |
| Pass one current history/projection through selection and authorization | Deferred: charges, reservations and attempts can change between phases; a shared view could hide current state. |
| Prewarm the native child or increase host capacity | Reassess only if owner-side repair lacks measured headroom. Child reuse adds lifecycle complexity; extra cores do not remove serial repeated proof work. |
| Extend the original plan, drop history, ignore UNKNOWN or lower the timing gate | Rejected: changes the execution contract or conceals missing acceptance. |

The cache bounds retained proof memory, not total engine memory or the cost of
unlimited history. Full current-state reconstruction still grows with workload.
The declared host envelope remains 2 CPU/2 GiB; local affinity alone cannot qualify
it. A complete sustained session on the new immutable image is still required.

## Dependency behavior and completed diff review

Review is by the implementing agent, separately from implementation, not an
independent audit. The original replay body and its admission, intent, quantity,
paid ceiling, event/time and attempted-order checks are unchanged. All inputs it
uses are in the exact key; no digest-only match or cached model is accepted.
Failed validation is not stored. A changed policy, identity, raw row or event set
must miss. Returned-model mutation cannot alter a retained proof.

Python 3.12.16's [Lock contract](https://docs.python.org/3.12/library/threading.html#lock-objects)
is used around cache lookup, eviction and byte accounting. Validation occurs
outside the lock; simultaneous misses can duplicate valid work, not grant authority.
Lazy concurrent creation can lose reuse but cannot share different engine caches.
[SQLite transaction behavior](https://www.sqlite.org/lang_transaction.html)
means each reader sees its own snapshot. The implementation always reads those
values anew; it never substitutes a different connection's current accounting.
The installed pins include Pydantic 2.13.5/core 2.46.5; fresh validation from raw
intent JSON remains in the hit path, and cold engines repeat full original proofs.

Mutation, rollback, separate-engine, concurrent-reader, changed-policy, native
attempt, memory-eviction and current-limit checks exercise these boundaries.
Native recovery/control tests cover paid charges, UNKNOWN reservations and
protective exits. A corrected test bound uses the measured size of one proof;
its initial fixed 50,000-byte assumption fit both fixtures and failed that test.
A separate test invocation initially failed collection without the fixture
namespace; the corrected runner uses the existing isolated fixture-import helper.
Both harness errors remain recorded rather than being counted as runtime passes.

## Early qualification gate

Every new candidate now runs six same-owner native entry/exit lifecycles before
retained-flat-history setup. All 72 decision slots, 66 model charges, twelve fills,
flat accounting and cold restore must agree. Each of six native accepts must have
at least twice its measured transport time remaining at spawn. Synthetic jumps
occur only between fixture deliveries; selection through acceptance consumes real
elapsed time against original deadlines. This is not six-hour duration evidence.

The manifest binds the exact test files in the image and the installed application
identity. Failed checks retain their native files and log, and stop the worker.
Older receipts remain attached to their old contract and image. The extra
600-second outer bound covers this separate check; original plan/quote deadlines
and existing prepare/trade/recovery bounds are unchanged. New application bytes
require a new immutable host image; the sole operator action belongs in
`PAPER_NEXT_SESSION.md`. Production-image, migration, authentic-provider operation
and connected PAPER remain pending until their own gates complete.

## Final installed result and limits

The [validation record](PAPER_ENTRY_DEADLINE_VALIDATION_20261214.json) retains source
and receipt hashes, all rejected variants and the execution-environment interruption.
The final installed application passes **303 targeted checks** with no failures or
skips. After final controller/observation changes, **181 overlapping helper checks**
pass. Counts are separate executions, not 484 distinct tests. Ruff and diff checks
also pass. Review is by the implementing agent.

The final two-CPU-affinity native check completed **six round trips in 113.26 seconds**,
with twelve FILLED orders, 66 paid model calls, all 72 decision slots evaluated,
flat accounting after reopening, and unchanged-file cold checkpoint verification.
The expected post-reopen operator-review halt remains set.

| Entry | Settlement seconds | Remaining at spawn | Native transport seconds |
| --- | ---: | ---: | ---: |
| 1 | 0.330204 | 4.537287 | 0.576750 |
| 2 | 0.529147 | 4.218381 | 0.502489 |
| 3 | 0.798606 | 3.850274 | 0.533935 |
| 4 | 1.050814 | 3.466598 | 0.712732 |
| 5 | 1.752767 | 2.653961 | 0.563054 |
| 6 | 1.413907 | 2.821039 | 0.556684 |

Every entry exceeds the existing 2:1 budget-to-transport requirement; the minimum
observed ratio is 4.71. This is one passing local six-entry session, not a reliability
percentile or host performance estimate. No Docker resource-limit claim is made.

Final receipt review found its initial `decision_slots` field counted all 78 retained
rows, including six pre-session skipped slots. The original native test already
verified the 72-slot window. Observation now uses that existing strategy-and-slot
coverage function and retains all-row count separately. The original 78-row receipt
is preserved in the validation record. A separate read-only corrected receipt
rechecks the same unchanged native files and passes the final gate. Trading was
not replayed for this counter correction, and the original executed harness identity
is distinguished from the final helper identity. The helper now validates this
short proof before proceeding to expensive CALL/PUT setup.

A new host image is required because the installed application changed. The next
host run includes the full final harness under its own image identity and 2 CPU/2 GiB
container contract. Retained-history recovery, continuous duration, production
image, copy migration, authentic providers and connected PAPER remain unqualified
for this new application until their corresponding receipts pass.
