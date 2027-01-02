"""One runtime image for offline qualification and connected PAPER.

This module never installs a release or starts a container. Test support is
immutable image content; its dependencies are not on the application's sys.path.
"""

import hashlib
import json
import os
import re
import subprocess

KIND = 'paper-runtime-v1'
PIN_ENV = 'TRADE_BOT_EXPECTED_IMAGE_ID'
RUNTIME_ENV = 'TRADE_BOT_RUNTIME_RELEASE'


def runtime_release(checkout_release):
    """An independently installed host helper may select only an immutable image."""
    selected = os.environ.get(RUNTIME_ENV)
    if selected is None:
        return checkout_release
    if (not re.fullmatch(r'[0-9a-f]{40}', selected)
            or not re.fullmatch(r'sha256:[0-9a-f]{64}', os.environ.get(PIN_ENV, ''))):
        raise ValueError('PAIRED_RUNTIME_AND_IMMUTABLE_IMAGE_REQUIRED')
    return selected


BUILD_INPUTS = ('Dockerfile.shadow', '.dockerignore', 'requirements-runtime.lock',
                'requirements-build.lock', 'requirements-qualification.lock',
                'requirements-dev.lock', 'pyproject.toml', 'README.md',
                'app', 'tests', 'scripts', 'examples')


def inputs(root):
    files = {}
    for name in BUILD_INPUTS:
        path = root / name
        if not path.exists():
            raise ValueError('ARTIFACT_BUILD_INPUT_MISSING')
        for item in sorted(path.rglob('*')) if path.is_dir() else [path]:
            if '__pycache__' in item.parts or item.suffix == '.pyc':
                continue
            if item.is_symlink():
                raise ValueError('ARTIFACT_INPUT_SYMLINK_REFUSED')
            if item.is_file():
                files[str(item.relative_to(root))] = hashlib.sha256(item.read_bytes()).hexdigest()
    return hashlib.sha256(json.dumps(files, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def reference(release):
    if not re.fullmatch(r'[a-f0-9]{40}', release):
        raise ValueError('PINNED_RELEASE_REQUIRED')
    pin = os.environ.get(PIN_ENV)
    if pin is not None and not re.fullmatch(r'sha256:[a-f0-9]{64}', pin):
        raise ValueError('IMMUTABLE_IMAGE_REQUIRED')
    return pin or 'trade-bot-dashboard:' + release


def check(item, release, *, expected=None, qualification=False):
    config = item['Config']
    image = item['Id']
    if (not re.fullmatch(r'sha256:[a-f0-9]{64}', image)
            or (expected is not None and image != expected)
            or 'TRADER_RELEASE_SHA=' + release not in config.get('Env', [])):
        raise ValueError('ARTIFACT_IMAGE_IDENTITY_MISMATCH')
    if qualification:
        labels = config.get('Labels') or {}
        if (labels.get('trade-bot.runtime-artifact') != KIND
                or labels.get('org.opencontainers.image.revision') != release
                or config.get('Entrypoint') not in (None, [])
                or config.get('Cmd') != ['python', '-m', 'app.robinhood.cli', 'shadow-service']
                or config.get('User') != '10001:10001'
                or config.get('WorkingDir') != '/opt/trade-bot'
                or config.get('Volumes')):
            raise ValueError('PRODUCTION_RUNTIME_IMAGE_REQUIRED')
    return image


def build(root, output, release, *, command):
    """Build only committed, allowlisted inputs; retain the archive and build log."""
    if (command(['git', '-C', str(root), 'rev-parse', 'HEAD']) != release
            or command(['git', '-C', str(root), 'status', '--porcelain'])):
        raise ValueError('CLEAN_PINNED_BUILD_REQUIRED')
    archive = output / 'source.tar'
    command(['git', '-C', str(root), 'archive', '--format=tar', '-o', str(archive),
             release, *BUILD_INPUTS])
    with archive.open('rb') as source, (output / 'build.log').open('w') as log:
        result = subprocess.run(['docker', 'build', '-f', 'Dockerfile.shadow',
                                 '--iidfile', str(output / 'image-id'), '--build-arg',
                                 'TRADE_BOT_RELEASE=' + release, '-'],
                                stdin=source, stdout=log, stderr=subprocess.STDOUT, timeout=1200, check=False)
    if result.returncode:
        raise ValueError('IMAGE_BUILD_FAILED')
    image = (output / 'image-id').read_text().strip()
    if not re.fullmatch(r'sha256:[a-f0-9]{64}', image):
        raise ValueError('IMMUTABLE_IMAGE_REQUIRED')
    return image
