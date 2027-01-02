"""Refresh persistence uses synthetic credentials and injected storage failures."""

import errno
import json
import os
import stat

import pytest

from app.robinhood.client import JsonOAuthStorage


@pytest.mark.parametrize('failure', [None, 'file', 'replace', 'directory'])
def test_refresh_is_synced_or_reports_uncertain_persistence(tmp_path, monkeypatch, failure):
    path = tmp_path / 'oauth.json'
    old = {'tokens': {'access_token': 'synthetic-old'}, 'client_info': {'id': 'same-client'}}
    new = {**old, 'tokens': {'access_token': 'synthetic-new'}}
    path.write_text(json.dumps(old))
    path.chmod(0o600)
    storage = JsonOAuthStorage(path)
    events = []
    fsync, replace = os.fsync, os.replace

    def sync(fd):
        kind = 'directory' if stat.S_ISDIR(os.fstat(fd).st_mode) else 'file'
        events.append(kind)
        if kind == 'file':
            assert stat.S_IMODE(os.fstat(fd).st_mode) == 0o600
            assert json.loads(os.pread(fd, 65536, 0)) == new
            assert json.loads(path.read_text()) == old
        else:
            assert json.loads(path.read_text()) == new
        if failure == kind:
            raise OSError(errno.ENOSPC, 'injected storage failure')
        fsync(fd)

    def install(source, destination):
        events.append('replace')
        if failure == 'replace':
            raise OSError(errno.EIO, 'injected replacement failure')
        replace(source, destination)

    monkeypatch.setattr(os, 'fsync', sync)
    monkeypatch.setattr(os, 'replace', install)
    if failure:
        with pytest.raises(OSError):
            storage._write(new)
    else:
        storage._write(new)
    expected = ['file', 'replace', 'directory']
    assert events == (expected[:expected.index(failure) + 1] if failure else expected)
    assert json.loads(path.read_text()) == (old if failure in {'file', 'replace'} else new)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert list(tmp_path.iterdir()) == [path]


def test_refresh_preserves_private_readable_mode_under_restrictive_umask(tmp_path):
    path = tmp_path / 'oauth.json'
    previous = os.umask(0o777)
    try:
        JsonOAuthStorage(path)._write({'tokens': {'access_token': 'synthetic'}})
    finally:
        os.umask(previous)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert json.loads(path.read_text()) == {'tokens': {'access_token': 'synthetic'}}
