# Current PAPER operator procedure

Updated December 7 New York, 2026, under the approved delivery plan.

The [entry-history repair](PAPER_ENTRY_HISTORY_20261207.md) and live-reporting
correction now pass both loaded local recovery cases. Each case completed three
round trips, six fills, both forced recoveries, a mandatory full stopped report
and independent cold integrity verification. All 668 installed checks and 58
launcher checks pass. [Exact validation](PAPER_ENTRY_HISTORY_VALIDATION_20261207.json).
The latest host observation confirms `HISTORY_RECOVERY_PASSED` for both CALL and
PUT. The overall candidate remains running and has advanced to entry.

## One current host action

The user already launched `fd360222adbe05d5ac6fbfc3aebccf1a749efdae` with
`row-checkpoint-v1`; the [supplied receipt](PAPER_ENTRY_HISTORY_HOST_20261207.json)
reports `RUNNING` at `trade-bot-candidate-sg1wjd6h` as of December 7, 3:04:09 p.m.
New York. The pinned image is
`sha256:63a3e75613b56c17896b6b623b7b2c97e63aa17f07d19877028ad25f2e188096`.
CALL passed three round trips, six fills, both deliberate crashes, its stopped
audit and unchanged-file cold restore. Final positions and unresolved orders are
zero. The controller now reports the complete history/recovery stage passed,
which requires both CALL and PUT. Full PUT per-case metrics were not reprinted.
Entry is running in the same image, with 34.11 of its planned 335 workload
seconds observed and no reported failure. The displayed zero-fill report covers
only the first 5.20 synthetic seconds; it is not a current completed result.
Entry-repeat follows automatically if entry passes. Check this retained run;
do not launch a duplicate.
A disconnected SSH session does not stop its systemd controller.

```bash
python3 /var/lib/trade-bot-paper-soak/trade-bot-candidate-sg1wjd6h/source/scripts/paper-candidate-check.py status --evidence /var/lib/trade-bot-paper-soak/trade-bot-candidate-sg1wjd6h
```

Successful completion is `BOUNDED_CHECKS_PASSED` with history/recovery, entry and
entry series independently rechecked. Failure retains the stage, error and
diagnostic directory; preserve that output. This result cannot grant duration
qualification or deployment. No provider capture, original-account migration,
daily PAPER resume or live activation is included.

Independent [daily/soak reporting work](PAPER_LIVE_CONSUMERS_20261207.md) moves
live reads to the published view and keeps the full audit after shutdown. The
running candidate's source and image are unchanged. Later qualification must
explicitly bind the newer reporting harness to its image; do not relabel this
candidate as exercising those later scripts. Continue in
[DELIVERY_PLAN.md](DELIVERY_PLAN.md) order after the observed host result.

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
