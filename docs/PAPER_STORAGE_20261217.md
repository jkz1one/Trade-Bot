# Storage before a pinned PAPER diagnostic

December 17, 2026, New York. [Server observation](PAPER_PREPARATION_HOST_20261217.json) · [Current operator procedure](PAPER_NEXT_SESSION.md) · [Read-only tool](../scripts/paper-storage.py)

## Scope and decision

The operator measured 15,942,560 KiB available (15.204 GiB), 81% used and 8,283,867 inodes free on the root filesystem. The five stopped databases alone occupied 818.37 MiB. These are historical samples. None of those bytes is available for reuse. The [preparation comparison](PAPER_PREPARATION_20261217.md) also saw an extra 284,946,432-byte rollback journal during a local overwrite test. Sizing from final database size alone would miss that temporary peak.

SignalFlow's [backup policy](https://github.com/jkz1one/SignalFlow/blob/f9eaf2c1b5d13dca287ee7138126883065b00395/scripts/production/backup.sh) ages its own backup sets, while its [monitor](https://github.com/jkz1one/SignalFlow/blob/f9eaf2c1b5d13dca287ee7138126883065b00395/scripts/production/monitor.sh) watches the filesystem independently. Keep monitoring separate here. A prior candidate's worktree can supply the next runtime and the live readers reverify earlier receipts. Neither age nor a stopped container proves the work can be discarded. No purchase, pruning job or scheduled process follows from this sample.

## Preflight

Only a pinned, bounded candidate uses the new forecast. It reads the evidence filesystem before creating retained worktrees and again before each worker. It never walks the inventory on this path. Full receipts retain each sample. Compact status shows the latest. Missing or inconsistent counters or a shortfall prevent starting the next diagnostic. Earlier stages remain recorded. No worker is interrupted by this check.

| Remaining work | Assumed additional growth | Minimum available with reserve |
| --- | ---: | ---: |
| History, two recovery cases and four entry trials | 6 GiB | 8 GiB |
| Single entry and three more trials | 2.5 GiB | 4.5 GiB |
| Three entry trials | 2 GiB | 4 GiB |

The engineering allowances are 3,584 MiB for the combined case and two retained recoveries (three 1 GiB trees plus 512 MiB for simultaneous migration and publication work), 512 MiB per entry trial and another 512 MiB for worktrees, logs and metadata. Keep 2 GiB available beyond the projection. Allow 8,192 more inodes for a pair of roughly 1,200-file checkouts and generated files, leaving 16,384 for unrelated work. The minimum is 24,576 available inodes at each sample. The old sample would have left 9.204 GiB before deducting the reserve. [Linux statvfs](https://man7.org/linux/man-pages/man3/statvfs.3.html) reports availability to an unprivileged user via f_bavail and f_favail. Multiply available blocks by f_frsize.

These are provisional planning assumptions. There is no exclusive reservation, future upper bound, growth rate per day or guarantee against concurrent writes. Validate them against retained peaks and separate Docker volumes before expanding coverage. Builds, reporting, duration, migrations outside the bounded run and production need their own budgets. Storage never grants permission to trade or overrides a failed gate.

## Dry run and retention

The standalone inventory has a fixed private evidence root and no write, move or delete operation. The default is a summary. Details add recognized job names, charged blocks, log sizes, hold reasons and narrowly identified derived bytecode paths for review. It reports **zero reclaimable bytes** even after a clean scan.

- Sum allocated [512-byte blocks](https://docs.python.org/3.12/library/os.html#os.stat_result.st_blocks) once per device and inode. Keep file counts separate. Do not equate apparent file length, sparse files or [shared Docker layers](https://docs.docker.com/reference/cli/docker/system/df/) with recoverable capacity. Docker layers are excluded.
- Start from an owned, private root. Use [descriptor-relative opens without following links](https://man7.org/linux/man-pages/man2/open.2.html) on each traversed component. Check directory and receipt [mount IDs](https://man7.org/linux/man-pages/man5/proc_pid_fdinfo.5.html) and file identity. Read only allowlisted top-level JSON metadata, at most 512 KiB per file. Traverse at low priority with a 250,000-entry limit, a depth limit of 24 and a 30-second elapsed check between entries. A blocked system call can take longer.
- Suppress all review suggestions on missing primary receipts, ambiguous references, changes detected during the walk, unreadable paths, links, unexpected root items or interrupted cleanup. Only bytecode with corresponding source under a completed, apparently unreferenced candidate can appear for review. A receipt can be stale. This scan cannot prove process liveness, Docker mounts, Git dependencies, external references or full restoration.
- Preserve all financial, recovery, unknown, active, failed and referenced records. Never retire accounts, credentials, orders, fills, authority files, worktrees, retained databases or service logs on this scan. The existing [Docker local driver](https://docs.docker.com/engine/logging/drivers/local/) is configured for rotation at 10m with two files on the diagnostic container. The regression checks the generated arguments. Rotation of host logs and actual daemon settings remain unverified.

The implementing agent reviewed descriptor handling, bounded work, root identity, diagnostic ordering, partial failures and preservation of accounting and recovery artifacts. The first incomplete-tree regression found a manifest without its primary receipt could still allow a bytecode suggestion. The corrected scanner requires a recognized primary receipt. All 23 storage tests and the wider 371-test selection including them passed locally. A future retirement mechanism still needs a shared lock, complete dependency and restore proof, last-moment revalidation, reversible quarantine, a durable audit record, safe restart and explicit authorization. No server scan or cleanup has run.
