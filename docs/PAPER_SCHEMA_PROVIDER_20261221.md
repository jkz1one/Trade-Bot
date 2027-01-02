# Early provider check after the schema replay

December 21, 2026 • [Operator result](PAPER_SCHEMA_REPLAY_HOST_20261221.json) · [Procedure](PAPER_NEXT_SESSION.md) · [Host helper](../scripts/paper-schema-provider.py)

## Decision

The server built `8c2890c` and validated the retained three-call catalog
plan on image `592e1c417cbb`. Both schema digests matched. This resolved
the original offline plan rejection. Discovery, quotes, original input
clocks and model metadata on the new image still need real observations.

The [forecast](../scripts/paper-storage.py) after the build showed
8,473,055,232 bytes available. After 6 GiB planned growth the remaining
2,030,604,288 bytes would fall 116,879,360 bytes short of the 2 GiB reserve.
Inodes passed. Preserve all evidence. The offline account workload remains
blocked pending a new forecast. Reducing the reserve would hide this gap.
Increasing disk space alone cannot verify provider compatibility.

Reuse the existing [standalone diagnostic](../scripts/paper-provider-check.py)
on the same pinned image. Its independent allowances are 512 MiB of
provider work, 512 MiB overhead and the full 2 GiB reserve. Recheck storage,
local access, maintenance, replay receipt and runtime identity at launch.
The original controller checks the idle host, available resources, actual
XNYS session and completed first bar. The [NYSE schedule](https://www.nyse.com/trade/hours-calendars)
has a 4 p.m. regular close on the two selected dates. Stop new requests
at 3:45 p.m. to leave 13 minutes for this controller plus two minutes.
The prior R3 release and installation sequence used a different deadline
and stays closed. No session is scheduled automatically.

## Scope and recovery

One operator action authorizes the catalog, up to three DEGEN input
samples, offline verification and at most one model metadata request.
A staged read token may refresh. No model generation, order submission,
owner changes, migration or release qualification. Failed samples stop
the existing diagnostic. No fast path to resume PAPER.

[Exclusive directory creation](https://docs.python.org/3.12/library/pathlib.html#pathlib.Path.mkdir)
fails if the path already exists. Use one private claim for both dates,
flush its parent and retain it even across a missing launch acknowledgement.
Repeated calls after a claim can only observe. The provider service retains its
own helper and runtime worktrees. The administrative worktree is temporary.
Return the verified sample count or bounded diagnostics. Preserve the entire
request on unconfirmed handoff. No retry or second reservation.

After the check, inspect available space again. Count the allocated blocks
of regular single-link package archives on the evidence device. Read the
aggregate build cache row from [Docker disk usage](https://docs.docker.com/reference/cli/docker/system/df/)
with a 15-second client timeout. Its estimate may include shared space or
storage on a different device. Missing data stays unavailable. No deletions,
pruning, backup changes or accounting credit for estimated space. Use an
actual new forecast for the next run.

## Local checks

The implementing agent reviewed the diff, pinned identity, service handoff,
failure reporting, account boundaries, duplicate calls and storage decisions.
The 20 [new tests](../tests/test_paper_schema_provider.py) and 59 existing
access, R3 handoff and storage tests passed on Python 3.12.16 with warnings
as errors, including 13 subtests. A local Git rehearsal substituted disposable
paths and revisions, mocked host operations and used two invocations of the
phone command. It dispatched once, preserved both retained worktrees and
left the simulated installed checkout clean. These checks used no server,
broker, model or Docker daemon. The next provider result remains unknown.
