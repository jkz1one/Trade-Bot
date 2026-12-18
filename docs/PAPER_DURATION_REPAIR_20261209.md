# Duration fixture and session-cutoff repair

December 9 New York, 2026. This follows the approved delivery plan; it changes
the artifact because a reproduced application defect prevents session completion.
The [operator page](PAPER_NEXT_SESSION.md) is the sole launch procedure.

The [host duration](PAPER_DURATION_FAILURE_HOST_20261209.json) failed after
3,901.36 measured seconds with `ACTIVITY_SCHEDULED_ROUND_TRIP_MISSING`. The
worker recorded one round trip and then ten `NO_ADMITTED_CONTRACT` decisions.
Its 2,944 native snapshots had zero failures; the container had no recorded
memory-limit or OOM event. This evidence identifies a missing expected lifecycle,
not a report-copy timeout. The subsequent release controller correctly refused
the failed prerequisite; production-image, copy-migration and provider stages
did not execute.

## Mechanism and discriminating checks

1. **The duration tape stopped providing setups.** The reused opening fixture
   repeats its sixth candle for every later bar. On the unchanged installed
   `fd36022` application, a 1.76-second scan reproduction loses volume and
   fifteen-minute confirmation from slot 3 onward. Both symbols reject every
   later scheduled hourly entry. This matches the supplied host sequence.
2. **A full-session input check exposed a separate runtime defect.** After the
   tape repair, the native same-owner test completed six round trips but halted
   at the 15:30 New York entry cutoff. Stock candidate construction supplied an
   already-expired deadline to `StockProposal`; its strict validator raised,
   producing `DEGEN_CYCLE_FAILED` and subsequent `ENTRY_HEALTH_BLOCKED` decisions.
   The defect is in the shared source path, even when the model selects options.
3. **The worker mislabeled two-CPU duration evidence.** The old completion code
   emitted `COMPARISON_ONLY` for two CPUs, while the host gate requires `OBSERVED`
   and the selected PAPER profile requires two CPUs. Even a complete workload
   could not satisfy that combination.

The [validation record](PAPER_DURATION_REPAIR_VALIDATION_20261209.json) retains
failed attempts, corrections, installed-package checks and their boundaries.
Successful short probes do not turn the failed six-hour attempt into a pass.

Final local evidence: all 13 fixture/session checks pass, including six native
round trips and all 72 decision slots; 485 affected regression checks pass without
skips. A separate 335.22-second continuous probe completes two round trips,
304 native snapshots without failure, both decision slots and verified flat
accounting. A fresh verifier rechecks its stopped proof without changing source
files. The first probe was interrupted by the workspace restart after 235.67
seconds; it is retained as interrupted, not passed. The second uses a new owner.
Both are local synthetic checks, not production-host or real-provider proof.

## Repair

The dedicated duration tape keeps the original opening and every completed-bar
prefix. Later candles add one cent to the previous close and increase volume
by ten percent. Quote identity, source/receive timestamps and protective target
touches retain the existing fixture behavior. This intentionally eligible input
exercises lifecycle mechanics; it is neither authentic market evidence nor a
strategy-return experiment. Production scan thresholds are unchanged.

Before creating a trading owner or starting the measured duration, a separate
disposable collector checks each scheduled entry through the installed feed
normalizer, scanner and contract planner. A bad tape fails immediately with its
original setup reasons. Its receipt is visible in host status and grants no
qualification. The regression additionally checks all 72 five-minute inputs,
both symbols, stable history prefixes and the entire native session lifecycle.

The stock source path now rejects a closed entry window before constructing a
proposal. It preserves source/quote validation and Swing terminal invalidation
bookkeeping. Already-owned protection remains separate. Proposal validation,
entry/exit cutoffs, account reservations, cash settlement and risk rules remain
intact. This five-line application change requires a **new runtime image**;
the previous image cannot acquire this behavior through a reporting overlay.

Completed-duration labeling now describes measured elapsed time. The host still
independently requires the exact CPU/memory contract, full elapsed workload,
all scheduled activity, fresh decision coverage, terminal accounting and an
unchanged-source independent proof. A 3,901-second run still cannot pass.
Release-gate status now includes the underlying duration failure without
qualifying, replaying or editing either receipt.

## Decision and review

The targeted repair is smaller than replacing the execution/controller design.
Increasing CPU, memory or time limits cannot create setups in flat input or make
an expired proposal valid; no capacity change or deadline relaxation is proposed.
Preserve the existing account, evidence, live interlock and reviewed limits.

Review was performed by the implementing agent, not an independent human audit:

- Correctness: original tape failure is reproduced; the replacement preserves
  past bars; cutoff handling is tested before, at and after the boundary.
- Accounting/recovery: native six-trade test checks twelve filled orders, no
  unresolved orders, full decision coverage, no halt and unchanged balances on
  cold reopen. Existing strategy isolation and stock-carry tests also pass.
- Concurrency: application change is pure candidate filtering; no new lock,
  writer, cache or retained account state. Fixture screening runs before the
  measured concurrent controller and uses a different directory.
- Performance: screening samples a finite schedule; elapsed results are local
  observations, not host capacity or reliability claims. Native gate deadlines
  stay unchanged.
- Observability: fixture eligibility and underlying failed-duration evidence are
  readable without replay. Missing evidence remains unavailable.

## Dependency behavior checked

The installed runtime is Python 3.12.16 with Pydantic 2.13.5 and all 60 pinned
runtime dependencies. Python's [monotonic clock](https://docs.python.org/3.12/library/time.html#time.monotonic)
measures differences independently of wall-clock adjustments; duration continues
to use that clock, not synthetic session-time jumps. The synthetic 72-slot test
therefore proves functional sequencing only.

Pydantic's [model validators](https://pydantic.dev/docs/validation/latest/concepts/validators/#model-validators)
run model-level checks after field validation and propagate a validator's
`ValueError` as a validation failure. The installed `StockProposal` trace confirms
that behavior here. The repair filters expired candidates before construction;
it does not catch and discard arbitrary validation errors or weaken that model.

## Handoff and remaining gates

Build the new candidate once, then use its immutable image for fresh loaded
CALL/PUT recovery, entry and repeated entry. Previous `fd36022` passes remain
valid observations of that older artifact, not transferable acceptance. On the
new image, obtain the bound short activity/reporting proof, then start one new
duration only after those prerequisites pass. Reuse that exact image for the
remaining production/helper, copy-migration and authentic-provider checks.

The new duration may still expose accumulation or host behavior that these
bounded checks cannot establish. On failure, retain its receipt and diagnose the
specific cause. No unchanged automatic retry, installation, account migration,
PAPER resume, provider order or live activation is authorized by a local pass.
