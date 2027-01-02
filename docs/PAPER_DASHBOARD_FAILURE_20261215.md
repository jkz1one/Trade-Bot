# December 15 duration dashboard failure

The [supplied follow result](PAPER_DURATION_FAILURE_HOST_20261215.json) fails after
18,096.412810 seconds of a planned 21,480 seconds. Runtime `d2bbcb7`, image
`sha256:6ef9af42bba7a3399ca642cf9cf4a3481c01a6e8b59a4be2f7199c68e9b02ab6`,
and helper `1a89c1b` remain the identities of this attempt. Candidate verification
passed and the separate reporting check recorded two complete round trips.
Duration failed with `SOAK_DASHBOARD_UNAVAILABLE`; it did not reach production-image,
copy migration or authentic-provider checks. Duration fills, final accounting,
container memory pressure and the underlying dashboard failure are not established
by this abbreviated output. This is not a controller-duration timeout.

## Confirmed defect and repair

`tests/soak_worker.py` records the non-200 dashboard HTTP status and a bounded reason
in `progress.json` as `dashboard_failure`. `scripts/paper-soak-host.py` omitted that
field from its status response. `paper-follow.py` forwards the resulting progress
summary, so the saved distinction was hidden at both status levels.

The repair exposes that existing field. It neither changes the dashboard nor
converts failed evidence to a pass. Two regressions first fail with the missing
field; all 238 affected host/follow tests then pass. They also check that status
uses only container inspection and leaves receipt/progress bytes and mtimes intact.
The [validation record](PAPER_DASHBOARD_VALIDATION_20261215.json) retains both runs.
Existing server helpers and evidence are immutable; the operator can read the
original field directly without fetching, rebuilding or launching anything.

The changed host script is part of the six-file harness identity. Application,
dependency and worker bytes are unchanged, but a future harness descriptor must
bind the changed script. Do not overwrite a retained helper, relabel previous
proofs, or mix this helper's hash into the failed run.

## Discriminating evidence and bounded local check

The original API distinguishes a snapshot binding/freshness/identity rejection
(`SNAPSHOT_GUARD_UNAVAILABLE`) from a stored projection failure
(`STORED_EVIDENCE_UNAVAILABLE`). Other HTTP statuses remain possible. The worker
retains that distinction and component/shutdown evidence. The
[sole operator procedure](PAPER_NEXT_SESSION.md) reads these existing files. A
last successful report is not a terminal audit and may predate the failure.

Meanwhile, a fixed local experiment reads the prior accelerated six-lifecycle
fixture, with the installed candidate app and two-CPU affinity, in a network
namespace. It cannot reproduce the host's active publisher or resource contract.
One direct cold projection exceeds the existing two-second deadline at 2.069s.
A profiler attributes most of its cost to original model-charge proof validation;
profiling changes timing and is used only to locate work. A separate two-read
comparison fails cold at 2.052s and passes warm at 0.265s, with verified accounting
and a 208,646-byte response. The existing cache retains 66 proofs/8,733,260 bytes.
Source database bytes remain unchanged. An initial comparison script incorrectly
treated the accounting string as a dictionary; that diagnostic error and its
corrected invocation are retained.

This establishes a local cold-read capacity problem, not the cause of the
five-hour host failure. It does not justify adding a cache, increasing timeouts or
declaring the app fixed. The host's actual saved dashboard reason is still required.

Python 3.12's [SQLite progress handler](https://docs.python.org/3.12/library/sqlite3.html#sqlite3.Connection.set_progress_handler)
runs after a configured number of SQLite VM instructions; returning nonzero aborts
the query. It does not preempt Python-side evidence validation. The integrated
reader additionally checks [monotonic elapsed time](https://docs.python.org/3.12/library/time.html#time.monotonic)
after projection, which explains the local context-exit deadline. Both checks remain
unchanged. API failure must not be replaced with stale or unverified accounting.

## Decision and review

First use the already-recorded reason to select the failing boundary. If it is the
publication guard, inspect the retained publication/component error and receipt
before changing projection work. If it is stored projection, reproduce the same
failing publication at its actual history size and separate validation time,
response size and corrupt/missing evidence. Do not spend another six-hour run to
obtain a diagnostic the stopped worker already saved.

For a confirmed history-dependent reader cost, compare a bounded, revision-bound
read projection with a targeted removal of repeated validation and a measured
capacity change. The architecture preference remains bounded verified current
state with retained auditable history; another cache is not the default repair.
Cold and warm reads, concurrent publication and tampered accounting must be part
of that bounded proof before new duration qualification.

The implementing agent separately reviewed the completed diff for correctness,
scope, failure preservation, evidence immutability and harness identity. There was
no independent human audit. The current change only repairs diagnostic visibility.
Deployment, original account/enrollment, budgets, timer, review hold and LIVE remain
unchanged. Continuous duration and connected acceptance remain incomplete.
