"""Owned real HTTP verification. Never calls a model or the original Portfolio CLI."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import httpx

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from verification.hierarchy_validation_runtime import isolated_backend


def fingerprint(root):
    return {p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob('*') if p.is_file() and '.git' not in p.relative_to(root).parts and '__pycache__' not in p.relative_to(root).parts}


def init(root):
    env={k:v for k,v in os.environ.items() if k in {'PATH','LANG','LC_ALL'}}
    env.update(HOME=str(root),GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL=os.devnull)
    prefix=['git','-c','core.hooksPath=/dev/null','-c','commit.gpgsign=false','-c','user.name=Hierarchy Fixture','-c','user.email=fixture@invalid.local']
    for command in ([*prefix,'init','-q','--template='],[*prefix,'add','--','.'],[*prefix,'commit','-qm','Owned hierarchy verification baseline']):
        subprocess.run(command,cwd=root,env=env,check=True,timeout=20)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir',type=Path,required=True)
    parser.add_argument('--backend-port',type=int,default=19765)
    parser.add_argument('--frontend-port',type=int,default=14000)
    parser.add_argument('--stage',choices=['api','recovery','postfix'],default='api')
    parser.add_argument('--resume',action='store_true')
    parser.add_argument('--manage-backend',action='store_true')
    args=parser.parse_args()
    if args.manage_backend:
        with isolated_backend(args.data_dir,args.backend_port,args.frontend_port,'live-'+args.stage):
            return verify(args)
    return verify(args)


def verify(args):
    directory=args.data_dir.resolve()
    assert directory.is_relative_to(ROOT/'data') and not directory.is_symlink()
    output=ROOT/'docs/evidence/hierarchy-live-results.json'
    observed=json.loads(output.read_text()) if output.exists() else {'results':[]}
    client=httpx.Client(base_url=f'http://127.0.0.1:{args.backend_port}/api',headers={'Origin':f'http://127.0.0.1:{args.frontend_port}'},timeout=45)
    def call(method,path,value=None,expected=(200,201,202)):
        response=client.request(method,path,json=value) if value is not None else client.request(method,path)
        assert response.status_code in expected,f'{method} {path}: {response.status_code} {response.text[:600]}'
        return response.json() if 'application/json' in response.headers.get('content-type','') else response.text
    def record(name,action):
        if args.resume and any(r['name']==name and r['stage']==args.stage and r['status']=='PASS' for r in observed['results']):
            print('PRESERVED PASS: '+name,flush=True)
            return
        start=time.monotonic()
        try:
            detail=action()
            entry=dict(name=name,status='PASS',detail=detail)
        except Exception as error:
            entry=dict(name=name,status='FAIL',detail=str(error)[:2000])
        entry.update(stage=args.stage,duration_seconds=round(time.monotonic()-start,3))
        observed['results'].append(entry)
        output.write_text(json.dumps(observed,ensure_ascii=False,indent=2)+'\n')
        print(entry['status']+': '+name,flush=True)
        if entry['status']!='PASS':
            raise AssertionError(entry['detail'])
    call('POST','/auth/login',{'token':(directory/'admin-token').read_text().strip()})

    if args.stage=='postfix':
        def postfix():
            app_id=observed['native_id']
            view=call('GET',f'/apps/{app_id}/orchestration')
            call('PUT',f'/apps/{app_id}/orchestration',{'version':view['config']['version'],'mode':[],'role_mapping':{},'confirmed':True},expected=(422,))
            task=call('POST',f'/apps/{app_id}/orchestration/tasks/{observed["task_id"]}/sync',{})
            assert task['status']=='CANCELLED' and task['verification'].get('complete') is not True
            assert call('GET',f'/apps/{app_id}/jobs')==[]
            schema=call('GET','/openapi.json')
            assert '/api/apps/{app_id}/orchestration' in schema['paths'] and '/api/comparisons' in schema['paths']
            (ROOT/'docs/openapi.json').write_text(json.dumps(schema,ensure_ascii=False,indent=2)+'\n')
            return {'malformed_mode':422,'cancelled_task_after_sync':task['status'],'completion_claim':False,'model_jobs':0,'actual_openapi_saved':True}
        record('postfix_real_http_validation_and_terminal_state',postfix)
        return

    if args.stage=='recovery':
        def recover():
            for app_id in observed['app_ids']:
                value=call('GET',f'/apps/{app_id}/orchestration')
                assert value['config']['mode']==observed['modes'][app_id]
                assert not any(j['status'] in {'queued','running'} for j in call('GET',f'/apps/{app_id}/jobs'))
            assert call('GET',f'/comparisons/{observed["comparison_id"]}')['status']=='PLANNED'
            tasks=call('GET',f'/apps/{observed["native_id"]}/orchestration/tasks')
            assert any(t['id']==observed['task_id'] for t in tasks)
            return {'projects':len(observed['app_ids']),'comparison':'preserved','tasks':'preserved','active_jobs':0}
        record('backend_restart_persistence_and_no_replay',recover)
        return

    def registration():
        assert not observed.get('app_ids'),'Do not blindly repeat fixture creation; use recorded IDs'
        fixtures=directory/'fixtures'/str(time.time_ns())
        plain=fixtures/'plain'; plain.mkdir(parents=True,mode=0o700)
        (plain/'README.md').write_text('# Isolated hierarchy fixture\nInteger assertion process; no external service.\n')
        (plain/'ROADMAP.md').write_text('- [x] Create fixture\n- [ ] Review evidence\n')
        (plain/'verify.py').write_text('assert sum([1,2,3]) == 6\nprint("HIERARCHY_PROCESS_TEST_PASS")\n')
        native=fixtures/'native'
        shutil.copytree(ROOT/'tests/fixtures/hierarchy/native-profile',native)
        init(plain); init(native)
        observed.update(app_ids=[],roots=[str(plain),str(native)],original_hashes={str(p):fingerprint(p) for p in (plain,native)})
        for path in (plain,native):
            app=call('POST','/apps',{'name':'Hierarchy validation '+path.name,'path':str(path),'kind':'cli'})
            observed['app_ids'].append(app['id'])
            call('PATCH',f'/apps/{app["id"]}/autonomy',{'settings':{'watch':False,'use_models':False},'confirmed':True})
        observed['plain_id'],observed['native_id']=observed['app_ids']
        return {'app_ids':observed['app_ids'],'sources_preserved':True}
    record('isolated_registration_and_intake',registration)
    plain,native=observed['app_ids']
    def gates():
        without=httpx.get(f'http://127.0.0.1:{args.backend_port}/api/apps/{native}/orchestration')
        assert without.status_code==401
        response=client.put(f'/apps/{native}/orchestration',headers={'Origin':'https://invalid.example'},json={'mode':'MANUAL'})
        assert response.status_code==403
        response=client.get(f'/apps/{plain}/file',params={'path':'../native/AGENTS.md'})
        assert response.status_code==403
        view=call('GET',f'/apps/{native}/orchestration')
        assert view['detection']['detected'] and view['config']['mode']=='STUDIO_MANAGED'
        value={'version':view['config']['version'],'mode':'PROJECT_NATIVE','adapter_id':view['detection']['adapter_id'],'contract_digest':view['detection']['contract_digest'],'role_mapping':{},'confirmed':True}
        applied=call('PUT',f'/apps/{native}/orchestration',value)
        call('PUT',f'/apps/{native}/orchestration',value,expected=(409,))
        bad={**value,'version':applied['config']['version'],'role_mapping':{'Reviewer':'developer'}}
        call('PUT',f'/apps/{native}/orchestration',bad,expected=(422,))
        call('POST',f'/apps/{native}/jobs',{'kind':'orchestrate','prompt':'Do not run'},expected=(409,))
        assert applied['execution_availability']=='BLOCKED'
        return {'authentication':401,'origin':403,'path_traversal':403,'version':409,'writable_reviewer':422,'duplicate_studio':409,'native_execution':'BLOCKED'}
    record('mode_role_permissions_and_execution_boundaries',gates)

    def delegation():
        baseline=call('GET',f'/apps/{native}/autonomy')['analysis']['baseline']
        goal='Inspect only the owned fixture source; no actual model in this HTTP check'
        master=call('POST',f'/apps/{native}/orchestration/masters',{'goal':goal,'expected_paths':['main.py'],'base_binding':{'base_sha':baseline['git_sha'],'source_fingerprint':baseline['source_fingerprint']},'confirmed':True},expected=(403,))
        call('PATCH',f'/apps/{native}',{'settings':{'permissions':{'edit':True}},'confirm_permissions':True})
        master=call('POST',f'/apps/{native}/orchestration/masters',{'goal':goal,'expected_paths':['main.py'],'base_binding':{'base_sha':baseline['git_sha'],'source_fingerprint':baseline['source_fingerprint']},'confirmed':True})
        task=call('POST',f'/apps/{native}/orchestration/tasks',{'goal':goal,'expected_paths':['main.py'],'parent_task_id':master['id'],'confirmed':True})
        assert task['status']=='BLOCKED' and task['job_id'] is None and task['parent_task_id']==master['id']
        call('GET',f'/apps/{plain}/orchestration/tasks/{task["id"]}',expected=(404,))
        cancelled=call('POST',f'/apps/{native}/orchestration/tasks/{task["id"]}/cancel',{})
        assert cancelled['status']=='CANCELLED'
        assert call('GET',f'/apps/{native}/jobs')==[]
        observed.update(task_id=task['id'],master_id=master['id'])
        return {'master':master['id'],'child':task['id'],'state':'CANCELLED_before_execution','model_jobs':0}
    record('master_child_gate_cancellation_and_project_isolation',delegation)

    def execution():
        existing=call('GET',f'/apps/{plain}/jobs')
        if existing:
            assert args.resume and len(existing)==1 and existing[0]['kind']=='test' and existing[0]['command']==[sys.executable,'-B','verify.py']
            job=existing[0]  # Observe the accepted 202 response's existing job; never duplicate.
        else:
            view=call('GET',f'/apps/{plain}/orchestration')
            call('PUT',f'/apps/{plain}/orchestration',{'version':view['config']['version'],'mode':'MANUAL','role_mapping':{},'confirmed':True})
            call('PATCH',f'/apps/{plain}',{'settings':{'permissions':{'execute':True},'isolation':'trusted','test_command':[sys.executable,'-B','verify.py'],'timeout_seconds':30},'confirm_permissions':True})
            job=call('POST',f'/apps/{plain}/jobs',{'kind':'test'})
        deadline=time.monotonic()+40
        while time.monotonic()<deadline:
            value=call('GET',f'/apps/{plain}/jobs/{job["id"]}')
            if value['status'] not in {'queued','running'}: break
            time.sleep(.2)
        assert value['status']=='succeeded' and value['exit_code']==0 and 'HIERARCHY_PROCESS_TEST_PASS' in value['output'],value.get('error')
        assert call('GET',f'/apps/{native}/jobs')==[]
        call('POST',f'/apps/{plain}/autonomy/analysis',{'mode':'incremental','use_models':False},expected=(409,))
        return {'job_id':job['id'],'test_exit':value['exit_code'],'mode':'MANUAL','native_jobs':0,'automatic_analysis_blocked':409}
    record('real_process_manual_mode_logs_and_isolation',execution)

    def metrics_comparison():
        summary=call('GET',f'/apps/{plain}/metrics?group_by=phase')
        assert summary['rows']==[] and summary['summary']['total_tokens'] is None
        exported=call('GET',f'/apps/{plain}/metrics/export?group_by=phase&format=json')
        assert exported==summary
        assert isinstance(call('GET',f'/apps/{plain}/metrics/export?group_by=phase&format=csv'),str)
        baseline=call('GET',f'/apps/{plain}/autonomy')['analysis']['baseline']
        snapshot={'app_id':plain,'base_sha':baseline['git_sha'],'source_fingerprint':baseline['source_fingerprint']}
        payload={'name':'Owned live plan','snapshot':snapshot,'requirement':'Maintain integer assertion fixture','acceptance':['Actual mandatory command and independent review evidence'],
            'required_tests':[[sys.executable,'-B','verify.py']], 'controls':{'model':None,'reasoning':None,'environment':'isolated local','context_fingerprint':None,'cache_policy':'uncontrolled recorded','repetitions':1,'max_runtime_seconds':60,'max_jobs':4,'native_workflow':'develop','difficulty':'AUTO'}}
        plan=call('POST','/comparisons',payload)
        assert [a['id'] for a in plan['arms']]==['A','B','C','D'] and plan['comparison']['token_savings_vs_A'] is None
        call('POST',f'/comparisons/{plan["id"]}/run',{'confirmed':True},expected=(403,))
        assert call('GET',f'/comparisons/{plan["id"]}/export?format=json')['id']==plan['id']
        assert 'NOT_TESTED' in call('GET',f'/comparisons/{plan["id"]}/export?format=csv')
        observed['comparison_id']=plan['id']
        return {'plan_id':plan['id'],'usage':'UNKNOWN_without_model','exports':'JSON/CSV','benchmark_run':403,'savings':None}
    record('real_metrics_export_and_comparison_plan_api',metrics_comparison)

    def preserved():
        for path,original in observed['original_hashes'].items():
            assert fingerprint(Path(path))==original
        observed['modes']={app_id:call('GET',f'/apps/{app_id}/orchestration')['config']['mode'] for app_id in observed['app_ids']}
        return {'original_fixture_sources_unchanged':True,'product_model_jobs':0}
    record('source_preservation_and_recovery_checkpoint',preserved)


if __name__=='__main__':
    main()
