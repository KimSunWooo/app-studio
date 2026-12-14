"""Coordinator boundaries. AI execution doubled; configured tests are actual processes.
These tests do not attest a live model integration; PM records that separately.
"""
import asyncio
import json
import time
import sys

import pytest
from fastapi import HTTPException
from test_backend import fixture, configure
from backend.autonomy import KEYS, validate_tasks, structured


def wait(client, prefix, predicate, timeout=10):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        state=client.get(prefix+'/autonomy').json()
        if predicate(state):
            return state
        time.sleep(.04)
    pytest.fail('Autonomy state deadline: '+json.dumps(state))


def prepare(fixture):
    client,app,item,root=fixture
    prefix=f'/api/apps/{item["id"]}'
    # Wait for registered-project deterministic intake, then disable automatic scans.
    wait(client,prefix,lambda s:s['analysis']['status'] in {'awaiting_permission','current','blocked'})
    response=client.patch(prefix+'/autonomy',json={'settings':{'watch':False}})
    assert response.status_code==200,response.text
    return client,app,item,root,prefix


def task(**updates):
    return dict(dict(id='implement',goal='Set main value to two',agent='backend_developer',dependencies=[],expected_paths=['main.py'],acceptance=['value equals two'],human_gate_required=False),**updates)


def plan_and_start(fixture, tasks=None, caps=None):
    client,app,item,root,prefix=prepare(fixture)
    configure(client,item,permissions={'ai':True,'execute':True,'edit':True},isolation='trusted',test_command=[sys.executable,'-c',"from pathlib import Path; assert Path('main.py').read_text() == 'value = 2\\n'; print('actual test pass')"])
    # Permission changes alter effective analysis input, but no model opt-in is given.
    result=client.post(prefix+'/autonomy/analysis',json={'mode':'full','use_models':False})
    assert result.status_code==200,result.text
    roadmap=client.get(prefix+'/autonomy/roadmap').json()
    edited=client.put(prefix+'/autonomy/roadmap',json={'version':roadmap['version'],'tasks':tasks or [task()],'confirmed':True})
    assert edited.status_code==200,edited.text
    payload=dict(confirmed=True,plan_version=edited.json()['version'],limits=caps or {})
    return client,app,item,root,prefix,payload


def double_ai(app, monkeypatch, *, review_pass=True, scope_violation=False, mutate=True):
    original=app.state.runner.execute
    async def execute(project,job,argv,ai=False,input_text=None):
        if not ai:
            return await original(project,job,argv,ai=ai,input_text=input_text)
        job['session_id']='session-'+job['id']
        if job['kind']=='ai' and mutate:
            from pathlib import Path
            (Path(project['path'])/('README.md' if scope_violation else 'main.py')).write_text('value = 2\n')
        result=dict(verdict='PASS' if review_pass else 'FAIL',findings=[],unknowns=[],evidence=['main.py'],acceptance_passed=['value equals two'])
        job['output']=json.dumps(dict(type='item.completed',item=dict(type='agent_message',text=json.dumps(result))))+'\n'
        return 0
    monkeypatch.setattr(app.state.runner,'execute',execute)


def test_deterministic_internal_documents_nochange_and_no_source_writes(fixture):
    client,app,item,root,prefix=prepare(fixture)
    before={p:p.read_bytes() for p in root.iterdir() if p.is_file()}
    state=client.get(prefix+'/autonomy').json()
    assert state['analysis']['status']=='awaiting_permission'
    docs=client.get(prefix+'/autonomy/documents').json()
    assert {d['key'] for d in docs}==set(KEYS)
    assert len({d['version'] for d in docs})==1
    assert all(d['evidence'] and d['review_status']=='deterministic/unreviewed' for d in docs)
    assert all('private' not in d['content'] for d in docs)
    version=docs[0]['version']
    result=client.post(prefix+'/autonomy/analysis',json={'mode':'full'})
    assert result.status_code==200 and result.json()['unchanged'] is True
    assert client.get(prefix+'/jobs').json()==[]
    assert all(p.read_bytes()==value for p,value in before.items())
    (root/'main.py').write_text('value = 3\n')
    result=client.post(prefix+'/autonomy/analysis',json={'mode':'incremental'})
    assert result.json()['unchanged'] is False
    assert client.get(prefix+'/autonomy/documents',params={'version':version}).json()==docs
    assert client.get(prefix+'/autonomy/documents').json()[0]['version']==version+1


@pytest.mark.parametrize('bad',[
    [task(dependencies=['missing'])], [task(dependencies=['implement'])],
    [task(),task()], [task(agent='invented')], [task(expected_paths=['../outside'])],
    [task(expected_paths=['/absolute'])], [task(expected_paths=['.env'])],
    [task(expected_paths=['STATE.md'])], [task(acceptance=[])],
    [task(human_gate_required='false')],
])
def test_plan_schema_rejects_unsafe_or_unverifiable_tasks(fixture,bad):
    client,app,item,root,prefix=prepare(fixture)
    version=client.get(prefix+'/autonomy/roadmap').json()['version']
    result=client.put(prefix+'/autonomy/roadmap',json={'version':version,'tasks':bad,'confirmed':True})
    assert result.status_code==422,result.text
    assert client.get(prefix+'/autonomy/roadmap').json()['version']==version


def test_approval_stale_baseline_and_unenforceable_budget(fixture):
    client,app,item,root,prefix,payload=plan_and_start(fixture,caps={'max_cost':1})
    assert client.post(prefix+'/autonomy/start',json={**payload,'confirmed':False}).status_code==403
    assert client.post(prefix+'/autonomy/start',json={**payload,'plan_version':-1}).status_code==409
    response=client.post(prefix+'/autonomy/start',json=payload)
    assert response.status_code==200,response.text
    assert response.json()['status']=='blocked'
    assert 'Hard cost/token' in response.json()['stop_reason']
    assert client.get(prefix+'/jobs').json()==[]
    (root/'main.py').write_text('outside change\n')
    assert client.post(prefix+'/autonomy/start',json={**payload,'limits':{}}).status_code==409


def test_actual_tests_separate_review_checks_passed_no_human_pass(fixture,monkeypatch):
    client,app,item,root,prefix,payload=plan_and_start(fixture,caps={'max_jobs':3})
    double_ai(app,monkeypatch)
    start=client.post(prefix+'/autonomy/start',json=payload)
    assert start.status_code==200,start.text
    state=wait(client,prefix,lambda s:s['run'] and s['run']['status'] not in {'running','pausing'})
    assert state['run']['status']=='completed',state
    assert state['roadmap']['tasks'][0]['status']=='checks_passed'
    jobs=[app.state.store.get('jobs',j) for j in state['run']['jobs']]
    assert [j['kind'] for j in jobs]==['ai','test','review']
    assert jobs[1]['exit_code']==0 and 'actual test pass' in jobs[1]['output']
    assert jobs[0]['session_id']!=jobs[2]['session_id']
    assert jobs[2]['verification_status']=='NEEDS_REVIEW'
    assert app.state.store.items('approvals',item['id'])==[]
    assert all(not j.get('use_fallback') for j in jobs)


def test_scope_violation_preserves_user_files_and_stops(fixture,monkeypatch):
    client,app,item,root,prefix,payload=plan_and_start(fixture)
    double_ai(app,monkeypatch,scope_violation=True)
    assert client.post(prefix+'/autonomy/start',json=payload).status_code==200
    state=wait(client,prefix,lambda s:s['run'] and s['run']['status']=='blocked')
    assert 'scope' in state['run']['stop_reason'].lower()
    assert state['run']['jobs_submitted']==1
    assert (root/'README.md').read_text()=='value = 2\n'
    assert (root/'main.py').read_text()=='value = 1\n'


def test_dependent_task_gate_stops_after_predecessor_verified(fixture, monkeypatch):
    tasks = [task(), task(id='next', goal='Expand fixture', dependencies=['implement'], human_gate_required=True)]
    client, app, item, root, prefix, payload = plan_and_start(fixture, tasks=tasks, caps={'max_jobs': 6})
    double_ai(app, monkeypatch)
    assert client.post(prefix + '/autonomy/start', json=payload).status_code == 200
    state = wait(client, prefix, lambda value: value['run'] and value['run']['status'] not in {'running', 'pausing'})
    assert state['run']['status'] == 'awaiting_approval'
    assert [entry['status'] for entry in state['roadmap']['tasks']] == ['checks_passed', 'awaiting_approval']
    jobs = [app.state.store.get('jobs', job_id) for job_id in state['run']['jobs']]
    assert [job['kind'] for job in jobs] == ['ai', 'test', 'review']
    assert all(job['autonomy_task_id'] == 'implement' for job in jobs)
    assert jobs[1]['exit_code'] == 0 and jobs[0]['session_id'] != jobs[2]['session_id']


def test_dependent_tasks_complete_in_order_with_distinct_verification(fixture, monkeypatch):
    client, app, item, root = fixture
    (root / 'second.py').write_text('second = 0\n')
    tasks = [task(), task(id='next', goal='Set second to three', dependencies=['implement'],
                          expected_paths=['second.py'], acceptance=['second equals three'])]
    client, app, item, root, prefix, payload = plan_and_start(fixture, tasks=tasks, caps={'max_jobs': 6})
    original = app.state.runner.execute

    async def execute(project, job, argv, ai=False, input_text=None):
        if not ai:
            if job['autonomy_task_id']=='next':
                argv = [sys.executable,'-B','-c','import main, second; assert main.value == 2 and second.second == 3']
            return await original(project, job, argv)
        path, content, acceptance = (
            ('main.py', 'value = 2\n', 'value equals two') if job['autonomy_task_id']=='implement'
            else ('second.py', 'second = 3\n', 'second equals three')
        )
        if job['kind']=='ai':
            (root / path).write_text(content)
        job['session_id']='session-'+job['id']
        result=dict(verdict='PASS',findings=[],unknowns=[],evidence=[path],acceptance_passed=[acceptance])
        job['output']=json.dumps(dict(type='item.completed',item=dict(type='agent_message',text=json.dumps(result))))+'\n'
        return 0

    monkeypatch.setattr(app.state.runner,'execute',execute)
    assert client.post(prefix+'/autonomy/start',json=payload).status_code==200
    state=wait(client,prefix,lambda value:value['run'] and value['run']['status'] not in {'running','pausing'})
    assert state['run']['status']=='completed',state['run']
    assert [entry['status'] for entry in state['roadmap']['tasks']]==['checks_passed','checks_passed']
    jobs=[app.state.store.get('jobs',job_id) for job_id in state['run']['jobs']]
    assert [(job['autonomy_task_id'],job['kind']) for job in jobs]==[
        (task_id,kind) for task_id in ('implement','next') for kind in ('ai','test','review')]
    assert all(job['exit_code']==0 for job in jobs)
    assert len({job['session_id'] for job in jobs if job['kind']!='test'})==4


def test_two_reworks_and_real_failed_tests_stop(fixture,monkeypatch):
    client,app,item,root,prefix,payload=plan_and_start(fixture)
    double_ai(app,monkeypatch,mutate=False)
    assert client.post(prefix+'/autonomy/start',json=payload).status_code==200
    state=wait(client,prefix,lambda s:s['run'] and s['run']['status']=='blocked')
    assert state['run']['reworks']==2
    assert 'Rework limit' in state['run']['stop_reason']
    jobs=[app.state.store.get('jobs',j) for j in state['run']['jobs']]
    tests=[j for j in jobs if j['kind']=='test']
    assert len(tests)==3 and all(j['exit_code']!=0 for j in tests)


def test_human_gate_blocks_before_first_job(fixture):
    client,app,item,root,prefix,payload=plan_and_start(fixture,tasks=[task(human_gate_required=True)])
    assert client.post(prefix+'/autonomy/start',json=payload).status_code==200
    state=wait(client,prefix,lambda s:s['run'] and s['run']['status']=='awaiting_approval')
    assert state['run']['jobs_submitted']==0
    assert client.get(prefix+'/jobs').json()==[]


def test_job_limit_stops_before_tests(fixture,monkeypatch):
    client,app,item,root,prefix,payload=plan_and_start(fixture,caps={'max_jobs':1})
    double_ai(app,monkeypatch)
    assert client.post(prefix+'/autonomy/start',json=payload).status_code==200
    state=wait(client,prefix,lambda s:s['run'] and s['run']['status']=='blocked')
    assert state['run']['jobs_submitted']==1
    assert 'Job limit' in state['run']['stop_reason']


def test_model_pipeline_uses_existing_readonly_roles_and_distinct_sessions(fixture,monkeypatch):
    client,app,item,root,prefix=prepare(fixture)
    configure(client,item,permissions={'ai':True})
    original=app.state.runner.ai_argv
    observed=[]
    async def execute(project,job,argv,ai=False,input_text=None):
        assert ai
        assert '--sandbox' in argv and argv[argv.index('--sandbox')+1]=='read-only'
        job['session_id']='observed-'+job['id']
        phase=job['workflow_phase']
        observed.append((phase,job['agent']))
        if phase=='Inspector':
            result=dict(observations=[dict(claim='Python entry exists',evidence=['main.py'])],unknowns=['feature completeness'])
        elif phase=='Architect':
            result=dict(documents={k:'Observed main.py; UNKNOWN completeness' for k in KEYS},tasks=[task()],unknowns=['completeness'])
        else:
            result=dict(verdict='PASS',findings=[],evidence=['main.py'],unknowns=[])
        job['output']=json.dumps(dict(type='item.completed',item=dict(type='agent_message',text=json.dumps(result))))+'\n'
        return 0
    monkeypatch.setattr(app.state.runner,'execute',execute)
    response=client.post(prefix+'/autonomy/analysis',json={'mode':'incremental','use_models':True})
    assert response.status_code==200,response.text
    state=wait(client,prefix,lambda s:s['analysis']['status'] in {'current','blocked'})
    assert state['analysis']['status']=='current',state
    assert observed==[('Inspector','qa_reviewer'),('Architect','product_planner'),('Reviewer','qa_reviewer')]
    jobs=[app.state.store.get('jobs',j) for j in state['analysis']['model_jobs']]
    assert len({j['session_id'] for j in jobs})==3
    assert all(j['kind']=='analysis' and 'verification_status' not in j for j in jobs)
    assert client.post(prefix+'/jobs/'+jobs[0]['id']+'/verification',json={'status':'PASS','confirmed':True,'summary':'intake cannot attest code QA'}).status_code==422
    assert all(d['review_status']=='reviewed' for d in client.get(prefix+'/autonomy/documents').json())
    assert client.post(prefix+'/autonomy/analysis',json={'mode':'full','use_models':True}).json()['unchanged'] is True
    assert len(observed)==3


def test_restart_recovery_persists_docs_and_interrupts_without_resubmit(fixture):
    client,app,item,root,prefix=prepare(fixture)
    # Reach checkpoint validation after satisfying the independent consent guard.
    configure(client,item,permissions={'ai':True,'execute':True,'edit':True})
    state=app.state.autonomy.load(item['id'])
    state['run']=dict(status='running',id='restart-fixture',active_job_id='not-recovered',phase='implement')
    app.state.autonomy.save(item['id'],state)
    app.state.autonomy.recover()
    state=client.get(prefix+'/autonomy').json()
    assert state['run']['status']=='interrupted'
    assert client.post(prefix+'/autonomy/resume',json={'confirmed':True}).status_code==409
    assert len(client.get(prefix+'/autonomy/documents').json())==8
    assert client.get(prefix+'/jobs').json()==[]


def test_runtime_and_auth_origin(fixture):
    client,app,item,root,prefix=prepare(fixture)
    assert client.get('/api/runtime').json()==dict(backend_port=8765,frontend_origin='http://127.0.0.1:3000')
    assert client.post(prefix+'/autonomy/analysis',json={},headers={'Origin':'http://evil.invalid'}).status_code==403
    assert client.patch(prefix+'/autonomy',json={'settings':{'use_models':True}}).status_code==403
    assert client.get(prefix+'/autonomy').json()['capabilities']['cpu_hard_limit'] is False


def test_incremental_analysis_preserves_checked_plan_and_run_history(fixture,monkeypatch):
    client,app,item,root,prefix,payload=plan_and_start(fixture)
    double_ai(app,monkeypatch)
    assert client.post(prefix+'/autonomy/start',json=payload).status_code==200
    state=wait(client,prefix,lambda s:s['run'] and s['run']['status']=='completed')
    plan_version=state['roadmap']['version']
    evidence=state['roadmap']['tasks'][0]['evidence']
    response=client.post(prefix+'/autonomy/analysis',json={'mode':'incremental','use_models':False})
    assert response.status_code==200,response.text
    state=client.get(prefix+'/autonomy').json()
    assert state['roadmap']['version']==plan_version
    # Successful test/review evidence is bound to current source/config even though initial approval predates implementation.
    assert state['roadmap']['tasks'][0]['status']=='checks_passed'
    assert state['roadmap']['tasks'][0]['evidence']==evidence
    assert state['run']['approved_baseline']['source_fingerprint']!=state['run']['checkpoint']['baseline']['source_fingerprint']
    (root/'main.py').write_text('external source change after checks\n')
    assert client.post(prefix+'/autonomy/analysis',json={'use_models':False}).status_code==200
    assert client.get(prefix+'/autonomy').json()['roadmap']['tasks'][0]['status']=='stale_checks'
    assert state['run_history'][0]['task_results'][0]['status']=='checks_passed'
    assert app.state.store.query('SELECT data FROM autonomy_plans WHERE app_id=? AND version=?',(item['id'],plan_version))


def test_analysis_source_change_is_stale_and_never_published_current(fixture,monkeypatch):
    client,app,item,root,prefix=prepare(fixture)
    configure(client,item,permissions={'ai':True})
    async def execute(project,job,argv,ai=False,input_text=None):
        job['session_id']='changed-'+job['id']
        (root/'main.py').write_text('external change during read-only analysis\n')
        job['output']=json.dumps(dict(type='item.completed',item=dict(type='agent_message',text=json.dumps(dict(observations=[dict(claim='source',evidence=['main.py'])],unknowns=[])))))
        return 0
    monkeypatch.setattr(app.state.runner,'execute',execute)
    assert client.post(prefix+'/autonomy/analysis',json={'use_models':True}).status_code==200
    state=wait(client,prefix,lambda s:s['analysis']['status']=='stale')
    assert state['analysis']['current']['review_verdict'] is None
    assert len(state['analysis']['model_jobs'])==1
    assert all(d['stale'] and d['review_status']=='deterministic/unreviewed' for d in client.get(prefix+'/autonomy/documents').json())


def test_pause_finish_checkpoint_resume_and_stop_owned_job(fixture,monkeypatch):
    client,app,item,root,prefix,payload=plan_and_start(fixture)
    entered=__import__('threading').Event()
    release=__import__('threading').Event()
    original=app.state.runner.execute
    async def execute(project,job,argv,ai=False,input_text=None):
        if not ai:
            return await original(project,job,argv,ai=ai,input_text=input_text)
        entered.set()
        while not release.is_set():
            await asyncio.sleep(.02)
        job['session_id']='pause-'+job['id']
        (root/'main.py').write_text('value = 2\n')
        return 0
    monkeypatch.setattr(app.state.runner,'execute',execute)
    assert client.post(prefix+'/autonomy/start',json=payload).status_code==200
    assert entered.wait(3)
    paused=client.post(prefix+'/autonomy/pause')
    assert paused.status_code==200 and paused.json()['status']=='pausing'
    release.set()
    state=wait(client,prefix,lambda s:s['run']['status']=='paused')
    assert state['run']['jobs_submitted']==1 and state['run']['active_job_id'] is None
    # Pause after a completed mutation records a safe test checkpoint; explicit resume is supported.
    result=client.post(prefix+'/autonomy/resume',json={'confirmed':True})
    assert result.status_code==200,result.text
    client.post(prefix+'/autonomy/stop')
    state=client.get(prefix+'/autonomy').json()
    assert state['run']['status']=='stopped'
    submitted=state['run']['jobs_submitted']
    time.sleep(.4)
    assert client.get(prefix+'/autonomy').json()['run']['jobs_submitted']==submitted


def test_runtime_cap_cancels_active_job(fixture,monkeypatch):
    client,app,item,root,prefix,payload=plan_and_start(fixture,caps={'max_runtime_seconds':1})
    async def execute(project,job,argv,ai=False,input_text=None):
        await asyncio.sleep(10)
        return 0
    monkeypatch.setattr(app.state.runner,'execute',execute)
    assert client.post(prefix+'/autonomy/start',json=payload).status_code==200
    state=wait(client,prefix,lambda s:s['run']['status']=='blocked')
    assert state['run']['stop_reason']=='Runtime limit reached'
    job_id=state['run']['active_job_id']
    state=wait(client,prefix,lambda s:app.state.store.get('jobs',job_id)['status']=='cancelled')
    assert state['run']['jobs_submitted']==1


def test_configured_origin_runtime_isolated_from_default(tmp_path,monkeypatch):
    from backend.main import create_app
    from fastapi.testclient import TestClient
    monkeypatch.setenv('STUDIO_BACKEND_PORT','18765')
    monkeypatch.setenv('STUDIO_FRONTEND_ORIGIN','http://127.0.0.1:13000')
    app=create_app(tmp_path/'isolated',testing=True)
    with TestClient(app) as client:
        assert client.post('/api/auth/login',json={'token':app.state.auth.token},headers={'Origin':'http://127.0.0.1:3000'}).status_code==403
        assert client.post('/api/auth/login',json={'token':app.state.auth.token},headers={'Origin':'http://localhost:13000'}).status_code==200
        assert client.get('/api/runtime').json()==dict(backend_port=18765,frontend_origin='http://127.0.0.1:13000')


def test_debounced_file_changes_coalesce_and_do_not_loop(fixture):
    client,app,item,root,prefix=prepare(fixture)
    first=client.get(prefix+'/autonomy').json()['analysis']['current']['id']
    assert client.patch(prefix+'/autonomy',json={'settings':{'watch':True,'scan_interval_seconds':5,'debounce_seconds':0}}).status_code==200
    for value in (4,5,6):
        (root/'main.py').write_text(f'value = {value}\n')
    app.state.autonomy.last_scan[item['id']]=time.monotonic()-6
    state=wait(client,prefix,lambda s:s['analysis']['current']['id']!=first and s['analysis']['status']=='awaiting_permission')
    second=state['analysis']['current']['id']
    assert state['analysis']['current']['triggers']==['debounced_change']
    app.state.autonomy.last_scan[item['id']]=time.monotonic()-6
    time.sleep(.4)
    assert client.get(prefix+'/autonomy').json()['analysis']['current']['id']==second
    assert client.get(prefix+'/jobs').json()==[]


def test_incomplete_source_analysis_is_blocked(fixture):
    client,app,item,root,prefix=prepare(fixture)
    (root/'outside-link').symlink_to(root.parent/'outside')
    result=client.post(prefix+'/autonomy/analysis',json={'mode':'full'})
    assert result.status_code==422,result.text
    assert client.get(prefix+'/autonomy').json()['analysis']['status']=='blocked'
    assert client.get(prefix+'/jobs').json()==[]


def test_auto_edit_permission_required_without_changing_manual_ai_policy(fixture):
    client,app,item,root,prefix,payload=plan_and_start(fixture)
    configure(client,item,permissions={'ai':True,'execute':True,'edit':False})
    result=client.post(prefix+'/autonomy/start',json=payload)
    assert result.status_code==403,result.text
    assert 'edit' in result.json()['detail']
    assert client.get(prefix+'/jobs').json()==[]


@pytest.mark.parametrize('artifact', ['dist', 'build/out', 'generated.md'])
def test_artifact_boundary_shared_by_documents_evidence_and_modules(fixture, artifact):
    client,app,item,root,prefix=prepare(fixture)
    configure(client,item,artifact_path=artifact)
    assert client.post(prefix+'/autonomy/analysis',json={'mode':'full'}).status_code==200
    current=app.state.store.get('apps',item['id'])
    before,_,_=app.state.autonomy.baseline(current)
    generated=root/artifact
    if artifact.endswith('.md'):
        generated.write_text('generated report\n')
    else:
        generated.mkdir(parents=True)
        (generated/'report.md').write_text('generated report\n')
        (generated/'module.py').write_text('generated = True\n')
    after,hashes,_=app.state.autonomy.baseline(current)
    assert before==after
    assert 'README.md' in after['documents'] and 'ROADMAP.md' in after['documents']
    assert not any(p==artifact or p.startswith(artifact+'/') for p in hashes)
    assert client.post(prefix+'/autonomy/analysis',json={'mode':'full'}).json()['unchanged'] is True
    # Similar prefixes and the same basename elsewhere are real source, not artifacts.
    sibling=root/(artifact+'-notes')/'report.md'
    sibling.parent.mkdir(parents=True)
    sibling.write_text('source documentation\n')
    nested=root/'src'/artifact/'report.md'
    nested.parent.mkdir(parents=True)
    nested.write_text('nested source documentation\n')
    root.joinpath('README.md').write_text('updated root documentation\n')
    changed,hashes,_=app.state.autonomy.baseline(current)
    assert changed['digest']!=after['digest'] and changed['doc_fingerprint']!=after['doc_fingerprint']
    assert sibling.relative_to(root).as_posix() in hashes
    assert nested.relative_to(root).as_posix() in hashes
    assert client.post(prefix+'/autonomy/analysis',json={'mode':'full'}).json()['unchanged'] is False
    documents={d['key']:d for d in client.get(prefix+'/autonomy/documents').json()}
    modules=json.loads(documents['ARCHITECTURE']['content'])['modules']
    assert set(modules)==set(hashes)
    files={e['path'] for e in documents['ARCHITECTURE']['evidence'] if e['type']=='file'}
    assert files==set(hashes)
    assert client.get(prefix+'/jobs').json()==[]


def test_exact_artifact_file_excluded_without_losing_other_root_documents(fixture):
    from backend.projects import analyze
    client,app,item,root,prefix=prepare(fixture)
    configure(client,item,artifact_path='README.md')
    current=app.state.store.get('apps',item['id'])
    baseline,hashes,_=app.state.autonomy.baseline(current)
    found=analyze(root,skip_paths=app.state.autonomy.artifact_paths(current))
    assert 'README.md' not in hashes and 'README.md' not in found['policies']
    assert 'ROADMAP.md' in baseline['documents'] and 'ROADMAP.md' in found['roadmaps']


def own_project_role(root):
    roles=root/'.codex'/'agents'
    roles.mkdir(parents=True)
    (roles/'backend_developer.toml').write_text('developer_instructions = "Safe fixture role"\n')


@pytest.mark.parametrize('phase',['select','test','review'])
def test_revoked_consent_prevents_each_phase_submission(fixture,monkeypatch,phase):
    client,app,item,root,prefix,payload=plan_and_start(fixture)
    own_project_role(root)
    configure(client,item,orchestration_opt_in=True)
    original=app.state.autonomy.advance
    async def hold(*args):
        return None
    monkeypatch.setattr(app.state.autonomy,'advance',hold)
    assert client.post(prefix+'/autonomy/start',json=payload).status_code==200
    state=app.state.autonomy.load(item['id'])
    state['run'].update(phase=phase,active_task_id=None if phase=='select' else 'implement')
    app.state.autonomy.save(item['id'],state)
    configure(client,item,orchestration_opt_in=False)
    # Test the original coordinator against a freshly loaded app at this phase.
    client.portal.call(original,app.state.store.get('apps',item['id']),state)
    state=client.get(prefix+'/autonomy').json()
    assert state['run']['status']=='blocked'
    assert 'orchestration_opt_in' in state['run']['stop_reason']
    assert state['run']['jobs_submitted']==0
    assert client.get(prefix+'/jobs').json()==[]


def test_new_project_agents_require_consent_on_start(fixture):
    client,app,item,root,prefix,payload=plan_and_start(fixture)
    own_project_role(root)
    # Fresh declarations must be checked even before the cached analyzer is refreshed.
    assert not app.state.store.get('apps',item['id'])['analysis']['agents']
    response=client.post(prefix+'/autonomy/start',json=payload)
    assert response.status_code==409,response.text
    assert client.get(prefix+'/jobs').json()==[]


@pytest.mark.parametrize('phase',['implement','test','review'])
def test_consent_revocation_cancels_only_owned_active_job(fixture,monkeypatch,phase):
    client,app,item,root,prefix,payload=plan_and_start(fixture)
    own_project_role(root)
    configure(client,item,orchestration_opt_in=True)
    original=app.state.autonomy.advance
    async def hold(*args):
        return None
    monkeypatch.setattr(app.state.autonomy,'advance',hold)
    entered=__import__('threading').Event()
    async def execute(*args,**kwargs):
        entered.set()
        await asyncio.sleep(20)
        return 0
    monkeypatch.setattr(app.state.runner,'execute',execute)
    assert client.post(prefix+'/autonomy/start',json=payload).status_code==200
    state=app.state.autonomy.load(item['id'])
    state['run'].update(phase=phase,active_task_id='implement')
    app.state.autonomy.save(item['id'],state)
    client.portal.call(original,app.state.store.get('apps',item['id']),state)
    assert entered.wait(3)
    state=app.state.autonomy.load(item['id'])
    job_id=state['run']['active_job_id']
    # Public settings edits are blocked while a job owns the project. Simulate a
    # persisted revocation to exercise the coordinator's defensive active guard.
    denied=client.patch(prefix,json={'settings':{'orchestration_opt_in':False},'confirm_permissions':True})
    assert denied.status_code==409,denied.text
    current=app.state.store.get('apps',item['id'])
    current['settings']['orchestration_opt_in']=False
    app.state.store.put('apps',current)
    client.portal.call(original,app.state.store.get('apps',item['id']),state)
    state=client.get(prefix+'/autonomy').json()
    assert state['run']['status']=='blocked'
    assert state['run']['jobs_submitted']==1
    assert app.state.store.get('jobs',job_id)['status']=='cancelled'
    assert root.joinpath('main.py').read_text()=='value = 1\n'
    assert len(client.get(prefix+'/jobs').json())==1


@pytest.mark.parametrize('status',['NOT_TESTED','PASS'])
def test_review_supplemental_checks_preserved_without_out_of_scope_pass(fixture,monkeypatch,status):
    client,app,item,root,prefix,payload=plan_and_start(fixture,caps={'max_reworks':0})
    double_ai(app,monkeypatch)
    original=app.state.runner.execute
    async def execute(project,job,argv,ai=False,input_text=None):
        code=await original(project,job,argv,ai=ai,input_text=input_text)
        if job['kind']=='review':
            result=structured(job)
            result['supplemental_checks']=[dict(check='production deployment',status=status,reason='outside approved scope')]
            job['output']=json.dumps(dict(type='item.completed',item=dict(type='agent_message',text=json.dumps(result))))+'\n'
            assert 'required_test_profiles' in job['prompt'] and 'NOT_TESTED' in job['prompt']
        return code
    monkeypatch.setattr(app.state.runner,'execute',execute)
    assert client.post(prefix+'/autonomy/start',json=payload).status_code==200
    state=wait(client,prefix,lambda s:s['run']['status'] not in {'running','pausing'})
    if status=='NOT_TESTED':
        assert state['run']['status']=='completed',state
        assert state['roadmap']['tasks'][0]['review_result']['supplemental_checks'][0]['status']=='NOT_TESTED'
    else:
        assert state['run']['status']=='blocked',state
        assert state['roadmap']['tasks'][0]['status']!='checks_passed'


@pytest.mark.parametrize('proposed_role,project_override',[
    ('backend_developer',False), ('backend_developer',True),
    ('qa_engineer',False), ('code_reviewer',False),
])
def test_architect_receives_actual_registry_without_changing_role_policy(fixture,monkeypatch,proposed_role,project_override):
    client,app,item,root,prefix=prepare(fixture)
    options=dict(permissions={'ai':True})
    if project_override:
        own_project_role(root)
        (root/'.codex/agents/backend_developer.toml').write_text(
            'description = "Project backend policy"\n'
            'developer_instructions = "Keep project policy sentinel"\n'
            'model = "fixture/declared-backend"\nmodel_reasoning_effort = "high"\n')
        options.update(orchestration_opt_in=True,agent_overrides={
            'backend_developer':{'model':'fixture/effective-backend','reasoning':'xhigh'},
            'product_planner':{'model':'fixture/planner','reasoning':'high','fallback_model':'fixture/fallback'},
        })
    configure(client,item,**options)
    before=client.get(prefix+'/agents').json()
    roles={role['name']:role for role in before}
    assert set(roles)=={'market_research','business_analyst','product_planner','ux_designer',
                        'mobile_developer','backend_developer','qa_reviewer','release_manager','growth_analyst'}
    if project_override:
        assert roles['backend_developer']['source']=='project'
        assert roles['backend_developer']['instructions']=='Keep project policy sentinel'
        assert roles['backend_developer']['declared_model']=='fixture/declared-backend'
        assert roles['backend_developer']['model']=='fixture/effective-backend'
        assert roles['backend_developer']['reasoning']=='xhigh'
        assert roles['backend_developer']['model_source']=='project_override'
    observed=[]
    async def execute(project,job,argv,ai=False,input_text=None):
        assert ai and argv[argv.index('--sandbox')+1]=='read-only'
        phase=job['workflow_phase']
        observed.append((phase,job['agent']))
        job['session_id']='registry-unit-'+job['id']
        if phase=='Inspector':
            result=dict(observations=[dict(claim='Entry exists',evidence=['main.py'])],unknowns=[])
        elif phase=='Architect':
            raw=job['prompt'].split('\nAvailable actual agent registry: ',1)[1].split('\n',1)[0]
            registry=json.loads(raw)
            assert registry==[{key:role[key] for key in ('name','description','source')} for role in before]
            assert 'Every task.agent must exactly match one registry name' in job['prompt']
            assert 'Do not invent role names or use workflow aliases as agent IDs' in job['prompt']
            assert 'Role: product_planner' in input_text
            if project_override:
                assert argv[argv.index('--model')+1]=='fixture/planner'
                assert 'model_reasoning_effort="high"' in argv
                assert 'fixture/fallback' not in argv
            result=dict(documents={key:'Observed main.py; UNKNOWN completeness' for key in KEYS},
                        tasks=[task(agent=proposed_role)],unknowns=[])
        else:
            result=dict(verdict='PASS',findings=[],evidence=['main.py'],unknowns=[])
        job['output']=json.dumps(dict(type='item.completed',item=dict(type='agent_message',text=json.dumps(result))))+'\n'
        return 0
    monkeypatch.setattr(app.state.runner,'execute',execute)
    response=client.post(prefix+'/autonomy/analysis',json={'mode':'full','use_models':True})
    assert response.status_code==200,response.text
    state=wait(client,prefix,lambda s:s['analysis']['status'] in {'current','blocked'})
    assert client.get(prefix+'/agents').json()==before
    assert (root/'main.py').read_text()=='value = 1\n'
    if proposed_role=='backend_developer':
        assert state['analysis']['status']=='current',state
        assert observed==[('Inspector','qa_reviewer'),('Architect','product_planner'),('Reviewer','qa_reviewer')]
        assert state['roadmap']['tasks'][0]['agent']=='backend_developer'
        jobs=[app.state.store.get('jobs',job) for job in state['analysis']['model_jobs']]
        assert len({job['session_id'] for job in jobs})==3
        assert all(doc['review_status']=='reviewed' for doc in client.get(prefix+'/autonomy/documents').json())
    else:
        assert state['analysis']['status']=='blocked',state
        assert 'Task must select an existing role' in state['analysis']['error']
        assert observed==[('Inspector','qa_reviewer'),('Architect','product_planner')]
        assert len(state['analysis']['model_jobs'])==2
        assert all(doc['review_status']=='deterministic/unreviewed' for doc in client.get(prefix+'/autonomy/documents').json())
