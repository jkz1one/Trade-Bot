# Trade-Bot delivery plan

Current work order: December 4 New York, 2026. This replaces the accumulated sequence of
historical next-step recommendations. [Review and sources](ENGINEERING_REVIEW_20261129.md).
[Earlier checklist and evidence](https://github.com/jkz1one/Trade-Bot/blob/91003a833d24d4bc6e3acc2f4d6e66a03623d3e1/docs/DELIVERY_PLAN.md) remain in Git; they are not launch authority.

Current blocker: the `616d998` host candidate timed out in CALL preparation,
before trading. It reported 2,477/2,500 inputs and 9,908/10,000 snapshots at
590.269 seconds; the 600-second ceiling stopped it with history uncommitted.
[Exact failure](PAPER_SETUP_TIMEOUT_HOST_20261204.json). Its runtime image already
exists: `sha256:0c5cf1719a0bf2864388e9306e6ed9e72905fdd4e42bfc48dd4c1fc80a7d5906`.
The screening repair remains untested on this loaded host; an earlier runtime's
second-entry failure is still open. Do not repeat the unchanged setup or rebuild.

The [setup-budget correction](PAPER_SETUP_BUDGET_20261204.md) gives accelerated
synthetic preparation a fixed 900-second allowance. All workload counts and
completion evidence stay required; active trading/quote/plan deadlines stay
unchanged. Outer helper budgets cover the increased setup work and cleanup.
The candidate controller accepts the exact existing image with separate retained
helper/runtime checkouts and runs history/recovery, entry and entry-series in
sequence. Missing or mismatched images fail without rebuilding. 316 focused
helper/harness checks pass; no application/dependency changes were made.

Next: use helper `7590b63d8c1de04e2f7a95262b4b7d70cf4bfe6d` and the [single current procedure](PAPER_NEXT_SESSION.md) with the new
helper and the already-built `616d998` image. Keep the failed run and original
account intact. The controller stops on failure and the final reader rechecks
all stage proofs and matching image identities. A bounded pass still does not
bypass endurance/full-release promotion. After actual loaded entry/recovery and
entry-series evidence, finish endurance/promotion, provider readiness, original
account handoff and reviewed daily PAPER resume. LIVE remains disabled.

## Outcome

Dependable daily PAPER operation: original fresh provider data, eligible strategy
decisions, deterministic admission, durable simulated execution, independent
protection, accurate accounting/recovery and an understandable interface. A
legitimate HOLD day is allowed. Connected operational acceptance, trading lifecycle
and strategy economics are separate outcomes. LIVE remains disabled.

## Ordered work

| Order | Deliverable | Decision / completion evidence |
| --- | --- | --- |
| 1 | Entry/protection architecture and capacity decision | [Storage decision](PAPER_STORAGE_DECISION_20261130.md) is now [implemented as an opt-in candidate](PAPER_TELEMETRY_IMPLEMENTATION_20261130.md), with migration/writer/reader and local fault checks. Financial, cost, lineage and recovery authority remains intact. [Host resize](PAPER_HOST_RESIZE_20261130.json) and [retained SHADOW halt](PAPER_SHADOW_HEALTH_20261130.json) are observed; no further reboot probe is needed. Supported financial-history volume, host promotion and loaded latency remain obligations. |
| 2 | Enforced qualification/promotion contract | Explicit profiles, one immutable runtime artifact across stages, prerequisite receipts tied to image/config/workload, terminal result requirements and no bypass via rebuild. [Terminal timing sealing and re-verification](PAPER_TERMINAL_EVIDENCE_20261130.md) reject changed, missing, unfinished or mismatched evidence. [Production artifact handoff](PAPER_RUNTIME_ARTIFACT_20261202.md) now uses the production Dockerfile for new v4 offline runs and consumes the exact verified repeated-entry image for release read checks. Helpers stay outside normal runtime imports; missing pinned images cannot trigger rebuilds. 490 local checks passed with simulated Docker; the December 3 operator output now verifies the short-entry Docker handoff. Finish supported-history, continuous recovery and the remaining host stages before full promotion. New host duration and deployment promotion remain blocked. |
| 3 | Chosen runtime repair and representative short proof | [Continuous same-owner checks](PAPER_CONTINUOUS_RECOVERY_20261203.md) now complete three paid round trips per CALL/PUT owner through the real controller, two abrupt restarts, uncertain-order reconciliation and held-position protection, with concurrent publication/reporting and no clock jumps. The older manually driven workload remains historical. Entry/image handoff is host observed; the [continuous host result](PAPER_RECOVERY_HOST_20261203.json) now passes; establish the supported financial-history envelope. A local pass that never reproduced a host failure is not incident closure. |
| 4 | Resource sizing and endurance | Use the chosen supported resource envelope. If stable demand needs more RAM/CPU, size it; if growth is unbounded, fix it. Only qualified identical artifacts enter wall-clock endurance, with repeated active lifecycle coverage and bounded history/report growth. No relaxed freshness/risk rules. |
| 5 | Provider and strategy feasibility | Check actual pinned SDK/protocol and real read latency. Validate required current/history inputs per DEGEN, Swing and Scope; keep unsupported inputs explicit. Separate fixture correctness, connected feasibility and out-of-sample economics. No forced entries, silent provider/instrument substitution or threshold fitting to make a test pass. |
| 6 | Operator interface, release and connected acceptance | Verify current/history status, feed/heartbeat distinction, exposure/protection, failures and mobile/read-only layouts in the browser. Require complete release evidence before proposing installation. Preserve original account. Then observe full connected sessions and lifecycle under the existing policies. |

The [December 3 host results](PAPER_ENTRY_SERIES_HOST_20261203.json) now verify the
repaired `fa21f7a` entry and repeated-entry series in one immutable image at
2 CPU/2 GiB. All three series trials completed one entry/exit and verified flat
accounting; minimum native budget-minus-transport margin was 3.709 seconds.
The source container exited 0 without restart/OOM or memory-limit events. The
[report-contention repair](PAPER_REPORT_CONTENTION_20261203.md) therefore has both
the focused local regression and this bounded host result. The earlier failed
`40859aa` proof remains failed; it is not reclassified.

The user now authorizes completing the remaining steps and resuming daily PAPER.
[Continuous same-owner recovery](PAPER_CONTINUOUS_RECOVERY_20261203.md) passes
locally for CALL and PUT: three paid round trips, two abrupt owner deaths,
unknown-to-held reconciliation and protective exit, normal five-minute slots,
concurrent publisher/reports and no clock jumps. Existing entry tests remain
complete. The [host rehearsal and authentication](PAPER_MIGRATION_HOST_20261203.json)
now pass in the same qualified image. Migration/publication preserve the copied
financial history and leave the original account unchanged. The current account
has 9,412 events and 7,577 snapshots; those counts alone are not loaded-latency
proof. [Continuous recovery passed](PAPER_RECOVERY_HOST_20261203.json) at
`trade-bot-recovery-check-ubosoh6d`: both cases completed three paid round trips
and verified flat accounting; exit 0, no restart/OOM and no memory-limit events.
This gate is complete and does not need an unchanged rerun.

The [paused account handoff](PAPER_ACCOUNT_HANDOFF_20261203.md) now implements
verified durable backup, explicit original-account migration, new-code retention
after an uncertain migration, migrated owner/display verification and installation
without scheduler resume. The same exact retained-read-timeout predicate is used
before and after migration; no generic clear was introduced. Newer helpers can
operate a separate clean checkout of the qualified runtime without rebuilding it.
This is local implementation evidence behind the unchanged release-promotion
block, not an installed/resumed service.

Provider preflight on `fa21f7a` subsequently stopped before market reads on a
changed equity response schema. The [December 3 repair](PAPER_SCHEMA_IDENTITY_20261203.md)
accepts the specifically reviewed required symbol and enforces agreement with the
nested quote. [Both actual catalogs now capture](PAPER_PROVIDER_HOST_20261203.json)
in the same repaired `b6c3b15` image. Their after-hours freshness flags remain false;
do not repeat the unchanged compatibility check or count it as fresh trading input.
The old image's entry/recovery/migration results remain valid for that image;
they do not qualify changed application code. Continue supported-history/load and
endurance promotion, explicitly identifying the repaired immutable artifact,
then finish the original-account handoff. Catalog checks do not install or resume.
The attempted workload was [declared flat retained history](PAPER_HISTORY_BOUNDARY_20261203.md):
10,000 native venue snapshots and 2,500 original mixed/Scope input packets before
three active same-owner trades, fault recovery, protection and concurrent reports.
That host helper accepted the exact already-built repaired image for the isolated
diagnostic, with no rebuild, account mount or inherited qualification. It cannot
turn an old image's proof into a new release pass. Entry and full-release gates
remain separate. Keep intentional crash-related diagnostic gaps distinct from clean-run terminal
proof. The first migration-helper startup failure is preserved; its repaired
host rehearsal does not need repeating without a source or artifact change.

Resize and saved SHADOW health observations are complete. Continue source work;
do not ask the operator to repeat this inventory or clear either halt. Do not
serialize useful offline work behind an unnecessary operator question.
[Resource implementation/review](PAPER_RESOURCES_20261129.md)
does not qualify the entry path. Do not trade an open runtime fault for cosmetic UI work; include the UI
in acceptance once its operating states are accurate.

## Evidence and stop conditions

Every substantial work item has a short decision record: failed observable,
artifact/config, official versioned reference, alternatives, hypothesis and
falsifier, representative check and measured result. Review the completed diff
for correctness and complexity before publishing it. Test relevant invariants and
failure recovery; a large passing test count cannot close an untested workload.

The existing targets include original strict quote/plan deadlines, no ambiguous
resubmission or duplicate accounting, protection independent of entry/model work,
p95 source-quote age at admission at most five seconds with an adequate declared
sample plan, and accounting for every scheduled decision slot. Measure acceptance
age separately. Full-session operation must include actual evaluation, not only a
running container or an active timer. The previous proposed connected scan target
is 99% after warmup; retain all outages in the report denominator. Two consecutive
scheduled sessions without manual repair are the existing operational acceptance
target, not a profitability claim; a connected entry/exit remains a separate gate.

A single or three short passes do not establish a latency percentile. The existing
2x spawn-budget heuristic and zero-memory-max-event rule are diagnostic constraints
under review; they are not calibrated release SLOs. Do not relabel failed historic
runs after changing a test criterion.

Stop a qualification run on its declared failure and retain the result. Repeat
unchanged code only for a predeclared variability/causality experiment. New resource
settings are a separate measured candidate. Authentication/host limitations are
reported explicitly; never fabricate connected evidence or claim remote execution.

## Decisions belonging to the user

Ask for spending/hosting tradeoffs once actual capacity and prices are known,
material strategy/product choices, or original source documents that cannot be
retrieved. Normal coding, official-source research and reversible offline checks
remain authorized. Resolve the one-position product text versus enrolled two-play
cap before changing a future enrollment; preserve existing limits meanwhile.

The server remains operator-managed. `main`, `feat/event-awareness-baseline`,
newer work and draft PR #1 metadata are preserved. Current host instructions live
only in [PAPER_NEXT_SESSION.md](PAPER_NEXT_SESSION.md).
