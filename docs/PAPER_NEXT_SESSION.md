# Current PAPER operator procedure

Updated December 7 New York, 2026, under the approved delivery plan.

Both prerequisites are complete on runtime
`fd360222adbe05d5ac6fbfc3aebccf1a749efdae`, image
`sha256:63a3e75613b56c17896b6b623b7b2c97e63aa17f07d19877028ad25f2e188096`:

- Candidate `trade-bot-candidate-sg1wjd6h`: `BOUNDED_CHECKS_PASSED`, including
  loaded CALL/PUT recovery, entry and the three-trial entry series.
- Reporting run `trade-bot-offline-soak-fd360222adbe-o96crp_g`:
  `ENTRY_GATE_PASSED`, one round trip, verified flat accounting and no
  native-read/runtime/publication failure.

[Candidate evidence](PAPER_ENTRY_HISTORY_HOST_20261207.json) and
[reporting evidence](PAPER_REPORTING_HOST_20261207.json) retain their identities.
The later `STALE` report receipt describes a stopped result read about 31 minutes
after it was saved; feed and heartbeat were fresh at cutoff. Do not repeat these
completed runs. Daily PAPER has not resumed.

## Next host boundary

The [duration gate](PAPER_DURATION_GATE_20261207.md) reuses the existing image
and checks both completed prerequisites before starting. The new explicit
activity workload requests six simulated entry/exit lifecycles, initially and
then hourly, on one disposable owner with growing native history. The measured
duration is 21,480 seconds (5 hours 58 minutes), plus preparation and audit.
The worker is offline; market hours are irrelevant. Docker continues after an
SSH disconnect. No rebuild or repeat of the recovery candidate is needed.

The local 335-second activity probe passed two complete round trips, both
scheduled decision slots and independent unchanged-source verification. The
final host-gate changes passed 345 affected installed checks after a broader
719-check pass. This does not establish the sustained host result.

The published helper is `c13c210a55033eafe05ed8507547e18530fe7868`.
Run this once on the server. It checks matching, still-valid prerequisites before
creating a worker and leaves the installed checkout at its current revision.

```bash
(
set -euo pipefail
cd /opt/trade-bot-dashboard
helper=c13c210a55033eafe05ed8507547e18530fe7868
release=fd360222adbe05d5ac6fbfc3aebccf1a749efdae
image_id=sha256:63a3e75613b56c17896b6b623b7b2c97e63aa17f07d19877028ad25f2e188096
evidence_root=/var/lib/trade-bot-paper-soak
git fetch origin slice2/robinhood-read-shadow
git merge-base --is-ancestor HEAD "$release"
git merge-base --is-ancestor "$release" "$helper"
git merge-base --is-ancestor "$helper" FETCH_HEAD
test -z "$(git status --porcelain)" || { echo "Checkout has local changes."; exit 1; }
candidate=$(mktemp -d)
trap 'git worktree remove "$candidate/runtime" 2>/dev/null || true; git worktree remove "$candidate/helper" 2>/dev/null || true; rmdir "$candidate" 2>/dev/null || true' EXIT
git worktree add --detach "$candidate/helper" "$helper"
git worktree add --detach "$candidate/runtime" "$release"
python3 "$candidate/helper/scripts/paper-soak-host.py" start --checkout /opt/trade-bot-dashboard --profile duration --resource-profile paper-2cpu-2g-v1 --runtime-checkout "$candidate/runtime" --image-id "$image_id" --use-harness --activity-profile same-owner-targets-v1 --candidate-evidence "$evidence_root/trade-bot-candidate-sg1wjd6h" --reporting-evidence "$evidence_root/trade-bot-offline-soak-fd360222adbe-o96crp_g"
)
```

## Completion and account boundary

Retain the launch's printed `evidence_directory` and `check_command`. Use its
exact `status` command after reconnecting. Once the worker has exited, replace
`status` with `qualify` in that command to run the independent stopped verifier.
The requested result is `PASSED`, profile `duration`, with activity evidence
showing six completed round trips and verified flat accounting on the same image.

After a successful worker, ordinary status can say
`INCOMPLETE / DETACHED_TELEMETRY_TERMINAL_PROOF_REQUIRED` until `qualify` succeeds.
If it is still running, let it finish. Retain any failure and its directory;
do not start a duplicate or delete prerequisite evidence.

This qualifies the declared synthetic duration workload only. Full-release
installation remains refused. Original-account migration/install, authentic
sustained inputs and connected PAPER resume remain separate steps.

All earlier failed runs remain failed under their original artifacts. No newer
deployment is established than `2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`.
Preserve the original account, enrollment, bankroll, model budgets, risk limits,
timer, retained evidence and review hold. LIVE remains disabled.
