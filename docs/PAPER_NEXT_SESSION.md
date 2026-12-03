# Current PAPER operator procedure

Updated December 3, 2026. The user has authorized completing the remaining work
and resuming daily PAPER. [Retained-account migration rehearsal and read
authentication now pass on the host](PAPER_MIGRATION_HOST_20261203.json). The
original account is unchanged; [continuous recovery now passes](PAPER_RECOVERY_HOST_20261203.json)
in the same qualified image. Do not repeat completed entry, recovery, migration-copy or auth checks
without a changed source/artifact or a new failure. The subsequent provider-schema
failure is now repaired in source; the old image proofs do not qualify this new
application. The bounded provider check below is the next host action.

The first failed helper directory `trade-bot-migration-check-ha7c2rva` remains
historical evidence. Its [startup repair](PAPER_MIGRATION_STARTUP_20261203.md)
was followed by the successful host rehearsal at
`trade-bot-migration-check-w1hft2a1`.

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

## Current host action

Real-provider preflight on the old qualified image stopped at `VALIDATE_PLAN`,
with zero completed market reads. The saved schema added a required equity result
symbol. [Repair, observed schema and validation](PAPER_SCHEMA_IDENTITY_20261203.md)
now support that exact shape and require it to agree with `quote.symbol`.

Use runtime commit `b6c3b157daf1d1037ca314f7a01d4a89ad2da94d`. Build it once for this
check, retain its image ID, and use that ID for both scheduler-selected catalogs.
This check uses the existing production build and capture commands; it does not
require an entry series just to diagnose provider compatibility. It does not
qualify an image for deployment, install code, publish an account snapshot,
rewrite discovery/enrollment, clear the old halt or resume scheduling. The read
OAuth token may refresh. An active connected worker prevents capture.

Paste this single block. Each command stays on one line; there are no backslash
continuations. It selects dates from the actual exchange schedule rather than
hardcoding December 4. Build/capture failures stop the block and leave evidence.

```bash
(
set -euo pipefail
cd /opt/trade-bot-dashboard
release=b6c3b157daf1d1037ca314f7a01d4a89ad2da94d
git fetch origin slice2/robinhood-read-shadow
git merge-base --is-ancestor HEAD "$release"
git merge-base --is-ancestor "$release" FETCH_HEAD
test -z "$(git status --porcelain)" || { echo "Checkout has local changes."; exit 1; }
candidate=$(mktemp -d)
git worktree add --detach "$candidate" "$release"
trap 'git worktree remove "$candidate"' EXIT
evidence=$(mktemp -d /root/trade-bot-provider-check-XXXXXXXX)
printf 'Provider evidence: %s\n' "$evidence"
python3 "$candidate/scripts/connected-session-host.py" build | tee "$evidence/build.json"
image_id=$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); assert d["status"] == "IMAGE_BUILT"; print(d["image_id"])' "$evidence/build.json")
export TRADE_BOT_EXPECTED_IMAGE_ID="$image_id"
python3 "$candidate/scripts/connected-session-host.py" daily-info | tee "$evidence/daily-info.json"
dates=$(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); assert d["status"] == "DAILY_INFO" and d["live_enabled"] is False; print("\n".join(dict.fromkeys([d["target_session"]]+([d["swing_expiration"]] if d["swing_history_enrolled"] else []))))' "$evidence/daily-info.json")
for day in $dates
do
python3 "$candidate/scripts/connected-session-host.py" capture-session --target-session "$day" | tee "$evidence/capture-$day.json"
done
)
```

Expected success: `IMAGE_BUILT`, followed by `CATALOG_CAPTURED` for each requested
date. Return the printed JSON. The private provider-check directory retains the
build identity, schedule inspection and capture summaries; each summary points
to its original provider evidence. The build command also retains its source
archive and build log in the reported build directory. No password/token is
printed. Do not retry unchanged if a stage fails.

The build has a 1,200-second limit and each capture a 210-second limit. Catalog
success confirms this bounded read path only. Sustained feed freshness and
strategy readiness remain separate checks. The dashboard will continue to show
the old failed daily session until installation and a new worker are verified.

## Remaining release boundary

The old image's completed entry/recovery/migration results remain intact. The app
has changed, so qualification must bind the repaired image explicitly; none of
those passes is silently transferred. Keep the new image ID and provider
receipts for that work. Do not rebuild or relabel old evidence.

The [paused account handoff](PAPER_ACCOUNT_HANDOFF_20261203.md) implements a
verified durable backup and explicit migration without old-code rollback after
migration starts. It checks the exact saved timeout before/after migration and
leaves successful installation paused until the existing explicit resume step.
Its release promotion contract is still blocked pending the remaining evidence.
The old `908fa96` / `fa21f7a` preflight command is superseded for this incident.

Supported financial-history/load and full-day behavior remain unverified. The
real retained account's 9,412 events and 7,577 snapshots are observed, but the
passed migration/publication rehearsal does not establish active admission
latency under that history. The [bounded local history measurement](PAPER_HISTORY_BOUNDARY_20261203.md)
confirms that retained snapshots increase transaction cost; it is not a loaded
entry pass. Keep intentional crash-related diagnostic gaps distinct from clean
terminal proof. New duration starts and deployment remain blocked at their
unfinished promotion contracts.

Continue the [delivery plan](DELIVERY_PLAN.md): verify provider inputs, finish
supported-history and endurance promotion on the repaired artifact, install and
migrate the original account, apply the exact saved-timeout resume, then verify
a new daily worker and current dashboard records. Preserve LIVE-disabled mode,
bankroll, limits, review holds and all prior evidence throughout.
