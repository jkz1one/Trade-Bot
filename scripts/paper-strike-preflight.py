"""Operator-side offline rehearsal. Read only four pinned files into a private scratch directory."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

IMAGE = 'sha256:592e1c417cbbc6b2c6eae6bdc5e3d37a526523504ebb19e919555b8bdb1580a2'
FILES = ('app/mixed/session_capture.py', 'app/mixed/strike_shadow.py',
         'tests/test_strike_shadow.py', 'tests/fixtures/robinhood_read_schemas.json')

CHECK = """
import sys, unittest
from datetime import timedelta
from types import SimpleNamespace
import app.mixed
app.mixed.__path__ = ['/probe/app/mixed', *app.mixed.__path__]
sys.path.insert(0, '/probe/tests')
import test_strike_shadow as cases
from app.mixed import session_capture, strike_shadow
from app.mixed.simulation_catalog import instruments
from app.robinhood.schedule import XNYSCalendar
for mod in (session_capture, strike_shadow):
    if not mod.__file__.startswith('/probe/'):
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


def preflight(revision):
    if not re.fullmatch('[0-9a-f]{40}', revision):
        raise ValueError('REVISION')
    with tempfile.TemporaryDirectory(dir='/tmp') as root:
        for name in FILES:
            dest = Path(root, name)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(subprocess.check_output(['git', 'show', revision + ':' + name], timeout=5))
        output = subprocess.check_output([
            'docker', 'run', '--rm', '--pull=never', '--network=none', '--read-only',
            '--cap-drop=ALL', '--security-opt=no-new-privileges', '--pids-limit=64',
            '--memory=1g', '--memory-swap=1g', '--cpus=1', '--ulimit', 'core=0',
            '--tmpfs', '/data:rw,noexec,nosuid,size=1m', '--tmpfs', '/tmp:rw,noexec,nosuid,size=16m',
            '--mount', f'type=bind,src={root},dst=/probe,readonly',
            '--env', 'OPENBLAS_NUM_THREADS=1', '--entrypoint', 'timeout', IMAGE,
            '45s', 'python', '-B', '-c', CHECK], text=True, timeout=60)
    match = re.fullmatch(r'SHADOW_OK ([1-9][0-9]*)\n', output)
    if not match:
        raise ValueError('RECEIPT')
    return dict(status='SYNTHETIC_IMAGE_PASSED', tests=int(match[1]), revision=revision,
                image=IMAGE, provider_calls=0, live_enabled=False, deployed=False)


if __name__ == '__main__':
    print('PAPER_STRIKE', json.dumps(preflight(sys.argv[1])))
