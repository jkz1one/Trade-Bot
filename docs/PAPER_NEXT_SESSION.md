# Current PAPER operator procedure

Updated December 3, 2026. The user has authorized completing the remaining work
and resuming daily PAPER. [Both provider catalogs now capture successfully](PAPER_PROVIDER_HOST_20261203.json)
in runtime `b6c3b157daf1d1037ca314f7a01d4a89ad2da94d`. The previous schema mismatch
is resolved on the actual provider path. Both after-hours captures explicitly
report `all_fresh_at_capture=false` and `trading_ready=false`; daily PAPER has not
been installed or resumed.

## Current host action

Run the [declared retained-history diagnostic](PAPER_HISTORY_BOUNDARY_20261203.md)
on the **same image already built for those successful provider checks**:
`sha256:698efa85a0a65d43e01db2099f8ea9325e91e93046b351ea20d15205c41cba6d`.
Do not rebuild it, repeat the provider check, or substitute old `fa21f7a` proof.

The prior recovery test used a small active journal plus 112 MiB of padding.
This diagnostic adds 10,000 native venue snapshots and 2,500 original packets
in each mixed/Scope input store before trading. That exceeds the retained
account's observed 7,577 snapshots and 1,665 input records. It runs three trades
and abrupt recovery/protection per CALL and PUT case with simultaneous reports.
The preparation clock is accelerated; the measured controller lifecycles retain
normal five-minute slots and the original deadlines.

[The local installed CALL case passed](PAPER_HISTORY_LOCAL_20261203.json) all
three round trips and both abrupt recoveries in 16 minutes 12 seconds including
history preparation. This host action measures both cases under actual cgroup
limits; local sampled RSS is not substituted for container memory.

The helper verifies the clean runtime checkout, production image identity,
installed application files, hashed test overlays and Docker isolation. It runs
without networking or credentials, under 2 CPU/2 GiB with no swap, and mounts only
new disposable evidence plus fixed read-only harness files. It does not mount
or change the original account. The exact runtime is pinned independently of
this newer helper; no application overlay or implicit rebuild is allowed.

Paste this one block. Each command is on one line with no backslash continuations.
It starts a detached worker, stores its checker and prints the exact status
command. Both cases have a combined 55-minute hard ceiling including preparation;
completion is recorded automatically and does not require watching the website.

```bash
(
set -euo pipefail
cd /opt/trade-bot-dashboard
helper=d58c9cb2586ecf9bb78837c502559cd3f029d2f8
release=b6c3b157daf1d1037ca314f7a01d4a89ad2da94d
image_id=sha256:698efa85a0a65d43e01db2099f8ea9325e91e93046b351ea20d15205c41cba6d
git fetch origin slice2/robinhood-read-shadow
git merge-base --is-ancestor HEAD "$release"
git merge-base --is-ancestor "$release" "$helper"
git merge-base --is-ancestor "$helper" FETCH_HEAD
test -z "$(git status --porcelain)" || { echo "Checkout has local changes."; exit 1; }
candidate=$(mktemp -d)
trap 'git worktree remove "$candidate/runtime" 2>/dev/null || true; git worktree remove "$candidate/helper" 2>/dev/null || true; rmdir "$candidate" 2>/dev/null || true' EXIT
git worktree add --detach "$candidate/helper" "$helper"
git worktree add --detach "$candidate/runtime" "$release"
python3 "$candidate/helper/scripts/paper-recovery-check.py" start --history-profile retained-flat-history-v1 --runtime-checkout "$candidate/runtime" --image-id "$image_id" --checkout /opt/trade-bot-dashboard
)
```

Expected launch: `STARTED`, the exact image above, a new evidence directory and
`check_command`. Expected final result: `HISTORY_RECOVERY_PASSED`, two completed
cases, three entries/exits each, `VERIFIED_FLAT`, no unresolved orders or OOM.
The summary retains cgroup memory including file/cache charges. The active case's
phase/result is included while running or after failure. Do not retry an unchanged
failure; retain its evidence and return the result. This is diagnostic evidence,
not a full release qualification or permission to clear an account halt.

## Evidence already completed

[The earlier immutable `fa21f7a` image](PAPER_ENTRY_SERIES_HOST_20261203.json)
passed single entry and three fresh-account trials, then
[continuous CALL/PUT recovery](PAPER_RECOVERY_HOST_20261203.json) and
[retained-account migration/publication rehearsal](PAPER_MIGRATION_HOST_20261203.json).
Those results remain valid for that image and workload. They do not qualify
changed application code or a larger native financial journal.

The original account remains unchanged. Latest provider-check `daily-info`
reports FAILED, entry halted, revision 9,412, runtime generation 17 and feed
sequence 2,960. The installed release was last confirmed as
`2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`; no newer deployment is established.
The dashboard still refers to failed `daily-20261123`. A new controller check
time is not a new worker start. Preserve the review hold, account, enrollment,
limits, timer and legacy SHADOW halt.

## Remaining release boundary

The [paused account handoff](PAPER_ACCOUNT_HANDOFF_20261203.md) implements
verified durable backup and explicit migration without old-code rollback after
migration begins. Installation remains paused until the exact retained-read-timeout
resume step. Neither that handoff nor a new daily worker has been observed.

Continue the [delivery plan](DELIVERY_PLAN.md): establish this bounded history/load
result on the repaired image, finish clean terminal and full-session endurance
promotion, install/migrate the original account, apply the exact reviewed timeout
resume, then verify the new daily worker and current dashboard records. Full-day
history growth, connected freshness/strategy inputs and the wider order-history
capacity envelope remain unverified. New duration and deployment starts remain
blocked at their unfinished promotion contracts. LIVE remains disabled.
