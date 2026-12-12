"""Probe Git ancestor discovery using a QA-owned parent repo and two children."""
import json
from pathlib import Path
import subprocess
import tempfile

from fastapi.testclient import TestClient
from backend.main import create_app

base = Path(__file__).resolve().parents[1] / 'docs/evidence'
with tempfile.TemporaryDirectory(prefix='qa-git-root-', dir=base) as temporary:
    parent = Path(temporary) / 'parent'
    a, b = parent / 'child-a', parent / 'child-b'
    a.mkdir(parents=True)
    b.mkdir()
    (a / 'main.py').write_text('a = 1\n')
    (b / 'main.py').write_text('b = 1\n')
    subprocess.run(['git', 'init', '-q'], cwd=parent, check=True)
    subprocess.run(['git', 'add', '.'], cwd=parent, check=True)
    subprocess.run(['git', '-c', 'user.name=QA', '-c', 'user.email=qa@localhost', 'commit', '-qm', 'QA parent repository'], cwd=parent, check=True)
    app = create_app(Path(temporary) / 'control', testing=True)
    with TestClient(app, headers={'origin': 'http://testserver'}) as client:
        assert client.post('/api/auth/login', json={'token': app.state.auth.token}).status_code == 200
        first = client.post('/api/apps', json={'name': 'QA child A', 'path': str(a)})
        second = client.post('/api/apps', json={'name': 'QA child B', 'path': str(b)})
        assert first.status_code == second.status_code == 201
        prefix = '/api/apps/' + first.json()['id']
        (b / 'main.py').write_text('b = 2\n')
        observed = client.get(prefix + '/git').json()
        assert client.patch(prefix, json={'settings': {'permissions': {'git_write': True}}, 'confirm_permissions': True}).status_code == 200
        approval = client.post(prefix + '/approvals', json={'action': 'git:branch', 'reason': 'QA child Git root boundary test only', 'parameters': {'branch': 'qa-from-child'}})
        approval_id = None
        if approval.status_code == 201:
            approval_id = approval.json()['id']
            assert client.post(prefix + '/approvals/' + approval_id + '/approve', json={'confirmed': True}).status_code == 200
        changed = client.post(prefix + '/git', json={'action': 'branch', 'branch': 'qa-from-child', 'approval_id': approval_id})
        exists = subprocess.run(['git', 'show-ref', '--verify', '--quiet', 'refs/heads/qa-from-child'], cwd=parent).returncode == 0
        report = {'registered_children_separately': True, 'child_a_has_own_git': (a / '.git').exists(),
                  'approval_http_status': approval.status_code,
                  'child_a_git_exposes_sibling_change': 'child-b' in json.dumps(observed.get('status')),
                  'child_a_git_mutation_http_status': changed.status_code,
                  'child_a_git_mutation_status': changed.json().get('status'),
                  'parent_git_branch_created_from_child_workspace': exists,
                  'contained_file_remains_available': client.get(prefix + '/file?path=main.py').status_code == 200,
                  'git_available': observed.get('available'), 'git_reason': observed.get('reason'),
                  'scope': 'QA-owned parent Git repository and child directories only; no actual repository/model/remote touched'}
        print(json.dumps(report, indent=2))
        (base / 'qa-git-root-probe.json').write_text(json.dumps(report, indent=2))
