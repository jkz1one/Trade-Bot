# Current PAPER operator procedure

December 17, 2026, New York. **Review hold. Read the stopped CALL evidence only.**

[Candidate `7ujqcjsv` failed](PAPER_SPLIT_RECOVERY_HOST_20261217.json).
The pinned image is confirmed. The financial fixture reconciled six round trips
flat and peak memory left 30.91% headroom through the stop. The first recovery
case failed with `UNEXPECTED_LIFECYCLE_PROCESS_EXIT`. The worker's code 1
does not identify the child, its expected exit or the reason it stopped.

## Read the failed phase once

Use this one line on the server if the phase output has not already been sent.
It reads the existing case receipt, selected child fields when present and the
last 12,000 bytes of the matching log. It prints file names, line numbers and
code-like labels from the traceback. No checkout, database or service action.

```bash
(cd /var/lib/trade-bot-paper-soak/trade-bot-recovery-check-evm004a1/data/call && python3 -IB -c 'import json,re;from pathlib import Path as P;r=json.loads(P("result.json").read_text());print(r["phases"],r.get("phase_failure"),sep="\n");p=r["phases"][-1]["phase"];assert p in ("prepare","trade","recover","protect");f=P(p+".json");v=json.loads(f.read_text()) if f.exists() else {};print({k:v[k] for k in ("status","active_operation","error_class","capture_attempts","report_reads","publications") if k in v});f=P(p+".log");s=f.open("rb");s.seek(max(0,f.stat().st_size-12000));t=s.read(12000).decode(errors="replace");print(re.findall(r"([\w-]+\.py)\x22, line (\d+)",t)[-12:],re.findall(r"\b[A-Z][A-Z0-9]+(?:_[A-Z0-9]+)+\b",str(v.get("error",""))+t[-300:])[:10])')
```

Send the short output or any read error. Keep the full log and all databases
on the server. Preserve `trade-bot-candidate-7ujqcjsv`,
`trade-bot-recovery-check-evm004a1` and all earlier evidence including
`trade-bot-candidate-7g8es9kl` and `trade-bot-recovery-check-_6xuy8vn`.
Do not edit a retained checkout, repeat the launch, restart the service or
remove any files. The [updated summary](PAPER_SPLIT_RECOVERY_20261217.md)
does not replace the pinned reader.

## Before progressing

Isolate and reproduce the child failure before selecting a correction.
No new host run is authorized here. Any later apparent pass requires
[reverification](PAPER_RECEIPT_VALIDATION_20261217.md#operator-measurements)
of all three receipts against the same immutable image, including the full
workload, original entry, dashboard and publication margins, at least 20%
cgroup headroom, zero max/OOM events, both CALL/PUT recoveries, single
entry and the three-trial entry series. Reporting, uninterrupted 21,480-second
duration and the remaining release gates follow in order.

Preserve the original account, $1,000 PAPER bankroll, $1 daily/$5 total AI
budgets, risk limits, enrollment, paused scheduler, review hold and deployment.
No daily PAPER resumption, broker writes or LIVE operation is authorized.
