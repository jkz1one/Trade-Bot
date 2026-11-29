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

## Host-only information needed for sizing

One read-only inventory is enough for the initial hardware decision. It changes
nothing and does not start a workload. This idle snapshot cannot identify past
peak contention; combine it with retained cgroup/test evidence. Paste the output:

```bash
date -u '+UTC: %Y-%m-%d %H:%M:%S'
lscpu | grep -E '^(CPU\(s\)|On-line CPU|Model name|Thread\(s\)|Core\(s\)|Socket\(s\)|Hypervisor vendor):'
free -h
df -h / /var/lib/docker /var/lib/trade-bot-paper-soak
docker stats --no-stream --format 'Container={{.Name}} CPU={{.CPUPerc}} Memory={{.MemUsage}} PIDs={{.PIDs}}'
```

Current launcher source requires an explicit `--profile`; omitted profiles fail
before build or host mutation. This alone does not enforce promotion. Until the
review's architecture/capacity and artifact gates are resolved, do not treat any
short-test pass as instruction to launch duration. Original installed/check scripts
remain unchanged on the server.

[Historical operator procedures](https://github.com/jkz1one/Trade-Bot/blob/91003a833d24d4bc6e3acc2f4d6e66a03623d3e1/docs/PAPER_NEXT_SESSION.md) are retained for incident review,
not for copying old recovery/installation commands. Zero fills alone does not
establish failure; a running container alone does not establish a healthy feed.
