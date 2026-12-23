# Versioned timing storage implementation

The measured failure path repeatedly hashed diagnostic history during financial
writes, consuming the original entry deadline. This change implements the chosen
storage boundary: diagnostic volume leaves financial verification after an
explicit stopped-owner migration. Admission clocks, strategy/risk rules, model
budgets and native acknowledgement handling are unchanged.

Status: **candidate checked locally; not deployed or connected-qualified**. Base:
`8134f4d8bfb50e0aa55680cddda9624e6a103f97`.
[Machine-readable checks](PAPER_TELEMETRY_IMPLEMENTATION_20261130.json).
The server remains on operator-confirmed `2d538b7`; its account/review hold were
not accessed or modified. The [SHADOW health finding](PAPER_SHADOW_HEALTH_20261130.json)
does not authorize restarting or clearing either service's halt.

## Delivered boundary

- `telemetry_store.migrate_stopped` is an explicit internal offline operation,
  not called by open, deploy, resume or report and not exposed as a host command.
  V1 remains the default even for new owners. Migration requires private existing
  option-owner files, its existing exclusive lease, inactive runtime state and a
  verified financial/authority pair. An option supervisor's HEALTHY/BLOCKED stored
  assessment is distinct from an active runtime; its owner must be absent.
- A new `.timings.db` retains every original diagnostic ID, timestamp and payload.
  Its prefix count, largest ID and content hash are bound in the financial journal.
  Archive, binding and independent authority version switch in one disk-backed
  DELETE/FULL transaction. Failed attempts retain unreferenced files and refuse
  silent adoption/overwrite. No vacuum, financial compaction or evidence deletion.
- `execution-restore-authority-v2` advances the restore generation once. Other
  financial records, owner/runtime generation, halts, costs, pending orders and
  lineage remain unchanged. Every financial write still checks the full financial
  journal and commits its independent authority. Old guards reject this version.
  V2 writes neither attach the diagnostic database nor install the legacy timing
  TEMP triggers; v1 verification remains supported.
- The separate diagnostic writer uses a 64-record/65,536-byte-per-record queue,
  its own thread/connection, bounded lock waits/retries and no periodic idle writes.
  Shutdown waits at most two seconds; failure/incomplete receipts remain gaps.
  SQLite failure names are retained without private exception text.
- Reports join a financial snapshot to a bounded diagnostic observation, retaining
  committed cycle/model denominators when timing evidence is missing or invalid.
  They check archive content and owner identity. New rows are **not authenticated
  terminal proofs**: detached reports always set `qualification_ready=false`.
  Running observations are not atomic across the two files. Both isolated harnesses
  stage the standard-library reader helper. Display copies remain non-authoritative
  and omit the diagnostic database.
- Both the local soak's terminal check and host completion classifier explicitly
  reject detached diagnostics until terminal sealing exists. A claimed
  `qualification_ready=true` cannot bypass that block. Historical v1 receipts keep
  their existing interpretation; no previous failed run is relabelled.

Keeping the archive as a protected prefix in the same diagnostic file is simpler
than a separate archive/live selection protocol. Its hash is read for diagnostic
reports, never scanned on a financial write. The existing threat model is unchanged:
journal-only rollback/tampering is detected; restoring both financial files or
hostile filesystem administration is outside that guarantee.

## Official contracts matched to code

- [SQLite ATTACH](https://www.sqlite.org/lang_attach.html): atomic cross-file commit
  requires a disk-backed main and documented rollback-journal conditions. The
  migration explicitly requires DELETE/FULL for all three participants; WAL is
  rejected. The new file's directory reservation is synced before use.
- [SQLite atomic commit](https://www.sqlite.org/atomiccommit.html): recovery uses
  rollback journals and depends on filesystem/VFS durability. Process-death tests
  cover before/after the switch; they are not physical power-loss validation.
- [Python 3.12 sqlite3](https://docs.python.org/3.12/library/sqlite3.html): default
  same-thread connections, explicit lock timeout and context managers that do not
  close connections. Each diagnostic connection is created/closed in its own thread;
  reader/migration connections close explicitly. Local runtime is Python 3.12.14 /
  SQLite 3.53.1; official Python 3.12 docs currently display 3.12.16. No dependency
  version was changed.

## Verification and separate review

Initial targeted checks exposed two integration assumptions: idle option protection
stores HEALTHY rather than service STOPPED, and an entry model call cannot be
admitted while holding a position. The migration now checks actual persisted
semantics under exclusive ownership. The fixture uses legitimate paid usage and a
separate unsettled-cost case; no trading guard was relaxed.

Nineteen targeted cases passed: financial/clock preservation, active-owner refusal,
pre/post-commit process death, orphan refusal, tamper/rollback/version mismatch,
missing/foreign/altered diagnostics, overflow/unfinished traces, actual SQLite FULL
during a financial commit, protective exit during injected diagnostic write failure,
paid/unsettled costs and exactly-once settlement, lost acknowledgement without
resubmission, and publication of a mixed account holding two plays.

The unchanged base-commit restore guard rejects a migrated owner with
`RESTORE_AUTHORITY_BINDING_MISMATCH`; all three files remain byte-identical after
that read. Broader compatibility checks passed 353 cases; one cross-UID dashboard
case was skipped because UID 10001 is not mapped in the local namespace. This
selection covers legacy timing/fence behavior, native option execution/recovery,
session reports, publication and harness staging. Tests run without network in a
local user namespace; native children use the installed candidate package. This
is functional validation, not loaded host latency or a new duration experiment.

The implementing assistant reviewed the completed diff separately for accounting,
ownership, concurrency, migration/recovery, complexity, isolation, packaging and
evidence claims. Review removed idle diagnostic commits, preserved the final close
write when shutdown races a flush, disabled v1 timing TEMP machinery on v2, and
included the reader in both isolated staging paths. This is not an independent
human audit. New files pass Ruff; touched legacy files introduce no new findings
relative to the base. Final focused checks and code hashes are in the JSON record.
The promotion review found that a report flag alone could be ignored by a legacy
success classifier; explicit local/host refusal was added and the 199 harness/host
checks passed, including three attempts to inherit a legacy pass with detached
evidence. A final 153-case focused timing/report selection also passed, with the
same unavailable cross-UID check skipped.

## Still required before promotion

Terminal sealing must bind diagnostics, financial commitments, immutable artifact,
configuration and workload and detect removed/changed receipts. New host duration
launches stay blocked until promotion prerequisites are enforced. Then exercise
this migrated format in repeated entry/protective-exit/unknown recovery under
representative history and original deadlines on the approved 2-CPU/2-GiB allowance.
Financial-history growth, report contention, acceptance margin and retained disk
demand still need a supported envelope. No endurance, real-provider, economics,
host-memory or full PAPER-day pass is claimed. No server action is requested yet.
