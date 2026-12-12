"""Final QA regressions: actual local subprocesses, controlled scheduling only."""
import importlib
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import HTTPException

from test_backend import fixture, configure, wait_job
from test_additions import approved, run
from backend.execution import aggregate_usage


def test_source_bound_git_claim_precedes_hash_await_and_serializes_jobs(fixture, monkeypatch):
    client, app, item, root = fixture
    prefix = f'/api/apps/{item["id"]}'
    command = [sys.executable, '-c', 'from pathlib import Path; Path("main.py").write_text("value = 2\\n"); print("actual source mutation")']
    configure(client,item,permissions={'execute':True,'git_write':True,'edit':True},isolation='trusted',test_command=command)
    approval_id = approved(client,item,'git:branch',{'branch':'race-safe'})
    module = importlib.import_module('backend.main')
    original = module.source_fingerprint
    hashed, release = threading.Event(), threading.Event()
    delayed = False
    def barrier(project):
        nonlocal delayed
        result = original(project)
        if not delayed:
            delayed = True
            hashed.set()
            assert release.wait(5), 'Scheduling barrier timed out'
        return result
    monkeypatch.setattr(module,'source_fingerprint',barrier)
    with ThreadPoolExecutor(max_workers=1) as pool:
        request = pool.submit(client.post,prefix+'/git',json={'action':'branch','branch':'race-safe','approval_id':approval_id})
        assert hashed.wait(3)
        queued = client.post(prefix+'/jobs',json={'kind':'test'})
        assert queued.status_code == 202
        time.sleep(.25)
        assert client.get(prefix+f'/jobs/{queued.json()["id"]}').json()['status'] == 'queued'
        assert (root/'main.py').read_text() == 'value = 1\n'
        assert client.post(prefix+'/git',json={'action':'branch','branch':'race-safe','approval_id':approval_id}).status_code == 409
        assert client.patch(prefix,json={'settings':{'timeout_seconds':5}}).status_code == 409
        opened=client.get(prefix+'/file',params={'path':'main.py'}).json()
        assert client.put(prefix+'/file',json={'path':'main.py','content':'unexpected editor race','etag':opened['etag']}).status_code == 409
        assert item['id'] in app.state.runner.exclusive
        release.set()
        result=request.result(timeout=4)
    assert result.status_code == 200 and result.json()['exit_code'] == 0,result.text
    assert subprocess.run(['git','-C',str(root),'show-ref','--verify','--quiet','refs/heads/race-safe']).returncode == 0
    finished=wait_job(client,item['id'],queued.json()['id'])
    assert finished['status'] == 'succeeded' and (root/'main.py').read_text() == 'value = 2\n'
    assert client.get(prefix+'/approvals').json()[0]['status'] == 'consumed'
    assert item['id'] not in app.state.runner.exclusive


def test_claim_rejection_cannot_release_owner_and_other_project_can_progress(fixture,tmp_path):
    client,app,item,root=fixture
    runner=app.state.runner
    other=tmp_path/'parallel'
    other.mkdir()
    second=client.post('/api/apps',json={'name':'Parallel','path':str(other)}).json()
    configure(client,second,permissions={'execute':True},isolation='trusted',test_command=[sys.executable,'-c','print("independent project ran")'])
    # The claim is entered/exited on the actual backend loop via its portal.
    holder=threading.Event()
    release=threading.Event()
    async def hold():
        with runner.claim(item['id']):
            holder.set()
            import asyncio
            await asyncio.to_thread(release.wait,5)
    future=client.portal.start_task_soon(hold)
    assert holder.wait(2)
    assert client.patch(f'/api/apps/{item["id"]}',json={'favorite':True}).status_code == 409
    assert item['id'] in runner.exclusive
    job=run(client,second,'test')
    assert job['status'] == 'succeeded'
    assert item['id'] in runner.exclusive
    release.set()
    future.result(timeout=2)
    assert item['id'] not in runner.exclusive


def test_required_profiles_accept_real_orchestrator_phases_and_reject_stale(fixture,monkeypatch):
    """Only AI boundary doubled; configured profile commands/build/server are real."""
    client,app,item,root=fixture
    prefix=f'/api/apps/{item["id"]}'
    build="from pathlib import Path; Path('dist').mkdir(exist_ok=True); Path('dist/index.html').write_text('orchestrated profiles artifact')"
    configure(client,item,permissions={'execute':True,'ai':True,'deploy':True},isolation='trusted',
              test_profiles={'unit':[sys.executable,'-c','print("real unit profile")'], 'integration':[sys.executable,'-c','print("real integration profile")']},
              required_test_profiles=['unit','integration'],build_command=[sys.executable,'-c',build])
    original=app.state.runner.execute
    async def execute(project,job,argv,ai=False,input_text=None):
        if ai:
            return 0
        return await original(project,job,argv,ai=ai,input_text=input_text)
    monkeypatch.setattr(app.state.runner,'execute',execute)
    orchestration=run(client,item,'orchestrate',prompt='Profile evidence state-machine test; not real AI review')
    assert orchestration['status']=='succeeded'
    phases=[phase for phase in orchestration['phases'] if phase['name']=='test']
    assert {phase['profile'] for phase in phases}=={'unit','integration'}
    assert all(phase['status']=='succeeded' and phase['exit_code']==0 for phase in phases)
    assert run(client,item,'build')['status']=='succeeded'
    assert client.post(prefix+f'/jobs/{orchestration["id"]}/verification',json={'status':'PASS','evidence':'Unit-boundary test of evidence binding only, not real AI QA','confirmed':True}).status_code==200
    assert all(job['kind']!='test' for job in client.get(prefix+'/jobs').json())
    response=client.post(prefix+'/deployments',json={'environment':'local','approval_id':approved(client,item,'deploy:local')})
    assert response.status_code==201 and response.json()['healthy'] is True,response.text
    checks=response.json()['verification_jobs']
    assert checks['test:unit']==orchestration['id'] and checks['test:integration']==orchestration['id']
    stored=app.state.store.get('jobs',orchestration['id'])
    next(phase for phase in stored['phases'] if phase.get('profile')=='unit')['source_fingerprint']='stale'
    app.state.store.put('jobs',stored)
    rejected=client.post(prefix+'/deployments',json={'environment':'local'})
    assert rejected.status_code==409 and 'unit' in rejected.text


def test_usage_empty_partial_invalid_phase_stays_incomplete_when_combined(fixture):
    client,app,item,root=fixture
    reports = [
        {'agent':'qa_reviewer','ai':True,'usage_reports':[{'input_tokens':4,'output_tokens':5}]},
        {'agent':'qa_reviewer','ai':True,'usage_reports':[{}]},
        {'agent':'qa_reviewer','ai':True,'usage_reports':[{'output_tokens':7},{'input_tokens':True,'output_tokens':-9,'cached_input_tokens':'invalid'}]},
    ]
    for index,phase in enumerate(reports):
        job={'id':f'usage-{index}','app_id':item['id'],'kind':'review','agent':'qa_reviewer','status':'succeeded','created_at':str(index),'phases':[phase]}
        aggregate_usage(job)
        app.state.store.put('jobs',job)
    usage=client.get(f'/api/apps/{item["id"]}/usage')
    assert usage.status_code==200,usage.text
    data=usage.json()
    assert data['input_tokens']==4 and data['output_tokens']==12 and data['cached_input_tokens'] is None
    agent=data['per_agent'][0]
    assert agent['total_phases']==3 and agent['reported_phases']==2 and agent['complete_phases']==1
    assert agent['usage_complete'] is False and data['usage_complete'] is False
    assert agent['input_tokens']==4 and agent['output_tokens']==12


def test_nested_artifact_excludes_only_exact_subtree_and_framing_distinguishes_renames(tmp_path):
    from backend.projects import source_fingerprint, artifact_fingerprint
    root=tmp_path/'project'
    (root/'src'/'dist').mkdir(parents=True)
    (root/'src'/'main.py').write_text('version one')
    (root/'src'/'dist'/'index.html').write_text('artifact one')
    nested={'path':str(root),'settings':{'artifact_path':'src/dist'}}
    first=source_fingerprint(nested)
    assert first.startswith('v2:')
    (root/'src'/'main.py').write_text('version two')
    second=source_fingerprint(nested)
    assert second!=first
    (root/'src'/'dist'/'index.html').write_text('artifact two')
    assert source_fingerprint(nested)==second
    (root/'a').write_text('bc')
    before=source_fingerprint(nested)
    (root/'a').rename(root/'ab')
    (root/'ab').write_text('c')
    assert source_fingerprint(nested)!=before
    (root/'src'/'dist'/'a').write_text('bc')
    artifact_before=artifact_fingerprint(nested)
    assert artifact_before.startswith('v2:')
    (root/'src'/'dist'/'a').rename(root/'src'/'dist'/'ab')
    (root/'src'/'dist'/'ab').write_text('c')
    assert artifact_fingerprint(nested)!=artifact_before


def test_legacy_fingerprints_require_reverification_without_rewriting_history(fixture):
    client,app,item,root=fixture
    prefix=f'/api/apps/{item["id"]}'
    configure(client,item,permissions={'execute':True,'ai':True,'deploy':True,'git_write':True})
    legacy='a'*64
    for kind in ('review','test','build'):
        app.state.store.put('jobs',{'id':'legacy-'+kind,'app_id':item['id'],'kind':kind,'status':'succeeded','created_at':'2020',
                                   'source_fingerprint':legacy,'source_fingerprint_start':legacy,'verification_status':'PASS','output':'historical actual output'})
    result=client.get(prefix+'/jobs/legacy-review')
    assert result.status_code==200
    assert result.json()['verification_status']=='REVERIFY_REQUIRED'
    assert result.json()['historical_verification_status']=='PASS'
    assert app.state.store.get('jobs','legacy-review')['verification_status']=='PASS'
    assert client.get(prefix).json()['review_status']=='REVERIFY_REQUIRED'
    attestation=client.post(prefix+'/jobs/legacy-review/verification',json={'status':'PASS','evidence':'Do not upgrade legacy trust automatically','confirmed':True})
    assert attestation.status_code==409 and 'v2' in attestation.text
    deploy=client.post(prefix+'/deployments',json={'environment':'local'})
    assert deploy.status_code==409 and 'v2' in deploy.text
    requested=client.post(prefix+'/approvals',json={'action':'git:branch','parameters':{'branch':'legacy-branch'},'reason':'Legacy approval compatibility boundary'}).json()
    row=app.state.store.get('approvals',requested['id'])
    row['source_fingerprint']=legacy
    app.state.store.put('approvals',row)
    approve=client.post(prefix+f'/approvals/{row["id"]}/approve',json={'confirmed':True})
    assert approve.status_code==409 and 'v2' in approve.text
    row['status']='approved'
    app.state.store.put('approvals',row)
    old=client.get(prefix+'/approvals').json()[0]
    assert old['status']=='invalidated' and old['historical_status']=='approved'
    action=client.post(prefix+'/git',json={'action':'branch','branch':'legacy-branch','approval_id':row['id']})
    assert action.status_code==409 and 'v2' in action.text
    assert subprocess.run(['git','-C',str(root),'show-ref','--verify','--quiet','refs/heads/legacy-branch']).returncode!=0
