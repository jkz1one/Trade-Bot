"""Operator-side offline rehearsal. Default offline. Explicit one-shot pre-start PAPER coverage mode."""
import fcntl
import runpy
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import sys
import hashlib

IMAGE = 'sha256:592e1c417cbbc6b2c6eae6bdc5e3d37a526523504ebb19e919555b8bdb1580a2'
FILES = ('app/mixed/strike_probe.py', 'app/mixed/session_capture.py', 'app/mixed/strike_shadow.py',
         'tests/test_strike_shadow.py', 'tests/fixtures/robinhood_read_schemas.json')

CHECK = """
import sys, unittest
from datetime import timedelta
from types import SimpleNamespace
import app.mixed
app.mixed.__path__ = ['/tmp/probe/app/mixed', *app.mixed.__path__]
sys.path.insert(0, '/tmp/probe/tests')
import test_strike_shadow as cases
from app.mixed import session_capture, strike_shadow, strike_probe
from app.options import read_cli, schema_artifact
from app.options.engine import fingerprint
from app.mixed.simulation_catalog import instruments
from app.robinhood.schedule import XNYSCalendar
for mod in (session_capture, strike_shadow, strike_probe):
    if not mod.__file__.startswith('/tmp/probe/'):
        raise RuntimeError('SOURCE_BINDING')
suite = unittest.defaultTestLoader.loadTestsFromModule(cases)
result = unittest.TextTestRunner().run(suite)
if not result.wasSuccessful() or result.skipped or not result.testsRun:
    raise RuntimeError('TEST_FAILURE')
cal = XNYSCalendar().calendar
if not cal.is_session('2026-12-31'):
    raise RuntimeError('SESSION')
fixture = cases.Listings('test_split_pairs')
fixture.setUp()
listing = fixture.listing()
policy = SimpleNamespace(stocks=[SimpleNamespace(symbol=s) for s in ('SPY','QQQ')])
normalized = instruments(policy, listing, cases.now.date(), cal)
probe = cases.Shadow('test_wire_batch')
probe.setUp()
probe.native_setup()
at = cases.now + timedelta(seconds=5)
scans = [s.model_copy(update={'evaluated_at': at}) for s in probe.scans]
selection = strike_shadow.comparison(scans, normalized, listing['fixed_ids'],
                                     protected_ids=(), listed_at=listing['listed_at'], now=at)
request = strike_shadow.quote_request(selection)
if (len(request.instrument_ids) != 8 or len(request.calls) != 1
        or selection['symbols']['SPY']['rotating']['PUT'] != 'SPY-736-put'
        or selection['symbols']['QQQ']['rotating']['CALL'] != 'QQQ-622-call'):
    raise RuntimeError('IDENTITIES')
print('SHADOW_OK', result.testsRun)
"""


def bootstrap(payload):
    """Use the same verified in-container source tree in both modes."""
    expected = hashlib.sha256(payload.encode()).hexdigest()
    return f"""
import hashlib, json, sys
from pathlib import Path
raw = sys.stdin.buffer.read(4*1024*1024+1)
if len(raw) > 4*1024*1024 or hashlib.sha256(raw).hexdigest() != {expected!r}:
    raise RuntimeError('SOURCE_TRANSPORT')
files = json.loads(raw)
if tuple(files) != {FILES!r}:
    raise RuntimeError('SOURCE_NAMES')
root = Path('/tmp/probe')
root.mkdir(mode=0o700)
for name, source in files.items():
    dest = root / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(source.encode())
"""


def preflight(revision, observe=False):
    if not re.fullmatch('[0-9a-f]{40}', revision):
        raise ValueError('REVISION')
    files = {name: subprocess.check_output(['git', 'show', revision + ':' + name],
                                           timeout=5).decode() for name in FILES}
    payload = json.dumps(files, ensure_ascii=True)
    if observe:
        return connect(payload, revision)
    output = subprocess.check_output([
        'docker', 'run', '-i', '--rm', '--pull=never', '--network=none', '--read-only',
        '--cap-drop=ALL', '--security-opt=no-new-privileges', '--pids-limit=64',
        '--memory=1g', '--memory-swap=1g', '--cpus=1', '--ulimit', 'core=0',
        '--tmpfs', '/data:rw,noexec,nosuid,size=1m', '--tmpfs', '/tmp:rw,noexec,nosuid,size=16m',
        '--env', 'OPENBLAS_NUM_THREADS=1', '--entrypoint', 'timeout', IMAGE,
        '45s', 'python', '-B', '-c', bootstrap(payload) + CHECK], input=payload, text=True, timeout=60)
    match = re.fullmatch(r'SHADOW_OK ([1-9][0-9]*)\n', output)
    if not match:
        raise ValueError('RECEIPT')
    return dict(status='SYNTHETIC_IMAGE_PASSED', tests=int(match[1]), revision=revision,
                image=IMAGE, provider_calls=0, live_enabled=False, deployed=False)


REASONS = frozenset('''SOURCE_BINDING SESSION POLICY_BINDING CATALOG_RECEIPT WINDOW_OR_MODE
BUDGET_OR_CATALOG MORNING_BINDING TERMS_CHANGED BATCH_BINDING BAR_COVERAGE BAR_AGE
BOOK_OR_CLOCK READ_BOUND READ_FAILED LISTING_WINDOW MORNING_IDENTITY MORNING_PAIR
PAGE_BINDING AMBIGUOUS_LISTING BASELINE_CHANGED STRIKE_LISTING_INVALID STRIKE_LISTING_EMPTY
STRIKE_LISTING_EMPTY_CALL STRIKE_LISTING_EMPTY_PUT
STRIKE_LISTING_CURSOR_REPEATED STRIKE_LISTING_PAGE_LIMIT LISTING_IDENTITY DUPLICATE_SIDE
BASELINE_PAIR_REQUIRED COMPARISON_OVER_CAPACITY NOT_READY WINDOW CAPTURE_PATH'''.split())


def failure(stdout, out):
    # Report only local enums and known request labels. Never relay exception text.
    result = dict(step='SETUP', reason='UNCLASSIFIED')
    labels = [f'{symbol}-paired-strikes-{page}' for symbol in ('spy','qqq') for page in range(1,5)]
    for name in labels + ['history','quotes']:
        if (out/(name+'-plan.json')).is_file():
            result['step'] = name
    try:
        receipt = json.loads(stdout)
        if receipt['reason'] in REASONS:
            result['reason'] = receipt['reason']
        if type(receipt['line']) is int and 0 < receipt['line'] <= 10000:
            result['line'] = receipt['line']
    except (ValueError, KeyError, TypeError):
        pass
    return result


ENTRY = """
import sys, app.mixed
app.mixed.__path__ = ['/tmp/probe/app/mixed', *app.mixed.__path__]
from app.mixed import strike_probe, strike_shadow, session_capture
try:
    for mod in (strike_probe, strike_shadow, session_capture):
        if not mod.__file__.startswith('/tmp/probe/'):
            raise RuntimeError('SOURCE_BINDING')
    strike_probe.run(sys.argv[1])
except Exception as error:
    import json
    reason = str(error) if type(error) is ValueError and str(error) in sys.argv[2].split() else 'UNCLASSIFIED'
    trace, line = error.__traceback__, 0
    while trace:
        if trace.tb_frame.f_code.co_filename == strike_probe.__file__:
            line = trace.tb_lineno
        trace = trace.tb_next
    print(json.dumps(dict(status='BLOCKED', reason=reason, line=line)))
    sys.exit(1)
"""


def ready(status, now):
    state = status['operation']
    target = '2026-12-31'
    day = state['days'][target]
    receipt = day['receipt']
    binding = day['degen_review']
    if (not datetime(2026,12,31,14,50,tzinfo=timezone.utc) <= now < datetime(2026,12,31,14,51,tzinfo=timezone.utc)
            or not 0 <= (now-datetime.fromisoformat(state['updated_at'])).total_seconds() < 100
            or status['paused'] is not False or status['activation_pending'] is not False
            or state['status'] != 'READY' or state['live_enabled'] is not False
            or state['schedule']['target_session'] != target
            or datetime.fromisoformat(state['schedule']['start_at']) != datetime(2026,12,31,15,tzinfo=timezone.utc)
            or day.get('launch_attempted') or day.get('done') or day['failures']
            or day['run_id'] != 'daily-20261231' or receipt['target_session'] != target
            or receipt['live_enabled'] is not False or binding['receipt'] != receipt
            or status['config']['image_id'] != IMAGE or binding['image_id'] != IMAGE):
        raise ValueError('NOT_READY')
    return day


def connect(payload, revision):
    if not 0 <= (datetime.now(timezone.utc)-datetime(2026,12,31,14,50,tzinfo=timezone.utc)).total_seconds() < 60:
        raise ValueError("WINDOW")
    daily = runpy.run_path('/opt/trade-bot-dashboard/scripts/paper-daily.py')
    host = daily['host']
    with (daily['HOME']/'controller.lock').open('rb') as controller, host.LOCK.open('rb') as session:
        for handle in (controller, session):
            host.private(Path(handle.name))
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        status = daily['main'](['status'])
        day = ready(status, datetime.now(timezone.utc))
        host.no_active_session()
        morning = Path(day['degen_capture'])
        if morning.parent != Path('/root') or not morning.name.startswith('trade-bot-options-proof-'):
            raise ValueError('CAPTURE_PATH')
        host.private(morning, True)
        receipt = day['receipt']
        matches = []
        for path in (host.PROFILE_HOME/'sessions').glob('2026-12-31-daily-20261231-prep-*/prepared.json'):
            if daily['read'](path) == dict(receipt, policy_path=str(path.parent/'policy.json')):
                matches.append(path.parent/'policy.json')
        policy, = matches
        runtime = host.STATE/'owner/runtime.json'
        daily['require_degen_catalog'](daily['read'](runtime), daily['read'](policy), '2026-12-31')
        host.private(host.AUTH, True)
        for filename in ('robinhood-oauth.json', 'discovery.json'):
            host.private(host.AUTH/filename)
        out = Path('/root/paper-strike-20261231')
        out.mkdir(mode=0o700)
        daily['save'](out/'reservation.json', dict(revision=revision, image=IMAGE, receipt=receipt))
        command = ['docker', 'run', '--rm', '--pull=never', '--network=bridge', *host.isolation(),
                   '-i', *host.mount(morning, '/morning'),
                   *host.mount(policy, '/policy.json'), *host.mount(runtime, '/runtime.json'),
                   *host.mount(host.AUTH, '/auth', False), *host.mount(host.AUTH/'discovery.json','/auth/discovery.json'),
                   *host.mount(out, '/out', False), '--entrypoint', 'timeout', IMAGE,
                   '-k','5s','165s','python','-IB','-c',bootstrap(payload)+ENTRY,receipt['policy_sha256'],' '.join(sorted(REASONS))]
        proc = subprocess.run(command, input=payload, timeout=190, capture_output=True, text=True)
        result = dict(status='BLOCKED', exit_code=proc.returncode, live_enabled=False)
        if proc.returncode == 0:
            record = daily['read'](out/'summary.json')
            if record['status'] == 'COVERAGE_ONLY' and record['execution_authority'] is False:
                result.update({k: record[k] for k in ('status','symbols','calls','subjects')})
        else:
            result.update(failure(proc.stdout, out))
        daily['save'](out/'result.json', result)
        return result


def clock_review(revision, *, candidate=False, sequential=False):
    if not re.fullmatch('[0-9a-f]{40}', revision):
        raise ValueError('REVISION')
    script = subprocess.check_output(['git','show',revision+':scripts/paper-clock-review.py'], timeout=5)
    if candidate or sequential:
        # Both files come from the same pinned tree. Only the isolated reader runs them.
        helper = subprocess.check_output(['git','show',revision+':app/mixed/quote_clock.py'], timeout=5)
        script = helper + b'\n' + script
    if sequential:
        script = b'SEQUENTIAL = True\n' + script
    source = Path('/var/lib/trade-bot-connected/collector')
    if source.resolve(strict=True) != source or (source/'collector.db').is_symlink():
        raise ValueError('COLLECTOR_PATH')
    result = subprocess.run([
        'docker','run','-i','--rm','--pull=never','--network=none','--read-only',
        '--user','0:0','--cap-drop=ALL','--security-opt=no-new-privileges','--pids-limit=64',
        '--cpus=1','--memory=1g','--memory-swap=1g','--ulimit','core=0',
        '--tmpfs','/tmp:rw,noexec,nosuid,size=32m','--env','TRADER_LIVE_ENABLED=false',
        '--env','OPENBLAS_NUM_THREADS=1','--mount',f'type=bind,src={source},dst=/collector,readonly',
        '--entrypoint','timeout',IMAGE,'-k','3s','180s' if sequential else '75s','python','-IB','-'],
        input=script, capture_output=True, timeout=195 if sequential else 90, check=True)
    if not result.stdout.startswith(b'PAPER_CLOCK ') or len(result.stdout)>16384:
        raise ValueError('CLOCK_RECEIPT')
    return json.loads(result.stdout.split(b' ',1)[1])


if __name__ == '__main__':
    if sys.argv[2:] == ['--sequence-clock']:
        print('PAPER_CLOCK', json.dumps(clock_review(sys.argv[1], sequential=True)), flush=True)
        raise SystemExit(0)
    if sys.argv[2:] == ['--compare-clock']:
        print('PAPER_CLOCK', json.dumps(clock_review(sys.argv[1], candidate=True)), flush=True)
        raise SystemExit(0)
    if sys.argv[2:] == ['--review-1230']:
        try:
            print('PAPER_CLOCK', json.dumps(clock_review(sys.argv[1])), flush=True)
        except Exception as error:
            print('PAPER_CLOCK', json.dumps(dict(status='UNAVAILABLE', error=type(error).__name__)), flush=True)
        sys.argv.pop()
    if len(sys.argv) != 2 and sys.argv[2:] != ['--observe-1231']:
        raise SystemExit('Expected revision and optional --observe-1231')
    try:
        print('PAPER_STRIKE', json.dumps(preflight(sys.argv[1], len(sys.argv) == 3)))
    except Exception as error:
        reason = str(error) if type(error) is ValueError and str(error) in REASONS else 'HOST_CHECK'
        print('PAPER_STRIKE', json.dumps(dict(status='BLOCKED', error=type(error).__name__,
                                             reason=reason, live_enabled=False)))
        raise SystemExit(1)
