# Current PAPER operator procedure

Updated December 7 New York, 2026, under the approved delivery plan.

The existing [duration run started](PAPER_DURATION_HOST_START_20261207.json) at
7:55 p.m. New York. Its terminal result has not been supplied. Leave it running;
do not launch another duration, candidate or preflight job.

- Runtime: `fd360222adbe05d5ac6fbfc3aebccf1a749efdae`.
- Image: `sha256:63a3e75613b56c17896b6b623b7b2c97e63aa17f07d19877028ad25f2e188096`.
- Duration evidence: `/var/lib/trade-bot-paper-soak/trade-bot-offline-soak-fd360222adbe-1ge305zk`.
- [Candidate](PAPER_ENTRY_HISTORY_HOST_20261207.json) and
  [reporting](PAPER_REPORTING_HOST_20261207.json) prerequisites already passed.

## Check the existing run after reconnecting

```bash
python3 /var/lib/trade-bot-paper-soak/trade-bot-offline-soak-fd360222adbe-1ge305zk/check.py status --evidence /var/lib/trade-bot-paper-soak/trade-bot-offline-soak-fd360222adbe-1ge305zk
```

The measured workload lasts 21,480 seconds (5 hours 58 minutes), plus preparation
and final verification. Docker continues after SSH disconnects. If running, let
it finish. If failed, retain the output and evidence; do not rerun unchanged code.
A successful stopped worker may say `INCOMPLETE` until its independent terminal
proof is sealed. The next controller can seal that existing stopped run; it
never repeats the duration workload.

## Next action after duration has stopped successfully

Run the block below during the target market session after its first completed
five-minute bar (normally after 9:35 a.m. New York). It uses the server's current
New York date and checks the calendar in the pinned runtime. A closed market
performs no provider calls. A still-running or failed duration cannot pass.

This is one detached release-check job, bounded to 30 minutes, using helper
`772c9a9937912a79efc6034a451e1acaa818ed09`. It reuses completed lifecycle/reporting
proof, validates the production image and newer helpers, migrates only a copy of
the original account, then checks three authentic DEGEN input samples and the
existing enrolled model's metadata authentication. It does not generate tokens,
place orders, install code, change the original account or resume the scheduler.

```bash
(
set -euo pipefail
cd /opt/trade-bot-dashboard
helper=772c9a9937912a79efc6034a451e1acaa818ed09
release=fd360222adbe05d5ac6fbfc3aebccf1a749efdae
image_id=sha256:63a3e75613b56c17896b6b623b7b2c97e63aa17f07d19877028ad25f2e188096
duration=/var/lib/trade-bot-paper-soak/trade-bot-offline-soak-fd360222adbe-1ge305zk
git fetch origin slice2/robinhood-read-shadow
git merge-base --is-ancestor HEAD "$helper"
git merge-base --is-ancestor "$release" "$helper"
git merge-base --is-ancestor "$helper" FETCH_HEAD
test -z "$(git status --porcelain)" || { echo "Checkout has local changes."; exit 1; }
candidate=$(mktemp -d)
trap 'git worktree remove "$candidate/runtime" 2>/dev/null || true; git worktree remove "$candidate/helper" 2>/dev/null || true; rmdir "$candidate" 2>/dev/null || true' EXIT
git worktree add --detach "$candidate/helper" "$helper"
git worktree add --detach "$candidate/runtime" "$release"
python3 "$candidate/helper/scripts/paper-release-gate.py" start --checkout /opt/trade-bot-dashboard --runtime-checkout "$candidate/runtime" --image-id "$image_id" --duration-evidence "$duration" --target-session "$(TZ=America/New_York date +%F)"
)
```

Retain its printed `evidence_directory` and `check_command`. That exact status
command works after disconnecting; its retained source does not depend on the
shell's temporary checkout. The expected final status is
`PAPER_RELEASE_GATES_PASSED`. Report any `BLOCKED`, `FAILED` or `INCOMPLETE` result
without deleting the run. Completed image/migration checks can be reused by
adding `--reuse-offline-evidence /exact/prior/release-gate-directory` to the final
start command when a later current-session provider check is needed. Reuse
reverifies those files and never converts a failed check into a pass.

## What a pass permits

The result binds the exact image, helper source, stopped workload, account copy,
configuration and provider observations. It supports a separately reviewed
**paused installation**. The stored historical result can remain valid while
`paused_installation_current` becomes false when the provider diagnostic ages;
this is not a failure of the completed duration or migration.

Original-account migration/install and PAPER resume are separate explicit steps.
The activation interlock preserves the pause through installation/migration and
any uncertain outcome. DEGEN SPY/QQQ evidence does not change or qualify existing
Scope/Swing enrollment. Model metadata authentication does not establish actual
structured responses. Full connected acceptance, strategy economics and the
later separate $200 cohort remain open.

[Release gate contract and validation](PAPER_RELEASE_GATES_20261207.md).
All earlier failures remain failed. Preserve the original account, enrollment,
bankroll, model budgets, risk limits, timer, evidence and review hold. LIVE remains
disabled. No newer deployment is established than
`2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`.
