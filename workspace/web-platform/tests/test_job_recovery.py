import pytest

from test_backend import configure, fixture


def saved_job(app, job_id, status, minute, **changes):
    return {
        'id': job_id, 'app_id': app['id'], 'kind': 'orchestrate', 'agent': None,
        'status': status, 'created_at': f'2026-12-17T10:{minute:02}:00+00:00',
        'started_at': f'2026-12-17T10:{minute:02}:00+00:00',
        'finished_at': f'2026-12-17T10:{minute:02}:30+00:00', 'workspace_root': app['path'], 'git_identity': 'fixture-owned-git',
        'prompt': '등록된 같은 작업', 'profile': None, 'exit_code': 0 if status == 'succeeded' else 1,
        'verification_status': 'NEEDS_REVIEW' if status == 'succeeded' else 'FAIL',
        'output': '보존할 원본 로그', 'response_messages': [], 'phases': [], 'changed_files': [], **changes,
    }


def history(client, app_id):
    response = client.get(f'/api/apps/{app_id}/jobs?view=history')
    assert response.status_code == 200
    return {job['id']: job for job in response.json()}


def test_successful_retry_resolves_failed_ancestors_without_rewriting_history(fixture):
    client, service, app, _ = fixture
    records = [
        saved_job(app, 'original', 'failed', 1),
        saved_job(app, 'retry-failed', 'failed', 2, retry_of='original', retry_root='original'),
        saved_job(app, 'retry-success', 'succeeded', 3, retry_of='retry-failed', retry_root='original'),
        saved_job(app, 'unrelated', 'failed', 4),
        saved_job(app, 'other-success', 'succeeded', 5),
        saved_job(app, 'retry-on-other-ref', 'succeeded', 6, retry_of='original', git_identity='different-git-ref'),
    ]
    for job in records:
        service.state.store.put('jobs', job)
    display = history(client, app['id'])
    recovery = {'job_id': 'retry-success', 'finished_at': records[2]['finished_at'], 'source': 'retry'}
    assert display['original']['status'] == display['retry-failed']['status'] == 'failed'
    assert display['original']['recovery'] == display['retry-failed']['recovery'] == recovery
    assert not display['unrelated'].get('recovery')
    assert service.state.store.get('jobs', 'original') == records[0]
    assert service.state.store.get('jobs', 'retry-failed') == records[1]
    assert service.state.store.get('jobs', 'retry-success') == records[2]


def test_confirmed_link_uses_existing_later_completion_and_keeps_failure_evidence(fixture):
    client, service, app, _ = fixture
    configure(client, app, permissions={'ai': True})
    original = saved_job(app, 'failed-task', 'failed', 1, prompt='원래 지시')
    candidate = saved_job(app, 'completed-task', 'succeeded', 2, kind='ai', prompt='수정 후 같은 작업 완료')
    for job in (original, candidate):
        service.state.store.put('jobs', job)
    path = f'/api/apps/{app["id"]}/jobs/{original["id"]}/recovery'
    refused = client.post(path, json={'recovered_by': candidate['id'], 'confirmed': False})
    assert refused.status_code in (400, 403, 409, 422)
    assert not history(client, app['id'])[original['id']].get('recovery')
    accepted = client.post(path, json={'recovered_by': candidate['id'], 'confirmed': True})
    assert accepted.status_code == 200, accepted.text
    metadata = {'job_id': candidate['id'], 'finished_at': candidate['finished_at'], 'source': 'linked'}
    assert accepted.json() == metadata
    assert history(client, app['id'])[original['id']]['recovery'] == metadata
    assert service.state.store.get('jobs', candidate['id']) == candidate
    stored = service.state.store.get('jobs', original['id'])
    assert all(stored[key] == value for key, value in original.items())
    assert service.state.store.query('SELECT operation FROM audits WHERE app_id=? ORDER BY rowid DESC LIMIT 1',
                                     (app['id'],))[0]['operation'].startswith('job.')
    service.state.store.put('jobs', {**candidate, 'verification_status': 'FAIL'})
    assert not history(client, app['id'])[original['id']].get('recovery')


@pytest.mark.parametrize('candidate_updates', [
    {'status': 'running', 'exit_code': None, 'finished_at': None},
    {'exit_code': 1},
    {'verification_status': 'REVERIFY_REQUIRED'},
    {'kind': 'test'},
    {'kind': 'ai', 'phases': [{'name': 'ai', 'readonly': True}]},
    {'finished_at': '2026-12-17T09:00:00+00:00'},
    {'workspace_root': '/different/working/root'},
])
def test_recovery_rejects_unconfirmed_or_unrelated_execution(fixture, candidate_updates):
    client, service, app, _ = fixture
    configure(client, app, permissions={'ai': True})
    original = saved_job(app, 'failed-task', 'failed', 1)
    candidate = {**saved_job(app, 'candidate-task', 'succeeded', 2, retry_of=original['id']), **candidate_updates}
    for job in (original, candidate):
        service.state.store.put('jobs', job)
    response = client.post(f'/api/apps/{app["id"]}/jobs/{original["id"]}/recovery',
                           json={'recovered_by': candidate['id'], 'confirmed': True})
    assert response.status_code in (400, 403, 404, 409, 422)
    assert not history(client, app['id'])[original['id']].get('recovery')


def test_recovery_cannot_link_a_job_in_another_project(fixture, tmp_path):
    client, service, app, _ = fixture
    configure(client, app, permissions={'ai': True})
    other_root = tmp_path / 'other-root'
    other_root.mkdir()
    created = client.post('/api/apps', json={'name': 'Separate project', 'path': str(other_root)})
    assert created.status_code == 201
    other = created.json()
    original = saved_job(app, 'failed-task', 'failed', 1)
    candidate = saved_job(other, 'foreign-completion', 'succeeded', 2, retry_of=original['id'])
    for job in (original, candidate):
        service.state.store.put('jobs', job)
    response = client.post(f'/api/apps/{app["id"]}/jobs/{original["id"]}/recovery',
                           json={'recovered_by': candidate['id'], 'confirmed': True})
    assert response.status_code == 404
    assert not history(client, app['id'])[original['id']].get('recovery')
