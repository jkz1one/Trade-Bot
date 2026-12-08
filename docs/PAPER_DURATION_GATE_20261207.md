# Sustained activity on the passed PAPER image

December 7 New York, 2026. This implements the duration portion of step 3 in
[DELIVERY_PLAN.md](DELIVERY_PLAN.md). [PAPER_NEXT_SESSION.md](PAPER_NEXT_SESSION.md)
is the only operator procedure. Full-release installation remains refused.

## Observable, evidence and decision

The user supplied `ENTRY_GATE_PASSED` for the reporting harness at 7:23 p.m.
New York: one entry, one exit, verified flat accounting, 268 native reads with
zero failures, fresh evidence at cutoff and no publication/runtime failures.
[Selected original output](PAPER_REPORTING_HOST_20261207.json) records the exact
image and timestamps. The `STALE` receipt label describes the later time it was
read, not stale inputs during the completed run. The earlier candidate already
passed loaded CALL/PUT recovery, entry and the three-trial entry series on this
same image. Neither completed prerequisite needs another trading run.

The remaining workload defect is visible in `soak_worker.model`: the old fixture
requests one ENTER and then HOLD indefinitely. Its loss-producing exit also
legitimately triggers the native risk pause. Running it for six hours would
measure idle collection after one trade, not repeated financial activity.

Keep runtime `fd360222adbe05d5ac6fbfc3aebccf1a749efdae`, image
`sha256:63a3e75613b56c17896b6b623b7b2c97e63aa17f07d19877028ad25f2e188096` and
the existing six-file, read-only harness mechanism. Add an explicit synthetic
activity contract and mechanical prerequisite checks. Rebuilding or increasing
CPU/deadlines does not fix the workload's missing activity. Repeating fresh
accounts discards the accumulated history this gate must exercise. Reuse the
continuous controller, target-touch fixture, journal and stopped verifier already
exercised by the recovery checks instead of introducing another framework.

## Declared workload and acceptance

`same-owner-targets-v1` runs on one new disposable owner. It explicitly migrates
that copy to detached telemetry, compact packet storage and row checkpoints.
No original account is opened or migrated. All native financial rows accumulate.
The 112-MiB labeled padding remains a size fixture, not a fabricated history claim.

The 335-second local probe requests entry in slots 0 and 1. The 21,480-second
duration profile requests entries in slots 0, 12, 24, 36, 48 and 60: the opening
slot and then hourly, through the same five-minute scheduler. Other eligible
model calls return HOLD. Every scheduled decision remains in the denominator.
Synthetic quotes touch the approved target only after a position exists;
normal quotes return after the position closes. Native admission, settlement,
fills, protection, original quote/plan deadlines, capital and model budgets apply.
These deliberately favorable synthetic exits exercise repeated eligibility and
protection; their P&L is not an economic result or tuning dataset.

Python 3.12 documents that `time.monotonic()` is unaffected by wall-clock updates
and only differences between readings are meaningful. The existing worker uses
elapsed monotonic time for both duration and its advancing synthetic clock. No
idle jumps or acceleration are used in this workload:
[Python 3.12 time](https://docs.python.org/3.12/library/time.html#time.monotonic).

A pass requires the full elapsed duration, native decision coverage, exactly six
paired entry/exit lifecycles for duration, verified flat accounting and no
native-read, component or publication failure. Each entry retains its original
timing and meets the existing spawn-budget/transport-margin check. The host also
requires matching observed cgroup limits without recorded limit/OOM events,
preserving the repeated-entry gate's diagnostic rule, not a calibrated SLO.
Failure or a missed scheduled lifecycle stops qualification, with no automatic
retry or larger deadline.

The independent verifier reconstructs filled orders, approved intents, play
pairing, original entry slots, fill timestamps, decision coverage and storage
schema, then verifies the sealed source bytes and terminal timing evidence.
The host requires its activity result to equal the worker's recorded result,
records it outside the writable worker mount and rechecks source pins and worker
identity. A success flag, one completed trade or a changed source cannot substitute.

SQLite read transactions supply a stable view for each query group; they do not
alone prove that a run was stopped. Existing stopped owner leases, full
restore/accounting checks, terminal hashes and read-only verifier mounts provide
that separate boundary. The new activity reader precedes terminal verification,
so changed source bytes invalidate the result:
[SQLite transactions](https://www.sqlite.org/lang_transaction.html).

## Prerequisites and retained checker

Before creating a worker, the launcher rechecks the original candidate's three
stages and the separately qualified reporting run. Release, immutable image,
application manifest, original build inputs and CPU/memory resources must match.
The candidate must include retained-history recovery with row checkpoints; the
reporter must have its bound harness and stopped qualification. Exact prerequisite
receipt hashes become part of the new workload contract. Final qualification
rechecks those same prerequisites. Missing, foreign or changed evidence blocks
the pass. The new activity contract does not inherit the earlier workload result.

The host retains its candidate/recovery dependency readers beside `check.py`,
along with the six mounted files. Candidate imports resolve beside their retained
script, so removing temporary worktrees does not break later verification. Tests
load those readers after deleting the helper checkout. No provider, model service,
original account or host socket is mounted into the worker.

## Validation and remaining boundary

[Validation evidence](PAPER_DURATION_VALIDATION_20261207.json) records every test
attempt, failure, input hash and the single completed local activity probe.
The installed application and 60 dependency pins match the passed image's source.
The local 335.098-second probe completes two round trips, four native orders, two
paid fixture model calls, 11 live reports and both decision slots. Its 298 native
reads have zero failures; maximum observed duration is 0.1464 seconds. Accounting
is verified flat. A separate process reconstructs both round trips and verifies
the terminal receipt without changing any saved file.

The probe used two-CPU affinity, a sampled 2-GiB aggregate RSS ceiling and local
tmpfs. Peak tree RSS was 434,642,944 bytes. It is not Docker/cgroup or six-hour
qualification. Local zero-filled image/release identifiers are explicit test
sentinels. The initial installed regression stopped after 698 passes at an
outdated release-review test stub that lacked the required image/container
arguments. Correcting the stub to assert those identities produced 719 installed
passes. No production daily/release code changed to make that test pass.
The final host-gate changes pass all 345 affected installed checks.

Review after freezing the probe corrected a host-launch filename variable,
tightened prerequisite-to-artifact binding, required independent activity agreement
and preserved the duration cgroup headroom check. The workload and native proof
files stayed byte-identical, as did the host functions they execute. Final host
changes have separate regression results and hashes; the frozen workload evidence
is not relabeled as a run of those later host bytes. The implementing agent
reviewed correctness, concurrency, accounting, retained-reader lifetime,
performance and observability; this is not an independent human audit.

The next necessary host evidence is one sustained run using the existing image,
both completed prerequisites and the pinned new helper. It can run outside market
hours and survive SSH disconnection. Host duration remains unobserved until its
stopped verifier returns `PASSED`. Full-release qualification, reviewed original
account migration/install, authentic sustained inputs and connected PAPER resume
remain separate work. The original account, timer and review hold remain intact;
LIVE stays disabled.
