# Current PAPER operator procedure

Updated December 5 New York, 2026, for the user's general hardening request.

No new server launch is requested. Complete the [current engineering work order](ENGINEERING_HARDENING_20261205.md)
before supplying another host candidate. The next work is financial-history
scaling and the unfinished release mechanisms, followed by actual provider and
connected PAPER acceptance. No account reset, implicit deployment or resume.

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

No newer deployment is established than `2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`.
Preserve the original account, enrollment, bankroll, model budgets, risk limits,
timer, retained evidence and review hold. LIVE remains disabled.
