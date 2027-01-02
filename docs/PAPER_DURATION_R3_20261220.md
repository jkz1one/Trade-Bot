# December 20 • investigate the stopped R3 verifier

## Evidence and decision before implementation

The [December 19 host result](PAPER_DURATION_R3_HOST_20261219.json)
matches the [scheduled reservation](PAPER_READER_R3_SCHEDULED_HOST_20261218.json).
The pinned runtime was `0126433`, image `ac2738fce3ec`, helper `0a2a497`.
Reporting passed with 13 separate reader pairs and two completed round
trips. The duration worker recorded 21,483.571 seconds, all 72 decisions,
six entries, six exits, flat accounting and zero failures in 11,600 native
snapshots. It recorded no dashboard failure. Its own activity and timing
checks finished. The controller failed with `TERMINAL_VERIFIER_FAILED`.
Independent evidence remains incomplete. Trading readiness is false.

[Host qualification](../scripts/paper-soak-host.py) starts an isolated
verifier against read-only evidence. This error occurs after the start
client returns and the second container inspection completes. A nonzero
client result, failed container state or changed isolation can each reach
this branch. The 60-second client timeout has a separate exception path.
[Python 3.12 subprocess](https://docs.python.org/3.12/library/subprocess.html#subprocess.run)
returns a process result with check disabled and raises TimeoutExpired
when its timeout expires. An internal deadline could still fail the proof.
The clock alone cannot identify which condition occurred.

Start with the retained verifier log and [Docker inspection](https://docs.docker.com/reference/cli/docker/container/inspect/)
of the stopped worker and verifier. Use the existing manifest, container
and reader checks. Compare the worker's terminal receipt digest and its
three file hashes against the retained bytes. This can detect evidence
drift, but matching hashes alone cannot establish independent execution
of the verifier. Keep the client exit code unknown if it was never recorded.

Limit the check to this one stopped attempt. Bound log size and inspect
only the exact matching verifier, without printing raw tracebacks or
environment values. Preserve the prior attempts and the failed controller.
No qualification, worker start, image change, memory increase, deadline
change or provider use. If the verifier rejected a specific invariant,
investigate that invariant. If the retained evidence changed, stop. If
the evidence is intact and the failure is isolated to verification,
evaluate a stopped-only recovery before spending another six hours.

## Diagnostic and review

[The diagnostic](../scripts/paper-verifier-check.py) reads only the
pinned R3 attempt. It checks the failed controller identity and stopped
worker, counts exactly named logs and inspects the corresponding verifier
only if there is a unique match. The original client return code is
unavailable. A missing verifier still leaves the local log usable. A
printed receipt is a clue only. Unknown messages stay hidden. The reader
measurements are checked separately for duration because the controller
had only recorded the reporting measurements when it failed.

The implementing agent reviewed the read paths, locks, ownership,
receipt comparisons, output filtering and failure cases. Docker access
is limited to container inspection. The existing source reader bounds
each file at 512 MiB and the hash pass at 30 seconds. Logs use the 2 MiB
regular-file reader. The diagnostic never invokes the verifier or changes
the qualification receipt. The [19 diagnostic cases](../tests/test_paper_verifier_check.py)
are included in 293 passing selected local tests covering the controller,
harness, verifier failures and duration promotion. Docker state was
simulated. Early local runs stopped at missing imports in the partial
checkout. Fetching the dependent scripts from the same revision resolved
the setup errors. No server result for this diagnostic is available yet.
