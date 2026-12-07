# Current PAPER operator procedure

Updated December 7 New York, 2026, under the approved delivery plan.

The [entry-history repair](PAPER_ENTRY_HISTORY_20261207.md) and live-reporting
correction now pass both loaded local recovery cases. Each case completed three
round trips, six fills, both forced recoveries, a mandatory full stopped report
and independent cold integrity verification. All 668 installed checks and 58
launcher checks pass. [Exact validation](PAPER_ENTRY_HISTORY_VALIDATION_20261207.json).
These are local installed-package results; the new host result remains pending.

## One current host action

Run the block below once on the server. It retains a pinned worktree, builds one
new immutable runtime image, then runs loaded history/recovery, entry and the
entry series sequentially. The recovery stage explicitly selects
`row-checkpoint-v1`. Each stage must pass before the next starts. A disconnected
SSH session does not stop the retained systemd controller. Use the status command
printed by the launcher; do not start a duplicate after disconnecting.

The application changed, so the old `2f4f620` image cannot be reused for this
repair. This offline check needs no new provider capture and can run outside
market hours. It does not deploy, migrate the original account or resume daily
PAPER. LIVE remains disabled.

```bash
(
set -euo pipefail
cd /opt/trade-bot-dashboard
release=fd360222adbe05d5ac6fbfc3aebccf1a749efdae
git fetch origin slice2/robinhood-read-shadow
git merge-base --is-ancestor HEAD "$release"
git merge-base --is-ancestor "$release" FETCH_HEAD
test -z "$(git status --porcelain)" || { echo "Checkout has local changes."; exit 1; }
candidate=$(mktemp -d)
trap 'git worktree remove "$candidate"' EXIT
git worktree add --detach "$candidate" "$release"
python3 "$candidate/scripts/paper-candidate-check.py" start --checkout /opt/trade-bot-dashboard --storage-profile row-checkpoint-v1
)
```

Expected initial status is `STARTED`, which is not a pass. Successful completion
is `BOUNDED_CHECKS_PASSED` with all three stages independently rechecked. Failure
retains the stage, error and diagnostic directory; preserve that output. This
bounded result cannot grant duration qualification or deployment.

After this host prerequisite, the daily controller and older duration harness
still need their active full-source reporting moved to the published view, with
full audit after shutdown. Then proceed in [DELIVERY_PLAN.md](DELIVERY_PLAN.md)
order toward connected PAPER and recorded trades. The later approximately $200
live pilot is separate from this repair and has not been activated.

## Retained host evidence and boundaries

Preserve the failed `2f4f620c79fe63b21783a152d132aadd3ce8e120` preflight and image
`sha256:53e942db25cd05bdc901e72b410cdf6040e0938579f88fa455da8d676ce40adc`.
Its [supplied traceback](PAPER_PREFLIGHT_HOST_20261207.json) identifies the active
full-report copier. That failed run remains failed; the new local passes do not
change its result or authorize an automatic retry of its old image.

The earlier supplied server result `trade-bot-candidate-dx0vwtc1` failed
CALL preparation at 600 seconds, before trading. Runtime `616d9981928f0b23d62663621934c8712ff3723c`
and image `sha256:0c5cf1719a0bf2864388e9306e6ed9e72905fdd4e42bfc48dd4c1fc80a7d5906`
remain available; their screening repair has not passed the loaded host check.
[Observed failure](PAPER_SETUP_TIMEOUT_HOST_20261204.json).

The prior helper `7590b63d8c1de04e2f7a95262b4b7d70cf4bfe6d` separated the
900-second synthetic setup allowance and could reuse that image. No output for
that new launch has been supplied. If it was already started, preserve its worker
and evidence and use the status command it printed; do not start a duplicate or
relabel its result. The old launch procedure is retained in Git history.

The December 5 runtime hardening changes require their own immutable artifact and
validation. The older image does not contain those fixes. Passing older checks
cannot qualify a new runtime, and bounded checks cannot bypass duration or the
full-release gate.

No newer deployment is established than `2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`.
Preserve the original account, enrollment, bankroll, model budgets, risk limits,
timer, retained evidence and review hold. LIVE remains disabled.
