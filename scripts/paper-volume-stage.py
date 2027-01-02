#!/usr/bin/env python3
"""One copy of stopped PAPER evidence. Never switch paths or launch a worker."""

import importlib.util
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location('schema', Path(__file__).with_name('paper-schema-provider.py'))
schema = importlib.util.module_from_spec(spec)
spec.loader.exec_module(schema)
host = schema.host
locked = schema.provider.preflight.locked
VOLUME = Path('/mnt/trade_bot_storage')
DEVICE = Path('/dev/disk/by-id/scsi-0DO_Volume_trade-bot-storage')
UNIT = 'mnt-trade_bot_storage.mount'
COPY = Path('paper-soak-1223')
CANDIDATE = 'trade-bot-candidate-uqox5ypm'
FOLLOW = 'trade-bot-follow-uqox5ypm'
RSYNC = ['/usr/bin/rsync', '-aHAXSx', '--numeric-ids', '--modify-window=-1']


def volume():
    # The working directory pins the destination filesystem across both passes.
    root = VOLUME.stat()
    device = DEVICE.stat()
    if (VOLUME.resolve(strict=True) != VOLUME or not VOLUME.is_mount()
            or not stat.S_ISBLK(device.st_mode) or device.st_rdev != root.st_dev
            or root.st_dev == host.EVIDENCE.stat().st_dev or root.st_dev == Path('/').stat().st_dev
            or root.st_uid != 0 or root.st_mode & 0o022 or not VOLUME.samefile('.')):
        raise ValueError('WRONG_VOLUME')
    if host.command(['findmnt', '-rn', '-M', str(VOLUME), '-o', 'FSTYPE,FSROOT']) != 'ext4 /':
        raise ValueError('WHOLE_EXT4_REQUIRED')
    if host.command(['systemctl', 'is-active', UNIT]) != 'active':
        raise ValueError('MOUNT_INACTIVE')
    return host.command(['systemctl', 'show', '-p', 'FragmentPath', '--value', UNIT]) == (
        '/etc/systemd/system/' + UNIT)


def stopped():
    schema.private(host.EVIDENCE, True)
    schema.private(host.EVIDENCE / CANDIDATE / 'candidate.json')
    if (os.path.lexists(host.EVIDENCE / FOLLOW) or host.EVIDENCE.is_mount()
            or host.EVIDENCE.stat().st_dev != Path('/').stat().st_dev):
        raise ValueError('SOURCE_CHANGED')
    for line in Path('/proc/self/mountinfo').read_text().splitlines():
        if line.split()[4].startswith(str(host.EVIDENCE) + '/'):
            raise ValueError('NESTED_MOUNT')
    units = host.command(['systemctl', 'list-units', '--no-legend', '--no-pager', '--plain',
                          '--state=active,activating,reloading,deactivating', 'trade-bot-*'])
    if any(line.split()[0] not in ('trade-bot-paper-daily.timer', 'trade-bot-paper-daily.service')
           for line in units.splitlines() if line.strip()):
        raise ValueError('BUSY')
    host.idle(schema.CHECKOUT)


def transfer(verify):
    # The second pass only reports changes, including unexpected destination entries.
    flags = ['--dry-run', '--checksum', '--itemize-changes', '--delete'] if verify else []
    proc = subprocess.run([*RSYNC, *flags, str(host.EVIDENCE) + '/', str(COPY) + '/'],
                          stdin=subprocess.DEVNULL, capture_output=True,
                          timeout=2700, check=True)
    if proc.stdout or proc.stderr:
        raise ValueError('COPY_DIFFERENCE')


def stage():
    result = {'status': 'BLOCKED', 'step': 'OPERATOR', 'switched': False,
              'live_enabled': False, 'daily_paper_resumed': False}
    if os.geteuid() != 0 or Path.cwd() != schema.CHECKOUT:
        return result
    try:
        result['step'] = 'LOCKS'
        with locked(schema.provider.LOCK), locked(host.LOCK):
            result['step'] = 'IDLE'
            stopped()
            result['step'] = 'VOLUME'
            os.chdir(VOLUME)
            result['mount_unit_in_etc'] = volume()
            if os.path.lexists(COPY):
                return dict(result, step='EXISTING_COPY')
            result['step'] = 'CAPACITY'
            used = int(host.command(['du', '-sx', '-B1', str(host.EVIDENCE)]).split()[0])
            space = schema.provider.candidate.pinned_storage(VOLUME, 'reporting')
            result.update(source_bytes=used, available_bytes=space['available_bytes'])
            if (space['status'] != 'SCENARIO_FITS'
                    or space['projected_available_bytes'] - used < space['reserve_bytes']):
                return result
            result['step'] = 'COPY'
            COPY.mkdir(mode=0o700)
            transfer(False)
            result['step'] = 'VERIFY'
            host.command(['sync', '-f', str(COPY)])
            transfer(True)
            stopped()
            result['mount_unit_in_etc'] = volume()
            schema.private(VOLUME / COPY, True)
            space = schema.provider.candidate.pinned_storage(VOLUME / COPY, 'reporting')
            result.update(available_bytes=space['available_bytes'], forecast=space['status'])
            if space['status'] != 'SCENARIO_FITS':
                return dict(result, step='CAPACITY')
            return dict(result, status='COPY_VERIFIED', step='COMPLETE')
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        result['error_class'] = type(exc).__name__
        if str(exc) in {'WRONG_VOLUME', 'WHOLE_EXT4_REQUIRED', 'MOUNT_INACTIVE', 'SOURCE_CHANGED',
                        'NESTED_MOUNT', 'BUSY', 'WORKER_ALREADY_RUNNING', 'COPY_DIFFERENCE',
                        'SCHEDULER_NOT_PAUSED_OR_REVIEW_HELD'}:
            result['reason'] = str(exc)
        if isinstance(exc, subprocess.CalledProcessError):
            result['exit_code'] = exc.returncode
        return result


if __name__ == '__main__':
    os.umask(0o077)
    if sys.argv[1:] != ['stage']:
        raise SystemExit('Expected stage')
    report = stage()
    print('PAPER_VOLUME ' + json.dumps(report), flush=True)
    raise SystemExit(0 if report['status'] == 'COPY_VERIFIED' else 1)
