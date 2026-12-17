import socket
import sys
from pathlib import Path

from test_backend import assert_protected_codex, configure, fixture, wait_job


def test_global_policy_is_inherited_and_app_override_is_independent(fixture, tmp_path):
    client, _, app, _ = fixture
    route = '/api/system/approval-policy'
    prefix = f'/api/apps/{app["id"]}'
    assert client.get(route).json() == {'mode': 'sensitive_only'}
    granted = client.patch(prefix, json={'settings': {'permissions': {'ai': True, 'edit': True, 'execute': True}}})
    assert granted.status_code == 200
    assert granted.json()['approval_policy'] == {'global': 'sensitive_only', 'project': 'inherit', 'effective': 'sensitive_only'}
    assert client.patch(prefix, json={'settings': {'permissions': {'terminal': True}}}).status_code == 403
    assert client.patch(prefix, json={'settings': {'allow_network': True}}).status_code == 403
    assert client.patch(route, json={'mode': 'allow_everything'}).status_code == 422
    assert client.patch(route, json={'mode': 'operation_approval'}).json() == {'mode': 'operation_approval'}
    assert client.get(prefix).json()['approval_policy']['effective'] == 'operation_approval'
    assert client.patch(prefix, json={'settings': {'approval_policy': 'sensitive_only'}}).status_code == 200

    other_path = tmp_path / 'other-policy-fixture'
    other_path.mkdir()
    registered = client.post('/api/apps', json={'name': 'Other fixture policy', 'path': str(other_path)})
    assert registered.status_code == 201
    other = registered.json()
    assert other['approval_policy']['effective'] == 'operation_approval'
    assert client.patch(f'/api/apps/{other["id"]}', json={'settings': {'permissions': {'execute': True}}}).status_code == 403
    assert client.get(prefix).json()['approval_policy']['effective'] == 'sensitive_only'


def test_local_git_skips_redundant_approval_but_remote_and_permissions_stay_gated(fixture):
    client, _, app, root = fixture
    prefix = f'/api/apps/{app["id"]}'
    assert client.post(prefix + '/git', json={'action': 'branch', 'branch': 'local-task'}).status_code == 403
    configure(client, app, permissions={'git_write': True})
    created = client.post(prefix + '/git', json={'action': 'branch', 'branch': 'local-task'})
    assert created.status_code == 200 and created.json()['status'] == 'succeeded'
    assert client.get(prefix + '/approvals').json() == []
    (root / '.git/info/exclude').write_text('.env\n')
    for action in ('push', 'pull'):
        assert client.post(prefix + '/git', json={'action': action}).status_code == 403
    configure(client, app, approval_policy='operation_approval')
    assert client.post(prefix + '/git', json={'action': 'branch', 'branch': 'confirmation-needed'}).status_code == 403


def _environment_grant(client, item, keys, profile='default'):
    prefix = f'/api/apps/{item["id"]}'
    pending = client.post(prefix + '/approvals', json={
        'action': 'job:environment', 'reason': 'Isolated test using explicitly selected fixture credentials',
        'parameters': {'profile': profile, 'keys': keys},
    })
    assert pending.status_code == 201, pending.text
    assert pending.json()['status'] == 'pending'
    approval_id = pending.json()['id']
    assert client.post(prefix + f'/approvals/{approval_id}/approve', json={'confirmed': True}).status_code == 200
    return approval_id


def test_ordinary_jobs_hide_credentials_and_one_approved_test_uses_only_selected_keys(fixture):
    client, service, app, root = fixture
    prefix = f'/api/apps/{app["id"]}'
    selected, other = '4827', 'fixture-other-private-secret'
    inputs = {'USE_IN_TEST': selected, 'KEEP_OUT': other}
    assert client.patch(prefix, json={'environment': inputs}).status_code == 403
    assert client.patch(prefix, json={'environment': inputs, 'confirm_environment': True}).status_code == 200
    (root / 'paper.env.txt').write_text('fixture-file-credential-not-readable')
    (root / '.tmp').mkdir()
    (root / '.tmp/runtime.env').write_text('fixture-generated-credential-not-readable')
    server = socket.socket()
    server.bind(('127.0.0.1', 0))
    server.listen()
    port = server.getsockname()[1]
    try:
        configure(client, app, permissions={'ai': True, 'execute': True}, isolation='sandbox', allow_network=True,
                  test_command=[sys.executable, '-c', f"""
import os
import socket
from pathlib import Path

assert 'KEEP_OUT' not in os.environ
for filename in ('.env', 'paper.env.txt', '.tmp/runtime.env'):
    try:
        value = Path(filename).read_text()
    except PermissionError:
        continue
    assert value == ''
s = socket.socket()
s.settimeout(0.3)
assert s.connect_ex(('127.0.0.1', {port})) != 0
print(os.getenv('USE_IN_TEST', 'ordinary job has no project credentials'))
if 'USE_IN_TEST' in os.environ:
    assert len(os.environ['USE_IN_TEST']) == 4
    try:
        Path('credential-copy.txt').write_text(os.environ['USE_IN_TEST'])
    except OSError:
        pass
    else:
        raise AssertionError('credential test must not write project files')
    print('condition-checked-in-credential-test')
"""])
        runner = service.state.runner
        assert 'USE_IN_TEST' not in runner.environment(app['id'], ai=True)
        argv, _ = runner.ai_argv(service.state.store.get('apps', app['id']), {'prompt': 'Fixture task'}, 'backend_developer')
        assert_protected_codex(argv, readonly=False)
        ordinary = client.post(prefix + '/jobs', json={'kind': 'test'})
        assert ordinary.status_code == 202
        job = wait_job(client, app['id'], ordinary.json()['id'])
        assert job['status'] == 'succeeded' and 'ordinary job has no project credentials' in job['output'], job.get('error') or job['output']

        assert client.post(prefix + '/jobs', json={'kind': 'test', 'environment_keys': ['USE_IN_TEST']}).status_code == 403
        grant = _environment_grant(client, app, ['USE_IN_TEST'])
        wrong = {'kind': 'test', 'environment_keys': ['KEEP_OUT'], 'approval_id': grant}
        assert client.post(prefix + '/jobs', json=wrong).status_code in (403, 409)
        payload = {'kind': 'test', 'environment_keys': ['USE_IN_TEST'], 'approval_id': grant}
        approved = client.post(prefix + '/jobs', json=payload)
        assert approved.status_code == 202, approved.text
        assert 'sensitive_environment' not in approved.json()
        assert client.post(prefix + '/jobs', json=payload).status_code in (403, 409)
        done = wait_job(client, app['id'], approved.json()['id'])
        assert done['status'] == 'succeeded' and '원본 출력은 보관하지 않습니다' in done['output'], done.get('error') or done['output']
        assert selected not in done['output'] and other not in str(done)
        assert 'condition-checked-in-credential-test' not in done['output']
        assert not (root / 'credential-copy.txt').exists()
        assert 'sensitive_environment' not in done
        assert any(record['id'] == grant and record['status'] == 'consumed' for record in client.get(prefix + '/approvals').json())
    finally:
        server.close()


def test_environment_approval_is_invalid_after_value_change(fixture):
    client, _, app, _ = fixture
    prefix = f'/api/apps/{app["id"]}'
    configure(client, app, permissions={'execute': True}, test_command=[sys.executable, '-c', 'pass'])
    payload = {'environment': {'CREDENTIAL': 'previous-fixture-value'}, 'confirm_environment': True}
    assert client.patch(prefix, json=payload).status_code == 200
    grant = _environment_grant(client, app, ['CREDENTIAL'])
    assert client.patch(prefix, json={**payload, 'environment': {'CREDENTIAL': 'changed-fixture-value'}}).status_code == 200
    reply = client.post(prefix + '/jobs', json={'kind': 'test', 'environment_keys': ['CREDENTIAL'], 'approval_id': grant})
    assert reply.status_code == 409 and 'changed-fixture-value' not in reply.text
