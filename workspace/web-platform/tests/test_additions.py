"""Additional local-runtime tests; external model/GitHub/Docker are not claimed."""
import io
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from PIL import Image, PngImagePlugin

from test_backend import assert_protected_codex, fixture, configure, wait_job


def run(client, item, kind, **payload):
    response = client.post(f'/api/apps/{item["id"]}/jobs', json={'kind':kind, **payload})
    assert response.status_code == 202, response.text
    return wait_job(client, item['id'], response.json()['id'])


def approved(client, item, action, parameters=None):
    prefix = f'/api/apps/{item["id"]}'
    response = client.post(prefix + '/approvals', json={'action':action,'reason':'Explicit isolated integration test operation','parameters':parameters or {}})
    assert response.status_code == 201, response.text
    row = response.json()
    assert client.post(prefix + f'/approvals/{row["id"]}/approve', json={'confirmed':True}).status_code == 200
    return row['id']


def test_dev_and_deployment_processes_are_independent_with_required_profiles(fixture, monkeypatch):
    """Real servers/build/tests; only Codex review boundary is doubled, disclosed."""
    client, app, item, root = fixture
    prefix = f'/api/apps/{item["id"]}'
    (root / 'index.html').write_text('DEVELOPMENT SCREEN')
    (root / 'version.txt').write_text('DEPLOYED VERSION ONE')
    build = "from pathlib import Path; p=Path('dist'); p.mkdir(exist_ok=True); (p/'index.html').write_text(Path('version.txt').read_text())"
    configure(client, item, permissions={'execute':True,'ai':True,'deploy':True}, isolation='trusted',
              dev_command=[sys.executable,'-m','http.server','{port}','--bind','127.0.0.1'],
              test_profiles={'unit':[sys.executable,'-c',"print('real unit execution')"], 'integration':[sys.executable,'-c',"print('real integration execution')"]},
              required_test_profiles=['unit','integration'], build_command=[sys.executable,'-c',build])
    original = app.state.runner.execute
    async def execute(project, job, argv, ai=False, input_text=None):
        if ai:
            assert_protected_codex(argv, readonly=True)
            return 0
        return await original(project, job, argv, ai=ai, input_text=input_text)
    monkeypatch.setattr(app.state.runner, 'execute', execute)
    assert run(client,item,'test',profile='unit')['status'] == 'succeeded'
    assert run(client,item,'build')['status'] == 'succeeded'
    review = run(client,item,'review',prompt='Unit-boundary double; actual independent review is tested by PM')
    assert client.post(prefix + f'/jobs/{review["id"]}/verification', json={'status':'PASS','evidence':'State-machine test double only, not engine/QA acceptance','confirmed':True}).status_code == 200
    rejected = client.post(prefix + '/deployments', json={'environment':'local'})
    assert rejected.status_code == 409 and 'integration' in rejected.text
    assert run(client,item,'test',profile='integration')['status'] == 'succeeded'
    dev = client.post(prefix + '/preview/start').json()
    deployment = client.post(prefix + '/deployments', json={'environment':'local','approval_id':approved(client,item,'deploy:local')})
    assert deployment.status_code == 201, deployment.text
    deployed = deployment.json()
    assert deployed['healthy'] is True and deployed['pid'] != dev['pid'] and deployed['url'] != dev['url']
    assert httpx.get(dev['url'],trust_env=False).text == 'DEVELOPMENT SCREEN'
    assert httpx.get(deployed['url'],trust_env=False).text == 'DEPLOYED VERSION ONE'
    assert client.post(prefix + '/preview/stop').json()['status'] == 'stopped'
    observed = client.get(prefix + '/deployments').json()[0]
    assert observed['healthy'] is True and observed['runtime_status'] == 'running'
    assert httpx.get(deployed['url'],trust_env=False).status_code == 200
    dev2 = client.post(prefix + '/preview/start').json()
    stopped = client.post(prefix + f'/deployments/{deployed["id"]}/stop').json()
    assert stopped['runtime_status'] == 'stopped' and stopped['healthy'] is False
    assert client.get(prefix + '/preview').json()['healthy'] is True
    rollback = client.post(prefix + f'/deployments/{deployed["id"]}/rollback',json={'approval_id':approved(client,item,'rollback:local',{'deployment_id':deployed['id']})})
    assert rollback.status_code == 200 and rollback.json()['healthy'] is True, rollback.text
    assert client.get(prefix + '/preview').json()['pid'] == dev2['pid']
    assert rollback.json()['url'] != dev2['url']
    assert httpx.get(rollback.json()['url'],trust_env=False).text == 'DEPLOYED VERSION ONE'
    assert httpx.get(dev2['url'],trust_env=False).text == 'DEVELOPMENT SCREEN'


def test_profiles_validation_comparison_and_docker_command_boundary(fixture):
    client, app, item, root = fixture
    prefix = f'/api/apps/{item["id"]}'
    assert client.patch(prefix,json={'settings':{'test_profiles':{'unknown':[]}}}).status_code == 422
    assert client.patch(prefix,json={'settings':{'test_profiles':{'unit':'unsafe shell'}}}).status_code == 422
    assert client.patch(prefix,json={'settings':{'required_test_profiles':['unit']}}).status_code == 422
    configure(client,item,permissions={'execute':True},isolation='trusted',
              test_profiles={'unit':[sys.executable,'-c',"print('profile command')"]},docker_build_command=[sys.executable,'-c',"print('Docker command selection test only; no daemon invoked')"])
    assert client.post(prefix+'/jobs',json={'kind':'test','profile':'e2e'}).status_code == 422
    first=run(client,item,'test',profile='unit')
    second=run(client,item,'test',profile='unit')
    comparison=client.get(prefix+'/tests/compare',params={'left':first['id'],'right':second['id']})
    assert comparison.status_code == 200
    assert comparison.json()['left']['profile']=='unit'
    assert comparison.json()['changed']['output'] is False
    docker=run(client,item,'build',profile='docker')
    assert docker['status']=='succeeded' and docker['profile']=='docker'
    assert 'no daemon invoked' in docker['output']
    assert client.get(prefix+'/tests/compare',params={'left':first['id'],'right':docker['id']}).status_code == 422


def test_project_model_scope_confirmation_retry_limits_and_readonly(fixture,tmp_path,monkeypatch):
    client,app,item,root=fixture
    prefix=f'/api/apps/{item["id"]}'
    override={'qa_reviewer':{'model':'chosen/review-model','reasoning':'high','fallback_model':'chosen/fallback'}}
    assert client.patch(prefix,json={'settings':{'agent_overrides':override}}).status_code == 403
    configure(client,item,permissions={'ai':True},agent_overrides=override)
    roles=client.get(prefix+'/agents').json()
    role=next(r for r in roles if r['name']=='qa_reviewer')
    assert role['model']=='chosen/review-model' and role['model_source']=='project_override' and role['fallback']=='chosen/fallback'
    assert next(r for r in client.get('/api/agents').json() if r['name']=='qa_reviewer')['model'] is None
    calls=[]
    async def fail_execute(project,job,argv,ai=False,input_text=None):
        calls.append(argv)
        assert_protected_codex(argv, readonly=True)
        return 9
    monkeypatch.setattr(app.state.runner,'execute',fail_execute)
    original=run(client,item,'review',prompt='Explicit independent review')
    assert original['status']=='failed'
    assert calls[0][calls[0].index('--model')+1]=='chosen/review-model'
    assert client.post(prefix+'/jobs',json={'retry_of':original['id'],'prompt':'changed instruction'}).status_code == 422
    retry1=client.post(prefix+'/jobs',json={'retry_of':original['id'],'use_fallback':True})
    assert retry1.status_code==202,retry1.text
    retried=wait_job(client,item['id'],retry1.json()['id'])
    assert retried['retry_attempt']==1 and retried['use_fallback'] is True
    assert calls[-1][calls[-1].index('--model')+1]=='chosen/fallback'
    retry2=client.post(prefix+'/jobs',json={'retry_of':retried['id'],'use_fallback':False})
    assert retry2.status_code==202
    wait_job(client,item['id'],retry2.json()['id'])
    assert client.post(prefix+'/jobs',json={'retry_of':original['id']}).status_code==409
    other=tmp_path/'other'
    other.mkdir()
    other_item=client.post('/api/apps',json={'name':'Other','path':str(other)}).json()
    configure(client,other_item,permissions={'ai':True})
    assert client.post(f'/api/apps/{other_item["id"]}/jobs',json={'retry_of':original['id']}).status_code==404
    usage=client.get(prefix+'/usage').json()
    assert usage['retry_runs']==2 and usage['retry_rate']==pytest.approx(2/3)
    assert usage['input_tokens'] is None and usage['cost'] is None
    assert client.patch(prefix,json={'settings':{'agent_overrides':{'qa_reviewer':{'model':'--dangerous flag'}}},'confirm_permissions':True}).status_code==422


def test_measured_resources_have_timestamp_real_rss_cpu_and_project_scope(fixture):
    client,app,item,root=fixture
    prefix=f'/api/apps/{item["id"]}'
    script="import time; data=bytearray(2000000); end=time.monotonic()+1.1\nwhile time.monotonic()<end: sum(range(5000))"
    configure(client,item,permissions={'execute':True},isolation='trusted',test_command=[sys.executable,'-c',script])
    finished=run(client,item,'test')
    assert finished['status']=='succeeded'
    usage=client.get(prefix+'/usage').json()
    samples=usage['resources']['history']
    assert samples and all(s['app_id']==item['id'] and s['created_at'] for s in samples)
    assert max(s['rss_bytes'] for s in samples)>0
    assert samples[0]['cpu_percent'] is None
    assert any(s['cpu_percent'] is not None and s['cpu_percent']>0 for s in samples)
    assert usage['resources']['current']==[]
    assert usage['resources']['peak_rss_bytes']>0


def test_environment_images_decode_normalize_and_strip_metadata(fixture):
    client,app,item,root=fixture
    prefix=f'/api/apps/{item["id"]}'
    info=PngImagePlugin.PngInfo()
    info.add_text('secret_metadata','must never be retained')
    content=io.BytesIO()
    Image.new('RGB',(24,16),'red').save(content,format='PNG',pnginfo=info)
    uploaded=client.post(prefix+'/thumbnail/upload?environment=production',content=content.getvalue(),headers={'Content-Type':'image/png'})
    assert uploaded.status_code==200,uploaded.text
    assert uploaded.json()['width']==24 and uploaded.json()['height']==16
    fetched=client.get(prefix+'/thumbnail?environment=production')
    with Image.open(io.BytesIO(fetched.content)) as image:
        image.load()
        assert image.size==(24,16) and 'secret_metadata' not in image.info
    assert client.get(prefix+'/thumbnail?environment=development').headers['content-type'].startswith('image/svg+xml')
    configure(client,item,thumbnail_environment='production')
    assert client.get(prefix+'/thumbnail').content==fetched.content
    assert 'environment=production' in client.get(prefix).json()['thumbnail_url']
    assert client.post(prefix+'/thumbnail/upload',content=b'\x89PNG\r\n\x1a\ninvalid-header-only',headers={'Content-Type':'image/png'}).status_code==415
    assert client.get(prefix+'/thumbnail?environment=production').content==fetched.content
    assert client.post(prefix+'/thumbnail/upload?environment=other',content=content.getvalue(),headers={'Content-Type':'image/png'}).status_code==422


def test_spring_analysis_and_actual_local_git_branches_without_execution(fixture):
    client,app,item,root=fixture
    prefix=f'/api/apps/{item["id"]}'
    (root/'pom.xml').write_text('<project><artifactId>spring-boot-starter-web</artifactId></project>')
    before=subprocess.check_output(['git','-C',str(root),'status','--short'])
    data=client.get(prefix+'/analysis').json()
    assert 'Spring Boot' in data['stack']
    assert '{port}' in data['dev_command'][-1] and '{host}' in data['dev_command'][-1]
    assert data['build_command']==['mvn','-DskipTests','package']
    assert subprocess.check_output(['git','-C',str(root),'status','--short'])==before
    subprocess.run(['git','-C',str(root),'branch','feature-local'],check=True)
    branches=client.get(prefix+'/git/branches')
    assert branches.status_code==200
    assert any(b['name']=='feature-local' and b['remote'] is False for b in branches.json())
    assert any(b['current'] for b in branches.json())
    assert client.get('/api/github/branches',params={'url':'https://secret@github.com/org/repo'}).status_code==422
    assert client.get(prefix+'/git/pulls').json()['available'] is False


def test_legacy_saved_settings_upgrade_without_invalidating_default_fingerprint(fixture):
    client,app,item,root=fixture
    prefix=f'/api/apps/{item["id"]}'
    original=app.state.store.get('apps',item['id'])
    new_fields={'test_profiles','required_test_profiles','docker_build_command','agent_overrides','thumbnail_environment'}
    for key in new_fields:
        original['settings'].pop(key,None)
    old_fingerprint=app.state.runner.execution_fingerprint(original)
    app.state.store.put('apps',original)
    upgraded=client.get(prefix)
    assert upgraded.status_code==200
    assert new_fields<=set(upgraded.json()['settings'])
    assert app.state.runner.execution_fingerprint(upgraded.json())==old_fingerprint
    assert client.patch(prefix,json={'settings':{'thumbnail_environment':'production'}}).status_code==200


def test_phase_usage_accumulates_reports_without_overwrite_and_unknown_stays_null(fixture,monkeypatch):
    """A JSONL subprocess fixture tests ingestion; it does not invoke a model."""
    client,app,item,root=fixture
    prefix=f'/api/apps/{item["id"]}'
    configure(client,item,permissions={'execute':True,'ai':True},isolation='trusted',test_command=[sys.executable,'-c','print("actual test")'])
    script="import json; print(json.dumps({'type':'turn.completed','usage':{'input_tokens':10,'output_tokens':3,'cached_input_tokens':0}})); print(json.dumps({'type':'turn.completed','usage':{'input_tokens':2,'output_tokens':1}}))"
    def fixture_argv(project,job,role,readonly=False,resume=False):
        return [sys.executable,'-c',script], 'JSONL fixture parser test only'
    monkeypatch.setattr(app.state.runner,'ai_argv',fixture_argv)
    finished=run(client,item,'orchestrate',prompt='Unit-level usage ingestion contract only')
    assert finished['status']=='succeeded'
    assert finished['usage']['input_tokens']==36 and finished['usage']['output_tokens']==12
    assert finished['usage']['cached_input_tokens']==0 and finished['usage_complete'] is True
    phases=[phase for phase in finished['phases'] if phase.get('ai')]
    assert len(phases)==3 and all(phase['usage']['input_tokens']==12 and len(phase['usage_reports'])==2 for phase in phases)
    usage=client.get(prefix+'/usage').json()
    assert usage['input_tokens']==36 and usage['output_tokens']==12
    assert {entry['agent'] for entry in usage['per_agent']}=={'product_planner','backend_developer','qa_reviewer'}
    assert all(entry['reported_phases']==1 and entry['usage_complete'] for entry in usage['per_agent'])
    saved=app.state.store.get('jobs',finished['id'])
    saved['usage']={'output_tokens':7}
    saved['phases']=[]
    app.state.store.put('jobs',saved)
    partial=client.get(prefix+'/usage').json()
    assert partial['input_tokens'] is None and partial['cached_input_tokens'] is None and partial['output_tokens']==7
