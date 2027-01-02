# Recovery controller import repair

December 16, 2026, New York. The operator's target-host result for runtime/harness
`0126433ae39f4e960718caf771af5f3d63afe969` is **FAILED**. The inner combined workload
reports six round trips, twelve fills, sixty-six model calls, all seventy-two
decision slots and verified flat accounting after 2,500 native input pairs and
10,000 snapshots. All six reported native entries meet the original 2x margin;
the minimum ratio is 3.0904. These are accelerated fixture results, not an elapsed
full session or authentic-provider operation.

[The supplied compact evidence](PAPER_COMBINED_HOST_20261216.json) identifies image
`sha256:ac2738fce3ec56a41743985993341162c3371480d4a59a764fff3f99bca48cec`,
candidate `trade-bot-candidate-wo6jkjco` and recovery evidence
`trade-bot-recovery-check-8jhxpi2p`. Preserve them. The controller stopped with
`ModuleNotFoundError`; Docker reports exit 1, no restart and no OOM kill. No
container-lifetime memory-headroom measurement was supplied, so this cannot be
promoted to an overall combined-history/recovery pass.

## Mechanism and bounded discrimination

The financial child bootstraps its fixture imports in its own isolated Python
process. On its return, the parent verifies the stopped checkpoint and imports
`soak_memory` by name. That parent has not added the fixture directory to its
module search path. The prior worker test inserted a fake `soak_memory` into
`sys.modules`, masking this boundary.

Python 3.12's [isolated-mode documentation](https://docs.python.org/3.12/using/cmdline.html#cmdoption-I)
specifies that the script/current directory and `PYTHONPATH` do not establish
imports under `-I`. The [direct-file import recipe](https://docs.python.org/3.12/library/importlib.html#importing-a-source-file-directly)
resolves a known source path instead of relying on a search-path entry. The
existing pinned-image `paper-soak.py` already uses that mechanism for its memory
sampler. Its helper is standard-library-only.

The new regression starts a fresh `-I -W error` interpreter, verifies that
`soak_memory` cannot be found, runs the actual parent worker through financial
completion and both recovery cases, and verifies that no fixture import path was
added. Workload results, checkpoint results and cgroup values are fixtures; helper
loading and the parent control flow are real. Before the repair it fails at line
481 with `ModuleNotFoundError: No module named 'soak_memory'`. The compact host output alone does not name the module. The next operator
command must confirm the retained Docker traceback names `soak_memory` before
launching with repaired harness `898963b97912abdcc03bd6034d416e91347c7828`.

## Change and alternatives

Resolve the existing sampler from the pinned-image soak module before starting
expensive work, then use it for financial and CALL/PUT memory observations. This
changes only the recovery harness. Application bytes, native deadlines, cgroup
limits, fixture workloads, accounting and all pass predicates remain unchanged.

Broadening the parent's fixture import path would work but is unnecessary for one
standard-library helper. Rebuilding the application or increasing capacity would
not address this import boundary. There is no new caching or worker lifecycle.

The existing candidate controller supports a newer read-only harness with the
exact original image and clean runtime checkout. Use that supported pinned-image
path for the next bounded qualification. Do not edit the failed result, replace
its exit status or invent its missing memory evidence. A fresh combined stage is
necessary to record container-lifetime memory and complete CALL/PUT recovery;
the inner functional pass remains useful evidence. This repeat changes the broken
measurement harness, not the application or acceptance standard.

## Verification and remaining work

- Recovery harness: 124 passed, including the fresh-interpreter regression and
  rejection of inadequate or missing memory evidence.
- Candidate controller and installed artifact import boundary: 76 passed. These
  include pinned-image handling and actual isolated fixture/native imports.
- Local Python is 3.12.16; the target image uses its existing pinned runtime.
  These local checks do not qualify Docker resource behavior.
- Review is by the implementing agent, not an independent audit. The diff was
  checked for import isolation, evidence preservation, accounting changes,
  timing/resource changes and reuse of the pinned image.

The [operator page](PAPER_NEXT_SESSION.md) owns the next host action. No endurance
or release promotion until the repaired controller reports verified bounded
passes for this exact image. Reporting, uninterrupted duration, migration and
authentic-provider gates follow in the established order. Acceptance remains unmet.
