"""Exercise real WAL recovery, backend lease, session revocation and launcher config."""
import fcntl
import importlib.util
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest

from backend.store import Store

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('studio_maintenance', ROOT / 'maintenance.py')
maintenance = importlib.util.module_from_spec(spec)
spec.loader.exec_module(maintenance)


def test_online_wal_snapshot_restore_and_revoked_sessions(tmp_path):
    directory = tmp_path / 'data'
    store = Store(directory)
    store.execute('INSERT INTO sessions VALUES(?,?)', ('archived-session', 9999999999))
    store.put('apps', {'id': 'a', 'path': '/fixture/project', 'name': 'before'})
    checkpoint = {'run': {'id': 'checkpoint', 'status': 'paused', 'phase': 'select'}, 'roadmap': {'version': 3}}
    store.execute('INSERT INTO autonomy VALUES(?,?)', ('a', json.dumps(checkpoint)))
    for key in ('PROJECT_CONTEXT','ARCHITECTURE','CURRENT_STATE','ROADMAP','DEVELOPMENT_HISTORY','VERIFICATION','TECHNICAL_DEBT','NEXT_ACTION'):
        store.execute('INSERT INTO autonomy_documents VALUES(?,?,?,?)', ('a', 3, key, json.dumps({'key': key, 'version': 3, 'content': 'actual archived content'})))
    archive = maintenance.backup(directory)
    assert archive.stat().st_mode & 0o777 == 0o600
    assert archive.parent.stat().st_mode & 0o777 == 0o700
    store.put('apps', {'id': 'a', 'path': '/fixture/project', 'name': 'after'})
    store.db.close()
    (directory / 'admin-token').write_text('local-only-token')
    previous = maintenance.restore(directory, archive, confirmed=True)
    assert previous.is_file()
    restored = Store(directory)
    try:
        assert restored.get('apps', 'a')['name'] == 'before'
        assert restored.query('SELECT * FROM sessions') == []
        assert json.loads(restored.query('SELECT data FROM autonomy WHERE app_id=?', ('a',))[0]['data']) == checkpoint
        assert len(restored.query('SELECT * FROM autonomy_documents WHERE app_id=? AND version=?', ('a', 3))) == 8
        assert (directory / 'admin-token').read_text() == 'local-only-token'
    finally:
        restored.db.close()


def test_restore_requires_confirmation_and_stopped_backend(tmp_path):
    directory = tmp_path / 'data'
    store = Store(directory)
    archive = maintenance.backup(directory)
    with pytest.raises(ValueError, match='confirm-restore'):
        maintenance.restore(directory, archive)
    with (directory / 'backend.lock').open('a') as lease:
        fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(ValueError, match='Stop the App Studio backend'):
            maintenance.restore(directory, archive, confirmed=True)
    store.db.close()


def test_restore_rejects_invalid_archive_without_replacing_destination(tmp_path):
    directory = tmp_path / 'data'
    store = Store(directory)
    store.put('apps', {'id': 'a', 'path': '/fixture/project'})
    store.db.close()
    bad = tmp_path / 'invalid.sqlite3'
    bad.write_bytes(b'invalid database')
    with pytest.raises(sqlite3.DatabaseError):
        maintenance.restore(directory, bad, confirmed=True)
    restored = Store(directory)
    try:
        assert restored.get('apps', 'a')['path'] == '/fixture/project'
    finally:
        restored.db.close()


def test_backup_rejects_symlink_and_existing_destination(tmp_path):
    directory = tmp_path / 'data'
    store = Store(directory)
    store.db.close()
    link = tmp_path / 'link'
    link.symlink_to(directory, target_is_directory=True)
    with pytest.raises(ValueError, match='Symlink'):
        maintenance.backup(link)
    with pytest.raises(FileExistsError):
        maintenance.snapshot(directory / 'studio.sqlite3', directory / 'studio.sqlite3')


@pytest.mark.parametrize('arguments', [
    ['--backend-port', '80'],
    ['--backend-port', '18765', '--frontend-port', '18765'],
    ['--frontend-port', '70000'],
])
def test_launcher_rejects_invalid_port_configuration(arguments):
    result = subprocess.run([sys.executable, str(ROOT / 'run.py'), '--check', *arguments],
                            capture_output=True, text=True, timeout=5)
    assert result.returncode == 2
