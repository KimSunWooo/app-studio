"""Revoke permissions/check only this verification's data and process boundaries."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import socket
import sys

import psutil

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from backend.store import Store
from backend.projects import source_fingerprint


def main():
    records=[]
    for name in ('hierarchy-validation','hierarchy-native-validation'):
        directory=ROOT/'data'/name
        assert not directory.is_symlink()
        with (directory/'backend.lock').open('a') as lease:
            fcntl.flock(lease.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            store=Store(directory)
            jobs=store.items('jobs')
            assert not any(j['status'] in {'queued','running'} for j in jobs)
            apps=store.items('apps')
            for app in apps:
                path=Path(app['path'])
                assert path.is_relative_to(directory) and not path.is_symlink()
                app['settings']['permissions']={key:False for key in app['settings']['permissions']}
                store.put('apps',app)
                for row in store.query('SELECT data FROM autonomy WHERE app_id=?',(app['id'],)):
                    value=json.loads(row['data'])
                    assert value['settings']['watch'] is False and value['settings']['use_models'] is False
            records.append(dict(data_dir=str(directory.relative_to(ROOT)),apps=len(apps),jobs=len(jobs),active_jobs=0,
                execution_permissions_revoked=True,watch_and_models_disabled=True,sqlite_preserved=True))
            store.db.close()
            fcntl.flock(lease.fileno(),fcntl.LOCK_UN)
    fixtures=ROOT/'docs/evidence/hierarchy-fixture-observed.json'
    original=json.loads(fixtures.read_text())
    for arm in original['arms']:
        assert source_fingerprint(dict(path=arm['path'],settings={'artifact_path':'dist'}))==arm['source_fingerprint']
    processes=[]
    private_roots=[str(ROOT/'data/hierarchy-validation'),str(ROOT/'data/hierarchy-native-validation')]
    for process in psutil.process_iter(['pid','uids','cwd','status']):
        data=process.info
        cwd=data.get('cwd')
        if data.get('uids') and data['uids'].real==os.getuid() and cwd and data.get('status')!=psutil.STATUS_ZOMBIE:
            if any(cwd==root or cwd.startswith(root+'/') for root in private_roots):
                processes.append(data['pid'])
    assert not processes,'A process is still running inside a disposable fixture'
    ports=[]
    for value in (19765,14000):
        with socket.socket() as port:
            port.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
            port.bind(('127.0.0.1',value))
            ports.append(value)
    result=dict(status='PASS_CLEANUP',records=records,ports_released=ports,observable_fixture_processes=processes,
        note='Unreadable unrelated process cwd remains UNKNOWN and caused native execution blocking; it is not classified as idle.',
        source_fixtures_preserved=True,original_portfolio_modified=False,production_or_remote_actions=False)
    target=ROOT/'docs/evidence/hierarchy-cleanup-observed.json'
    target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    main()
