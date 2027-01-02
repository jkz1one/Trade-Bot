# One optional reservation for December 22

December 21, 2026 • [Operator result](PAPER_SCHEMA_WINDOW_HOST_20261221.json) · [Operator procedure](PAPER_NEXT_SESSION.md)

## Decision

At approximately 15:56 New York the operator received
`OUTSIDE_DIAGNOSTIC_WINDOW` from `13957ee`. The clock check ran before
the claim or provider handoff. No new provider result exists. The [saved
plan](PAPER_SCHEMA_REPLAY_HOST_20261221.json) is still the only schema
result on image `592e1c417cbb`. A live input observation can expose a
further schema change, unavailable sample or authentication problem before
we spend hours qualifying that image.

Manual authorization during the original hours still works if there is no
reservation. The operator has already missed a cutoff. Reuse the earlier
[R3 timer pattern](PAPER_PROVIDER_R3_20261221.md) for one specific morning
instead of widening the cutoff, adding a recurring task or starting a
release gate. A capacity change cannot address a missed start. The
[administrative change](../scripts/paper-schema-provider.py) leaves the
runtime, installed application and provider controller unchanged.

## Service and evidence boundaries

[Ubuntu Noble systemd-run](https://manpages.ubuntu.com/manpages/noble/man1/systemd-run.1.html)
can create a transient calendar timer with properties for the timer and
the service it triggers. [Calendar expressions](https://manpages.ubuntu.com/manpages/noble/man7/systemd.time.7.html)
accept an IANA time zone. Use the entire date with America/New_York. A
local systemd-analyze calendar check resolved December 22 at 10:05 EST to
15:05 UTC. The dispatcher has five minutes, no restart and an explicit
checkout directory. It may launch the separate 780-second provider service
once. The existing worker checks the actual market session before requesting
inputs. Scope and limits are in the [diagnostic design](PAPER_SCHEMA_PROVIDER_20261221.md).

The operator must request this from SSH. Check the full address policy
there. Retain a clean detached helper at the exact commit and a private
claim for the same release, image, session, scope and clock. Never retain
or synthesize a peer address. The timer has no SSH peer. It rechecks the
package, locked password, private paths, saved replay, available space
and maintenance. Unexpected SSH context or local review failures block it.
Provider startup separately verifies the image, clean checkouts, host
capacity and idle condition. Keep the daily scheduler paused or held.

An exclusive job directory covers both manual and timed paths. A separate
exclusive attempt directory is flushed before the timer hands off. Missing
acknowledgement or a reboot leaves the claim in place. Only a waiting
timer can produce `PROVIDER_SCHEDULED` before the scheduled time. The
retained check command reads status and verifies completed observations.
A missing or interrupted timer needs review. There is no implicit retry.

## Space decision

The host had 8,449,839,104 bytes free. This exceeds the diagnostic's
3 GiB threshold. The long run still requires 8,589,934,592 bytes, including
the 2 GiB reserve. The deficit was 140,095,488 bytes with no inode deficit.
The reported 16,044,032 bytes of package archives cannot close it.

The estimated 5.964 GB of reclaimable Docker build cache warrants a narrower
look. [Buildx disk usage](https://docs.docker.com/reference/cli/docker/buildx/du/)
can report size, last use, type, sharing, mutability and reclaimability per
record. The preview checks the default Docker root against the evidence
device and reads the default builder. It totals only marked reclaimable,
unshared, immutable regular records last used at least seven days ago,
using creation time if last use is empty. It reports no IDs or descriptions.
Seven days is an exploratory cutoff. An unsupported version or invalid
output cannot authorize deletion. Each Docker query has a 15-second limit.
There is no prune call. A future storage decision requires review and
a fresh forecast on the actual evidence filesystem.

## Verification

The implementing agent reviewed the diff for timing, concurrent claims,
interrupted handoff, access, cache estimates, scope and recovery.
On Python 3.12.16 with warnings treated as errors, the baseline passed
79 tests plus 13 subtests. After the change, all 108 tests and 13 subtests
passed across schema provider, R3 provider, access and storage.
[Tests](../tests/test_paper_schema_provider.py) include the 15:56 refusal,
concurrent starts, changed receipts, missing SSH context, late execution,
scheduled maintenance, interrupted timer, redaction and cache errors.

A disposable Git rehearsal with simulated host checks ran the operator
command twice with substituted local paths and commits, then invoked the
retained dispatcher twice. One timer and one handoff were recorded. The
installed checkout stayed clean. Both worker worktrees and the reservation
helper remained usable after the temporary checkout was removed. No host
systemd service, Docker daemon, provider, credential or trading operation
was used. No server reservation or input result is assumed.
