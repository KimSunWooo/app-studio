"""Bounded real native handoff on an operator-owned disposable fixture only.

Requires explicit --execute after offline QA. No original-project commands, no
fallback, no native result/next/approve, and at most one current-stage model run.
"""
import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import sys
import time

import psutil

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from backend.adapters import AdapterRegistry, names
from backend.hierarchy import Hierarchy
from backend.projects import register, source_fingerprint, git_info
from backend.runner import Runner
from backend.security import Auth
from backend.store import Store
from backend.usage_ledger import UsageLedger


def source_files(root):
    return {p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
        for p in root.rglob('*') if p.is_file() and not any(x in {'.git','__pycache__','tmp','docs'} for x in p.relative_to(root).parts)}


async def verify(args):
    directory=args.data_dir.resolve()
    root=args.fixture.resolve()
    assert directory.is_relative_to(ROOT/'data') and root.is_relative_to(directory/'benchmark-sources')
    assert not any(p.is_symlink() for p in [root,*root.parents])
    assert (root/'README.md').read_text().startswith('# Future comparison snapshot')
    store=Store(directory)
    assert not store.items('apps'),'Use a fresh native verification data directory/fixture. Do not replay model calls.'
    auth=Auth(store); runner=Runner(store,auth)
    registry=AdapterRegistry()
    detection=registry.detect(root)
    assert detection['detected']
    before=source_files(root)
    events=[]
    def observer(app,task):
        issues=[]
        for process in psutil.process_iter(['pid','uids','cwd','status']):
            values=process.info
            if not values.get('uids') or values['uids'].real!=os.getuid() or values.get('status')==psutil.STATUS_ZOMBIE:
                continue
            cwd=values.get('cwd')
            if cwd is None:
                issues.append('same-user process cwd unavailable')
            elif Path(cwd)==root or Path(cwd).is_relative_to(root):
                issues.append('process in disposable fixture: '+str(values['pid']))
        leases=names(root,'tmp/orchestration-runs/active','.json')
        value='UNKNOWN' if issues or leases else 'CLEAR'
        events.append({'observed_at':time.time(),'status':value,'conflicts':issues,'lease_count':len(leases)})
        return dict(external_sessions=value,native_leases=value,processes=value)
    hierarchy=Hierarchy(store,runner,registry=registry,observer=observer)
    runner.hierarchy=hierarchy
    app=register(store,dict(name='Disposable native current-stage verification',path=str(root),kind='cli'))
    app['settings'].update(permissions={key:key in {'edit','execute','ai'} for key in app['settings']['permissions']},
        isolation='trusted',orchestration_opt_in=True,timeout_seconds=120)
    store.put('apps',app)
    configured=hierarchy.configure(app,dict(version=0,mode='PROJECT_NATIVE',adapter_id=detection['adapter_id'],
        contract_digest=detection['contract_digest'],role_mapping={},confirmed=True))
    goal='Read currency.py in this isolated fixture only. Describe its current missing behavior in three short lines. Do not modify any source, test, document, configuration or Git state. Do not delegate. Do not call any paid API.'
    task=hierarchy.submit(app,dict(goal=goal,workflow='inspect',difficulty='LOW',expected_paths=['currency.py'],confirmed=True))
    assert task['status']=='BLOCKED' and task['job_id'] is None
    result=dict(status='PREFLIGHT_ONLY',fixture=str(root),app_id=app['id'],task_id=task['id'],
        base_sha=task['base_sha'],contract_digest=task['contract_digest'],model_policy='native_inherited_no_fallback',
        source_fingerprint_before=source_fingerprint(app),billing='ChatGPT login; no API keys passed',
        execution_budget=dict(max_stage_runs=1,max_seconds=120,max_rework=0,max_fallback=0),
        product_model_usage='UNKNOWN until actually reported',quality='NOT_TESTED',observer_events=events)
    try:
        if args.execute:
            await runner.start()
            hierarchy.trusted_execution={'enabled':True,'grants':{app['id']:dict(execute=True,metadata_write=True,
                authority='native_cli_pinned',task_id=task['id'],contract_digest=task['contract_digest'],config_version=configured['config']['version'])}}
            resumed=await hierarchy.action(app,task['id'],'resume')
            deadline=time.monotonic()+150
            job=store.get('jobs',resumed['job_id'])
            while time.monotonic()<deadline and job['status'] in {'queued','running'}:
                await asyncio.sleep(.2)
                job=store.get('jobs',job['id'])
            if job['status'] in {'queued','running'}:
                await runner.cancel(job)
                job=store.get('jobs',job['id'])
            synced=await hierarchy.action(app,task['id'],'sync')
            metrics=UsageLedger(store).collect(app_id=app['id'])
            result.update(status='PASS_CURRENT_STAGE' if job['status']=='succeeded' and synced.get('native_status')=='REVIEW' and synced['status']=='NEEDS_REVIEW' and not synced.get('conflicts') else 'BLOCKED',
                job={key:job.get(key) for key in ('id','status','exit_code','error','phases','changed_files','output')},
                task={key:synced.get(key) for key in ('id','status','native_status','stop_reason','verification','usage_coverage')},
                metrics=metrics,source_files_unchanged=source_files(root)==before,
                pipeline_completion='NOT_TESTED: inspect workflow has no independent reviewer; native PM stages are not auto-advanced')
            assert result['source_files_unchanged'],'Original fixture source changed during read-only workflow'
    except Exception as error:
        result.update(status='BLOCKED',error=runner.clean(str(error),app['id']))
    finally:
        hierarchy.trusted_execution={}
        app['settings']['permissions']={key:False for key in app['settings']['permissions']}
        store.put('apps',app)
        await runner.close()
        result['observer_events']=events
        result['remaining_owned_processes']=len(runner.processes)
        result['active_jobs_after_close']=sum(j['status'] in {'queued','running'} for j in store.items('jobs'))
        result['execution_permissions_revoked']=all(not v for v in app['settings']['permissions'].values())
        output=ROOT/'docs/evidence'/args.output
        assert output.parent==ROOT/'docs/evidence' and output.suffix=='.json'
        output.write_text(json.dumps(runner.clean(result,app['id']),ensure_ascii=False,indent=2)+'\n')
        store.db.close()
    print(json.dumps({key:result.get(key) for key in ('status','task_id','error','source_files_unchanged','remaining_owned_processes','active_jobs_after_close')},ensure_ascii=False))
    return 0 if result['status'].startswith('PASS') or result['status']=='PREFLIGHT_ONLY' else 1


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir',type=Path,required=True)
    parser.add_argument('--fixture',type=Path,required=True)
    parser.add_argument('--execute',action='store_true')
    parser.add_argument('--output',default='hierarchy-native-observed.json')
    return asyncio.run(verify(parser.parse_args()))


if __name__=='__main__':
    raise SystemExit(main())
