# Recheck all bounded candidate stages

December 4, 2026. The [operator's first status](PAPER_CANDIDATE_STARTED_HOST_20261204.json)
confirms image `sha256:b499c683a8d714461dded07f9573ad239da84a47bb82e7555a8171428735624e`
started CALL history preparation. It records zero completed inputs and cases. A
running worker's exit-code field is not a successful exit. This observation closes
neither the previous timeout nor any remaining release gate.

## Reproduced gap and decision

On `295129c`, `paper-candidate-check.py status` copied the saved aggregate
`BOUNDED_CHECKS_PASSED` flag and refreshed only the last stage. It retained the
aggregate pass even when that last stage now reported FAILED. Earlier recovery
and entry evidence was not refreshed at all. Three focused regressions reproduced
the false aggregate pass, one per stage, before the repair.

Reuse the existing read-only recovery and stopped-entry readers for every completed
stage. Require the exact ordered stage/profile set, the same release, image,
application and artifact-input identities, the 2 CPU/2 GiB profile, and the series'
link to its entry prerequisite. Reject missing, changed or unsuccessful evidence;
check the candidate and stage receipts did not change during the read. The new
`observed_at` is the read time; `updated_at` remains the saved controller transition.

The alternative of trusting the aggregate flag cannot detect this reproduced
failure. A second persisted proof format would duplicate the existing verifiers.
Read-time reuse is the smaller repair; no capacity or trading-runtime change is
needed. Completed status reads do more evidence hashing, while active-run polling
keeps its existing single-stage path. This is not an adversarially signed audit
or a full-release verifier.

The existing readers consume type-specific Docker container inspection by exact
ID. Docker's [inspect contract](https://docs.docker.com/reference/cli/docker/inspect/)
documents JSON-array output and warns that unrestricted names can match different
object types. The integration retains the existing exact-container, immutable-image,
resource, stopped-state and terminal-evidence checks rather than replacing those
checks with a stored successful status. No Docker API usage or dependency changed.

## Verification and limits

- Before repair: all three stale-pass regressions failed as expected.
- Final focused suite: 283 passed, zero failed/skipped, in 10.45 seconds across
  candidate, recovery, soak-host and promotion tests. It covers successful reads
  without evidence writes, stale/failed/missing stages, weaker profiles, mixed
  identities, wrong prerequisite links, changed receipts and offline-only scope.
- Scoped lint and whitespace checks pass. The implementing agent separately
  reviewed the diff for identity, stopped-proof reuse, concurrent receipt changes,
  read cost and unchanged trading/accounting/recovery authority. This is not an
  independent audit or a new host workload result.

Only the host status helper and its tests change. The retained running helper at
`5438a01` is not hot-patched, rebuilt or restarted. After the current run ends,
use the newer reader as part of the next consolidated gate before accepting its
aggregate pass. The existing runtime image remains the candidate. Duration and
full-release promotion stay blocked; provider readiness, original-account handoff
and connected acceptance remain open. Current operator instructions are only in
[PAPER_NEXT_SESSION.md](PAPER_NEXT_SESSION.md).
