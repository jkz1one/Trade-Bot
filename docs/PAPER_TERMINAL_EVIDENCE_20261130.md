# Terminal timing evidence — November 30, 2026

Status: implemented and locally checked, **not a qualified trading artifact**.
Base commit: `58843f5c10c49a25859a73a4afa7314ae8d5a6a8`.
The implementing assistant reviewed the completed diff separately; this is not an
independent audit. [Machine-readable checks](PAPER_TERMINAL_EVIDENCE_20261130.json).

Follow-up: [offline handoff integration](PAPER_QUALIFICATION_HANDOFF_20261130.md)
now consumes this API. It distinguishes fully recorded, handled subphase rejections
from failed/interrupted roots; trading health remains a separate workload check.
The checks below describe the initial implementation, not a new host qualification.

## Problem and selected boundary

The new detached timing store deliberately cannot authorize financial operations.
Its live report therefore cannot establish that a completed test retained all of
its diagnostic evidence. A caller-provided `qualification_ready=true` flag would
not solve that problem. The existing host/worker promotion blocks remain intact.

`scripts/paper-terminal-evidence.py` now seals and re-verifies a **stopped owner's
terminal timing evidence**. It is an internal API, not a server instruction or a
deploy/resume command. It verifies the financial restore pair, original archive,
closed diagnostic writers, bounded valid timing records and their financial
cycle/model commitment denominators. Missing, unfinished, dropped, failed,
duplicated, omitted or unmatched evidence prevents issuance of a receipt pin.

The receipt binds exact journal, authority and telemetry file hashes; the original
window; restore identity/generation/state hash; and the expected release, image,
application manifest, configuration, workload and resource contract. The enrolled
configuration hash is independently recomputed from the financial journal.
Verification requires the expected receipt pin, contract and window from the
caller, then repeats the source verification. It does not trust a success flag or
an embedded pin. Altered telemetry, later journal activity, a different image or
a substituted configuration invalidates the retained proof.

This is content identity, not an assertion that owner-writable files cannot change.
Each consumer must re-verify the retained sources and independently retained pin.
The current implementation does not create a second archival copy of the account.

## Concurrency, durability and complexity review

- Acquire the existing exclusive owner lease without waiting. Open all source
  databases in read-only mode and retain DELETE-journal read transactions while
  hashing. No source write, restore-generation advance or financial table change.
- Require all writers to have closed cleanly. The writer-health check is a bounded
  aggregate, not an unbounded Python list of historical writer records.
- Reuse existing checkpoint private-file, deadline, duplicate-key and directory
  durability helpers. The older checkpoint envelope is specific to the stock
  rehearsal schema and a 64-MiB paired bundle; changing that recovery format merely
  to certify option diagnostics would broaden this repair unnecessarily.
- Stream file hashes, cap each source at 512 MiB, cap receipts at 1 MiB, and use a
  maximum 30-second deadline. Existing report row/byte limits remain enforced;
  exceeding them produces incomplete evidence rather than a qualifying sample.
- Publish receipts exclusively, with file and parent-directory fsync. A write or
  fsync failure returns no pin. A retained partial file is not overwritten/adopted.
- Keep existing timing-report semantics and historical v1 receipts unchanged. No
  default migration or diagnostic activation was added to the running engine.

## Official contracts checked

[SQLite rollback-journal locking](https://www.sqlite.org/lockingv3.html) describes
how SHARED readers exclude the EXCLUSIVE lock required for writer commit. The
implementation checks DELETE mode and reads each database before hashing; a
regression attempts a concurrent diagnostic commit and confirms it is blocked.
This reasoning is not transferred to WAL or to hostile filesystem replacement.

[Python 3.12 sqlite3](https://docs.python.org/3.12/library/sqlite3.html) documents
connection thread ownership and that the transaction context manager does not
close the connection. Each connection remains on one thread and is explicitly
closed. The checked documentation is 3.12.16; the local runtime is 3.12.14 with
SQLite 3.53.1.

[SQLite backup](https://www.sqlite.org/backup.html) describes a snapshot of one
database. Several independent backup calls would not establish a single stopped
three-file state, so this change freezes and checks retained sources instead.

## Checks and limits

The first targeted selection passed 26 checks. The expanded selection passed 193
checks across terminal evidence, detached storage and existing host qualification.
After the review replaced writer-row materialization with an aggregate, all 31
terminal checks passed again. New files pass Ruff; the completed diff passes the
whitespace check. Tests ran with network isolation and installed native children.

Cases cover exact source preservation; active-owner refusal; missing or altered
files; financial edits; later commits; unknown/unfinished writers; duplicate and
missing cycle traces; image/config/workload/resource/window mismatch; a fabricated
report even with a recomputed pin; malformed/symlink receipts; deadline and receipt
durability failures; and concurrent diagnostic commit exclusion. A real synthetic
native entry confirms that valid timing evidence with a held position **still does
not claim flat accounting or trading qualification**.

The fixture's image identifiers are test data. Docker is unavailable in this local
environment, so no Docker artifact, resource-performance percentile or host result
is claimed. Artifact metadata in a receipt is a binding to caller expectations,
not an attestation of the actual running container. The host controller must check
that independently. Work before a financial commitment remains unobservable in
the existing coverage model. Hostile alteration of all source/pin material is
outside the existing restore authority's threat model.

## Remaining work

Wire terminal verification into the immutable artifact qualification controller,
including independently retained pins, actual image/resource inspection, the
declared workload and prerequisite receipts. Then qualify representative repeated
entry/protective exit/recovery with growing financial history and unchanged clocks.
Only that completed short-stage contract can admit an identical image to endurance.
The new API always returns `qualification_ready=false`; existing duration and
detached-completion guards remain. No host action is requested by this change.
