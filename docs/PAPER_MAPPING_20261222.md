# December 22 option input rejection

[Operator evidence](PAPER_MAPPING_HOST_20261222.json) · [Procedure](PAPER_NEXT_SESSION.md) · [Offline diagnostic](../scripts/paper-mapping-replay.py)

The 10:05 a.m. New York check on runtime `8c2890c`, image `592e1c417cbb`
and helper `42c80b3` consumed the reservation. Window and catalog passed.
Two of three SPY/QQQ samples were usable. The operator checked the digest of
the last stage before extracting sample 3, `get_option_quotes`, `ValueError`.
No proof or model stage ran. Model authentication remains unverified.
There were zero orders, model calls and model metadata requests.

## Decision

[The worker](../app/options/read_worker.py) timestamps each successful read
after the gateway checks its response. [Readiness](../app/mixed/feed_readiness.py)
checks each receipt against the capture before calling [the option mapper](../app/options/read_mapping.py).
The mapper requires exact subjects, original source clocks and a valid book.
[Robinhood](https://robinhood.com/us/en/support/articles/trading-with-your-agent/)
describes real-time contract quotes. That description gives no authority
to adjust timestamps, invent a missing contract or replace a crossed book.
The exception class alone cannot identify the failed condition. Neither
a capacity increase nor a changed schema allowlist can establish it.

Use one bounded offline replay. Stop on any inconsistent receipt, plan,
configuration, digest, image, target date, sample result or clock binding.
The host checks the three stage hashes and ties both reports to their
retained directories. The worker stopped before the proof stage could
hash the individual raw files. Hashes measured before and after replay
test stability during inspection only. A reproducible result requires
the two earlier observations and the third rejection at the saved clocks.
The ordinary [release proof](../scripts/paper-provider-proof.py) still
requires three successes. No provider retry, installer or daily service runs.

[Docker's none network](https://docs.docker.com/engine/network/drivers/none/)
leaves only loopback. [Read-only bind mounts](https://docs.docker.com/engine/storage/bind-mounts/)
expose the diagnostic, captures and two configuration files. The
[never pull policy](https://docs.docker.com/reference/cli/docker/container/run/#pull)
fails if the local image is absent. The replay uses the existing isolation
limits with a 45-second internal alarm and a 60-second Docker client limit.
No owner or credential mount. A positive lead is reported as a range against
receipt, plus its relationship to collection and check. The rejection stands.

The initial forecast was short by 190,906,368 bytes. Inodes passed. Keep the full
8 GiB requirement, including the 2 GiB reserve. [Buildx disk usage](https://docs.docker.com/reference/cli/docker/buildx/du/)
reports size, sharing, mutability and reclaimability. The optional record
lookup uses the same device and age checks as the earlier preview. No
estimated bytes count toward the forecast. Any deletion requires a fresh
check, separate explicit approval and a new free-space measurement.

## Local verification

The implementing engineer reproduced the lost tool and class on all three
read types. The old summary failed the new projection test. Three early
damaged-report tests raised a missing-field error before digest comparison.
The corrected helper checks the exact bytes before decoding stage reports.

On Python 3.12.16 all 68 dependency pins matched. The installed application
and helper scripts passed 212 focused tests with warnings treated as errors. The selection covers
mapping replay, both administrative helpers, provider proof, feed readiness
and storage. Eleven synthetic option failures covered prices, identities,
coverage and clocks. In each case the normal proof remained closed. Host
operations used test doubles. A disposable Git rehearsal checked worktree
isolation and failed closed outside root. No server result follows from these
tests. The implementing engineer reviewed the diff, data exposure, resource
limits, failure paths and separation from trading and release qualification.

## Decision after the host replay

The operator ran c53eaa8 against the retained 8c2890c image. Both prior
samples matched. The first failing option source was more than 100 ms and
at most 1 s ahead of its own receipt and still ahead of the check. This is
a timing rejection. The mapper compared the intended clocks. The
[October capture](SWING_SCOPE_ROBINHOOD.md) also had two future timestamps
with synchronization reported. Neither result establishes the originating
clock or permits waiting out, shifting or accepting an invalid quote.

Use one offline comparison to distinguish isolated rows from a batch
offset and inspect local timing. Count affected options, compare equity
venue times to their own receipts and compare each read's wall interval
to its [monotonic duration](https://docs.python.org/3.12/library/time.html#time.monotonic).
A discrepancy can indicate a local clock step or scheduling delay. A
steady offset could go undetected. Inspect current host synchronization
separately. Stop on evidence mismatch or an unverified clock. Leave the
runtime and three-sample proof unchanged. Test whether one affected
contract blocks entry while healthy peers and the next normal poll survive.

The new deficit was 222,642,176 bytes and the preview returned UNAVAILABLE.
The [documented JSON example](https://docs.docker.com/reference/cli/docker/buildx/du/#format-the-output---format)
uses exact bytes and dates. The [Buildx formatter](https://github.com/docker/buildx/blob/master/commands/diskusage.go)
can emit rounded sizes and relative ages. Reproduce the parser failure
with this shape. Check just the selected record on the same device, report
the format and current Buildx version, and stop on ambiguous output.
Consider other capacity only after a measured forecast. No deletion here.

## Clock comparison and verification

Read the three original input captures in the existing isolated replay.
Report option counts and the largest signed source-minus-receipt offsets
in milliseconds. Equity uses the latest venue side. Report the largest
absolute difference between wall and monotonic durations over the three
reads when available. The count at whole seconds helps identify coarse
timestamps. All counts use the original precision. Display rounding
does not change any decision.

[Ubuntu 24.04 timedatectl](https://manpages.ubuntu.com/manpages/noble/man1/timedatectl.1.html)
exposes current synchronization and timesyncd observations.
[Chrony tracking](https://chrony-project.org/doc/4.5/chronyc.html)
reports remaining clock correction when that daemon is active. Use the
local socket only. Never report the address or infer the historical
offset from the present. Each local query has a five-second timeout.

The selected preview requires one exact matching ID and regular type,
plus the existing device, sharing, mutability and reclaimability checks.
Use an anchored expression because [Buildx](https://github.com/docker/buildx/blob/master/commands/prune.go)
can treat IDs as patterns. A missing or ineligible row returns no estimate.
[HumanDuration](https://github.com/docker/go-units/blob/main/duration.go)
rounds hours before calculating days. Exclude a displayed seven days.
The preview accepts known older relative formats and retains the exact
seven-day check for dated rows. Decimal display units are estimates only.

The old parser returned UNAVAILABLE on synthetic 437.6MB and two weeks
ago. The corrected preview passed 20 focused cases. The first timing
test pass had seven successes and one incorrect test expectation. The
reader sorts request IDs independently of catalog order. The corrected
assertion checks the rejected ID against the original request. On the
installed application, 170 tests passed with warnings treated as errors
across mapping replay, readiness, schema administration, combined feed
and storage. A simulated 540 ms lead blocked the entry cycle, kept the
other three quotes and raw observations, blocked a one-second repoll
and allowed a fresh four-quote cycle after restart at the next poll.
The implementing engineer reviewed the diff for authority, data exposure,
timing, recovery and capacity. These tests use host doubles and do not
establish server clock health, recovered space or release eligibility.

## Host comparison and disposition

The [e722c41 result](PAPER_MAPPING_HOST_20261222.json) reproduced the two
earlier successes and the final rejection on the retained image. Signed
maxima below are milliseconds from each read's receipt to its latest source.
The equity column uses venue sides. Neither series measures network latency.

| Sample | Options ahead of receipt | Still ahead at check | Latest option | Latest equity | Largest wall versus monotonic gap |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1 | 0/4 | 0 | −119 | −853 | 0 |
| 2 | 0/4 | 0 | −91 | −805 | 0 |
| 3 | 2/4 | 2 | +411 | −806 | 0 |

All twelve option timestamps had fractional seconds. The nine local read
intervals agreed to the displayed precision. At inspection, timesyncd
reported synchronization and an absolute offset of 0.944 ms. Neither
a whole-second timestamp nor a local step during a read explains the
observed pattern. A constant host offset or a step outside the measured
intervals cannot be ruled out. The evidence points to intermittent
option timestamp skew. It cannot attribute the error to a particular
provider clock. There is no demonstrated mapper defect.

Keep the two affected quotes out of entry and fills. Keep the original
blocked attempt, three-sample gate, quote deadlines, strategy and HOLD
behavior. Do not modify the host clock, delay validation or repeat this
provider reservation. The fresh provider gate remains outstanding after
offline qualification. A new failure must retain its own original evidence.

Buildx 0.37.1 returned a formatted size and relative age for the selected
private, immutable, reclaimable regular record. This confirms the preview
format incompatibility. Available storage was 8,367,058,944 bytes with no
inode deficit. The 222,875,648-byte shortfall exceeds all 15,626,240
reported package archive bytes. The 437,600,000-byte record estimate may
cover this stage. It cannot qualify storage or guarantee sufficient room
for reporting. Keep the separate forecasts and full 2 GiB reserve.

## Bounded handoff decision

The existing [candidate controller](../scripts/paper-candidate-check.py)
already pins the offline worker and checks the evidence volume before
each stage. Keep it. The previous [start](PAPER_PUBLICATION_RUNNING_HOST_20261217.json)
and [reporting forecast](PAPER_REPORTING_FORECAST_HOST_20261217.json)
are about 3.06 GB apart. Other writes can contribute. A fresh measurement
is needed after the bounded checks. Expanding storage can become necessary
for retention. Reducing the reserve, deleting prior evidence or rebuilding
the image does not address the observed requirement.

The [0.37.1 Buildx formatter](https://github.com/docker/buildx/blob/v0.37.1/commands/diskusage.go)
uses decimal display sizes and human durations. The same version's
[filter conversion](https://github.com/docker/buildx/blob/v0.37.1/commands/prune.go)
shares the ID and type selectors with the preview and handles time as a
separate retention interval. The [Docker filter reference](https://docs.docker.com/reference/cli/docker/buildx/prune/#provide-filter-values---filter)
requires all selectors to match. A proposed one-record action must be
explicitly authorized, recheck the exact private record and prevent a
second invocation from consuming another record. Stop on uncertain scope,
unavailable space or interruption. Only [actual available blocks and
inodes](https://docs.python.org/3.12/library/os.html#os.statvfs) count.
If the full forecast already fits, skip cleanup.

Before any handoff, verify the replay receipt, the exact image and source,
the review hold, idle workers, capacity and maintenance window. Keep the
existing [detached service](https://manpages.ubuntu.com/manpages/noble/man1/systemd-run.1.html)
with Type=exec and a 9,000-second ceiling. Startup confirmation cannot
establish a pass. Stop at the first failing stage. Verify all three
terminal receipts before considering reporting. Do not start reporting,
contact providers, install, migrate or resume the scheduler from this step.

### Handoff verification

The initial [52843ec helper](https://github.com/jkz1one/Trade-Bot/blob/52843ecc3a156a73f4d4cc1217c3da309ff05e97/scripts/paper-schema-candidate.py) could not remove cache
records. It checks host readiness before making an exclusive private
reservation. It releases the preflight locks before the candidate takes
its own lock. A second invocation sees the reservation even after an
interrupted launch. The candidate has its own current storage checks
before claiming its retained trees and again before all three stages.

Eleven focused tests passed with host operations simulated. After making
the persisted claim explicitly say CLAIMED, an overlapping 32-test
selection passed with warnings treated as errors. A disposable Git
rehearsal used the exact 8c2890c tree and a local revision identifier.
Simulated counters stopped at the observed 222,875,648-byte deficit.
With a simulated fit, the real launcher retained both Git worktrees,
requested one service from the test double, blocked a second invocation
and left the installed checkout simulation clean. No Docker daemon,
server cleanup, service activation, account change or provider access
was involved. The implementing engineer reviewed the diff, locking,
interruption paths, storage, image binding and limited authority.

### Decision after approval

The operator approved the single identified build-cache record and the
bounded offline handoff. The 52843ec launcher stops at the measured
222,875,648-byte deficit. Keep its locks and one-time claim. Reuse the
existing filtered preview, Docker's own age and identity selectors, the
filesystem forecast and the candidate controller. Avoid a new cleanup
service or any change to retained images, accounts, the review hold or
storage thresholds. A test double must show that the approved action
can request one launch only after measured capacity passes. Simulate
changed scope, insufficient recovery and interruption before host use.

The [ff6059f handoff](https://github.com/jkz1one/Trade-Bot/blob/ff6059fef3aed8ce9e8147063124e8be2556d049/scripts/paper-schema-candidate.py) requires an
explicit argument whose digest matches the approved record. It uses the
same local context, default builder, anchored ID and regular type for
preview, removal and absence check. It verifies Buildx 0.37.1 and the
original display estimate. The preview also checks immutability, sharing,
reclaimability, age and device. The Buildx request adds a 168-hour
retention interval. No broad fallback. Never count the estimate as
available space. Skip removal if the forecast already fits or the
estimated size cannot close the gap.

The private claim precedes removal. The helper remeasures even after a
timeout and requires a successful command, an empty filtered lookup, a
passing forecast and another clear maintenance window to continue. The
net byte change can include other filesystem activity. Keep an uncertain
outcome for inspection. Never repeat the action on a lost reply.

The initial new test stopped during setup because the previous helper
had no approved record binding. After implementation the focused case
passed. All 270 tests across schema candidate, schema provider, candidate
controller and storage passed with warnings treated as errors. The
new cases cover a changed or ineligible record, a concurrent increase
in free space, a one-byte deficit, lost inodes, a maintenance conflict,
a client timeout and a missing response. Ruff passed for the two edited
Python files. A Git rehearsal with the original runtime tree and simulated
host calls exercised the exact approval binding. A simulated 400 MiB
increase allowed one request for the detached service. A second invocation
issued no cleanup or launch. The implementing engineer reviewed scope,
receipt durability, accounting isolation, concurrency and failure paths.
Actual server recovery and candidate status remain unverified.

### Host stop after the single-record request

The [operator result](PAPER_MAPPING_HOST_20261222.json) from ff6059f
supersedes the simulated fit. Buildx returned success but the exact
record remained. Available space decreased by 8,192 bytes during the
check. The deficit is 223,248,384 bytes. No candidate started. Keep the
one-time claim and storage receipt. A repeat of that request cannot
establish why it returned no space.

The [Buildx 0.37.1 formatter](https://github.com/docker/buildx/blob/v0.37.1/commands/diskusage.go)
sets Reclaimable from the inverse of InUse. In the [BuildKit 0.33.0
reference implementation](https://github.com/moby/buildkit/blob/v0.33.0/cache/manager.go),
DiskUsage discounts references from other removable records before
applying a display filter. In contrast, pruneOnce requires an actual
zero reference count before selecting a record. A matching parent may
therefore stay pinned by a child omitted from a single-ID selection.
This is a hypothesis. The daemon can use a different BuildKit version
from the client library.

Inspect the local builder version and one complete [disk usage
listing](https://docs.docker.com/reference/cli/docker/buildx/du/).
Check all parent edges, including shared or recently used children.
A dependent record would explain the observed stop. With no dependents,
review the actual builder and filter behavior before any action. Measure
the available alternatives without printing descriptions, paths or IDs.
No cache changes, new claim, worker start or provider requests in this
inspection. No forecast credit for possible savings.

The [b5c963d inspection](https://github.com/jkz1one/Trade-Bot/blob/b5c963daf176975a05a4ffc0b36bca073bfb726f/scripts/paper-schema-candidate.py) checks the
original receipt and refuses any recorded launch. It uses the Python
[TopologicalSorter](https://docs.python.org/3.12/library/graphlib.html)
to visit parents before children. Descendants reached through multiple
paths count once. The digest covers the exact IDs, parent links and byte
estimates in a fully eligible group. It grants no removal authority.

The first local run passed 53 cases. Two redaction assertions matched
the public private_7d_bytes field name. Specific test markers now check
the description and endpoint values. Unknown parents also stop inspection.
The adjusted selection passed 61 cases with warnings treated as errors.
The implementing engineer reviewed the CLI dispatch, edge direction,
redaction, unchanged capacity checks and preservation of the failed
claim. Tests used simulated host calls. The host graph remains unknown.


### Confirmed dependencies and bounded storage action

The [b5c963d operator result](PAPER_MAPPING_HOST_20261222.json) identifies
BuildKit 0.33.1, one direct child and four descendants in all. The
[0.33.1 cache manager](https://github.com/moby/buildkit/blob/v0.33.1/cache/manager.go)
discounts removable child references in DiskUsage. Prune requires zero
actual references and keeps applying the selector while it removes
records. [Releasing a child](https://github.com/moby/buildkit/blob/v0.33.1/cache/refs.go)
releases its references to parents. This explains why selecting just
the parent failed. The host must still prove removal and usable space.

The 223,420,416-byte deficit exceeds the 18,389,640-byte estimate for
all other eligible records with no dependents combined. The exact group
adds 7,283,310 estimated bytes to the original 437,600,000-byte record.
All five qualified. The operator authorized necessary storage work.
Limit it to this fingerprint. Avoid a general cache sweep or a custom
deletion loop. A capacity increase remains the alternative if measured
space falls short, including at the later reporting forecast.

The [helper](../scripts/paper-schema-candidate.py) checks the prior
receipts and absence of any prior launch. It reuses the locks, storage
forecast, maintenance check and detached candidate. Under those locks
the full listing must reproduce the five eligible IDs, edges and size
estimates. A second [filtered listing](https://docs.docker.com/reference/cli/docker/buildx/du/)
must reproduce that fingerprint exactly. Any reference to a parent
outside the group is retained in the fingerprint without selecting it.

[Docker's filter rules](https://docs.docker.com/reference/cli/docker/buildx/prune/#provide-filter-values---filter)
combine selectors. [Buildx 0.37.1](https://github.com/docker/buildx/blob/v0.37.1/commands/prune.go)
passes a single regular expression for ID along with the regular type.
The [containerd parser](https://github.com/containerd/containerd/blob/v2.3.6/pkg/filters/parser.go)
supports alternatives within an anchored expression. All ID values
come from the approved group and must be 25 alphanumeric characters.
The [preview](https://github.com/docker/buildx/blob/v0.37.1/commands/diskusage.go)
passes the selectors without the keep duration. Check the age locally
in both listings and require 168 hours of retention at removal.

Skip removal if measured space already fits. Make a separate durable
claim before one scoped request. Check all five IDs for survivors
without age or type restrictions. If the IDs are gone and space still
falls short, allow one measurement after three seconds because [snapshot
cleanup can be deferred](https://github.com/containerd/containerd/blob/v2.3.6/plugins/snapshots/overlay/overlay.go).
No second removal. Require actual available blocks and inodes, the
existing reserve and a clear maintenance window before handing off.
No follow, provider, account, application or trading change.

### Verification of the group handoff

The initial focused test could not set up a separate prior job on the
old helper. After the change it passed. The four related test files
passed 305 of 305 cases with warnings treated as errors. Ruff passed on
both edited Python files. Tests include changed membership and parent
links, stale approvals, mismatched previews, partial removal, uncertain
replies, delayed space recovery, lock contention and maintenance.

A local Git rehearsal used the verified 8c2890c runtime tree with a
local commit identifier. The ff6059f code produced the expected stopped
receipts using simulated host responses. The new helper preserved both.
With four synthetic child IDs, a test fingerprint and 400 MiB of simulated
recovery, it requested one detached service from a stand-in and refused
a duplicate. Both retained source trees matched. The implementing engineer
reviewed selection, failure paths, lock release, reservation durability
and capacity accounting. No actual Docker removal or server run was
performed in this rehearsal.
