# Current PAPER operator procedure

Updated December 3, 2026, after the operator-supplied 19:06:15 UTC (2:06:15 PM ET)
qualification result. **No further server command is requested at this stage.**
Do not repeat completed entry tests, start duration, deploy or resume the scheduler.

## Verified short-test result

Candidate `fa21f7a812e8937dba2d9072c653543269ce5e77` used image
`sha256:70319495246ed723eacc0e1f3ba21f83ef5e583d3484fa89057fd660bdee530b`
for both the single entry and the three-trial series under `paper-2cpu-2g-v1`.
The saved checker independently verified stopped evidence in that same image.
[Exact operator-supplied evidence](PAPER_ENTRY_SERIES_HOST_20261203.json).

| Proof | Evidence directory suffix | Verified status |
| --- | --- | --- |
| Single entry | `trade-bot-offline-soak-fa21f7a812e8-ph239vmz` | `ENTRY_GATE_PASSED` |
| Three fresh-account trials | `trade-bot-offline-soak-fa21f7a812e8-6f3xo21b` | `ENTRY_SERIES_PASSED` |

Both directories remain under `/var/lib/trade-bot-paper-soak`. Preserve them and
the failed `40859aa` evidence; do not rebuild, overwrite or relabel those proofs.
All three series trials completed one entry and exit, verified flat accounting and
met their recorded native timing margin. The series ran from 18:32:17 to 18:50:15
UTC, exited 0 and had no restart/OOM. Container-lifetime peak memory reached
1,601,036,288 of 2,147,483,648 bytes, without memory-limit events. This does not
establish steady-state demand or a full trading day.

The older `INCOMPLETE/DETACHED_TELEMETRY_TERMINAL_PROOF_REQUIRED` observations
preceded the successful `qualify` operations. Saved report fields marked
`LIVE_OBSERVATION_NOT_TERMINAL_PROOF` and `qualification_ready=false` describe that
report boundary; they do not override the separately pinned qualification receipt.
A historical report's wall-clock age is not a new feed failure after clean shutdown.

## Preserve the installed service

Last confirmed connected release remains
`2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`. The timer was active, `paused=false`,
with `SESSION_STOPPED_REVIEW_REQUIRED`; no newer deployment is established.
The dashboard still refers to the failed `daily-20261123` session. Its current
controller-check time is not a new worker start or a new failure. Preserve account,
enrollment, limits, timer, review hold, worker evidence and LIVE-disabled state.

The [host resize](PAPER_HOST_RESIZE_20261130.json) and
[legacy SHADOW halt](PAPER_SHADOW_HEALTH_20261130.json) observations are complete.
Do not repeat inventory, clear either halt or restart the legacy SHADOW service.
The candidate resource contract has been used for these disposable offline tests;
it has not been installed for connected PAPER.

## Next development boundary

Complete a bounded workload through the actual continuous controller in one
retained disposable account: successive lifecycles, unknown acceptance and
held-position recovery, alongside publisher/report activity. Declare and measure
the financial-history envelope using actual retained records. Existing local
hand-driven recovery checks and three fresh accounts do not establish that scope.
Keep expected crash evidence separate from a clean-run timing proof; never erase
writer failures or weaken financial, freshness or risk controls to obtain a pass.

The existing `paper-release.py preflight` is not a read-only status check: it
quiesces/restores the timer, captures provider inputs and publishes a display
snapshot. It also requires a specific stopped-owner state. The current entry
proof does not establish that deployed-owner precondition. Do not issue it as an
automatic follow-up or clear the review hold to make it run. Revisit it when the
provider-stage prerequisites and intended host effects are concrete.

New duration starts and deployment remain blocked by their unfinished promotion
contracts. Full connected feed/strategy behavior and a full PAPER trading day
remain unverified. Zero fills alone does not establish ordinary PAPER failure;
a running container alone does not establish a healthy feed. Only operator-supplied
host observations are claimed here. Current source work is [DELIVERY_PLAN.md](DELIVERY_PLAN.md).
