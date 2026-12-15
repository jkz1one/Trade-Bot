# Current PAPER operator procedure

December 15, 2026, New York. Follow `ewgdqr88` failed during duration after
5 hours 1 minute 36 seconds with `SOAK_DASHBOARD_UNAVAILABLE`. Its bounded candidate
and separate two-round-trip reporting checks passed. The production-image,
copy-migration and authentic-provider stages were not reached. The earlier launch
and December 15 provider scheduling instructions are superseded.

Runtime: `d2bbcb729c19161062c1b6d0bc1da817c7bd2399`.
Image: `sha256:6ef9af42bba7a3399ca642cf9cf4a3481c01a6e8b59a4be2f7199c68e9b02ab6`.
Failed follow helper: `1a89c1ba99676a50da743157a9511c66d9a46c3a`.
Duration evidence: `/var/lib/trade-bot-paper-soak/trade-bot-offline-soak-d2bbcb729c19-fcklt6qs`.

The [investigation](PAPER_DASHBOARD_FAILURE_20261215.md) found that the worker saved
a more specific dashboard error which the status helper omitted. Run this one
read-only action on the server and return its output. It reads existing evidence;
no Git fetch, install, restart or replacement run is needed.

```bash
python3 -I - <<'DIAGNOSTIC'
import json
from pathlib import Path
p = Path('/var/lib/trade-bot-paper-soak/trade-bot-offline-soak-d2bbcb729c19-fcklt6qs/data/run')
checks = {
    'progress.json': ('status', 'failure', 'dashboard_failure', 'failure_evidence', 'fixture_entry_failure', 'dashboard_reads', 'report_reads', 'entry_model_calls', 'cgroup_memory'),
    'latest-report.json': ('window_end', 'run_execution', 'account_total_fills', 'runtime_evidence', 'runtime_failures', 'publication_failures', 'run_issues'),
}
for name, keys in checks.items():
    f = p / name
    print(name)
    if f.exists():
        r = json.loads(f.read_text())
        print(json.dumps({k: r.get(k) for k in keys}, indent=2))
    else:
        print('MISSING')
f = p / 'worker.log'
print('WORKER LOG')
print(f.read_text()[-8000:] if f.exists() else 'MISSING')
DIAGNOSTIC
```

Preserve the failed evidence and its original helper/image. Native snapshot success
does not establish dashboard publication or reader success; tree RSS does not
establish container memory pressure. The last successful report is not a stopped
accounting audit. Inspect the saved failure before selecting a repair or another
duration attempt. A future authentic-provider check needs a new explicit session
handoff after the prerequisite gates pass.

The original account, enrollment, $1,000 PAPER bankroll, $1 daily/$5 total AI
budgets, risk limits, daily timer and review hold remain. Last confirmed deployment
is `2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`. This action does not deploy, resume
daily PAPER or enable LIVE. Full-release and connected operation remain unverified.
