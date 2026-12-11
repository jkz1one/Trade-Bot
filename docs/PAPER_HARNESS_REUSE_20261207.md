# Reuse the passed runtime with an explicit reporting harness

December 7 New York, 2026. Implementation follows step 3 of
[DELIVERY_PLAN.md](DELIVERY_PLAN.md). The only operator instructions are in
[PAPER_NEXT_SESSION.md](PAPER_NEXT_SESSION.md).

The user-supplied `fd36022` candidate now reports `BOUNDED_CHECKS_PASSED`, with
history/recovery, entry and entry-repeat receipts reverified against image
`sha256:63a3e75613b56c17896b6b623b7b2c97e63aa17f07d19877028ad25f2e188096`.
[Exact host observations](PAPER_ENTRY_HISTORY_HOST_20261207.json) retain the earlier
running states and the final result. No direct server execution is claimed.

## Remaining mismatch and decision

The newer live-reporting repair changed `paper-session-report.py` and
`soak_worker.py`; it did not change the installed application or runtime pins.
Previously, selecting the old image also selected its old reporting harness.
Merely running a newer host launcher could therefore silently test the old
consumer. Rebuilding would change the image identity and require new qualification.
A broad source mount could also shadow the installed application.

The selected repair mounts six explicit diagnostic files read-only and records
both identities: original image/build inputs and effective mounted test inputs.
This applies the existing recovery helper's separate-harness design to entry and
soak verification. It preserves the completed candidate and avoids rebuilding or
rerunning its long recovery workload just to validate a reporting consumer.
Additional CPU or larger deadlines would not resolve this identity mismatch.

## Binding and verification

The allowlist contains `paper-soak.py`, `paper-soak-host.py`,
`paper-soak-proof.py`, `paper-soak-harness.py`, `paper-session-report.py` and
`tests/soak_worker.py`. Application, dependency, build configuration and example
bytes must agree between helper and runtime. Other test/script changes are not
mounted. The effective digest combines every original build input with exactly
these six replacements, including the newly added harness module.

Each retained file has a fixed path, bounded size and SHA-256. Symlinks and
arbitrary manifest paths are rejected. The manifest includes the helper commit
and file hashes; its workload hash covers that whole descriptor. Docker mounts
are inspected before starting the worker. The independent stopped verifier uses
the identical image, files and read-only manifest. Final status rechecks the
bundle, stopped source pins and worker identity before preserving a pass.
A repeated-entry run must use the exact harness of its qualifying entry run.

The runtime and verifier continue to use isolated Python, installed application
imports, original deadlines, no network, unchanged CPU/memory limits, and a new
disposable owner. The bundle is outside the writable evidence mount and survives
removal of the helper worktree. The original account is never mounted.

Docker documents that bind mounts hide the corresponding image files and are
writable unless explicitly marked read-only. The implementation therefore hashes
the effective files separately and checks each inspected `RW` flag rather than
assuming the image hash describes the mounted harness:
[Docker bind mounts](https://docs.docker.com/engine/storage/bind-mounts/).
Python 3.12 isolated mode excludes the script/current directory and user site from
normal import lookup and ignores `PYTHON*` environment variables. Explicit fixture
paths remain limited to tests; the application remains noneditable installed code:
[Python 3.12 command line](https://docs.python.org/3.12/using/cmdline.html#cmdoption-I).

## Stopped-audit correction found by the mixed-harness check

The first combined-source workload completed one round trip, 11 live reads and
both scheduled decisions, then failed its final audit. The retained timing
result was `UNAVAILABLE` / `TimeoutError`; the consumer then masked that result
with `KeyError: by_status`. That attempt remains failed.

A bounded stage measurement on those stopped files observed a 1.216-second
telemetry copy and a 1.201-second archive hash, sharing the same five-second
budget. This later measurement does not explain all scheduling/I/O variability
in the original timeout. It does establish avoidable work: the full stopped
report already owns the native owner lease, so the second telemetry copy is
unnecessary while that lease is held.

The stopped path now checks the lease's device/inode against the owner's actual
lock file, reasserts exclusive ownership, and opens the telemetry database in a
read-only transaction. Size limits, DELETE journal requirement, identity, full
archive digest, query deadline and terminal verification remain. Other report
callers continue to use private snapshots. An unavailable timing result fails
with its diagnostic reason instead of a secondary missing-field exception.
No timeout, quote-age rule, plan deadline or financial guard changed. SQLite
[URI read-only mode](https://www.sqlite.org/uri.html) prevents writes through
this connection; its [read transaction](https://www.sqlite.org/lang_transaction.html)
provides the consistent query view. The native owner lease separately excludes
an active owner; read-only SQLite alone would not establish that boundary.

A re-audit of the exact failed run's stopped files passed in 1.730 seconds;
financial, authority, telemetry, venue and collector hashes were unchanged.
This is a repair check on retained data, not a relabelled workload pass.

## Live-consumer correction and remaining uncertainty

The second fresh workload failed during a live report after 309.797 seconds and
ten successful reads. Its installed observer returned unavailable, which the
consumer reported as `LIVE_REPORT_ACCOUNTING_UNAVAILABLE`. Its underlying
exception was not retained. The failure remains failed; it cannot honestly be
attributed to a timeout or corrupted accounting from that message alone.

A six-read diagnostic on its unchanged stopped publication found both installed
readers verified the same two fills. The full dashboard reader took
0.096–0.600 seconds; the existing accounting reader took 0.019–0.023 seconds.
These are diagnostic observations after shutdown, not reproduction of the live
failure or a reliability estimate. Integration inspection identified unnecessary
coupling: the session report rendered the full dashboard merely to establish
financial consistency, immediately after a separate dashboard API read.

The session reporter now uses the installed `PortfolioAccountingObserver` already
used by the publisher. It retains original receipt reconstruction, cash and
settlement matching, identity, complete reconciliation, holdings and fill counts.
It omits the second chart/stream/decision-history rendering. The separately
exercised dashboard API, publication identity/replacement/freshness guard,
two-second observer limit, five-second projection limit and stopped terminal
verification remain. Tests reject mismatched cash, settled cash, identity,
future snapshots, incomplete reconciliation and recorded issues. This targeted
consumer repair needs a fresh combined-source loop; no failed attempt is reused
as passing evidence.

The first attempt with that final source lost its local execution session at
97.022 seconds. Its progress stopped, the owner lease was free, and no terminal
receipt existed. The original unfinished files are retained with a separate
interruption record. This is neither a pass nor evidence of a runtime exception.
The replacement run uses unchanged final source in a new directory and is the
completed workload described below.

## Bounded validation and next boundary

The discriminating local check overlays these files onto an archive of the actual
`fd36022` runtime source and executes the 335-second entry workload using its
matching installed application. The decision is whether the new runner and
independent proof accept the exact combined inputs while rejecting substituted
files, images, configurations and writable mounts. Success requires one recorded
round trip, verified flat accounting, live published reads and the full stopped
and terminal audit. Native/read/accounting failure stops the run; the outer child
budget remains 335 + 180 seconds. No trading deadline is extended.

The installed regression passes 649 checks. After the final accounting-reader
correction, all 199 affected installed checks pass, including seven additional
financial-rejection/rendering tests. The final combined-source loop passes in
335.203 measured seconds: one entry fill, one exit fill, one completed round trip,
verified flat accounting, 11 live reports and both scheduled decision slots.
It records no native-read failures. The full stopped audit and sealed terminal
verification pass. A separate process also verifies the pinned terminal receipt
and leaves the financial, authority, telemetry, venue, collector and receipt
files unchanged.

[Exact validation](PAPER_HARNESS_REUSE_VALIDATION_20261207.json) records all attempts,
selected tests, file hashes and the local fixture outcome. Local zero-filled
image/release identifiers are declared test sentinels, not a Docker qualification.
The implementing agent reviewed the diff; this is not an independent audit.

The user has now [supplied the host qualification](PAPER_REPORTING_HOST_20261207.json):
`ENTRY_GATE_PASSED` against the already-built image, with one round trip, flat
accounting and no native-read/runtime/publication failure. This completes the
short changed-consumer check; do not repeat it or the passed candidate. The next
[duration gate and workload](PAPER_DURATION_GATE_20261207.md) explicitly require
both prerequisites and repeated activity on one owner. Sustained host duration,
full-release install, original-account migration, connected PAPER resume and
LIVE remain unqualified.
