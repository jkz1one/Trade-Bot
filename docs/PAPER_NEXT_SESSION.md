# Current PAPER operator procedure

Updated December 4 New York, 2026. The user authorizes finishing
Trade-Bot and resuming daily PAPER after its required evidence. LIVE remains off.

## Current result

`trade-bot-recovery-check-geavq1pf` [failed](PAPER_HISTORY_TIMEOUT_HOST_20261204.json)
at 600.208 seconds in CALL preparation, before any trade/recovery phase. No OOM
or restart was observed. Do not repeat that unchanged image/workload.

Candidate `5438a0119871612d112d44457b14f08bce509283` is now running in image
`sha256:b499c683a8d714461dded07f9573ad239da84a47bb82e7555a8171428735624e`.
The [operator's first status](PAPER_CANDIDATE_STARTED_HOST_20261204.json) reports
CALL preparation with zero completed inputs/cases; the worker has no recorded
restart/OOM. This is a launch observation, not evidence of elapsed-time progress
or a passed preparation. The previous host timeout remains open.

## One host action

The detached candidate is already started. Inspect the retained run; do not
launch another candidate. It automatically runs:

1. Retained-history CALL/PUT recovery, using the unchanged 600-second preparation
   ceiling and normal trading deadlines.
2. A fresh entry/exit and stopped terminal verification.
3. Three fresh entry/exit trials and stopped terminal verification.

The controller advances only after the prior stage passes and stops on the first
failure. It runs detached from your terminal with a two-hour outer limit, retains
all evidence, and prints one status command. It does not modify the daily timer,
clear holds, call the provider, install code, migrate the account or resume PAPER.
The disposable workload containers retain 2 CPU/2 GiB, no swap/network and no
credentials or original account mount.

```bash
python3 /var/lib/trade-bot-paper-soak/trade-bot-candidate-qg_h7b55/source/scripts/paper-candidate-check.py status --evidence /var/lib/trade-bot-paper-soak/trade-bot-candidate-qg_h7b55
```

Use this command to inspect progress or the terminal result. Preparation
now reports input/snapshot counts and whether the owner's history transaction
committed. Expected bounded terminal result: `BOUNDED_CHECKS_PASSED` with three
passed stages. `FAILED` or `INTERRUPTED` requires inspection of the saved result;
there is no automatic retry. A launch error may conceal a started transient
service; inspect its retained candidate directory before any new launch.

The retained helper predates the [final-status verification repair](PAPER_CANDIDATE_VERIFICATION_20261204.md).
After completion, the newer reader must recheck all three stage proofs and their
matching identities before the next gate accepts the aggregate pass. Fold that
read into the next consolidated operator action; no rebuild or unchanged rerun
is needed to apply the reader repair.

## Remaining release boundary

Even a bounded pass is not full release qualification. Finish repeated active
lifecycle/endurance promotion on this exact image, then real-provider readiness,
original-account backup/migration/install, the exact reviewed retained-timeout
resume and connected daily sessions. The duration launcher and full-release
promotion remain blocked pending that implementation/evidence. Do not substitute
old artifact results or force entries to make an ordinary HOLD day look active.

Earlier `fa21f7a` entry/recovery/migration results and `b6c3b15` provider catalog
results remain historical evidence for those images. The provider's after-hours
freshness flags were false. No newer installation is observed than
`2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`; the original owner remains at the
retained failed `daily-20261123` review boundary. Preserve enrollment, limits,
account, timer, evidence and legacy SHADOW halt.
