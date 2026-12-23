# December 22 • bounded candidate launch and reporting checks

## December 23 • operator journal and storage handoff

At 19:24:20 UTC, helper 1ba1b2f reported COPY_VERIFIED, COMPLETE,
mount_unit_in_etc true, 26,782,916,608 source bytes, 42,433,564,672
available bytes and SCENARIO_FITS. At 20:07:07 UTC a duplicate stopped
at EXISTING_COPY. Both reported switched, live_enabled and daily_paper_resumed
false. The operator found the service inactive. Rounded du results were
25 GiB on root and 17 GiB on the volume. [rsync sparse mode](https://manpages.ubuntu.com/manpages/noble/man1/rsync.1.html)
can omit physical allocation for zero runs. The checksum dry run governs
content equality. Allocation counts alone cannot determine the cause.

Use a [systemd bind mount](https://manpages.ubuntu.com/manpages/noble/man5/systemd.mount.5.html)
bound to and ordered after the existing volume unit. An [immutable](https://manpages.ubuntu.com/manpages/noble/man1/chattr.1.html)
empty directory blocks fallback writes if the mount disappears. The
original remains a rollback copy, with no root capacity recovery. New
writes on the volume require separate [backup coverage](https://docs.digitalocean.com/products/volumes/details/limits/).
The operator procedure defines rollback and snapshot boundaries.

The implementing engineer reviewed path and device identity, lock order,
uncertain start handling and duplicate prevention. All 35 focused cases
passed with warnings as errors, including 12 switch cases. Ruff and
systemd-analyze verify passed with a fixture volume unit. Device, privileged
mount, service and transfer operations were simulated. No host switch,
reboot persistence, snapshot, or completed follow is established.

## December 23 • separate volume selected

The operator supplied lsblk, df, findmnt, du and systemctl results. The
80 GiB disk remains at 91% root usage with 7.7 GiB available. The 60 GiB
ext4 volume at `/mnt/trade_bot_storage` showed 57 GiB available. The
canonical soak tree occupied 25 GiB. Only the daily timer was waiting.
The controller was inactive. These are rounded, point-in-time observations.

[DigitalOcean automount](https://docs.digitalocean.com/products/volumes/how-to/create/)
can use systemd and udev, so empty fstab output does not justify a new
entry. Check the [persistent device name](https://docs.digitalocean.com/products/volumes/details/naming-conventions/)
against the mounted filesystem. A unit file alone cannot prove boot recovery.
[Droplet backups exclude volumes](https://docs.digitalocean.com/products/volumes/details/limits/).

The candidate, follow and release readers enforce the same canonical
parent and reject symlinks. Copying once costs roughly 25 GiB plus a
verification pass and avoids changing these checks or the application.
[Staging](../scripts/paper-volume-stage.py) keeps the old tree authoritative
and holds the existing provider and soak locks. [Ubuntu rsync](https://manpages.ubuntu.com/manpages/noble/man1/rsync.1.html)
preserves hard links, numeric ownership, ACLs and extended attributes.
The separate checksum comparison detects same-size changes and reports
extra entries using dry-run only. Any discrepancy stops the handoff.
No space on root is reclaimed. Keep the full forecast on the actual
destination and monitor both filesystems.

The first local test fixture put the simulated source on temporary
storage instead of the simulated root. After correcting the fixture,
all 11 focused cases passed with warnings as errors. Ruff passed.
The implementing engineer reviewed the data paths, locks, duplicate
refusal, interruption and failure outputs. Tests substitute the mount,
system services and rsync. No host transfer, snapshot or boot is inferred.

## 23:38 New York • capacity decision

The [operator recheck](PAPER_SCHEMA_PASSED_HOST_20261222.json) completed
the single measurement requested below. Evidence shares the root filesystem.
Available space fell another 2,617,344 bytes to 8,155,774,976. Planned
growth would leave 1,713,324,032 bytes, 434,159,616 below reserve. Inodes
passed. The check skipped cache operations and stopped before launch.
No more polling, pruning, reserve changes or repeats of passed stages.

Prefer increasing the existing 80 GiB disk to 120 GiB while keeping the
[2 vCPU and 4 GiB host](PAPER_RESOURCES_20261129.md). The worker retained
35.99% memory headroom in the worst bounded trial. The storage check
failed before worker execution. Another 40 GiB of raw capacity provides
room for subsequent evidence while keeping paths, image and receipt
checks intact. It cannot establish long-term retention capacity. Track
free space at the existing stage boundaries and plan off-host storage
with verified restores before any future evidence retirement.

Confirm the actual quote, availability, backup costs and downtime with
the operator. [DigitalOcean's resize procedure](https://docs.digitalocean.com/products/droplets/how-to/resize/)
requires downtime and disk growth is permanent. Keeping storage fixed
would leave this blocker intact. A [40 GiB Standard volume](https://docs.digitalocean.com/products/volumes/details/pricing/)
would add $4/month at $0.10 per GiB plus [separate backup costs](https://docs.digitalocean.com/products/volumes/details/limits/).
It requires a deliberate change to the location of new writes and a
restore check. Attachment alone adds no space at the current path.

The deciding check after expansion is usable space on the evidence
filesystem with unchanged receipts and hold. Use [the operator procedure](PAPER_NEXT_SESSION.md).
The implementing engineer reviewed the arithmetic, preservation of
prior receipts and unchanged admission rules. No purchase, resize,
deployment or successful reporting run is established.

## After 5e86470 • preserve the partial result

The [saved result](PAPER_SCHEMA_PASSED_HOST_20261222.json) supersedes the
cleanup decision below. Of 55 selected records, seven still matched
after the request. Available space increased from 5,641,117,696 to
8,158,392,320 bytes. The 431,542,272-byte deficit stopped reporting.
The helper saved a group digest and the survivor count. The digest
cannot establish which individual records remained or why. BuildKit's
[prune loop](https://github.com/moby/buildkit/blob/v0.33.1/cache/manager.go)
can stop when no records were released. Eligibility, reference counts
and age at prune time matter. The result does not identify a single cause.

The helper only waited for delayed block recovery on a zero-survivor
result. The [snapshot implementation](https://github.com/containerd/containerd/blob/v2.3.6/plugins/snapshots/overlay/overlay.go)
can defer removal. Check once for a changed measurement before a paid
capacity decision. Other writes can also change the result. Keep the
original failure and its claim. No retry, broader selector or estimate
credit. A fit can support an independent offline start even with cache
records present. No successful cleanup is inferred.

The [new action](../scripts/paper-schema-candidate.py) matches both saved
receipts and rejects any earlier launch or follow directory. It calls
the [existing forecast](../scripts/paper-storage.py) using ordinary-user
[available blocks and inodes](https://man7.org/linux/man-pages/man3/statvfs.3.html)
before expensive proof reads. A shortfall leaves no new reservation.
On a fit, reuse the pinned receipt checks and remeasure. The existing
follow controller owns exclusive creation, subsequent forecasts and
the offline boundary. If capacity remains insufficient, compare host
expansion with separately backed up storage as discussed below.
Attaching an empty disk alone cannot increase available blocks at the
existing evidence path. Never mount over existing evidence.

The first local regression lacked the new action. All 12 focused tests
then passed, including lost replies, altered receipts, one byte short
after verification and inadequate inodes. All 338 installed tests in the
schema candidate, storage and follow host modules passed with warnings
treated as errors. Ruff passed. A local rehearsal used the actual prior
reservation and storage writers with simulated Docker responses and
the supplied counters. The original shortage blocked before stage reads.
At a simulated exact fit the existing controller reverified all three
stages and requested one delayed offline service from a stand-in.
A duplicate stopped. No cache operations or prior receipt writes occurred
during advancement. The implementing engineer reviewed the diff for
scope, stage binding, race handling and preservation. No later host
measurement or offline launch is confirmed.

## 15:45 New York • bounded pass and reporting decision

[449cbf7 reverified the three receipts](PAPER_SCHEMA_PASSED_HOST_20261222.json)
on the original image. The candidate finished at 15:31:43 in 4,917.83
seconds. Its 72 slots produced 12 simulated fills, six round trips and
verified flat accounting. CALL and PUT recovered in 6.061 and 6.551
seconds to first current report. Minimum completed entry budget was
3.85 times transport. Each of four entry trials had 11 report reads.
Worst observed memory margin was 35.99% against 2 GiB in the repeat
series. These fixture results cannot validate the provider clock.

Reporting measured 5,641,273,344 available bytes. The deficit is
2,948,661,248 bytes. Inodes passed. The 55 records matching the prior
private cache policy have no blocked ancestors in the selection.
Their estimate exceeds the gap by 419,754,452 bytes. The earlier
five-record result shows that this margin can disappear. An expanded
disk or separately backed up volume remains an alternative if measured
capacity fails. This request uses the operator's storage authorization
for this exact set only. No purchase, image removal or evidence retirement.

Reuse [the existing helper](../scripts/paper-schema-candidate.py) under
the same locks. Match the original launch, clean runtime, pinned image,
three verified receipt hashes and retained directories. Skip cleanup
on a fit. Stop if the estimate cannot cover the shortage or inodes fail.
Require the full graph, count, totals and digest, then reproduce the
digest in a filtered listing. [Buildx 0.37.1](https://github.com/docker/buildx/blob/v0.37.1/commands/prune.go)
combines the anchored ID expression with regular type and translates
until into a keep duration. [BuildKit 0.33.1](https://github.com/moby/buildkit/blob/v0.33.1/cache/manager.go)
excludes referenced and shared records in the default prune path.
Use one request with 168 hours of retention and no broad fallback.
The preview and prune are separate calls. Concurrent changes can
reduce recovery. Require a durable separate claim, zero survivors and
a measured fit. A lost response or shortfall stops the handoff.

The [follow controller](../scripts/paper-follow.py) rechecks storage
and handles a maintenance delay. Its offline scope ends after verified
reporting and duration. Preserve the earlier provider rejection, the
active review hold and both prior cache claims. No server launch or
additional recovery of space is inferred from this change.

### Verification

The initial regression exposed the absent handoff. Of 24 focused cases,
23 passed initially. The partial-removal test inserted a record from
the earlier selection, so it did not simulate a survivor. The corrected
test retains an actual selected ID with a changed type. All 504 installed
tests across candidate, schema handoff, storage and both follow modules
passed with warnings treated as errors. Ruff passed on the edited files.

A separate rehearsal used synthetic receipts, local filesystem doubles
and simulated Docker and systemd responses. The first run stopped when
simulated available blocks exceeded total free blocks. With consistent
counters and 3 GiB simulated recovery, the existing controller requested
one delayed offline service. All earlier receipts remained unchanged
and a duplicate was refused. The implementing engineer reviewed the
diff for scope, receipt binding, cache selection, lock release, storage
accounting and no replay. Actual recovery and qualification remain open.

## Host observation

The [operator result](PAPER_MAPPING_HOST_20261222.json) from 2ba6ebf
matched the five-record fingerprint. No records remained in that selection.
Available space rose from 8,366,297,088 to 8,718,925,824 bytes. The net
increase was 352,628,736 bytes. The earlier estimate of 444,883,310 bytes
covered displayed layer sizes. Other writes and delayed cleanup can also
affect the net change. Do not extrapolate a recovery percentage.

Both byte and inode forecasts passed for the bounded run. The launch
left 128,991,232 bytes above the planning minimum. STARTED acknowledges
the detached service for uqox5ypm on runtime 8c2890c. Preserve the
[earlier stop](PAPER_MAPPING_20261222.md) and both reservations.
The [operator procedure](PAPER_NEXT_SESSION.md) requires the existing
reader to reverify all three stopped results and the pinned image.

### 14:21 New York • provisional capacity

The [operator sample](PAPER_MAPPING_HOST_20261222.json) is 680.53 seconds
into the detached run. History committed all 2,500 inputs and 10,000
snapshots. The financial lifecycle was running with two observations,
zero restarts and no reported OOM. Setup peaked at 1,325,518,848 of
2,147,483,648 bytes. No recovery case had completed. These observations
cannot establish entry, recovery or sustained memory margin.

The 8,695,681,024-byte reading inside the status was from 14:09:46.
At 14:21:05 the separate [reporting forecast](PAPER_STORAGE_20261217.md)
measured 7,829,344,256 bytes. Planned growth of 6 GiB left 1,386,893,312,
a 760,590,336-byte deficit against the 2 GiB reserve. There were 8,234,742
available inodes against 24,576 required. Preserve both limits. This
forecast concerns a later stage. No interruption or new service.

The four partitions in the [lsblk](https://manpages.ubuntu.com/manpages/noble/man8/lsblk.8.html)
output total 85,897,232,384 bytes. Assuming all belong to the 80 GiB disk,
only 2,113,536 bytes remain outside them. The listing omitted parent and
mount information. It establishes no useful expansion within that disk.
A [Droplet disk increase](https://docs.digitalocean.com/products/droplets/how-to/resize/)
cannot be undone. A [20 GiB Standard volume](https://docs.digitalocean.com/products/volumes/details/pricing/)
would cost $2 per month before backups at the published rate. Long-term
retention needs are still unknown. [Droplet backups exclude
volumes](https://docs.digitalocean.com/products/volumes/details/limits/).
Placement, independent backup and restore, cost and access to old evidence
would need review. No purchase, migration, reserve change or cleanup.

### Read once after the bounded run

The earlier aggregate counted 55 private records estimated at 3,368,415,700
bytes. The [Buildx 0.37.1 formatter](https://github.com/docker/buildx/blob/v0.37.1/commands/diskusage.go)
reports a record's parents and individual reclaimability. [BuildKit 0.33.1](https://github.com/moby/buildkit/blob/v0.33.1/cache/manager.go)
can discount references during listing that still exist at prune time.
A [minimum free space prune](https://docs.docker.com/reference/cli/docker/buildx/prune/)
can remove records. BuildKit calculates the target once and deducts
released record sizes. The earlier five-record result shows why the
displayed sizes cannot predict the measured change in free space.

The [preview](../scripts/paper-schema-candidate.py) calls the unchanged
status reader once. Only a reverified pass matching the original start,
image, source, harness and layout leads to a fresh reporting sample.
For a byte shortage alone, read one unfiltered local builder listing.
[Python's TopologicalSorter](https://docs.python.org/3.12/library/graphlib.html)
orders a parent before its children. Walk that order backwards to retain
every ancestor of each out-of-policy row. Unknown parents and cycles
invalidate the estimate. Preserve the original private, regular,
immutable, reclaimable and age tests. Return totals and a fingerprint of
the remaining records for comparison. Omit IDs, descriptions and selectors.
Other references, concurrent use and shared blocks can reduce actual
recovery. No estimated bytes enter the forecast. Measure again at launch.

### Preview verification

On a synthetic shared merge, the existing aggregate included 1,004,000,000
bytes across five private records. The new preview excluded three blocked
ancestors, leaving 2,000,000 estimated bytes. A direct comparison against
repeated leaf removal agreed on 1,024 combinations of four-node graphs
and eligibility. The first regression failed because the new view was
missing. All 330 installed tests passed with warnings treated as errors
across schema handoff, schema provider, storage and candidate verification.
Ruff passed on both changed Python files.

A local rehearsal with synthetic stopped results checked the three
receipts, kept the shortage despite a larger cache estimate and withheld
the forecast after a changed repeat result. Its first setup replaced
the shared Docker stand-in with a rejecting stub. Correcting the test
setup required no helper change. The shell command against a local Git
remote refused an unprivileged checkout and removed only its temporary
worktree. The operator draft and checkout were unchanged. The implementing
engineer reviewed the diff for stage ordering, graph direction, private
data, capacity accounting and preservation of the existing one-shot claims.
The subsequent host preview is recorded above.

## First reporting run on a new candidate

The [December 18 decision](PAPER_READER_FOLLOW_20261218.md) requires
a separate dashboard reader, matched observations and reader shutdown
before committing to 21,480 seconds of duration. The
[activity worker](../tests/soak_worker.py) uses a separate process for
each reporting or duration run. The host's additional verification
depended on a prior duration failure. A first run on uqox5ypm would
have bypassed that verification.

For the smallest discriminating test, simulate successful stopped
workloads and damage only the reader evidence at one stage. Reporting
damage must block duration. Duration damage must block completion.
On 2ba6ebf the controller returned OFFLINE_CHECKS_PASSED in all eight
negative cases. The cases covered missing measurements, identical
process IDs, absent shutdown and mismatched read totals at either
stage. This reproduces an independent verification gap in the host
controller. It does not establish a failed reader on the server.

The [controller](../scripts/paper-follow.py) now applies the same
existing verifier after each stopped activity workload, including a
first attempt. The [worker cleanup](../app/mixed/dashboard_worker.py)
uses [Python 3.12 process waits](https://docs.python.org/3.12/library/subprocess.html#subprocess.Popen.wait)
to establish termination. A timeout alone gives no such assurance.
Check the recorded process identities, shutdown flag, both read counts,
failure indicators and original [monotonic time](https://docs.python.org/3.12/library/time.html#time.monotonic)
bounds of 10 seconds for startup and 15 seconds per pair. Offline status
must revalidate both reader records against the stopped evidence.
Keep the existing two-second observer budgets and all predecessor
checks. Extra hardware cannot fix a skipped verification. No new worker,
scheduler, retry mechanism or in-session I/O is required.

## Verification and limits

All eight cases now stop at the damaged stage. The initial wider test
invocation omitted the tests namespace and stopped during collection.
Using the project's installed fixture bootstrap, 500 of 500 tests passed
with warnings as errors across the two follow modules, activity reader,
soak harness, soak host and release gate. These include the eight cases,
a local child process, altered proof reads, lost replies, timer deferral
and scope controls. The 51 remaining Ruff findings in the three files
were present in the previous revision. There were 53 before this change.
No new findings. The implementing engineer reviewed the diff for stage
order, failure handling, identity, bounded file reads, resource use and
preservation of earlier evidence.

Local harness preparation against the verified 8c2890c tree matched
all six mounted files. The effective input digest equals the runtime
input digest, `44228eaff99d0306a1519b446f51b223f83d8565f0e4aa279a96b5a3494c1a35`.
The operator read was rehearsed on disposable receipts. A simulated
running service allowed the forecast, failure stopped it and an empty
claimed pass became INCOMPLETE. The test used a device listing stand-in
and had no Docker daemon. No trading code, deployment, account, image,
provider request, daily schedule or active candidate was changed.
