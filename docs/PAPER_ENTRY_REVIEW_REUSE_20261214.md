# Entry review reuse: bounded repair decision

The [supplied host receipt](PAPER_ACCUMULATED_MARGIN_HOST_20261214.json) falsifies
host readiness of `30b140d4a48f972ddda3444f00902833a8a71e76`, image
`sha256:82a5bd0e6dfaa25db38f114b465cbefa2a5c43194fae956a24e515c917dcb707`.
The new short gate completed six native round trips, 66 model calls and 72/72
decision slots in 159.24 seconds, but the sixth entry had 1.471569 seconds left
for 0.794689 seconds of transport: below the unchanged 2:1 margin. The gate
correctly stopped before loaded recovery and endurance. This is not a timeout,
OOM, successful candidate or qualification of the later gates.

## Evidence and decision before implementation

A read-only profile of the previous local six-entry owner found warm financial
history reads at 0.078–0.086 seconds and successful original-approval cache hits.
A separate instrumented fresh six-entry experiment found 20 original packet
preflights inside the sixth settlement. Preflights replay the packet's original
portfolio history; current account reconstruction is separate. The profile
overhead itself caused an UNKNOWN sixth order, retained as a failed experiment,
not performance evidence. It identifies repeated calls, not host latency.

Prefer call-local reuse of a newly validated original packet within one synchronous
review. Keep public input validation, raw receipt/configuration bindings, current
account reconstruction, quote checks, cost checks, session checks and the original
deadline at every existing financial boundary. Private helpers may consume only
the fresh validated packet in the same call stack. They do not preserve authority
across calls, await points, transactions or financial mutations.

Alternatives: enlarging the existing proof caches is unsupported by the measured
warm hits; another long-lived cache adds invalidation/lifecycle risk. Raising
capacity might improve elapsed time but would leave duplicate work proportional
to accumulated model history. Waiving the margin or increasing the five-second
plan window would not repair it. A broader ledger rewrite is not warranted before
testing this smaller correction. If the bounded check remains marginal, reassess
the repeated current-state work rather than launching duration.

## Dependency behavior and discriminating checks

Python 3.12 [cProfile documentation](https://docs.python.org/3.12/library/profile.html)
distinguishes call/cumulative profiling from benchmarking: instrumentation changes
elapsed performance. The native acceptance check must run without the profiler.
Pydantic [model validation documentation](https://docs.pydantic.dev/latest/concepts/models/)
notes that existing model instances normally skip revalidation and frozen models
are not deeply immutable. Installed Pydantic 2.13.5 therefore retains fresh
dictionary validation at execution review and fresh JSON parsing of stored request
payloads before private reuse; no `model_construct`, new global
revalidation setting, or assumption that `model_copy` validated its updates.

First run the existing packet/receipt/current-admission failure tests plus focused
mutated-packet and repeated-review regressions. Install the application without an
editable source path. Then run the bounded six-native-entry fixture with two-CPU
affinity, real elapsed entry clocks and synthetic jumps only between slots, with
a 240-second experiment bound. Require all six fills/exits, all 66 charges,
72/72 coverage, flat accounting, cold verification and the unchanged 2:1 margin.
Local affinity is not the host's 2-CPU/2-GiB cgroup contract. A new image must pass
the actual host gate before any release qualification proceeds. Preserve every
attempt and review the completed diff separately as the implementing agent.

## Separate worker completion defect found by regression

The 295-case regression run passed 294 cases but the native Scope SDK child hit
its original five-second process deadline. A lean installed-child test still
failed; removing unrelated fixture imports did not establish a repair. A traced
repair run and a traced prior-application run both reached successful model return;
the prior application reached `main()` return 0 at 4.463 seconds after child start,
then its parent timed out waiting for exit. Another instrumented repair run passed.
These mixed outcomes are retained, not counted as a clean performance result.

The bounded decision is to finish this private child explicitly after its `main`
has exited the SDK context, serialized and flushed the complete reply. The parent
still requires exit success, bounds the response, checks the receipt and retains
the original deadline. No ledger or execution handles exist in the model child.
Python 3.12 [os._exit documentation](https://docs.python.org/3.12/library/os.html#os._exit)
states that cleanup handlers and implicit stream flushing are skipped; therefore
this boundary is only after explicit SDK close and stdout flush, never in the
account owner. The existing deadline watchdog already uses this child-only exit
mechanism on failure. Raising deadlines or accepting output from a still-running
child would weaken the protocol and is rejected.

The discriminating regression retains the actual SDK mock and five-second lease,
requires a closed-client marker and valid complete reply, and adds a deliberately
slow interpreter finalizer. It must finish without executing that finalizer. The
fixture now uses the installed application rather than prepending a source tree.
Fresh final artifact/native acceptance evidence is required after this code change.

## Completed validation and remaining limits

[Retained validation](PAPER_ENTRY_REVIEW_VALIDATION_20261214.json) binds the final
noneditable application (346 matching files, 60 runtime pins) and every changed
code file. The final native run passed in 146.65 seconds with twelve fills, 66
settled model calls, all 72 session slots, six round trips, flat accounting and
unchanged-file cold checkpoint verification. The parent recovery gate accepted
that receipt. Original plan deadlines and the 2:1 margin threshold are unchanged.
The smallest margin is the sixth entry: 1.901190 seconds remaining for 0.836056
seconds transport, a ratio of 2.274 and 0.229078 seconds above the required reserve.
This is a bounded local pass, not evidence of ample host headroom or reliability.

A single empty-history settlement profile reduces original packet preflights from
14 to 9 and accounting reconstructions from 24 to 19 while preserving all eleven
financial-history reads. These are call counts, not a throughput claim. The prior
application also passes the local six-entry control; it still failed on the host.
An intermediate repair completed all six trades but failed the fourth timing
margin. A wheel build overlapped that run, which is a confounder, not proven
causality. It remains failed. The final artifact was tested without overlapping
builds or tests; none of those earlier results is transferred to it.

The broad 295-case run passed 294 and exposed the child completion issue. It used
matching source imports and is not labeled strictly installed-code proof. The
final installed 105-case boundary run passed 103; its single-option SDK fixture
still inserted source/test imports, then passed after receiving the same lean
installed-child correction. Both final Scope SDK cases pass, including the
deliberately stalled finalizer with a verified closed SDK client. These runs
overlap and must not be added together as a unique-test count.

One regression remains open: the stored Scope observer returns UNAVAILABLE at its
unchanged two-second read limit after scaled exits. A read-only diagnostic of the
retained failed test database reproduces deadline interruption in both the final
and prior installed application during order attribution. Do not claim an
all-green suite or Scope release readiness. The current candidate supports DEGEN;
the Scope stored-report capacity issue is recorded separately, without changing
its timeout or hiding the failure.

The implementing agent separately reviewed the completed diff. Fresh recursive
packet validation precedes every private reuse, no reuse crosses an await/write
boundary, and current receipts/account/market/session/deadline checks remain.
The child exits only after SDK close and explicit output flush; parent size,
lineage, cost, timeout and cancellation checks remain. No new cache, dependency,
schema, accounting formula or risk setting was introduced. Fatal Ruff checks and
`git diff --check` pass. This is not an independent human audit.

Proceed to one new host candidate image through the sole operator procedure.
The unchanged early accumulated-entry gate must pass before loaded recovery.
If it remains marginal or fails, stop and revisit current-state reconstruction or
capacity using the retained timings. Do not launch duration, raise deadlines or
waive the margin to compensate. Host, duration, production-image, migration and
authentic-provider qualification remain outstanding.
