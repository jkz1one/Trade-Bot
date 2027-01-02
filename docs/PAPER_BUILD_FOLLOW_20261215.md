# Continue a completed BUILD candidate on its original image

December 15, 2026, New York. The [operator procedure](PAPER_NEXT_SESSION.md)
remains the only current host action. [Supplied evidence](PAPER_CANDIDATE_HOST_20261215.json)
now reports `BOUNDED_CHECKS_PASSED` for application `d2bbcb7`, image
`sha256:6ef9af42bba7a3399ca642cf9cf4a3481c01a6e8b59a4be2f7199c68e9b02ab6`:
loaded recovery, entry and repeated entry all passed. The earlier financial-history
receipt records six round trips, twelve fills, 66 model calls, 72/72 session slots,
all original timing margins and flat/cold verification. These are supplied host
results, not direct access to the server. Duration and provider work remain pending.

## Failing observable and decision

The next transition had a deterministic layout mismatch. `paper-candidate-check`
retains a newly built application's clean Git checkout under `candidate/source`.
For a candidate using an existing image, it retains the application separately
under `candidate/runtime`. The follow helper required the second path and
`artifact_selection=PINNED_IMAGE` for both. A regression using the completed BUILD
layout failed before launch with `FileNotFoundError` on the absent `runtime` path.
This defect was reproduced locally before asking the operator to run the helper.

Creating another candidate with the same image would repeat already passed gates.
Manually copying or renaming retained evidence would change its recorded binding.
Changing capacity or the application does not correct a path-selection defect.
The selected repair supports the two existing canonical layouts in the follow
helper and preserves all downstream proof checks. It adds no new runtime layout.

BUILD is eligible only after its terminal bounded pass, with identical application
and candidate-helper revisions and the exact retained `source` path. PINNED_IMAGE
retains its existing observation behavior and separate `runtime` path. A follow
receipt records the selection; later reads reject changed identities or layout.
Old follow receipts without the new field still read as PINNED_IMAGE. Symlinked,
foreign, incomplete, failed and inconsistent BUILD inputs are refused before any
service launch. Existing image inspection, clean source verification, three-stage
receipt verification, one-reservation launch behavior and uncertain-launch refusal
remain. The old failed runs and their evidence are not modified.

Python 3.12's [Path.resolve](https://docs.python.org/3.12/library/pathlib.html#pathlib.Path.resolve)
resolves symlinks and eliminates `..`; with `strict=True` an absent path raises
`FileNotFoundError`. The repair selects the path from a validated candidate layout
before resolving it and still requires canonical identity. Using `strict=False`
would conceal an absent checkout and is not the fix. Integration tests cover the
actual producer layouts, rejection cases and advancement into the existing gates.

## Validation and review

[Retained local validation](PAPER_BUILD_FOLLOW_VALIDATION_20261215.json) records:

- Before repair: the representative completed-BUILD launch test failed 1/1 with
  the missing `runtime` path. Stop condition was that specific layout failure.
- After repair: all 74 follow tests passed, including one launch across duplicate
  requests, unchanged original candidate bytes, source-path/image binding,
  mismatch/symlink rejection and candidate-proof → reporting → duration → release
  sequencing without rebuilding or restarting the candidate.
- All 153 separate candidate, harness and release-gate integration tests passed.
  These two runs cover disjoint test files, 227 passing checks in total. They run
  with installed application code in a network-isolated process; Docker/systemd
  are simulated. They do not establish a host launch or duration pass.
- Exporting the exact application commit and checking the real harness inventory
  confirmed 346 identical application files, unchanged dependency/build contracts
  and all six soak overlay files byte-identical to the qualified runtime. Full
  effective soak inputs remain `cad9ed2275e87a2a4d0eb89c20a1cb9133ef9ec9d74fde17da5f980936939d88`.
  This is the full image-build input list, distinct from the narrower lifecycle
  input digest in recovery output. No application rebuild is required.

The implementing agent separately reviewed the completed diff for path correctness,
proof binding, replay/cleanup behavior and compatibility. This is not an independent
human audit. The change affects only host orchestration; financial state, runtime
deadlines, resource limits, fixtures and acceptance requirements are unchanged.
The pre-existing Scope observer limit remains open outside this DEGEN qualification.

The next bounded host action re-verifies the three completed receipts, runs the
335-second reporting/activity check and 21,480-second continuous duration on the
same image, then invokes the existing paused release gate. The follow controller's
33,180-second outer bound is inherited from the current candidate/helper budgets.
First failure stops advancement. If the verified offline gates finish before the
requested provider window, the existing calendar-only deferral can schedule one
10:05 Eastern check for that explicit session. No install, daily PAPER resume,
account reset, budget change or LIVE operation is part of this action.
