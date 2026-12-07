# Current PAPER operator procedure

Updated December 7 New York, 2026, under the user's approved delivery plan.

The next action is the [pinned input/recovery preflight](PAPER_PREFLIGHT_20261207.md).
It builds one production image, checks the session window, captures the current
catalog, samples the actual DEGEN input plan, then runs disposable loaded CALL/PUT
recovery with the explicit `row-checkpoint-v1` profile. It stops at the first
unavailable prerequisite. No deployment, existing-account migration, daily resume
or live activation is included. The ordered [delivery plan](DELIVERY_PLAN.md)
remains unchanged.

The checkpoint application already passed the local CALL and PUT workload: each
completed three simulated round trips and two forced crash recoveries, followed
by exact accounting and full cold restore verification. The preflight scripts now
have 245 passing installed-code checks. These are local results; authentic inputs,
the production Docker image and server-disk recovery still need this host action.
Do not rerun the old candidate sequence or manually migrate the original account.

## One server action

Run this block on the server during the December 7 regular session, after its
first completed five-minute bar (9:35 a.m. New York). The worker checks the actual
exchange calendar again after the build. A closed or mismatched session returns
`NOT_TESTED` before provider reads or the expensive lifecycle. This command targets
December 7 explicitly; do not reuse it as evidence for a later session.

```bash
(
set -euo pipefail
cd /opt/trade-bot-dashboard
release=2f4f620c79fe63b21783a152d132aadd3ce8e120
git fetch origin slice2/robinhood-read-shadow
git merge-base --is-ancestor HEAD "$release"
git merge-base --is-ancestor "$release" FETCH_HEAD
test -z "$(git status --porcelain)" || { echo "Checkout has local changes."; exit 1; }
candidate=$(mktemp -d)
trap 'git worktree remove "$candidate"' EXIT
git worktree add --detach "$candidate" "$release"
python3 "$candidate/scripts/paper-preflight.py" start --checkout /opt/trade-bot-dashboard --target-session 2026-12-07
)
```

The helper retains its own exact source, image and evidence and prints a
`check_command`. It runs as a bounded service; the terminal need not stay connected.
Use the printed status command and return its JSON output. Do not repeat `start`
to check progress. A running diagnostic or an unsafe checkout causes refusal;
preserve that worker/evidence rather than clearing its lock or changing accounts.

| Result | Meaning and next action |
| --- | --- |
| `STARTED` / `RUNNING` | Work is pending. Inspect the exact printed status command. |
| `LAUNCH_UNCONFIRMED` | The launch response was uncertain; a service may already be executing. Inspect the printed status command before any further action. |
| `NOT_TESTED` | No usable session window. Keep the image and receipt; a later explicit session can reuse the same-release image through `--image-id`. |
| `BLOCKED` | A prerequisite or recovery check did not pass. Return the recorded stage evidence; do not repeat the unchanged run. |
| `FAILED` / `INTERRUPTED` / `INCOMPLETE` | Execution or evidence verification failed. Preserve the receipt and controller log for diagnosis. |
| `PREFLIGHT_PASSED` | Three input samples were observed at their recorded times, then the same image passed finite synthetic loaded recovery. Proceed to the remaining duration/release work; this is not permission to deploy or resume. |

Input samples from earlier stages are not fresh quotes for a later trade.
Sustained connected operation, duration/full-release qualification and strategy
economics remain separate. `trading_ready=false`, `connected_health=UNVERIFIED`
and `live_enabled=false` remain explicit even on preflight success.

## Retained host evidence and boundaries

The latest supplied server result remains `trade-bot-candidate-dx0vwtc1` failing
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

No result for this new preflight has been supplied. No newer deployment is
established than `2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`.
Preserve the original account, enrollment, bankroll, model budgets, risk limits,
timer, retained evidence and review hold. LIVE remains disabled.
