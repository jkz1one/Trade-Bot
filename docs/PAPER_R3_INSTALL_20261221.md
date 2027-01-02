# R3 paused installation preparation

December 21, 2026 • Implementation and offline verification. Host preparation,
provider results, installation and migration of the original PAPER account
remain unconfirmed. The [operator page](PAPER_NEXT_SESSION.md) is the
only current procedure.

## Decision

The [operator reservation](PAPER_PROVIDER_R3_SCHEDULED_HOST_20261221.json)
schedules one existing diagnostic at 10:05 New York time. Eligibility for
paused installation expires five minutes after the last sample. A manual
status check followed by another round of operator instructions can use
up that time. A faster server would not remove the delay. Repeating the
diagnostic or extending the deadline would change what the receipt proves.

Stage the known inputs early, keep the qualified installer intact and ask
for a decision in the operator's terminal only when the result is current.
The [administrative helper](../scripts/paper-r3-install.py) at `b28dec21`
observes the original `ce1a0bc` reservation. It loads installation code
from the [offline release](PAPER_OFFLINE_RELEASE_HOST_20261221.json)
at `7b86a34` and reuses runtime `0126433` and its qualified image.
There is no rebuild or additional duration run. The actual time needed to
revalidate and install on the host remains unmeasured.

## Before the session

- Revalidate the reservation and offline chain, local access configuration,
  image, entry series, installed checkout, managed units, dashboard binding,
  enrollment files, idle state and storage. Read the target plan in the
  pinned image with networking disabled. Recheck the saved November 23
  failure against the original timeout predicate. Save the temporary
  report outside daily state. Any additional blocker stops preparation.
- Make a private extra owner copy under the runtime lease. Check the
  rehearsal identity before and after copying, refuse SQLite journal,
  WAL and SHM files, compare byte counts and digests and run SQLite
  integrity checks on the copies. [SQLite's backup guidance](https://www.sqlite.org/howtocorrupt.html#_backup_or_restore_while_a_transaction_is_active)
  explains why copying during a transaction can mix file states.
  Flush buffered writes before [fsync](https://docs.python.org/3.12/library/os.html#os.fsync)
  and sync directories before acknowledging readiness. Retain incomplete
  copies without a ready receipt.
- This backup shares the server's failure domain. It covers the stopped
  account files only. The [existing installer](PAPER_ACCOUNT_HANDOFF_20261203.md)
  saves the prior installation and creates its own financial-history-verified
  backup before migrating. It never relies on the extra copy to skip a check.

## Decision and recovery

The watcher polls the existing result every four seconds for up to 35 minutes.
Require the real SPY/QQQ DEGEN proof, three verified samples, one successful
model metadata request, zero orders and model generations, unchanged owner,
matching offline receipts, correct date and current eligibility. Discard
queued terminal input. A fresh interactive decision claims a single request
on disk. A second exclusive claim guards the worker.

An [Ubuntu 24.04 transient service](https://manpages.ubuntu.com/manpages/noble/man1/systemd-run.1.html)
runs independently of SSH. Type=exec acknowledges the executable start.
The completion receipt is separate. The service has a 1,800-second ceiling
and no restart. Recheck the reservation, current proof, maintenance window,
storage, unchanged configuration, source and additional backup. Take the
release and gate locks. The existing installer rechecks eligibility on
entry, before switching code and again at daily installation. It may still
refuse an expired result. The budget does not restart at approval.

Preserve the activation interlock and existing migration recovery behavior.
A missing acknowledgement, changed evidence or partial migration requires
review. Never replay an ambiguous request. The success reader checks the
installed helper and image, verified paired backup, resulting owner identity,
unchanged history and runtime configuration, persistent pause and retained
review hold. An enrolled Swing history can require a separate read-only
catalog request during installation. No enrollment change, scheduler
resume, model generation, LIVE enablement or order submission is included.

## Implementing agent review

Reviewed handoff timing, contention, storage, account consistency, retained
helper identity, failure reporting and interrupted SSH. Compared the pinned
source files with the tested copies. Local Python 3.12 checks with warnings
as errors passed across eight targeted suites, 273 tests total. These
comprised 263 ordinary tests, two isolated mount tests and eight tests
requiring root file ownership in a disposable user namespace. The latter
eight were first checked with simulated ownership and then passed using
the original permission checks. Subtests are excluded from these totals.

The [40 staging tests](../tests/test_paper_r3_install.py) cover source and
backup drift, low storage, lease contention, failed writes, stale or changed
provider proof, operator decline, single dispatch, reconnect, the retained
timeout and real disposable SQLite migration and receipt checks. A separate
pseudo-terminal check discarded early input and distinguished confirmation
from decline. A disposable Git test exercised the preparation command,
safe reentry and refusal of a changed staging worktree. The server, live
systemd and Docker state, and real provider responses require host evidence.
No reliability or trading-readiness claim follows from these tests.
