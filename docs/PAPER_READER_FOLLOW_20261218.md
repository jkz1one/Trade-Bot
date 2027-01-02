# December 18 • host reader comparison and next offline proof

## Decision before changing the controller

The operator ran comparison helper `c753b9d` on the [retained display](PAPER_DURATION_R2_READER_HOST_20261218.json)
from [R2](PAPER_DURATION_R2_HOST_20261218.json). The [ten responses](PAPER_READER_CONTENTION_HOST_20261218.json)
meet the [decision criterion](PAPER_READER_CONTENTION_20261218.md).
At 100% synthetic duty, both shared requests hit SQLite interruption at
`app/mixed/dashboard_projection.py` line 94. Each spent about 2.405 seconds
waiting and working, with only 0.058–0.062 seconds of reader CPU. The two
split requests verified in 0.784 and 0.685 seconds. All four half-duty
requests and both idle controls verified. This identifies a reproducible
failure mode on the same data. It cannot establish the exception during
the original failure or give a reliability estimate.

Use the separate reader already checked [locally](PAPER_READER_CONTENTION_LOCAL_20261218.json).
Retain candidate `txlcy3pb`, runtime `0126433`, image `ac2738fce3ec`, two
CPUs, 2 GiB, original observer deadlines, accounting, recovery, entry and
risk checks. Repeating the unchanged R2 workload leaves the demonstrated
contention in place. Adding host capacity cannot remove contention for
one interpreter. The new process costs startup time and resident memory
within the same worker limits. Revalidating the existing candidate saves
about 84 minutes of repeated bounded work. Reuse the controller's maintenance
checks, capacity forecasts and stopped proof verifier. No new scheduler.

Allow a single offline successor to the stopped R2 dashboard failure.
Retain the changed observer and fresh reporting together. Require a verified
390-second probe, both round trips, current running proof, stopped flat
audit and evidence of distinct reader and owner processes, matching read
counts and reader shutdown. Only then can the controller start the matching
21,480-second continuous workload from zero. Recheck process evidence at
completion and on subsequent proof reads. An unexpected outcome stops
the sequence. Preserve both failed attempts. No provider, deployment,
daily resumption, risk change or LIVE operation follows from this test.

[Python 3.12 flock](https://docs.python.org/3.12/library/fcntl.html#fcntl.flock)
and [Linux flock(2)](https://man7.org/linux/man-pages/man2/flock.2.html)
support nonblocking exclusive locks on the existing controller files.
These locks coordinate cooperating writers. A separate durable directory
claim protects against duplicate requests after a lost service reply.
[Git worktree](https://git-scm.com/docs/git-worktree) permits a detached
checkout of the pinned helper independent of the deployed checkout.
[Ubuntu 24.04 systemd-run](https://manpages.ubuntu.com/manpages/noble/man1/systemd-run.1.html)
can create a transient timer with a relative activation delay. A scheduled
receipt only acknowledges the timer. The worker must recheck maintenance
and retained evidence at activation.

## Implementation and review

The [controller](../scripts/paper-follow.py) checks the prior reporting
digest supplied with the R2 status. It matches the selected R2 receipt,
uses the [stopped diagnostic](../scripts/paper-dashboard-check.py) on the
original worker, verifies the candidate and old reporting links and binds
both old runs to the new reservation. The new source is retained with the
reservation. Activation, duration handoff and offline status recheck the
earlier evidence. Duplicate requests return the same reservation. A failed
activation consumes it. The controller exposes only filtered application
frames for the new reader and observer failures.

The implementing agent reviewed the diff for launch races, changed evidence,
stage order, failure handling, process cleanup, accounting, cost and scope.
Only the follower changes in executable scripts since the comparison helper.
The application, all six overlay files and two-second observers are unchanged.
Both new stages still use the existing stopped verifier. The additional
reader check rejects missing or duplicate process identity, incomplete counts,
bad timings, failed reads or an unreaped reader. A short test cannot predict
the cost of scanning the full display later in the session.

Local installed Python 3.12.16 passed 1,176 of 1,176 selected cases across
21 modules, including [the launch and handoff tests](../tests/test_paper_follow_host.py).
The focused selections overlap. Tests cover lost replies, delayed activation,
prior writers and proof changes, missing shutdown, refusing duration on failed
reporting, refusing promotion on failed duration and status revalidation.

A detached Git rehearsal used the recorded runtime, candidate helper, original
follow and R2 revisions. With disposable evidence paths and simulated Docker,
timer, prior seal and service responses, it preserved the earlier receipts,
recognized one launch after a lost reply and rechecked the retained R3 source
after removal of the temporary worktree. Both prepared overlays matched all
six file hashes and the effective input digest from the local 390-second run.
The new controller accepted that run's actual stopped reader measurements.
The host still has to establish the real receipts, service, cgroup margins,
reporting and uninterrupted duration. No connected operation was exercised.
