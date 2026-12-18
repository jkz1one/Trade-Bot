# Two-slot reporting and shutdown

December 18, 2026, New York. [Operator evidence](PAPER_REPORTING_CUTOFF_HOST_20261218.json) · [Procedure](PAPER_NEXT_SESSION.md)

## Decision before implementation

The stopped host report for follow txlcy3pb shows both synthetic decisions completed. Two entries, one exit and three total fills violate the four-fill contract. The collector delivered sequence 34. The stopped runtime accepted through 33. The final attempt began 0.807009 seconds before the scheduled 335-second stop. The report ended 0.613009 seconds after it. Neither timestamp is a delivery timestamp. We cannot infer that packet 34 was actionable, that the runtime ignored an available exit, or that a fourth fill was guaranteed. The optional source gaps do not explain these two completed DEGEN entries.

In the [local control](PAPER_ENTRY_MARGINS_20261217.md) the fourth fill used packet 34 with 1.350914 seconds left and was absent from the last running report. The short test leaves only 35 seconds after the second slot opens. It depends on the phase of roughly ten-second collections and thirty-second dashboard reads. The [collector](../app/mixed/continuous_feed.py) signals delivery after capture. The [runtime](../app/options/runtime.py) checks stop before each new tick. The [worker](../tests/soak_worker.py) sets stop at the end of observation. Python 3.12 [Event.set](https://docs.python.org/3.12/library/asyncio-sync.html#asyncio.Event.set) wakes waiters without acknowledging packet consumption. A stop can win. Leave the runtime stop contract intact.

Change only the two-slot reporting workload. Keep the same start, input spacing, two scheduled slots, four exact fills, original entry margins and independent flat reconciliation. Use a fixed 390 seconds, giving the second slot 90 seconds for collection, execution and publication. Require the last running report to show both round trips before cutoff and the last fill to precede cutoff by at least one nominal 10-second poll. The additional 55 seconds cover five more nominal polls and at least one more scheduled report opportunity. Keep the 600-second controller ceiling. The worker uses [monotonic elapsed time](https://docs.python.org/3.12/library/time.html#time.monotonic). Never wait until a fill occurs. Keep 335 seconds for single entry and its three repeats, 21,480 seconds for duration, all price and plan deadlines, resources and risk limits.

Replaying the old race would consume another run without proving publication. A faster machine cannot establish consumption or publication. Draining after stop would change trading behavior. This repair costs 55 seconds and a new reporting proof, preserves the bounded pass and avoids rebuilding or replaying it. First test the observed cutoff, a just-late exit, missing live accounting and an on-time control. Then exercise one bounded local workload against the installed runtime. Stop on a failed assertion. Only a fresh host proof with the same reporting harness can lead to duration. If the second exit still fails, inspect delivery, position, order and runtime clocks before any further run.

## Implementation and verification

Helper `91a6e575e78a5e3db0f2e835273619e537d9ebd7` is **fixture verified**.
[Local results and evidence hashes](PAPER_REPORTING_CUTOFF_LOCAL_20261218.json)
cover the changed code. The effective test files were compared byte for byte.
The local manifest uses placeholder helper and image IDs. It cannot be promoted.

The v2 activity contract binds seconds through the workload hash, Docker
arguments, worker validation, observed run and stopped verifier. It retains
the original entry and repeat contracts. The verified running report must
come from the current dashboard, contain two complete round trips and four
fills, and be published at or after the last fill and read before cutoff.
The host hashes that report alongside the original ledger and compares
independently recovered activity before accepting the worker. Duration
still requires the same reporting harness and six complete round trips.

The existing failed claim remains untouched. The explicit offline successor
uses one fixed suffix, `-r2`. It reads the old stopped controller under its
nonblocking lock, checks the prior image, candidate, workload, failure and
three-fill result, and stores a digest. It rechecks the digest at activation
and final inspection. Python 3.12 [Path.mkdir](https://docs.python.org/3.12/library/pathlib.html#pathlib.Path.mkdir)
rejects an existing path by default. That exclusive claim and the existing
worker lock limit the successor to one dispatch even after a lost reply.
The [operator procedure](PAPER_NEXT_SESSION.md) checks a specific revision.
There is no automatic retry, replay, provider session or release handoff.

### One local elapsed run

A 595-second outer bound covered setup, 390 seconds of real elapsed
measurement and shutdown. The local installed Python 3.12 package matched
349 application files and all 60 runtime pins. The worker used two CPUs
by affinity, loopback only, a 112 MiB seed, local temporary storage and a
2 GiB sampled process-tree ceiling. Local tests overlapped on separate
CPUs. Kernel cgroup measurements and target Docker isolation were unavailable.

| Measurement | Result |
| --- | --- |
| Evaluated slots | 2 of 2 |
| Running dashboard and report pairs | 13, first at 5.953 seconds |
| Native snapshots | 328 calls, zero failures |
| Running and stopped trades | 2 entries, 2 exits, 2 completed round trips |
| Final accounting | Verified flat |
| Fresh stopped verifier | Matching activity, all 29 files unchanged |

Sequence 34 was accepted at 14:05:34.278787 fixture UTC. The second exit
filled at 14:05:34.341956. That would leave 0.658044 seconds against the
old scheduled cutoff. The new cutoff left 55.658044 seconds. Both trades
were visible in the running report sampled at 14:05:42.215536 and the
retained last running report at 14:06:13.294469. A fresh proof process
with a 60-second limit confirmed terminal timing. This local result cannot
establish the delivery instant of the failed host packet.

### Regression checks and review

All 1,070 checks across 15 installed-package modules passed with warnings
as errors and zero skips. The new cutoff and follow cases initially failed
on missing functions or arguments. Two preliminary runs lacked the AnyIO
pytest marker. Explicit plugin loading fixed the test environment without
changing an assertion. Temporary setup also needed space on the local
temporary volume and a cross-filesystem Git copy without hard links.
A detached Git rehearsal used both controller revisions, a reconstructed
failure and simulated service dispatch. Duplicate requests retained the
same claim. No Docker, real service manager or original account was exercised.

The implementing agent separately reviewed the diff for concurrency, time
bounds, financial evidence, shutdown, replay protection and host procedures.
The only extra report reads are outside measured trading. Application,
authorization, account, risk settings and market clocks are unchanged.
A single local run establishes neither a reliability rate nor target headroom.
The first host attempt stays failed. Target reporting and duration are pending.
