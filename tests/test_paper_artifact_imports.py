"""Actual isolated fixture/native imports with no pytest in runtime site-packages.

This exercises the import boundary, not a Docker build or performance envelope.
Runtime packages are linked from the existing noneditable test installation;
qualification helpers are copied to a separate explicit target directory.
"""

import importlib.metadata
import json
import os
import shutil
import subprocess
import venv
from pathlib import Path

from test_paper_runtime_artifact import ROOT


def package_roots(name):
    dist = importlib.metadata.distribution(name)
    base = Path(dist.locate_file('')).resolve()
    return {base / p.parts[0] for p in dist.files if p.parts[0] != '..'}


def test_separate_fixture_dependencies_do_not_enter_native_interpreter(tmp_path):
    env = tmp_path / 'runtime'
    venv.EnvBuilder(with_pip=False, symlinks=True).create(env)
    site = env / 'lib/python3.12/site-packages'
    names = {'autonomous-compounding-trader'}
    for lock in ('requirements-runtime.lock', 'requirements-build.lock'):
        names.update(line.split('==')[0] for line in (ROOT / lock).read_text().splitlines()
                     if line and not line.startswith('#'))
    for name in sorted(names):
        for path in package_roots(name):
            destination = site / path.name
            if not destination.exists():
                destination.symlink_to(path, target_is_directory=path.is_dir())
    source = tmp_path / 'image-support'
    source.mkdir()
    for name in ('scripts', 'tests', 'examples'):
        shutil.copytree(ROOT / name, source / name, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    shutil.copyfile(ROOT / 'requirements-qualification.lock', source / 'requirements-qualification.lock')
    helpers = source / 'qualification-deps'
    helpers.mkdir()
    for line in (ROOT / 'requirements-qualification.lock').read_text().splitlines():
        if line and not line.startswith('#'):
            for path in package_roots(line.split('==')[0]):
                destination = helpers / path.name
                if path.is_dir():
                    shutil.copytree(path, destination, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
                else:
                    shutil.copyfile(path, destination)
    # A deliberate source-level trap must never shadow the installed application.
    shutil.copytree(ROOT / 'app', source / 'app', ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    (source / 'app/__init__.py').write_text('raise AssertionError("SOURCE_APP_IMPORTED")\n')
    output = tmp_path / 'owner'
    output.mkdir(mode=0o700)
    code = '''
import asyncio, importlib.util, json, subprocess, sys
from pathlib import Path
assert sys.flags.isolated
assert importlib.util.find_spec('pytest') is None
source, output = map(Path, sys.argv[1:])
spec = importlib.util.spec_from_file_location('proof', source / 'scripts/paper-soak-proof.py')
proof = importlib.util.module_from_spec(spec)
spec.loader.exec_module(proof)
proof.fixture_imports()
import pytest, app
assert Path(pytest.__file__).is_relative_to(source / 'qualification-deps')
assert not Path(app.__file__).resolve().is_relative_to(source)
import soak_worker
settings, policy = proof.fixture_settings(output)
assert str(settings.execution.capital) == '1000'
assert settings.limits.quote_max_age_seconds == 10
from test_option_execution import NOW, owned
from app.options.process import run_option_process
with owned(output) as (engine, venue, _):
    snapshot = asyncio.run(run_option_process(venue, now=NOW, timeout_seconds=5)).snapshot
    assert snapshot is not None and snapshot.venue_id == venue.venue_id
    assert engine.reconcile(snapshot, now=NOW)['reconciled']
    assert snapshot.position is None
from test_option_execution import test_whole_partial_fills_exact_cash_no_replay_and_settled_sale_credit
for right in ('CALL', 'PUT'):
    lifecycle = output / right
    lifecycle.mkdir(mode=0o700)
    test_whole_partial_fills_exact_cash_no_replay_and_settled_sale_credit(lifecycle, right)
child = subprocess.run([sys.executable, '-I', '-c',
    "import app,importlib.util;assert importlib.util.find_spec('pytest') is None;print('RUNTIME_ONLY')"],
    check=True, text=True, capture_output=True, timeout=10)
assert child.stdout.strip() == 'RUNTIME_ONLY'
print(json.dumps({'status':'ISOLATED_IMPORTS_AND_NATIVE_SNAPSHOT_PASSED',
                  'runtime_pytest_visible':False, 'helpers_loaded_explicitly':True,
                  'native_snapshot_verified':True, 'source_app_shadowed':False,
                  'native_acceptance_lifecycles':['CALL','PUT'],
                  'python':sys.version.split()[0], 'scope':'LOCAL_IMPORT_CONTRACT_NOT_DOCKER'}))
'''
    result = subprocess.run([str(env / 'bin/python'), '-I', '-W', 'error', '-c', code,
                             str(source), str(output)], cwd=source,
                            env={**os.environ, 'PYTHONPATH': str(source), 'PYTEST_DISABLE_PLUGIN_AUTOLOAD': '1'},
                            text=True, capture_output=True, timeout=60, check=False)
    assert result.returncode == 0, result.stderr
    evidence = json.loads(result.stdout)
    assert evidence['status'] == 'ISOLATED_IMPORTS_AND_NATIVE_SNAPSHOT_PASSED'
    print(json.dumps(evidence, sort_keys=True))
