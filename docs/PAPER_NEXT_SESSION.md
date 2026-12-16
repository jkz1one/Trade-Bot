# Current PAPER operator procedure

December 16, 2026, New York. The `0126433` BUILD candidate stopped after its inner
combined workload passed. The parent recovery controller failed with
`ModuleNotFoundError` before recording lifetime memory evidence. The
[repair](PAPER_RECOVERY_IMPORT_20261216.md) passes 200 targeted local checks.
[Supplied host result](PAPER_COMBINED_HOST_20261216.json).

Use repaired harness `898963b97912abdcc03bd6034d416e91347c7828` with the **existing**
image `sha256:ac2738fce3ec56a41743985993341162c3371480d4a59a764fff3f99bca48cec`
and runtime `0126433ae39f4e960718caf771af5f3d63afe969`. No application rebuild is
needed. The old BUILD command is withdrawn. Preserve the failed candidate and
recovery evidence; this action creates a separate bounded diagnostic.

Run this one line in the existing root server terminal. It first reads the retained
Docker traceback and requires the specific `soak_memory` import failure reproduced
locally. If that confirmation fails, it prints the log and stops before a launch.
This confirms the host's missing module without another manual command round trip.

```bash
(set -euo pipefail; cd /opt/trade-bot-dashboard; python3 -I -c 'import json,pathlib,subprocess; p=pathlib.Path("/var/lib/trade-bot-paper-soak/trade-bot-recovery-check-8jhxpi2p"); h=json.loads((p/"host.json").read_text()); log=subprocess.check_output(["docker","logs","--tail","45",h["container_id"]],stderr=subprocess.STDOUT,text=True,timeout=20); expected="ModuleNotFoundError: No module named "+chr(39)+"soak_memory"+chr(39); ok=expected in log; print("CONFIRMED_SOAK_MEMORY_IMPORT_FAILURE" if ok else log); raise SystemExit(0 if ok else 1)'; harness_release=898963b97912abdcc03bd6034d416e91347c7828; runtime_checkout=/var/lib/trade-bot-paper-soak/trade-bot-candidate-wo6jkjco/source; test "$(git -C "$runtime_checkout" rev-parse HEAD)" = 0126433ae39f4e960718caf771af5f3d63afe969; git fetch origin slice2/robinhood-read-shadow; git merge-base --is-ancestor "$harness_release" FETCH_HEAD; test -z "$(git status --porcelain)" || { echo "Checkout has local changes."; exit 1; }; candidate_work=$(mktemp -d); trap 'git worktree remove "$candidate_work"' EXIT; git worktree add --detach "$candidate_work" "$harness_release"; python3 -I "$candidate_work/scripts/paper-candidate-check.py" start --checkout /opt/trade-bot-dashboard --runtime-checkout "$runtime_checkout" --image-id sha256:ac2738fce3ec56a41743985993341162c3371480d4a59a764fff3f99bca48cec --storage-profile row-checkpoint-v1)
```

Return the confirmation and launch JSON, especially `evidence_directory` and
`check_command`. Follow that one new run using its returned status command. If
there is any error or `LAUNCH_UNCONFIRMED`, inspect it rather than launching again.
The detached controller continues after disconnect and stops at the first failed
prerequisite. It verifies the existing image instead of building another one.

A fresh combined stage is required because the failed controller never recorded
container-lifetime memory. Require the unchanged full workload, all original time
margins, at least 20% cgroup memory headroom with no max/OOM events, both CALL/PUT
recovery cases, entry and repeated entry. Success is `BOUNDED_CHECKS_PASSED` with
all stage receipts reverified for the same image. Only then proceed through
reporting, uninterrupted 21,480-second duration and remaining release gates.

Preserve the original account, $1,000 PAPER bankroll, $1 daily/$5 total AI budgets,
risk limits, enrollment, timer, review hold and deployment. These are disposable
offline checks. Acceptance remains unmet; this procedure does not deploy or resume daily PAPER or LIVE.
