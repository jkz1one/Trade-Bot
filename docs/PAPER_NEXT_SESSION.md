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

## Read the uncertain attempt once

The supplied saved report now confirms four completed round trips. The fifth
scheduled entry has a readable 99,319-byte result with status `UNKNOWN` and no
reason code. Missing or oversized JSON is ruled out for this entry. Native
snapshot success does not distinguish a failed acceptance from failure to record
its acknowledgement; both paths return `UNKNOWN` and preserve the entry halt.

Run this read-only block and return its output. It reads the exact attempted
order, its exception and recovery events, and its native timing. It does not
resubmit, reconcile, rerun trades or touch the deployed account. No fetch,
installation or new helper is required.

```bash
python3 -I - <<'PY'
import json, sqlite3
from pathlib import Path
p = Path('/var/lib/trade-bot-paper-soak/trade-bot-offline-soak-e88cb0623529-63hdzqjz/data/run/owner')
key = 'degen:5977368:portfolio:0'
with sqlite3.connect((p / 'options.db').as_uri() + '?mode=ro', uri=True) as db:
    db.row_factory = sqlite3.Row
    r = json.loads(db.execute('SELECT result_json FROM execution_option_opportunities WHERE cycle_key=?', (key,)).fetchone()[0])
    print('DECISION', json.dumps({k: r.get(k) for k in ('status','reason','client_id','prepared')}, indent=2))
    cid = r.get('client_id') or (r.get('prepared') or {}).get('client_id')
    rows = db.execute('SELECT client_id,status,attempted_at,order_id,observation_json FROM execution_portfolio_orders WHERE client_id=?', (cid,)).fetchall()
    print('ORDER', json.dumps([dict(x) for x in rows], indent=2))
    for row in db.execute('SELECT occurred_at,kind,payload FROM execution_events WHERE client_id=? ORDER BY sequence', (cid,)):
        v = json.loads(row['payload'])
        print('EVENT', row['occurred_at'], row['kind'], json.dumps({k: v[k] for k in ('error_class','reason','status','filled_quantity','fill_count','attempt_recovery') if k in v}))
with sqlite3.connect((p / 'options.db.timings.db').as_uri() + '?mode=ro', uri=True) as db:
    rows = db.execute("SELECT payload_json FROM execution_runtime_timings WHERE started_at>=? AND started_at<? AND json_extract(payload_json,'$.kind')='CYCLE' AND json_extract(payload_json,'$.slot')=?", ('2026-10-28T18:00:00', '2026-10-28T18:05:00', 5977368)).fetchall()
    print('CYCLE TIMING', json.dumps([json.loads(x[0]) for x in rows], indent=2))
PY
```

The original owner, enrollment, $1,000 PAPER bankroll, $1 daily and $5 total AI
budgets, risk limits, daily timer and review hold stay in place. The last confirmed
deployment remains `2d538b7f32afa7b6df09e7af0d3534e9e27f71e5`. LIVE is disabled.
