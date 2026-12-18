# History preparation timeout and candidate handoff

December 4 UTC / December 3 New York, 2026.

## Observed failure and decision

The operator's `trade-bot-recovery-check-geavq1pf` failed in CALL `prepare`,
at 600.208 seconds, before any active trade/recovery phase. Runtime was
`b6c3b157daf1d1037ca314f7a01d4a89ad2da94d`, image
`sha256:698efa85a0a65d43e01db2099f8ea9325e91e93046b351ea20d15205c41cba6d`.
Container exit 1, no restart or OOM; sampled preparation RSS peaked at
296,837,120 bytes. The existing result did not retain preparation progress, so
it cannot identify the failing input count or distinguish host CPU from I/O.
Do not relabel it a trading failure, successful history test, or memory failure.

A bounded local profile of 100 packets/400 native snapshots exposed repeated
response mapping: 3,000 `response` calls, 1,600 option-quote mappings and 199
runtime packet reads that rebuilt the discriminated-union adapter each time.
The paired-view change reduces response calls to 1,200 for the same workload.
No response, quote, account state or validation result is cached between reads.

Alternatives considered: extending preparation's deadline alone leaves the
demonstrated repeated CPU work; synthesizing history directly would alter the
workload's provenance; extra capacity lacks evidence here (no host OOM).
The selected repair removes duplicate parsing in the real ingestion path and
reuses a compiled, fixed-type parser. Native history creation and validation,
the 600-second preparation bound, measured controller work and trading deadlines
remain unchanged. This is a locally supported optimization, not attribution of
all host delay or closure of the host timeout without a new result.

## Implementation

- Equity/stock views share one validated original equity response. Option
  quote/metadata views share one validated response and one quote mapping.
  Existing public single-view mapping APIs remain compatible.
- Batch completeness, per-subject identity agreement, missing/unusable subjects,
  source/receipt clocks, schema checks, numeric constraints, unknown entitlement
  and absent share sizes keep their existing behavior.
- `read_packet` reuses one `TypeAdapter` for the existing tagged union; every
  call still reads and validates the original private, bounded file. Legacy
  untagged packets retain the original separate parser.
- Test history emits counts and elapsed time every five seconds, with separate
  ingest, commit and verify stages. Counts inside the preparation transaction
  explicitly say `history_committed=false`; only successful commit changes it.
  A timed-out child retains its elapsed time and final exit code. The host
  checker reports the active preparation progress without reading account data.

## One bounded operator action

`paper-candidate-check.py` retains a clean detached source worktree and starts
one transient systemd service. It builds one production image, runs the failed
history/recovery workload first, then single-entry and three-entry-series gates
with stopped terminal verification. Every stage uses the same exact image.
It stops at the first failure and retains all evidence; no automatic retry or
restart is supported. A failure cannot silently proceed to the next stage.

The controller has a two-hour outer bound, individual existing workload bounds,
and explicit cleanup of its exact container on timeout/interruption. An
interrupted controller is reported, not restarted. The source survives the
operator's temporary worktree and shell session. Only disposable accounts are
used. The helper never installs, reads the provider, migrates the original
account, clears a hold or resumes the daily schedule.

`BOUNDED_CHECKS_PASSED` is not full release qualification. Endurance still needs
repeated active lifecycle coverage and an enforceable promotion contract, followed
by same-image provider checks, account migration/install and reviewed PAPER
resume. The original account, main, protected work and PR metadata stay intact.
Current commands live only in [PAPER_NEXT_SESSION.md](PAPER_NEXT_SESSION.md).

## Local measurements

[Retained measurements](PAPER_HISTORY_PREPARATION_LOCAL_20261204.json) use native
collector/owner APIs, the original same-history workload, source imports and
Python 3.12.16 / SQLite 3.53.1. They do not reproduce host CPU quota, cgroups,
installed-image startup, diagnostic padding or active trade/recovery phases.

| Unprofiled preparation | Inputs | Seeded snapshots | Seconds |
| --- | ---: | ---: | ---: |
| Baseline, one sample | 250 | 1,000 | 32.470 |
| Candidate, one sample | 250 | 1,000 | 19.843 |
| Candidate, full preparation, one sample | 2,500 | 10,000 | 226.125 |

The paired samples ran sequentially without competing test processes: 38.9%
lower local preparation time. This is one comparison, not a percentile or host
speed guarantee. The full preparation retained 10,001 total snapshots (one
initial snapshot), 10,008 events, 2,500 inputs in each mixed/Scope store and no
orders/model calls. Restore/lineage verification completed within the unchanged
600-second limit. The initial profiled candidate overlapped regression tests;
its timing is excluded from this comparison, though call counts are retained.
Two local benchmark-harness errors are recorded and excluded: an invalid CLI
argument before initialization, and an optional pstats report attempted after
a completed unprofiled baseline. The repaired harness then exited successfully.

## Dependencies and review basis

- [Pydantic 2.13.5 performance guidance](https://github.com/pydantic/pydantic/blob/v2.13.5/docs/concepts/performance.md)
  explains that constructing a `TypeAdapter` constructs its validator/serializer
  and recommends constructing it once for repeated use. The pinned environment
  uses 2.13.5. Reuse here retains the same union/schema; it is not a data cache.
- [systemd 255 transient services](https://www.freedesktop.org/software/systemd/man/255/systemd-run.html)
  are managed by the service manager independently of the caller's shell.
  `Type=exec` confirms execution rather than just a successful fork. The helper
  disables environment expansion and specifies runtime, termination and output
  properties explicitly; it does not create or change the daily timer.
- [Python 3.12 subprocess](https://docs.python.org/3.12/library/subprocess.html)
  timeout terminates the client subprocess, not an independently running Docker
  container. The controller checks identity/isolation before stopping only its
  own worker after a deadline. Existing fixture process-group cleanup remains.

The implementing agent reviews this change; this is not an independent audit.
Local preparation timing, synthetic lifecycle regressions and actual host/provider
operation are separate evidence. The new runtime needs its own host checks.

Verification: 776 focused regressions passed (0 failed) across mapping, all
reviewed schema revisions, missing/conflicting quotes, native CALL/PUT lifecycle,
runtime, recovery, terminal promotion, artifact handoff, paused release and the
new sequential controller. These are local/simulated-host tests, not systemd or
Docker execution on the server. New helper/test lint, existing touched runtime
parser/diagnostic lint, critical-error lint for mapping/feed, and `git diff
--check` pass. Broader lint still reports existing import and loop-binding
findings in mapping/feed; this change does not claim repository-wide lint health.

Separate diff review covered the unchanged validation/exception boundaries,
mutable-input revalidation, packet privacy, source/image pinning, fail-stop stage
order, original-account isolation, signal cleanup and evidence semantics. No
threshold, deadline, budget, enrollment or real-order authority was changed.
