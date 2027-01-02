# PAPER recovery controller and memory check

December 16, 2026, New York. Acceptance remains open. Only the
[operator page](PAPER_NEXT_SESSION.md) specifies the next server action.

## Failure and decision

The operator confirmed the earlier missing `soak_memory` import from the
retained Docker log. The [next attempt](PAPER_RECOVERY_MEMORY_HOST_20261216.json)
used harness `898963b` and the same runtime `0126433` and image. The accelerated
financial check returned `INTEGRATED_HISTORY_PASSED` and `VERIFIED_FLAT`.
The parent saved a memory sample, then exited 1 before either recovery case.
Neither failure qualifies the image.

1. The traceback identifies `/workload/paper-soak-host.py`. An isolated run
   with just the previous worker mounts reproduced the exact missing basename.
   The prior isolated regression left the checker next to the entire source
   tree. The files in the retained host directory did not automatically appear
   beside the mounted checker. [Docker bind mounts](https://docs.docker.com/engine/storage/bind-mounts/)
   expose the selected source at the specified target. The checker now binds
   the shared evaluator and both of its direct file dependencies read-only,
   verifies their hashes and calls the actual evaluator before setup.
   This keeps a single host and container predicate without adding fixture
   imports or a duplicate memory policy.
2. The observed peak was 1,906,663,424 of 2,147,483,648 bytes, leaving
   229.66 MiB (11.21%). The limit for a pass is 1,717,986,918 bytes.
   Even with zero max/OOM events the peak missed by 179.94 MiB.
   [Linux cgroup v2 memory accounting](https://docs.kernel.org/6.8/admin-guide/cgroup-v2.html#memory)
   tracks the group and descendants. The 833,929,216 bytes of file charges
   at sampling time do not establish what was resident at peak.
   The later 2,948 MiB available on the host would leave 388 MiB if 2.5 GiB were
   allocated, below the current 512 MiB reserve. A larger host remains an
   option if the revised simultaneous workload still needs it. Retain two
   CPUs, 2 GiB, no extra swap allowance and the full workload for this test.

## Discriminating changes

An installed probe isolated 256 MiB of diagnostic padding (68,584 records)
and three stopped migrations on an otherwise empty fixture. The first sampling
thread failed because the task children file was unavailable. Only process
high water (524.30 MiB) was usable. A second bounded probe sampled the process
directory. Owner RSS went from 251.59 MiB to 520.55 MiB during seeding and
remained 522.83 MiB during reads. Publishing and both reads succeeded. This
supports releasing the setup process before trading. It does not attribute
the server peak to a specific cache.

The existing stopped migration boundary permits a fresh interpreter before
the first trade. The checker mounts two fixed test fixtures read-only. It
runs setup and the six round trips in sequential isolated children. Setup
persists the clock, native seed counts and padding count with a phase marker.
The trading child consumes that marker once, reopens the same files and keeps
one trading owner through all slots. It closes the paired reader after all
90 observations, before the separate cold tests. No active owner or
market deadline is restarted. [Python 3.12 subprocess.run](https://docs.python.org/3.12/library/subprocess.html#subprocess.run)
waits for the child and on timeout kills and waits for that child. Each launch
gets only the remaining time from a single 1,200-second monotonic budget.
A failed or expired phase stops the worker.

After setup, financial verification and CALL, the parent gives the kernel
[per-file advice](https://man7.org/linux/man-pages/man2/posix_fadvise.2.html)
on a fixed list of closed synthetic databases. `POSIX_FADV_DONTNEED` requests
release of cached pages. Dirty or partial pages can remain. The recorded
bytes describe the files advised, never measured savings. There is no global
cache drop, database deletion, cgroup reset or active-path cache change.
The original container peak remains authoritative through setup, trading and
both recovery cases. Missing evidence, insufficient headroom and decreasing
phase peaks fail qualification. Short status output is a view of the same
checked verdict. Full evidence remains on disk.

## Local validation

[Local evidence](PAPER_RECOVERY_MEMORY_LOCAL_20261216.json) records one
full-size financial diagnostic. Two isolated Python 3.12.16 processes used
the installed package, two-CPU affinity, loopback only and tmpfs. The runner
stopped on error or expiry of the shared 1,200-second budget. It finished in
479.47 seconds including startup. Setup used 673.51 MiB peak process RSS and
the subsequent owner used 319.89 MiB. These separate process measurements
exclude other processes and file cache. The local environment lacks Docker
and target cgroup counters, and the image pins Python 3.12.15.

- The run retained 2,500 pairs, 10,000 planned snapshots, 68,584 padding
  rows, 72 decision slots, 66 synthetic model calls, six round trips and
  12 fills. All 90 observation pairs verified. The minimum native entry
  budget ratio was 6.947 and the three private publication trials passed.
  A fresh interpreter reverified both stopped hashes and the restore fence.
- A separate layout check used the original Git tree for `0126433` plus the
  declared read-only files. All five financial fixture digests matched,
  and installed validation matched 349 app files and 60 runtime pins.
  The detached checker rejected the supplied peak. A controlled boundary
  sample passed at 1,717,986,918 bytes and failed one byte above it.
  The real local result without cgroup data failed the outer gate as required.
- The first local pytest invocation disabled plugin discovery without
  registering AnyIO. Eight imports raised unknown-marker warnings as errors,
  with 120 checks passing. Loading the pinned AnyIO plugin explicitly under
  the same warnings policy gave 230 passes. The expanded selection passed
  443/443 in 140.95 seconds across recovery, candidate, artifact imports,
  lifecycle deadlines, market activity, runtime artifact and soak host.
  These selections overlap. Mock recovery cases exercise controller flow only.

## Review and next discriminator

The implementing agent reviewed the diff separately for mount identity,
shared timeout, process ordering, clock continuity, unchanged accounting
and failure propagation. No application, credential, strategy, budget, timer
or deployment changes. The advisory call can have no effect and a cold
reopen can cost more I/O. The next bounded run on the original image must
measure the complete peak, original entry deadlines, paired reads, both
forced-restart scenarios and subsequent entry stages. Stop on any failure.
Retain both earlier failed receipts. A bounded pass still leaves reporting,
uninterrupted duration and the remaining release checks open.
