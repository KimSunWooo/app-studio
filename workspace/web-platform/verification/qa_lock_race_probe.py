"""Controlled async-hash scheduling probe, real isolated Git and command execution.

Only the evidence function's return is delayed, modeling a worker-thread scheduling
pause after hashing. No API response or Git/test subprocess result is mocked.
"""
from concurrent.futures import ThreadPoolExecutor
import importlib
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import time
from unittest.mock import patch

from fastapi.testclient import TestClient

main_module = importlib.import_module('backend.main')
base = Path(__file__).resolve().parents[1] / 'docs/evidence'

with tempfile.TemporaryDirectory(prefix='qa-lock-race-', dir=base) as temporary:
    root = Path(temporary) / 'project'
    root.mkdir()
    (root / 'main.py').write_text('value = 1\n')
    subprocess.run(['git', 'init', '-q'], cwd=root, check=True)
    subprocess.run(['git', 'add', 'main.py'], cwd=root, check=True)
    subprocess.run(['git', '-c', 'user.name=QA', '-c', 'user.email=qa@localhost', 'commit', '-qm', 'QA fixture'], cwd=root, check=True)
    app = main_module.create_app(Path(temporary) / 'control', testing=True)
    with TestClient(app, headers={'origin': 'http://testserver'}) as client:
        assert client.post('/api/auth/login', json={'token': app.state.auth.token}).status_code == 200
        item = client.post('/api/apps', json={'name': 'Lock race fixture', 'path': str(root)}).json()
        prefix = f'/api/apps/{item["id"]}'
        command = ['/usr/bin/python3', '-c', 'from pathlib import Path; import time; Path("main.py").write_text("value = 2\\n"); print("source changed",flush=True); time.sleep(2)']
        assert client.patch(prefix, json={'settings': {'permissions': {'execute': True, 'git_write': True}, 'isolation': 'trusted', 'test_command': command}, 'confirm_permissions': True}).status_code == 200
        approval = client.post(prefix + '/approvals', json={'action': 'git:branch', 'parameters': {'branch': 'qa-race'}, 'reason': 'QA controlled lock scheduling test'}).json()
        assert client.post(prefix + '/approvals/' + approval['id'] + '/approve', json={'confirmed': True}).status_code == 200
        original = main_module.source_fingerprint
        hashed, release = threading.Event(), threading.Event()
        first = [True]
        lock = threading.Lock()

        def delayed_return(app_item):
            result = original(app_item)
            with lock:
                delay = first[0]
                first[0] = False
            if delay:
                hashed.set()
                assert release.wait(5), 'QA scheduling barrier timed out'
            return result

        with patch.object(main_module, 'source_fingerprint', delayed_return), ThreadPoolExecutor(max_workers=1) as executor:
            pending = executor.submit(client.post, prefix + '/git', json={'action': 'branch', 'branch': 'qa-race', 'approval_id': approval['id']})
            assert hashed.wait(3), 'Git operation did not enter source-check barrier'
            job = client.post(prefix + '/jobs', json={'kind': 'test'}).json()
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline and (root / 'main.py').read_text() == 'value = 1\n':
                time.sleep(.02)
            source_changed_before_git = (root / 'main.py').read_text() != 'value = 1\n'
            running_before_git = client.get(prefix + '/jobs/' + job['id']).json()['status']
            release.set()
            git_result = pending.result(timeout=4)
        result = git_result.json()
        branch_exists = subprocess.run(['git', 'show-ref', '--verify', '--quiet', 'refs/heads/qa-race'], cwd=root).returncode == 0
        client.post(prefix + '/jobs/' + job['id'] + '/cancel')
        report = {'source_changed_during_pending_approved_action': source_changed_before_git, 'job_status_before_git': running_before_git, 'git_http_status': git_result.status_code, 'git_operation_status': result.get('status'), 'branch_created': branch_exists, 'scope': 'controlled hash scheduling delay only; real fixture Git branch and configured test command; no model/remote interaction'}
        print(json.dumps(report, indent=2))
        (base / 'qa-lock-race-probe.json').write_text(json.dumps(report, indent=2))
