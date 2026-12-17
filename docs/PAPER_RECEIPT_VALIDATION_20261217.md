# Checking the evidence behind a bounded PAPER pass

December 17, 2026, New York. [Recorded results and timing pairs](PAPER_RECEIPT_VALIDATION_20261217.json) · [Operator procedure](PAPER_NEXT_SESSION.md)

## Decision

Keep application `0126433`, the pinned Docker image, financial limits and all three bounded stages. The [last confirmed target run](PAPER_PREPARATION_HOST_20261217.json) failed before trading. Its 15.68% memory headroom remains below 20%. No output from a later server run was available for this review.

The operator diagnostic selects harness `65cebcf`. Its saved evidence can be checked by `d8cd701` before advancement. A different verifier does not change the identity required across the original three receipts. Do not substitute a different workload, erase an earlier failure or spend another run merely to change the reader.

## Failure and correction

The recovery helper supports smaller standalone probes. Consumers treated their optional fields as sufficient for the complete test. In addition, the child calculated overlap before saving the raw trace. The final checker trusted two counts without repeating the interval calculation. It also replaced a child checkpoint with a new one, which hid disagreement. These were controlled failures in copied or constructed records. They do not establish corruption on the server.

| Local selection before each guard | Reproduced failures | Corrected behavior |
| --- | ---: | --- |
| Stage, interval, timer and child evidence | 23 of 51 | Require the original helper, six round trips, observation profile and saved trace. Reject late completion and conflicting child results. |
| Launch and stopped database pair | 4 of 5 | Stop progression on a weaker receipt or a different checkpoint. Compare the child and parent proofs before accepting either. |
| Parent state and memory | 7 of 7 | Require the stopped, offline parent and identical preflight, seed and migration samples. |
| Publication record | 1 of 1 | Compare the saved publication check with the one in the financial record. |
| Preflight and file list | 4 of 14 | Use the same full history contract and require all five input digests, including agreement with the mounted copies. |

The selections overlap. The counts describe controlled regression tests. The installed selection at `d8cd701` passed **820 of 820** in 14 modules with warnings as errors and no skips. The record retains the intermediate results, module counts and JUnit digest. This does not supersede the [full-volume timing failure](PAPER_PREPARATION_20261217.md#full-size-offline-follow-up-failed) or the earlier suite failures.

## Operator measurements

At `239920d`, a completed status showed the stage hashes without the measured margins. In a copied receipt, a failed fresh recheck could also leave saved derived fields visible next to INCOMPLETE. Three of four focused tests failed before repair. All four passed afterward. The expanded installed selection passed 822 of 822. After clarifying the cumulative peak field and adding the observation count, all 448 affected checks passed. The selections overlap.

The current status reader drops saved derived fields. Only a successful fresh check of all three stages exposes `history_measurements` from the existing recovery read. It includes maximum read, publication and capture time, the one-based slowest read number, the tightest completed entry ratio and slot, overlap counts, flat accounting and the memory limit. Each peak is the lifetime high water **as of** that phase. The report does not attribute a peak to a single process. The stage descriptors used by duration are unchanged.

Replaying the retained [full-size failure](PAPER_PREPARATION_VALIDATION_20261217.json) reproduced the minimum completed ratio of 1.858524 at slot 5977356 and separately identified the last failed transport at slot 5977380. The reduced fixture's slowest read was observation 75 at 0.441721 seconds. These measurements describe different workloads. The implementing agent checked that the new view adds no Docker or database reads, emits no raw traces or requests, and never changes a failed verdict into a pass.

The shared check is smaller than introducing another persisted receipt. Increasing CPU or RAM cannot fix an accepted contradiction between two saved results. The application, model, strategy, scheduler and trading deadlines have no changes in this correction.

## What can be checked again

- Each native delivery and its observer finish before the next synthetic time jump. The fixture awaits both via [asyncio.gather](https://docs.python.org/3.12/library/asyncio-task.html#asyncio.gather) with exception collection, then raises a captured failure. The [system-wide monotonic clock](https://docs.python.org/3.12/library/time.html#time.monotonic) permits comparing intervals in those processes on the same system. Never compare their absolute values across boots or hosts.
- Require all 90 ordered pairs, including 72 cycles and 18 follow-ups, within the child's recorded elapsed time. Validate both endpoints of each reader interval and the parent read and publication durations. Recompute strict positive overlap with the observer and with the separate reader. Both counts must match the record and each must reach six. The observer interval includes startup and reading. It cannot establish overlap with the publication write alone.
- Keep the original 1,200-second financial child budget. [Python subprocess timeouts](https://docs.python.org/3.12/library/subprocess.html#subprocess.run) may exclude process creation. New controllers check the original monotonic deadline again after the final return. Older receipts support checking child elapsed time. They cannot retrospectively prove the exact parent return time.
- The host compares canonical digests of the retained financial and publication records after successful exit. It excludes only the four memory observations added by the parent when comparing the child. The [JSON decoder](https://docs.python.org/3.12/library/json.html#infinite-and-nan-number-values) accepts non-finite values by default. Timing checks reject them and canonical hashing disallows them. Recheck both stopped database digests and terminal audits. No additional trading, writer or verification container is launched by a status read.

## Reduced fixture and review

One offline attempt tested whether the stricter checker could read actual v5 intervals and a repeated stopped restore. Three separate installed Python processes seeded 250 input pairs and 1,000 snapshots, migrated the stopped owner and ran the accelerated fixture. The five financial source digests match the previous full test. The run was limited to two logical CPUs and 720 seconds with a stop on the first failed child. It used Python 3.12.16 and tmpfs, outside the target Docker and cgroup environment.

In 98.42 recorded seconds it completed six synthetic round trips, 12 fills and 66 simulated model calls. The cold reader verified 12 fills. A separate stopped reopen produced the same journal and authority hashes, with verified flat accounting. A second calculation using endpoint comparisons reproduced 90 observer overlaps and 82 reader overlaps. The retained `timeline` object can be passed directly to the verifier's `measured_overlap` function. The reduced run correctly failed eligibility for the full financial gate. It lacks full volume, padding, the separate publication stress check and target cgroup evidence. No recovery case, session endurance, provider performance or profit was established.

The implementing agent reviewed the diff separately. Added work is linear in the 90 timing pairs and checks two small saved records on terminal success. It does not alter execution or accounting. The receipts protect against incomplete or inconsistent evidence within the trusted host boundary. They cannot establish authenticity after coordinated replacement by a privileged writer. Off-host recovery, independently reviewed performance and target qualification remain open.

The phone procedure was exercised against a disposable Git checkout with the actual launch replaced by a stub. [Detached worktrees](https://git-scm.com/docs/git-worktree) and [ancestor verification](https://git-scm.com/docs/git-merge-base) kept the installed checkout untouched. A nonblocking [descriptor lock](https://man7.org/linux/man-pages/man1/flock.1.html) excluded a concurrent paste. The [grep exit codes](https://man7.org/linux/man-pages/man1/grep.1.html) distinguish no match from a read error. The fixture rejected a wrong runtime and unreadable receipt. After a simulated lost response with a saved receipt, the second invocation read status only. This lock coordinates copies of that procedure. It does not protect against another launcher or missing evidence. Never infer a safe retry from silence.
