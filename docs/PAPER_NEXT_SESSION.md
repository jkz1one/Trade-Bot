# Current PAPER operator procedure

Updated November 29, 2026. [Engineering review](ENGINEERING_REVIEW_20261129.md)
and [work order](DELIVERY_PLAN.md) replace the previous entry-repeat recommendation.
No new soak, deployment, resume, halt reset or capacity change is requested now.
If a previously requested isolated test is already running or finished, preserve
it and its evidence; a result can inform diagnosis but does not automatically
qualify endurance or deployment. No host check is claimed without supplied output.

Last confirmed installed connected release is
`2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`. Preserve its account, enrollment, risk/AI
limits, timer and review hold. `fc6d41d` is an unqualified runtime candidate.

## Capacity inventory received; no repeat command

The [November 29 inventory](PAPER_HOST_CAPACITY_20261129.json) reports one CPU,
1.9 GiB total RAM, 1.0 GiB available with the three existing containers, no swap
and 9.5 GiB free disk. No PAPER/soak worker appears in that snapshot; it does not
reconfirm the timer, account or hold. The recommended next qualification envelope
is a **2-vCPU/4-GiB host with a 2-vCPU/2-GiB worker allowance**.

The [capacity decision and official sources](ENGINEERING_REVIEW_20261129.md#capacity-decision)
explain pricing/CPU-class tradeoffs and resize constraints. Exact plan/budget and
maintenance require the operator's decision. Host resizing alone does not change
the launcher's 1-GiB memory limit. Resource-contract and artifact-gate code must be
ready before a new qualification run. No resize, shutdown, limit change, cleanup
or new workload command is requested here. Offline architecture work can continue.

Current launcher source requires an explicit `--profile`; omitted profiles fail
before build or host mutation. This alone does not enforce promotion. Until the
review's architecture/capacity and artifact gates are resolved, do not treat any
short-test pass as instruction to launch duration. Original installed/check scripts
remain unchanged on the server.

[Historical operator procedures](https://github.com/jkz1one/Trade-Bot/blob/91003a833d24d4bc6e3acc2f4d6e66a03623d3e1/docs/PAPER_NEXT_SESSION.md) are retained for incident review,
not for copying old recovery/installation commands. Zero fills alone does not
establish failure; a running container alone does not establish a healthy feed.
