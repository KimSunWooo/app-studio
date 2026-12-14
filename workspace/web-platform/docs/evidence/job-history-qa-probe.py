"""Read-only historical rendering assertions using isolated, synthetic saved data."""
import asyncio
import hashlib
import json
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

import httpx
from backend.main import create_app
from backend.projects import register
from backend.runner import Runner

MIXED = 'historic-mixed'
OLD_NATIVE = 'native-first'
CURRENT_NATIVE = 'native-second'
STAMP = '2026-01-01T00:00:00+00:00'
LATER = '2026-01-02T00:00:00+00:00'
TEST_MARKER = '테스트 stdout에서 잘못 추출한 문장입니다.'
TOOL_MARKER = '명령 출력을 응답으로 잘못 추출한 문장입니다.'
RAWMARKER = 'qa-tail-marker'
FINAL = '검토 결과를 기록했습니다.'
PROSE = '실행 전에 범위를 확인했습니다.'


def codex(kind, **data):
    return json.dumps(dict(type=kind, **data), ensure_ascii=False) + '\n'


def model(text, id='item_1', kind='item.completed'):
    return codex(kind, item={'id':id, 'type':'agent_message', 'text':text})


def phase(name, ai, agent, status, exit_code):
    return dict(name=name, ai=ai, agent=agent, status=status, exit_code=exit_code)


def digest_rows(store):
    digest = hashlib.sha256()
    for table in ('jobs', 'hierarchy_tasks', 'events'):
        for row in store.query(f'SELECT * FROM {table} ORDER BY id'):
            digest.update(json.dumps(row, sort_keys=True).encode())
    return digest.hexdigest()


def seed(app, root):
    store = app.state.store
    source = root / 'source'
    foreign = root / 'other'
    bulk = root / 'bulk'
    for directory in (source, foreign, bulk):
        directory.mkdir()
    owner = register(store, dict(name='Independent historical jobs', path=str(source), kind='cli'))
    other = register(store, dict(name='Separate project', path=str(foreign), kind='cli'))
    many = register(store, dict(name='Large historical job list', path=str(bulk), kind='cli'))

    def job(id, **data):
        result = dict(id=id, app_id=owner['id'], kind='ai', status='succeeded', created_at=STAMP,
                      started_at=STAMP, finished_at=LATER, output='', usage={}, phases=[])
        result.update(data)
        store.put('jobs', result)
        return result

    def output(text, id=MIXED):
        return store.event(owner['id'], 'output', {'text':text}, id)

    design = phase('design', True, 'product_planner', 'succeeded', 0)
    test = phase('test', False, None, 'succeeded', 0)
    review = phase('review', True, 'qa_reviewer', 'failed', 7)
    mixed = job(MIXED, kind='orchestrate', status='failed', exit_code=7,
                phases=[design, test, review], error='raw error stack', output=RAWMARKER,
                verification_status='FAIL', usage={'input_tokens':121, 'output_tokens':17}, usage_complete=False)
    exact = job('identical-live-output', kind='ai', status='succeeded', agent='backend_developer',
                response_messages=[dict(text=FINAL, key='dedup-key', completed=True, agent='backend_developer', phase='ai')])
    plain = job('single-json-fallback', status='succeeded', agent='backend_developer', output=model(FINAL).strip())
    job('unframed-ambiguous', kind='orchestrate', status='failed', output=model(TEST_MARKER))
    job('machine-response', kind='analysis', output=model(FINAL))
    for status in ('cancelled','interrupted','approval_wait'):
        job(f'previous-{status}', status=status, output=model('저장된 진행 상황입니다.', kind='item.updated'))

    # More than the previous project's first 5000 log rows must precede this job.
    with store.lock, store.db:
        store.db.executemany('INSERT INTO events(app_id,job_id,type,data,created_at) VALUES(?,?,?,?,?)',
                             [(owner['id'],'another-previous-job','output','{"text":"other-job"}',STAMP)]*5100)
    store.event(owner['id'], 'phase.start', design, MIXED)
    output(codex('thread.started', thread_id='private-thread'))
    output(codex('turn.started'))
    fragmented = model(PROSE, kind='item.updated')
    split = fragmented.index('범위')
    output(fragmented[:split])
    output(fragmented[split:])
    output(codex('item.completed', item={'type':'command_execution','command':'git status','aggregated_output':TOOL_MARKER,'exit_code':1}))
    output(codex('turn.completed', usage={'input_tokens':71,'output_tokens':2}))
    store.event(owner['id'], 'phase.finish', design, MIXED)
    store.event(owner['id'], 'phase.start', test, MIXED)
    output(model(TEST_MARKER))
    store.event(owner['id'], 'phase.finish', test, MIXED)
    store.event(owner['id'], 'phase.start', review, MIXED)
    output(codex('thread.started', thread_id='private-other'))
    output(codex('turn.started'))
    output(model(FINAL+'\n```sh\ngit status\n```'))
    output(model(FINAL+'\n```sh\ngit status\n```'))
    store.event(owner['id'], 'phase.finish', review, MIXED)
    store.event(other['id'], 'output', {'text': 'unrelated project row'}, MIXED)
    foreign_job = job('foreign-id', app_id=other['id'])

    evidence = []
    attempts = []
    first_time = '2026-01-01T12:00:00+00:00'
    recent_time = '2026-01-02T12:00:00+00:00'
    task_id = 'native-task'
    for index, (at, word) in enumerate(((first_time,'첫 번째 위임의 근거입니다.'), (recent_time,'두 번째 위임의 근거입니다.')),1):
        path = f'tmp/orchestration-runs/{task_id}/{str(index)*32}/primary.json'
        body = dict(at=at, exit_code=0, failure=None, observed={'session':f'native-session-{index}'},
                    telemetry={'stream_complete':True}, output=word)
        raw = json.dumps(body, ensure_ascii=False).encode()
        (source/path).parent.mkdir(parents=True, exist_ok=True)
        (source/path).write_bytes(raw)
        digest = hashlib.sha256(raw).hexdigest()
        evidence.append(dict(path=path, sha256=digest, session_id=f'native-session-{index}', role='reviewer'))
        attempts.append({**{k:v for k,v in body.items() if k != 'output'},'evidence':path,'evidence_sha256':digest})
    store.put('hierarchy_tasks', dict(id=task_id, app_id=owner['id'], native_task_id=task_id, adapter_id='portfolio-cli-v1',
              job_id=CURRENT_NATIVE, previous_job_id=OLD_NATIVE, status='NEEDS_REVIEW', verification={'status':'NEEDS_REVIEW','evidence':evidence},
              usage=[{'evidence':e['path'],'evidence_hash':e['sha256'],'agent':'reviewer','evidence_status':'HASH_VERIFIED'} for e in evidence]))
    for id, start, finish in ((OLD_NATIVE, STAMP,LATER),(CURRENT_NATIVE,LATER,'2026-01-03T00:00:00+00:00'),('unrelated-native',STAMP,LATER)):
        attempt_index = {OLD_NATIVE:0, CURRENT_NATIVE:1}.get(id)
        native_raw = json.dumps({'id':task_id,'attempts':[attempts[attempt_index]]},indent=2) if attempt_index is not None else ''
        job(id, kind='native', execution_owner='project_native', output=native_raw, started_at=start, finished_at=finish, hierarchy_task_id=task_id,
            phases=[dict(name='native_run',started_at=start,finished_at=finish,status='succeeded',exit_code=0)])

    large_record = dict(mixed, app_id=many['id'], output='x'*64_000, diff='-y'*2000)
    with store.lock, store.db:
        store.db.executemany('INSERT INTO jobs(id,app_id,data) VALUES(?,?,?)',
            ((f'bulk-{i}', many['id'], json.dumps(dict(large_record, id=f'bulk-{i}'))) for i in range(1000)))
    return owner['id'], other['id'], many['id'], mixed, plain['id'], exact['id'], foreign_job['id']


async def exercise(app, keys, initial):
    owner, other, many, mixed, plain, exact, foreign_id = keys
    prefix = f'/api/apps/{owner}'
    output = {}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://testserver',
                                 headers={'origin':'http://testserver'}) as client:
        async def get(path, **query):
            response = await client.get(prefix + path, params=query)
            response.raise_for_status()
            return response.json()

        denied = await client.get(prefix+'/logs/download', params={'job_id':MIXED})
        assert denied.status_code == 401, denied.status_code
        login = await client.post('/api/auth/login', json={'token':app.state.auth.token})
        login.raise_for_status()
        result = await get('/jobs/'+MIXED)
        assert result['status']=='failed' and result['exit_code']==7 and result['usage']==mixed['usage'] and not result['usage_complete'], result
        assert result['verification_status']=='FAIL' and result['user_response']['test_status']=='PASS' and result['user_response']['review_status']=='FAIL', result
        assert result['output']==RAWMARKER and result['error']=='raw error stack', result
        messages = result['user_response']['messages']
        assert [m['text'] for m in messages]==[PROSE,FINAL], messages
        assert [m['agent'] for m in messages]==['product_planner','qa_reviewer'], messages
        assert [m['phase'] for m in messages]==['설계','독립 검수'], messages
        output['mixed_phase_and_failure_preserved'] = True

        before = await get('/jobs/'+plain)
        live = await get('/jobs/'+exact)
        assert before['user_response']==live['user_response'], (before['user_response'],live['user_response'])
        for id in ('unframed-ambiguous','machine-response'):
            assert (await get('/jobs/'+id))['user_response']['messages']==[]
        for status in ('cancelled','interrupted','approval_wait'):
            prior = await get('/jobs/previous-'+status)
            assert prior['status']==status and prior['user_response']['status']==status, prior
            assert [m['text'] for m in prior['user_response']['messages']]==['저장된 진행 상황입니다.'], prior
            if status == 'approval_wait':
                assert prior['user_response']['needs_approval'] is True, prior
        output['mixed_raw_and_no_invented_results'] = True

        rows = await get('/logs',job_id=MIXED,q=MIXED)
        assert len(rows)>8 and all(row['job_id']==MIXED and row['app_id']==owner for row in rows), rows
        assert any(TEST_MARKER in row['data'].get('text','') for row in rows), rows
        downloaded = await client.get(prefix+'/logs/download', params={'job_id':MIXED})
        downloaded.raise_for_status()
        decoded = [json.loads(line) for line in downloaded.text.splitlines()]
        assert decoded==rows, decoded
        assert (await client.get(prefix+'/logs',params={'job_id':foreign_id})).status_code==404
        assert (await client.get('/api/apps/'+other+'/logs/download',params={'job_id':MIXED})).status_code==404
        output['original_logs_and_project_boundary'] = True

        first = await get('/jobs/'+OLD_NATIVE)
        current = await get('/jobs/'+CURRENT_NATIVE)
        wrong = await get('/jobs/unrelated-native')
        native_texts = [[m['text'] for m in x['user_response']['messages']] for x in (first,current,wrong)]
        assert native_texts==[['첫 번째 위임의 근거입니다.'],['두 번째 위임의 근거입니다.'],[]], native_texts
        output['native_attempt_attributed_to_saved_job'] = True

        if initial:
            durations = []
            for _ in range(3):
                started = time.monotonic()
                page = await client.get('/api/apps/'+many+'/jobs', params={'view':'history'})
                duration = time.monotonic() - started
                page.raise_for_status()
                metadata = page.json()
                assert len(metadata)==1000 and len(page.content)<1_500_000
                assert all('output' not in row and 'diff' not in row and 'error' not in row and 'user_response' not in row for row in metadata)
                assert metadata[0]['usage']==mixed['usage'] and metadata[0]['usage_complete'] is False and metadata[0]['phases'][0]['name']=='design'
                durations.append(round(duration*1000,2))
            output['history_rows'] = len(metadata)
            output['history_body_bytes'] = len(page.content)
            output['history_three_ms'] = durations
    return output


def main():
    with tempfile.TemporaryDirectory(prefix='studio-job-history-qa-') as temporary:
        root=Path(temporary)
        app=create_app(root/'control', testing=True)
        try:
            keys=seed(app, root)
            before=digest_rows(app.state.store)
            with patch.object(Runner, 'submit', side_effect=AssertionError('history scheduled a job')) as submit, \
                 patch.object(Runner, 'spawn', side_effect=AssertionError('history spawned a command')) as spawn:
                first=asyncio.run(exercise(app,keys,True))
                assert digest_rows(app.state.store)==before
                app.state.store.db.close()
                app=create_app(root/'control', testing=True)
                second=asyncio.run(exercise(app,keys,False))
                assert digest_rows(app.state.store)==before
                assert all(first[key]==value for key,value in second.items())
                assert submit.call_count==spawn.call_count==0
            print(json.dumps(dict(result='PASS', tests=first, persisted_rows_unchanged=True,
                                  reopened_database=True, invocations=0),ensure_ascii=False))
        finally:
            app.state.store.db.close()


if __name__=='__main__':
    main()
