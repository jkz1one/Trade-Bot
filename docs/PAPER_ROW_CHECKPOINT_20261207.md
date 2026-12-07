# Bounded financial-write verification

This implements the write-verification part of delivery-plan step 1A on disposable
copies. It does not migrate the deployed account or authorize PAPER resume. The
operator procedure remains [PAPER_NEXT_SESSION.md](PAPER_NEXT_SESSION.md).

## Problem, decision and falsifier

The retained-history host candidate `616d998` timed out during preparation at
2,477/2,500 inputs; the earlier `5438a01` completed preparation but failed its
second CALL entry. Packet normalization reduced duplicate bytes but still hashed
every retained financial row before and after each transaction. More caching or a
larger trading deadline would leave that history-dependent work in the entry path.

Use a versioned durable row fingerprint index in the independent restore authority
and one continuously verified writer connection. Fully verify all retained rows
when opening a writer, recovering, verifying a backup or explicitly checking a report.
While that connection remains intact, record its changed row identities with
connection-local triggers and advance only those fingerprints in the same atomic
transaction as the journal. No rows or original payloads are discarded.

This is a storage-protocol replacement, not a cache of past validation results.
It avoids rewriting every history consumer or the financial reducers to address
the measured repeated integrity scan. A reducer checkpoint/archive remains a
separate option if a declared order-history workload demonstrates that need.

| Alternative | Consequence and decision |
| --- | --- |
| Keep complete scans and add CPU | Does not remove growth with retained history; retain 2 CPU/2 GiB as the selected worker comparison profile. No new hosting purchase. |
| Another encoding cache | Still scans history and adds invalidation state; rejected by the approved plan and the measured mechanism. |
| Move all history to archives and rewrite reducers/readers | Larger accounting, recovery and compatibility surface. Defer until order-history evidence requires it. |
| Durable row index with one guarded SQLite writer | Selected. Preserves native rows and accounting while making the verification work of a continuing transaction proportional to changed rows. Startup and independent verification remain linear in retained history. |

The falsifier is concrete: after one complete verification, ordinary native writes
must succeed with full-history verification functions disabled; outside edits and
uncertain commits must never reuse that writer. Retained-load trading must still
complete under the original entry/protection clocks, including two abrupt deaths,
with no duplicated submit or charge. A microbenchmark alone cannot close this.

## Consumer and working-state map

| Consumer/state | Retained behavior |
| --- | --- |
| `ExecutionJournal.write`, native admission, reconciliation and protection | All writes share a serialized connection; transaction receipts and changed-row fingerprints advance atomically. The SQLite writer is held only for each transaction. |
| `execution_control`, current runtime state, risk/ledger and active orders | Same native schema and validators. No copied or independently funded account. No admission/risk/quote-clock changes. |
| Runtime packet readers and Scope action evidence | Existing packet references resolve original bytes through `packet_history`; sequence and identity checks remain. |
| `mixed.accounting.reconstruct`, portfolio history/reservations, model spending | Same complete financial inputs and reducers. No financial event is summarized away. Work can still grow with retained **trade** history; the flat-history workload is not a many-trade capacity claim. |
| Events, snapshots, closed orders, decisions and model receipts | All retained in the journal and independently indexed. Reporting/export schemas and public order receipts are unchanged. |
| Dashboard publisher | Existing pinned read transaction and bounded display windows, with all required order/cost evidence. A display database is never accepted as an execution source. |
| `read(verify_restore=True)`, restore status and options backup verification | Stream every protected row against the durable authority index. Ordinary reads that did not request restore verification keep their existing behavior. |
| Detached timing writer | Existing separate telemetry protocol and gaps; no financial authority gained. Closing the owner also closes its persistent financial connection. |

## Protocol and failure boundaries

The explicit stopped migration requires a verified v3 packet-history pair, private
files and the exclusive runtime lease. It refuses active owners and unsupported
table layouts. It adds `execution_row_checkpoint_binding` to the journal and
`restore_checkpoint` / `restore_rows` to the authority, changing its schema to
`execution-restore-authority-v4`. Original financial rows compare exactly before
and after migration. The source authority hash/version, schema definitions,
authority identity and migration timestamp remain bound in both files. Old code
rejects the new protocol; rollback cannot mean installing an older writer against
a migrated account. No deploy/resume/candidate helper enrolls this migration.

The new head is a versioned transaction receipt over the prior head, generation
and changed-row fingerprints, rather than the old whole-state digest. A new writer
streams every row and rowid against the authority index, checks exact catalog and
authority layout, and cross-checks the two generation/head bindings. Both database
files use disk-backed DELETE journals and FULL synchronization. Main and authority
advance in the same attached transaction.

Each successful writer session retains only its connection, fixed schema catalog,
file identity/stamps and a changed-row set bounded at 8,192 identities per
transaction. TEMP AFTER triggers cover insert/update/delete, including changed
rowids and unique-key REPLACE victims. Savepoint or statement rollback can leave
extra identities in this set; the final row is reread before updating its index,
so an aborted statement cannot leave a false fingerprint. Exceeding the bound
poisons the transaction even if the caller catches the immediate SQLite error.

The journal serializes threads and rejects nested/unavailable/forked writer use.
Same-connection `data_version`, inode/device and private-file metadata checks
detect other-connection commits and file replacement. Unknown DDL, direct authority
or binding writes, transaction termination and connection-control APIs are denied
to callers. Statement caching is disabled so internally prepared authority SQL
cannot be reused under caller authorization. Failures discard the connection;
reopening starts with a full audit. A post-commit uncertainty remains an error,
requiring reconciliation instead of pretending the transaction did not happen.

The trust boundary remains the trusted application process, SQLite/VFS and private
owner files. This is not protection against arbitrary hostile Python in that
process, privileged concurrent filesystem surgery, or rollback of **both** files
together. No external monotonic service is introduced. Crash tests exercise
process death immediately before and after commit, not physical disk power loss.
Restore verification must not be described as a cryptographic signature or an
independent off-host witness.

## Loaded-run finding: unnecessary whole-database publication copies

The first loaded CALL run prepared all history in 295.29 seconds, then stopped
20.19 seconds into trading with `CONNECTED_PUBLICATION_FAILED`. Its existing
incremental backup exhausted the bounded restart policy while the account was
being written. It remains a failed run; no deadline or result was relabeled.

The prepared journal occupied 261,136,384 bytes, of which 47,735 4-KiB pages were
free. A full backup still copied those pages. Reproducing the existing display
projection on that account, pinned to two CPUs, produced the same required table
windows in 0.031 seconds and 3,670,016 bytes. The broad backup comparison showed
cache/order sensitivity, so changing backup batch size was not accepted as proof
of a durable repair.

Publication now captures only the required display input rows in one bounded
read transaction, then detaches the owner **before** final display projection and
expensive accounting checks. A small private staging database preserves the
existing separation between trading and potentially slow display work.
It retains all existing display evidence and the original five-second publication
budget, half-second source-read allowance, source/display capacity bounds,
identity checks, final fsync, and retained failed-pending-file behavior. Lock acquisition retries remain bounded by the publication deadline. A capture
that exceeds its read allowance rolls back and releases the source before any
new attempt; it never holds or renews an expired snapshot. There is no source VACUUM, history deletion or change to
financial transactions. General session reports still retain their independent
full-source copy path.

This targeted consumer repair follows step 1A's active-state/history map and the
actual loaded failure. It replaces redundant copying of unused pages, avoiding a
new account migration/compaction mechanism or a looser trading/protection deadline.
SQLite [read transactions](https://www.sqlite.org/lang_transaction.html) retain a
consistent snapshot until the transaction ends; all display tables and their
checkpoint are copied in that single snapshot. Only the unfinished private target
uses synchronous=OFF; completed publication is explicitly fsynced after accounting
verification. Native journal and authority remain DELETE/FULL.

The initial direct-projection variant passed 54 focused checks but the broader
installed run stopped at 279 passes, one skip and one failure: delayed display
projection still blocked native commits. That failed experiment changed the
implementation to the two-stage capture above; the existing protection test was
not relaxed. The final source run passed 63 checks with one privilege-dependent
skip, including delayed display processing while native protection completes.
Tests also cover unchanged display/accounting, source locks, transient acquisition
contention, read-bound expiry, retained previous display and unchanged source bytes.
The skip is not a host permission pass. The installed repaired publisher also published directly from the failed loaded
fixture in 0.101 seconds including binding checks; the original journal, authority
and venue remained byte-identical. This was a stopped fixture, not concurrent
trading or server evidence. The final installed selection passes 287 checks with one cross-UID privilege
skip in 182.81 seconds. This includes native entry/exit, Scope, reports, publisher,
restore and independent protection. The changed candidate is application manifest
`8b45a4c392bc584b9d6bff2409ba5207392e24b69f3b96e429cad7d481084783`,
artifact inputs `d96a6da6b11d4e038cbf0b66ab7c2887984b715b26351cf9c6e20ec1f1410501`,
published as implementation `2057f6e3fe9d903ef41087a567b411e6cd905b60`.
Continuous results follow in the validation receipt.

### Retained-load follow-up and bounded capture retry

Implementation `2057f6e` completed the CALL case: three round trips, six submits,
three model charges, two abrupt recoveries and a verified flat terminal account.
The final cold restore audit also passed. Total elapsed was 912.34 seconds,
including preparation; peak sampled tree RSS was 669,646,848 bytes. This pass
belongs to its exact prior artifact and is retained in the validation receipt.

Its PUT case completed two round trips, then failed after 408.07 trading seconds
when a publication SQL progress callback interrupted a capture at the half-second
read bound. This was not the 720-second lifecycle deadline. A single capture attempt
was therefore insufficient under the observed variability even though the overall
publication still had its original five-second allowance. That PUT run remains
failed; no successful earlier sample or CALL result can erase it.

The targeted correction permits at most three **fresh** capture attempts within
the same five-second publication budget. Each keeps the original half-second read
allowance. An expired attempt clears the progress handler, rolls back all staged
rows, releases the native read transaction and yields briefly so waiting native
commits can proceed. It then acquires a new source snapshot; it never extends an
old snapshot or resumes partial rows. Integrity/schema/accounting failures still
fail immediately. Return diagnostics expose capture attempt and retry counts.

Deterministic tests exercise both a post-copy timeout and an actual SQLite
`SQLITE_INTERRUPT`, prove the source is unlocked between attempts, and verify
unchanged accounting and exact projected contents. Persistent expiry still fails
and retains the last good display. The installed affected selection passes
179 checks with one privilege-dependent skip in 59.99 seconds. New CALL and PUT
runs use separate CPU pairs on the same shared local environment; each keeps two
CPUs and the existing 2 GiB sampled-RSS ceiling. Their final candidate identity is
application `9163439f7ce20cc962f17c7bbbd092a106c9da221d09716492f39dc978edeea3`,
artifact inputs `2c14996e6039200937ce2714632a80fe9ccd7d59453cc5cc119e8ebdcd1228f1`.

## Report backup repair under continuous writes

The next immutable candidate (`5b677b6`, application `9163439f...`, full hashes in
the receipt) kept publication healthy, but both loaded cases exposed the common
report backup path. CALL failed in trade at 311.83 seconds. PUT passed the
610.79-second trade/crash and 9.06-second held-position recovery, then failed in
protection at 12.05 seconds. Both report `REPORT_SOURCE_COPY_DEADLINE`. The async
report error does not identify which source failed; owner, timing and collector
copies all use `sqlite_copy.private_backup`. These runs remain failed evidence.

The helper previously allowed only one half-second pinned attempt after an
incremental-copy restart, then one advancing unpinned attempt. A transient stall
could exhaust those attempts well before the five-second overall allowance.
The targeted repair permits at most three fresh pinned attempts, each still
limited to half a second, with rollback and a short unlocked yield between them.
The original total deadline, capacity checks and final advancing unpinned fallback
remain. Persistent failures still fail the report; no error is suppressed.

Alternatives considered: extending the active deadline would weaken the contract;
copying only report projections would require a new schema/accounting boundary for
three distinct databases; compacting the owner would not address dense timing and
collector copies. Reusing the existing SQLite backup API with bounded fresh retries
is the smallest repair that preserves every row and the existing report contract.
Whole-file report copying remains linear in database size and is not a claim of
unbounded report capacity.

A deterministic test interrupts a real partial SQLite backup, verifies the source
read transaction is released, lets a waiting writer commit, then verifies the fresh
retry contains that new complete snapshot. Together with existing persistent-lock,
restart, final-deadline and capacity cases, the focused selection passes 16 checks.
A bounded two-CPU comparison copies the three retained files with header commits
every 10 ms (two attempts per version/file): old code passes 4/6, timing out twice
on the owner; repaired code passes 6/6 with every row/schema equal and integrity
checks successful. Repaired trials needed only their first pinned attempt, so
cache/order differences can explain that comparison. The deterministic test, not
the six successes, demonstrates the added retry path. This diagnostic is not
financial activity or a reliability percentile. The affected installed regression
passes 180 checks with one privilege-dependent skip in 57.63 seconds. Both loaded
CALL/PUT checks pass on application
`81217e2f2cba64bff1ce9abb03c9a086052c24aa376c6e1baf304803e70a13da`,
artifact inputs `7812c52a3f828d7b8d9dd6ab6561ab8eae86c9bdc16c4bcd194c82171d1baa7a`.

## Final loaded local proof

Implementation `58dc6e336a39f66b4a1e749116b278523a736838` passes both fresh cases
on the final application/artifact hashes above. They ran concurrently on separate
CPU pairs in the same environment, with network disabled and installed application
bytes checked against the source. Original phase exit requirements are 0 / 86 /
87 / 0; both cases meet them within the unchanged phase budgets.

| Case | Prepare / trade / recover / protect seconds | Total seconds | Peak sampled tree RSS bytes |
| --- | --- | --- | --- |
| CALL | 315.20 / 610.51 / 9.03 / 22.88 | 957.75 | 546516992 |
| PUT | 301.20 / 612.37 / 9.81 / 23.12 | 946.73 | 546791424 |

Each owner retains the full 2,500-input-per-table / 10,000-flat-snapshot preparation,
then records three entry fills, three exit fills, exactly six submits and three
synthetic model charges. Both finish flat with zero unresolved orders and entries
halted. Recovery preserves the pre-crash cost and decision fingerprints. A separate
read-only full restore verification after shutdown returns VERIFIED for each pair.
Concurrent reports and publication complete without reported failures. A stopped
report from each owner also reconstructs all three round trips; hashes confirm
all five owner/collector database files stay unchanged. The two interrupted timing
writers remain explicitly recorded as expected abrupt-death evidence. This does
not substitute for the unfinished duration/full-release terminal gate. The raw
phase evidence and hashes are retained in the validation receipt.

There are two passes on this final artifact. Earlier failures remain failed under
their original artifacts; the earlier successful CALL case remains separate evidence.
This is a finite local correctness/capacity observation, not a reliability percentile,
strategy economics, full trading session, arbitrary trade-history capacity or host
qualification. The synthetic price path and model replies cannot establish
profitability or authentic provider feasibility. No original account is used.

## Dependency behaviors relied upon

Validated locally with Python 3.12.16, SQLite 3.53.1 and all 60 pinned runtime
dependencies. The production image must be separately built and qualified.

- SQLite's [data_version contract](https://www.sqlite.org/pragma.html#pragma_data_version)
  changes on another connection's commit, not on this connection's own commits.
  Values are meaningful only when compared on the **same** connection. Therefore
  losing/replacing the writer requires a full verification; a new connection's
  counter is never treated as proof of continuity.
- [TEMP triggers](https://www.sqlite.org/lang_createtrigger.html#temp_triggers_on_non_temp_tables)
  fire only for the connection that defines them. They are explicitly attached to
  `main.<table>`; outside writers are caught by continuity checks, not credited as
  authorized changes by persistent triggers.
- SQLite [REPLACE semantics](https://www.sqlite.org/lang_conflict.html)
  fire delete triggers for replaced rows only with recursive triggers enabled;
  the update hook does not report those deletions. This writer enables and protects
  recursive triggers and tests replacement victims instead of relying on an update
  hook or change count.
- SQLite [attached transactions](https://www.sqlite.org/lang_attach.html)
  are atomic across database files when the main database is on disk and journal
  mode is not WAL. Both files retain DELETE/FULL; this implementation does not
  substitute WAL or split the authority update into a second commit.

- SQLite's [backup API](https://www.sqlite.org/c3ref/backup_finish.html) restarts
  an incremental backup when another connection changes its source. Abandoning an
  incomplete backup rolls back its destination transaction. The wrapper therefore
  retries complete fresh snapshots after releasing the source read transaction;
  it never appends partial rows from a failed attempt. Fatal SQLite errors are not
  treated as retryable timeouts.

## Validation and interpretation

The initial write-checkpoint application matched 346 application files and all
60 runtime pins. The later publication repair has its own candidate identity in
the [validation receipt](PAPER_ROW_CHECKPOINT_VALIDATION_20261207.json).
Application manifest: `0aa8e7e3dc7058d339ef571fdbbf31ba481e3445613e2f4a17b6b365fe3b6622`.
Artifact-input hash, including fixtures/scripts:
`f6f9dec0b0b19edb14af3f40b7d70854d2f3562c7918e814165fb1a07c1b8f92`.

The selected installed regression run passed **497 tests in 257.69 seconds**.
It covers migration atomicity/lease refusal, logical equivalence, journal-only
rollback, outside row/schema/authority edits, denied connection controls, bounded
change tracking, savepoints/REPLACE, concurrent writes, before/after-commit process
death, accounting, native CALL/PUT entry/exit, Scope and recovery. It is not a full
repository test count or connected-provider acceptance. `ruff --select F` and
`git diff --check` pass; repository-wide style cleanliness is not claimed.

The first native checkpoint lifecycle exposed an unconditional constructor chmod
that changed ctime and correctly invalidated continuity. The constructor now sets
the existing required mode only when necessary. The native CALL/PUT tests then
passed; private-file checks remain unchanged. The first benchmark candidate was
also superseded after strengthening non-prefixed index/trigger schema coverage.

Final finite comparison, two CPUs, 2 GiB address-space ceiling, local `/tmp` tmpfs
(storage latency is not representative of the server disk):

| Inputs per packet table / added flat snapshots | Prior v3 warm write median | v4 continuing write median | v4 full writer-open verification |
| --- | --- | --- | --- |
| 100 / 400 | 14.64 ms | 0.77 ms | 16.39 ms |
| 2,500 / 10,000 | 245.78 ms | 1.04 ms | 280.58 ms |
| 5,000 / 20,000 | 523.96 ms | 0.91 ms | 621.55 ms |

Each v3 case has one cold and two warm transactions; each v4 case has eight
continuing transactions plus a separate full open. The measurement order alternates
for the middle case. Generated copies use native packet/snapshot shapes and preserve
logical packet hashes, but do not represent new market observations. Peak process
RSS was 531,857,408 bytes. These medians describe this finite local comparison;
they are not admission latency, a reliability percentile or host qualification.

A stopped options storage pair was also copied through the existing migration
helper under the owner lease and both reserved database locks. Its logical contents
matched, all five source files remained byte-identical, and the copy passed full
verification before and after a new write. This is not a complete runtime handoff.
The older generic checkpoint exporter correctly rejected the options schema; its
execution-rehearsal-only boundary is preserved.

The subsequent continuous checks use the actual controller, original five-minute
slots, 2,500 native input captures, at least 10,000 flat snapshots, 112 MiB initial
timing evidence, concurrent publisher/reports, three paid round trips and two
abrupt deaths per owner. Preparation remains bounded at 900 seconds; trade,
recovery and protection remain 720/75/90 seconds. No live/provider credentials or
network are available. Local memory is sampled process-tree RSS, not a Docker
cgroup limit or cross-UID host permission proof. Filesystem cache is outside that
RSS measurement. Terminal results are retained in
the accompanying validation receipt.

Review is by the implementing agent, not an independent human audit. The separate
diff review covers atomicity, rollback, connection ownership, schema coverage,
accounting consumers, reporting contention and finite performance limits.

The next dependent work is production-image/host validation of this declared
workload, supported trade-history capacity and the unfinished duration/full-release/
promotion mechanisms, alongside authentic input feasibility. No performance number
grants deployment permission.
