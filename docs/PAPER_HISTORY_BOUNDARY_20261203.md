# Retained financial history: declared workload and capacity boundary

December 3, 2026. This is a local mechanism measurement, not host qualification.

The host recovery workload passed, but its roughly 600 events, six orders and
three model calls per case do not represent the original owner's 9,412 events,
7,577 snapshots and 1,665 mixed-input/Scope-input records. Its 112 MiB seed is
diagnostic padding. Migration/publication of the original copy passed separately.
Neither result measures a new entry on a grown financial journal.

## Bounded measurement

A new disposable owner used the current unchanged application, the normal fixture
settings and explicit detached-telemetry migration. Five ordinary fenced empty
writes preceded and followed preparation of 10,000 distinct venue snapshots via
the native `engine.reconcile` API. Preparation batched those calls in one journal
transaction; this is deliberately not a claim about production ingestion speed.
The timed writes used the unmodified journal transaction path. No source account,
provider, credentials, application files or risk settings were changed.

| Observation | Empty owner | After preparation |
| --- | ---: | ---: |
| Five fenced writes, seconds | 0.007257, 0.006045, 0.006573, 0.005615, 0.005914 | 0.124539, 0.126282, 0.127337, 0.129516, 0.132182 |
| Snapshot rows | 0 | 10,000 |
| Event rows after preparation | — | 10,008 |
| Database bytes after preparation | — | 44,564,480 |
| Preparation time | — | 19.274 seconds |

The experiment had a 55-second process alarm and completed. An initial setup
attempt stopped before initialization because the disposable dummy key file was
missing; the completed attempt created the required non-secret fixture file.
It used repository application imports, not the operator's Docker image, and did
not reproduce the host's CPU/memory contract. The five samples are not a p95 or
entry deadline result. No new supported volume or deploy permission follows.

## Declared native-history workload

Retained history still adds work to each fenced transaction. The new
`retained-flat-history-v1` workload seeds 10,000 distinct native venue snapshots
and 2,500 delivered market packets through the collector and mixed/Scope stores.
The host's retained account has 7,577 snapshots and 1,665 records in each input
store, with no orders or model calls. The declared starting volume exceeds those
observations; it does not represent unbounded history or a mature order ledger.

Preparation uses native validation, packet fingerprints, reconciliation, collector
sequence and the final restore fence. The premarket fixture honors the enrolled
`utc-day-halfhour-v1` mapping. A single fenced preparation transaction shares its
connection across native calls; it is limited to the disposable seeding phase.
The clocks are accelerated only during that phase. Then new processes run the
unmodified installed controller, normal five-minute slots, original admission
deadlines, real native subprocesses and concurrent display/report readers.

CALL/crash-after-accept and PUT/lost-ack cases each require three paid entries,
two normal exits, unknown-order reconciliation after abrupt owner death, another
death while held, and final protective exit. Each case requires six submits,
three positive model charges, no unresolved orders, flat verified accounting and
the retained halt. Intentional interrupted timing writers are evidence of those
named crashes; they are not clean terminal qualification.

The workload retains the earlier 112 MiB diagnostic padding too. Its history
records contain native flat market payloads; historical CYCLE/model/order shapes,
all strategy populations, source-provider availability and full-day growth remain
outside this result. No original account or credentials are mounted. Failure
stops this diagnostic; it never changes account policy to force a pass.

## Artifact handoff and validation

The repaired runtime is `b6c3b157daf1d1037ca314f7a01d4a89ad2da94d`, with the
[operator's already-built image](PAPER_PROVIDER_HOST_20261203.json)
`sha256:698efa85a0a65d43e01db2099f8ea9325e91e93046b351ea20d15205c41cba6d`.
`paper-recovery-check.py` can explicitly pin that image and its clean ancestor
checkout for this diagnostic. It verifies production image identity and installed
application contents, hashes the two read-only test overlays and saved checker,
and checks Docker isolation. It never rebuilds or grants inherited entry proof.
Existing qualified-series input remains available as a separate explicit route.

The host profile stays 2 CPU/2 GiB, memory-swap equal to memory (no swap), network
none, read-only container root, no restart and only disposable writable evidence.
Each preparation has a 600-second ceiling; trade/recover/protect retain their
720/75/90-second ceilings. Both cases have an independent 3,300-second container
bound. Preparation's limit is separate from every trading/quote/plan deadline.

Initial-entry qualification also gains an explicit existing-image input with a
separate runtime checkout. This prevents later qualification from rebuilding the
provider-tested application. The unchanged entry-series prerequisite, terminal
proof and unfinished duration/full-release promotion blocks remain enforced.

Focused source regressions: 302 passed across continuous/loaded lifecycle,
recovery host, soak host, promotion, runtime artifact and release helpers. The
later stored-checker/start-route regression brings the recovery module to 39
passing tests; that count overlaps the broader run. Checks reject wrong image,
dirty/non-ancestor source, conflicting artifact selection, absent history,
insufficient volume, loss of seeded event history, altered financial boundaries
and missing recovery phases.
They verify hashes/isolation and preserve the original-account sentinel.

The [full local installed CALL result](PAPER_HISTORY_LOCAL_20261203.json) passed:
three entries/exits, six submits, three charged model calls, zero positions or
unresolved orders and `VERIFIED_FLAT`. The final stopped database retained 10,344
snapshots, 10,456 events and 2,563 packets in each mixed/Scope input store. The
trade phase performed 101 publications and 19 concurrent report reads. All native
children were reaped, including the intentionally failed post-accept child.

| Phase | Observed seconds | Expected / observed exit |
| --- | ---: | --- |
| Prepare declared history | 319.226 | 0 / 0 |
| Three continuous entry slots | 613.314 | 86 / 86 |
| Reconcile uncertain order, crash while held | 14.295 | 87 / 87 |
| Restart and protect position | 24.870 | 0 / 0 |

Total: 971.839 seconds. Peak sampled process-tree RSS: 1,208,614,912 bytes.
The last saved report measured all three reservations with maximum source quote
age 4.776031 seconds and no publication/runtime failures. Three observations do
not establish a latency percentile or full-session SLO. Local execution used
Python 3.12.16, SQLite 3.53.1, a non-editable installation, two-CPU affinity and a
network namespace. This is one CALL case, not the target-host Docker/cgroup or
PUT result. The unchanged workload is ready for both host cases in the pinned image.

## Local preparation findings

All failed attempts remain diagnostic failures, not entry failures or qualified
runs. Initial seeding exposed nested SQLite write/read connections under one
large transaction; sharing that transaction's own connection only during
preparation resolved the self-lock. The native restore/lineage and money/sequence
regression verifies the committed result. Missing/incompatible premarket history
fixture calls were fixed using the already-enrolled native history mapping and
an explicit first-packet regression.

A later preparation stopped on `SQLITE_FULL` because the development workspace
was full; this was not the resized target host. Old disposable local states were
compressed and archive-verified before removing their expanded copies. An
unchanged follow-up reached roughly 1,420 of 2,500 inputs at its 180-second
preparation ceiling. The declared preparation bound was increased to 600 seconds
from that measured rate; no application timeouts or policy settings changed.

## Remaining boundary

Both real-provider catalogs now capture in this runtime. Their after-hours
freshness flags are false, and they do not establish connected strategy inputs.
The next host action uses the pinned image for the declared history/recovery
diagnostic. Full-session endurance, clean terminal qualification on the repaired
image, original-account migration/install and explicit retained-timeout resume
remain open. The current operator command lives only in
[PAPER_NEXT_SESSION.md](PAPER_NEXT_SESSION.md).

## References and review

- [SQLite transactions](https://www.sqlite.org/lang_transaction.html): only one
  simultaneous write transaction is supported. Batching fixture preparation does
  not model normal concurrent transaction costs.
- [SQLite backup](https://www.sqlite.org/backup.html): a database snapshot is not
  an active workload. The successful copy/migration must not be called an entry
  latency test.
- [SQLite cache spill](https://www.sqlite.org/pragma.html#pragma_cache_spill):
  dirty-page spill can acquire an exclusive lock. Separate readers cannot be
  assumed to remain available inside a large preparation write transaction.
- [Docker resource constraints](https://docs.docker.com/engine/containers/resource_constraints/):
  configured CPU/memory limits and actual container observations are distinct from
  the development environment and sampled process RSS.

The implementing agent reviewed the completed diff separately from writing it:
runtime/helper identity, preparation-only connection changes, original lineage,
money/sequence preservation, recovery evidence, process bounds, Docker mounts and
failure diagnostics. This is not an independent audit or a host capacity result.
