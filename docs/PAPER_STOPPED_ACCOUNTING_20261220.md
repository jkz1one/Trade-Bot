# December 20 • R3 stopped accounting decision

## Evidence before implementation

[Worker result](PAPER_DURATION_R3_HOST_20261219.json) and
[original verifier diagnosis](PAPER_DURATION_R3_VERIFIER_HOST_20261220.json)
bind this investigation to runtime 0126433, image ac2738fce3ec,
overlay 0a2a497 and the same synthetic duration on two CPUs and 2 GiB.
The original verifier exited 1 in 13.537 seconds with no receipt. Its
isolation matched. All three file hashes and the terminal digest matched.
The worker completed 703 paired reads, six round trips and all 72 decisions
and recorded 599,846,912 bytes of peak memory headroom. Neither the pair
maximum nor the verifier lifetime measures the accounting read.

[Activity verification](../scripts/paper-soak-proof.py) line 171 rejects
an unverified view, remaining positions or a fill count other than 12.
[The observer](../app/options/observer.py) catches storage and validation
exceptions and returns an unavailable view. The worker verified flat.
An expensive first read in a separate interpreter could hit the two-second
limit. A storage error or disagreement on original rows also fits the
trace. The historical exception inside the observer cannot be recovered
from this log. No evidence warrants more capacity or a longer deadline.

## One bounded variability check

A blind retry loses the failure detail again. A workload replay would
change the records and consume another six hours. Instead use the exact
stopped sources, image, limits, mounts and proof functions. First observe
one fresh interpreter reconstructing the activity. Distinguish the read
result, elapsed and CPU time, handled exception class, SQLite error and
application location without returning exception text or account data.
Require verified accounting, zero positions, 12 fills and exact agreement
on all native activity evidence. Any failure stops qualification. If
the read fails at the deadline, measure one same-interpreter read as
a diagnostic control only. Even a successful control cannot pass.

Only a successful first reconstruction permits one fresh, uninstrumented
standard host qualification. This is a two-process reproducibility check.
The first process cannot issue a receipt. Keep the original failed log and
controller. Leave the worker stopped. Revalidate the duration through the
release gate without permission for further qualification. No follow
promotion, provider call, installation, timer change or trading. One
attempt, 60 seconds per container plus bounded input checks and inspection.
Retain the result separately, stop on drift or any disagreement and never
infer service reliability from these two measurements.

[Python 3.12 monitoring](https://docs.python.org/3.12/library/sys.monitoring.html)
supplies code-specific start and return events and an exception-handled
event. Filter the latter to the actual report method and remove events
and callbacks on exit. [runpy](https://docs.python.org/3.12/library/runpy.html#runpy.run_path)
can load the pinned proof file without invoking its main block.
[SQLite progress handlers](https://docs.python.org/3.12/library/sqlite3.html#sqlite3.Connection.set_progress_handler)
interrupt a query on a nonzero callback. The separate post-read check
also tests file identity, so keep its ambiguous label.
[Docker read-only bind mounts](https://docs.docker.com/engine/storage/bind-mounts/)
protect the original evidence from changes by either container. Recheck
the mount inventory, container isolation and host file pins independently.

## Implementation and review

The [host helper](../scripts/paper-stopped-accounting.py) checks the
recorded R3 diagnosis, earlier failed attempts, prerequisites, installed
hold, capacity and pinned runtime. It takes the controller and release
locks, then the soak lock for the diagnostic. The ordinary verifier takes
its own soak lock and repeats its normal preconditions. The attempt
directory is claimed exclusively just before probe creation. A duplicate
reads a historical result or stops if the result is missing. The host
stores the probe log and observation outside the worker mount. Only the
standard verifier may write the duration qualification and update the
duration host receipt. A separate check revalidates the links and hash
inventory. A postcheck failure remains unverified and retains any receipt
for review. The historical failed follow stays failed in all cases.

The [probe](../scripts/paper-accounting-probe.py) runs as a Python
command in the same isolated image with no new mount. It calls the
original fixture, contract and activity functions. The report timer
includes any handled error processing. It measures completed calls to
[original order reconstruction](../app/mixed/portfolio_store.py)
inside the report separately. The fresh observer rebuilds the owner for
each snapshot. A second read shares interpreter and filesystem state
and cannot isolate the effect of imports or prove the original cause.
It is permitted only after a first unavailable view with a deadline
signal on the same file and at least two elapsed seconds. A second read
can never produce a qualifying result. Both container starts have a
60-second client timeout with targeted stop on timeout. Each host source
hash pass has its own 30-second bound. Preserve all stopped containers.

The implementing agent reviewed the diff for failure handling, concurrent
access, accounting, recovery, timing and filtered output. All six mounted
files matched the Git objects at 0a2a497. All 349 application files from
0126433 matched the branch before this change. No edits to those files,
the verifier CLI, receipt format or limits.

Local Python 3.12.16 results on a partial, hash-checked source snapshot
were 24/24 [focused tests](../tests/test_paper_stopped_accounting.py)
and 293/293 existing selected follow, verifier, harness, receipt and
duration checks with warnings as errors. These used real monitoring,
a real SQLite interruption, temporary evidence and simulated Docker
inspection and starts. Negative cases included writable evidence,
restarts, timeout cleanup, changed worker and source, bad counts,
open positions, a successful warm control, duplicate attempts,
failed verification, conflicting proof and failed postcheck.

A separate disposable SQLite check used the original OptionObserver
read and report method bodies with a synthetic snapshot and clock.
All four cases were distinguished as expected. A flat view passed,
a recursive query hit SQLITE_INTERRUPT, a delayed result hit the
identity/deadline guard and a validation error stayed unavailable.
This local check did not load the installed portfolio or measure server
performance. No Docker engine or R3 journal was available here.
Independent duration qualification remains pending host evidence.
