# Retained financial history: open capacity boundary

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

## Decision and next discriminating check

Retained history still adds work to each fenced transaction. Do not infer its
cost from total database size or repeat the completed fresh-account recovery
check. The next capacity experiment must declare snapshot, event, original-input,
order and model-history volumes, preserve valid lineage, and measure the actual
entry/protection path with publication/report contention. It must include the
observed account plus a stated growth allowance; a failed budget stops promotion.
Choose simplification or greater resources from that result, without weakening
quote/plan deadlines. No capacity or endurance pass has been declared.

Real provider preflight is an independent remaining boundary and can now proceed
using the qualified image. It must retain the original account and review hold.
Deployment and duration gates remain unchanged.

## References and review

- [SQLite transactions](https://www.sqlite.org/lang_transaction.html): only one
  simultaneous write transaction is supported. Batching fixture preparation does
  not model normal concurrent transaction costs.
- [SQLite backup](https://www.sqlite.org/backup.html): a database snapshot is not
  an active workload. The successful copy/migration must not be called an entry
  latency test.
- [Docker resource constraints](https://docs.docker.com/engine/containers/resource_constraints/):
  configured CPU/memory limits and actual container observations are distinct from
  the development environment and sampled process RSS.

The implementing agent reviewed the measurements and boundaries. No application
change, independent audit or host capacity result is claimed.
