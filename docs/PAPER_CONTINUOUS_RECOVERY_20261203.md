# Continuous recovery and the existing-account handoff

December 3, 2026. The user authorized completing the remaining work and resuming
daily PAPER. This authorizes the rollout goal; it is not a claim that installation,
account migration, provider checks or resume have already happened.

## Host result received December 3

The [operator-supplied host result](PAPER_RECOVERY_HOST_20261203.json) is
`CONTINUOUS_RECOVERY_PASSED` for the qualified `fa21f7a` image. The worker ran
20:43:01–21:05:08 UTC (3:43–4:05 PM ET), exited 0, and had no restart or OOM.
CALL/crash-after-accept and PUT/lost-ack each completed three paid round trips,
exactly six submissions, zero unresolved orders, preserved entry halt and verified
flat final accounting. All intentional phase exits matched 86, 87 and 0.
The maximum reported cgroup peak was 1,546,031,104 of 2,147,483,648 bytes, with
zero limit/OOM events. Peaks are cumulative across the container's cases.
The child runner's sampled-RSS label does not supersede the enclosing Docker
cgroup observation.

This closes the declared host recovery check. It does not establish full-day
capacity, growing financial history, provider health or strategy economics.
`qualification_ready=false` retains that distinction. The original account and
daily scheduler were not activated. Do not repeat this recovery workload unchanged.
The local results below remain the earlier implementation evidence.

## Observable, decision and scope

The host entry series is complete. Repeating it would not answer whether one
continuously running account can manage successive positions, recover an uncertain
acceptance, preserve a held position across another death and finish its exit.
The older local workload skipped flat idle gaps and manually drove ticks. The new
workload delegates scheduling, polling, publication, decisions and protection to
`app.mixed.connected_runtime.run`, with real elapsed time across process restarts.
Only market/model responses and the two declared venue faults are synthetic.

Both cases completed without changing application code or its 60 runtime pins:

| Case | Deliberate native fault | Total seconds | Sampled tree RSS peak | Final record |
| --- | --- | ---: | ---: | --- |
| CALL | `CRASH_AFTER_ACCEPT` | 641.967 | 560,414,720 bytes | 3 paid entries, 3 exits, 6 submits, verified flat |
| PUT | `LOST_ACK` | 640.633 | 1,039,097,856 bytes | 3 paid entries, 3 exits, 6 submits, verified flat |

Each case uses one retained owner, the original five-minute decision cadence,
112 MiB of explicitly diagnostic padding and two abrupt owner deaths. The first
death follows the third uncertain acceptance; the second follows reconciliation
to the held position. Protection exits it while new entries remain halted. No
replayed submit, cleared halt, forgiven model charge or clock jump is allowed.
Both final independent observer checks verify six fills and flat accounting.
Each case retains two interrupted telemetry writers rather than labelling them
clean. CALL performed 119 publications and 21 report reads; PUT performed 120
publications and 21 report reads. No observed publication/runtime failure or
diagnostic write loss was accepted.

[Retained local results](PAPER_CONTINUOUS_RECOVERY_20261203.json) include the
executed source hashes, phase exits, account checkpoints and writer evidence.
Each case used a separate two-CPU affinity and network namespace. RSS was sampled;
these are not Docker/cgroup capacity, history-growth, latency-percentile,
real-provider or full-day claims. The financial histories end at six portfolio
orders, three model calls and 696/688 execution events respectively. Padding is
not financial history.

## Review and focused checks

The implementing agent separately reviewed scheduling, accounting, concurrency,
cleanup, source preservation and artifact identity. A failure-path review found
that diagnostic patches could unwind before controller shutdown. The final
harness now drains the controller before restoring those patches, retrieves its
exception, preserves a primary observation error and stops promptly on an entry
thread fault. Four targeted error-path checks cover that change. The successful
timing samples above precede this cleanup-only change; they are not falsely
attributed to the final source hash.

The final focused set passed **44 tests**, covering the new failure paths,
actual legacy/already-migrated database copies, source/lease preservation,
corrupt authority, fixed mounts and resources, changed application identity,
incomplete recovery and OOM rejection. One initial test fixture lacked the
required resource receipt version; correcting that fixture produced the final
pass. Ruff and whitespace checks pass. These host-command tests simulate Docker;
no local Docker execution is claimed. Imports were also checked against a clean
archive of `fa21f7a` plus exactly the two declared diagnostic overlays; all 343
installed application files and 60 runtime pins matched.

## Original account and server check

The deployment gap is concrete: the tested fresh owners use the detached timing
store, but the original v1 account is not automatically migrated by installation
or resume. The installer also rejects the retained failed-owner state unless a
specific review path is used. Do not clear its halt or just remove a deployment
gate to advance the screen.

`paper-migration-check.py` holds the stopped owner lease and opens the source
read-only. It uses SQLite backup into new private files, verifies the paired
restore authority, migrates only that copy, compares all retained financial/config
table hashes, checks the expected authority-generation change and migration
idempotence, then exercises publication from the migrated copy. Source identities
are checked again before releasing the lease. Its host wrapper reuses the exact
verified entry-series image, gives it no network or credentials and retains the
result. It records the actual table counts needed for a supported-history decision.
An explicit `--read-auth` adds a separate bounded headless schema/auth check in
that image. That check may refresh OAuth; it does not establish fresh market data.

`paper-recovery-check.py` starts the two continuous cases sequentially in one
detached 2-CPU/2-GiB, no-swap, network-none container with a 30-minute lifetime
bound. It reuses the qualified image without a rebuild. Two individually hashed,
read-only diagnostic files replace/add the lifecycle runner and workload; no
application or dependency file is mounted over. The image application manifest
must match the earlier qualification before either case starts. The saved checker
requires both expected cases, exact isolation, clean process completion, no OOM
and complete final financial evidence. This is a recovery workload result, not
the separate terminal qualification of a clean timing run or permission to deploy.

## Official behavior used

- [SQLite backup API](https://www.sqlite.org/backup.html): incremental backup
  produces a consistent database snapshot. We retain the owner lease across the
  paired copies and independently verify the journal/authority binding afterward.
- [SQLite attached transactions](https://www.sqlite.org/lang_attach.html):
  multi-database atomicity requires a disk-backed main database and non-WAL mode.
  The existing migration retains its DELETE/FULL attached transaction; no WAL or
  filesystem copy is substituted for that atomic change.
- [Python 3.12 tasks](https://docs.python.org/3.12/library/asyncio-task.html):
  coroutine cleanup belongs in `finally`, and cancellation/completion must be
  awaited. The diagnostic patch lifetime encloses the controller's drain.
- [Docker bind mounts](https://docs.docker.com/engine/storage/bind-mounts/):
  mounts obscure image paths and are writable by default. Diagnostic overlays are
  explicitly limited and read-only, hashed separately from the image, and checked
  in `docker inspect`; the original account copy test has its own read-only mount.

## Still required

Operator results for actual-account migration/history, current provider read
access and the continuous workload in the qualified Docker image are pending.
Supported financial-history capacity, endurance promotion, original-account
migration/installation and the exact reviewed daily resume remain unfinished.
The deployed daily session is still the stopped historical session until a host
result proves otherwise. Strategy economics and full connected-day acceptance
remain distinct from resuming a controlled PAPER test. Current commands live only
in [PAPER_NEXT_SESSION.md](PAPER_NEXT_SESSION.md).
