# PAPER release gates and production helper binding

December 7 New York, 2026. This implements step 3 of the existing
[delivery plan](DELIVERY_PLAN.md). It does not change the plan, trading strategy,
application package, immutable runtime image, entry deadlines, account enrollment
or spending limits. The [operator page](PAPER_NEXT_SESSION.md) remains the only
current host procedure.

## Observable and decision

The completed host candidate and reporting check use runtime `fd36022` and image
`sha256:63a3e75613b56c17896b6b623b7b2c97e63aa17f07d19877028ad25f2e188096`.
The [duration job has started](PAPER_DURATION_HOST_START_20261207.json); its final
result has not been supplied. Inspection found three concrete release gaps:

1. The old installer switched the checkout to the runtime commit, discarding the
   subsequently repaired reporting/daily helpers.
2. Retained-account migration enabled detached telemetry only. The passed
   workload also requires packet storage and row checkpoints.
3. Existing preflight rebuilt/repeated recovery and retained only the summary
   input report in its outer hash chain, not every raw sample.

Rebuilding the application would invalidate the passed image without fixing an
application defect. Repeating recovery would not test these handoff gaps. The
targeted repair keeps the image, pins the production helpers separately, migrates
an account copy through the exact storage profile and verifies authentic inputs
independently. Hardware changes have no demonstrated role in these defects.

## Gate contract

`paper-release-gate.py` retains its helper/runtime source and a bounded detached
controller. It refuses to overlap the running duration job. It never builds an
image, runs a replacement lifecycle, changes the original account, installs a
release or resumes the scheduler.

| Gate | Required evidence |
| --- | --- |
| Existing lifecycle and reporting | Same-image candidate and reporting receipts, independently rechecked through the duration prerequisite contract. |
| Duration | Stopped successful 21,480-second workload, six scheduled round trips on one owner, exact flat accounting, resource evidence and independent terminal proof. Only an already stopped, unsealed run can receive its missing terminal verification. |
| Production image and helpers | Exact image metadata, installed application bytes and runtime dependency pins; isolated production imports/CLI consumers; unchanged application/build/dependency inputs and all helper script hashes. |
| Original-account migration copy | Read-only original owner; telemetry, packet and row-checkpoint migrations on its copy; logical financial rows and exact resolved input payloads, archived timing rows, configuration and authority preserved; idempotence with unchanged files. |
| Authentic inputs | Original target-session catalog plus three bounded DEGEN samples for SPY and QQQ, original source/receive/check clocks, native plan/schema/identity checks and same-image offline replay of all retained raw samples. |
| Model authentication | The existing enrolled model and staged key, validated against the native configuration bundle; one bounded metadata request to the native pinned API origin, no retries or generated tokens. Exact returned model identity required. Structured-response capability remains unverified. |

A closed market stops before provider calls. Completed image/migration evidence
can be supplied to a subsequent run; only the session-specific provider check is
repeated. A changed or failed receipt never becomes a pass through reuse.

`PAPER_RELEASE_GATES_PASSED` means a matching paused installation can be reviewed.
It is deliberately separate from full connected-release acceptance. Current
provider diagnostic recency is rechecked before installation; an old historical
pass is never a current quote/admission lease. Scope/Swing enrollment is preserved;
DEGEN input evidence does not qualify those strategies.

## Installation and interruption

The installation checkout uses the validated helper commit. Daily configuration
records both that helper and the original runtime release/image. Host subprocesses
receive a paired runtime/image pin; imported application code still comes from
the immutable installed image. Runtime/application or helper changes invalidate
the binding. The split installer requires the aggregate receipt and a durable
pause; an image smoke alone cannot bypass the release gates.
The older installer can only reinstall its exact existing helper/image; it can
no longer build or install an unqualified replacement. A durable activation
marker blocks both resume and scheduler work during the handoff, including if
the ordinary pause is removed. Exact-worker stop remains available.

The original owner is migrated only by the separate, explicitly invoked paused
installation workflow. Its exact source must still match the rehearsal. A durable
backup and exclusive owner lease precede the first migration. Each storage stage
has an atomic commit, but the three-stage sequence is not one transaction. Any
uncertain or partial commit retains compatible code, backup and pause for review;
the controller never automatically restores financial state or downgrades code.
One independent native audit seals the copied and original file identities.
Subsequent status/install checks rehash those files and inspect the stopped
containers without launching another audit worker. Missing or changed proof is
rejected; it never silently triggers a replacement successful result.

## Dependency behavior checked

- [Python 3.12 isolated mode](https://docs.python.org/3.12/using/cmdline.html#cmdoption-I)
  excludes the script/current directory and user site from application imports
  and ignores `PYTHON*` environment overrides. The smoke also checks installed
  file bytes and absence of fixture dependencies; `-I` alone is not that proof.
- [Docker runtime options](https://docs.docker.com/engine/containers/run/) allow
  command, UID and filesystem settings to override image defaults. Checks bind
  both image metadata and the actual diagnostic container contract. The smoke
  uses the connected host's UID 0, network disabled and read-only mounts; it does
  not claim the default UID 10001 has been exercised against a real publication.
- [Python 3.12 subprocess timeouts](https://docs.python.org/3.12/library/subprocess.html#subprocess.run)
  terminate/wait for the invoked client, which does not prove Docker children
  stopped. Cleanup names only the diagnostic's own container; production workers
  are never stopped as cleanup.
- The installed OpenAI SDK pinned by [runtime requirements](../requirements-runtime.lock)
  implements `models.retrieve` as an authenticated GET to `/models/{model}`.
  Local inspection of that method and the [native judgment worker](../app/options/judgment_worker.py)
  informed the metadata-only probe: exact enrolled model, fixed native API origin,
  zero retries and a bounded timeout. It does not exercise Responses or create a
  model-generated decision, and those capabilities remain explicitly unverified.
- [SQLite attached-database commit](https://www.sqlite.org/atomiccommit.html#_multi_file_commit)
  provides atomicity inside one rollback-mode transaction. Each migration uses
  its existing DELETE/FULL protocol; it does not make three separate commits one.
  [SQLite backup](https://www.sqlite.org/backup.html) copies one database at a time,
  so the owner lease spans copies and verification. Physical backup headers may
  differ; original-byte identity and copied logical financial equality are checked
  separately.

## Evidence limits

Local installed-package checks and code review are reported in
[validation](PAPER_RELEASE_GATES_VALIDATION_20261207.json): 557 integrated checks,
followed by 126 affected checks after the activation-clear durability fix. Counts
overlap and are not summed. Separate agent reviews found and corrected the
ancestry, scope-binding, multi-stage source-change and activation races; this is
automated engineering review, not a human audit. These checks cannot certify the
server image, original account, credentials or authentic provider responses.
No Docker engine or direct operator-server access is available in the coding
workspace. Actual duration, image, migration and provider results remain pending.
No PAPER deployment, daily resume, account change or live operation has occurred.

After the paused handoff, the delivery plan still requires authentic connected
operation, fresh-input and scheduled-decision coverage, actual PAPER entry/exit
records, recovery and journal reconciliation. Strategy economics, a separate $200
PAPER cohort and explicitly activated live pilot remain later work.
