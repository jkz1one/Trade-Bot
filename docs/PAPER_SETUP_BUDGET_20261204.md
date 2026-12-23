# Separate fixture preparation from trading deadlines

December 4, 2026. The [latest host attempt](PAPER_SETUP_TIMEOUT_HOST_20261204.json)
failed in CALL preparation, before the entry repair could run. The runtime stays
`616d9981928f0b23d62663621934c8712ff3723c`, image
`sha256:0c5cf1719a0bf2864388e9306e6ed9e72905fdd4e42bfc48dd4c1fc80a7d5906`.
This changes test orchestration only; it is not a trading performance repair or a
qualification pass. Current operator instructions remain only in
[PAPER_NEXT_SESSION.md](PAPER_NEXT_SESSION.md).

## Evidence and decision

The child reached 2,477/2,500 inputs and 9,908/10,000 native snapshots at its last
progress update, 590.269 seconds into ingestion. The 600-second process ceiling
terminated it at 600.119 seconds. History was uncommitted. There were no recorded
restarts/OOM; sampled process RSS was 296,148,992 bytes. This does not diagnose
host CPU versus I/O or establish adequate steady-state capacity.

The previous runtime prepared this workload in 562.805 seconds, leaving too
little margin for another host run. The [paired parsing repair](PAPER_HISTORY_PREPARATION_20261204.md)
already removed measured duplicate ingestion work. The new application change
only affects screening, which this attempt never reached. Repeating the same
600-second setup or rebuilding its unchanged application would not discriminate
the outstanding entry hypothesis.

Preparation uses accelerated fixture clocks before the measured continuous
lifecycle. Its purpose is to create the declared native history, verify/commit it,
add diagnostic volume, migrate the disposable telemetry store and prepare the
display. Its completion time is not a production feed-ingestion or entry SLO.
The latest rate suggests roughly 596 seconds for ingestion alone, before the
remaining preparation work; that extrapolation is not a guaranteed runtime.

Choose a fixed 900-second setup ceiling: 50% more than the failed allowance,
with room beyond both observed setup results for commit/verification and host
variation. Keep all 2,500 inputs, 10,000 snapshots, 112 MiB diagnostics, native
lineage/restore checks and required preparation evidence. Do not reuse the
uncommitted failed database. Active trade/recover/protect remain 720/75/90 seconds;
quote/plan/acceptance deadlines, model budgets and loss controls do not change.
A setup timeout or missing preparation evidence still stops before trading.

Increasing capacity or adding another ingestion optimization would need a new
profile to justify it. Synthesizing rows or reducing the workload would change
what is being tested. Removing all time bounds would hide hangs. A separate,
finite setup allowance is the smaller change needed to reach the actual runtime
check; it makes no ingestion-speed claim and does not reclassify old failures.

## Reuse the exact existing image

`paper-candidate-check.py start` now accepts an explicit runtime checkout/image
pair. It calls the existing pinned-image validator, retains separate clean
worktrees for the helper and runtime, and records both identities. The detached
worker rechecks source identity and image contents before starting any workload.
A missing, tagged, dirty, non-ancestor or mismatched image/source fails; there is
no fallback rebuild. The ordinary build route remains available.

The recovery check uses the existing hashed, read-only test overlays. The
application/dependencies and image remain unchanged. Entry and entry-series also
receive the retained runtime checkout, so a newer helper cannot silently use its
own commit as the runtime or break the series' entry prerequisite. All three
stages use one immutable image and advance only after the prior proof passes.
The final status still independently rechecks every stage's identity and proof.

The worker's outer ceiling becomes 3,900 seconds: two maximum phase totals of
1,785 seconds plus 330 seconds of startup/cleanup allowance. The candidate waits
at most 4,050 seconds for recovery; entry/series retain 600/1,500 seconds. The
service ceiling becomes 7,800 seconds, covering all stage budgets, the ordinary
route's existing 1,200-second build bound and 450 seconds of other overhead.
These ceilings do not predict completion time. There are no automatic retries.

Python 3.12 [subprocess documentation](https://docs.python.org/3.12/library/subprocess.html)
states that `Popen.wait(timeout=...)` raises on timeout and does not kill the child;
the runner therefore retains explicit process-group TERM, wait, KILL and reap
handling. Its negative exit code records signal termination. The
[systemd 255 service contract](https://www.freedesktop.org/software/systemd/man/255/systemd-run.html)
keeps the transient worker managed independently of the launching shell;
`Type=exec` and disabled environment expansion remain explicit. Stopping the
controller is not proof of stopping a Docker worker, so its existing exact-worker
identity/isolation cleanup is retained as a separate boundary.

## Validation and implementing-agent review

[316 focused tests](PAPER_SETUP_BUDGET_VALIDATION_20261204.json) pass, zero failures
or skips, in 19.11 seconds. The deadline regressions use a virtual monotonic clock:
the same 620-second simulated setup fails with the old 600-second ceiling and
advances with the new one. Setup beyond 900 seconds, trade beyond 720, recovery
beyond 75 and protection beyond 90 terminate/reap the child, record failure and
never start a later phase. A successful process without completed preparation
proof cannot advance. These are control-flow checks, not host timing evidence.

Pipeline tests cover separate retained helper/runtime worktrees, passing all
three stages with no build, passing the runtime through entry-series, missing or
changed images, changed/foreign runtime, partial/tagged pins, stage failure,
cleanup, no replay and re-verification of final receipts. Existing recovery,
soak-host, promotion and continuous/loaded workload boundary tests also pass.
Scoped lint and whitespace checks pass. All 343 application files exactly match
the operator-observed image's application manifest; no runtime/dependency change
or repeat of unrelated application tests is needed for this helper repair.

The implementing agent separately reviewed the diff for timing boundaries,
identity retention, detached-worktree lifetime, missing-image failure, stage
ordering and no implicit deployment/resume. This is not an independent audit.
The failed evidence stays failed. Loaded entry/recovery in this image is still
unverified; duration/full-release qualification, providers, account handoff and
connected daily PAPER remain subsequent work. The original account, holds,
limits, timer, main, protected branch and draft PR metadata are preserved.
