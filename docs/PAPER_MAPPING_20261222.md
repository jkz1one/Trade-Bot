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
