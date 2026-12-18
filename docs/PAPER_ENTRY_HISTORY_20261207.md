# Consolidate financial approval work inside each entry operation

December 7 New York, 2026. Base `dc672116dcf31a30f65f601af31024a10786a056`.
This is a targeted repair under step 1A of [DELIVERY_PLAN.md](DELIVERY_PLAN.md).
The only operator procedure remains [PAPER_NEXT_SESSION.md](PAPER_NEXT_SESSION.md).

## Failure and decision

The prior [loaded CALL](PAPER_LIVE_REPORTING_VALIDATION_20261207.json) completed
two round trips, four fills and 21 published live reads, then failed third-entry
native acceptance with 1.064807 seconds remaining at spawn. It did not reach
either forced recovery. The published-view reporting correction removed the
observed full-copy failure from that trial but did not establish a dependable loop.
The failed account, unresolved attempt and stopped audit remain retained evidence.

The finite profile identified two repeated costs in every history construction:
full event-table scans for each order's approval and attempt, and repeated parsing
of each approval's original financial history before replay. An index addresses
only the scans. Retaining successful replay results across calls would create new
invalidation and recovery obligations. More time or CPU might mask repeated work
but would not remove it. Consolidating work within the current operation is the
smallest change that preserves existing checks without introducing stored state.

## Implementation and invariants

`portfolio_store.history` reads the native order rows, then loads their approval
and attempt events in one query in the caller's current SQLite transaction. Each
order still requires exactly one original approval and the appropriate exact
attempt binding. Duplicate, missing, altered or wrongly timed evidence fails.
The query excludes events belonging to no native order, matching the previous
per-order queries; the separate journal/authority verification remains unchanged.

Each original approval JSON is decoded once. Its complete raw financial history
is validated before the existing accounting and admission calculation. Private
admission helpers receive only that freshly validated history in the same call
stack; public admission and reconstruction entry points retain full parsing.
No successful proof or event list survives the operation. A later read, including
one after a write in the same transaction, reads and validates evidence anew.

The existing decimal precision, history sequence/identity checks, original policy
and venue binding, approval fingerprint, quantity/price/debit ceiling, status and
reservation checks, and all native acceptance deadlines remain. There is no
schema, migration, cache, worker reuse, dependency, capital, strategy or risk change.
Financial reconstruction still grows with retained order history; this correction
does not claim constant cost or supported full-day history capacity.

The candidate helper now accepts an explicit `--storage-profile row-checkpoint-v1`,
retains that selection, passes it to recovery, and checks that the recovery receipt
matches before continuing and on later successful status reads. Older omitted
profiles retain their original scope. Unknown or substituted profiles cannot pass.
This prevents a future host test silently exercising the older storage path.

## Checks and experiment contract

Focused regressions cover two real prepared orders, one current event read,
same-transaction evidence changes, duplicate/missing/modified approval and attempt
records, and invalid history passed through Pydantic model instances. The latter
ensure private reuse has not weakened the public trust boundary.

The finite comparison uses the retained failed account read-only, the old
noneditable application and the proposed source, each with three warmups and seven
measured reads on two CPUs. Both produce the same exact history and projection
hashes. Median history-read time changes from 0.073315 to 0.050940 seconds (30.5%).
This is a small local comparison, not an end-to-end deadline or host capacity claim.
The original unknown attempt remains unknown; cash remains 1057.40 with no position.
The original installed package was then replaced by a noneditable install of the
candidate and all 346 application files and 60 runtime pins were checked.

The discriminating loaded experiment is one CALL/CRASH_AFTER_ACCEPT and one
PUT/LOST_ACK on the same installed application. Each retains 2,500 native inputs
per table and 10,000 added flat snapshots, then runs three real-time five-minute
entry cycles, abrupt accept/held-owner crashes, protective recovery, live published
reads, a mandatory full stopped report and full cold integrity verification.
Budgets stay 900 seconds for preparation, 720 for trading, 75 for recovery and 90
for protection including the terminal report. Failure stops that case and is
retained; unchanged retries are not authorized by this experiment. Passes require
six fills/submits, three model charges, exact final flat accounting and verified
unchanged journal/authority files. The experiment decides whether the repair is
ready for the corresponding new-image host check, not duration or deployment.

Current measured results are recorded in
[PAPER_ENTRY_HISTORY_VALIDATION_20261207.json](PAPER_ENTRY_HISTORY_VALIDATION_20261207.json).
Local Python 3.12.16, tmpfs and sampled process-tree memory are not Docker's pinned
Python 3.12.15, host disk or cgroup qualification. No provider/model call or live
broker action is made. A changed application requires a newly built matching
image; the earlier host image cannot inherit this repair's results.

## Completed local recovery results

Implementation commit `fd360222adbe05d5ac6fbfc3aebccf1a749efdae` passes both
loaded cases, one attempt per case. There were no retries of this candidate.
All 668 installed regression checks and 58 candidate-helper checks pass. Earlier
failed trials remain separate evidence and are not counted as successes.

| Case | Prepare seconds | Trade seconds | Recovery seconds | Protection/audit seconds | Trade live reads |
| --- | ---: | ---: | ---: | ---: | ---: |
| CALL | 444.24 | 619.65 | 17.10 | 36.68 | 20 |
| PUT | 445.04 | 619.96 | 16.86 | 36.94 | 20 |

Each case completes three round trips, exactly six fills/submits and three
synthetic model charges, ending with no position or unresolved order. The forced
acceptance crash and subsequent held-owner crash both reach their required exit
codes; recovery preserves the account and exits the held position without replay.
Both mandatory full stopped audits pass and both independent cold restores verify
the unchanged native journal/authority pair. Application and complete harness
hashes match across the cases and remain unchanged through execution.

This is the new local evidence needed to proceed to a host check on a newly built
matching image. It does not supersede the earlier host failure with a host pass.
The sole current action builds once, selects the explicit checkpoint profile,
and runs history/recovery followed by short entry checks, stopping at the first
failure. It runs detached from SSH and performs no market capture or deployment.
Daily/duration active full-report consumers still require their separate repair
before duration qualification or daily resume.

## Review

The implementing agent reviewed correctness, complexity, transaction boundaries,
accounting, crash behavior, performance and observability. This is not independent
review. Evidence is scoped to each operation; SQLite transaction ownership stays
with the existing journal; full stopped integrity checks still use native rows.
The event grouping uses memory proportional to native order evidence and removes
repeated scans without an additional persistence mechanism. The private helper
contract is covered at public inputs and original-approval replay. Neither this
repair nor a short loaded pass completes order-history capacity, the daily/duration
live-report consumer changes, connected acceptance or release qualification.

## Primary behavior references

- [SQLite transactions](https://www.sqlite.org/lang_transaction.html): an explicit
  transaction retains its read snapshot until it ends; its connection sees its
  own subsequent writes. The new evidence read uses the caller's existing
  transaction and is repeated after writes, rather than remembering a prior view.
- [Pydantic model validation](https://docs.pydantic.dev/latest/concepts/models/):
  existing model instances are not revalidated by default, and `model_copy` update
  data is not validated. Public entry points therefore still dump and validate
  supplied histories. The private replay path starts with raw JSON and a complete
  `PortfolioHistory.model_validate`; it does not use `model_construct` or trust a
  model supplied by an external caller.
