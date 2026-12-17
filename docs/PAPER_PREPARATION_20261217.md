# Stopped preparation on the pinned PAPER image

December 17, 2026, New York. [Host failure](PAPER_PREPARATION_HOST_20261217.json) · [Offline measurements](PAPER_PREPARATION_LOCAL_20261217.json) · [Operator page](PAPER_NEXT_SESSION.md)

## Decision

Keep runtime `0126433`, the pinned image, 2 CPUs, 2 GiB and every workload and acceptance limit. End the market fixture process before migrating the stopped databases. Keep the three migrations together in one lightweight interpreter. The qualification controller now measures both sides of this boundary before starting the trading owner.

The operator's third attempt `7g8es9kl` stopped after setup. The earlier repair released setup memory **before trading**. Here the peak already exceeded the threshold **during setup**. Preflight peaked at 26,247,168 bytes. After the preparer exited, peak was 1,810,714,624 and current usage was 847,638,528. Required reduction is 92,727,706 bytes (88.43 MiB). The 798,253,056 file bytes and 19,013,632 anonymous bytes are post-exit observations. They cannot establish the peak composition. The controller stopped correctly, before any trading observations. No evidence authorizes capacity purchases, pruning or a repeat of the failed harness.

## Discriminating checks

Hypothesis: the fixture interpreter holds enough resident memory during the stopped telemetry copy and rollback journal to explain the miss. Reject this repair if a lightweight migration on matching inputs cannot remove at least the observed shortfall in sampled process memory or if the retained row count, archive hash, generation or verified restore state diverge. Only the host can establish the required cgroup margin.

Each comparison used a fresh synthetic owner on the prior revision `c85764e`, the installed application and two-CPU affinity. Each stopped copy was made after the original native write and before the first migration. The second arm verified hashes of the owner databases and lock, then ran the same migrations on the copy without importing the market fixtures. Both arms retained the collector where present, the same sequence and clocks, the authority check, the timing archive and a fresh SQLite connection for post-migration verification. Both stopped on the first error or timeout. Neither changed a retained account. Timings include different preparation duties, so this is not a speed comparison.

| One sample per arm | Original process | Fresh migration process |
| --- | ---: | ---: |
| 256 MiB padding alone, process high water | 521.82 MiB | 284.53 MiB |
| Full history, process high water | 670.15 MiB | 389.18 MiB |
| Full history, sampled RSS during telemetry migration | 669.20 MiB | 386.25 MiB |
| Full history, maximum simultaneous RSS plus allocated DB and journal blocks | 1,754.74 MiB | 1,471.80 MiB |

- First isolate the padding with `seed_capacity(journal, 256)`. Two 100-second limits. Then include 2,500 input pairs, 10,000 added snapshots, the collector and all 68,584 distinct padding rows. Use the original `prepare_market` with the three migrations deferred until after copying. Two 950-second limits. In both experiments call `telemetry_store`, `packet_history` and `incremental_restore` in order. Each original/copy pair finished with the same timing digest and authority generation, verified on reopen. Independent migration UUIDs give different terminal file hashes.
- The local Python SQLite default for [secure deletion](https://www.sqlite.org/pragma.html#pragma_secure_delete) is off. For the full comparison only, set it **on** on migration connections in both arms to exercise overwrites and a large rollback journal. The main journal reached 284,946,432 allocated bytes alongside the source, collector and new timing store. The host setting was unknown. Production and the revised harness change no SQLite setting. The new receipt records the library version and its default.
- The [SQLite rollback journal](https://www.sqlite.org/atomiccommit.html) can coexist with the new database until commit. Do not remove the journal, switch to WAL or bypass verification to avoid the cost. The [attached-file atomicity conditions](https://www.sqlite.org/lang_attach.html) matter for the authority and owner.
- The simultaneous-size calculation is a local stress comparison on tmpfs. It excludes the parent, kernel and other charges, and file allocation on a disk-backed host is different from page residency. The old process and new process high-water readings also cover different lifetimes. The same-phase RSS reduction was 282.95 MiB. The mechanism is reproduced locally. The precise server subphase remains unobserved.

## Implementation and review

Profile `six-lifecycle-integrated-history-v5` retains one [cgroup lifetime peak](https://docs.kernel.org/6.8/admin-guide/cgroup-v2.html#memory) across all descendants. The parent waits for each child and passes only the remaining portion of one 1,200-second monotonic budget. [Python 3.12](https://docs.python.org/3.12/library/subprocess.html#subprocess.run) kills and waits for a timed-out child. Startup and cleanup may take additional time. No trading clock is reset. The host and checker verify positive distinct preparation, migration, owner and reader PIDs, cumulative samples, the original margins and the exact archive and publication padding denominators. Missing evidence fails. The historical receipts stay with their original checkers.

The stopped collector alone gets [optional page advice](https://man7.org/linux/man-pages/man2/posix_fadvise.2.html) between seeding and migration. The owner is about to be read, so it gets no advice there. Advice does not guarantee eviction. The comparison above took no credit for it. The ordinary post-setup advice remains. There is no global cache flush, counter reset or new long-lived service.

The single controller uses a fresh private directory, waits for each child and consumes the SEEDED and PREPARED markers before work. An interrupted or failed migration cannot progress through this controller. The markers are progress records, not a replacement for owner locks or a distributed recovery protocol. The operator summary distinguishes an exited worker's last inner record from an active worker.

The isolated import regression failed before the change and passed after it. The installed controller selection passed 236 checks. A disjoint set of 319 checks passed across migration interruption, authority rollback, unknown-order handling, storage, artifact loading, lifecycle clocks, publication and activity. The final compact view passed four targeted checks, overlapping earlier coverage. The implementing agent reviewed the diff separately for process overlap, immutable input binding, deadline and failure propagation, accounting, private data and recovery. No independent audit, Docker measurement or target qualification is claimed.
