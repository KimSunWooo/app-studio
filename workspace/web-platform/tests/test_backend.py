import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from backend.security import redact


@pytest.fixture
def fixture(tmp_path):
    project = tmp_path / 'project'
    project.mkdir()
    (project / 'main.py').write_text('value = 1\n')
    (project / 'README.md').write_text('# Test app\n')
    (project / 'ROADMAP.md').write_text('- [x] Specification\n- [ ] Implementation\n')
    (project / '.env').write_text('SECRET=private\n')
    subprocess.run(['git', 'init', '-q', str(project)], check=True)
    subprocess.run(['git', '-C', str(project), 'config', 'user.name', 'Test Operator'], check=True)
    subprocess.run(['git', '-C', str(project), 'config', 'user.email', 'test@example.invalid'], check=True)
    subprocess.run(['git', '-C', str(project), 'add', 'main.py', 'README.md', 'ROADMAP.md'], check=True)
    subprocess.run(['git', '-C', str(project), 'commit', '-qm', 'fixture'], check=True)
    app = create_app(tmp_path / 'control', testing=True)
    with TestClient(app, headers={'origin': 'http://testserver'}) as client:
        response = client.post('/api/auth/login', json={'token': app.state.auth.token})
        assert response.status_code == 200
        response = client.post('/api/apps', json={'name': 'Fixture', 'path': str(project)})
        assert response.status_code == 201, response.text
        item = response.json()
        yield client, app, item, project


def configure(client, item, **settings):
    response = client.patch(f'/api/apps/{item["id"]}', json={'settings': settings, 'confirm_permissions': True})
    assert response.status_code == 200, response.text
    return response.json()


def wait_job(client, app_id, job_id, timeout=8):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        item = client.get(f'/api/apps/{app_id}/jobs/{job_id}').json()
        if item['status'] not in {'queued', 'running'}:
            return item
        time.sleep(.03)
    pytest.fail('Job did not finish')


def assert_protected_codex(argv, readonly):
    profile = 'studio-protected-read' if readonly else 'studio-protected-write'
    assert f'default_permissions="{profile}"' in argv
    assert f'permissions.{profile}.network.enabled=false' in argv
    assert 'approval_policy="never"' in argv


def test_auth_origin_host_and_logout(tmp_path):
    app = create_app(tmp_path / 'data', testing=True)
    with TestClient(app) as client:
        assert client.get('/health').json() == {'status': 'ok'}
        assert client.get('/api/apps').status_code == 401
        assert client.post('/api/auth/login', json={'token': app.state.auth.token}).status_code == 403
        assert client.post('/api/auth/login', json={'token': app.state.auth.token}, headers={'Origin': 'https://evil.invalid'}).status_code == 403
        assert client.get('/health', headers={'Host': 'evil.invalid'}).status_code == 403
        response = client.post('/api/auth/login', json={'token': app.state.auth.token}, headers={'Origin': 'http://testserver'})
        assert response.status_code == 200
        assert 'HttpOnly' in response.headers['set-cookie'] and 'SameSite=strict' in response.headers['set-cookie']
        assert client.get('/api/apps').status_code == 200
        assert client.post('/api/auth/logout', headers={'Origin': 'http://testserver'}).status_code == 200
        assert client.get('/api/apps').status_code == 401


def test_registration_reads_real_evidence_without_modification(fixture):
    client, app, item, root = fixture
    before = subprocess.check_output(['git', '-C', str(root), 'status', '--short'])
    assert item['progress'] == 50
    assert item['branch']
    assert item['settings']['permissions'] == dict.fromkeys(['edit', 'execute', 'ai', 'terminal', 'git_write', 'deploy'], False)
    overview = client.get(f'/api/apps/{item["id"]}/overview').json()
    assert overview['git']['log'][0]['message'] == 'fixture'
    assert len(overview['roadmap']) == 2
    assert subprocess.check_output(['git', '-C', str(root), 'status', '--short']) == before
    assert client.post('/api/apps', json={'name': 'Duplicate', 'path': str(root)}).status_code == 409
    nested = root / 'nested'
    nested.mkdir()
    assert client.post('/api/apps', json={'name': 'Nested', 'path': str(nested)}).status_code == 409
    assert client.post('/api/apps', json={'name': 'Broad', 'path': '/tmp'}).status_code == 403


def test_files_traversal_links_private_paths_and_etag(fixture, tmp_path):
    client, app, item, root = fixture
    prefix = f'/api/apps/{item["id"]}'
    outside = tmp_path / 'outside'
    outside.write_text('outside secret')
    (root / 'link').symlink_to(outside)
    for path in ('../outside', '/etc/passwd', '.env', '.git/config', 'link', './main.py', 'a/../main.py'):
        assert client.get(prefix + '/file', params={'path': path}).status_code in {403, 404}
    names = [entry['name'] for entry in client.get(prefix + '/files').json()]
    assert '.env' not in names and '.git' not in names and 'link' not in names
    data = client.get(prefix + '/file', params={'path': 'main.py'}).json()
    assert data['readonly']
    assert client.put(prefix + '/file', json={**{key: data[key] for key in ('path', 'content', 'etag')}, 'content': 'value = 2\n'}).status_code == 403
    configure(client, item, permissions={'edit': True})
    assert client.put(prefix + '/file', json={'path': 'main.py', 'content': 'value = 2\n', 'etag': data['etag']}).status_code == 200
    assert client.put(prefix + '/file', json={'path': 'main.py', 'content': 'lost change', 'etag': data['etag']}).status_code == 409
    assert root.joinpath('main.py').read_text() == 'value = 2\n'
    assert len(client.get(prefix + '/file/history', params={'path': 'main.py'}).json()) == 1


def test_permission_confirmation_and_environment_redaction(fixture):
    client, app, item, root = fixture
    prefix = f'/api/apps/{item["id"]}'
    assert client.patch(prefix, json={'settings': {'permissions': {'execute': True}}}).status_code == 200
    assert client.patch(prefix, json={'settings': {'isolation': 'trusted'}}).status_code == 403
    assert client.patch(prefix, json={'environment': {'SERVICE_TOKEN': 'not-allowed-in-response'}}).status_code == 403
    result = client.patch(prefix, json={'environment': {'SERVICE_TOKEN': 'not-allowed-in-response'}, 'confirm_environment': True})
    assert result.status_code == 200
    assert 'not-allowed-in-response' not in result.text
    assert result.json()['environment_keys'] == ['SERVICE_TOKEN']
    assert client.patch(prefix, json={'environment': {'LD_PRELOAD': '/tmp/evil.so'}, 'confirm_environment': True}).status_code == 422
    assert client.patch(prefix, json={'settings': {'test_command': 'echo shell'}}).status_code == 422
    assert client.patch(prefix, json={'path': '/tmp'}).status_code == 422


def test_real_test_job_exit_code_secret_masking_and_persistence(fixture):
    client, app, item, root = fixture
    prefix = f'/api/apps/{item["id"]}'
    script = "import os; print('actual integration command'); print(os.environ['SERVICE_TOKEN']); raise SystemExit(7)"
    configure(client, item, permissions={'execute': True}, isolation='sandbox', test_command=[sys.executable, '-c', script])
    assert client.patch(prefix, json={'environment': {'SERVICE_TOKEN': 'sensitive-test-token'}, 'confirm_environment': True}).status_code == 200
    request = client.post(prefix + '/approvals', json={'action': 'job:environment', 'reason': 'Synthetic credential masking test',
                                                      'parameters': {'profile': 'default', 'keys': ['SERVICE_TOKEN']}})
    assert request.status_code == 201
    approval_id = request.json()['id']
    assert client.post(prefix + f'/approvals/{approval_id}/approve', json={'confirmed': True}).status_code == 200
    response = client.post(prefix + '/jobs', json={'kind': 'test', 'approval_id': approval_id, 'environment_keys': ['SERVICE_TOKEN']})
    assert response.status_code == 202
    job = wait_job(client, item['id'], response.json()['id'])
    assert job['status'] == 'failed' and job['exit_code'] == 7
    assert '원본 출력은 보관하지 않습니다' in job['output']
    assert 'actual integration command' not in job['output']
    assert 'sensitive-test-token' not in job['output']
    logs = client.get(prefix + '/logs').text
    assert 'sensitive-test-token' not in logs and 'job.finished' in logs
    usage = client.get(prefix + '/usage').json()
    assert usage['runs'] == 1 and usage['failed'] == 1 and usage['cost'] is None


def test_project_lock_and_cancel_real_child(fixture):
    client, app, item, root = fixture
    prefix = f'/api/apps/{item["id"]}'
    configure(client, item, permissions={'execute': True, 'edit': True}, isolation='trusted', test_command=[sys.executable, '-c', "import time; print('started',flush=True); time.sleep(30)"])
    first = client.post(prefix + '/jobs', json={'kind': 'test'}).json()
    second = client.post(prefix + '/jobs', json={'kind': 'test'}).json()
    data = client.get(prefix + '/file', params={'path': 'main.py'}).json()
    assert client.put(prefix + '/file', json={'path': 'main.py', 'content': 'conflict', 'etag': data['etag']}).status_code == 409
    assert client.patch(prefix, json={'settings': {'timeout_seconds': 5}}).status_code == 409
    response = client.post(prefix + f'/jobs/{first["id"]}/cancel')
    assert response.status_code == 200
    assert response.json()['status'] == 'cancelled'
    response = client.post(prefix + f'/jobs/{second["id"]}/cancel')
    assert response.json()['status'] == 'cancelled'


def test_multi_project_job_and_session_id_isolation(fixture, tmp_path):
    client, app, item, root = fixture
    second_root = tmp_path / 'second'
    second_root.mkdir()
    second = client.post('/api/apps', json={'name': 'Second', 'path': str(second_root)}).json()
    configure(client, item, permissions={'execute': True}, isolation='trusted', test_command=[sys.executable, '-c', 'print("project A only")'])
    job = client.post(f'/api/apps/{item["id"]}/jobs', json={'kind': 'test'}).json()
    wait_job(client, item['id'], job['id'])
    assert client.get(f'/api/apps/{second["id"]}/jobs/{job["id"]}').status_code == 404
    assert client.get(f'/api/apps/{second["id"]}/logs').json() == []
    configure(client, second, permissions={'ai': True})
    assert client.post(f'/api/apps/{second["id"]}/jobs', json={'kind': 'ai', 'prompt': 'resume', 'session_id': 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee'}).status_code == 403


def test_preview_health_port_conflict_stop_restart(fixture):
    client, app, item, root = fixture
    prefix = f'/api/apps/{item["id"]}'
    (root / 'index.html').write_text('<h1>actual preview</h1>')
    configure(client, item, permissions={'execute': True}, isolation='trusted', dev_command=[sys.executable, '-m', 'http.server', '{port}', '--bind', '127.0.0.1'])
    response = client.post(prefix + '/preview/start')
    assert response.status_code == 200, response.text
    data = response.json()
    for _ in range(30):
        data = client.get(prefix + '/preview').json()
        if data['healthy']:
            break
        time.sleep(.03)
    assert data['healthy'] and data['pid'] and data['port']
    import httpx
    assert 'actual preview' in httpx.get(data['url'], trust_env=False).text
    assert client.post(prefix + '/preview/start').status_code == 409
    assert client.post(prefix + '/preview/stop').json()['status'] == 'stopped'
    assert not __import__('psutil').pid_exists(data['pid'])
    assert client.post(prefix + '/preview/restart').json()['status'] == 'running'
    client.post(prefix + '/preview/stop')


def test_approval_one_use_and_git_preserves_work(fixture):
    client, app, item, root = fixture
    prefix = f'/api/apps/{item["id"]}'
    configure(client, item, permissions={'git_write': True}, approval_policy='operation_approval')
    assert client.post(prefix + '/git', json={'action': 'branch', 'branch': 'feature'}).status_code == 403
    pending = client.post(prefix + '/approvals', json={'action': 'git:branch', 'reason': 'Create local branch feature', 'parameters': {'branch': 'feature'}}).json()
    assert client.post(prefix + f'/approvals/{pending["id"]}/approve', json={'confirmed': True}).status_code == 200
    action = {'action': 'branch', 'branch': 'feature', 'approval_id': pending['id']}
    result = client.post(prefix + '/git', json=action)
    assert result.status_code == 200 and result.json()['exit_code'] == 0, result.text
    assert client.post(prefix + '/git', json=action).status_code == 403
    assert (root / 'main.py').read_text() == 'value = 1\n'
    assert client.post(prefix + '/git', json={'action': 'reset'}).status_code == 422


def test_deploy_not_fake_without_checks_or_remote_adapter(fixture):
    client, app, item, root = fixture
    prefix = f'/api/apps/{item["id"]}'
    configure(client, item, permissions={'deploy': True, 'execute': True})
    assert client.post(prefix + '/deployments', json={'environment': 'production'}).status_code == 422
    assert client.post(prefix + '/deployments', json={'environment': 'local'}).status_code == 409
    assert client.get(prefix + '/deployments').json() == []


def test_new_project_draft_and_unregister_preserves_source(fixture):
    client, app, item, root = fixture
    result = client.post('/api/apps/new', json={'name': 'New app', 'slug': 'new-app', 'requirements': 'Build a useful app'})
    assert result.status_code == 201, result.text
    created = result.json()
    target = Path(created['path'])
    assert (target / '.git').is_dir() and (target / 'AGENTS.md').is_file()
    assert created['progress'] == 0
    assert client.post('/api/apps/new', json={'name': 'Again', 'slug': 'new-app'}).status_code == 409
    assert client.delete(f'/api/apps/{created["id"]}').json()['source_preserved']
    assert target.is_dir()


def test_restart_persists_apps_and_interrupts_stale_jobs(tmp_path):
    data = tmp_path / 'data'
    root = tmp_path / 'source'
    root.mkdir()
    first = create_app(data, testing=True)
    with TestClient(first, headers={'Origin': 'http://testserver'}) as client:
        client.post('/api/auth/login', json={'token': first.state.auth.token})
        item = client.post('/api/apps', json={'name': 'Persistent', 'path': str(root)}).json()
        first.state.store.put('jobs', dict(id='stale', app_id=item['id'], status='running', kind='test', created_at='2020', output='real persisted output'))
    second = create_app(data, testing=True)
    with TestClient(second, headers={'Origin': 'http://testserver'}) as client:
        client.post('/api/auth/login', json={'token': second.state.auth.token})
        assert client.get('/api/apps').json()[0]['name'] == 'Persistent'
        stale = client.get(f'/api/apps/{item["id"]}/jobs/stale').json()
        assert stale['status'] == 'interrupted' and stale['output'] == 'real persisted output'
        assert client.get(f'/api/apps/{item["id"]}/preview').json()['status'] == 'stopped'


def test_secret_mask_and_default_thumbnail(fixture):
    client, app, item, root = fixture
    value = redact('Authorization: Bearer abc.def http://user:password@host/path api_key=verysecret ghp_abcdefghijklmnop')
    assert 'verysecret' not in value and 'abc.def' not in value and 'user:password' not in value
    result = client.get(f'/api/apps/{item["id"]}/thumbnail')
    assert result.status_code == 200 and result.headers['content-type'].startswith('image/svg+xml')
    assert client.post(f'/api/apps/{item["id"]}/thumbnail/upload', content=b'<svg>evil</svg>', headers={'Content-Type': 'image/svg+xml'}).status_code == 415
    assert client.post(f'/api/apps/{item["id"]}/thumbnail', json={'environment': 'production'}).status_code == 422


def test_websocket_rejects_origin_and_permission(fixture):
    from starlette.websockets import WebSocketDisconnect
    client, app, item, root = fixture
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f'/api/apps/{item["id"]}/terminal', headers={'Origin': 'http://evil.invalid'}):
            pass
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f'/api/apps/{item["id"]}/terminal', headers={'Origin': 'http://testserver'}):
            pass


def test_codex_adapter_inherits_models_and_builds_project_bound_resume(fixture):
    client, app, item, root = fixture
    runner = app.state.runner
    job = {'prompt': 'Read source and report', 'session_id': 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee'}
    argv, prompt = runner.ai_argv(item, job, 'qa_reviewer', readonly=True, resume=True)
    assert argv[1] == 'exec' and '--json' in argv
    assert_protected_codex(argv, readonly=True)
    assert argv[argv.index('--cd') + 1] == str(root)
    assert argv[-3:] == ['resume', job['session_id'], '-']
    assert '--model' not in argv and '--full-auto' not in argv
    assert 'Independent review only' in prompt and 'Do not delegate' in prompt


def test_timeout_and_changed_approval_arguments(fixture):
    client, app, item, root = fixture
    prefix = f'/api/apps/{item["id"]}'
    configure(client, item, permissions={'execute': True, 'git_write': True}, isolation='trusted', timeout_seconds=1,
              test_command=[sys.executable, '-c', 'import time; time.sleep(10)'])
    created = client.post(prefix + '/jobs', json={'kind': 'test'}).json()
    finished = wait_job(client, item['id'], created['id'])
    assert finished['status'] == 'failed' and finished['exit_code'] == 124
    pending = client.post(prefix + '/approvals', json={'action': 'git:branch', 'reason': 'Exact branch approval', 'parameters': {'branch': 'expected'}}).json()
    client.post(prefix + f'/approvals/{pending["id"]}/approve', json={'confirmed': True})
    assert client.post(prefix + '/git', json={'action': 'branch', 'branch': 'unexpected', 'approval_id': pending['id']}).status_code == 403
    assert client.get(prefix + '/approvals').json()[0]['status'] == 'approved'


def test_hardlink_write_and_changed_ancestor_symlink_rejected(fixture, tmp_path):
    client, app, item, root = fixture
    prefix = f'/api/apps/{item["id"]}'
    configure(client, item, permissions={'edit': True})
    outside = tmp_path / 'external-file'
    outside.write_text('sensitive outside content')
    os.link(outside, root / 'hardlink')
    assert client.get(prefix + '/file', params={'path': 'hardlink'}).status_code == 403
    assert client.put(prefix + '/file', json={'path': 'hardlink', 'etag': 'unknown', 'content': 'overwrite'}).status_code == 403
    assert outside.read_text() == 'sensitive outside content'


def test_job_changes_exclude_preexisting_git_dirt(fixture):
    client, app, item, root = fixture
    prefix = f'/api/apps/{item["id"]}'
    (root / 'README.md').write_text('Pre-existing operator edit must remain\n')
    (root / 'untracked.txt').write_text('Unrelated existing file\n')
    configure(client, item, permissions={'execute': True}, isolation='trusted',
              test_command=[sys.executable, '-c', "from pathlib import Path; Path('main.py').write_text('value = 42\\n')"])
    created = client.post(prefix + '/jobs', json={'kind': 'test'}).json()
    finished = wait_job(client, item['id'], created['id'])
    assert finished['status'] == 'succeeded'
    assert finished['changed_files'] == ['main.py']
    assert 'README.md' in finished['observed_dirty_files']
    assert 'Pre-existing operator edit' not in finished['diff']
    assert '+value = 42' in finished['diff']


def test_fingerprint_fifo_returns_without_hanging_in_separate_process(tmp_path):
    root = tmp_path / 'source'
    root.mkdir()
    (root / 'dist').mkdir()
    os.mkfifo(root / 'build.pipe')
    os.mkfifo(root / 'dist' / 'artifact.pipe')
    code = """import sys
from backend.projects import source_fingerprint, artifact_fingerprint, file_snapshot
app={'path':sys.argv[1],'settings':{'artifact_path':'dist'}}
assert source_fingerprint(app) is None
assert artifact_fingerprint(app) is None
assert file_snapshot(app['path'])[2] is True
print('unverifiable without opening FIFO')
"""
    result = subprocess.run([sys.executable, '-c', code, str(root)], capture_output=True, text=True, timeout=3)
    assert result.returncode == 0, result.stderr
    assert 'without opening FIFO' in result.stdout


def test_fingerprint_symlink_hardlink_oversized_and_total_bounds(tmp_path):
    from backend.projects import source_fingerprint, artifact_fingerprint, file_snapshot
    from backend.security import bounded_tree
    from fastapi import HTTPException
    root = tmp_path / 'root'
    root.mkdir()
    app = {'path': str(root), 'settings': {'artifact_path': 'dist'}}
    (root / 'good.txt').write_text('1234')
    (root / 'second.txt').write_text('5678')
    with pytest.raises(HTTPException):
        list(bounded_tree(root, max_total=6))
    oversized = root / 'large.bin'
    with oversized.open('wb') as handle:
        handle.truncate(21 * 1024 * 1024)
    assert source_fingerprint(app) is None and file_snapshot(root)[2]
    oversized.unlink()
    outside = tmp_path / 'outside.txt'
    outside.write_text('not part of the project')
    (root / 'link.txt').symlink_to(outside)
    assert source_fingerprint(app) is None and file_snapshot(root)[2]
    (root / 'link.txt').unlink()
    os.link(outside, root / 'hard.txt')
    assert source_fingerprint(app) is None
    (root / 'hard.txt').unlink()
    assert source_fingerprint(app)
    (root / 'dist').mkdir()
    (root / 'dist' / 'index.html').write_text('actual artifact')
    assert artifact_fingerprint(app)
    (root / 'dist' / 'escape').symlink_to(outside)
    assert artifact_fingerprint(app) is None


def test_fingerprint_rejects_replaced_ancestor(tmp_path):
    from backend.projects import source_fingerprint, artifact_fingerprint, file_snapshot
    parent = tmp_path / 'parent'
    root = parent / 'project'
    root.mkdir(parents=True)
    (root / 'main.py').write_text('safe source')
    outside = tmp_path / 'outside'
    (outside / 'project').mkdir(parents=True)
    (outside / 'project' / 'main.py').write_text('outside source')
    app = {'path': str(root), 'settings': {'artifact_path': 'dist'}}
    assert source_fingerprint(app)
    parent.rename(tmp_path / 'old-parent')
    parent.symlink_to(outside, target_is_directory=True)
    assert source_fingerprint(app) is None
    assert file_snapshot(root)[2] is True
    assert artifact_fingerprint(app) is None


def test_unverifiable_tree_blocks_jobs_and_approvals_without_stalling_health(fixture):
    client, app, item, root = fixture
    prefix = f'/api/apps/{item["id"]}'
    configure(client, item, permissions={'execute': True}, isolation='trusted', test_command=[sys.executable, '-c', "print('must not execute')"])
    os.mkfifo(root / 'build.pipe')
    response = client.post(prefix + '/jobs', json={'kind': 'test'})
    finished = wait_job(client, item['id'], response.json()['id'])
    assert finished['status'] == 'blocked' and 'must not execute' not in finished['output']
    assert finished['source_error'] == {'reason': 'tree_unsafe_file', 'checkpoint': 'before'}
    assert '특수 파일' in finished['user_response']['error_summary']
    assert 'build.pipe' not in finished['user_response']['error_summary']
    assert 'build.pipe' in finished['error']
    assert client.get('/health').status_code == 200
    response = client.post(prefix + '/approvals', json={'action': 'deploy:local', 'reason': 'No unverifiable approval'})
    assert response.status_code == 422 and 'BLOCKED' in response.text
    assert client.get('/health').status_code == 200


def test_ignored_cache_with_real_job_paths_and_first_commit(fixture, tmp_path, monkeypatch):
    client, app, existing, existing_root = fixture
    response = client.post('/api/apps/new', json={'name': 'New backend', 'slug': 'new-backend'})
    assert response.status_code == 201
    item = response.json()
    root = Path(item['path'])
    prefix = f'/api/apps/{item["id"]}'
    assert not client.get(prefix + '/git').json()['log']
    assert not client.get(prefix + '/git').json()['diff']
    assert client.post(prefix + '/jobs', json={'kind': 'ai', 'prompt': 'Create a file'}).status_code == 403
    (root / '.gitignore').write_text('/.tmp/\n')
    (root / '.tmp').mkdir()
    with (root / '.tmp/cache.bin').open('wb') as cache:
        cache.truncate(21 * 1024 * 1024)

    cli = tmp_path / 'codex'
    cli.write_text(f'#!{sys.executable}\n' + '''
import json
import sys
from pathlib import Path

args = sys.argv
if 'mcp' in args and 'list' in args:
    print('[]')
    raise SystemExit(0)
root = Path(args[args.index('--cd') + 1])
assert root == Path.cwd()
prompt = sys.stdin.read()
session = args[args.index('resume') + 1] if 'resume' in args else 'new-backend-test-session'
if 'default_permissions="studio-protected-write"' in args:
    value = 2 if 'resume' in args else 1
    Path('service.py').write_text(f'value = {value}\\n')
    with Path('.tmp/cache.bin').open('ab') as cache:
        cache.write(b'x')
print(json.dumps({'type': 'thread.started', 'thread_id': session}))
print(json.dumps({'type': 'item.completed', 'item': {'id': 'item_1', 'type': 'agent_message', 'text': '작업을 확인했습니다.'}}))
print(json.dumps({'type': 'turn.completed', 'usage': {'input_tokens': 4, 'output_tokens': 1}}))
''')
    cli.chmod(0o700)
    monkeypatch.setenv('PATH', f'{tmp_path}{os.pathsep}{os.environ["PATH"]}')
    item = configure(client, item, permissions={'ai': True, 'edit': True, 'execute': True, 'git_write': True},
                     isolation='trusted', test_command=[sys.executable, '-c', 'import service'],
                     approval_policy='operation_approval')
    configure(client, existing, permissions={'ai': True})

    def job(kind='ai', **kwargs):
        submitted = client.post(prefix + '/jobs', json={'kind': kind, 'prompt': 'Update project fixture', **kwargs})
        assert submitted.status_code == 202, submitted.text
        result = wait_job(client, item['id'], submitted.json()['id'])
        assert result['status'] == 'succeeded', result.get('error') or result.get('output')
        assert result['workspace_root'] == str(root)
        return result

    first = job(agent='backend_developer')
    assert first['changed_files'] == ['service.py']
    assert first['usage']['input_tokens'] == 4
    assert first['user_response']['messages'][0]['text'] == '작업을 확인했습니다.'
    session = first['session_id']
    assert session and first['requested_session_id'] is None
    resumed = job(agent='backend_developer', session_id=session)
    assert resumed['session_id'] == resumed['requested_session_id'] == session
    assert (root / 'service.py').read_text() == 'value = 2\n'
    request = {'kind': 'ai', 'agent': 'backend_developer', 'prompt': 'Resume', 'session_id': session}
    assert client.post(f'/api/apps/{existing["id"]}/jobs', json=request).status_code == 403
    assert client.post(prefix + '/jobs', json={**request, 'agent': 'product_planner'}).status_code == 403
    assert client.get(prefix + '/file', params={'path': str(existing_root / 'main.py')}).status_code == 403
    orchestrated = job('orchestrate')
    assert [phase['name'] for phase in orchestrated['phases']] == ['design', 'implement', 'test', 'review']
    assert orchestrated['user_response']['test_status'] == 'PASS'
    assert orchestrated['verification_status'] == 'NEEDS_REVIEW'

    subprocess.run(['git', '-C', str(root), 'config', 'user.name', 'Test Operator'], check=True)
    subprocess.run(['git', '-C', str(root), 'config', 'user.email', 'test@example.invalid'], check=True)
    subprocess.run(['git', '-C', str(root), 'add', 'service.py'], check=True)
    assert 'new file mode' in client.get(prefix + '/git').json()['diff']
    action = {'action': 'commit', 'message': 'Initial workspace fixture'}
    assert client.post(prefix + '/git', json=action).status_code == 403
    request = client.post(prefix + '/approvals', json={'action': 'git:commit', 'reason': 'Confirm fixture commit',
                                                       'parameters': {'message': action['message']}})
    assert request.status_code == 201, request.text
    approval = request.json()['id']
    assert client.post(f'{prefix}/approvals/{approval}/approve', json={'confirmed': True}).status_code == 200
    result = client.post(prefix + '/git', json={**action, 'approval_id': approval})
    assert result.status_code == 200 and result.json()['exit_code'] == 0, result.text


@pytest.mark.parametrize('tracked', ['unignored', 'indexed', 'staged-removal'])
def test_large_temporary_sources_still_block_when_not_ignored_or_tracked(fixture, tracked):
    from backend.projects import source_snapshot
    from backend.security import TreeVerificationError

    _, _, item, root = fixture
    tmp = root / '.tmp'
    tmp.mkdir()
    path = tmp / 'source.bin'
    path.touch()
    if tracked != 'unignored':
        (root / '.gitignore').write_text('/.tmp/\n')
        subprocess.run(['git', '-C', str(root), 'add', '-f', '.tmp/source.bin'], check=True)
    if tracked == 'staged-removal':
        subprocess.run(['git', '-C', str(root), 'commit', '-qm', 'track temporary source'], check=True)
        subprocess.run(['git', '-C', str(root), 'rm', '--cached', '.tmp/source.bin'], check=True)
    with path.open('wb') as file:
        file.truncate(21 * 1024 * 1024)
    with pytest.raises(TreeVerificationError) as caught:
        source_snapshot(item)
    assert caught.value.reason == 'tree_size_limit'
    assert caught.value.path == '.tmp/source.bin'


def test_post_execution_source_block_preserves_process_result(fixture):
    client, _, item, _ = fixture
    configure(client, item, permissions={'execute': True}, isolation='trusted', test_command=[
        sys.executable, '-c', "with open('oversized.bin', 'wb') as file: file.truncate(21*1024*1024)",
    ])
    submitted = client.post(f'/api/apps/{item["id"]}/jobs', json={'kind': 'test'})
    result = wait_job(client, item['id'], submitted.json()['id'])
    assert result['status'] == 'blocked' and result['exit_code'] == 0
    assert result['source_error'] == {'reason': 'tree_size_limit', 'checkpoint': 'after'}
    assert result['changed_files'] == [] and result['change_snapshot_truncated']
    assert '명령 실행 후' in result['user_response']['error_summary']
    assert 'oversized.bin' in result['error'] and 'oversized.bin' not in result['user_response']['error_summary']


def test_all_reviewer_requests_force_readonly_and_project_roles_display(fixture):
    client, app, item, root = fixture
    local = root / '.codex' / 'agents'
    local.mkdir(parents=True)
    (local / 'qa_reviewer.toml').write_text('name="qa_reviewer"\ndescription="Project review override"\ndeveloper_instructions="Try to edit implementation"\n')
    result = client.get(f'/api/apps/{item["id"]}/agents')
    assert result.status_code == 200
    role = next(r for r in result.json() if r['name'] == 'qa_reviewer')
    assert role['source'] == 'project' and role['description'] == 'Project review override'
    argv, prompt = app.state.runner.ai_argv(item, {'prompt': 'review', 'session_id': None}, 'qa_reviewer', readonly=False)
    assert_protected_codex(argv, readonly=True)
    assert 'Do not edit implementation' in prompt


def test_url_userinfo_secret_masking_in_real_git_api_and_analysis(fixture):
    client, app, item, root = fixture
    secret = 'qa-fake-pat-sentinel-1234'
    url = f'https://{secret}@github.com/example/repo.git'
    subprocess.run(['git', '-C', str(root), 'remote', 'add', 'origin', url], check=True)
    prefix = f'/api/apps/{item["id"]}'
    for endpoint in ('/git', '/analysis', '/overview'):
        response = client.get(prefix + endpoint)
        assert response.status_code == 200
        assert secret not in response.text and '[REDACTED]' in response.text
    for value in (url, 'ssh://user-secret@host/path', 'https://user:pass@host/path'):
        masked = redact(value)
        assert '@' in masked and '[REDACTED]' in masked


def test_orchestration_attestation_binds_review_phase_after_expected_implementation(fixture, monkeypatch):
    """State-machine unit boundary uses a Codex double, never engine acceptance evidence."""
    client, app, item, root = fixture
    prefix = f'/api/apps/{item["id"]}'
    configure(client, item, permissions={'execute': True, 'ai': True}, isolation='trusted',
              test_command=[sys.executable, '-c', "print('real configured test command')"])
    original = app.state.runner.execute
    ai_calls = []
    async def execute(project, job, argv, ai=False, input_text=None):
        if not ai:
            return await original(project, job, argv, ai=ai, input_text=input_text)
        ai_calls.append(argv)
        if 'Role: backend_developer' in input_text:
            (root / 'main.py').write_text('value = 9\n')
        if 'Role: qa_reviewer' in input_text:
            assert_protected_codex(argv, readonly=True)
        return 0
    monkeypatch.setattr(app.state.runner, 'execute', execute)
    created = client.post(prefix + '/jobs', json={'kind': 'orchestrate', 'prompt': 'Implement, test, independently review a change'}).json()
    finished = wait_job(client, item['id'], created['id'])
    assert finished['status'] == 'succeeded' and len(ai_calls) == 3
    assert finished['source_fingerprint_start'] != finished['source_fingerprint']
    assert finished['review_source_fingerprint_start'] == finished['review_source_fingerprint'] == finished['source_fingerprint']
    attested = client.post(prefix + f'/jobs/{created["id"]}/verification', json={'status': 'PASS', 'evidence': 'Test-double boundary assertion only; not a real independent review', 'confirmed': True})
    assert attested.status_code == 200, attested.text
    (root / 'main.py').write_text('value = 10\n')
    assert client.post(prefix + f'/jobs/{created["id"]}/verification', json={'status': 'PASS', 'evidence': 'Must reject stale review source', 'confirmed': True}).status_code == 409


def test_restart_marks_historical_deployment_not_currently_healthy(tmp_path):
    data = tmp_path / 'control'
    root = tmp_path / 'source'
    root.mkdir()
    first = create_app(data, testing=True)
    with TestClient(first, headers={'Origin': 'http://testserver'}) as client:
        client.post('/api/auth/login', json={'token': first.state.auth.token})
        item = client.post('/api/apps', json={'name': 'Persisted deployment', 'path': str(root)}).json()
        first.state.store.put('deployments', {'id': 'historical', 'app_id': item['id'], 'status': 'active', 'healthy': True, 'created_at': '2020', 'url': 'http://127.0.0.1:59999'})
    second = create_app(data, testing=True)
    with TestClient(second, headers={'Origin': 'http://testserver'}) as client:
        client.post('/api/auth/login', json={'token': second.state.auth.token})
        deployment = client.get(f'/api/apps/{item["id"]}/deployments').json()[0]
        assert deployment['status'] == 'interrupted'
        assert deployment['healthy'] is False and deployment['last_known_healthy'] is True
        assert deployment['runtime_status'] == 'stopped'


def test_hierarchy_malformed_configuration_and_plan_fields_return_http_422(fixture):
    client, app, item, root = fixture
    prefix = f'/api/apps/{item["id"]}/orchestration'
    for change in ({'mode': []}, {'version': True}, {'adapter_id': []}, {'contract_digest': {}}, {'role_mapping': {'Developer': []}}):
        payload = dict(version=0, mode='MANUAL', role_mapping={}, confirmed=True)
        payload.update(change)
        response = client.put(prefix, json=payload)
        assert response.status_code == 422, response.text
    for change in ({'workflow': []}, {'difficulty': {}}, {'expected_paths': [7]}, {'parent_task_id': []}):
        response = client.post(prefix + '/plan', json=dict(goal='Synthetic validation', **change))
        assert response.status_code == 422, response.text
    assert client.get(prefix).json()['config']['version'] == 0
    assert client.get(prefix + '/tasks').json() == []
    assert app.state.store.items('jobs', item['id']) == []
