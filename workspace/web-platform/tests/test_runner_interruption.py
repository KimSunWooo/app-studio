"""Exercise Runner recovery with real, bounded fixture processes and no model."""
import asyncio
import json
import signal
import sqlite3
import subprocess
import sys
import time
from contextlib import closing
from pathlib import Path

import psutil
import pytest

from backend.runner import Runner
from backend.security import Auth
from backend.store import Store
from backend.usage_ledger import UsageLedger


WORKER = '''
import asyncio
import sys
from pathlib import Path
from backend.projects import register
from backend.runner import Runner
from backend.security import Auth
from backend.store import Store

async def main():
    store = Store(Path(sys.argv[1]))
    app = register(store, dict(name='Runner crash fixture', path=sys.argv[2], kind='cli'))
    app['settings']['permissions']['ai'] = True
    app['settings']['timeout_seconds'] = 30
    store.put('apps', app)
    runner = Runner(store, Auth(store))
    runner.ai_argv = lambda *args, **kwargs: ([sys.executable, '-u', 'fixture.py'], '')
    await runner.start()
    try:
        runner.submit(app, {'kind': 'ai', 'prompt': 'fixture only'})
        await asyncio.sleep(30)
    finally:
        await runner.close()

asyncio.run(main())
'''

FIXTURE = '''
import json
import os
import time

print(json.dumps({'type': 'thread.started', 'thread_id': 'fixture-session'}))
print(json.dumps({'type': 'turn.completed', 'turn_id': 'fixture-turn',
    'usage': {'input_tokens': 8, 'output_tokens': 2}}))
print('fixture-ready', os.getpid())
time.sleep(20)
'''


def persisted_job(directory):
    uri = (directory / 'studio.sqlite3').as_uri() + '?mode=ro'
    try:
        with closing(sqlite3.connect(uri, uri=True)) as db:
            row = db.execute('SELECT data FROM jobs').fetchone()
            return json.loads(row[0]) if row else None
    except sqlite3.OperationalError:
        return None


def wait_for(check, message):
    deadline = time.monotonic() + 8
    while time.monotonic() < deadline:
        value = check()
        if value:
            return value
        time.sleep(.04)
    pytest.fail(message)


def assert_incomplete(store, job, expected):
    assert job['status'] == expected
    assert job['phases'][0]['status'] == expected
    assert job['phases'][0]['finished_at']
    assert job['session_id'] == 'fixture-session'
    assert job['usage'] == {'input_tokens': 8, 'output_tokens': 2}
    assert job['usage_complete'] is False
    assert job['phases'][0]['usage_complete'] is False
    summary = UsageLedger(store).collect(app_id=job['app_id'])['summary']
    assert summary['known_sums']['total_tokens'] == 10
    assert summary['total_tokens'] is None


@pytest.mark.parametrize('crash_target, expected', [('child', 'failed'), ('runner', 'interrupted')])
def test_active_ai_process_interruption_preserves_partial_evidence(tmp_path, crash_target, expected):
    root = tmp_path / 'source'
    root.mkdir()
    (root / 'fixture.py').write_text(FIXTURE)
    subprocess.run(['git', 'init', '-q', '--template=', str(root)], check=True)
    directory = tmp_path / 'control'
    worker = subprocess.Popen([sys.executable, '-c', WORKER, str(directory), str(root)],
        cwd=Path(__file__).resolve().parents[1], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    worker_identity = psutil.Process(worker.pid)
    child = None
    try:
        def ready():
            job = persisted_job(directory)
            return job if job and 'fixture-ready ' in job.get('output', '') else None

        active = wait_for(ready, 'Fixture AI command did not emit its readiness marker')
        assert active['status'] == 'running'
        child_pid = int(active['output'].split('fixture-ready ', 1)[1].splitlines()[0])
        child = next(p for p in worker_identity.children() if p.pid == child_pid)
        assert child.cwd() == str(root)
        if crash_target == 'child':
            child.send_signal(signal.SIGKILL)
            def failed():
                job = persisted_job(directory)
                return job if job and job['status'] == 'failed' else None
            finished = wait_for(failed, 'Runner did not settle a killed child')
            assert finished['exit_code'] == -signal.SIGKILL
            store = Store(directory)
            try:
                assert_incomplete(store, finished, expected)
            finally:
                store.db.close()
        else:
            worker.kill()
            assert worker.wait(5) == -signal.SIGKILL
            store = Store(directory)
            try:
                async def restart():
                    runner = Runner(store, Auth(store))
                    await runner.start()
                    try:
                        await asyncio.sleep(.25)
                        assert not runner.tasks and not runner.processes
                        jobs = store.items('jobs')
                        assert [job['id'] for job in jobs] == [active['id']]
                        assert not store.get('apps', active['app_id'])['active_job']
                        assert_incomplete(store, jobs[0], expected)
                    finally:
                        await runner.close()
                asyncio.run(restart())
            finally:
                store.db.close()
    finally:
        if worker.poll() is None:
            worker.terminate()
            try:
                worker.wait(5)
            except subprocess.TimeoutExpired:
                worker.kill()
                worker.wait(5)
        # Reap only the exact fixture child observed while its worker was alive.
        if child is not None:
            try:
                if child.status() != psutil.STATUS_ZOMBIE:
                    child.kill()
            except psutil.NoSuchProcess:
                pass
