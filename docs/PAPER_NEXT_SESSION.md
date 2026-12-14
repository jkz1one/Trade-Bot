# Current PAPER operator procedure

The [December 14 receipt](PAPER_DURATION_FAILURE_HOST_20261214.json) confirms that
candidate `nkxb6ltu` passed its bounded checks and reporting completed two round
trips. Duration then failed after 4 hours 47 seconds with
`Known fixture entry failed: OUTCOME_UNAVAILABLE`. Production-image, migration
and authentic-provider gates were not reached. The provider session date in the
record is a request, not proof of a scheduled or completed provider check.

Preserve the failed run, runtime `e88cb06`, image `905a55cc...` and earlier passing
evidence. Do not relaunch the follow controller, qualify the failed duration,
change limits or reset the account. The [diagnostic review](PAPER_DURATION_DIAGNOSTIC_20261214.md)
describes the specific unresolved evidence and the local diagnostic correction.

## Read the saved failure once

Run this read-only block and return its output. It reads the failed disposable
worker's report, traceback and result sizes; it does not rerun trades or touch
the deployed account. No fetch, installation or new helper is required.

```bash
python3 -I - <<'PY'
import json, sqlite3
from pathlib import Path
p = Path('/var/lib/trade-bot-paper-soak/trade-bot-offline-soak-e88cb0623529-63hdzqjz/data/run')
for name, keys in [('latest-report.json', ('first_decisions', 'decisions', 'run_execution', 'runtime_failures', 'publication_failures')), ('progress.json', ('failure', 'failure_evidence', 'fixture_entry_cycle', 'entry_model_calls'))]:
    f = p / name
    r = json.loads(f.read_text()) if f.exists() else {}
    print(name, json.dumps({k: r.get(k) for k in keys}, indent=2))
f = p / 'worker.log'
print('WORKER LOG', f.read_text()[-5000:] if f.exists() else 'Missing worker.log')
with sqlite3.connect((p / 'owner/options.db').as_uri() + '?mode=ro', uri=True) as db:
    print('RECENT RESULT SIZES', db.execute('SELECT cycle_key,status,length(CAST(result_json AS BLOB)) FROM execution_option_opportunities ORDER BY rowid DESC LIMIT 6').fetchall())
PY
```

The original owner, enrollment, $1,000 PAPER bankroll, $1 daily and $5 total AI
budgets, risk limits, daily timer and review hold stay in place. The last confirmed
deployment remains `2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`. LIVE is disabled.
