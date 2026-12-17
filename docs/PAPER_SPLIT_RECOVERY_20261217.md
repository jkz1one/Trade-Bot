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
