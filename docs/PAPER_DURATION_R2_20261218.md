# December 18 • stopped duration reader investigation

## Decision before changing code

The [terminal follow excerpt](PAPER_DURATION_R2_HOST_20261218.json) supersedes
the [launch](PAPER_REPORTING_R2_START_HOST_20261218.json). On runtime
`0126433`, image `ac2738fce3ec`, harness `91a6e57` and the synthetic
`same-owner-targets-v2` schedule, the reporting gate verified both round
trips. The separate continuous worker stopped at 16,645.769 of 21,480
seconds. Its final accounting is absent. The 9,148 native snapshots with
zero failures and 1,663 capture attempts do not measure successful dashboard
reads. The 217,722,880 bytes describe the owner database. The reader's
64 MiB limit applies to a different file.

The specific HTTP 503 comes from the stored observer on GET /api/mixed.
The earlier [publication incident](PAPER_DASHBOARD_FAILURE_20261215.md)
used a different error path. In this image the guard checks a receipt,
then the observer verifies a signed projection and renders the page.
The observer hides SQLite, deadline, validation and response size errors
behind one public reason. The worker stops on that first error and can
publish a different display on shutdown. Neither a timeout nor an
accounting defect has been established.

Keep this failure. First inspect existing stopped-worker, memory, incident
and last-report evidence. Test the retained display twice with the default
reader and once with the accounting reader at its own publication time.
Both verify the same signed data. Repeated full-page failures with a passing
accounting control direct investigation toward rendering or response size.
Shared failures direct it toward the proof, storage or resource costs. If
all three succeed, the original error remains unresolved. Capture the exact
failing read and concurrent resource conditions in a bounded reproduction
before deciding on a repair. Never promote a stopped read to a live pass.

Reading the status alone cannot recover a suppressed exception. A short
isolated comparison costs less than another session and avoids changing
runtime code. Keep the original two-second deadline, response bound,
signature checks, CPU and memory ceilings, trading and financial settings.
Changing capacity or adding a cache now could hide a validation failure.
Use only the pinned local image. Stop for mismatched evidence, an active
worker, an unsafe copy or a failed guard. Limit reader work to 45 seconds,
the Docker invocation to 75 seconds and intercept no live requests.

## Integration references

* [Python 3.12 monitoring](https://docs.python.org/3.12/library/sys.monitoring.html)
  supplies the handling code object and exception to EXCEPTION_HANDLED.
  Filter to the installed observer and keep only bounded failure metadata.
* [SQLite callbacks in Python 3.12](https://docs.python.org/3.12/library/sqlite3.html#sqlite3.Connection.set_progress_handler)
  can interrupt VM execution. The separate monotonic check in the observer
  also covers Python work. Inspect both paths.
* [Read-only bind mounts](https://docs.docker.com/engine/storage/bind-mounts/#use-a-read-only-bind-mount)
  restrict writes to mounted data. [The none network driver](https://docs.docker.com/engine/network/drivers/none/)
  gives the reader loopback only. Mount just the three copied display files
  at their bound directory. No native journal, private key or provider inputs
  belong in the reader.

## Bounded comparison and review

The [diagnostic](../scripts/paper-dashboard-check.py) reads the fixed R2
path from the checked-in excerpt. It requires the same stopped worker,
harness, image, profile, elapsed sample and failure. The host's existing
status check reads the last report and checks for stored publisher incidents.
That incident query uses the stopped disposable journal in immutable mode.
The reader receives only a temporary copy of the display database, public
verification key and binding. It cannot reach the journal. Keep the
original display, signed proof, last report and incident evidence separate.

The two standard reads use a fresh process followed by a second observer in
that process. The accounting control follows. Wall and thread CPU times
include the publication guard. JSON size refers to the observer's returned
object before the web route adds fields. A missing result is unavailable.
Worker CPU and I/O totals and container memory events cover their recorded
windows. They cannot identify the instantaneous cost of the failed request.

The implementing agent reviewed scope, lock handling, the temporary copy,
resource bounds, signing and accounting paths, error filtering and cleanup.
The change is outside the six-file overlay. Application, pins, workload,
execution, risk, recovery and observer behavior are unchanged. No additional
host reservation is created.

## Local observations

* The first focused check could not import the new script before it existed.
  The signed read, response-limit and bad-signature checks passed after
  implementation. The extended suite passed 11 cases and then 12 with a
  real expired read budget on a copied publication. Only tests alter limits.
* The installed package matches all 349 runtime files and 60 locked runtime
  versions. The local interpreter is Python 3.12.16. The target image pins
  3.12.15. Docker is unavailable in the local workspace. The CLI and
  stopped-container checks used simulated Docker responses.
* A detached-worktree rehearsal used the local 390-second reporting
  fixture. Its 2,961,408-byte display verified four fills and zero positions
  on all three reads. The two default payloads measured 74,526 bytes each.
  The accounting payload measured 364 bytes. The rehearsal mapped the
  reader's stdin program to the existing local binding. A separate fixture
  verified a three-file copy at the original absolute path. Temporary copies
  were removed after the successful rehearsal and an injected CLI timeout.
  These results do not establish the CPU or memory margin on the R2 host.
* The final installed selection passed 1,119 of 1,119 checks across
  18 modules in 134.18 seconds with zero skips, errors or failures. It
  includes the 12 focused checks, the dashboard reader, resource diagnostics
  and the earlier 1,070 qualification checks. JUnit XML SHA-256 was
  `e6dafb709dc00557bd90f0ac8daacbbdf7830ae1b89287323a36dd02de3bb982`.
  The original host failure remains open pending the retained read.
