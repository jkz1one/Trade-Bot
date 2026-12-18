# Keeping the next PAPER qualification offline

December 17, 2026, New York. [Host procedure](PAPER_NEXT_SESSION.md) · [Local evidence](PAPER_OFFLINE_FOLLOW_LOCAL_20261217.json)

## Decision and scope

[The terminal server read](PAPER_PUBLICATION_PASSED_HOST_20261217.json) at 22:30:55 Eastern reverified the three receipts for `trade-bot-candidate-txlcy3pb`. Preserve that run. Repeating it would spend time and disk without testing the next requirement. Its runtime is `0126433`, its candidate helper is `4555787`, and its storage profile is `row-checkpoint-v1`. The reader at `e702795` applies the stronger entry and live-read checks. This observation came from the operator. Local calculations rechecked identity, stage order, arithmetic and ratios. The host holds the underlying files.

The prior [follow controller](PAPER_FOLLOW_20261211.md) continued to production-image checks, migration on a copy and the provider gate even with no provider date. An omitted date selected the New York date at handoff. Running each offline test manually would lose the guarded handoff and require a second launch. Another controller or larger host would leave the scope ambiguity intact.

Revision `0e6bd907af6ebd7b70f32cc64bd4a9cb0172753c` keeps the existing [controller](../scripts/paper-follow.py). The start CLI requires exactly one of `--offline-only`, `--release-today` or `--provider-session`. Only the first applies to this step. The second explicitly selects the former date-at-handoff behavior. The last retains the designated session behavior. Python 3.12 [mutually exclusive groups](https://docs.python.org/3.12/library/argparse.html#mutual-exclusion) enforce the required choice. The start parser disables abbreviations. Historical workers and receipts without the new field keep their original interpretation.

1. Offline mode requires a completed candidate and binds the selection to both the saved reservation and service action. The worker verifies the three existing stages before starting reporting. It never starts the candidate.
2. Reporting uses two consecutive scheduled slots in 335 seconds. Duration requires the matching stopped reporting proof and the same full reporting harness descriptor. It exercises six scheduled slots over 21,480 continuous seconds. The [local cutoff warning](PAPER_ENTRY_MARGINS_20261217.md) still applies. No clock, delay, admission, memory, accounting or recovery threshold changed.
3. The [existing forecasts](PAPER_STORAGE_20261217.md#before-reporting-and-duration) run before reservation, reporting and duration. The [operator sample](PAPER_REPORTING_FORECAST_HOST_20261217.json) showed 10.94 GiB available. The 6 GiB allowance still includes later work, leaving 4.94 GiB against a 2 GiB reserve. The calculation grants no disk reservation. A shortfall or unavailable measurement stops advancement.
4. End after the first failure or after duration. No release, migration, provider callback, trading account access or scheduled resumption follows from this scope. Subsequent release checks can reverify the stopped duration separately. Even a successful offline run leaves trading readiness false.

## Recovery and evidence

[systemd-run 255](https://www.freedesktop.org/software/systemd/man/255/systemd-run.html) starts a transient service asynchronously. A successful launch response proves no workload outcome. An exclusive directory claim survives a lost reply. The existing [nonblocking exclusive lock](https://docs.python.org/3.12/library/fcntl.html#fcntl.flock) rejects simultaneous controllers. Repeated matching requests return the existing reservation, and a different scope is rejected. A lost response or interruption never authorizes a relaunch. The historical unit name still contains `release-gate` even when the action is `offline-worker`. Inspect the saved scope and stage.

Terminal status reuses the [duration verifier](../scripts/paper-release-gate.py) with qualification disabled. It checks the stopped container, runtime, image, pinned sources, reporting and candidate prerequisites. The reader checks canonical paths, service identity, helper and checkout, compares the execution counts with the stopped progress and checks for changes during verification. The two summaries, progress files and host receipts use the existing bounded harness reader. The system reads the larger pinned sources only through the existing stopped verifier. This costs additional disk I/O on terminal inspection. No sampling loop or database writes were added.

Require fresh receipt and qualification digests plus both workloads' measurements under `verified_offline`. A mismatch returns `INCOMPLETE` with `OFFLINE_EVIDENCE_UNVERIFIED` and the exception class. The original files stay unchanged. An unavailable reader or an unreadable top-level receipt supplies no pass. Never use `recorded_status` from a duplicate request for acceptance.

## Local verification and limitations

Each selection used the installed Python 3.12 package, two CPUs by affinity, a 240-second maximum and warnings as errors. Counts overlap. The [results](PAPER_OFFLINE_FOLLOW_LOCAL_20261217.json) include test report hashes.

| Decision tested | Before | After |
| --- | --- | --- |
| Saved scope, first failure, completed duration and lost reply | 7 failures in 9, including one silent fall-through and six absent API cases | 9 passed |
| Fresh terminal proof and blocked provider callbacks | 16 failures in 21, including an unverified stored pass | 21 passed |
| First regression selection | 913 passed before the subsequent CLI review | Superseded by final selection |
| Missing, mixed or abbreviated scope, source links and reservation substitution | 7 failures in 25 | 25 passed |
| Final selection across 15 modules | Includes earlier cases | 993 passed, zero skips |

A separate 75-second-bounded rehearsal used real Git and detached worktrees in an isolated local clone, a reconstructed candidate header and simulated host privileges, filesystem counters, image inspection and service delivery. Losing the reply produced one simulated service request. An identical request returned the existing claim. Selecting release instead failed with `FOLLOW_BINDING_CHANGED`. Both receipts stayed byte-identical across retries. Only `scripts/paper-soak-host.py` differs from the runtime among the six reporting overlay files. The effective inputs match the [prior checked file set](PAPER_ENTRY_MARGINS_20261217.md). The new helper revision remains part of both new descriptors. No old reporting proof transfers.

The implementing agent reviewed the diff separately for launch scope, concurrency, input substitution, first-failure handling, accounting isolation, evidence retention, extra I/O and error disclosure. No target Docker, systemd, provider, broker, model service or original account was exercised locally. There is no new target reporting or duration observation.

## Maintenance signals

The server banner reported a required restart and a cloud-init notice. [Ubuntu USN-9759-1](https://ubuntu.com/security/notices/USN-9759-1) identifies OpenStack ConfigDrive instance data and lists the Ubuntu 24.04 fix at `26.2-0ubuntu1~24.04.3`. The banner alone establishes neither exposure nor credential safety. Keep raw [cloud-init instance data](https://docs.cloud-init.io/en/latest/explanation/instancedata.html) private. A root metadata query can reveal passwords.

[Ubuntu automatic reboot](https://ubuntu.com/server/docs/how-to/software/automatic-updates/) is configurable. A pending reboot alone does not establish a scheduled interruption. [logind ScheduledShutdown](https://www.freedesktop.org/software/systemd/man/255/org.freedesktop.login1.html) reports a shutdown scheduled through that interface. Check it together with the upgrade timer and reboot policy before planning the uninterrupted run. These signals cannot exclude every source of interruption. No reboot, update, alert removal or credential change was made.
