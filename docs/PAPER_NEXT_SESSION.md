# Current PAPER operator procedure

Updated December 7 New York, 2026, under the approved delivery plan.

The retained candidate `trade-bot-candidate-sg1wjd6h` is complete:
`BOUNDED_CHECKS_PASSED`, observed at 3:36:53 p.m. New York. Its checker reverified
history/recovery, entry and entry-repeat and returned all three receipt hashes.
[Exact host evidence](PAPER_ENTRY_HISTORY_HOST_20261207.json).

Keep runtime `fd360222adbe05d5ac6fbfc3aebccf1a749efdae` and image
`sha256:63a3e75613b56c17896b6b623b7b2c97e63aa17f07d19877028ad25f2e188096`.
The bounded candidate needs no further run. Daily PAPER has not resumed.

## Next host boundary

The later [reporting harness](PAPER_HARNESS_REUSE_20261207.md) is separately
identified. It reuses this image with six hashed diagnostic files mounted
read-only. The original application, dependencies and completed candidate
receipts remain unchanged. Its local 335-second loop passed one round trip,
11 live reports, flat accounting, both scheduled slots and the full stopped
audit; a separate process verified the unchanged terminal files. The helper is
`73a8f25e95107269c6e376d68fd96e065f1382c9`. This does not yet establish its Docker/host
result.

Run this one short entry/report/audit check. It reuses the existing image and
creates a fresh disposable owner; it does not rebuild the image or repeat the
completed history/recovery candidate. The Docker worker continues if SSH
disconnects. Its measured workload is 335 seconds, plus preparation and audit.

```bash
(
set -euo pipefail
cd /opt/trade-bot-dashboard
helper=73a8f25e95107269c6e376d68fd96e065f1382c9
release=fd360222adbe05d5ac6fbfc3aebccf1a749efdae
image_id=sha256:63a3e75613b56c17896b6b623b7b2c97e63aa17f07d19877028ad25f2e188096
git fetch origin slice2/robinhood-read-shadow
git merge-base --is-ancestor HEAD "$release"
git merge-base --is-ancestor "$release" "$helper"
git merge-base --is-ancestor "$helper" FETCH_HEAD
test -z "$(git status --porcelain)" || { echo "Checkout has local changes."; exit 1; }
candidate=$(mktemp -d)
trap 'git worktree remove "$candidate/runtime" 2>/dev/null || true; git worktree remove "$candidate/helper" 2>/dev/null || true; rmdir "$candidate" 2>/dev/null || true' EXIT
git worktree add --detach "$candidate/helper" "$helper"
git worktree add --detach "$candidate/runtime" "$release"
python3 "$candidate/helper/scripts/paper-soak-host.py" start --checkout /opt/trade-bot-dashboard --profile entry --resource-profile paper-2cpu-2g-v1 --runtime-checkout "$candidate/runtime" --image-id "$image_id" --use-harness
)
```

Retain the printed `evidence_directory` and `check_command`. After approximately
seven minutes, use that exact command with `status` replaced by `qualify` to run
the independent stopped verifier. The requested result is `ENTRY_GATE_PASSED`
for the same image with the recorded harness descriptor. Ordinary `status` may
show `INCOMPLETE / DETACHED_TELEMETRY_TERMINAL_PROOF_REQUIRED` after a successful
worker, until `qualify` completes. If the worker is still running, inspect it with
`status` and let it finish; do not start another run. Retain any failure and its
directory for diagnosis.

Duration and full-release qualification remain incomplete. Their existing
refusals are unchanged. The next duration workload must exercise accumulating
history and repeated activity on one account. A short reporting check cannot
stand in for that work or authorize deployment.

## Retained evidence and account boundary

The earlier `2f4f620` preflight, `616d998` preparation timeout and all failed
local workloads remain failed. Their records and images are preserved; successful
checks on another artifact do not relabel them. The [delivery plan](DELIVERY_PLAN.md)
and [source of truth](SOURCE_OF_TRUTH.md) link the full history.

No newer deployment is established than `2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`.
Preserve the original account, enrollment, bankroll, model budgets, risk limits,
timer, retained evidence and review hold. LIVE remains disabled.
