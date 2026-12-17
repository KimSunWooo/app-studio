import asyncio
import hashlib
import json
import subprocess
import sys

import httpx
import pytest

from backend.job_response import observe_problem, observe_response, public_text, response_view, summary_event
from backend.main import create_app
from backend.projects import register
from backend.runner import Runner
from backend.security import Auth
from backend.store import Store


def identity(value):
    return value


def message(text, kind='item.completed', item_id='item_0'):
    return dict(type=kind, item=dict(type='agent_message', id=item_id, text=text))


@pytest.mark.parametrize(('verdict_text', 'decision'), [
    ('로그와 변경을 확인했습니다.\nAPP_STUDIO_REVIEW: REWORK', 'REWORK'),
    ('로그와 변경을 확인했습니다.\nAPP_STUDIO_REVIEW: BLOCKED', 'BLOCKED'),
    ('로그와 변경을 확인했습니다.\nAPP_STUDIO_REVIEW: CONTINUE', 'CONTINUE'),
    ('APP_STUDIO_REVIEW: REWORK', None),
    ('로그와 변경을 확인했습니다. APP_STUDIO_REVIEW: REWORK', None),
    ('로그와 변경을 확인했습니다.\n```\nAPP_STUDIO_REVIEW: REWORK', None),
    ('로그와 변경을 확인했습니다.\nAPP_STUDIO_REVIEW: BLOCKED\nAPP_STUDIO_REVIEW: REWORK', None),
    ('로그와 변경을 확인했습니다.\nAPP_STUDIO_REVIEW: REWORK\n최종 검수 결과 대기.', None),
])
def test_only_final_independent_review_marker_is_machine_evidence(verdict_text, decision):
    phase = dict(name='review', attempt=1)
    job = dict(kind='orchestrate', status='running', phases=[phase])
    observe_response(job, message(verdict_text, 'item.updated'), identity)
    assert phase.get('review_decision') is None
    completion = message(verdict_text)
    observe_response(job, completion, identity)
    observe_response(job, completion, identity)
    assert phase.get('review_decision') == decision
    if decision:
        assert 'APP_STUDIO_REVIEW' not in response_view(job, identity)['messages'][0]['text']
        observe_response(job, message('승인이 필요합니다.\nAPP_STUDIO_REVIEW: BLOCKED', item_id='different'), identity)
        assert phase.get('review_decision') is None


def test_response_distinguishes_absent_review_and_incomplete_current_tests():
    historical = dict(kind='orchestrate', status='failed', verification_status='FAIL',
                      phases=[dict(name='implement', ai=True, status='failed', exit_code=1)])
    assert response_view(historical, identity)['review_status'] == 'NOT_TESTED'
    job = dict(kind='orchestrate', status='running', rework_attempt=1, required_test_count=2, phases=[
        dict(name='test', status='failed', exit_code=1, attempt=0),
        dict(name='review', status='succeeded', exit_code=0, attempt=0),
        dict(name='test', status='succeeded', exit_code=0, attempt=1),
    ])
    projected = response_view(job, identity)
    assert projected['test_status'] == 'NOT_TESTED'
    assert projected['review_status'] == 'NOT_TESTED'
    assert '자동 보완 1회차' in projected['phase']
    job['phases'].extend([dict(name='test', status='succeeded', exit_code=0, attempt=1),
                          dict(name='review', status='running', attempt=1)])
    projected = response_view(job, identity)
    assert projected['test_status'] == 'PASS'
    assert projected['review_status'] == 'RUNNING'


def test_public_text_preserves_readable_markdown_and_hides_raw_material():
    content = """## 검증 결과

- 변경 범위를 확인했습니다.
- `git diff --stat`
1. rg --files
Git 상태를 확인했습니다.

| 단계 | 결과 |
| --- | --- |
| 독립 검수 | 대기 |

```diff
diff --git a/test.py b/test.py
+ full source
```
{"internal":"raw event"}
Traceback (most recent call last):
    File "/home/studio/project/private.py", line 111
ModuleNotFoundError: fixture
rg --files
backend/secret.py:2:search result
Session ID: session_example
자세한 위치는 /home/user/repo/private.txt에 있습니다.
```json
{"unfinished":"do not show"}
"""
    safe = public_text(content)
    for value in ('## 검증 결과', '- 변경 범위를 확인했습니다.', '| 독립 검수 | 대기 |',
                  'Git 상태를 확인했습니다.', '[내부 경로]'):
        assert value in safe
    for value in ('git diff', 'full source', 'raw event', 'private.py', 'Traceback',
                  'ModuleNotFoundError', 'rg --files', 'search result', 'session_example', 'unfinished'):
        assert value not in safe
    assert public_text('{"type":') == ''
    assert public_text('["session data"') == ''
    assert public_text('응답\ud800') == '응답'


INLINE_DIAGNOSTICS = '''## 진행 상황
구현을 확인했습니다.
Codex 이벤트: {"type":"thread.started","thread_id":"private-thread-value"}
실행 명령: git status --short
Stack trace: java.lang.RuntimeException: private stack detail
상세 위치는 `/srv/studio/private/path.log`에 있습니다.
확인했습니다. “rg --files” 결과 원문은 로그에 있습니다.
테스트 근거는 backend/test_fixture.py에 있습니다.

| 단계 | 결과 |
| --- | --- |
| 개발 | **완료** |
'''


def test_inline_diagnostics_are_omitted_in_live_and_saved_replies():
    job = dict(kind='ai', agent='developer', output=json.dumps(message(INLINE_DIAGNOSTICS)))
    legacy_reply = response_view(job, identity)['messages'][0]['text']
    assert observe_response(job, message(INLINE_DIAGNOSTICS), identity)
    live_reply = response_view(job, identity)['messages'][0]['text']
    # Jobs written before this filter can already contain a projected reply.
    job['response_messages'][0]['text'] = INLINE_DIAGNOSTICS
    assert response_view(job, identity)['messages'][0]['text'] == live_reply == legacy_reply
    assert json.loads(job['output'])['item']['text'] == INLINE_DIAGNOSTICS
    for value in ('## 진행 상황', '구현을 확인했습니다.', '[내부 경로]',
                  '결과 원문은 로그에 있습니다.', '[프로젝트 파일]', '| 개발 | **완료** |'):
        assert value in live_reply
    for raw in ('Codex 이벤트', 'thread.started', 'private-thread-value', 'git status', 'Stack trace',
                'RuntimeException', 'private stack detail', '/srv/studio', 'path.log', 'rg --files',
                'backend/test_fixture.py'):
        assert raw not in live_reply


def test_formatted_and_partial_inline_diagnostics_do_not_leak_details():
    result = public_text('''검수 기준을 확인했습니다.
> - **실행 명령**: `git status --short`
1. **스택 트레이스:** java.lang.RuntimeException: quoted detail
접근 권한을 확인했습니다. 세션 ID: private-value
이벤트 원문 {"type":"item.completed",
  "item":{"text":"braces }}} and private command"}}
다음 단계로 넘어갑니다.
명령 결과를 일반 문장으로 정리했습니다.
불완전한 데이터: {"type":"thread.started",
   "thread_id":"incomplete-private-value"
''')
    assert '접근 권한을 확인했습니다.' in result
    assert '다음 단계로 넘어갑니다.' in result
    assert '명령 결과를 일반 문장으로 정리했습니다.' in result
    for raw in ('git status', 'quoted detail', 'private-value', 'item.completed', 'private command',
                'thread.started', 'incomplete-private-value'):
        assert raw not in result


def test_progress_is_upserted_deduplicated_and_scoped_to_the_turn():
    job = dict(kind='ai', agent='developer', phases=[{'name': 'implement', '_turn_index': 1}])
    progress = message('구현을 시작했습니다.', 'item.updated')
    final = message('구현을 완료했습니다.')
    assert observe_response(job, progress, identity)
    assert not observe_response(job, progress, identity)
    assert observe_response(job, final, identity)
    assert not observe_response(job, final, identity)
    assert not observe_response(job, progress, identity)
    job['phases'][0]['_turn_index'] = 2
    assert observe_response(job, message('테스트를 준비했습니다.'), identity)
    assert [row['text'] for row in response_view(job, identity)['messages']] == [
        '구현을 완료했습니다.', '테스트를 준비했습니다.',
    ]
    updated = message('중간 응답입니다.', 'item.updated', 'item_3')
    filtered = message('{"type": "thread.started"}', item_id='item_3')
    assert observe_response(job, updated, identity)
    assert observe_response(job, filtered, identity)
    assert not observe_response(job, updated, identity)
    assert not any('중간' in row['text'] for row in response_view(job, identity)['messages'])
    assert not observe_response(job, dict(type=[]), identity)


def test_only_actual_phase_results_determine_summary_verification():
    no_match = dict(type='item.completed', item=dict(
        type='command_execution', command='rg absent', aggregated_output='검색 출력', exit_code=1,
    ))
    job = dict(kind='orchestrate', status='succeeded', output=json.dumps(message('무단 테스트 출력')),
               phases=[dict(name='test', status='succeeded', exit_code=0)], changed_files=['fixture.py'],
               verification_status='NEEDS_REVIEW')
    assert not observe_response(job, no_match, identity)
    result = response_view(job, identity)
    assert result['messages'] == []
    assert result['test_status'] == 'PASS'
    assert result['review_status'] == 'NEEDS_REVIEW'
    assert result['changed_count'] == 1
    assert result['needs_approval']
    job['phases'].append(dict(name='test', status='failed', exit_code=1))
    job.update(status='failed', verification_status='FAIL', error='Traceback /tmp/private')
    result = response_view(job, identity)
    assert result['test_status'] == 'FAIL'
    assert result['review_status'] == 'NOT_TESTED'
    assert '테스트가 통과하지 못했습니다' in result['error_summary']
    assert '/tmp/private' not in result['error_summary']
    assert response_view(dict(kind='test', status='blocked', phases=[]), identity)['test_status'] == 'NOT_TESTED'


def test_typed_codex_error_adds_natural_reason_only_to_failed_job():
    job = dict(kind='ai', status='running')
    observe_problem(job, dict(type='item.completed', message='HTTP 429 search result'))
    assert '_response_problem' not in job
    observe_problem(job, dict(type='turn.failed', error=dict(message='HTTP 429 for /tmp/private')))
    assert response_view(job, identity)['error_summary'] is None
    job['status'] = 'failed'
    issue = response_view(job, identity)['error_summary']
    assert '호출을 제한했습니다' in issue
    assert '429' not in issue and '/tmp/private' not in issue
    job['status'] = 'succeeded'
    assert response_view(job, identity)['error_summary'] is None
    observe_problem(job, dict(type='turn.completed'))
    assert '_response_problem' not in job


def test_legacy_recovers_prose_but_never_machine_json_or_other_job_stdout():
    output = '\n'.join([json.dumps(message('진행 중', 'item.updated')), '{broken',
                        json.dumps(message('확인했습니다.')), json.dumps(message('확인했습니다.'))])
    assert response_view(dict(kind='ai', output=output), identity)['messages'] == [
        dict(text='확인했습니다.', agent=None, phase='개발'),
    ]
    for job in (dict(kind='analysis'), dict(kind='review', autonomy_run_id='internal'), dict(kind='test')):
        assert response_view({**job, 'output': output}, identity)['messages'] == []
        if job['kind'] != 'test':
            assert not observe_response(job, message('{"status":"PASS"}'), identity)


def test_historical_journal_recovers_ai_phases_and_ignores_test_stdout():
    job = dict(kind='orchestrate', status='failed', usage={'input_tokens': 8, 'output_tokens': 2},
               output=json.dumps(message('검증 출력을 응답으로 표시하면 안 됩니다.')),
               phases=[dict(name='test', status='failed', exit_code=1)])
    draft = json.dumps(message('설계를 시작했습니다.', 'item.updated'), ensure_ascii=False) + '\n'
    complete = json.dumps(message('설계를 완료했습니다.\n실행 명령: git status'), ensure_ascii=False) + '\n'
    journal = [('phase.start', dict(name='design', ai=True, agent='architect')),
               ('output', dict(text=draft[:43])), ('output', dict(text=draft[43:] + complete)),
               ('phase.finish', {'name': 'design'}),
               ('phase.start', dict(name='implement', ai=True, agent='developer')),
               ('output', dict(text=json.dumps(message('구현 상태를 확인했습니다.', 'item.updated')) + '\n')),
               ('output', dict(text='{"type":"item.completed","item":', truncated=True)),
               ('phase.finish', {'name': 'implement'}),
               ('phase.start', dict(name='test', ai=False)), ('output', dict(text=job['output'])),
               ('phase.finish', {'name': 'test'})]
    original = json.dumps(job, sort_keys=True)
    view = response_view(job, identity, journal=journal)
    assert view['messages'] == [dict(text='설계를 완료했습니다.', agent='architect', phase='설계'),
                                dict(text='구현 상태를 확인했습니다.', agent='developer', phase='구현')]
    assert view['status'] == 'failed' and view['test_status'] == 'FAIL'
    assert json.dumps(job, sort_keys=True) == original


def test_historical_approval_and_error_display_do_not_change_execution_status():
    output = json.dumps([message('첫 번째 초안', 'item.updated'), {'type': 'turn.completed'},
                         {'type': 'turn.started'}, message('다음 요청을 확인했습니다.'),
                         {'type': 'turn.failed', 'error': {'message': 'HTTP 429 at /tmp/credentials'}}], indent=2)
    job = dict(kind='review', status='failed', verification_status='NEEDS_REVIEW', output=output)
    result = response_view(job, identity)
    assert [row['text'] for row in result['messages']] == ['첫 번째 초안', '다음 요청을 확인했습니다.']
    assert result['status'] == 'failed' and result['review_status'] == 'NEEDS_REVIEW'
    assert result['needs_approval'] is True
    assert '호출을 제한했습니다' in result['error_summary'] and '/tmp' not in result['error_summary']
    for status in ('approval_wait', 'APPROVAL_WAIT', 'awaiting_approval'):
        waiting = response_view(dict(kind='review', status=status), identity)
        assert waiting['status'] == status and waiting['needs_approval'] is True
        assert '승인' in waiting['next_action']
    waiting_review = response_view(dict(kind='review', status='succeeded', verification_status='NEEDS_REVIEW_APPROVAL'), identity)
    assert waiting_review['needs_approval'] and waiting_review['review_status'] == 'NEEDS_REVIEW_APPROVAL'


def test_historical_native_reply_uses_its_own_saved_attempt_not_the_latest_job(tmp_path):
    evidence_path = f'tmp/orchestration-runs/safe-task/{"a"*32}/primary.json'
    path = tmp_path / evidence_path
    path.parent.mkdir(parents=True)
    report = dict(exit_code=0, failure=None, observed=dict(session='saved-native-session'),
                  telemetry=dict(stream_complete=True), input={}, output='이전 개발 결과입니다.')
    raw = json.dumps(report).encode()
    path.write_bytes(raw)
    digest = hashlib.sha256(raw).hexdigest()
    attempt = {key: value for key, value in report.items() if key != 'output'}
    attempt.update(evidence=evidence_path, evidence_sha256=digest)
    job = dict(id='earlier', kind='native', execution_owner='project_native', status='cancelled',
               output=json.dumps(dict(id='safe-task', attempts=[attempt]), indent=2))
    task = dict(job_id='later', native_task_id='safe-task', adapter_id='portfolio-cli-v1', status='COMPLETED',
                verification=dict(status='PASS', evidence=[]), usage=[dict(evidence=evidence_path,
                evidence_hash=digest, agent='developer', evidence_status='HASH_VERIFIED')])
    view = response_view(job, identity, task, tmp_path)
    assert view['messages'] == [dict(text='이전 개발 결과입니다.', agent='developer', phase='구현')]
    assert view['status'] == 'cancelled' and view['review_status'] == 'NOT_TESTED'
    assert response_view({**job, 'output': ''}, identity, task, tmp_path)['messages'] == []
    path.write_bytes(raw + b' ')
    assert response_view(job, identity, task, tmp_path)['messages'] == []


def test_native_failed_reply_requires_an_exact_job_bound_valid_output(tmp_path):
    evidence_path = f'tmp/orchestration-runs/safe-task/{"a"*32}/primary.json'
    path = tmp_path / evidence_path
    path.parent.mkdir(parents=True)
    recovered = {'output': '실패 원인을 확인했습니다.', 'exit_code': 1, 'failure': 'application',
                 'observed': {'session': 'native-session'}, 'telemetry': {'stream_complete': True}}
    raw = json.dumps(recovered).encode()
    path.write_bytes(raw)
    attempt = {key: value for key, value in recovered.items() if key != 'output'}
    attempt.update(evidence=evidence_path, evidence_sha256=hashlib.sha256(raw).hexdigest())
    job = dict(id='earlier', kind='native', execution_owner='project_native', status='failed',
               output=json.dumps(dict(id='safe-task', attempts=[attempt]), indent=2))
    task = dict(job_id='later', native_task_id='safe-task', adapter_id='portfolio-cli-v1', status='COMPLETED',
                verification={'status': 'PASS', 'evidence': []})
    view = response_view(job, identity, task, tmp_path)
    assert view['status'] == 'failed' and view['review_status'] == 'NOT_TESTED'
    assert view['messages'][0]['text'] == '실패 원인을 확인했습니다.'


def test_native_response_requires_verified_attempt_identity_and_bytes(tmp_path):
    attempt = f'tmp/orchestration-runs/safe-task/{"b"*32}/primary.json'
    evidence_file = tmp_path / attempt
    evidence_file.parent.mkdir(parents=True)
    observed = dict(exit_code=0, failure=None, observed=dict(session='fixture-native-session'),
                    telemetry=dict(stream_complete=True),
                    output='검수 근거를 기록했습니다.\n```sh\nrg internal\n```\n'
                    '실행 명령: git status --short\nStack trace: java.lang.RuntimeException: native detail')
    raw = json.dumps(observed).encode()
    evidence_file.write_bytes(raw)
    evidence = dict(path=attempt, sha256=hashlib.sha256(raw).hexdigest(),
                    session_id='fixture-native-session', role='reviewer')
    job = dict(kind='native', status='succeeded', output=json.dumps(message('위조된 명령 출력')))
    task = dict(native_task_id='safe-task', adapter_id='portfolio-cli-v1', status='NEEDS_REVIEW',
                verification=dict(status='NEEDS_REVIEW', evidence=[evidence]))
    response = response_view(job, identity, task, tmp_path)
    assert response['messages'] == [dict(text='검수 근거를 기록했습니다.', agent='reviewer', phase='독립 검수')]
    assert response['test_status'] == 'NOT_TESTED'
    assert response_view(job, identity, {**task, 'status': 'CONFLICT'}, tmp_path)['messages'] == []
    assert response_view(job, identity, {**task, 'native_task_id': 'other'}, tmp_path)['messages'] == []
    evidence_file.write_bytes(raw + b' ')
    assert response_view(job, identity, task, tmp_path)['messages'] == []
    different_session = {**evidence, 'session_id': 'other', 'sha256': hashlib.sha256(raw).hexdigest()}
    evidence_file.write_bytes(raw)
    task['verification']['evidence'] = [different_session]
    assert response_view(job, identity, task, tmp_path)['messages'] == []
    outside = tmp_path / 'outside.json'
    evidence_file.rename(outside)
    evidence_file.symlink_to(outside)
    task['verification']['evidence'] = [evidence]
    assert response_view(job, identity, task, tmp_path)['messages'] == []


def test_summary_events_are_payload_free_and_raw_events_are_unchanged():
    event = dict(id=12, job_id='fixture', app_id='app', type='phase.start',
                 data=dict(session_id='hidden', argv=['rg', 'private']))
    assert summary_event(event) == {**event, 'data': {}}
    assert event['data']['session_id'] == 'hidden'
    for kind in ('output', 'command.start', 'git.result'):
        assert summary_event({**event, 'type': kind}) is None
    assert summary_event({**event, 'job_id': None}) is None


def test_authenticated_job_routes_keep_raw_evidence_and_hide_projection_identities(tmp_path):
    application = create_app(tmp_path / 'control', testing=True)
    store = application.state.store
    target = tmp_path / 'source'
    target.mkdir()
    app = register(store, dict(name='Job reply fixture', path=str(target), kind='cli'))
    event = message('업무를 확인했습니다.', item_id='item_private')
    job = dict(id='job', app_id=app['id'], kind='ai', status='running', created_at='2026-01-01T00:00:00Z',
               output=json.dumps(event), response_messages=[])
    observe_response(job, event, identity)
    store.put('jobs', job)
    prefix = f'/api/apps/{app["id"]}'

    async def verify():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application),
                                     base_url='http://testserver', headers={'origin': 'http://testserver'}) as client:
            assert (await client.get(prefix + '/jobs/job')).status_code == 401
            assert (await client.post('/api/auth/login', json={'token': application.state.auth.token})).status_code == 200
            for response in (await client.get(prefix + '/jobs/job'), await client.get(prefix + '/jobs')):
                assert response.status_code == 200
                value = response.json()
                value = value[0] if isinstance(value, list) else value
                assert value['output'] == job['output']
                assert value['user_response']['messages'][0]['text'] == '업무를 확인했습니다.'
                assert 'item_private' not in json.dumps(value['user_response'])
                assert 'response_messages' not in value
            assert (await client.get(prefix + '/events', params={'view': 'unsupported'})).status_code == 422

    try:
        asyncio.run(verify())
    finally:
        store.db.close()


def test_legacy_history_routes_are_scoped_read_only_and_respect_late_log_rows(tmp_path, monkeypatch):
    application = create_app(tmp_path / 'control', testing=True)
    store = application.state.store
    for directory in ('source', 'other'):
        (tmp_path / directory).mkdir()
    app, other = [register(store, dict(name=p, path=str(tmp_path / p), kind='cli')) for p in ('source', 'other')]
    prefix = f'/api/apps/{app["id"]}'
    foreign_prefix = f'/api/apps/{other["id"]}'
    job = dict(id='history-job', app_id=app['id'], kind='ai', status='interrupted',
               created_at='2026-01-01T00:00:00Z', output='LATE PRIVATE RAW JOURNAL TAIL',
               usage={'input_tokens': 24, 'output_tokens': 9}, usage_complete=False,
               phases=[dict(name='ai', ai=True, agent='developer', status='interrupted', argv=['hidden'])])
    store.put('jobs', job)
    with store.lock, store.db:
        store.db.executemany('INSERT INTO events(app_id,job_id,type,data,created_at) VALUES(?,?,?,?,?)',
                             [(app['id'], 'unrelated', 'output', '{}', job['created_at'])] * 5300)
    store.event(app['id'], 'phase.start', {'name': 'ai', 'ai': True, 'agent': 'developer'}, job['id'])
    for index in range(510):
        store.event(app['id'], 'output', {'text': f'일반 로그 {index}\n'}, job['id'])
    reply = json.dumps(message('중단 전에 확인한 기록입니다.', 'item.updated'), ensure_ascii=False)
    store.event(app['id'], 'output', {'text': reply + '\n'}, job['id'])
    store.event(other['id'], 'output', {'text': '다른 프로젝트'}, job['id'])

    def snapshot():
        return (store.query('SELECT * FROM jobs ORDER BY id'), store.query('SELECT * FROM events ORDER BY id'))

    before = snapshot()
    original_replay = store.response_journal
    journal_calls = []

    def record_replay(app_id, job_id):
        journal_calls.append((app_id, job_id))
        return original_replay(app_id, job_id)

    monkeypatch.setattr(store, 'response_journal', record_replay)

    async def verify():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application),
                                     base_url='http://testserver', headers={'origin': 'http://testserver'}) as client:
            assert (await client.post('/api/auth/login', json={'token': application.state.auth.token})).status_code == 200
            history = (await client.get(prefix + '/jobs?view=history')).json()
            assert not journal_calls
            assert len(history) == 1 and history[0]['id'] == job['id']
            assert history[0]['usage_complete'] is False and history[0]['usage'] == job['usage']
            assert 'output' not in history[0] and 'argv' not in history[0]['phases'][0]
            detail = (await client.get(prefix + '/jobs/' + job['id'])).json()
            assert journal_calls == [(app['id'], job['id'])]
            assert detail['output'] == job['output'] and detail['usage'] == job['usage']
            assert detail['status'] == 'interrupted'
            assert detail['user_response']['messages'][0]['text'] == '중단 전에 확인한 기록입니다.'

            scoped = '/logs?job_id=' + job['id']
            recent = (await client.get(prefix + scoped + '&q=' + job['id'])).json()
            assert len(recent) == 500 and recent[-1]['data']['text'] == reply + '\n'
            filtered = (await client.get(prefix + '/logs', params={'job_id': job['id'], 'q': '일반 로그 509'})).json()
            assert [row['data']['text'] for row in filtered] == ['일반 로그 509\n']
            download = '/logs/download?job_id=' + job['id']
            response = await client.get(prefix + download)
            events = [json.loads(line) for line in response.text.splitlines()]
            assert response.status_code == 200 and len(events) == 512
            assert all(row['app_id'] == app['id'] and row['job_id'] == job['id'] for row in events)
            assert [row['id'] for row in events] == sorted(row['id'] for row in events)
            assert (await client.get(foreign_prefix + scoped)).status_code == 404
            assert (await client.get(foreign_prefix + download)).status_code == 404

    try:
        asyncio.run(verify())
        assert snapshot() == before
    finally:
        store.db.close()


def test_runner_frames_real_process_bytes_and_keeps_usage_and_raw_log(tmp_path):
    output_line = json.dumps(message('검증 결과를 확인했습니다.'), ensure_ascii=False).encode() + b'\n'
    tool_line = json.dumps(dict(type='item.completed', item=dict(
        type='command_execution', command='rg absent', aggregated_output='excluded raw output', exit_code=1,
    ))).encode() + b'\n'
    usage_line = b'{"type":"turn.completed","usage":{"input_tokens":8,"output_tokens":2}}\n'
    invalid = b'{"type":["bad type"]}\n'
    incomplete = b'{"type":"item.completed","item":'
    split = output_line.index('검'.encode()) + 1
    start = b'{"type":"turn.started"}\n'
    chunks = [start, output_line[:split], output_line[split:], output_line, tool_line, invalid, usage_line, incomplete]
    script = (
        'import sys,time\n'
        f'for chunk in {chunks!r}:\n'
        '    sys.stdout.buffer.write(chunk)\n'
        '    sys.stdout.buffer.flush()\n'
        '    time.sleep(.012)\n'
    )
    root = tmp_path / 'source'
    root.mkdir()
    subprocess.run(['git', 'init', '-q', '--template=', str(root)], check=True)
    app = dict(id='app', path=str(root), settings=dict(isolation='direct', timeout_seconds=5))
    job = dict(id='job', app_id='app', kind='ai', status='running', output='',
               phases=[dict(name='ai', ai=True, status='running', usage_reports=[])])
    store = Store(tmp_path / 'control')
    try:
        store.put('apps', app)
        runner = Runner(store, Auth(store))
        code = asyncio.run(runner.execute(app, job, [sys.executable, '-c', script], ai=True))
        saved = store.get('jobs', 'job')
        assert code == 0
        assert len(saved['response_messages']) == 1
        assert response_view(saved, identity)['messages'][0]['text'] == '검증 결과를 확인했습니다.'
        assert saved['usage'] == dict(input_tokens=8, output_tokens=2)
        assert 'excluded raw output' in saved['output']
        assert saved['output'].endswith(incomplete.decode())
        assert invalid.decode() in saved['output']
        events = store.events('app')
        visible = [event for row in events if (event := summary_event(row))]
        assert [event['type'] for event in visible] == ['job.response']
        assert visible[0]['data'] == {}
        assert any(row['type'] == 'output' and row['data']['text'] == tool_line.decode() for row in events)
    finally:
        store.db.close()
