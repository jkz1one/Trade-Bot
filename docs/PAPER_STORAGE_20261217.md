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

## Before reporting and duration

The [operator's 16:27 reading](PAPER_PUBLICATION_RUNNING_HOST_20261217.json) was still in PUT preparation. The storage sample in that response was from 15:49:16, immediately before history and recovery. Available space at that point was 14,807,244,800 bytes (13.79 GiB), down 1,498,935,296 bytes since the [previous candidate's initial forecast](PAPER_SPLIT_RECOVERY_HOST_20261217.json). Other writes and removals could have contributed. Two samples do not establish an ongoing growth rate.

If all 6 GiB of planned candidate growth occurred with no other changes, the next stage would see 8,364,793,856 available bytes (7.79 GiB), 214.71 MiB below the next planning minimum. This is a reason to measure again. **Actual space at handoff is unknown.** No cleanup savings or new capacity are assumed.

### Forecast and response

Revision `e702795e887399b10729e00cd12b578172de4273` adds a separate plan to the [follow controller](../scripts/paper-follow.py). It samples the same canonical evidence volume before claiming a follow directory and again after verifying the candidate, before duration, before release and before a deferred provider handoff. Each check includes only the remaining follow work. It never charges the completed candidate again. The [forecast-only mode](../scripts/paper-storage.py) skips the inventory, opens no evidence files and prints a single dated estimate. The controller always takes its own new reading.

| Point in the follow controller | Additional work including 512 MiB overhead | Minimum available including 2 GiB reserve |
| --- | ---: | ---: |
| Before claim and before 335-second reporting | 6 GiB | 8 GiB |
| Before 21,480-second duration | 5.5 GiB | 7.5 GiB |
| Before paused release checks | 2.5 GiB | 4.5 GiB |
| Before a deferred provider check | 1 GiB | 3 GiB |

All four require 24,576 available inodes, including the existing reserve of 16,384. The [Python filesystem interface](https://docs.python.org/3.12/library/os.html#os.statvfs) reads the filesystem containing the specified path. Use ordinary-user availability as in the candidate forecast. Continue to treat these as planning estimates. They exclude other volumes, concurrent writes and Docker layer accounting. The forecast cannot reserve space, prove a migration will fit or authorize a provider request.

- **Reporting, 512 MiB.** The [stopped local 335-second run](PAPER_ENTRY_MARGINS_LOCAL_20261217.json) occupied 243.66 MiB in 29 files, including 124,760,064 bytes for the owner database and 125,071,360 for timing data. All 29 hashes matched on remeasurement. Allow another comparably sized set of transient files.
- **Duration, 3,072 MiB.** The [prior interrupted host run](PAPER_DURATION_FAILURE_HOST_20261215.json) reported a 247,730,176-byte owner database after 18,096 seconds. That sample excludes detached timing data and scratch work. Budget six 512 MiB allowances for owner, timing, collector, authority and venue together, publication and reader copies together, and temporary database work. The [session reader](../scripts/paper-session-report.py) caps its source at 512 MiB. That single-file cap does not bound a whole run.
- **Release, 1,536 MiB.** Allow 1 GiB for a copied owner and related data and 512 MiB for migration scratch. The [earlier host migration](PAPER_MIGRATION_HOST_20261203.json) began with a 112,422,912-byte main database. The [larger local migration](PAPER_PREPARATION_LOCAL_20261217.json) observed a 284,946,432-byte journal. [SQLite rollback journals](https://www.sqlite.org/tempfiles.html#rollback_journals) share the database directory. Actual copy and journal growth can differ.
- **Provider, 512 MiB.** Keep a separate allowance for diagnostic worktrees, logs and evidence, even when a calendar deferral ultimately proves unnecessary. The general overhead covers other controller files and Git metadata. Neither allowance changes budgets or grants network access.

At `5b518a0` a simulated shortage still allowed reservation and all three initial handoffs. A delayed provider handoff had no fresh check either. An inventory scan before every step would increase I/O. Increasing capacity alone would leave the stale observation problem. The revised check takes one filesystem sample per boundary. A shortage before reservation leaves no claim or service. After reservation an insufficient or unavailable sample stops advancement with `FOLLOW_STORAGE_REQUIRED`. Keep the existing results and review the last sample. A duplicate request returns the original claim. No stage restarts, active worker interruptions, pruning or timer additions follow from the check. The guard applies to this orchestration path. It does not monitor an already running diagnostic or protect arbitrary standalone launch commands.

### Verification

[Local results and denominators](PAPER_FOLLOW_STORAGE_LOCAL_20261217.json) preserve the overlapping checks. The first four shortage cases failed alongside two passing launch controls. A separate selection failed the deferred case and four missing stage forecasts, with five existing counter checks passing. Both selections passed after repair. Three CLI checks initially failed because the preview option was absent. The final 12-module installed selection passed 885 of 885 with warnings treated as errors and zero skips. Checks covered exact thresholds, one block or one inode short, missing counters, lost replies, preservation of earlier evidence and no replay. Two real local tmpfs checks agreed with the preview on a shortage and a fit. Neither was a server measurement.

The [operator read](PAPER_NEXT_SESSION.md) uses a [fetch](https://git-scm.com/docs/git-fetch) and a temporary [detached worktree](https://git-scm.com/docs/git-worktree) to read the original receipts without installing a new checkout. Fetch updates Git metadata including `FETCH_HEAD`. The exit handler requests ordinary removal of that temporary worktree only, without force. A local rehearsal used Git with a local origin, a separate unchanged checkout containing an unrelated draft, test receipts, a simulated service query and a local evidence root. RUNNING returned a separate preview. FAILED and an empty claimed pass stopped before preview. All cases preserved the original receipt, checkout and worktree list. This exercise did not supply target Docker evidence.

The implementing agent reviewed the diff separately for launch ordering, duplicate requests, failure persistence, accounting isolation and bounded I/O. Only the host follow and storage scripts changed in addition to tests and documentation. The stronger candidate reader, application, six reporting overlay files, financial settings and recovery inputs are unchanged from `b05c57f`. Target capacity, actual peak growth, off-host restore, host log rotation and safe artifact retirement still need evidence.
