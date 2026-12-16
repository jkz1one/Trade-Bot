# Current PAPER operator procedure

December 16, 2026, New York. Run one bounded target-host diagnostic of reviewed
candidate `0126433ae39f4e960718caf771af5f3d63afe969`. Runtime and harness use that same
commit. The old `88eb887` launch is withdrawn. This candidate is **not qualified**:
the repaired local small run completed six round trips, 72 slots and 90 concurrent
publication/read observations, then failed 2x native-entry margin. A separate
cold-worker/private-build publication probe also timed out.

[Investigation](PAPER_INTEGRATED_RELIABILITY_20261215.md) and
[exact validation](PAPER_INTEGRATED_RELIABILITY_VALIDATION_20261216.json) retain the
failures, affected regression passes and implementing-agent review. CPU affinity
in the local executor cannot establish the target Docker quota, cgroup memory or
disk performance. This diagnostic is the next necessary capacity discriminator;
it does not waive any gate.

Run this one line in the existing root server terminal:

```bash
(set -euo pipefail; cd /opt/trade-bot-dashboard; candidate_release=0126433ae39f4e960718caf771af5f3d63afe969; git fetch origin slice2/robinhood-read-shadow; git merge-base --is-ancestor HEAD "$candidate_release"; git merge-base --is-ancestor "$candidate_release" FETCH_HEAD; test -z "$(git status --porcelain)" || { echo "Checkout has local changes."; exit 1; }; candidate_work=$(mktemp -d); trap 'git worktree remove "$candidate_work"' EXIT; git worktree add --detach "$candidate_work" "$candidate_release"; python3 -I "$candidate_work/scripts/paper-candidate-check.py" start --checkout /opt/trade-bot-dashboard --storage-profile row-checkpoint-v1)
```

Return the launch JSON, especially `evidence_directory` and `check_command`.
The detached service retains its own checkout and continues after disconnect.
Use that returned check command for the same run. A build can take up to twenty
minutes; the first combined workload has its own twenty-minute bound. Recovery
and repeated-entry checks run afterward only if prerequisites pass.

The controller builds one immutable production image at 2 CPU/2 GiB and stops at
the first failed stage. Its combined gate requires 2,500 native input pairs,
10,000 snapshots, six native round trips, all 72 decision slots, paid-call
accounting, concurrent publication/read overlap, 2x entry margin, first-attempt
captures, 20% observation-time margin and 20% container-lifetime memory headroom.
It also requires a fresh verified reader, unchanged-source checkpoint proof and
three private-build delays with exclusive native-writer probes on a source
padded to at least 256 MiB. Padding is synthetic capacity data. CALL/PUT recovery,
single entry and repeated entry remain separate mandatory stages.

Success is `BOUNDED_CHECKS_PASSED` with all verified stage receipts. Failure,
interruption or `LAUNCH_UNCONFIRMED` requires inspection of retained evidence,
not another launch. Native startup and cold financial-proof replay are the two
known local margin risks to distinguish on this host. Do not start endurance
until this exact image passes; afterward reuse it for reporting, the uninterrupted
21,480-second session and the remaining migration/authentic-provider gates.

The command creates disposable offline fixtures. It does not mount or reset the
original account, deploy, clear the review hold, resume daily PAPER or enable LIVE.
Preserve the $1,000 PAPER bankroll, $1 daily/$5 total AI budgets, risk limits,
enrollment and timer. Last confirmed deployment remains
`2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`.
