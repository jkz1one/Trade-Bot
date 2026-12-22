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
