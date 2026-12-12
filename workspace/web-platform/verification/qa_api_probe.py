"""Independent boundary probes. Uses isolated Git and fake credential sentinels only."""
import json
from pathlib import Path
import subprocess
import tempfile
import time

from fastapi.testclient import TestClient
from backend.main import create_app

base = Path(__file__).resolve().parents[1] / 'docs/evidence'
with tempfile.TemporaryDirectory(prefix='qa-api-', dir=base) as temporary:
    root = Path(temporary) / 'project'
    root.mkdir()
    (root / 'README.md').write_text('# Isolated QA fixture\n')
    subprocess.run(['git', 'init', '-q'], cwd=root, check=True)
    subprocess.run(['git', 'remote', 'add', 'origin', 'https://qa-fake-pat-sentinel-1234@github.com/example/fixture.git'], cwd=root, check=True)
    app = create_app(Path(temporary) / 'control', testing=True)
    with TestClient(app, headers={'origin': 'http://testserver'}) as client:
        assert client.post('/api/auth/login', json={'token': app.state.auth.token}).status_code == 200
        registration = client.post('/api/apps', json={'name': 'Independent QA', 'path': str(root)}).json()
        app_id = registration['id']
        prefix = f'/api/apps/{app_id}'
        configured = client.patch(prefix, json={'settings': {'permissions': {'ai': True, 'git_write': True}}, 'confirm_permissions': True})
        assert configured.status_code == 200
        item = configured.json()
        argv, _ = app.state.runner.ai_argv(item, {'prompt': 'Independent fixture check', 'session_id': None}, 'qa_reviewer')
        qa_mode = argv[argv.index('--sandbox') + 1]
        remote = client.get(prefix + '/git').json()['remotes']
        approval = client.post(prefix + '/approvals', json={'action': 'git:commit', 'reason': 'Isolated failed Git outcome probe', 'parameters': {'message': 'Nothing staged'}}).json()
        assert client.post(prefix + '/approvals/' + approval['id'] + '/approve', json={'confirmed': True}).status_code == 200
        outcome = client.post(prefix + '/git', json={'action': 'commit', 'message': 'Nothing staged', 'approval_id': approval['id']})
        result = outcome.json()
        report = {'qa_role_via_ai_sandbox': qa_mode, 'credential_sentinel_leaked_to_git_api': 'qa-fake-pat-sentinel-1234' in json.dumps(remote), 'failed_git_http_status': outcome.status_code, 'failed_git_exit_code': result['exit_code'], 'failed_git_status': result['status'], 'scope': 'synthetic credential and disposable repository; no actual secret or remote contact'}
        print(json.dumps(report, indent=2))
        (base / 'qa-api-probe.json').write_text(json.dumps(report, indent=2))
