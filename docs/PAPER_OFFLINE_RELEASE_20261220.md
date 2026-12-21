# December 20 • accepted offline duration and remaining offline checks

## Evidence and decision before implementation

[The server receipt](PAPER_COST_AUDIT_HOST_20261220.json) from helper
8e8c73d582484a9695e18b30924e35ed7b0958d6 reports DURATION_VERIFIED.
The verifier digest matches the committed [cost verifier](../scripts/paper-cost-audit.py).
All 66 charges matched. The independent charge validation took 3.387182
seconds. The single account read took 0.655416 seconds under its original
two-second limit. The original mounted verifier passed and the duration
receipt was rechecked. Keep the original failed follow and earlier
attempts. Use the separate qualification hash in the new receipt.

This establishes one [offline workload](PAPER_DURATION_R3_HOST_20261219.json)
on the pinned two-CPU, 2 GiB runtime with 72/72 decisions, six round trips,
flat accounting and zero failures in 11,600 snapshots. The [diagnostic](PAPER_DURATION_R3_VERIFIER_HOST_20261220.json)
recorded 703 paired reads and 599,846,912 bytes of peak memory headroom.
It does not establish a latency percentile, fast cold interactive reads,
profitability, connected health or release readiness.

The existing [release controller](../scripts/paper-release-gate.py)
proceeds directly from production-image and copied-owner migration checks
to provider observation. The [credential review](PAPER_CONFIGDRIVE_AUTH_HOST_20261218.json)
remains open. A closed market or an invalid date is an unreliable way
to prevent provider access. Waiting for the review would delay two local
checks unnecessarily. A separate second controller would duplicate locks,
verification and receipt handling. Keep the controller and introduce an
explicit offline mode that ends before the provider stage. Reuse existing
receipts only with matching source, helper, image and account identities.
No capacity increase, replacement soak, installation or changes to
account, credentials, scheduler, risk settings or enrollment.

## Bounded decision

Require the retained cost receipt and duration qualification, idle
scheduler or review hold, storage, capacity and maintenance window. Recheck
the stopped duration without permission to qualify it again. Verify the
installed image and its helper files. Rehearse migrations on a separate
copy of the paused PAPER account with authentication disabled. Require
preserved financial history, unchanged original and configuration,
idempotence, publication and independent read-only copy audit. Any failure
stops progression. The existing limits are 90 seconds for the production
container, 180 seconds each for copy and audit, and 1,800 seconds for
the controller. Retain successful and failed evidence. A pass authorizes
no provider use, installation, resume or LIVE operation.

[systemd 255](https://www.freedesktop.org/software/systemd/man/255/systemd-run.html)
describes service startup as asynchronous. Type=exec confirms execution
started. The final receipt requires reading and checking the saved evidence.
[Docker bind mounts](https://docs.docker.com/engine/storage/bind-mounts/)
support read-only access to the original directory.
[Docker network isolation](https://docs.docker.com/engine/network/drivers/none/)
leaves only loopback. Keep existing container inspection, owner lease,
source identity, copied-state and verifier checks.

## Implementation and review

The implementing agent reviewed the controller, the migration worker and
their tests. The pinned helper accepts the original stopped result and
matching qualification digest. It records one reservation alongside the
duration evidence without replacing any prior receipt. Release the lock
after saving the reservation and before starting systemd. Otherwise the
worker could fail to acquire the same nonblocking lock. If launching is
interrupted, inspect the existing reservation. Never start a second job
automatically. Check for a terminal save again if the service exits while
polling.

The offline worker rejects a session date or provider receipt. It checks
the helper and image against the series before starting the copy. Inspect
the new migration container before starting it, including the read-only
original owner mount, image, command, resource and network settings.
Reject a previous start or restart. Recheck the duration, production
image, source identity and audited copy on completion and on reconnect.
No new qualification, release bundle, provider stage or install handoff
can be issued by this mode.

The fixed runtime inputs matched across 367 files in the helper and
qualified release. No application, dependency, build or example file
changed. On Python 3.12 the final selected regressions passed 455/455
with warnings treated as errors. These cover controller launch and
reconnect, altered proof and source, stage ordering, isolation, cleanup,
image receipts, cost reconciliation, stopped verification, follow and
harness checks. The tests simulate systemd and Docker. One additional
isolated import test was deselected because the complete installed
application and dependencies were unavailable. The host-only migration
tests are separate from the application fixtures. The actual installed
image, CLI consumers, native migration and audit of the host account
copy remain untested on this release until the operator returns evidence.
