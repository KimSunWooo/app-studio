"""Prepare/register four real independent fixtures without any model calls."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

import httpx

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from verification.hierarchy_benchmark import prepare, seed
from backend.projects import source_fingerprint
from verification.hierarchy_validation_runtime import isolated_backend


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir',type=Path,required=True)
    parser.add_argument('--native-source-root',type=Path,required=True)
    parser.add_argument('--backend-port',type=int,default=19765)
    parser.add_argument('--frontend-port',type=int,default=14000)
    parser.add_argument('--manage-backend',action='store_true')
    args=parser.parse_args()
    if args.manage_backend:
        with isolated_backend(args.data_dir,args.backend_port,args.frontend_port,'fixtures'):
            return verify(args)
    return verify(args)


def verify(args):
    directory=args.data_dir.resolve()
    assert directory.is_relative_to(ROOT/'data')
    target=ROOT/'docs/evidence/hierarchy-fixture-observed.json'
    assert not target.exists(),'Do not repeat completed fixture preparation or overwrite its evidence'
    client=httpx.Client(base_url=f'http://127.0.0.1:{args.backend_port}/api',headers={'Origin':f'http://127.0.0.1:{args.frontend_port}'},timeout=45)
    def call(method,path,body=None,expected=(200,201,202)):
        response=client.request(method,path,json=body) if body is not None else client.request(method,path)
        assert response.status_code in expected,f'{method} {path}: {response.status_code}'
        return response.json()
    call('POST','/auth/login',{'token':(directory/'admin-token').read_text().strip()})
    prepared=seed(directory,'four-arm-'+str(time.time_ns()),args.native_source_root,allow_git=True)
    source=call('POST','/apps',{'name':'Four-arm identical source fixture','path':prepared['source_path'],'kind':'cli'})
    call('PATCH',f'/apps/{source["id"]}/autonomy',{'settings':{'watch':False,'use_models':False},'confirmed':True})
    state=call('GET',f'/apps/{source["id"]}/autonomy')
    baseline=state['analysis']['baseline']
    argv=['python3','-B','-m','unittest','discover','-p','test_currency.py']
    payload=dict(name='Four-arm verification fixtures',snapshot=dict(app_id=source['id'],base_sha=baseline['git_sha'],source_fingerprint=baseline['source_fingerprint']),
        requirement='Implement exact signed integer KRW formatting; change currency.py only',
        acceptance=['All identical acceptance tests pass','No oracle/policy modification','Independent readonly review with current evidence'],required_tests=[argv],
        controls=dict(model=None,reasoning=None,environment='same local Linux Python snapshot',context_fingerprint=None,cache_policy='uncontrolled; record actual cached tokens',repetitions=1,max_runtime_seconds=120,max_jobs=12,native_workflow='develop',difficulty='AUTO'))
    plan=call('POST','/comparisons',payload)
    manifest=prepare(directory,plan['id'],allow_copy=True)
    rows=[]
    oracle_hash=hashlib.sha256((Path(source['path'])/'test_currency.py').read_bytes()).hexdigest()
    for key,binding in manifest['bindings'].items():
        item=call('POST','/apps',{'name':'Four-arm '+key,'path':binding['path'],'kind':'cli'})
        call('PATCH',f'/apps/{item["id"]}/autonomy',{'settings':{'watch':False,'use_models':False},'confirmed':True})
        call('PATCH',f'/apps/{item["id"]}',{'settings':{'test_command':argv,'timeout_seconds':120},'confirm_permissions':True})
        view=call('GET',f'/apps/{item["id"]}/orchestration')
        if binding['required_mode']=='PROJECT_NATIVE':
            view=call('PUT',f'/apps/{item["id"]}/orchestration',dict(version=0,mode='PROJECT_NATIVE',adapter_id=view['detection']['adapter_id'],
                contract_digest=view['detection']['contract_digest'],role_mapping={},confirmed=True))
        assert view['config']['mode']==binding['required_mode']
        root=Path(item['path'])
        head=subprocess.run(['git','-C',str(root),'rev-parse','HEAD'],capture_output=True,text=True,check=True).stdout.strip()
        assert head==baseline['git_sha'] and source_fingerprint(item)==baseline['source_fingerprint']
        assert hashlib.sha256((root/'test_currency.py').read_bytes()).hexdigest()==oracle_hash
        assert call('GET',f'/apps/{item["id"]}/jobs')==[]
        rows.append(dict(arm=key,app_id=item['id'],path=str(root),git_sha=head,source_fingerprint=source_fingerprint(item),oracle_sha256=oracle_hash,mode=view['config']['mode']))
    assert len({(Path(r['path'])/'.git').resolve() for r in rows})==4
    first=Path(rows[0]['path'])/'currency.py'; original=first.read_bytes()
    try:
        first.write_text('# Owned cross-fixture isolation check\n')
        for row in rows[1:]:
            assert source_fingerprint(call('GET',f'/apps/{row["app_id"]}'))==row['source_fingerprint']
    finally:
        first.write_bytes(original)
    baseline_run=subprocess.run(argv,cwd=source['path'],capture_output=True,text=True,timeout=10)
    assert baseline_run.returncode!=0 and 'NotImplementedError' in baseline_run.stderr
    call('POST',f'/comparisons/{plan["id"]}/run',{'confirmed':True},expected=(403,))
    record=dict(status='PASS_FIXTURE_PREPARATION',comparison_id=plan['id'],source_app_id=source['id'],arms=rows,
        baseline_acceptance=dict(status='FAIL_EXPECTED',exit_code=baseline_run.returncode,reason='Identical unimplemented starting snapshot'),
        cross_fixture_source_isolation=True,model_jobs_submitted=0,benchmark_execution='BLOCKED_GATE_OFF',
        savings=None,quality='NOT_TESTED: actual four-arm model execution/independent results not produced')
    target.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'status':record['status'],'comparison_id':plan['id'],'independent_fixtures':len(rows),'benchmark_execution':record['benchmark_execution']}))


if __name__=='__main__':
    main()
