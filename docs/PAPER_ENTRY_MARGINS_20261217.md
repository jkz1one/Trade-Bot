# What the PAPER entry receipts can prove

December 17, 2026, New York · [Measurements and test results](PAPER_ENTRY_MARGINS_LOCAL_20261217.json) · [Operator procedure](PAPER_NEXT_SESSION.md)

## Decision

Keep candidate `trade-bot-candidate-txlcy3pb`, runtime `0126433`, harness `4555787`, the requested pinned image and all limits unchanged. The [launch response](PAPER_PUBLICATION_LAUNCH_HOST_20261217.json) confirms STARTED only. If it reports success, use `b05c57f563c6ffbf7651337cc6cabe8842185623` or a reviewed successor to read the same stopped evidence before advancing. This finding concerns what the checker accepted. It establishes no new server failure or pass.

## Failure reproduced

The [host checker](../scripts/paper-soak-host.py) enforced the 20% memory floor on duration and the series, but single entry and short reporting could pass without that measurement. The series checked each final peak separately. A later peak below an earlier one could pass. Single entry required timing evidence without applying the series budget test. The host also accepted absent or contradictory live read counters.

In a stopped v4 promotion fixture with simulated Docker responses, the prior checker let **10 of 10** damaged cases get past the intended rejection. Two controls passed. Cases covered missing launcher memory, a limit event, wrong limit, falling peak, one byte over the headroom ceiling, missing or late first read, no reads, unpaired reads and insufficient entry budget. All 12 cases passed after repair. The negative cases now stop before creating a verifier container or saving a qualification.

A separate real local workload supplied an example without manufactured damage. After stopped proof, the old standalone completion function returned `ENTRY_GATE_PASSED` on its summary and progress. The same call at `b05c57f` returned `INCOMPLETE / MEMORY_HEADROOM_NOT_QUALIFIED`. The comparison used the local manifest with v4 selected and the terminal check marked verified after the separate proof. It exercises one decision function. No Docker or host promotion took place.

## What changed

- Require both the final worker sample and the later launcher sample, the contracted cgroup limit, a positive peak at or below 80% of that limit, and zero max, OOM and OOM-kill events. Peaks cannot fall within one container, including across the three trials. A separate container starts a new comparison. The [Linux cgroup v2 memory controller](https://docs.kernel.org/admin-guide/cgroup-v2.html#memory) defines the peak over the cgroup and descendants since creation or a reset for the reading descriptor. The [sampler](../tests/soak_memory.py) opens read-only and never resets it. Tree RSS cannot substitute for that measurement.
- Check the [worker's schedule](../tests/soak_worker.py). The first completed current read must fall in [5, 30) seconds, including startup waits. Require at least two successful dashboard/report pairs to show repeated observation. Check that one second per startup retry and at least 30 seconds between successful poll starts can fit the measured elapsed time. Counts alone cannot establish uninterrupted freshness between reads.
- Apply the existing series rule to single entry, including the first entry of short reporting. Require one completed spawn and transport pair from the saved original decision and at least twice the transport time remaining at spawn. Reject invalid spans, booleans, oversized numbers and nonfinite timings. [Python 3.12's JSON decoder](https://docs.python.org/3.12/library/json.html#infinite-and-nan-number-values) accepts nonfinite tokens by default. A successful parse is insufficient.
- A fresh [candidate status](../scripts/paper-candidate-check.py) shows one single-entry row and three repeat rows only after all three stages reverify. Each row gives peak bytes, first current read, read count, remaining spawn budget and transport seconds. On failure discard stale measurements and name the stage and first incomplete trial when available. Only recognized reasons are surfaced. The stage descriptors consumed by duration are unchanged.

## Local reporting and stopped ledger

One 335-second diagnostic tested whether the unchanged worker could exercise both scheduled slots, live reporting and stopped accounting, and whether the host could distinguish missing capacity evidence. Stop at the first worker or proof failure. The worker had 515 seconds including setup and shutdown, the outer command 560 seconds and the fresh proof process 60 seconds. No broker, provider, paid model, deployment or server action occurred.

The installed package matched 349 application files and 60 runtime pins. The test used an archive of `0126433` with the six reporting files from `4555787`, 112 MiB seed, two CPUs by affinity, local tmpfs, loopback, a placeholder image ID and a sampled 2 GiB RSS ceiling. Tests on separate CPUs overlapped part of the run. Neither target Docker isolation nor target cgroup counters were available.

| Observation | Result |
| --- | --- |
| Live reads | 11 matched pairs, first current at 5.292 seconds, zero startup waits |
| Native snapshots | 300 calls, zero failures, 0.301 seconds maximum |
| Decisions and accounting | 2 of 2 slots, 4 distinct filled orders, 2 round trips, flat |
| Last live window | 14:05:09.435 fixture UTC, 1 completed round trip |
| Stopped window | 14:05:35.303 fixture UTC, 2 completed round trips |
| Memory | 584,560,640 bytes sampled tree RSS, both cgroup samples unavailable |

The second buy filled at 14:05:13.606, after the last live window. The sale filled at 14:05:33.649, **1.350914 seconds before the planned cutoff**. It used the last of 34 delivered inputs. The last four inputs were about ten seconds apart. The stopped total agrees with the fill timeline. No additional delivery was observed before cutoff. This is narrow timing margin in one synthetic run. Keep the clock and schedule unchanged. Inspect delivery, order and fill times on any target miss.

The first stopped proof wrapper held the owner lock while the proof tried to acquire it and received `BlockingIOError`. The corrected wrapper released its duplicate lock before starting the fresh process and reacquired it to compare hashes. The native verifier retained exclusive ownership during collection and returned `TERMINAL_TIMING_VERIFIED` with matching activity. The [nonblocking lock](https://docs.python.org/3.12/library/fcntl.html#fcntl.flock) correctly refused the competing request.

A separate fenced [read-only SQLite](https://docs.python.org/3.12/library/sqlite3.html#how-to-work-with-sqlite-uris) check found both databases passed quick and foreign-key checks. The owner and fixture agreed on orders, positions, receipts, exposure, settlement and balances. Two $102 purchases and two $134 sales incurred $6.60 in simulated fees. From $1,000, cash was $1,057.40 and settled cash $792.70. All 29 file hashes remained unchanged.

The first direct JSON read of a stored packet failed because the row contains a content reference. The [native resolver](../app/execution/packet_history.py) recovered all 34 packets. Their sequence numbers, hashes and delivery status matched. Each fill matched exactly one delivered option quote with sufficient displayed size, on sequences 3, 5, 32 and 34. All four acknowledgment event times equaled the attempt times. The [venue timing limitation](PAPER_FILL_TIMING_20261217.md) remains open. These fixture outcomes cannot establish profitability, real acceptance times or provider quality.

## Review and limits

The implementing agent reviewed the diff separately. It reuses pinned inputs and the existing status path, adds no worker, cache, database writes or extra Docker calls, and leaves financial behavior, quote deadlines and recovery checks unchanged. A larger machine cannot correct a false pass in a receipt reader. Replaying trades would change the evidence. The local manifest check verified both original and revised file sets, rejected swapping them in either direction and rejected an old workload digest with the new descriptor. Only `scripts/paper-soak-host.py` changed among the six overlay files. Keep one identical reporting harness through reporting and duration. No pass transfers between file sets.

A bounded CLI check compared the retained absolute command and the operator page's relative form on copies of the launch source. Both reported RUNNING for an active controller, FAILED on a stopped failure and INCOMPLETE for an empty apparent pass. Six calls with a simulated service manager preserved the same files, modification times and hashes. No real server state was observed.

The [test record](PAPER_ENTRY_MARGINS_LOCAL_20261217.json) preserves overlapping selections. The first selection for reported measurements and reasons failed 13 of 13, then passed all 13. One positive duration fixture in 475 checks claimed a 1,000,000,000-byte parent peak after a 1,073,741,824-byte child peak. Correcting that fixture to 1,200,000,000 preserved dedicated decreasing-peak rejection. Nine further negative checks exposed missing cadence, stage-count and error filtering checks. Three final tests exposed missing trial detail and stale output. The final installed selection passed **1,027 of 1,027 across 17 modules**, warnings as errors, zero skips. This is a local regression result. Target reporting, sustained duration, authentic inputs, copied-account migration and release qualification remain open.
