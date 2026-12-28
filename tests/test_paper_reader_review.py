import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

spec = importlib.util.spec_from_file_location('review', Path(__file__).parents[1]/'scripts/paper-reader-review.py')
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


@pytest.mark.parametrize('code', [0, 137])
def test_isolated_display_only(monkeypatch, code):
    docker = Mock(return_value=subprocess.CompletedProcess([], code, '{"phase":"READY","private":"hidden"}', 'hidden'))
    monkeypatch.setattr(m.reader, 'docker', docker)
    result = m.probe({})
    args = docker.call_args.args
    assert args.count('--mount') == 1 and 'none' in args and '--pull=never' in args
    assert '256m' in args and '0.5' in args and m.image in args
    assert m.reader.SECRET not in str(args) and str(m.stage.OWNER) not in str(args)
    assert result['exit'] == code and 'hidden' not in str(result)
    assert ('phase' in result) == (code == 0)


def test_child_suppresses_bad_binding():
    result = subprocess.run([sys.executable, '-IB', '-W', 'error', '-c', m.CHILD, 'hidden'],
                            check=True, capture_output=True, text=True, timeout=55)
    assert json.loads(result.stdout)['phase'] == 'BINDING'
    assert 'hidden' not in result.stdout


def test_both_backups_and_owner(tmp_path, monkeypatch):
    from test_dashboard_snapshot import owner
    source, _ = owner(tmp_path)
    upgrade = m.stage.load(m.ROOT, 'paper-account-upgrade')
    probe = upgrade.rehearsal()
    expected = probe.rehearse(source, tmp_path/'rehearsal', storage_profile=probe.ROW_STORAGE)
    extra = tmp_path/'extra'
    copy = m.stage.cold_copy(upgrade, source, extra, expected['source_identity'])
    plan = {'source':expected['source_identity'], 'backup':str(extra), 'copy':copy}
    directory = tmp_path/'account-upgrade/upgrade'
    directory.parent.mkdir()
    upgrade.upgrade(source, directory, expected)
    monkeypatch.setattr(m, 'folder', tmp_path)
    monkeypatch.setattr(m.stage, 'OWNER', source)
    monkeypatch.setattr(m.daily, 'private', Mock())
    m.verify_account(plan)
    for root in (extra, directory/'backup', source):
        path = root/'runtime.json'
        mode = path.stat().st_mode
        path.chmod(0o644)
        with pytest.raises(ValueError):
            m.verify_account(plan)
        path.chmod(mode)
