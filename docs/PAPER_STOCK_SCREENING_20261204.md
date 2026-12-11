# Remove redundant financial writes from portfolio screening

December 4, 2026. This is a targeted runtime repair, not host qualification or a
resume. [Observed failure](PAPER_HISTORY_ENTRY_FAILURE_20261204.json) and
[bounded local comparison](PAPER_STOCK_SCREEN_COMPARISON_20261204.json).

## Failure and discriminating check

The operator's `5438a0119871612d112d44457b14f08bce509283` candidate, image
`sha256:b499c683a8d714461dded07f9573ad239da84a47bb82e7555a8171428735624e`,
cleared retained-history preparation in 562.805 seconds under the unchanged
600-second ceiling. Its CALL trade phase then exited 1 rather than the expected
injected-crash exit 86. It completed one entry/exit before the second entry became
UNKNOWN with `FixtureProcessTimeout`. The runtime's component-stopped exception
was an outer symptom; the retained order and timing records identify the timeout.
No OOM/restart was observed. PUT, entry and entry-series did not run.

The second entry had 0.619458 seconds left at native spawn. Child initialization
reached REQUEST at 0.557216 seconds and VENUE_OPEN at 0.558751; acceptance was not
observed before the parent timed out. Missing acknowledgment is not proof of no
acceptance: retain UNKNOWN, its reservation and the entry halt. The intentional
CRASH_AFTER_ACCEPT is configured for the third entry, not this failed second one.

The stock scan cost 0.972364 seconds, despite screening being advisory and model
and order authorization rechecking risk in their own durable transactions. The
previous profitable round trip can also leave an unconsumed WIN for screening;
a fix limited to owners with no completed outcomes would miss that path.

Hypothesis: stop advancing the financial restore fence for routine portfolio
screening, including after a WIN/FLAT. Keep recognition of a newly completed LOSS
so a rejected screen cannot indefinitely postpone starting its cooldown. Reuse
existing pure loss computation and the existing durable authorization path.
The regression first failed on the old code when any screening writer was
forbidden. The new profitable-round-trip regression exercises the next screen
with a real completed trade and forbids a writer as well.

## Change and decision

`portfolio_loss._evaluate` validates policy, clock, retained outcomes, full-cost
attribution, consumption order and family/global state without writing. Durable
`refresh` persists the same records, events and state within the caller's existing
transaction; `guard` retains its behavior. A separate preview checks the same
reasons without consuming anything.

Portfolio screening previews losses and evaluates candidates in a read
transaction. A preflight chooses the existing writer when a new loss must be
recognized. It also falls back to the old guarded path on validation errors.
Swing source locking/retirement and legacy nonportfolio review retain their
writers. Paid-model authorization, reservation and dispatch retain durable
refresh/guard, original deadlines and current-account checks. New WIN/FLAT
outcomes are still applied to the preview and consumed at the next ordinary
authorization/refresh. No new cache, worker, database schema or migration exists.

SQLite's [transaction documentation](https://www.sqlite.org/lang_transaction.html)
specifies that a read transaction retains its snapshot until it ends, and that
only one write transaction can exist at once. That is why account/history/loss
screening share the final read transaction. The preflight read grants no authority:
a subsequent change must still pass durable model/order admission. Existing
single-owner fencing and attached financial commits remain unchanged. SQLite's
[savepoint documentation](https://www.sqlite.org/lang_savepoint.html) also makes
clear that an inner RELEASE is not a durable outer commit; this repair does not
move native handoff inside an uncommitted financial transaction.

Simpler removal of loss checking would weaken candidate screening. Keeping every
screen writable preserves avoidable all-history precheck/commit scans. Increasing
capacity could reduce that cost but does not remove it. A warm child, extra hash
cache or altered quote deadline would address a different boundary or add state.
This targeted repair removes the redundant transaction without those changes.

## Evidence and limits

- Eight new regressions pass: accepted screening without a writer; unconsumed loss
  preview with no mutation; durable exactly-once loss recognition; clock rewind;
  loss-event failure rollback; changed consumed outcome rejection; completed paid
  loss recognition at screening or model authorization; and read-only screening
  after an actual profitable round trip. The parameterized case counts as two.
- [Installed-package validation](PAPER_STOCK_SCREEN_VALIDATION_20261204.json):
  401 tests passed, zero failed/skipped, in 289.74 seconds. The non-editable
  package verifies all 343 files; both changed modules match the source hashes.
  The suite includes portfolio/loss, deadline/unknown handling, paid receipts,
  native fills, continuous/loaded harness boundaries and restore/recovery checks.
- Scoped lint and `git diff --check` pass.
- A disposable copy retained 10,002 native snapshots, 10,009 events and 2,500 each
  mixed/Scope inputs. One warmup and five alternating samples per arm compared
  baseline `0c40e8a` with the new read path. Median stock screening was 347.759 ms
  versus 11.703 ms. All ten decisions matched, excluding bookkeeping revision;
  both arms rejected stock instruments under the actual fixture enrollment. The
  separate regression proves accepted screening. Source owner/venue hashes were
  unchanged. This is a screening comparison with source imports, not an installed
  full entry, concurrent-controller, resource-envelope or host latency result.
- The copy initially refused its relocated venue path, correctly enforcing frozen
  identity before any measurement. The final comparison used the original
  **synthetic** venue read-only, with venue mutation explicitly forbidden, and
  wrote only the copied owner. All temporary copies were removed. A 90-second
  process ceiling bounded the experiment; zero measured sample failures.
- Initial new tests exposed fixture mistakes (reason ordering, unpaid fixture
  enrollment, and fill time equal to order preparation); these were corrected
  without weakening application gates. An installed-suite attempt failed at
  collection because the separate `tests` package was absent from its import
  path; the final harness explicitly supplies that package without importing the
  source application.

The implementing agent separately reviewed the completed diff for concurrency,
accounting, recovery, complexity and observability. In particular, newly completed
losses still start their durable cooldown even when no stock candidate survives;
WIN/FLAT deferral cannot authorize a model or order. Financial records and model
charges commit before handoff. Ambiguous native results remain halted/UNKNOWN.
This is not an independent audit. Existing financial history still incurs other
fenced writes and grows with operation; no p95/p99, capacity, reliability or
profitability claim follows from these five samples.

The next host action builds this changed application once and runs the same
retained-history CALL/PUT recovery, then entry and entry-series on that immutable
image, stopping at the first failure. New code cannot inherit old image results.
Only [PAPER_NEXT_SESSION.md](PAPER_NEXT_SESSION.md) supplies the current command.
The 600-second preparation margin remains narrow; full-duration/promotion gates,
provider readiness, original-account handoff and connected acceptance remain open.
