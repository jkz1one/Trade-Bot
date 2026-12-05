# Runtime packet storage — December 5, 2026

Implementation record for step 1A of the [approved delivery plan](DELIVERY_PLAN.md).
Baseline: `6b81e844a7e552b058328a9cd27cd4f5d1366004`. This is a first storage
boundary, not completion of bounded financial working state, host qualification
or a new operator procedure. The server has not been changed.

## Decision and measured mechanism

The retained journal embeds each delivered market packet in both
`execution_mixed_runtime_inputs` and `execution_option_scope_runtime_inputs`.
Both copies participate in both restore scans around every financial write.
Three packets prepared through native APIs occupied 105,870 original packet bytes
across six rows. Their distinct lossless compressed payloads occupied 6,256 bytes.

Separate the receipt metadata from its exact packet text in the same authoritative
database. Receipts keep their original sequence, fingerprint, timestamps, action
identity, status and result. Their `packet_json` cell becomes a versioned reference
to one content-addressed payload. That payload retains the exact UTF-8 bytes using
zlib/base64 and a SHA-256 identity. It is still scanned by the financial fence.
This creates no extra in-memory cache, sidecar or service.

This is a staged implementation choice within the selected state/history work.
It reduces duplicated work while retaining the existing integrity boundary until
a checkpoint replacement has its own consumer-equivalence proof. It does **not**
make all financial work independent of history. Orders, events, snapshots, costs
and payload rows still grow and are still checked. Do not call this the completed
checkpoint design or use it to bypass the remaining release gates.

| Alternative | Decision |
| --- | --- |
| Another encoding cache or relaxed deadline | Rejected: keeps duplicate durable payloads and adds another trust/performance path, or changes the trading requirement. |
| Immediately stop verifying historical payloads | Rejected: the replacement integrity and consumer boundary is not yet proven. |
| Lossless normalization inside the existing fence | Implemented as the first migration step. Exact bytes and metadata remain recoverable; all pre/post-write verification stays enabled. |
| More host capacity | Remains a separate measured option. No resize or cost decision is made from this local result. |

The finite comparison used two available CPUs and a 2 GiB address-space limit.
Native APIs supplied the initial three packets and flat snapshot shapes; larger
cases varied identities to generate volume. This is a representation/scan
experiment, **not** native ingestion, a trading-day replay or latency qualification.
Each layout had one cold encoding-cache observation followed by two warm ones;
measurement order alternated across sizes. These samples establish no percentile
or reliability estimate.

| Inputs in each receipt table | Added snapshots / events | Inline warm median write | Compact warm median write |
| --- | --- | --- | --- |
| 100 | 400 / 400 | 0.0183 s | 0.0152 s |
| 2,500 | 10,000 / 10,000 | 0.4470 s | 0.2071 s |
| 5,000 | 20,000 / 20,000 | 1.3863 s | 0.3564 s |

At 2,500 inputs the original packet text totaled 88,237,786 bytes; the distinct
encoded payloads totaled 5,211,848 bytes, in addition to compact receipt references
and metadata. Migration took 1.53 seconds locally. Peak process RSS across the
comparison was 537,837,568 bytes. Logical packet-history hashes matched in all
three pairs. These are not on-disk file-size savings: migration does not VACUUM.
Raw samples, limits and the failed benchmark setup attempt are retained in
[the evidence record](PAPER_PACKET_HISTORY_VALIDATION_20261205.json).

## Storage and recovery contract

- Explicit stopped-owner migration requires the existing private owner lease,
  a verified financial/authority pair and the prior telemetry migration. It checks
  stopped lifecycle state while holding the database write lock. Ordinary opens,
  candidate launches, deploy and resume do not invoke this migration.
- `execution_packet_history_binding` binds the representation version, original
  authority identity and pre-migration state hash. `execution_packet_payloads`
  stores exact-text hashes, codec, original byte lengths and encoded text.
- The packet tables, new payloads, binding and independent authority switch to
  `execution-restore-authority-v3` in one existing DELETE/FULL attached-database
  transaction. Failed migration rolls back; a crash before commit recovers the
  old pair. A successful migration preserves the account and does not resume it.
- An older runtime rejects the new authority version. Journal-only rollback,
  changed metadata, changed references and changed/deleted payloads continue to
  block **every** financial write through the full digest. Rollback of both files
  together remains outside the existing local authority guarantee.
- Reads validate the reference, codec, exact output length, complete compressed
  stream and SHA-256 before native packet/lineage validation. Decompression is
  bounded by the existing 256 KiB runtime packet limit; trailing/concatenated,
  truncated, changed and over-expanding streams are rejected.
- Writes store the payload and its receipt in the same owner transaction. Reusing
  a payload never overwrites existing evidence. All cash, order, reservation,
  model-cost, credential, strategy and risk records retain their existing schema
  and values. There is no new execution permission.

## Consumer map and compatibility

| Consumer | Treatment |
| --- | --- |
| `mixed/runtime.py`, `options/scope_runtime.py` delivery writers | Store one exact payload and retain the existing receipt metadata and uniqueness checks. |
| Delivery/protection/fill checks, runtime summaries | Continue reading the original sequence, fingerprint, status and action metadata. No historical packet decompression is needed for those lookups. |
| Both `stored_inputs` lineage verifiers | Resolve original bytes before the existing packet, sequence, fingerprint, action and timing checks. |
| `mixed/observer.py:stored_frames`, latest company earnings | Resolve original packet text; preserve original source clocks and display semantics. |
| Native Scope/mixed portable exports | Materialize original inline packet text. Export schema, hashes and independent verification remain compatible. |
| Dashboard publisher | Copy only payloads referenced by its existing display windows/action evidence. Do not copy the entire payload archive into each publication. |
| Session report | Resolve the accepted packet before projecting its bounded public kind/coverage codes. Collector `attempts` storage is unchanged. |
| Restore, paired checkpoints, terminal evidence | New version rejects downgrade; all stored representation bytes stay under the existing complete financial digest. No alternate checkpoint trust path is enabled. |

## Early provider-readiness work (step 1B)

Source tracing identifies DEGEN as the first strategy candidate to qualify, subject
to authentic input readiness. Its current small SPY/QQQ universe uses the existing
`continuous_feed.planned` path: completed regular-session five-minute equity bars,
equity quotes, and exact reviewed option identities/quotes. History requests precede
the latest quotes in the cycle's read plan. Selection, fresh source-clock checks,
contract metadata and HOLD/rejection behavior remain unchanged. Existing enrollment
has not been narrowed or edited.

The December 3 catalog captures only establish discovery/schema compatibility.
They reported stale books, unknown entitlement and `trading_ready=false`; they do
not prove the five-minute history input or sustained fresh data. Catalog freshness
also uses a 30-second discovery diagnostic, not the stricter execution acceptance
clock. Do not promote that flag into runtime readiness.

The next necessary host-only evidence is a short regular-session check of the
actual read plan, original source/receipt times, completed reads and existing
SDK/import/OAuth/MCP/read-stage diagnostics. An off-session quote is not evidence
of a broken feed. Use the reviewed target-session catalog, keep the original
deadlines and capture failed reads as well as successes. This check can proceed
alongside further storage work; it must not wait for an endurance run. No real
provider request or entitlement claim was made in this implementation slice.

## Validation and remaining work

Focused tests cover byte-for-byte migration, deduplication, future writes, native
restart and financial equivalence, rollback/tamper/downgrade, process death before
commit, active-owner rejection, damaged/bounded decoding, portable evidence,
dashboard projection and session reporting. Native CALL/PUT scenarios exercise
entry, fill and independent exit through the compact representation. Exact installed
test outcomes and exclusions are in the linked validation record.

The installed regression set finished with **574 passing checks and one explicitly
skipped cross-UID publication check**, with no unresolved failures. All 344 installed
application files/resources and all 60 runtime pins matched. The standard full
system-check suite now includes the packet-history and compact native lifecycle
regressions; its isolated report reader includes the new standard-library module.

The implementing assistant reviewed the completed changes for correctness,
complexity, concurrency, accounting/recovery, growth and observability. This is
not an independent audit. Review found the isolated proof stager also needed the
new standard-library report reader; it now copies that file. A mocked host refresh
test needed an explicit local-user directory fixture; real host permission checks
were not weakened.

Next: finish the remaining working-state/history consumer boundary and demonstrate
the complete repeated-entry/recovery path at retained volume on a single immutable
artifact. The current scan experiment cannot close that gate or the still-missing
duration/full-release mechanisms. The earlier 600-second preparation failure and
the separate retained-history entry failure remain failed evidence. No new long
host run is requested by this change.

## Primary references used

- [SQLite transactions](https://www.sqlite.org/lang_transaction.html): one writer
  and snapshot semantics underpin the migration's write lock.
- [SQLite ATTACH](https://www.sqlite.org/lang_attach.html): cross-file commit
  atomicity requires the existing disk-backed, non-WAL setup; no WAL change was made.
- [Python 3.12 zlib](https://docs.python.org/3.12/library/zlib.html): bounded
  decompression, EOF and unused/unconsumed-data checks distinguish valid complete
  streams. SHA-256, rather than zlib's checksum, binds the original text.

The local tested interpreter is CPython 3.12.16 with SQLite 3.53.1. This does not
attest the server's SQLite build or container runtime.
