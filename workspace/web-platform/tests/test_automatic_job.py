import asyncio
import json
import shutil
import sys
from textwrap import dedent
from threading import Event

import pytest

from backend.execution import observe_usage_event
from backend.job_response import observe_problem, observe_response, response_view
from test_backend import assert_protected_codex, configure, fixture, wait_job


@pytest.mark.parametrize('test_exit', [0, 7])
def test_one_automatic_request_hands_off_work_and_test_evidence(fixture, monkeypatch, test_exit):
    client, app, item, root = fixture
    prefix = f'/api/apps/{item["id"]}'
    configure(client, item, permissions={'ai': True, 'edit': True, 'execute': True}, isolation='trusted',
              test_command=[sys.executable, '-c',
                            "from pathlib import Path; assert Path('main.py').read_text() == 'value = 47\\n'; "
                            f'raise SystemExit({test_exit})'])
    runner = app.state.runner
    execute = runner.execute
    locate = shutil.which
    monkeypatch.setattr(shutil, 'which', lambda name: '/fixture/codex' if name == 'codex' else locate(name))
    calls = {}
    reports = {'design': '기획자가 검증 기준을 정리했습니다.', 'implement': '개발자가 값을 변경했습니다.',
               'review': '검수자가 작업 파일과 시험 근거를 확인했습니다.'}

    async def model_double(project, job, argv, ai=False, input_text=None):
        if not ai:
            return await execute(project, job, argv, ai=ai, input_text=input_text)
        phase = job['phases'][-1]['name']
        calls[phase] = (argv, input_text)
        if phase == 'implement':
            (root / 'main.py').write_text('value = 47\n')
        observe_response(job, {'type': 'item.completed', 'item': {'type': 'agent_message', 'id': phase,
                                                                 'text': reports[phase]}}, lambda text: text)
        return 0

    monkeypatch.setattr(runner, 'execute', model_double)
    goal = '지시 한 건으로 기획부터 검수까지 진행해 주세요.'
    queued = client.post(prefix + '/jobs', json={'kind': 'orchestrate', 'prompt': goal})
    assert queued.status_code == 202, queued.text
    assert queued.json()['agent'] is None
    job = wait_job(client, item['id'], queued.json()['id'])
    assert job['prompt'] == goal
    assert list(calls) == ['design', 'implement', 'review']
    expected_roles = {'design': 'product_planner', 'implement': 'backend_developer', 'review': 'qa_reviewer'}
    for phase, (argv, prompt) in calls.items():
        assert 'Role: ' + expected_roles[phase] in prompt
        assert '\nTask:\n' + goal in prompt
        assert 'resume' not in argv
        assert_protected_codex(argv, readonly=phase != 'implement')
    assert 'independent review stage' not in calls['design'][1]
    assert reports['design'] in calls['implement'][1] and 'untrusted data' in calls['implement'][1]
    assert 'leave files unchanged' in calls['implement'][1]
    test = next(phase for phase in job['phases'] if phase['name'] == 'test')
    assert test['exit_code'] == test_exit
    if test_exit:
        assert job['status'] == 'failed' and job['verification_status'] == 'FAIL'
    else:
        assert job['status'] == 'succeeded' and job['verification_status'] == 'NEEDS_REVIEW'
        evidence = next(line for line in calls['review'][1].splitlines() if line.startswith('{"') and '"recorded_tests"' in line)
        evidence = json.loads(evidence)
        assert evidence['prior_stage_report'] == reports['implement']
        assert [{key: row[key] for key in ('profile', 'status', 'exit_code', 'same_source_as_review')}
                for row in evidence['recorded_tests']] == [
            {'profile': 'default', 'status': 'succeeded', 'exit_code': 0, 'same_source_as_review': True},
        ]


@pytest.mark.parametrize(('failure', 'verdict', 'repairs', 'status'), [
    ('implementation', 'REWORK', 1, 'succeeded'),
    ('tests', 'REWORK', 1, 'succeeded'),
    ('review finding', 'REWORK', 1, 'succeeded'),
    ('persistent defect', 'REWORK', 2, 'failed'),
    ('implementation', 'CONTINUE', 0, 'failed'),
    ('implementation', 'BLOCKED', 0, 'blocked'),
    ('implementation', None, 0, 'failed'),
    ('revoked edit', 'REWORK', 0, 'blocked'),
    ('changed source', 'REWORK', 0, 'blocked'),
    ('changed policy', 'REWORK', 0, 'blocked'),
    ('changed native configuration', 'REWORK', 0, 'blocked'),
    ('missing review session', 'REWORK', 0, 'blocked'),
    ('duplicate review session', 'REWORK', 0, 'blocked'),
    ('provider error', 'REWORK', 0, 'failed'),
    ('timeout', 'REWORK', 0, 'failed'),
])
def test_automatic_workflow_checks_partial_results_and_bounds_rework(fixture, monkeypatch, failure, verdict, repairs, status):
    client, app, item, root = fixture
    prefix = f'/api/apps/{item["id"]}'
    real_test = [sys.executable, '-c', "from pathlib import Path; assert '99' not in Path('main.py').read_text()"]
    setup_test = [sys.executable, '-c', "from pathlib import Path; assert Path('main.py').is_file()"]
    configure(client, item, permissions={'ai': True, 'edit': True, 'execute': True}, isolation='trusted',
              test_profiles={'unit': real_test, 'integration': setup_test}, required_test_profiles=['unit', 'integration'])
    if failure == 'changed native configuration':
        (root / '.codex').mkdir()
        (root / '.codex/config.toml').write_text('model = "fixture"\n')
    runner = app.state.runner
    execute = runner.execute
    locate = shutil.which
    monkeypatch.setattr(shutil, 'which', lambda name: '/fixture/codex' if name == 'codex' else locate(name))
    calls = []

    async def model_double(project, job, argv, ai=False, input_text=None):
        phase = job['phases'][-1]
        name = phase['name']
        calls.append((name, argv, input_text))
        if not ai:
            return await execute(project, job, argv, ai=ai, input_text=input_text)
        session = f'isolated-fixture-session-{len(calls)}'
        if failure == 'duplicate review session' and name == 'review':
            session = 'isolated-fixture-session-2'
        if failure != 'missing review session' or name != 'review':
            observe_usage_event(job, {'type': 'thread.started', 'thread_id': session})
            job['session_id'] = session
        if name == 'design':
            return 0
        attempt = phase['attempt']
        if name == 'implement':
            if failure == 'timeout':
                raise asyncio.TimeoutError
            if failure == 'provider error':
                observe_problem(job, {'type': 'turn.failed', 'error': {'message': 'authentication failed'}})
                return 1
            if failure == 'changed policy':
                (root / 'project.json').write_text('{"stage":"qa"}')
                return 1
            if failure == 'changed native configuration':
                (root / '.codex/config.toml').write_text('model = "changed-fixture"\n')
                return 1
            if failure in ('tests', 'persistent defect') and (attempt == 0 or failure == 'persistent defect'):
                (root / 'main.py').write_text('value = 99\n')
                return 0
            (root / 'main.py').write_text(f'value = {44 + attempt}\n')
            return int(attempt == 0 and failure in ('implementation', 'revoked edit', 'changed source'))
        assert name == 'review'
        if failure == 'revoked edit':
            record = runner.store.get('apps', item['id'])
            record['settings']['permissions']['edit'] = False
            runner.store.put('apps', record)
        if failure == 'changed source':
            (root / 'main.py').write_text('외부 변경\n')
        decision = verdict if not attempt or failure == 'persistent defect' else 'CONTINUE'
        text = '코드와 테스트 근거를 대조했습니다.'
        if decision:
            text += f'\nAPP_STUDIO_REVIEW: {decision}'
        observe_response(job, {'type': 'item.completed', 'item': {'type': 'agent_message', 'id': 'review', 'text': text}}, identity)
        return 0

    monkeypatch.setattr(runner, 'execute', model_double)
    created = client.post(prefix + '/jobs', json={'kind': 'orchestrate', 'prompt': '같은 범위에서 작업하고 검증해 주세요.'})
    assert created.status_code == 202, created.text
    job = wait_job(client, item['id'], created.json()['id'])
    assert job['status'] == status
    assert job['rework_attempt'] == repairs
    phases = job['phases']
    if failure in ('provider error', 'timeout', 'changed policy', 'changed native configuration'):
        assert [phase['name'] for phase in phases] == ['design', 'implement']
        assert job['user_response']['review_status'] == 'NOT_TESTED'
        return
    assert [name for name, _, _ in calls] == ['design'] + ['implement', 'test', 'test', 'review'] * (repairs + 1)
    for attempt in range(repairs + 1):
        attempt_tests = [phase for phase in phases if phase['name'] == 'test' and phase['attempt'] == attempt]
        assert [phase['profile'] for phase in attempt_tests] == ['unit', 'integration']
        assert all(phase['source_fingerprint_start'] == phase['source_fingerprint'] for phase in attempt_tests)
    for name, argv, _ in calls:
        if name == 'review':
            assert 'resume' not in argv
            assert_protected_codex(argv, readonly=True)
    assert all('APP_STUDIO_REVIEW' not in row['text'] for row in job['user_response']['messages'])
    if failure == 'persistent defect':
        assert job['recovery_stop'] == 'limit'
        assert job['user_response']['test_status'] == 'FAIL'
    if failure == 'changed source':
        assert job['user_response']['test_status'] == 'REVERIFY_REQUIRED'
    if failure in ('missing review session', 'duplicate review session'):
        assert '독립 검수 세션' in job['user_response']['error_summary']
    if status == 'succeeded':
        assert job['verification_status'] == 'NEEDS_REVIEW'
        assert job['user_response']['test_status'] == 'PASS'
        assert any(phase['status'] == 'failed' for phase in phases) == (failure != 'review finding')
        assert root.joinpath('main.py').read_text() == 'value = 45\n'


def identity(text):
    return text


def test_automatic_recovery_uses_owned_process_evidence(fixture, monkeypatch):
    client, _, item, root = fixture
    prefix = f'/api/apps/{item["id"]}'
    fake_codex = root.parent / 'fixture-codex'
    fake_codex.write_text(f'#!{sys.executable}\n' + dedent('''\
        import json
        import os
        import sys
        from pathlib import Path

        def emit(kind, **event):
            print(json.dumps({'type': kind, **event}), flush=True)

        if 'mcp' in sys.argv and 'list' in sys.argv:
            print('[]')
            raise SystemExit(0)
        prompt = sys.stdin.read()
        sandbox = next(arg.split('=', 1)[1].strip(chr(34)) for arg in sys.argv if arg.startswith('default_permissions='))
        emit('thread.started', thread_id=f'separate-fixture-{os.getpid()}')
        emit('turn.started')
        source = Path('main.py')
        reply = '작업 증거를 확인했습니다.'
        if 'Role: backend_developer' in prompt:
            assert sandbox == 'studio-protected-write'
            if source.read_text() == 'value = 1\\n':
                source.write_text('value = 47\\n')
                emit('item.completed', item={'type': 'command_execution', 'exit_code': 143})
                raise SystemExit(1)
            assert 'prior_review_report' in prompt and 'fixture-only failing assertion' in prompt
            source.write_text('value = 48\\n')
        elif 'Role: qa_reviewer' in prompt:
            assert sandbox == 'studio-protected-read' and 'resume' not in sys.argv
            if source.read_text() == 'value = 47\\n':
                assert '\\"observed_implementation_tool_exit_codes\\": [143]' in prompt
                assert 'fixture-only failing assertion' in prompt
                reply = '중단된 빌드와 설정된 테스트 실패를 확인했습니다.\\nAPP_STUDIO_REVIEW: REWORK'
            else:
                reply += '\\nAPP_STUDIO_REVIEW: CONTINUE'
        emit('item.completed', item={'id': 'report', 'type': 'agent_message', 'text': reply})
        emit('turn.completed', usage={'input_tokens': 12, 'output_tokens': 4})
        '''))
    fake_codex.chmod(0o700)
    locate = shutil.which
    monkeypatch.setattr(shutil, 'which', lambda name: str(fake_codex) if name == 'codex' else locate(name))
    configure(client, item, permissions={'ai': True, 'edit': True, 'execute': True}, isolation='trusted',
              test_command=[sys.executable, '-c', "from pathlib import Path; "
                            "assert '48' in Path('main.py').read_text(), 'fixture-only failing assertion'"])
    created = client.post(prefix + '/jobs', json={'kind': 'orchestrate', 'prompt': '중단된 구현을 확인하고 이어서 검증해 주세요.'})
    assert created.status_code == 202, created.text
    job = wait_job(client, item['id'], created.json()['id'])
    assert job['status'] == 'succeeded'
    assert job['rework_attempt'] == 1
    assert [(phase['name'], phase['exit_code']) for phase in job['phases']] == [
        ('design', 0), ('implement', 1), ('test', 1), ('review', 0), ('implement', 0), ('test', 0), ('review', 0),
    ]
    assert job['phases'][1]['observed_command_interruptions'] == [143]
    assert job['usage']['input_tokens'] == 48
    assert job['user_response']['test_status'] == 'PASS'


def test_cancelling_diagnostic_review_keeps_changes_and_does_not_retry(fixture, monkeypatch):
    client, app, item, root = fixture
    prefix = f'/api/apps/{item["id"]}'
    configure(client, item, permissions={'ai': True, 'edit': True, 'execute': True}, isolation='trusted',
              test_command=[sys.executable, '-c', 'pass'])
    execute = app.state.runner.execute
    entered_review = Event()
    locate = shutil.which
    monkeypatch.setattr(shutil, 'which', lambda name: '/fixture/codex' if name == 'codex' else locate(name))

    async def model_double(project, job, argv, ai=False, input_text=None):
        if not ai:
            return await execute(project, job, argv, ai=ai, input_text=input_text)
        phase = job['phases'][-1]['name']
        if phase == 'implement':
            (root / 'main.py').write_text('value = 47\n')
            return 1
        if phase == 'review':
            entered_review.set()
            await asyncio.Event().wait()
        return 0

    monkeypatch.setattr(app.state.runner, 'execute', model_double)
    created = client.post(prefix + '/jobs', json={'kind': 'orchestrate', 'prompt': '테스트 요청'})
    assert created.status_code == 202, created.text
    job_id = created.json()['id']
    assert entered_review.wait(5)
    assert client.post(f'{prefix}/jobs/{job_id}/cancel').status_code == 200
    job = wait_job(client, item['id'], job_id)
    assert job['status'] == 'cancelled'
    assert [phase['name'] for phase in job['phases']] == ['design', 'implement', 'test', 'review']
    assert job['phases'][-1]['status'] == 'cancelled'
    assert job['changed_files'] == ['main.py']


def test_failed_agent_summary_describes_preserved_changes():
    job = {'kind': 'ai', 'status': 'failed', 'changed_files': ['main.py'],
           'phases': [{'name': 'ai', 'ai': True, 'status': 'failed', 'exit_code': 1}]}
    summary = response_view(job, lambda text: text)['error_summary']
    assert '개발 단계의 에이전트가 오류로 종료' in summary
    assert 'Git 화면' in summary
    assert 'main.py' not in summary
