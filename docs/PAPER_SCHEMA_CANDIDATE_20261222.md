# December 22 • bounded candidate launch and reporting checks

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
There is no host result for this candidate beyond startup yet.

Reporting has a [separate 8 GiB forecast](PAPER_STORAGE_20261217.md).
A previous candidate's initial observation and the later reporting
forecast differed by about 3 GiB, including other filesystem activity.
Measure the evidence filesystem again. On a shortage, check only
[block device sizes and types](https://manpages.ubuntu.com/manpages/noble/man8/lsblk.8.html)
and aggregate [build cache estimates](https://docs.docker.com/reference/cli/docker/buildx/du/).
Neither grants removal authority. Compare existing capacity with added
storage before expanding cleanup. A [Droplet disk increase](https://docs.digitalocean.com/products/droplets/how-to/resize/)
is permanent. A [separate volume](https://docs.digitalocean.com/products/volumes/details/limits/)
needs its own backups and a reviewed placement plan to keep historical
paths valid. No spending, resize, data move or reserve change here.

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
