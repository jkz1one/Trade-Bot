# Engineering review and decisions — November 29, 2026

December 15 follow-up: [the publisher/cold-reader decision](PAPER_PUBLISHER_REPAIR_20261215.md)
records the confirmed source-capture boundary, simpler alternatives, unchanged
integrity/deadline rules and a combined early gate. [Local validation](PAPER_PUBLISHER_REPAIR_VALIDATION_20261215.json)
includes failures and the implementing-agent review. The [current work order](DELIVERY_PLAN.md)
and [sole operator procedure](PAPER_NEXT_SESSION.md) supersede older immediate actions.
Host duration, production and authentic-provider acceptance remain open.

December 5 follow-up: [the general hardening review](ENGINEERING_HARDENING_20261205.md)
records new fixes and supersedes the immediate candidate-rerun recommendation.
Financial-history scaling, unfinished release gates and provider acceptance
remain separate blockers. No new host launch is requested.

Reviewed source: `91003a833d24d4bc6e3acc2f4d6e66a03623d3e1`, including the
unqualified runtime candidate `fc6d41db8d7b26cf6a83d984db815b953278c381`.
This is a source/evidence review by the implementing assistant, not independent
certification, a new host inspection or a claim of full-system correctness.

November 30 follow-up: the [host resize is confirmed](PAPER_HOST_RESIZE_20261130.json).
The [storage-boundary decision](PAPER_STORAGE_DECISION_20261130.md) selects separate
diagnostic timing storage, preserving financial/recovery authority. Six bounded
local comparison cases support that choice. The subsequent versioned
migration/writer/report implementation and [terminal timing verifier](PAPER_TERMINAL_EVIDENCE_20261130.md)
have local fault checks. [Offline artifact handoff](PAPER_QUALIFICATION_HANDOFF_20261130.md)
now consumes those APIs, requires stopped verification and reuses the same image.
Host attestation, production-image handoff, financial-history scaling and
representative loaded qualification remain unfinished.

## Decision

Stop treating a small local speedup plus one successful entry as release evidence.
Keep the existing repairs and their evidence available for comparison, but withdraw
the recommendation to advance `fc6d41d` through repeated entry into endurance.
Its tests may supply diagnostic evidence; they do not settle the architecture,
capacity or representative-workload gaps below. Do not restart a test already run.

The design direction and capacity choice are now recorded in the follow-up above.
Next complete the representative loaded lifecycle/recovery workload and production
artifact handoff. Do not mistake the implemented offline handoff and component
checks for representative lifecycle qualification. Do not issue
another six-hour test as the next action. Existing host state remains untouched.

## Why the process failed

The November 20 and November 27 reviews already called for causal diagnosis,
representative load, original deadlines and immutable release evidence. The
failure was partly execution of that plan: individual fixes were promoted before
those broader requirements were closed, and the tooling did not enforce the order.
Hundreds of focused tests established particular invariants, not timing reliability
on the operator's host. Local successes did not reproduce the failing host case.
Repeatedly appending old instructions also left several conflicting "next" steps.

The current operator page and work order now replace that accumulated launch
history. Git retains all previous procedures and evidence. The launcher now
requires an explicit profile; it no longer defaults a missing choice to six hours.
This small change does **not** implement the full promotion gate described below.

## Findings and proof boundaries

| Area | Finding from code or supplied evidence | Consequence / action |
| --- | --- | --- |
| Entry | `9c8161e` passed one short fixture, then the duration attempt timed out with 1.309 s left at native spawn. Quote source + 10 s bound the failed attempt. | The entry path has inadequate demonstrated margin. Preserve deadlines; investigate end-to-end source-to-acceptance work, not only the child. |
| Integrity path | `ExecutionJournal.write` verifies all `execution_*` rows before each fenced mutation. `restore.advance` hashes again. This includes retained runtime timings. | Required accounting work and growing diagnostics share the critical path. Cost remains history-dependent; investigate the integrity boundary rather than accumulating cache workarounds. |
| Last repair | `restore_transaction.py` adds TEMP triggers, authorizer invalidation and multiple fallback paths to reuse timing rows during the second scan. Local median improvement is 14–17%; precheck still scans history. | Retain as an experiment. Its benefit has not justified it as the final design. Evaluate at cache overflow and larger/more varied history, including memory cost. |
| Test workload | `tests/soak_worker.py` emits one ENTER, then HOLD. `entry-repeat` uses three fresh accounts/processes. | Neither represents repeated entries in one long-lived owner, recovery with held/unknown orders, or cumulative history effects. |
| Promotion | The reviewed launcher rebuilt at every launch and accepted duration without prerequisite evidence. The resource patch now blocks new duration starts pending that mechanism. `paper-release.py` still lacks offline lifecycle/endurance prerequisites. | A short pass does not mechanically qualify the artifact that gets deployment. Complete artifact promotion; do not confuse the temporary duration block with the finished gate. |
| Build identity | The supplied short pass and duration failure have the same source commit but different image IDs. `Dockerfile.paper-soak` uses a version tag, not a base-image digest. | This is a confounder, not proof that image differences caused failure. Build once; test/promote that artifact, and retain runtime/base/dependency identities. |
| Capacity | Earlier soak was OOM-killed; another hit 1 GiB with many `memory.events.max` events. Latest entry failure peaked at 684,171,264 bytes with no max/OOM events. | Capacity is a real separate concern. Latest evidence does not attribute entry timeout to memory. One CPU/1 GiB is a baseline, not a required final size. |
| Provider | The November 23 connected run delivered 3 of 344 attempts; sampled failures stopped at CONNECT. Newer synthetic feed success does not use that provider path. | Provider reliability remains a separate open blocker. Verify the pinned client, negotiated protocol and phase timing before choosing session reuse or timeout changes. |
| Publisher/report | A stopped-owner replay published successfully in 0.964 s; an earlier concurrent run failed. Full source/report copies and projection work can compete with runtime work. | Static replay clears neither contention nor long-run capacity. Attribute COPY/PROJECT/INSTALL, I/O and SQLite error codes under the real workload. |
| Protection | Current `connected_runtime.publish` records publication failure and halts entries while keeping the owner available for protection. | Preserve this improvement. Prove it with a held position, valid/invalid quotes and storage faults; do not revert to killing protection because the display fails. |
| Strategies | Scope/Swing input blockers and synthetic fixture coverage are distinct. A passing simulated trade does not demonstrate authentic input availability or positive expectancy. | Maintain a per-strategy feasibility/economics gate. Fix definitions/data or leave a strategy unavailable; do not bend the engine to force it through. |
| Interface | `paper_health.evidence` now distinguishes historical session reports and current target failures. Browser acceptance and several failure states remain unverified. | Review the interface as an operator tool: current session, evidence age, unknown exposure, protection health and next action must be understandable. |
| Specification | Product text says one position; the deployed population/work order records a two-play cap. Older "current" population descriptions also persist. | Preserve enrolled settings. Resolve future product policy explicitly before changing enrollment; do not silently use one document to alter risk. |

Evidence: [failed duration opening](PAPER_DURATION_ENTRY_FAILURE_20261128.json),
[earlier entry pass](PAPER_ENTRY_HOST_20261128.json),
[last repair measurements and limits](PAPER_RESTORE_TRANSACTION_20261128_PROOF.json),
[earlier process review](PAPER_PROCESS_REVIEW_20261120.json), and operator transcripts.
Zero fills alone is not failure in ordinary PAPER operation. A known-entry fixture
has a different contract. A running process alone is not evidence of a healthy feed.

## Architecture alternatives and preserved requirements

Objective: necessary entry and protection work must have a demonstrated bound at
the supported history/load scale. Preserve durable reservation before handoff,
one execution owner, original expiry, exact unknown-order reconciliation, paid
charges, protective latches, accounting and independent rollback detection.
The existing all-history hash is one implementation, not the product requirement.
Changing its format requires a versioned migration and compatibility proof.
The November 30 decision closes the next-repair selection from these alternatives;
its implementation contract carries forward the requirements and remaining limits.

| Option | Assessment | Required decision evidence |
| --- | --- | --- |
| Keep full-history fencing and add compute/RAM | Lowest migration risk; may be practical at a declared retained-history bound. Faster hardware does not remove growth dependence. | Original deadlines met at projected history, stable working set, operational cost/headroom and a supported growth limit. |
| Keep adding per-table caches | May improve a specific workload; increases correctness paths and memory retention while preserving full prechecks. | Reject as the default next repair. Retain `fc6d41d` only if measured benefit, fallback behavior and complexity are preferable to the alternatives. |
| Separate bounded execution state from historical evidence/telemetry | Preferred design direction to evaluate. Keep orders, reservations, cash, positions and unknown outcomes authoritative; retain verifiable history with explicit checkpoints. | Threat model, table/consumer map, atomic commit/crash model, same-revision tamper and rollback detection, export/recovery/migration equivalence. No deletion or asynchronous acceptance of unverified financial state. |
| Prewarm/reuse the native child | Could reduce startup variance, but adds child lifecycle/state risk and does not remove owner digest cost. | Consider only after owner work is bounded; compare startup savings against recovery, stale lease and request-isolation complexity. |

Use existing benchmarks and failure fixtures for a finite comparison at small,
current and projected history with representative row distributions. The output
must select an option or name one specific missing fact; do not open another
indefinite profiling campaign. Reject a design whose required complexity is out
of proportion to the workload. A database replacement or microservice split is
not presumed necessary.

SQLite documents one concurrent writer and the conditions for atomic commits
across attached databases. Current journal + authority use those conditions.
Switching both to WAL casually would lose the same cross-file crash guarantee.
Therefore the decision includes storage semantics, not a PRAGMA-only speed tweak.
[Transactions](https://www.sqlite.org/lang_transaction.html),
[ATTACH atomicity](https://www.sqlite.org/lang_attach.html),
[atomic commit](https://www.sqlite.org/atomiccommit.html).

## Capacity decision

The operator supplied the [capacity inventory](PAPER_HOST_CAPACITY_20261129.json)
at **2026-11-29 07:31:02 UTC**. It reports one logical CPU, 1.9 GiB total RAM,
1.0 GiB available, no swap, three existing containers using approximately 434 MiB
combined, and 9.5 GiB available on the shared root/Docker/evidence filesystem
(81% used). No PAPER/soak worker appears. This does not inspect the scheduler,
account or hold state. Do not request the same inventory again for this decision.

**Recommendation:** use a **2-vCPU, 4-GiB host** and qualify a **2-vCPU, 2-GiB
worker allowance**. The host target leaves nominal room for the OS, current
services and cache beyond the worker cap; it is an initial supported-envelope
candidate, not proof of sufficient long-run capacity. The current roughly 2-GiB
host does not provide responsible headroom for a 2-GiB worker. Earlier OOM/pressure
evidence justifies additional capacity without waiting for another OOM. The latest
entry timeout still requires a code repair: it had no memory-limit event, and
additional cores cannot eliminate serial history hashing.

The operator has now approved the proposed change within **$35/month for the
Droplet, excluding backups/tax**. The exact compatible plan must be selected in
the resize panel; the approved target remains 2 vCPU/4 GiB. DigitalOcean's
[current pricing table](https://www.digitalocean.com/pricing/droplets) lists the
**Regular Basic** 2-vCPU/4-GiB/80-GiB plan at **$24/month**. That is a verified
reference price, not the quote for this Premium AMD host; region/plan availability,
Premium pricing, tax and backup charges must be confirmed in its resize panel.
Basic Premium remains shared CPU. It is a cost-conscious PAPER qualification
option, not a guarantee of consistent CPU service. DigitalOcean recommends
[dedicated CPUs for latency-sensitive production](https://docs.digitalocean.com/products/droplets/concepts/choosing-a-plan/).
If predictable CPU service is the chosen requirement, obtain a dedicated-plan
quote whose disk allowance is at least the current disk size; the $42 advertised
2-vCPU/4-GiB CPU-Optimized base plan has only 25 GiB and is not an in-place target
for this approximately 50-GB disk.

The reviewed source (`db1159b`) fixed memory to **1 GiB** in
`scripts/connected-session-host.py:isolation` and `scripts/paper-soak-host.py`.
The latter also fixed CPU to one and verified those values in `isolation_matches`.
Resizing the host will not raise those container memory limits. The new allowance
now has an explicit [resource contract](PAPER_RESOURCES_20261129.md) shared by
candidate launch, receipt and validation, with
historical 1-CPU/1-GiB evidence still interpreted under its original contract.
Do not use an ad-hoc `docker update`, relabel old proofs, or silently change risk,
quote-age, capital or AI-spending controls. Docker distinguishes
[host capacity from container limits](https://docs.docker.com/engine/containers/resource_constraints/).

Host resizing requires a separate operator maintenance step: preserve the account
and evidence, take a backup, stop services gracefully and verify them after boot.
Prefer CPU/RAM-only resizing to keep disk/downsize flexibility; disk growth is
permanent and existing bundled plans cannot resize into v5 configurations.
[DigitalOcean's resize constraints](https://docs.digitalocean.com/products/droplets/how-to/resize/)
also require a target with at least the original disk allowance. The 9.5-GiB free
space needs an explicit build/evidence budget; this inventory does not justify
deleting any retained images or incidents. No resize or cleanup is performed here.

The next qualification uses the declared new resource envelope and immutable
artifact. Changing CPU and RAM together evaluates that configuration; it does not
isolate which resource caused an earlier failure. A causal comparison, if needed
to choose between specific remaining options, changes one resource at a time and
holds image/workload constant. Do not add an A/B campaign without such a decision.

Measure anonymous memory, file/tmpfs cache, growth over repeated work, limit events,
CPU throttling/steal or scheduling delay, I/O and pressure-stall time. If a stable
legitimate working set needs more memory, choose adequate capacity rather than
spending weeks defending 1 GiB. If growth is unbounded or duplicated work dominates,
fix that design; added memory alone postpones the fault. Both changes may be needed.
No quota throttling does not prove CPU is irrelevant, and more cores alone do not
guarantee a faster serial owner thread.

The kernel defines `memory.events.max` as approaching/exceeding the boundary with
reclaim attempted; it is not an OOM-kill counter. PSI measures time lost to resource
contention. The current repeat harness's automatic failure on any `max` event is
a conservative diagnostic rule, not an established capacity SLO. Review it against
actual pressure and latency before using it to select hardware or certify a release.
[Linux 6.8 cgroup v2](https://docs.kernel.org/6.8/admin-guide/cgroup-v2.html),
[PSI](https://docs.kernel.org/accounting/psi.html),
[Docker resource limits](https://docs.docker.com/engine/containers/resource_constraints/).

## Enforceable qualification contract

1. **Failure/regression:** record exact image/application/config/fixture identity,
   original clocks and the expected result. Check nominal entry, legitimate HOLD,
   expired input and lost acknowledgment. A reproduced failure supports a repair;
   a faster local pass only supports a measured optimization.
2. **Representative short load:** exercise fresh starts AND repeated entries,
   protective exits, partial/unknown outcomes and recovery in one owner; include
   realistic history, report/publisher activity and resource limits. Keep cold/warm
   results, failures, sample counts and tail observations. Specify the sample plan
   before running it; three successes cannot establish p95/p99 or reliability.
3. **Duration:** a machine-checked receipt links completed prerequisites to the
   identical runtime artifact, workload contract and resource configuration. A
   failed/missing/mismatched receipt blocks promotion. Long runs cover accumulation,
   clock boundaries and sustained behavior; first-entry qualification precedes them.
4. **Connected readiness and operation:** real read-only input/latency checks remain
   separate from offline fixtures. Only then consider operator deployment of the
   qualified artifact, followed by actual connected operational/lifecycle evidence.

Build once, promote the same artifact. A different image may differ only in metadata,
but equivalence must be demonstrated, not assumed from a matching Git SHA. The soak
image also includes test dependencies; account for differences from the production
image explicitly. Pin/update base digests deliberately and retain dependencies.
[Docker build guidance](https://docs.docker.com/build/building/best-practices/).

The existing p95 source-quote age target of five seconds at admission, original
strict deadlines, accounting invariants and protection requirements remain the
engineering targets. Measure acceptance separately: admission alone can succeed
before a later handoff expires. The newer 2x spawn-budget/transport rule is an
exploratory heuristic, not a substitute for end-to-end evidence or a guarantee.
Representative load and meaningful user outcomes matter more than test counts.
[Google SRE release evaluation](https://sre.google/workbook/canarying-releases/).

## Review of the whole product

Before adding breadth, maintain evidence for these independently assessed outcomes:

- **Data:** provider/schema capabilities, original timestamps, missing/partial data,
  entitlement and reconnect behavior. Consult the actual pinned SDK and negotiated
  MCP protocol. The [versioned lifecycle specification](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle)
  is relevant only if that version is negotiated; do not apply it blindly to newer
  protocol modes or treat documentation as proof of server behavior.
- **Strategy:** explicit entry/invalidation/exit rules, available inputs and execution
  feasibility, transaction costs/slippage, chronological out-of-sample and regime
  checks, benchmark comparison and selection-bias controls. An operational fixture
  is not research evidence. Disable/unavailable is preferable to an invented setup.
- **State/execution:** crash recovery, exactly-once effects via durable identity and
  reconciliation, unknown outcomes, cash/quantity conservation and protective exits.
- **Capacity/operations:** supported history horizon, resource sizing, retained
  incidents, controlled upgrade/recovery and actionable monitoring without manual
  serial probes. No deletion of original account evidence to conceal growth.
- **Interface:** current versus historical status, timestamp provenance, genuinely
  blocked versus waiting-for-setup, stale feed versus fresh heartbeat, exposure and
  protection state, and read-only/error/phone layouts. Include actual browser review.

These are review dimensions, not a claim they all passed. Simpler understandable
mechanisms are preferred to more bespoke machinery when guarantees are equivalent.
[Google SRE simplicity](https://sre.google/workbook/simplicity/).

## Change discipline and next decision

Each substantial change records: evidence, versioned official sources, alternatives,
expected effect, falsifier, scope, representative check, reviewed diff and measured
result. Use existing evidence and scoped tests; add instrumentation only when it
can distinguish competing causes. Ask the user for business tradeoffs, spending,
strategy intent or missing original documents, not routine implementation permission.

The initial review change required a named soak profile and made the work order
unambiguous. After the operator's capacity approval, the
[resource implementation](PAPER_RESOURCES_20261129.md) binds candidate launcher,
harness and evidence limits and blocks new duration launches before build pending
promotion enforcement. No trading-code change, new container, provider call,
deployment or halt clearing is performed here. The operator has since supplied
resize confirmation and the saved SHADOW health result. The latter shows a retained
synthetic-cycle halt with a current heartbeat, not evidence of a new resize fault.
[Versioned storage migration/writer/report code](PAPER_TELEMETRY_IMPLEMENTATION_20261130.md)
and local regressions are implemented, as is the linked terminal timing verifier.
Full artifact promotion and loaded runtime qualification remain open. Neither
document review nor sizing qualifies runtime.

## Verification of this review change

- `tests/test_paper_soak_host.py`: 117 checks passed using the existing noneditable
  Python environment. These exercise host-tool behavior with synthetic boundaries;
  no Docker workload or connected account was launched.
- A real CLI call with an omitted profile exits 2 during argument parsing, before
  attempting the nonexistent checkout, and emits no launch receipt. Python's
  [required-argument behavior](https://docs.python.org/3.12/library/argparse.html#required)
  is the mechanism; both CLI and callable `start` now require an explicit profile.
- Reviewed the small script diff separately from the documentation rewrite.
  `git diff --check` and current-document local-file link checks pass. The retained
  product-contract section is text-identical except for its historical-status title.
  Previous operating history is linked at the exact pre-review Git commit.
- No `app/` code, risk/deadline setting, stored proof or dependency changed. This
  verification does not establish runtime repair, hardware sizing or release health.

## December 14 accumulated-entry decision

The [deadline repair decision](PAPER_ENTRY_DEADLINE_REPAIR_20261214.md) records the
confirmed host timeout and the local falsifier of transaction-only consolidation.
The selected alternative is bounded, engine-owned reuse of successful original
approval proofs against exact raw SQL evidence; current financial state is always
rebuilt. This replaces the unsuccessful transaction-scope experiment rather than
stacking another cache layer. Cold engines and changed evidence use full replay.
No stored authority/schema, original deadline or risk contract changes. A new
six-lifecycle check consumes real entry deadlines before loaded recovery and
endurance; host capacity and sustained acceptance remain unverified.

## December 14 host margin follow-up

The [new host receipt](PAPER_ACCUMULATED_MARGIN_HOST_20261214.json) completed all
six trades but falsified the prior repair's host margin: sixth remaining time
1.471569 seconds versus 0.794689 seconds transport. The early gate correctly
stopped qualification in 159.24 seconds. The [call-local review repair](PAPER_ENTRY_REVIEW_REUSE_20261214.md)
removes duplicate original-packet preflights without another persistent cache or
financial-state reuse. A separate native SDK regression exposed child finalization
after a flushed response; explicit private-child completion now follows SDK close.

[Final installed evidence](PAPER_ENTRY_REVIEW_VALIDATION_20261214.json) verifies six
native round trips, 66 charges, 72 slots, all margins and flat/cold accounting in
146.65 seconds. The smallest ratio is 2.274 against the unchanged 2:1 requirement.
Earlier variant and regression failures remain recorded; this is not a broad
all-green or host qualification claim. The stored Scope observer's two-second
deadline issue reproduces on the same retained database in both prior and final
installed builds. Keep that capacity issue open before any Scope promotion; the
current host candidate remains DEGEN only. Review was by the implementing agent.
