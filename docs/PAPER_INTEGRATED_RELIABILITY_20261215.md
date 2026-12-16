# Integrated PAPER reliability check — December 15, 2026

This is the next bounded investigation under `DELIVERY_PLAN.md`, authorized by the
user's request to harden the complete system. It does not authorize deployment,
resume, account changes or LIVE trading.

## Decision before implementation

The failed `d2bbcb7` duration reached six round trips before publisher capture
timed out. Repair `88eb887` separates private display construction from the source
read transaction. Its short check combines financial history with synthetic page
padding. Dense native market history is exercised separately in CALL/PUT recovery.
Neither check establishes the combined cost of those histories while execution,
publication and dashboard reads overlap. Three local cold reads also consumed
1.665–1.850 seconds of the unchanged two-second observer allowance.

The discriminating check reuses native history preparation and the existing
six-lifecycle fixture in one disposable owner: 2,500 retained market packets per
input table, 10,000 flat snapshots, six real native entries/exits, 66 paid fixture
responses, all 72 decision slots, concurrent publication/read observations, then
fresh-process accounting and checkpoint verification. Synthetic interslot jumps
only accelerate preparation and waiting; entry deadlines remain real elapsed.
The complete run is bounded to 1,200 seconds; preparation progress is retained.
First failure stops acceptance, retains the failing boundary and changes the
next action. It is not a continuous-duration or authentic-provider qualification.

Use a 250-input/1,000-snapshot wiring check first, capped at 300 seconds, then one
full-volume check if wiring passes. No repeated unchanged full-volume run is
authorized by this experiment. Capture timings, counts, original exceptions and
terminal state even on failure. Local tmpfs and two-CPU affinity results are
explicitly separate from the host's Docker CPU quota, disk and 2-GiB limit.

Keep the existing design until evidence discriminates among: (1) selecting only
required history for current views; (2) a targeted measured reducer/query repair;
(3) an explicit capacity increase. Do not add another cache, silently discard
history, enlarge admission deadlines or weaken accounting to manufacture a pass.

## Failure containment review

The publisher already fences new entries and leaves native protection running
after a publication failure. Preserve that behavior. Cancellation drains background
publishing before releasing leases. A blocked operating-system call is a separate
shutdown risk, not proof that current exception handling is absent. Extend the
existing bounded interruption/fault checks only where a specific gap is shown.

SQLite rollback-mode readers delay the writer's exclusive commit phase; one
consistent source transaction must be short. Python cancellation is cooperative
and timeout cleanup can extend elapsed waiting. These documented behaviors guide
the lock/overlap and shutdown checks:

- https://www.sqlite.org/isolation.html
- https://docs.python.org/3.12/library/asyncio-task.html#asyncio.wait_for

Results, changes and implementing-agent review will be recorded after the
experiment. No independent human review or full-system hardening is claimed.

## Reproduced result and revised boundary

The first 250-input wiring run failed after 139.874 seconds. It completed six
native round trips, 12 fills, 66 paid responses, all 72 decision slots and 90
publication/read observations. Its fresh reader failed after 2.229 seconds with
`STORED_EVIDENCE_UNAVAILABLE`. No full-volume or endurance rerun followed.
An original-deadline trace locates the interruption in paid-cost proof replay.
A separately labelled diagnostic profile (not acceptance, relaxed diagnostic
deadline) attributes 3.392 of 4.484 profiled seconds to the 66 paid-cost proofs.
Warm in-process validation reuse had hidden this cold-reader cost.

Select a materialized, verified dashboard view with a dedicated verification
process. The publisher captures consistent native rows, releases its source read,
then gives only that private display to a persistent worker. The worker performs
the existing full accounting verification and records its derived projection.
Dashboard requests verify the publication's identity and content, then render
that projection with current freshness checks. Native execution, recovery and
stopped journal audits continue to use the original native verifier.

The derived projection is signed with Ed25519 using the already pinned
`cryptography` dependency. Its signature covers the projection, verification
clock, publisher binding and a digest of every display schema/row. The public key
is publisher-owned and readable by the dashboard; the private key is accessible
only to the publisher identity. A changed raw row, projection, receipt, key,
binding or signature fails closed. Neither the projection nor its key is an order
authority. No credential/provider access is added. Private pending files and the
last complete publication remain available after a failure.

Keep the original 5-second publication and 2-second dashboard allowances. Full
background verification uses the remaining publication allowance, rather than
the HTTP request's 2-second allowance. The worker can be terminated and reaped
without releasing a live native execution transaction: it only opens the private
display. Do not automatically restart it or resume entries after failure. Existing
entry fencing and independent protection remain in force. Bound process startup,
IPC, response size and cleanup; report the failed worker stage.

Alternatives: another cache expansion leaves cold reads history-dependent;
increasing HTTP deadlines prolongs unavailability; increasing CPU alone leaves
full replay on every cold request. Precomputing the entire HTTP response would
require a second implementation of current freshness/pagination semantics.
Instead reuse the existing renderer and verified accounting types. This adds a
small signed-artifact and process boundary, to be tested for tampering, failed
publication, cold restart and forced worker termination before repeating the
bounded integrated check. The selected capacity remains a qualification question,
not a promise that worker isolation creates more CPU or memory.

Official behavior relied on: Python 3.12 `Popen` starts an isolated subprocess;
timeout does not kill it automatically, so the owner must kill and wait explicitly.
Ed25519 verification raises `InvalidSignature` when content/signature differs.

- https://docs.python.org/3.12/library/subprocess.html#subprocess.Popen
- https://cryptography.io/en/50.0.0/hazmat/primitives/asymmetric/ed25519/

## December 16 continuation and prospective qualification

The 18 targeted installed-package checks now pass, including a stopped worker,
exited worker, damaged raw rows/projection/receipt/signature/key, startup failure,
last-publication retention and explicit recovery with two held plays. A cold
import trace took 6.931 seconds, mainly loading the model SDK through stored-schema
verification. Those schemas remain part of verification. The worker now completes
a bounded ten-second READY handshake before source capture; the normal publication
still has five seconds, its source read has half a second, and each dashboard read
has two seconds. Startup is measured separately. The worker receives only locale,
PATH and numeric-library thread settings; no model credentials/environment.

The repaired 250-input/1,000-snapshot wiring case passed in 203.289 seconds: six
native round trips, twelve fills, all 72 slots and 90 concurrent observations.
Fresh-process accounting took 0.644 seconds. Minimum entry budget/transport ratio
was 2.658. This result is local installed-package/two-CPU-affinity evidence only.
The first observation's total includes startup; subsequent instrumentation separates
startup and publication, and preserves the exact earlier harness with its hashes.

Before the full-volume experiment, declare the following gate: 2,500 native input
pairs, 10,000 flat snapshots, six original-deadline round trips, 66 fixture model
charges, 72 accounted slots, 90 successful publication/read pairs with measured
execution overlap, cold accounting and native checkpoint verification. Keep the
existing 256-MiB synthetic padding and three writer-release probes as additional
publication checks. Require at least 20% unused time allowance in every combined
observation: source capture <=0.4s, publication <=4s, dashboard read <=1.6s. Preserve
the existing native-entry budget/transport ratio >=2. These are prospective finite
sample thresholds, not statistical tail/reliability claims. Full-volume preparation
and validation are bounded to 1,200 seconds; individual deadlines do not increase.

The host candidate's financial-history gate now uses this same combined workload
and hashes all its harness dependencies. It stops before recovery/endurance if any
volume, accounting, overlap, publication, cold-read or margin requirement fails.
The immutable host image must still establish memory/CPU/I/O margin and continuous
duration; local affinity and process RSS cannot establish container capacity.

The next host entry-series/duration qualification also requires at least 20% of
the worker's memory limit to remain above its measured cgroup lifetime peak, with
no max/OOM events. This is a prospective operating-envelope requirement for the
new candidate, not a claim that no-OOM means adequate margin or that reclaimable
cache caused an earlier failure. The existing 2-CPU/2-GiB allowance is unchanged.
A failed margin gate must lead to measured sizing/simplification before endurance;
no risk, capital, model-cost or quote-age control changes with capacity.

## Full-volume failure and admission investigation

The first full combined run failed after 612.703 seconds, including 451.341
seconds of preparation. It retained 2,500 input pairs and 10,000 seeded snapshots,
then completed four round trips/eight fills before the fifth entry became
`UNKNOWN`. There were 49 paid calls and 64 verified publication/read observations.
The failed native handoff had only 0.905 seconds left and timed out at 0.915
seconds. Settlement/reservation time increased from 0.487 seconds on the first
entry to 2.482 seconds on the fifth. A dashboard read also reached 1.619 seconds,
above the declared 1.6-second operating-margin threshold. This is a failed run,
not qualification, and no host endurance launch follows it.

Preserve the failed owner, venue and receipts unchanged. The next discriminating
check profiles read-only retained accounting and a separate disposable native
admission run. The question is whether growing immutable-proof replay, repeated
current-state validation, source I/O or scheduling consumes the admission budget.
Do not expand a cache, move a deadline or increase capacity before locating the
cost. The installed retained-data diagnostic finds warm history at 0.030–0.049
profiled seconds with 49 proofs occupying 5.8 MB, compared with a 4.377-second cold
scan. This rules out continuous wholesale cost-proof replay in that warm path;
it does not yet locate the admission regression. These profiles include profiler
overhead and are diagnostic only.

The separate disposable admission profile completed all six round trips. It
shows six `history()` calls and thirteen accounting reconstructions inside each
paid preparation, with growth as fills accumulate. That is measurable work, but
the combined test also placed the dashboard renderer on a thread in the native
owner process. Deployment's dashboard reader runs in a separate process. Python
3.12 documents that `asyncio.to_thread()` does not normally isolate CPU work from
the GIL: https://docs.python.org/3.12/library/asyncio-task.html#asyncio.to_thread.
The prior in-process result remains failed stress evidence; it does not by itself
establish the timing of the deployed process arrangement.

The v4 combined harness therefore uses one persistent installed reader process,
alongside the native owner and private-display verifier on the same two-CPU
allowance. It measures the complete read transport, keeps its original two-second
bound, records process identities and includes the new helper in artifact hashes.
The small wiring case is the first discriminator, followed by the same full-volume
case if it passes. All entry, observation and margin gates remain. No native
admission/caching change is justified until this comparison resolves the effect.

The broader installed regression run recorded 448 passes, one UID-mapping skip
and two failed helper stubs still writing the old result filename. The corrected
recovery/gate file subsequently passes all 113 checks, including the new process
identity requirements. Forced worker exit/stall with held plays passed in the
broader run. Implementing-agent review also found that malformed worker success
messages should be rejected before publication; required fields/types/ranges are
now checked, with a focused regression before the next immutable build is used.

The process-reader wiring case fails after 194.352 seconds at the sixth entry:
native transport had 1.070 seconds remaining and failed at 1.092 seconds.
Dashboard maximum read fell to 0.253 seconds and 71 of 79 reads overlapped native
work. This establishes that renderer contention was real but not the sole entry
problem. The native approval profile records almost one million calls on the
sixth paid preparation, including six current-history reads and thirteen accounting
reconstructions. Another unchanged volume/endurance run is not justified.

Select a targeted removal of duplicate work within each synchronous prepare/begin
call. Prepare reuses its freshly read financial history for loss recognition,
protection and current-account review, then rereads after inserting its reservation.
Begin reads its own reservation-excluded account and separately refreshes full
loss attribution; its protection/current-account checks reuse that same call's
fresh view. Each boundary still reparses the supplied request defensively and
checks stored receipts, current quotes, sessions, losses and original deadlines.
Internal receipt review accepts that freshly parsed packet without running a
second identical packet preflight. Nothing survives the call/transaction, and
native dispatch does not reuse prepare's account. Public review still validates
untrusted nested model copies. The simpler alternative is to keep the repeated
reads, but it has now failed original leases; extra CPU does not eliminate serial
validation, and larger global caches would not remove this repeated current-state
work. First test financial/failure boundaries and exact before/after reservation
reads, then repeat the small combined case before full volume.

The installed call-local reuse revision passes 253 targeted financial, admission,
loss, recovery and worker checks. Its small combined case completes in 226.866
seconds with six round trips, twelve fills, 66 paid responses, all 72 slots and
90 verified observations; 82 reads overlap native work. Fresh-process accounting
takes 0.787 seconds. The smallest remaining-budget/transport ratio is 2.099.
The full-volume case is running on the same installed application and harness.

Review found that memory pressure from combined financial history must be checked
before proceeding to recovery, rather than only in later entry containers. The
host gate now requires the same 20% lifetime-peak headroom immediately after the
combined case and after each loaded recovery case. The 371 affected resource/gate
checks pass. An unsigned legacy display is also tested: its reader stays unavailable
until explicit native republication creates the verified projection and key pair;
that check passes without modifying the source account.

The broader compatibility run records 173 passes and three failures: one native
Scope observer exceeds its availability requirement, and both real installed
model-worker cases exceed their original five-second lease before returning a
response. That run shared the executor with full-volume preparation, on distinct
CPU affinities but with an unknown aggregate CPU quota. Preserve all three failures.
Do not attribute them to contention without a check. Once the combined run ends,
repeat only these three cases with no competing qualification process, bounded to
180 seconds. This explicit variability experiment distinguishes a reproduced
standalone boundary failure from the extra test load. It does not waive a target-
host deadline or establish production capacity. A reproduced failure requires
localized timing/profile evidence before another repair; a pass is recorded along
with the original failed denominator, not substituted for it.

The current full-volume run fails after 722.956 seconds (586.749 preparation),
with five successful original-deadline entries and 64 successful observations.
Observation 65 exhausts three source captures at the unchanged half-second bound,
inside `execution_events`; the final attempt reads 6,038 rows/4.78 MB before
interruption. A later direct native-journal check corrects the last published
view: five round trips/ten filled orders completed and final positions are empty.
The earlier inference of a remaining held play was based on the preceding display,
which raced the native protective close. The fifth entry now has 2.650 seconds
remaining for a 0.525-second successful native transport, so this failure is at
the publication boundary rather than the prior admission timeout. Preserve the
entire failed owner and venue. No full-volume or endurance rerun follows unchanged.

The isolated three-case variability check records one pass (Scope report) and
two reproduced model-worker timeouts in 51.14 seconds. The two failures require a
separate cold import trace; SDK/schema initialization is the concrete suspected
cost, not an excuse to widen the five-second request lease.

For source capture, run one read-only diagnostic against the retained failed
owner: a profiled isolated capture, then three shared-interpreter captures and
three separate-interpreter captures under the same bounded pure-Python competing
work. Each capture retains the original half-second allowance, with a 60-second
outer experiment bound and source-file hash equality. This is a mechanism probe,
not native trading or capacity qualification. It distinguishes per-row capture
work from interpreter contention. Compare a native SQL/in-memory bulk projection,
moving capture into the existing publication worker, and additional CPU only if
the probe supports that choice; no extra cache or new deadline is proposed.

The capture probe preserves the source hash. The isolated profiled capture takes
0.132 seconds; all three captures competing in the same interpreter time out.
Separate-process captures take 0.159 and 0.117 seconds, then one also times out at
0.538 seconds. Process separation improves this sample but is not a sufficient
standalone qualification. The profile records 241,969 calls for 13,219 rows,
including almost 98,000 Python size checks. Before selecting another process
boundary, compare SQLite's existing native table projection into a private,
bounded in-memory database, with the same transaction/deadline and row selection.
This removes Python row conversion/size bookkeeping while the source is pinned.
No disk materialization may run while the source is attached. SQLite documents
that `:memory:` remains private to its connection and disappears on close; attached
read-only source transactions remain the consistency boundary. Test all selected
values/row IDs and release-before-disk semantics if this alternative is selected.
References: https://www.sqlite.org/inmemorydb.html and
https://www.sqlite.org/lang_attach.html.

The installed model-child import trace takes 11.646 seconds, including 5.821
seconds importing `agents`; the original request lease is five seconds. The
child uses the Agents SDK solely for structured-output schema construction and
validation, while actual calls already use the OpenAI Responses client. Comparing
the pinned Agents implementation with the pinned OpenAI SDK's
`openai.lib._pydantic.to_strict_json_schema` produces identical schema objects and
hashes for all eleven installed output models. Both use Pydantic for validation;
the Agents implementation passes `strict=True` for these BaseModel outputs.

Select the existing Responses SDK schema converter and strict Pydantic validation
for these bounded workers, retaining the legacy Agents trader unchanged. This
removes an unnecessary framework import rather than prewarming a credential-bearing
model process or widening leases. The SDK converter is an internal API: runtime
pins and exact equivalence tests across all eleven schemas are required before
dependency upgrades. Malformed output remains a sanitized protocol error with
observed usage retained. First verify schema/strict-validation parity and the two
reproduced real-worker cases, then relevant model-accounting/failure regressions.
The local installed SDK source was inspected before this decision; a faster import
alone is not sufficient proof that the original worker request completes.

The native SQL capture probe takes 0.037 seconds in isolation, but still times out
in all three shared-interpreter trials. With a separate interpreter, all three
complete at 0.101, 0.059 and 0.221 seconds under the same competing work. Select
both established boundaries: use SQLite to capture the selected tables into a
bounded private in-memory database, and execute capture in the existing dashboard
worker. Release/detach the read-only native source before backing those private
pages to disk. The parent retains binding/identity checks, final projection and
atomic publication; the worker also retains its separate private accounting job.
There is still one child per publisher and no reusable market/account cache.

This revises the earlier worker permission description: it now reads only the
bound native journal with SQLite `mode=ro` for capture, and verifies/signs private
display files. It never acquires the native owner lease, opens execution authority,
reads credentials or invokes a provider. Bound paths, message fields, deadlines,
failure receipts and process cleanup must cover both operations. Capture failure
still retains the pending publication and last complete display, fences entry and
leaves protection running. Reject malformed capture replies before publication.
The original source-read/publication allowances and retry count stay unchanged.

The SDK repair passes all 27 focused checks in 33.29 seconds, including exact
schema equivalence for eleven model types, strict/Decimal validation, sanitized
invalid output, an Agents-free worker import, and both reproduced five-second
real-worker cases (including the deliberately stalled interpreter finalizer).

The first worker/capture regression batch records 50 passing cases before its
declared 300-second outer test budget terminates the unfinished batch. This is
partial regression evidence, not a passing test invocation. It includes all new
worker failure/protocol/tamper cases; uncompleted cases are not counted as passes.
The final capture revision then passes 12 focused transaction/memory/lock checks
in 93.16 seconds. These verify source read-only enforcement, consistent generations,
release before disk I/O, fresh retries, unchanged native files and bounded capture
pages. Held-position exit/restart cases and revised combined runs remain pending.

Both failed full-volume owners, venues and reports have a verified persistent
checkpoint: `Trade-Bot-Integrated-Failure-Evidence-2026-12-16.tar.gz`, SHA-256
`220d366cf6fcd3dd59978ecab6a00c086cb62f792d5dad54a50619626b729a36`.
The archive contains 35 files, each checked against its retained SHA-256 manifest;
its saved Library ID is
`libfile_fde3_f-b6edfc6fa7848191b7d6ca584388d59d_9b50f58d996c8191b210841dcc26f9f9`.
Only disposable offline fixture credentials are present. The older raw tmpfs copy
was released after this verified save; the failed state remains in the archive.

On the final capture revision, both actual connected-runtime fault cases pass in
175.12 seconds: force worker exit or stop with two held plays, fence new entry,
continue independent native protection, reap the failed child, explicitly recover
the publisher, restart and reconcile exits. These use offline provider/model
fixtures through the real runtime/publication loops; they do not establish live
provider operation. The revised 250-input combined workload is now the next gate.

Implementing-agent review checks the new capture path separately from its code
construction: only the bound native journal is attached with `mode=ro`; the
consistent capture commits to a private in-memory database and detaches the native
source before disk backup. SQLite page allocation and IPC replies are bounded.
Failure rolls back/discards the entire private capture before any bounded retry.
The same publication worker performs capture and private verification; parent
identity/binding/checkpoint tests and atomic install remain. Native financial and
recovery verification do not trust the signed display. Private schema construction
uses the pinned SDK with exact eleven-schema parity, while original deadlines,
unknown-cost treatment and credential isolation remain. This is implementing-agent
review, not an independent human audit or full-session qualification.

The revised small combined run completes six round trips/twelve filled orders,
66 paid responses, 72 slots and all 90 verified observations in 282.604 seconds,
but correctly fails the native-entry operating-margin gate. The sixth handoff
takes 1.749 seconds with 2.885 seconds remaining (ratio 1.650, below 2). All captures
succeed first try; maximum capture/publication/read times are 0.271/1.534/1.058
seconds. The native child's retained trace locates 1.548 seconds (1.514 CPU seconds)
before REQUEST, compared with 0.117 seconds from REQUEST through COMPLETE. No
full-volume run follows this failure. This is completed trading functionality
without the required entry margin, not acceptance.

A fresh native import trace is 0.732 seconds and loads only local native contracts,
Pydantic and standard-library dependencies. This is separate from the repaired
model-worker SDK import. Most startup work builds nested schema definitions. Before
adding a prewarmed native-process lifecycle, compare the documented Pydantic
`defer_build` setting in an isolated diagnostic child: three baseline and three
deferred child calls on disposable copies of the retained venue, replaying an
already recorded intent idempotently with the same five-second process bound.
Require identical acknowledgments, unchanged originals and no validation bypass;
measure total child elapsed time including first request validation. This is a
bounded 60-second mechanism comparison, not a new integrated qualification. If
deferral merely moves the cost or changes behavior, reject it. Prefer that smaller
repair over persistent process state only if the measured result supports it.
Pydantic documents deferral of validator/serializer construction until first use:
https://docs.pydantic.dev/latest/api/config/#pydantic.config.ConfigDict.defer_build.

Before the next full combined check, require each capture to complete on its first
attempt as part of the declared margin gate. A successful retry after an expired
source lease cannot establish 20% unused read allowance; runtime retry/recovery
behavior itself remains supported and separately tested.

The first native-startup probe incorrectly expected an already attempted order to
return an idempotent acknowledgment. The venue intentionally rejects all order
replays: all six diagnostic children reject, with every copied venue and the
original unchanged. Retain that failed experiment; it is not acceptance evidence.
Correct the probe by creating a fresh disposable venue through its normal
constructor for each case and using the original first approved intent. Require
one expected OPEN order and exactly one submit per copy, not equal random order
IDs. This changes only diagnostic setup; the no-replay rule remains untouched.

The corrected six-case probe records one expected order per disposable venue and
leaves the retained original unchanged. Baseline children take 0.887, 0.545 and
0.424 seconds; deferred children take 1.700, 0.815 and 2.100 seconds. Deferral moves
schema construction into validation/acceptance and is slower in this finite sample.
Reject it. No production model configuration or native worker code is changed by
this diagnostic. The existing no-replay rule remains covered by the first probe.

The unresolved boundary is native child cold-start margin under actual concurrent
load. This executor's whole-child times vary substantially, and it has only CPU
affinity evidence, not the target Docker CPU quota/cgroup/disk contract. A warmed
native worker adds ownership/readiness/cleanup state and cannot be justified from
an unqualified CPU comparison alone. The next necessary capacity discriminator is
the same immutable candidate's bounded workload on the target host, retaining the
2x entry margin and every other gate. This is a diagnostic handoff, not a claim
that the failed local margin is acceptable or that duration may begin. Finish the
affected regressions, pin the candidate and let the existing host controller stop
at the first failed combined/recovery/entry boundary. No original account, hold,
budgets, deployment or LIVE state may change. A failed target margin requires the
next measured native-startup/capacity decision before any endurance launch.

The final installed SDK/model and recovery-gate regression batch passes 315 tests
in 68.49 seconds. This includes all four judgment paths and rejection of a
combined-margin receipt that used a source-capture retry. It does not supersede
the failed integrated workload or establish target-host capacity.

The remaining publication regression selection passes 18 tests, with one
cross-UID privilege skip, in 124.16 seconds. A separate 60-second check of the
revised private-build fault-injection wiring uses the retained small owner,
expecting the unchanged capacity gate to reject its 26,337,280-byte source after
three publications. Instead the first publication times out at worker verification;
the original source is unchanged. Keep this earlier failure, pending private DB
and exclusive-writer probe. It is not a capacity pass or an integrated retry.
The next bounded discriminator is one fresh-worker verification of a copy of
that private pending DB using the original five-second verification ceiling,
retaining startup and execution timing. This separates a persistently expensive
verification from combined-phase timing variability without changing native
history, deadlines or production code. A success cannot promote the failed run.

The fresh worker verifies that private copy in 4.150 seconds after a separately
measured 3.887-second startup. It reconciles all twelve fills and no held plays.
This exposes a second margin risk: cold financial-proof replay, which takes much
longer than the same long-lived worker's last five warm checks (0.426–1.054
seconds). The injected 0.6-second private build plus capture/projection leaves too
little local publication margin. Do not rerun it unchanged or count standalone
verification as a publication pass. The target candidate must pass this existing
cold-worker/private-build boundary as well as the native-entry margin on its actual
resource contract. Extend the helper's failed receipt to retain the publication
stage, capture metrics, worker failure and actual exclusive-writer probe count;
the old failure incorrectly left that count at zero because it updated only after
successful publication. This is evidence retention, not a deadline or gate change.

## Candidate review record

[Machine-readable validation](PAPER_INTEGRATED_RELIABILITY_VALIDATION_20261216.json)
retains each test denominator, overlapping selection, prior failure, artifact
identity and experiment outcome. The final installed app matches all 349 source
files and 60 runtime pins, manifest
`4dcabd0fae3dc9df1302e9286ae4cb4c8d81cd9f7b942447604fb79f6eed7f0f`.
The current wheel hash is
`d6cf907a89e0b015622f6364d9b2a95d991a24f6df345de3189e0a5b5f15dd89`.
Local Python 3.12.16 is not the target image's pinned 3.12.15; Docker/cgroup/disk
qualification remains host-only. Changed Python files parse and `git diff --check`
passes. The final receipt-only harness change does not alter application bytes or
gates; it has syntax validation, not another workload pass.

The latest failed owner, pending private display, verification copy and local
results are saved in `Trade-Bot-Candidate-Evidence-2026-12-16.tar.gz`, SHA-256
`3b4caa27cd7c1fbf7eeb6f55723d1259f00a7118a6dadf170379a75f2d4df6b8`,
Library ID `libfile_fde3_f-a549623190f48191809a6f5ad707f877_9b50f58d996c8191b210841dcc26f9f9`.
All 117 archived files were read back and checked against their manifest. This
preserves failures; it does not promote the candidate. Implementing-agent review
is complete for this bounded handoff. Acceptance remains **NOT MET**.
