# Live timing report isolation — December 3, 2026

Status: the report/writer contention defect has a local failing-before/passing-after
regression and operator-verified short host results on the repaired image. The
original failed run retains its `SQLITE_BUSY` and is not reclassified. Its exact
host lock holder was not captured. No deployment, resume or full-day pass is claimed.
[Original observations and checks](PAPER_REPORT_CONTENTION_20261203.json);
[repaired host entry and series](PAPER_ENTRY_SERIES_HOST_20261203.json).

## Observed failure and decision

The operator's `40859aacd8336f6af99a54a51dbbdaa4da1eef19` entry run used image
`sha256:ff4d7dc7fd98c89d6a641b1aa0bdf0fb3081b5eb634404744a61e66e826177b5`
under `paper-2cpu-2g-v1`. Evidence remains at
`/var/lib/trade-bot-paper-soak/trade-bot-offline-soak-40859aacd833-5zorcrtm`.
It ran its 335.561-second observation, completed two decisions and one synthetic
entry/exit round trip, then failed sealing with `TERMINAL_WRITERS_INCOMPLETE`.
There were no recorded native snapshot, runtime or publication failures, restarts,
OOM or memory-limit events. Peak cgroup memory was 962,121,728 of 2,147,483,648 bytes.
`final_accounting` and terminal proof remain unavailable; fills do not replace them.

The terminal predicate rejects any missing/unclosed writer, pending records, drops,
write failures or retained error. The compact output did not identify which of
those failed. The subsequent read-only extraction showed exactly one writer,
`918e1cbc-df42-47c7-a2a7-a6ee291676a4`: `CLOSED`, `dropped=0`, `failures=1`,
`last_error=SQLITE_BUSY`, `pending=0`, without truncation. Thus the retained write
failure, rather than an unclosed/pending writer, explains the terminal rejection.
It supports a bounded check of the report-lock repair; it does not identify the
original host lock holder or establish repair success.

Source review found that financial reporting already used a private SQLite copy,
but detached timing reporting hashed the entire archived history and queried
timings while holding a source read transaction. That reader excludes writer
commit in DELETE mode. The bounded diagnostic writer correctly retains exhausted
`SQLITE_BUSY` failures; later success cannot erase them. The initial regression
paused real report archive analysis and attempted a real timing write: the old
code produced `SQLITE_BUSY`, one failure and one pending record in 4.57 seconds.
This is a deterministic lock-interaction reproduction, not a host latency sample.

## Repair and alternatives

Live timing reports now use the existing bounded incremental SQLite backup helper
and verify/query the private copy. The original identity, archive hash and financial
commitment denominators are still checked. Explicit report scratch storage is
propagated so the soak keeps its copies on the evidence disk rather than tmpfs.
The source must remain a private DELETE-mode database. Copies are limited to
512 MiB and cleaned on success or failure; copy/analysis deadlines remain bounded.
The existing copier releases source locks between batches and permits only its
existing bounded fallback when a concurrent writer restarts a copy.

This adds a disposable disk copy, not a new persistent store or a history cache.
Increasing writer retries would mask a report lock that grows with history. More
RAM does not remove that lock. Changing diagnostics to WAL would introduce a new
storage/recovery/terminal-hashing contract. Reusing the established report-copy
path is the smaller repair. Disk-copy overhead and supported history volume remain
capacity obligations; no full-session resource claim is made.

The short-test observer now stops when a report already records dropped timings
or write failures; an ordinary running writer is not a failure. Compact host status
includes `timing_storage`, so its failure counts are visible without another query.
Writer budgets, sticky error history, terminal verification, trading deadlines,
financial accounting, risk/model limits and strategy behavior are unchanged.

## Documentation and checks

- [SQLite rollback locking](https://www.sqlite.org/lockingv3.html): SHARED reads
  exclude the EXCLUSIVE lock needed to commit. The regression uses actual SQLite
  locks, not a mocked BUSY response.
- [SQLite backup API](https://www.sqlite.org/c3ref/backup_finish.html): incremental
  steps release source locks between steps; concurrent changes may restart a copy.
  Reuse the existing bounded copier; expensive analysis starts after source close.
- [Python 3.12 sqlite3](https://docs.python.org/3.12/library/sqlite3.html#how-to-use-the-connection-context-manager):
  transaction context managers do not close connections. Each report connection
  remains on its creating thread and is explicitly closed with `closing`.
- [Python 3.12 Thread.join](https://docs.python.org/3.12/library/threading.html#threading.Thread.join):
  a timed join alone does not prove termination. Review confirmed the existing
  owner-close and retained health boundaries; no speculative shutdown change was made.

Final focused selection: **348 passed in 13.56 seconds**, with network isolation,
installed application/native child code, Python 3.12.16 and SQLite 3.53.1. New
coverage includes a small archive and the fixture's 112 MiB archive, a concurrent
commit during paused analysis, snapshot consistency, source preservation, copy
cleanup, capacity/deadline failure, refusal of WAL and early qualification failure.
Existing checks cover corrupt/missing archives, paid usage/protection, sticky write
errors, terminal freeze/hash/tamper rejection and host orchestration. Docker
orchestration remains simulated locally. The new test passes Ruff; edited older
files retain 22 existing lint findings with no additional findings. Whitespace
check passes. No long soak was used to find this defect.

The implementing assistant separately reviewed the diff for concurrency, cleanup,
failure semantics, accounting separation, disk bounds, API compatibility and
observability. This was not an independent human review. The failed host result is
preserved. The repaired `fa21f7a` single entry was independently verified at
18:14:11 UTC, followed by a three-fresh-account series verified at 19:06:15 UTC.
Both used image `sha256:70319495246ed723eacc0e1f3ba21f83ef5e583d3484fa89057fd660bdee530b`
and the unchanged 2-CPU/2-GiB allowance. The single run reported zero failed/dropped
records and no unclosed writer. The terminal verifier accepted every series trial,
with one entry/exit and flat accounting each. The minimum reported native
budget-minus-transport margin was 3.708739 seconds. There were no series restarts,
OOMs or recorded publication failures. This is bounded host confirmation of the
repair and immutable-image handoff, not a reliability percentile or incident proof
for every previously observed publisher/feed failure.

The three trials use fresh accounts. Supported financial-history growth and
continuous same-owner recovery remain source-work obligations before endurance.
Container-lifetime memory peaks are cumulative across trials; the observed maximum
of 1,601,036,288 bytes is not a per-trial reset or long-run capacity guarantee.
No further host launch follows automatically from this milestone.
