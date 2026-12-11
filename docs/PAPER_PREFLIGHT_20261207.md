# Pinned image and input/recovery handoff

December 7 New York, 2026. Base: `f72f52ae2c429e6589039fa8c18c3ddf5d34ae5f`.
This implements the next host handoff under [DELIVERY_PLAN.md](DELIVERY_PLAN.md).
The only operator procedure remains [PAPER_NEXT_SESSION.md](PAPER_NEXT_SESSION.md).

## Problem and decision

The local retained-history CALL/PUT proofs passed on the checkpoint storage
profile, but the host recovery wrapper did not pass that profile to the workload.
Its old success could therefore not attest the new protocol. Authentic DEGEN
inputs also remained unobserved. Starting another candidate sequence unchanged
would spend time on a different storage path and would not resolve provider
feasibility. Docker and server credentials are unavailable in this workspace.

Use the existing build, calendar, provider-read, recovery and isolation mechanisms
in one detached preflight. Build one committed production image (or explicitly
reuse the exact same-release image); stop at the first unavailable prerequisite.
The calendar check precedes provider reads. The short provider check precedes the
expensive host lifecycle. Recovery uses `row-checkpoint-v1` explicitly and performs
full stopped integrity verification before accepting each case.

The alternative of immediately implementing/running endurance would still lack
current input and host-image evidence. A new transport or replacement runtime is
unnecessary: the existing components already expose the required operations.
This handoff does not change the approved sequence, enrolled account or strategy.

## Execution and evidence

`scripts/paper-preflight.py start` retains a detached source worktree and receipt
under `/var/lib/trade-bot-paper-soak`, then starts a bounded systemd service.
Disconnecting the operator's terminal does not own its lifetime. A lost launch
acknowledgement returns `LAUNCH_UNCONFIRMED` and the exact status command, preserving
any executing worker's checkpoint rather than retrying or declaring it stopped.
A global preflight lock prevents concurrent workers; the existing build/provider
locks and idle/review-hold checks are retained.

| Stage | Work and limit |
| --- | --- |
| Build/verify | One immutable production image from committed allowlisted files; existing 1,200-second build bound. Verify image labels, release and exact source/dependency inputs. No installed checkout movement or tag promotion. |
| Window | Credential-free, network-disabled container uses the application's XNYS calendar and requires the target regular session plus its first completed five-minute bar. Existing auxiliary resource profile, 45-second command bound. |
| Catalog | Existing read-only session-capture workflow; unique retained evidence, original contract identities and timestamps. Existing 210-second bound. OAuth refresh remains confined to the existing read-auth directory. |
| Inputs | Existing bounded native DEGEN diagnostic: at most three samples, original read plan and freshness rules. Existing 240-second host bound. Configuration/catalog mounts are read-only; no owner or model files. |
| Loaded recovery | Same image, explicit retained-history and checkpoint profiles, no credentials/network, 2 CPU/2 GiB with no swap. CALL and PUT run sequentially. Existing 900/720/75/90-second phase budgets and 3,900-second worker bound remain. No extra fresh-account entry series. |

The 6,300-second outer service ceiling covers the sum of existing stages plus
launch/cleanup. It is not an extended trading or quote deadline. `KillMode=mixed`
lets the controller handle SIGTERM and clean up its owned container, with a
60-second service stop bound. Catalog, calendar and input readers have unique
container names and explicit cleanup on command timeout. The catalog path now
also closes this previously missing cleanup case.

The catalog, input and recovery results are retained separately. Hashes bind the
provider's original artifacts, configuration/schema files, stage reports and
image/source identity. Status rechecks those bindings and the stopped recovery
evidence; an old controller success flag is insufficient. No OAuth/model secrets
are copied into the receipt. Failures expose fixed statuses and exception classes.

The recovery wrapper passes the storage profile through the manifest and both
workload calls. Each completed checkpoint case reopens its journal/authority pair
read-only, verifies all rows through the native restore code, and records unchanged
source hashes. Later status checks compare the actual files to those hashes.
Missing, changed, legacy-profile or unverified pairs cannot inherit this pass.
Legacy receipts remain distinguishable and retain their existing behavior.

`PREFLIGHT_PASSED` means that three input samples were observed at their recorded
times and the specified host image then passed the finite synthetic lifecycle.
Those earlier samples are not fresh quotes for a later trading decision. It does
not establish sustained input coverage, strategy economics or a full session.
`trading_ready=false`, `connected_health=UNVERIFIED`, `full_release_qualified=false`
and `live_enabled=false` remain explicit. Duration/full-release gate refusals,
original account, timer, review hold, bankroll and model/risk limits remain.

## Validation and review

[Retained validation](PAPER_PREFLIGHT_VALIDATION_20261207.json): 245 installed-code
checks pass in 12.04 seconds, with no skips. The 346 application files and 60
runtime pins match the previously proved application manifest:
`81217e2f2cba64bff1ce9abb03c9a086052c24aa376c6e1baf304803e70a13da`.
Application/runtime code is unchanged, so the prior local loaded lifecycle evidence
is reused. The new host scripts and fixtures have their own artifact-input hash.

Coverage includes profile propagation through launch and worker, actual SQLite
cold verification and rejection of changed rows/authority, post-pass source changes,
early stop on unavailable inputs, exact-image reuse, no replay, altered config or
stage evidence, lost launch acknowledgements, cancellation/owned-worker cleanup,
calendar isolation, catalog timeout cleanup and preservation of original accounts.
Existing candidate, image and release checks pass, including refusal of full-release
deployment. The unchanged duration refusal also remains in force.
An additional local calendar-bootstrap smoke check uses the installed application
without provider access. None of these local checks executes Docker or proves
server ownership, cgroup enforcement, disk latency or provider availability.

The first test iteration misplaced an existing mount assertion inside the new
timeout test (103 passes, then one NameError); the assertion was restored to its
original test before the passing runs. The earlier 143- and 243-check selections
are superseded by the final selection, not added to its denominator.

Review is by the implementing agent. It covers artifact/configuration identity,
process lifetime, no-replay behavior, isolation, source preservation, accounting
proof, reporting and cleanup. No independent human audit is claimed.

## Primary behavior references

- [Docker run](https://docs.docker.com/engine/containers/run/): containers are
  daemon-managed processes with explicit image, network and mount configuration.
  A client command timeout alone is not container cleanup; the wrappers remove
  their uniquely named reader containers explicitly.
- [Docker resources](https://docs.docker.com/engine/containers/resource_constraints/):
  `--cpus` is a quota rather than reserved hardware; equal positive memory and
  memory-swap limits disable swap. Local CPU affinity/RSS evidence does not replace
  these cgroup/host checks.
- [systemd-run](https://www.freedesktop.org/software/systemd/man/latest/systemd-run.html):
  transient services are detached from the caller; `Type=exec` confirms execution
  rather than only a successful fork. Environment expansion is disabled.
- [systemd kill behavior](https://www.freedesktop.org/software/systemd/man/latest/systemd.kill.html):
  mixed mode sends SIGTERM to the main process and subsequent SIGKILL to remaining
  unit processes. Docker containers still need the explicit owned-container cleanup.

The host's actual Docker/systemd execution remains to be observed. No new dependency,
package update, deployment, original-account migration or live activation is included.
