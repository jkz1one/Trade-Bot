# Current PAPER operator procedure

Updated December 7 New York, 2026, under the user's approved delivery plan.

The [December 7 preflight failed](PAPER_PREFLIGHT_HOST_20261207.json). Preserve
its image, source and evidence. No new launch, rebuild, account migration or
resume is requested. The ordered [delivery plan](DELIVERY_PLAN.md) is unchanged.

The supplied status reports `WINDOW_OPEN`, `CATALOG_CAPTURED` and
`INPUTS_OBSERVED` on the pinned production image. Full retained-history preparation
committed and finished in 632.79 seconds. The CALL trading subprocess then exited
1 after 193.45 seconds, before its 720-second outer deadline. Its inner failure is
`TimeoutError`, but the status contains no message or source frames. The PUT case
never started. Do not infer either zero fills or successful trades from this status;
the saved trade result is needed. The passing local workload did not establish
server reliability.

## One read-only server action

Read the existing failed CALL's saved traceback and result. This does not build,
start, resume, migrate or change the account. Return the output for diagnosis.

```bash
python3 - <<'CHECK'
import json
from pathlib import Path
p = Path('/var/lib/trade-bot-paper-soak/trade-bot-recovery-check-yn4mp5qk/data/call')
f = p / 'trade.log'
print('TRADE LOG')
print(f.read_text()[-18000:] if f.exists() else 'Missing trade.log')
f = p / 'trade.json'
print('TRADE RESULT')
if f.exists():
    r = json.loads(f.read_text())
    keys = ('status', 'error_class', 'error', 'component_failures', 'shutdown_error', 'shutdown_component_failures', 'entry_cycles', 'capture_attempts', 'report_reads', 'publications', 'native_children')
    print(json.dumps({k: r.get(k) for k in keys}, indent=2))
    print('LAST ACCOUNT STATE')
    print(json.dumps(r.get('history', [])[-1:], indent=2))
else:
    print('Missing trade.json')
CHECK
```

Diagnose the failing operation before another run. Reuse the immutable image and
retained prepared fixture where safe for a bounded discriminating check; do not
replace or continue writing into the failed evidence. Any changed application still
needs matching-artifact validation. Another unchanged candidate/endurance run is
not the next action. Duration/full-release work remains behind loaded host proof.

The current input samples are evidence for their recorded times only. Sustained
freshness and connected trading acceptance remain open. `trading_ready=false`,
`connected_health=UNVERIFIED` and `live_enabled=false` remain explicit.

## Retained host evidence and boundaries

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
