# PAPER resource contract — November 29, 2026

## Evidence, decision and limits

The operator approved the proposed 2-vCPU/4-GiB host change within a $35/month
Droplet limit, excluding backups/tax. At the time of this implementation the host
inventory was one CPU, about 2 GiB RAM and three existing services. The subsequent
[November 30 operator output](PAPER_HOST_RESIZE_20261130.json) confirms 2 CPUs,
3.8 GiB total/3.1 GiB available RAM and the original installed release/review hold.
The future worker allowance is 2 vCPU/2 GiB; the installed release and its limits
are untouched. Maintenance instructions are only in [PAPER_NEXT_SESSION.md](PAPER_NEXT_SESSION.md).

Earlier OOM/limit-pressure incidents support more capacity. The latest entry
failure had no recorded memory-limit event; additional memory is not evidence of
an entry repair. Serial history hashing, representative workload and artifact
promotion remain open in the [engineering review](ENGINEERING_REVIEW_20261129.md).

Hypothesis for this change: one declared resource contract can reach launch,
actual container verification, the harness's own RSS ceiling and saved evidence
without silently keeping the old 1-GiB limit. A mismatch must prevent qualification.
This is a configuration/integrity change, not a performance experiment.

## Implementation

`scripts/paper-resources.py` defines two exact, versioned contracts:

| Profile | CPU allowance | RAM ceiling | RAM + swap ceiling | PIDs |
| --- | --- | --- | --- | --- |
| `baseline-1cpu-1g-v1` | 1 | 1 GiB | 1 GiB | 128 |
| `paper-2cpu-2g-v1` | 2 | 2 GiB | 2 GiB | 128 |

Docker documents `--memory-swap` as the combined allowance; setting it equal to
`--memory` prevents container swap use. `--cpus` limits available CPU usage; it
does not reserve CPUs or guarantee latency. These are capacity controls, separate
from bankroll, model-spending, risk and original quote/plan deadlines.
[Docker resource constraints](https://docs.docker.com/engine/containers/resource_constraints/).

The new profile requires at least two CPUs in the launcher's affinity, 3 GiB
reported host RAM and 2.5 GiB currently available RAM. The total-memory threshold
accommodates the RAM Linux exposes on a nominal 4-GiB VM; the availability check
leaves at least 512 MiB beyond the worker ceiling. This is a conservative preflight,
not a reservation or a claim that all future concurrent workloads fit.
Linux describes `MemAvailable` as an estimate for new applications without swap;
Python's affinity API reports the calling thread's allowed CPUs, not guaranteed
CPU service. These are preflight observations, not a latency measurement.
[Linux 6.8 meminfo](https://docs.kernel.org/6.8/filesystems/proc.html#meminfo),
[Python 3.12 affinity](https://docs.python.org/3.12/library/os.html#os.sched_getaffinity).

- Offline host launch requires both a qualification profile and a resource profile.
  It checks capacity before build and again immediately before container creation.
  Container flags, harness CPU/memory arguments and v2 receipts bind the same limits.
- The fixture's sampled aggregate process-RSS ceiling is now explicitly passed
  through the isolated child bootstrap; Docker separately accounts/enforces cgroup
  memory, including file/tmpfs charges. These are different observations.
- The connected full worker uses the new contract in review and apply, rechecks
  headroom, and inspects actual Docker CPU/RAM/swap/PID limits after launch. A
  mismatch stops only the just-created worker and retains its evidence. Auxiliary
  read/enrollment containers keep their previous memory allowance.
- Publisher replay preserves the retained source's resource contract instead of
  silently reverting new 2-GiB evidence to a 1-GiB replay. It checks host capacity
  before creating replay evidence or a container and keeps the original image,
  read-only source mount and timeout cleanup boundary.
- Old absent-version/v1 host receipts retain their original 1-CPU/1-GiB meaning.
  New v2 receipts must agree with Docker inspection and child summary/progress.
  A new checker is a two-file bundle (`check.py` plus `paper-resources.py`) copied
  into its evidence directory. It works without the candidate checkout/app.
  This version is not a standalone stdin script; old pinned standalone readers
  and existing saved checkers are unchanged.
- New host `duration` starts fail before build or state creation with
  `DURATION_PROMOTION_GATE_NOT_IMPLEMENTED`. This closes premature long launches;
  it is a temporary block, not the completed artifact-promotion mechanism. Historical
  duration evidence remains readable. Entry/entry-repeat remain diagnostic profiles,
  not proof of the representative repeated lifecycle still required.

The simpler alternative, editing Docker's RAM flag alone, would leave the harness
at 1 GiB and let receipts misdescribe the run. Auto-selecting limits from available
hardware would also change the experiment implicitly. The explicit small shared
contract avoids both without a generic resource-management service.

## Verification and separate diff review

Verification uses the existing noneditable Python environment and the affected
test files: `test_paper_resources.py`, `test_paper_soak_host.py`, `test_paper_soak.py`
and `test_session_host.py`, plus `test_paper_publisher_replay.py` for its shared
resource-contract integration. It covers capacity loss between review/build and launch,
resource mismatches, interrupted launches, historical receipts, copied checkers,
actual isolated child argument/affinity transport, and connected review/apply guards.
The child transport check uses a small stub; it does not run a trading workload.

The initial unprivileged invocation exposed 36 root-ownership test-environment
failures (227 passed, one skipped). Production root/ownership checks were preserved.
The suite then ran in an isolated user namespace mapping the current user to root;
this does not grant host privileges. The four-file launcher/harness suite passed
**269 checks in 5.05 seconds**. The replay suite passed **22 checks in 6.63 seconds**,
including original and new envelopes, read-only source preservation, capacity
refusal before output creation, and timeout cleanup of only the new replay.
No Docker build, workload, broker/provider call or host inspection is
part of this local verification.

Python parsing, `git diff --check`, changed-document local links and both operator
shell blocks' syntax pass. A disposable command-stub check exercised the actual
shutdown block: existing hold reaches only the shutdown stub; absent hold, pending
launch, active worker and failed status read each prevent shutdown and restore the
timer through its stub. No real service or host was changed by that check. The
retained product-contract section is text-identical to the previous revision.

The implementing assistant separately reviewed the completed diff for propagation,
compatibility, fail-closed validation, new-worker-only cleanup, launch races and
scope. This is not independent human review. The architecture and provider faults
remain open; no passing configuration check establishes trading reliability.

Official resize guidance was checked before preparing the operator procedure:
[DigitalOcean resizing](https://docs.digitalocean.com/products/droplets/how-to/resize/).
The installed scheduler's `tick` and `status` paths were inspected at
`2d538b7f32afa7b6df09e7af0d3534e9e27f71e5` to preserve the existing pause/review hold.
