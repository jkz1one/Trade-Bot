"""Explicit, read-only fixture overlays for an unchanged installed runtime.

The original image identity remains separate from the effective test inputs.
Only these six harness files may be mounted; no application or dependency path
is accepted from a manifest. Saved bundles survive candidate worktree removal.
"""

import hashlib
import json
import os
import re
import stat

VERSION = 'paper-soak-harness-v1'
FILES = ('scripts/paper-soak.py', 'scripts/paper-soak-host.py',
         'scripts/paper-soak-proof.py', 'scripts/paper-soak-harness.py',
         'scripts/paper-session-report.py', 'tests/soak_worker.py')
MAX_FILE_BYTES = 2 * 1024**2


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def read(path):
    if path.resolve(strict=True) != path.absolute():
        raise ValueError('HARNESS_SYMLINK_REFUSED')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FILE_BYTES:
            raise ValueError('HARNESS_FILE_BOUND')
        value = stream.read(MAX_FILE_BYTES + 1)
    if len(value) > MAX_FILE_BYTES:
        raise ValueError('HARNESS_FILE_BOUND')
    return value


def inventory(root, build_inputs):
    files = {}
    for name in build_inputs:
        path = root / name
        if not path.exists():
            raise ValueError('ARTIFACT_BUILD_INPUT_MISSING')
        for item in sorted(path.rglob('*')) if path.is_dir() else [path]:
            if '__pycache__' in item.parts or item.suffix == '.pyc':
                continue
            if item.is_symlink():
                raise ValueError('HARNESS_SYMLINK_REFUSED')
            if item.is_file():
                files[str(item.relative_to(root))] = hashlib.sha256(read(item)).hexdigest()
    return files


def checked(value):
    if (not isinstance(value, dict)
            or set(value) != {'version', 'release', 'files', 'effective_inputs_sha256'}
            or value['version'] != VERSION
            or not isinstance(value['release'], str) or not re.fullmatch('[0-9a-f]{40}', value['release'])
            or not isinstance(value['files'], dict) or set(value['files']) != set(FILES)
            or any(not isinstance(v, str) or not re.fullmatch('[0-9a-f]{64}', v)
                   for v in [*value['files'].values(), value['effective_inputs_sha256']])):
        raise ValueError('EXACT_SOAK_HARNESS_REQUIRED')
    return value


def prepare(runtime, helper, output, release, build_inputs):
    original, current = inventory(runtime, build_inputs), inventory(helper, build_inputs)
    # Helper imports must not be written for different app/dependency bytes.
    fixed = lambda files: {k: v for k, v in files.items() if not k.startswith(('tests/', 'scripts/'))}
    if fixed(original) != fixed(current):
        raise ValueError('HARNESS_RUNTIME_OR_DEPENDENCIES_CHANGED')
    payloads = {name: read(helper / name) for name in FILES}
    hashes = {name: hashlib.sha256(raw).hexdigest() for name, raw in payloads.items()}
    descriptor = checked({'version': VERSION, 'release': release, 'files': hashes,
                          'effective_inputs_sha256': digest(original | hashes)})
    for name, raw in payloads.items():
        path = output / 'harness' / name
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with path.open('xb') as stream:
            stream.write(raw)
        path.chmod(0o600)
    verify(output / 'harness', descriptor)
    return descriptor


def verify(root, descriptor):
    checked(descriptor)
    if any(hashlib.sha256(read(root / name)).hexdigest() != descriptor['files'][name] for name in FILES):
        raise ValueError('SOAK_HARNESS_CHANGED')


def mounts(output, descriptor):
    checked(descriptor)
    return [{'Type': 'bind', 'RW': False, 'Source': str(output / 'harness' / name),
             'Destination': '/opt/trade-bot/' + name} for name in FILES]


def verify_runtime(root, manifest, artifact):
    descriptor = manifest.get('harness')
    if descriptor is None:
        expected = manifest['artifact_inputs_sha256']
    else:
        verify(root, descriptor)
        expected = descriptor['effective_inputs_sha256']
    # Verify the whole effective tree, including every unoverlaid image file.
    if artifact.inputs(root) != expected:
        raise ValueError('QUALIFICATION_HARNESS_CHANGED')
