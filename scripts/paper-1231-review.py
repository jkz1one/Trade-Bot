"""Read-only December 31 incident triage. No Docker, OAuth, account or network."""
from collections import Counter
from datetime import datetime, UTC
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
import subprocess
import time

ROOT = Path('/root/paper-strike-20261231')
STEM = 'spy-paired-strikes-1'
TIMER = 'apt-daily-upgrade.timer'
UNIT = 'paper-clock-offline-1231.service'


def load(name):
    path = ROOT / (name + '.json')
    if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_size > 8*1024**2:
        raise ValueError()
    return json.loads(path.read_bytes())


def positive(value, expected=None):
    try:
        n = Decimal(str(value))
        return n.is_finite() and n > 0 and (expected is None or n == expected)
    except InvalidOperation:
        return False


def listing():
    failure, reservation = load('result'), load('reservation')
    if (failure.get('step') != STEM or failure.get('reason') != 'STRIKE_LISTING_INVALID'
            or failure.get('live_enabled') is not False
            or reservation['revision'] != 'b7e4c04e81306b78113603c53230872e49b71c3e'):
        raise ValueError()
    request, capture = load(STEM+'-plan'), load(STEM)
    result = capture['result']
    call, = request['calls']
    args = call['arguments']
    if (capture['status'] != 'COMPLETE' or capture['execution_authority'] is not False
            or capture['operation'] != 'capture' or result['status'] != 'COMPLETE'
            or call['tool'] != 'get_option_instruments' or call['label'] != 'spy-paired-listed-strikes'
            or args != dict(chain_id=args['chain_id'], expiration_dates='2026-12-31',
                            state='active', tradability='tradable')):
        raise ValueError()
    pages = result['observations']
    if result['plan'] != request or len(pages) != 1:
        return dict(check='PLAN_OR_PAGE_COUNT', pages=len(pages), same_plan=result['plan']==request)
    receipt, = pages
    if (receipt['tool'] != call['tool'] or receipt['label'] != call['label']
            or receipt['completed'] is not True or receipt['raw'].get('isError', False) is not False):
        raise ValueError()
    data = receipt['raw']['structuredContent']['data']
    rows = data.get('instruments')
    if rows is None:
        rows = []
    if not isinstance(rows, list):
        raise ValueError()
    issues, ids, sides = Counter(), set(), Counter()
    first = 'EMPTY' if not rows else 'PAGE_LIMIT' if len(rows) > 256 else None
    expected = dict(chain_id=args['chain_id'], chain_symbol='SPY', expiration_date='2026-12-31',
                    state='active', tradability='tradable', underlying_type='equity')
    for row in rows:
        # The reviewed instruments schema allows a null element. The probe
        # rejects it in checked_contract before inspecting any fields.
        if row is None:
            first = first or 'null_row'
            issues['null_row'] += 1
            sides['other'] += 1
            continue
        side = row.get('type')
        bad = [key for key, value in expected.items() if row.get(key) != value]
        sides[side if side in ('call','put') else 'other'] += 1
        if side not in ('call','put'):
            bad.append('type')
        if not positive(row.get('trade_value_multiplier'), 100):
            bad.append('multiplier')
        if not positive(row.get('strike_price')):
            bad.append('strike')
        if row['id'] in ids:
            bad.append('duplicate_id')
        ids.add(row['id'])
        if bad and not first:
            first = bad[0]
        issues.update(bad)
    return dict(check=first or 'UNEXPLAINED', rows=len(rows), cap=256, sides=sides,
                next_page=bool(data.get('next')), mismatches=issues)


def read(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=5).stdout.strip()


def stamp(usec):
    return datetime.fromtimestamp(usec/1_000_000, UTC).isoformat(timespec='seconds')


def timer(name):
    raw = read('busctl','--system','get-property','org.freedesktop.systemd1',
               '/org/freedesktop/systemd1/unit/apt_2ddaily_2dupgrade_2etimer',
               'org.freedesktop.systemd1.Timer', name)
    if not re.fullmatch(r't [0-9]{1,20}', raw):
        return 'INVALID_WIRE'
    n = int(raw[2:])
    if n == 0:
        return 'ZERO'
    if n >= 2**64-1:
        return 'UNAVAILABLE'
    return dict(utc=stamp(n), future=n > time.time_ns()//1000)


def events():
    lines = read('journalctl','--no-pager','-o','json','--since=2026-12-31 05:00:00 UTC',
                 '--until=2026-12-31 09:00:00 UTC','-u',UNIT,'-u',TIMER,
                 '-u','apt-daily-upgrade.service','-n','80')
    out = []
    for line in lines.splitlines():
        item = json.loads(line)
        message = item.get('MESSAGE')
        unit = item.get('UNIT') or item.get('_SYSTEMD_UNIT')
        if not isinstance(message,str):
            continue
        if unit == UNIT and message.startswith('PAPER_OFFLINE '):
            kind = json.loads(message[14:]).get('step')
            if kind not in ('WAIT_MAINTENANCE','BLOCKED'):
                continue
        elif unit in (TIMER, 'apt-daily-upgrade.service'):
            kind = next((k for k in ('Starting','Started','Stopping','Stopped','Finished','Failed','Reloading')
                         if message.startswith(k+' ')), None)
            if not kind:
                continue
            kind = ('timer_' if unit == TIMER else 'service_') + kind
        else:
            continue
        out.append([stamp(int(item['__REALTIME_TIMESTAMP'])), kind])
    return out[-15:]


def review():
    out = dict(provider_calls=0, live_enabled=False)
    for key, fn in [('listing', listing), ('events', events), ('next', lambda:timer('NextElapseUSecRealtime')),
                    ('last',lambda:timer('LastTriggerUSec')), ('claim', lambda:
                     Path('/var/lib/trade-bot-paper-soak/trade-bot-clock-build-j7_9q6pu/offline-claim').exists())]:
        try:
            out[key] = fn()
        except Exception as error:
            out[key] = dict(unavailable=type(error).__name__)
    return out


if __name__ == '__main__':
    print('PAPER_REVIEW', json.dumps(review()))
