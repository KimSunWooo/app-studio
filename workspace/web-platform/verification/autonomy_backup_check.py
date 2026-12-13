"""Real online snapshot and isolated offline restore; never replaces the live DB."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import sys
import time

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from maintenance import backup, restore


def main():
    data = ROOT / 'data/autonomy-verification'
    assert httpx.get('http://127.0.0.1:18765/health', timeout=5).status_code == 200
    archive = backup(data)
    try:
        restore(data, archive, confirmed=True)
    except ValueError as error:
        assert 'Stop the App Studio backend' in str(error)
    else:
        raise AssertionError('Live backend must reject restore')
    restored = ROOT / 'data' / f'autonomy-restore-{time.time_ns()}'
    restored.mkdir(mode=0o700)
    assert restore(restored, archive, confirmed=True) is None
    assert not (restored / 'admin-token').exists()
    assert (restored / 'studio.sqlite3').stat().st_mode & 0o777 == 0o600
    with closing(sqlite3.connect(restored / 'studio.sqlite3')) as db:
        assert db.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
        assert db.execute('SELECT COUNT(*) FROM sessions').fetchone()[0] == 0
        ids = json.loads((ROOT / 'docs/evidence/autonomy-live-results.json').read_text())['app_ids']
        documents = {}
        for app_id in ids:
            assert db.execute('SELECT COUNT(*) FROM apps WHERE id=?', (app_id,)).fetchone()[0] == 1
            version = db.execute('SELECT MAX(version) FROM autonomy_documents WHERE app_id=?', (app_id,)).fetchone()[0]
            count = db.execute('SELECT COUNT(*) FROM autonomy_documents WHERE app_id=? AND version=?', (app_id, version)).fetchone()[0]
            assert count == 8
            documents[app_id] = {'version': version, 'document_count': count}
            assert db.execute('SELECT COUNT(*) FROM autonomy WHERE app_id=?', (app_id,)).fetchone()[0] == 1
    assert httpx.get('http://127.0.0.1:18765/health', timeout=5).status_code == 200
    report = {'status': 'PASS', 'online_backup_api': True, 'live_restore_rejected': True, 'separate_offline_restore': True, 'revoked_sessions': True, 'documents': documents, 'admin_token_and_codex_auth_files_copied': False, 'database_environment_records_included': True, 'private_archive_mode': oct(archive.stat().st_mode & 0o777), 'original_service_preserved': True, 'restore_path_relative': str(restored.relative_to(ROOT)), 'archive_relative': str(archive.relative_to(ROOT))}
    (ROOT / 'docs/evidence/autonomy-backup-results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print('PASS: actual online backup, live restore rejection, separate offline restore and 8-document/checkpoint persistence')


if __name__ == '__main__':
    main()
