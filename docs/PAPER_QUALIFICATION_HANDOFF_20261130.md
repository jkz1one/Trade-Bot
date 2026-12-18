# Offline qualification handoff — November 30, 2026

Base: `d5f64b2da67bd7e7a219a86467878b1f88e65fa1`. This is candidate source work,
reviewed by the implementing assistant, not independent certification or a host
deployment. [Retained check results](PAPER_QUALIFICATION_HANDOFF_20261130.json).

## Problem and decision

A short test could pass on one image and the next stage could rebuild another
image. The stopped timing verifier also existed only as an internal API: no host
consumer independently verified its evidence. Wire that boundary before another
operator test, while keeping duration promotion blocked.

New v3 offline runs receive a host-owned, read-only manifest binding release,
image ID, application and harness inputs, profile, workload and resources. They
migrate only their newly created disposable owner. The original account is not
mounted or migrated. The fixture configuration is regenerated from in-image code
and compared with enrollment, policy and venue before sealing. Code is loaded
from the image, never copied into the writable evidence mount.

A stopped worker's success flag is insufficient. The host `qualify` operation
starts a separate verifier using the **same image ID**, no network or credentials,
and read-only source mounts. It checks actual Docker identity, configuration,
resources, mounts, exit state and restarts; the verifier rechecks financial and
timing evidence. A content pin is retained outside the worker's writable mount.
Later status/reuse rechecks all fixed source hashes and the original container's
start/finish identity. Changed sources or a restarted worker invalidate the pin.
An interrupted verifier is stopped without restarting the original worker.

The repeated-entry stage now requires a verified matching entry predecessor and
reuses that image without archive/build calls. Changed release, workload inputs
or resources cannot reuse the pass. Existing v1/v2 receipts remain historical;
they cannot become a v3 predecessor. Duration starts remain blocked: three fresh
short accounts still do not establish loaded repeated lifecycles in one owner,
crash/unknown recovery, financial-history scaling or production-image equivalence.
`Dockerfile.paper-soak` and the deployed production image remain distinct artifacts.

## Integration findings and repair

The first local bootstrap exposed the tests namespace dependency. Expose that
namespace explicitly while keeping the installed application authoritative.
The next actual 335-second run completed a synthetic entry/exit but failed terminal
sealing with six `SQLITE_BUSY` write failures. The entry diagnostic also still
queried the old financial timing table. Neither result counted as a pass.

The diagnostic reader now uses the bound timing store, indexes the original slot
window, rejects duplicate traces, and keeps original clocks. Missing entry evidence
cannot pass the worker. A controlled genuine SQLite read lock reproduced the write
failure: DELETE-mode readers can block a diagnostic commit. Previously its first
100-ms timeout permanently marked failure even though pending records were retained.

The diagnostic thread now retries only SQLite's numeric BUSY category within a
one-second retry budget (individual SQLite waits remain 100 ms). Each failed
transaction rolls back; row IDs are acknowledged only after successful commit.
A reader that remains locked still records failure, and later persistence cannot
erase it. FULL/constraint/identity and other errors are not treated as contention.
Error health is persisted separately when possible; absent or unclosed writers
still fail the terminal writer-health check. The queue, record-size and two-second
close bounds remain. No financial-thread wait, quote deadline, admission rule,
risk rule or model budget is changed.

The simpler alternative of increasing the financial/entry timeout was rejected:
this contention belongs to diagnostic storage and would not justify older quotes.
WAL or another database is unnecessary for this bounded retry repair. Moving long
reports to private copies may still be appropriate if representative read load
exhausts the diagnostic budget; this change does not assert unlimited archive size.

The next bounded run retained every timing record and closed its writer without
errors, but exposed an overly strict terminal rule: it rejected fully recorded
subphase failures even when the enclosing cycle completed and saved a legitimate
`ENTRY_MODEL_RISK_PAUSE`. Initial feed-file waiting uses the same handled-exception
pattern. Completeness now requires completed roots and rejects interrupted spans,
while retaining failed subphase statuses verbatim. This does not declare those
operations healthy: native acceptance failure still fails the workload, as do
runtime/publication failures and an unsuccessful required fixture lifecycle.
A targeted stopped-data replay verified the corrected distinction without changing
the source or relabeling the failed run. No timing windows or risk controls changed.

## Check and review boundaries

The final local runtime completed 335.191 seconds, one entry/exit round trip and
verified flat accounting. All 304 native snapshots succeeded; all 306 timing
records were measured, with closed writers and zero dropped/pending/failed writes.
The 314-case focused suite passed; the terminal/soak follow-up passed 93 cases,
including six new boundary cases (320 distinct cases across those runs). Targeted
static checks and the completed-diff review passed.

The machine-readable record includes the initial failures and corrected results,
not just the successful attempt. Host create/inspect/verification/reuse cases are
tested with a simulated Docker interface; Docker is unavailable in this workspace.
The actual runtime check uses the noneditable installed app with pinned dependencies,
an isolated network namespace, two-CPU affinity, sampled RSS ceiling and 112 MiB
of retained timing history. Local `/tmp` storage and the absence of host cgroup
enforcement make it an integration check, not a host latency or capacity result.

The separate completed-diff review checks transaction acknowledgement/rollback,
failure containment, read-only verification, exact-artifact reuse, original clocks,
paid usage, independent protection and recovery. CALL and PUT lifecycle regressions
exercise both inline and migrated storage, two simultaneous plays, protective exit,
reopening with the other position held, and exactly-once final accounting. They use
synthetic clocks and do not prove wall-clock latency under growing financial history.

Next complete the representative loaded lifecycle/recovery workload and production
artifact handoff. No server run, deployment, halt clearance or resume is requested.
Connected feed health and strategy economics remain unverified.

## Official behavior used

- [Docker run](https://docs.docker.com/engine/containers/run/) and
  [image inspect](https://docs.docker.com/reference/cli/docker/image/inspect/): use
  the inspected immutable local image ID across stages. A local image ID is not
  a claim of registry digest or reproducible rebuild identity.
- [Docker bind mounts](https://docs.docker.com/engine/storage/bind-mounts/): mount
  the verifier's evidence read-only and verify `Mounts[].RW == false`. A host
  receipt outside the worker bind is separately retained, not worker self-attestation.
- [Python 3.12 importlib](https://docs.python.org/3.12/library/importlib.html):
  `PathFinder.find_spec` with an explicit search path supplies the fixture namespace
  without adding application checkout code ahead of the installed package.
- [SQLite transactions](https://www.sqlite.org/lang_transaction.html): readers
  can make COMMIT return BUSY; uncommitted work must not be acknowledged. This
  writer closes/rolls back and retries its diagnostic transaction within a budget.
- [SQLite result codes](https://www.sqlite.org/rescode.html) and
  [Python 3.12 sqlite3](https://docs.python.org/3.12/library/sqlite3.html): use the
  numeric error code's low eight bits for BUSY, not text matching or treating all
  OperationalError exceptions as retryable. Connections close explicitly.
