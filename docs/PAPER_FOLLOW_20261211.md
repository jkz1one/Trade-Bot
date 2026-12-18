# PAPER qualification handoff review

December 11, 2026, New York. Helper `c26cb4a6b0814fceb8e57be9ec3e9e3c7c638a57`.
The [operator page](PAPER_NEXT_SESSION.md) remains the only current procedure.

## Why this change

On December 8 the old six-hour job stopped after roughly 65 minutes. The
[release attempt](PAPER_DURATION_FAILURE_HOST_20261209.json) did not discover the
failed prerequisite until the next day. A separate interruption affected the
replacement candidate. That candidate's [maintenance repair](PAPER_MAINTENANCE_REPAIR_20261211.md)
has now passed on the host. [New host evidence](PAPER_MAINTENANCE_PASS_HOST_20261211.json)
shows a distinct pinned candidate start, with all downstream results still unknown.

Examining the next transition exposed a separate acceptance defect. A generic
one-trip reporting receipt could satisfy the old prerequisite, and the long
worker could select reporting files that differed from the short proof. Seven
negative test cases reproduced the missing profile and harness checks. An extra
case covers the native two-trip requirement. The old reporting receipt remains
valid for its original workload. It cannot authorize the new workload.

Manual sequencing leaves hours between launch and failure discovery. A single
independent observer can reuse the three bounded proofs and drive the existing
gates. Changing capacity, strategy, account state or entry deadlines would not
correct these evidence gaps. No application, dependency or container build
inputs in the pinned runtime are replaced. Six allowlisted files are overlaid
read-only for both scheduled activity tests.

## Behavior and failure boundaries

- A canonical per-candidate directory provides one reservation. The observer
  retains its own clean checkout and records identities, phase, timestamps and
  evidence paths. It only reads the existing candidate. The three stage results
  must still verify on the same pinned runtime with row checkpoints.
- The short activity proof requires two round trips on one owner. The duration
  gate compares the full reporting harness descriptor before creating a worker
  and again at verification. Its six scheduled trades, complete decision coverage,
  resource evidence, stopped audit and flat accounting requirements remain intact.
  Existing workers keep their own limits. Each stopped verifier runs once.
- The observer has a 32,580-second outer bound covering candidate observation,
  the two soaks, transition overhead and the separate 1,800-second release gate.
  Unexpected failure stops advancement. Only an isolated, identity-checked soak
  created by this observer can be stopped by its cleanup. A failed Docker launch
  can print its evidence path to the retained controller log before returning.
- The [paused release gate](PAPER_RELEASE_GATES_20261207.md) independently checks
  duration, the production image and migration on a copy. A closed window
  consumes no provider calls. Only a verified window-only deferral with the
  three offline passes can schedule one session check. Other failures do not
  schedule it. The timed callback consumes its reservation before dispatch,
  checks receipt and helper bindings again, and passes the existing offline
  evidence for independent revalidation. A missing timer is reported. Uncertain
  launches are never automatically repeated.
- The target date is supplied by the operator. The installed XNYS calendar and
  native first-bar rule are enforced at runtime. Authentic coverage remains
  limited to DEGEN SPY/QQQ input samples, their replay and enrolled-model metadata.
  Freshness, generated decisions, sustained operation and performance require
  their own evidence. No order, deployment, account reset or daily resume is
  authorized by this controller.

## Checks and limits

[Validation data](PAPER_FOLLOW_VALIDATION_20261211.json) includes hashes, test
counts, the short simulation and the separate stopped verifier. The final
affected regression passed 691/691. An earlier overlapping 639-check pass
includes the accelerated six-round-trip session and cold reopen. The counts
are separate and must not be summed. A temporary real Git worktree exercise
verified candidate/helper retention and one submission across two starts.
Docker and systemd launch calls were simulated.

One local 335-second run in a loopback-only network namespace used the
noneditable installed application with 346 matching files and 60 pinned
dependencies. Both scheduled entries and exits filled. The owner finished
flat with two of two decisions, 305 snapshots and zero snapshot failures.
A separate process confirmed the stopped files and original activity.
The six overlay files match the committed helper. Local placeholder IDs,
sampled memory and CPython 3.12.16 do not establish target image or cgroup
acceptance. The production-only import child passed all seven CLI checks
locally against the committed helper without fixture imports.

The initial local comparison mixed the narrower lifecycle and complete build
digests and stopped before launching. Both were then verified against their
individual file lists. A private D-Bus check could not open its test socket.
Local systemd 257 parsed the calendar and verified equivalent unit definitions.
The actual transient launch still requires the target systemd manager.
The implementing agent reviewed the diff with a separate automated review of
the handoff and cleanup. No independent human audit is claimed.

## Dependency behavior

- The [systemd 255 runner](https://www.freedesktop.org/software/systemd/man/255/systemd-run.html)
  starts a transient service separately from the caller. With a calendar option
  the timer starts first. Acknowledgment therefore cannot prove a worker pass.
  The [calendar syntax](https://www.freedesktop.org/software/systemd/man/255/systemd.time.html)
  permits an explicit IANA zone. The dated timer is transient and lost at reboot.
- Python 3.12 [flock](https://docs.python.org/3.12/library/fcntl.html#fcntl.flock)
  with exclusive nonblocking acquisition prevents concurrent execution while
  the persisted receipt guards against later replay. Elapsed deadlines use
  [monotonic time](https://docs.python.org/3.12/library/time.html#time.monotonic)
  so clock corrections do not extend observation.
- The [NYSE calendar](https://www.nyse.com/trade/hours-calendars) and installed
  XNYS window agree on the selected December 14 session. The test rejects
  Saturday and 09:34:59 Eastern Monday and admits 10:05 Eastern Monday.
  The target still checks its actual clock and native inputs.
