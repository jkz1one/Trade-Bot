# Current PAPER operator procedure

Updated December 4 New York, 2026. The user authorizes completing Trade-Bot and
resuming daily PAPER after its required evidence. LIVE remains off.

## Current result

`trade-bot-candidate-dx0vwtc1` failed in CALL **preparation**, before trading. It
reported 2,477 inputs and 9,908 snapshots with history uncommitted at the old
600-second limit. [Observed failure](PAPER_SETUP_TIMEOUT_HOST_20261204.json).
The screening fix is not yet host verified. Preserve that failed evidence.

The application image exists and remains the runtime under test:
`sha256:0c5cf1719a0bf2864388e9306e6ed9e72905fdd4e42bfc48dd4c1fc80a7d5906`,
release `616d9981928f0b23d62663621934c8712ff3723c`.
The [new helper](PAPER_SETUP_BUDGET_20261204.md), `7590b63d8c1de04e2f7a95262b4b7d70cf4bfe6d`, gives synthetic
setup 900 seconds, retaining every workload/count/commit requirement and the
unchanged active trading deadlines. 316 helper/harness tests pass. It reuses the
existing image and stops rather than rebuilding if identity validation fails.

## One host action

Run once. The source from the failed candidate supplies the exact pinned runtime;
the helper retains its own copies before detaching. No image rebuild is requested.

```bash
(
set -euo pipefail
cd /opt/trade-bot-dashboard
helper=7590b63d8c1de04e2f7a95262b4b7d70cf4bfe6d
runtime=/var/lib/trade-bot-paper-soak/trade-bot-candidate-dx0vwtc1/source
image_id=sha256:0c5cf1719a0bf2864388e9306e6ed9e72905fdd4e42bfc48dd4c1fc80a7d5906
git fetch origin slice2/robinhood-read-shadow
git merge-base --is-ancestor "$helper" FETCH_HEAD
test -z "$(git status --porcelain)" || { echo "Checkout has local changes."; exit 1; }
candidate=$(mktemp -d)
trap 'git worktree remove "$candidate"' EXIT
git worktree add --detach "$candidate" "$helper"
python3 "$candidate/scripts/paper-candidate-check.py" start --checkout /opt/trade-bot-dashboard --runtime-checkout "$runtime" --image-id "$image_id"
)
```

The helper prints a retained evidence directory and its exact status command.
It proceeds automatically through retained-history CALL/PUT recovery, one fresh
entry/exit, and three fresh entry/exit trials, all on the pinned image. Each stage
must pass before the next starts. It runs independently of the terminal; do not
start a second copy. A launch error may conceal an executing service, so inspect
its saved directory before another launch.

The final status must be `BOUNDED_CHECKS_PASSED` with three verified stages. A
failed/incomplete result stays failed/incomplete; there are no automatic retries.
Preparation's 15-minute allowance is separate from trade/recover/protect limits
of 720/75/90 seconds per case. The 130-minute outer service ceiling covers both
cases, the later entry checks and bounded overhead; it is not an expected duration.

This action does not install, change the daily timer, clear review holds, migrate
or mount the original account, contact providers or resume PAPER. Disposable
containers retain 2 CPU/2 GiB, no swap/network and no credentials.

## Remaining release boundary

A bounded pass is not full release qualification. Finish repeated active
lifecycle/endurance promotion on this exact image, real-provider readiness,
original-account backup/migration/install and the reviewed retained-timeout
resume, then connected daily sessions. Duration and full-release promotion remain
blocked pending their implementation/evidence. Previous images' results cannot
qualify this one, and a legitimate HOLD must not be turned into a forced entry.

No newer deployment is established than `2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`.
The original owner remains at the failed `daily-20261123` review boundary. Preserve
its enrollment, limits, account, timer, evidence and legacy SHADOW halt.
