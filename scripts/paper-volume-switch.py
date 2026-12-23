#!/usr/bin/env python3
"""Switch the verified December 23 clone at the original path, then advance offline."""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location('stage', Path(__file__).with_name('paper-volume-stage.py'))
stage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stage)
host, schema = stage.host, stage.schema
SYSTEM = Path('/etc/systemd/system')
BIND = r'var-lib-trade\x2dbot\x2dpaper\x2dsoak.mount'


def unit_text():
    return f"""[Unit]
Description=Trade-Bot PAPER qualification evidence
DefaultDependencies=no
BindsTo={stage.UNIT}
After={stage.UNIT}
Before=umount.target
Conflicts=umount.target
ConditionPathIsMountPoint={stage.VOLUME}
ConditionPathExists={stage.VOLUME / stage.COPY / stage.CANDIDATE}/candidate.json

[Mount]
What={stage.VOLUME / stage.COPY}
Where={host.EVIDENCE}
Type=none
Options=bind
DirectoryMode=0700

[Install]
WantedBy=multi-user.target
"""


def check_clone():
    stage.stopped()
    clone = stage.VOLUME / stage.COPY
    if not stage.volume():
        raise ValueError('MOUNT_UNIT')
    schema.private(clone, True)
    if (clone.stat().st_dev != stage.DEVICE.stat().st_rdev
            or any(Path(line.split()[4]).is_relative_to(clone)
                   for line in Path('/proc/self/mountinfo').read_text().splitlines())):
        raise ValueError('CLONE_MOUNT')
    space = schema.provider.candidate.pinned_storage(clone, 'reporting')
    if space['status'] != 'SCENARIO_FITS':
        raise ValueError('SPACE')
    return clone.stat()


def switch():
    src = host.EVIDENCE
    old = src.with_name(src.name + '.root-1223')
    unit = SYSTEM / BIND
    report = {'status': 'BLOCKED', 'step': 'OPERATOR', 'live_enabled': False,
              'daily_paper_resumed': False, 'switched': False}
    if os.geteuid() != 0 or Path.cwd() != schema.CHECKOUT:
        return report
    try:
        report['step'] = 'PRECHECK'
        with stage.locked(schema.provider.LOCK), stage.locked(host.LOCK):
            if (os.path.lexists(old) or os.path.lexists(unit) or not shutil.which('chattr')
                    or host.command(['systemctl', 'show', '-p', 'LoadState', '--value', BIND]) != 'not-found'):
                return report
            os.chdir(stage.VOLUME)
            original = src.stat()
            clone = check_clone()
            report['step'] = 'COMPARE'
            stage.transfer(True)
            if not os.path.samestat(clone, check_clone()) or not os.path.samestat(original, src.stat()):
                return report
            os.chdir(schema.CHECKOUT)
            report['step'] = 'PRESERVE'
            src.rename(old)
            report['original_retained'] = True
            try:
                src.mkdir(mode=0o700)
                host.command(['chattr', '+i', str(src)])
                if any(src.iterdir()) or not os.path.samestat(original, old.stat()):
                    raise ValueError('TARGET')
            except (OSError, ValueError, subprocess.SubprocessError):
                # Before unit creation only. Never remove data or undo an uncertain mount.
                if not os.path.lexists(src):
                    old.rename(src)
                elif not src.is_mount() and not any(src.iterdir()):
                    host.command(['chattr', '-i', str(src)])
                    src.rmdir()
                    old.rename(src)
                report['restored'] = not os.path.lexists(old)
                raise
            report['step'] = 'INSTALL_BIND'
            with unit.open('x') as f:
                f.write(unit_text())
                f.flush()
                os.fsync(f.fileno())
            host.command(['systemctl', 'daemon-reload'])
            if host.command(['systemctl', 'show', '-p', 'FragmentPath', '--value', BIND]) != str(unit):
                return report
            report.update(step='MOUNT', switched=None)
            host.command(['systemctl', 'start', BIND])
            report['step'] = 'VERIFY_BIND'
            schema.private(src, True)
            if not src.is_mount() or not os.path.samestat(src.stat(), clone):
                return report
            report.update(switched=True, step='ENABLE')
            host.command(['systemctl', 'enable', BIND])
            if (host.command(['systemctl', 'is-enabled', BIND]) != 'enabled'
                    or not os.path.samestat(src.stat(), clone) or not os.path.samestat(original, old.stat())):
                return report
            host.idle(schema.CHECKOUT)
        report['step'] = 'OFFLINE'
        follow = schema.load('paper-schema-candidate').advance_offline()
        report.update(status=follow['status'], follow=follow)
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        report['error_class'] = type(exc).__name__
    return report


if __name__ == '__main__':
    os.umask(0o077)
    if sys.argv[1:] != ['switch-offline']:
        raise SystemExit('Expected switch-offline')
    result = switch()
    print('PAPER_SWITCH ' + json.dumps(result), flush=True)
    raise SystemExit(0 if result['status'] in ('STARTED', 'OFFLINE_SCHEDULED') else 1)
