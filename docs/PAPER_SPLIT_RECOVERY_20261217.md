# CALL stopped after the split preparation repair

December 17, 2026, New York. [Operator procedure](PAPER_NEXT_SESSION.md) · [Launch](PAPER_SPLIT_LAUNCH_HOST_20261217.json) · [Operator status](PAPER_SPLIT_RECOVERY_HOST_20261217.json)

## Host finding

The same-image bounded check **failed**. No recovery case completed. Entry and entry-repeat did not run. Preserve the failed run alongside [the previous memory failure](PAPER_PREPARATION_HOST_20261217.json). Neither deployment nor a new run is authorized.

- Candidate `trade-bot-candidate-7ujqcjsv`, stage `trade-bot-recovery-check-evm004a1`, runtime `0126433ae39f4e960718caf771af5f3d63afe969`, harness `65cebcf94994b8b8231fe786b845ee761fb00dee`, storage `row-checkpoint-v1`.
- The operator status confirms `sha256:ac2738fce3ec56a41743985993341162c3371480d4a59a764fff3f99bca48cec`. Created at 18:35:59 UTC and updated FAILED at 19:02:50, about 1,611.47 seconds into a 9,000-second controller budget. Observed at 19:05:45. No restart or worker OOM kill. The launch forecast had 16,306,180,096 available bytes. Current free space is unknown.
- The accelerated financial fixture reported `INTEGRATED_HISTORY_PASSED`, 72 slots, 66 synthetic model calls, 12 filled orders, six completed round trips and `VERIFIED_FLAT`. The compact receipt lacks the raw margin observations for independent verification. No inference about profitability, provider performance or the separate CALL account follows.
- The separate CALL fixture committed 2,500 input pairs and 10,000 snapshots. The history marker at 659.151 seconds precedes padding, stopped migration and publication. It cannot establish successful completion of the preparation child. The 711.160 seconds are elapsed across the case. Subtracting these two readings does not time an individual phase.

| Cumulative observation | Peak bytes | Headroom against 2 GiB |
| --- | ---: | ---: |
| Previous preparation, harness `d5c1181` | 1,810,714,624 | 15.68% |
| New seed | 1,313,165,312 | 38.85% |
| New setup, financial and stop | 1,483,677,696 | 30.91% |

The new high water is 311.89 MiB below the previous observation and 223.45 MiB below the 80% ceiling. All four new samples report no limit event. Seed and migration peak RSS were 686,116 and 410,668 KiB in separate processes. SQLite was 3.40.1 with secure deletion enabled by default. One partial run clears the memory target only through its stop. It cannot establish a full session margin or isolate the effect of the process split from host variation.

## What failed and what remains unknown

The controller recorded `CONTROLLER_FAILED`. The worker exited 1 after the [runner](../scripts/paper-lifecycle-check.py) raised `UNEXPECTED_LIFECYCLE_PROCESS_EXIT`. That check compares the actual return code after child exit with the expected code. The deadline path raises `LIFECYCLE_PHASE_DEADLINE` separately. A timeout inside a child is still possible.

| Phase | Expected return | Phase budget, seconds |
| --- | ---: | ---: |
| prepare | 0 | 900 |
| trade | 86 | 720 |
| recover | 87 | 75 |
| protect | 0 | 90 |

The [workload](../tests/continuous_lifecycle.py) saves checkpoint evidence and deliberately calls [os._exit](https://docs.python.org/3.12/library/os.html#os._exit) for the two abrupt owner deaths. This bypasses normal cleanup. The runner requires phase receipts in addition to those exits. A negative [subprocess return code](https://docs.python.org/3.12/library/subprocess.html#subprocess.Popen.returncode) indicates a signal on this POSIX host. The worker code cannot substitute for the child's code.

The retained summary has neither the child receipt nor its failure projection. Use the stopped CALL result, the last matching phase and its traceback location to identify the first failed operation. If the child never wrote a failure record, retain that absence. Do not infer a publish failure, entry lapse, accepted order, memory exhaustion or successful recovery from this summary.

## Reader correction and review

The [candidate reader](../scripts/paper-candidate-check.py) previously discarded the phase array and the sanitized component failure already read by recovery status. It now projects only the last child of a failed matching case, with numeric exits, clocks and timeout marker when present. Only matching phase detail can supply the operation, recognized cause or filtered component frames. It reads no extra files and launches no additional process. The older pinned reader remains unchanged. Printing raw logs would expose unrestricted text. Changing CPU, RAM or deadlines cannot repair this omission.

The [JSON decoder](https://docs.python.org/3.12/library/json.html#infinite-and-nan-number-values) accepts nonfinite values by default. A separate regression used a 401-digit integer that overflowed the prior float conversion. The shared diagnostic filter bounds the original number directly. Neither malformed timers nor missing optional details should displace a valid exit.

- Five of ten initial [summary tests](../tests/test_paper_candidate_check.py) failed before the correction. All ten passed afterward. Separate checks exposed the oversized number and a PUT receipt attributed to CALL. The final selection rejects a missing or mismatched case, a different phase, boolean and nonfinite timings and unrestricted messages.
- The final installed selection ran 895 checks in 17 modules with warnings treated as errors under a 360-second limit. All passed in 54.68 seconds, zero skips. Earlier selections overlap. JUnit SHA-256 was `618f4088ec06d52d01b792ff5960f7cc12feab30a18f4e97ac1f9fae1c198437`.
- Four simulated stopped cases ran through both CLI readers using a disposable receipt tree, the pinned harness files and a substitute for Docker inspection. The old summary omitted all four child exits. The new one showed 1, 1, −9 and 1 respectively. Every verdict remained FAILED. Two cases contained sanitized phase details and two had none. The single operator read extracted selected traceback locations in all four examples. Each invocation had a six-second limit, with 60 seconds for the group. File inventory, hashes and modification times stayed identical. These are constructed cases, separate from the host failure.

The implementing agent separately reviewed case and phase identity, bounded disclosure, concurrency, cost, accounting and recovery. The summary uses the same saved observation as the enclosing status. It cannot confer acceptance or modify checkpoints, orders or controls. The shared diagnostic change affects only bounded timing display. The application, recovery overlay, resource limits, strategy and deadlines are unchanged. Independent review and target qualification remain open.

## Offline CALL startup and held exit

[Local checks and hashes](PAPER_SPLIT_RECOVERY_LOCAL_20261217.json). The narrow question was whether the installed application consistently fails between fixture creation and its first two dashboard reads. One reduced case separated wiring problems from data volume. A second used the full CALL preparation volume. Both used new synthetic owners, the same installed 349 application files and 60 runtime pins, the four harness files from `65cebcf`, loopback only, two CPUs by affinity, tmpfs, Python 3.12.16 and SQLite 3.55.0 with secure deletion off by default. The server library, disk and resource enforcement differ. No Docker image, concurrent financial workload or target memory limit was tested here.

The local driver called the existing continuous CALL fixture directly in separate isolated preparation and trade interpreters. It kept the 112 MiB of padding and stopped migrations for both. The smaller fixture used 250 pairs and 1,000 added snapshots, adjusting the start offset and seed arguments together. The full fixture used the unchanged 2,500 and 10,000. Stop at the first failure, 150 seconds per reduced child, 900 seconds for full preparation and 150 for the full startup sample. The driver's save hook raised `ProbeComplete` immediately after persisting the second verified live read. The controller drained through the workload's existing shutdown path. Preserve both deliberately failed trade records. Neither sample reached the expected third-cycle crash, recovery or protection phases.

| One attempt per size | Preparation seconds | Trade sample seconds | Publications | Verified reads | Controller shutdown |
| --- | ---: | ---: | ---: | ---: | --- |
| Reduced | 27.735 | 36.194 | 8 | 2 | STOPPED |
| Full | 258.103 | 36.514 | 8 | 2 | STOPPED |

Both reached one entry cycle. Neither local sample hit an unplanned error before its cutoff. The failed server phase is unknown. Each latest display reported current, verified accounting with one fill. In a separate 90-second bounded [read-only SQLite](https://docs.python.org/3.12/library/sqlite3.html#how-to-work-with-sqlite-uris) check, both stopped journal and authority pairs verified without changing either hash. Per-order observations matched the simulated venue by client ID. Snapshot cash, settled cash, positions, orders, receipts, settlement plays and exposures agreed. In each sample the buy filled, the sell remained open, one position remained held, new entry was halted and completed round trips were zero. The accelerated financial fixture's flat result cannot describe these owners.

### One copied restart with a sell working

A second decision was whether an ordinary reopen could lose or duplicate that open order. One disposable local copy of the full stopped sample was used. The [SQLite file copy rule](https://www.sqlite.org/howtocorrupt.html) requires a consistent instant. Both children had exited before copying. Hold the original owner lease, require exactly the four databases, configuration and lock with no transaction sidecars, and match all hashes before testing. Preserve the original separately in the same temporary lab while placing the private copy at the exact enrolled path. The immutable venue binding rules out a relocated reopen. This offline procedure has no authorization for use on the server.

A fresh installed interpreter acquired the copied owner's lease through `existing_runtime`. A competing interpreter attempted only the [nonblocking exclusive lock](https://man7.org/linux/man-pages/man2/flock.2.html) and received `RuntimeAlreadyRunning`. The owner reconciled one fresh complete fixture snapshot on a monotonic clock starting two seconds after its last event. The model rows, protection, order observations, position, cash and halt matched before and after reopening. The venue database hash and two submissions stayed unchanged. The copied authority advanced from generation 94 to 102 and verified again. The original directory returned to its original path with identical file hashes. Limits were 110 seconds overall, 65 for the owner and 12 for contention.

This checks one clean stop with a working exit. There was no new quote, forced fill, second entry, simulated host loss or automatic resume. It cannot demonstrate protection through a crash or establish the cause of `7ujqcjsv`. Preserve the original application and phase budgets pending the server child evidence.
