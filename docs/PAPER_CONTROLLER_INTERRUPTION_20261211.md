# Interrupted candidate: diagnosis and bounded repair

The current objective is one complete, reproducible PAPER session. Component
checks are evidence toward that outcome, not a substitute for delivery.

## Observed failure and uncertainty

The [operator evidence](PAPER_CONTROLLER_INTERRUPTION_HOST_20261210.json) binds
runtime `e88cb0623529d3f106744de66681f5a852e833fa` to image
`sha256:905a55cccd0b23936a87c62c35c611f2e450686f653da120839082e9e5f77334`.
Preparation finished successfully in 619.66 seconds. The controller then received
SIGTERM while waiting for CALL trading, before its 720-second phase deadline.
It stopped its owned worker. The journal shows containerd starting and the
candidate service stopping/starting in the same interval. The second controller
invocation refused replay. The original run remains failed and unqualified.

The restart requester is unknown. Ubuntu 24.04 package-maintenance restarts are
a plausible mechanism, not an established cause. More timeout allowance would
not address this observed signal. Neither successful preparation nor the absence
of OOM establishes that the interrupted trading phase would have passed.

## Decision and code changes

Keep the finite qualification job fail-closed. A resumable orchestration engine
would need durable launch intent, orphan detection, elapsed-deadline preservation
and new accounting for discontinuous evidence. Adding that machinery cannot make
an interrupted continuous-duration run valid. Increasing capacity does not address
the observed service interruption. The bounded repair therefore preserves the
existing no-replay behavior and targets loss of diagnostic evidence:

- Candidate, preflight, provider and release controllers record `INTERRUPTED`, the
  actual TERM/INT signal, timestamp and unknown initiator separately from a workload
  failure. The original cause is saved before potentially failing Docker cleanup.
- Repeated TERM/INT requests cannot interrupt that cleanup or replace the first
  cause. Existing systemd stop bounds and SIGKILL remain effective; handlers are
  restored on exit, including nested provider execution.
- Candidate launch acknowledgment loss returns `LAUNCH_UNCONFIRMED` and the retained
  status command. It never overwrites an already-running worker receipt or retries.
- Candidate and preflight status preserve the controller receipt when Docker child
  inspection fails. Unavailable child evidence remains explicitly unavailable.
- Transient jobs explicitly use `Restart=no`. This documents the intended policy;
  it does **not** prevent an external `systemctl restart` or maintenance restart.
- The installed-system runner now includes the candidate, preflight, recovery,
  activity, image, migration, provider and release-gate suites. Previously these
  were checked separately and were absent from that integrated suite list.

No application/dependency bytes, native trading deadlines, test workloads or risk
controls change. Reuse the already-built runtime image after the host interruption
cause is resolved; a new helper receipt identifies these controller changes.
No failed receipt is upgraded to a pass and no production service is activated.

## Acceptance and stop conditions

The local decision is whether the controllers retain the correct first failure,
perform only owned cleanup, restore signal handling, avoid duplicate work after
restart, and preserve an executing receipt after launch-response loss. Tests send
actual process TERM/INT signals while using isolated filesystem state and fake
Docker/systemd operations. These are controller semantics tests, not a real
systemd/Docker or market-service demonstration. Installed tests also verify all
346 application files and 60 runtime pins against the selected runtime manifest.
The [validation record](PAPER_CONTROLLER_REPAIR_VALIDATION_20261211.json) retains
both attempts: 394 of 401 installed checks initially passed; seven daily-controller
checks failed because the harness lacked their required root context. Only those
seven and the final changed controllers were rerun in an isolated root user
namespace: 193 passed, none failed/skipped. All seven original failures passed
there. Earlier passing native-session checks were not repeated. This includes
the session/cutoff, image/migration/provider gates and continuous synthetic
controller integrations; it is still not a host qualification result.

Before another long host attempt, identify the external restart trigger and
verify a narrow mitigation with a short disposable service check. No blanket
disabling of updates, silent replay, new account, increased timeout or rebuild is
authorized by this repair. If the cause remains unknown, retain that blocker.
Then qualify the fixed image through the existing lifecycle, activity, duration,
production-image, copy-migration and authentic-input gates. A connected PAPER
session and economic evaluation remain separate pending deliverables.

## References used

- [Python 3.12 signal behavior](https://docs.python.org/3.12/library/signal.html):
  custom handlers raise in the main Python thread; SIGINT normally maps to
  `KeyboardInterrupt`. Our old SIGTERM handler also raised that exception, so
  the exception name did not identify a keyboard action.
- [systemd 255 service behavior](https://www.freedesktop.org/software/systemd/man/255/systemd.service.html):
  service stopping invokes termination and cleanup; `Restart=` controls automatic
  exit-triggered restart, not an external explicit restart. This is the Noble-era
  reference, not a claim that the host's current package version was inspected.
- [Ubuntu's 24.04 needrestart change](https://discourse.ubuntu.com/t/needrestart-changes-in-ubuntu-24-04-service-restarts/44671):
  affected services may restart after APT transactions; narrowly scoped overrides
  are available. This explains a hypothesis only. The supplied excerpt does not
  prove that needrestart initiated this incident, and no override was installed.
