# R3 provider check • December 21, 2026

## Decision before implementation

The [operator's local result](PAPER_ACCESS_REVIEW_HOST_20261221.json) from
c845475 matched all six observations. The operator reports sole access
and recalls probable SSH key setup. [OpenSSH test mode](https://manpages.ubuntu.com/manpages/noble/man8/sshd.8.html)
applies address-specific rules to the configuration. It cannot identify
the method of an earlier login, establish exclusive access or settle
historical password reuse. Keep those distinctions in the
[earlier review](PAPER_ACCESS_REVIEW_20261221.md). No unexpected access
was reported. Resolve any suspected untrusted access or continued use
of the provisioning password separately before authorizing this check.
The local observation grants no authority and made zero provider calls.

The [offline result](PAPER_OFFLINE_RELEASE_HOST_20261221.json) leaves the
original SPY and QQQ quotes and the enrolled model endpoint untested on
runtime 0126433. Synthetic runs or extra CPU cannot answer those questions.
A direct release start can reuse these receipts, but a command repeated
after losing the phone connection can create a second job. The earlier
follow timer requires a release already stopped on a closed market.
R3 never entered that stage. Do not manufacture that stop, repeat the
workload, or modify the failed follow.

Use one explicit operator reservation for December 21 with the same
10:05 New York start as the existing follow. Keep scheduling separate
from the [qualified release helper](../scripts/paper-release-gate.py)
at 7b86a34. Recheck the saved evidence before handing off to its existing
reuse path. A new administrative checkout must never replace the helper,
runtime, original PAPER account or enrolled configuration.

[Ubuntu 24.04 systemd-run](https://manpages.ubuntu.com/manpages/noble/man1/systemd-run.1.html)
starts only the timer immediately when given a calendar trigger. A timer
acknowledgement cannot attest to execution. Use a full date and
[named time zone](https://manpages.ubuntu.com/manpages/noble/man7/systemd.time.7.html).
December 21 is a normal session on the [NYSE calendar](https://www.nyse.com/trade/hours-calendars).
The pinned image still validates the actual XNYS window and one completed
five-minute bar before any provider reads. An interrupted reservation
must remain consumed. [Python 3.12 Path.mkdir](https://docs.python.org/3.12/library/pathlib.html#pathlib.Path.mkdir)
rejects an existing path by default. Use separate exclusive claims for
scheduling and for dispatch. Preserve failed and unconfirmed states.

## Scope and stop conditions

One session catalog, up to three native DEGEN observations, network-free
replay of all three originals and at most one enrolled-model
[metadata GET](https://developers.openai.com/api/reference/resources/models/methods/retrieve/).
The metadata operation returns a model record. It cannot test structured
generation. The Robinhood reader may refresh its staged OAuth file.
No model generation, account mutation, order, installation or daily
scheduler change. Keep LIVE disabled and the review hold in force.

A missing or changed prerequisite stops the handoff. Require adequate
storage and a maintenance window for the 1,800-second release ceiling.
Stop on an unavailable market sample and retain the failed stage, even
if previous samples succeeded. Only reverified PAPER_RELEASE_GATES_PASSED
can support a separate paused installation review. The 300-second age
limit runs from the last input check. An expired result may still verify
historically. No automatic retry, deployment or trading decision follows.

## Implementation and review

The [administrative script](../scripts/paper-r3-provider.py) creates a
private dated reservation under the offline evidence directory. Its own
retained checkout survives removal of the SSH worktree. The pinned release
and provider scripts stay byte-for-byte unchanged. Verify the original
helper revision before import. Recheck the returned release fields,
offline receipt digests, release, image, checkout and original paths.
The existing release controller repeats its own checks and enforces the
paused scheduler or review hold. Only a successful historical verification
matching the four retained digests can report an aggregate pass.

The SSH caller checks its address policy. The timer has no SSH context.
It checks package, password lock and private paths again without storing
addresses. Recheck maintenance and disk before starting the original
controller. The dated dispatcher has a 300-second limit, a single
exclusive attempt and no restart. A lost acknowledgement, interruption,
reboot or failed check never authorizes a new attempt. The status view
separates an acknowledged timer, a running handoff, a blocked observation,
a historical pass and current diagnostic age. A missing result or a
reservation interrupted before recording the release directory requires
review. Preserve the directory and inspect the existing attempt.

The implementing agent reviewed the launch and recovery paths and ran
18 [handoff tests](../tests/test_paper_r3_provider.py) and 11
[access tests](../tests/test_paper_access_review.py) on Python 3.12.16
with warnings as errors. All 29 passed. An initial negative fixture
modified both expected and observed digests and stopped earlier than
intended. Independent values now test the offline mismatch itself.
The handoff tests exercise simultaneous submissions, lost acknowledgements,
repeated dispatch, session cutoffs, evidence drift, diagnostic expiry
and failure redaction. They use real release start and status functions
with simulated host dependencies.

A disposable local Git exercise used the phone command structure with
local paths, substitute revisions and a simulated host. Two invocations
issued one timer request, left the original checkout intact and loaded
the retained dispatcher after both temporary worktrees were removed.
Local systemd-analyze 257 resolved the calendar event to December 21
at 15:05 UTC. No target timer, container or remote service ran in these
tests. The broader pytest suite was unavailable locally. Host scheduling,
provider authentication, data quality and sustained operation remain
unverified. See the [operator page](PAPER_NEXT_SESSION.md) for the only
current procedure.
