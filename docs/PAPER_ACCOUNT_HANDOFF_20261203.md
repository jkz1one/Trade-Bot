# Paused account handoff

December 3, 2026. Implementation and local failure checks; not a deployment
receipt. The existing full-release gate remains closed. The operator has
authorized completing the work and resuming daily PAPER once its prerequisites
are satisfied.

## Observed progress and remaining problem

[Operator output](PAPER_MIGRATION_HOST_20261203.json) now verifies migration and
dashboard publication on a private copy of the retained account in the qualified
`fa21f7a` image. All financial tables and runtime configuration were unchanged;
the original source was read-only. The retained account includes 9,412 events,
7,577 snapshots and 1,665 mixed-input rows. This is real retained history, but
copy/publication success alone does not prove loaded entry latency or future
history capacity. Headless schema authentication passed with zero market reads.
The continuous recovery worker was started; no terminal host result has been
received at this revision.

Review found that `paper-release.py` could install code but never migrated an
existing v1 account. Its automatic rollback also assumed an unchanged storage
format. Once migration commits v2, reverting only the application can leave an
incompatible controller installed. Merely stopping an enabled timer does not
prevent it from starting after a host reboot.

## Implementation

- The helper can use a separate clean runtime checkout, so newer installation
  helpers do not force a rebuild of the already qualified production image. Its
  source digest, release, image and entry-series proof still have to match.
- Preflight can inspect the existing `daily-20261123` timeout through the existing
  exact `review_timeout` predicate. It neither clears the hold nor creates a
  resume approval. Additional failures, holdings, changed identities or other
  blockers remain blockers. An active offline qualification worker prevents
  provider preflight or installation.
- Activation records the old configuration, managed units and daily state, then
  durably pauses the controller before switching code. It installs compatible new
  code while the account is still in its old format. Pre-migration installation
  failure can restore the old code/configuration, but leaves the schedule paused.
- Under the controller lock, a network-isolated child in the pinned image checks
  the original source against the successful rehearsal, takes the owner lease,
  copies the SQLite pair and venue/configuration, verifies financial content,
  fsyncs backup files/directories, and records `BACKUP_VERIFIED` before migration.
- The existing `migrate_stopped` API then owns its runtime lease and atomic
  DELETE/FULL attached-database transaction. The wrapper releases its separately
  opened lease before calling it; holding both would conflict. Durable scheduler
  pause and the controller lock cover the transition. The application rechecks
  stopped ownership and restore authority inside its transaction; the wrapper
  also compares all financial tables and configuration afterward. Out-of-band
  changes cause review, never an automatic rewind or resume.
- The parent records `migration_attempted` before launch. Any failure or lost
  response from that point keeps the compatible new application, durable pause,
  backup and evidence. It never restores the original financial files or rolls
  back to old code. It rechecks the same owner and exact timeout review, publishes
  the migrated display, then updates the dashboard reader. Success is
  `RELEASE_INSTALLED_PAUSED`, not a resumed scheduler.

The internal child is not a second operator procedure. It has no provider/model
transport, enrollment, reset, execution dispatch or scheduler control. The
existing release promotion guard still prevents activation from short entry proof
alone; this change does not silently bypass unfinished history/endurance work.

## Validation and review

The new child is executed at its actual root-level container paths in a private
mount/user/network namespace, with a read-only root, separate writable disposable
owner and backup mounts, isolated Python and warnings as errors. It preserves an
account with two actual portfolio orders and held positions. Failure checks cover
changed source, held owner lease, failed backup synchronization, abrupt process
exit before migration and immediately after its real commit, and refusal to
overwrite prior evidence. The paired backup remains independently verifiable.

Host orchestration checks simulate Docker/systemd to exercise installation failure
before migration, uncertain migration outcome, reader failure after migration,
preserved daily history/review hold, external helper versus runtime identity,
rehearsal mismatch and the exact retained-timeout predicate. Those simulations
are not host execution or full-release qualification. The actual namespace child
is a path/mount/integration regression; Docker is unavailable in this executor.

Validation completed: seven real account-upgrade checks; 24 release orchestration,
receipt and launch-boundary checks; 22 artifact checks. Existing migration,
detached-telemetry and daily-controller regressions also pass. In the broader
140-case invocation, 135 passed and five correctly rejected the unprivileged
executor; those five root-only daily checks passed in an isolated root user
namespace (3.39 seconds). Later targeted checks cover the added timeout-review and
container cases. Ruff and whitespace checks pass. None of these local results is
a Docker/cgroup, host-account or full-day performance claim.

The implementing agent reviewed the final diff separately for accounting,
interruption, concurrency, downgrade, credential isolation and operator scope.
An initial test assertion named the standalone stock-fill table, while this
fixture stores its two held orders in `execution_portfolio_orders`; the assertion
was corrected to that actual persistence contract. Existing root-only daily tests
were rerun in an isolated root user namespace after correctly refusing the
unprivileged executor. Neither issue was worked around in production code.

## Official references checked

- [SQLite ATTACH](https://www.sqlite.org/lang_attach.html): cross-file transaction
  atomicity requires the documented disk-backed main database and non-WAL journal
  conditions. The existing migration enforces DELETE/FULL for all three databases;
  the installer delegates that transaction rather than replacing files itself.
- [Python 3.12 SQLite backup](https://docs.python.org/3.12/library/sqlite3.html#sqlite3.Connection.backup):
  backup operates on one database at a time. Holding the owner lease and verifying
  the copied restore binding establishes the pair; two backups alone do not.
- [systemctl 255](https://www.freedesktop.org/software/systemd/man/255/systemctl.html):
  enablement and runtime activation are separate. The durable application pause
  complements timer quiescence, and installation uses `--keep-timer-stopped`.

Remaining acceptance: stopped host recovery result, supported-history/load and
endurance promotion, authentic provider inputs, original-account installation,
exact timeout resume and observed daily operation. Current operator action is
only in [PAPER_NEXT_SESSION.md](PAPER_NEXT_SESSION.md).
