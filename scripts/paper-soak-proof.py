"""Seal/recheck one disposable soak's stopped owner inside its pinned image.

The host supplies the artifact manifest read-only. Fixture settings are rebuilt
from the image, not accepted from a success flag or from the stored journal.
This is offline fixture evidence, never permission to install or resume PAPER.
"""

import argparse
import hashlib
import importlib.machinery
import importlib.metadata
import importlib.util
import json
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def fixture_imports():
    """Expose only the in-image fixture namespace, not the app source checkout."""
    dependencies = ROOT / 'qualification-deps'
    if dependencies.is_dir():
        # Append, never shadow the standard library or runtime site-packages.
        # Native children use a new isolated interpreter and never inherit this.
        if str(dependencies) not in sys.path:
            sys.path.append(str(dependencies))
        for line in (ROOT / 'requirements-qualification.lock').read_text().splitlines():
            if line and not line.startswith('#'):
                name, version = line.split('==')
                if importlib.metadata.version(name) != version:
                    raise ValueError('QUALIFICATION_DEPENDENCY_MISMATCH')
    spec = importlib.machinery.PathFinder.find_spec('tests', [str(ROOT)])
    if spec is None:
        raise ValueError('IN_IMAGE_FIXTURE_NAMESPACE_REQUIRED')
    sys.modules['tests'] = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(ROOT / 'tests'))


def module(name):
    spec = importlib.util.spec_from_file_location(name.replace('-', '_'), ROOT / 'scripts' / (name + '.py'))
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def fixture_settings(output):
    from test_combined_session_feed import combined
    from test_contract_catalog import captures

    settings, policy = combined(captures.__wrapped__())
    raw = settings.model_dump()
    raw['limits']['population_id'] = 'offline-duration-capacity-v1'
    raw['key_file'] = str(output / 'synthetic-key')
    raw['runtime']['feed_file'] = str(output / 'collector/feed.json')
    settings = type(settings).model_validate(raw)
    policy = type(policy).model_validate(
        policy.model_dump() | {'population_id': settings.limits.population_id})
    return settings, policy


def contract(output, manifest, *, trial=None):
    """Check the effective fixture configuration, including its unique venue."""
    from app.execution import checkpoint
    from app.options.engine import OptionJournal

    host = module('paper-soak-host')
    terminal = module('paper-terminal-evidence')
    host.checked_manifest(manifest)
    if host.artifact_inputs(ROOT, kind=manifest.get('artifact_kind')) != manifest['artifact_inputs_sha256']:
        raise ValueError('QUALIFICATION_HARNESS_CHANGED')
    profile = manifest['profile']
    if (profile == 'entry-repeat') != (type(trial) is int and 1 <= trial <= 3):
        raise ValueError('EXACT_QUALIFICATION_TRIAL_REQUIRED')
    settings, policy = fixture_settings(output)
    for path, expected in ((output / 'owner/runtime.json', settings.model_dump(mode='json')),
                           (output / 'policy.json', policy.model_dump(mode='json'))):
        with checkpoint.private_file(path, max_bytes=1024**2) as source:
            if json.load(source) != expected:
                raise ValueError('QUALIFICATION_FIXTURE_CONFIGURATION_CHANGED')
    venue = output / 'owner/venue.db'
    with checkpoint.private_file(venue, max_bytes=terminal.MAX_FILE_BYTES), closing(
        sqlite3.connect(venue.as_uri() + '?mode=ro', uri=True)
    ) as db:
        db.execute('PRAGMA query_only=ON')
        meta = json.loads(db.execute('SELECT meta FROM option_fixture_control WHERE id=1').fetchone()[0])
    if (not re.fullmatch(r'[0-9a-f]{32}', meta.get('venue_id', ''))
            or meta.get('limits') != settings.limits.model_dump(mode='json')
            or meta.get('initial_capital') != str(settings.execution.capital)):
        raise ValueError('QUALIFICATION_FIXTURE_VENUE_CHANGED')
    expected = {'schema': OptionJournal.schema, 'capital': str(settings.execution.capital),
                'limits': settings.limits.model_dump(mode='json'),
                'policy': settings.execution.model_dump(mode='json'),
                'venue_id': meta['venue_id'], 'venue_path': str(venue)}
    return terminal.checked_contract({
        **{k: manifest[k] for k in ('profile', 'release', 'image_id',
                                    'application_manifest_sha256', 'workload_sha256', 'resources')},
        'run_id': manifest['run_id'] + (f'-trial-{trial}' if trial else ''),
        'configuration_sha256': hashlib.sha256(terminal.canonical(expected)).hexdigest(),
    })


def seal(output, manifest, window, *, trial=None):
    terminal = module('paper-terminal-evidence')
    expected = contract(output, manifest, trial=trial)
    result = terminal.seal(output / 'owner/options.db', output / 'terminal.json',
                           contract=expected, window=window)
    # Recheck through the same public API the stopped host verifier will use.
    terminal.verify(output / 'owner/options.db', output / 'terminal.json',
                    expected_sha256=result['receipt_sha256'], expected_contract=expected,
                    expected_window=window)
    return result


def verify(output, manifest, *, expected_pin, expected_window, trial=None):
    terminal = module('paper-terminal-evidence')
    return terminal.verify(output / 'owner/options.db', output / 'terminal.json',
                           expected_sha256=expected_pin,
                           expected_contract=contract(output, manifest, trial=trial),
                           expected_window=expected_window)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--pin', required=True)
    parser.add_argument('--start', required=True)
    parser.add_argument('--end', required=True)
    parser.add_argument('--trial', type=int, choices=(1, 2, 3))
    args = parser.parse_args()
    # Only immutable in-image fixtures; never load code from evidence mounts.
    fixture_imports()
    result = verify(args.output, json.loads(args.manifest.read_text()), expected_pin=args.pin,
                    expected_window={'start': args.start, 'end': args.end}, trial=args.trial)
    print(json.dumps(result, sort_keys=True))
