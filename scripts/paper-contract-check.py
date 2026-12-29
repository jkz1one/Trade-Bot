"""Inspect one retained DEGEN decision on the published copy. Never open the owner."""
import json
import sqlite3
import time
from contextlib import closing
from datetime import datetime
from decimal import Decimal
from pathlib import Path

DISPLAY = Path('/var/lib/trade-bot-dashboard-publish/connected-price-options-v1/options.db')
HANDOFF = Path('/root/paper-follow-1228/daily-handoff/previous-installation.json')
AT = '2026-12-29T15:55:16.320882+00:00'
OPEN = int(datetime.fromisoformat('2026-12-29T14:30:00+00:00').timestamp()) // 300
IDENTITY = 'INSTRUMENT_OR_ZERO_DTE_IDENTITY_INELIGIBLE'
DELTA = 'DELTA_RANGE_OR_DIRECTION_INELIGIBLE'


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def project(frame, result, policy):
    require(result['reason'] == 'NO_ADMITTED_CONTRACT', 'DECISION_CHANGED')
    pairs = [(s, p) for s, p in zip(result['scans'], result['read_plans'], strict=True)
             if s['symbol'] == 'SPY' and s['version'] == 'degen-completed-bars-v1']
    (scan, plan), = pairs
    setup, = [o for o in scan['observations'] if o['status'] == 'CONFIRMED']
    side = setup['right']
    require(side in ('CALL', 'PUT') and setup['family'] == 'ORB_CONTINUATION'
            and plan['symbol'] == 'SPY' and plan['evaluated_at'] == scan['evaluated_at'],
            'SETUP_CHANGED')
    inventory, = [i for i in frame['inventories'] if i['symbol'] == 'SPY']
    low, high = (Decimal(str(policy[k])) for k in ('minimum_abs_delta', 'maximum_abs_delta'))
    require(0 < low <= high <= 1 and 1 <= len(inventory['contracts']) <= 32, 'POLICY_OR_INVENTORY')
    rows = []
    for item in inventory['contracts']:
        instrument = item['instrument']
        c = instrument['contract']
        right = c['right']
        require(right in ('CALL', 'PUT') and c['underlying'] == 'SPY', 'CONTRACT_CHANGED')
        codes = plan['exclusions'].get(instrument['instrument_id'], [])
        delta = None if item['delta'] is None else Decimal(str(item['delta']))
        require(delta is None or abs(delta) <= 1, 'INVALID_DELTA')
        rows.append(dict(right=right, matches_setup=right == side,
                         same_day=c['expiration'] == inventory['expiration'] == AT[:10],
                         strike=str(Decimal(str(c['strike']))), delta=None if delta is None else str(delta),
                         observed=item['greek_provenance'] == 'OBSERVED',
                         sign_ok=None if delta is None else (delta > 0 if right == 'CALL' else delta < 0),
                         in_band=None if delta is None else low <= abs(delta) <= high,
                         identity_exclusion=IDENTITY in codes, delta_exclusion=DELTA in codes,
                         other_exclusions=len(set(codes) - {IDENTITY, DELTA})))
    return dict(symbol='SPY', confirmed=side, close=str(Decimal(str(scan['last_close']))),
                abs_delta_band=[str(low), str(high)], planned=len(plan['instruments']),
                no_eligible_metadata='NO_ELIGIBLE_METADATA' in plan['issues'], contracts=rows)


def inspect(path, binding):
    require(path.resolve(strict=True) == path and path.is_file(), 'DISPLAY_PATH')
    with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=0)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('PRAGMA trusted_schema=OFF')
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 32 * 1024 * 1024)
        deadline = time.monotonic() + 5
        db.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
        db.execute('BEGIN')
        receipt = json.loads(db.execute('SELECT payload FROM dashboard_snapshot WHERE id=1').fetchone()[0])
        require(receipt['binding_sha256'] == binding and len(binding) == 64
                and datetime.fromisoformat(receipt['published_at']) >= datetime.fromisoformat(AT),
                'PUBLICATION_MISMATCH')
        config = json.loads(db.execute('SELECT config_json FROM execution_option_runtime WHERE id=1').fetchone()[0])
        require(config['engine']['limits']['mode'] == 'PAPER', 'PAPER_REQUIRED')
        slots = db.execute('SELECT slot,status,reason FROM execution_option_runtime_slots '
                           'WHERE slot>=? AND slot<? ORDER BY slot', (OPEN, OPEN + 18)).fetchall()
        opening = [(OPEN + i, 'SKIPPED', 'RUNTIME_SLOT_NOT_OBSERVED') for i in range(6)]
        key = 'degen:' + str(OPEN + 17)
        rows = db.execute("SELECT inputs_json,result_json FROM execution_option_opportunities "
                          "WHERE (cycle_key=? OR cycle_key GLOB ?) AND started_at=? "
                          "AND status='COMPLETE' LIMIT 2", (key, key + ':portfolio:*', AT)).fetchall()
        require(len(rows) == 1, 'DECISION_UNAVAILABLE')
        frame, result = map(json.loads, rows[0])
        return dict(status='RETAINED_DECISION', at=AT, opening_six_skipped=slots[:6] == opening,
                    next_twelve_complete=[(s, t) for s, t, _ in slots[6:]] ==
                    [(OPEN + i, 'COMPLETE') for i in range(6, 18)],
                    **project(frame, result, config['strategy']['selection']))


if __name__ == '__main__':
    try:
        binding = json.loads(HANDOFF.read_text())['snapshot']['binding_sha256']
        output = inspect(DISPLAY, binding)
    except Exception as error:
        output = {'status': 'UNAVAILABLE', 'error': type(error).__name__}
        if type(error) is ValueError and str(error).isupper() and str(error).isidentifier():
            output['reason'] = str(error)
    print('PAPER_CONTRACT', json.dumps(output))
