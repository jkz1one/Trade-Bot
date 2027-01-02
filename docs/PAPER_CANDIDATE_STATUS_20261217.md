# Reading candidate status during controller exit

December 17, 2026, New York. [Operator procedure](PAPER_NEXT_SESSION.md) · [Launch response](PAPER_SPLIT_LAUNCH_HOST_20261217.json)

The sole server observation for `7ujqcjsv` at this review is STARTED. The reported race was reproduced locally. It has no bearing on whether that diagnostic passed or failed. Keep the pinned application and harness intact.

## Reproduction

In a local temporary directory, run the actual status CLI from `65cebcf` with a synthetic candidate record and a substitute for the single system manager query. The substitute can replace RUNNING with FAILED during the query. The checker must report the recorded failure even if the unit has disappeared. When there is no terminal receipt and the manager cannot answer, the correct outcome is unknown. The CLI must not report a pass, launch a worker or expose the manager's error text.

Each case had a six-second limit, with 50 seconds for the group. The only intentional change to fixture files was the simulated controller's atomic receipt replacement. File hashes and names were compared before and after the reads. This was a CLI test with a substitute manager and no Docker workload.

| Service observation | Receipt after query | Pinned CLI | Updated CLI |
| --- | --- | --- | --- |
| Active | RUNNING | RUNNING | RUNNING |
| Inactive | RUNNING | INTERRUPTED | INTERRUPTED |
| Inactive | FAILED | INTERRUPTED | FAILED |
| Active | FAILED | RUNNING | FAILED |
| Manager unavailable | FAILED | Traceback | FAILED |
| Manager unavailable | RUNNING | Traceback | INCOMPLETE |

## Correction

The controller saves a failure before attempting cleanup and persists its final state before normal exit. [systemd-run collection](https://man7.org/linux/man-pages/man1/systemd-run.1.html) allows the transient unit to disappear after either outcome. The initial receipt and the [systemctl show](https://man7.org/linux/man-pages/man1/systemctl.1.html) state are separate observations. The old reader could report interruption from the earlier RUNNING receipt after the controller had already saved its outcome.

The new reader samples the receipt once more after the service query, even if the query raises a [subprocess timeout](https://docs.python.org/3.12/library/subprocess.html#subprocess.TimeoutExpired). The existing writer uses [atomic replacement](https://docs.python.org/3.12/library/os.html#os.replace). This permits reading a complete replacement without taking the controller lock. A change after this second sample remains possible. There is no polling loop, retry, service action or change to controller deadlines.

Require the same launch identity, the same existing evidence paths and the declared stage order. A build can acquire its first image ID. A pinned image cannot change. Preserve a saved failure, and send any newly observed aggregate success through all three existing verifiers. Missing or contradictory evidence cannot authorize progress. An unavailable manager with an otherwise valid pending receipt leaves stage details visible and the aggregate INCOMPLETE. Future launch replies suggest [isolated Python with bytecode writes disabled](https://docs.python.org/3.12/using/cmdline.html). This does not replace the checker retained by the active candidate.

## Regression evidence and review

The first targeted selection failed 13 of 14 checks before correction. Two of three follow-up checks exposed stage removal or path substitution during the second read. All 17 focused checks passed after the repairs. The expanded installed selection passed 838 of 838 across 14 modules, with zero errors or skips. These selections overlap. The [regressions](../tests/test_paper_candidate_check.py) include fresh verification of apparent completion, lost manager access, redaction, identity changes and legitimate stage append. JUnit SHA-256 was `a2f932f1d0b99b7fd5368d913d8b0d85094011cecdef130da5a947ee36e929f8`.

The implementing agent separately reviewed concurrency, identity checks, error disclosure, read cost and recovery. One additional receipt read is sufficient for the reproduced race. Waiting for a worker lock could block until the entire job finishes. More RAM cannot correct a stale observation. The change leaves accounts, broker access, timers, execution, memory thresholds and evidence contents untouched. A separate review and server qualification remain open.
