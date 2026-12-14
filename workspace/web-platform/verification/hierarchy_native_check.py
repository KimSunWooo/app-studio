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
import shlex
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

DEVELOP_GOAL = ('Implement the exact integer-only KRW formatter described in README.md and test_currency.py. '
                'Only change currency.py in the developer stage. Preserve the oracle and policy. '
                'The reviewer must independently read the change and compare it against the oracle. '
                'If there are no defects, end your final response with the plain line STUDIO_FIXTURE_REVIEW_PASS. '
                'If anything fails or is uncertain, describe the finding without that marker. '
                'No delegation, fallback, Git mutation, or paid API.')


def source_files(root):
    return {p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()
        for p in root.rglob('*') if p.is_file() and not any(x in {'.git','__pycache__','tmp'} for x in p.relative_to(root).parts)
        and not (p.relative_to(root).as_posix().startswith('docs/ai/orchestration/tasks/studio-') and p.suffix=='.json')}


async def native_pm_develop(runner, hierarchy, app, task, root, before, observations):
    """Exercise the native operator's real result/next contract on a tiny fixture."""
    adapter = hierarchy.registry.get(task['adapter_id'])
    native_id = task['native_task_id']
    cli = [sys.executable, adapter.cli]
    argv = [sys.executable, '-B', '-m', 'unittest', 'discover', '-p', 'test_currency.py']
    artifact = Path('tmp/orchestration-artifacts') / native_id / 'operator'
    (root / artifact).mkdir(parents=True, exist_ok=True)

    async def command(arguments, label, seconds=120):
        process = await asyncio.create_subprocess_exec(*arguments, cwd=root,
            env=runner.environment(app['id']), stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT, start_new_session=True)
        try:
            output, _ = await asyncio.wait_for(process.communicate(), seconds)
        finally:
            if process.returncode is None:
                await runner.kill(process)
        observations.append({'step':label,'exit_code':process.returncode})
        if process.returncode:
            raise RuntimeError(f'{label} failed with exit {process.returncode}')
        return output.decode(errors='replace')

    for role in ('developer','reviewer'):
        record=adapter.status(root,native_id)
        stage=record['stages'][record['stage_index']]
        assert record['status']=='REVIEW' and stage['role']==role
        after=source_files(root)
        assert {p for p in before.keys() | after.keys() if before.get(p)!=after.get(p)}=={'currency.py'}
        attempt=stage['attempts'][-1]
        if role=='reviewer':
            report=json.loads((root/attempt['evidence']).read_text())
            verdict=(report.get('output') or '').strip()
            assert review_accepted(verdict), 'Independent review did not return its requested acceptance marker'
            assert stage['session']!=record['stages'][0]['session']
        output=await command(argv,role+'_operator_tests',15)
        log=artifact/(role+'-unittest.txt')
        (root/log).write_text(output)
        await command([*cli,'task','result',native_id,'--status','PASS','--command',shlex.join(argv),
            '--exit-code','0','--evidence',str(log),'--evidence',attempt['evidence'],
            '--session',stage['session'],'--summary',f'{role} stage verified on owned fixture; unchanged test oracle and actual unittest PASS.'],
            role+'_native_result',20)
        await command([*cli,'task','next',native_id],role+'_native_next',20)
        if role=='developer':
            await command(adapter.run(task),'reviewer_native_run')
    return await hierarchy.action(app,task['id'],'sync')


def review_accepted(text):
    return bool(text.strip()) and text.strip().splitlines()[-1].strip()=='STUDIO_FIXTURE_REVIEW_PASS'


async def studio_arm(runner, hierarchy, store, app, arm, root, before, result):
    test_command = [sys.executable, '-B', '-m', 'unittest', 'discover', '-p', 'test_currency.py']
    app['settings']['test_command'] = test_command
    store.put('apps', app)
    completed = []

    async def execute(kind, **fields):
        job = runner.submit(app, dict(kind=kind, **fields))
        deadline = time.monotonic() + 360
        while time.monotonic() < deadline:
            observed = store.get('jobs', job['id'])
            if observed['status'] not in {'queued','running'}:
                completed.append({key:observed.get(key) for key in ('id','kind','status','exit_code','error','phases','changed_files')})
                result['studio_jobs'] = completed
                return observed
            await asyncio.sleep(.2)
        await runner.cancel(store.get('jobs',job['id']))
        raise RuntimeError('Studio fixture job timed out')

    await runner.start()
    prompt = DEVELOP_GOAL
    if arm=='A':
        implementation=await execute('ai',agent=hierarchy.role(app,'Developer'),prompt=prompt)
        if implementation['status']!='succeeded':
            raise RuntimeError('Single implementation stage did not succeed')
        test=await execute('test')
        if test['status']!='succeeded':
            raise RuntimeError('Required test did not pass')
        review=await execute('review',prompt=prompt)
    else:
        review=await execute('orchestrate',prompt=prompt)
    result['metrics']=UsageLedger(store).collect(app_id=app['id'],group_by='phase')
    after=source_files(root)
    changed={p for p in before.keys() | after.keys() if before.get(p)!=after.get(p)}
    result['source_changes']=sorted(changed)
    assert changed=={'currency.py'} and review['status']=='succeeded','Studio fixture did not complete within the exact scope'
    phase_reviews=[phase for phase in review['phases'] if phase['name']=='review']
    assert phase_reviews and phase_reviews[-1]['session_id'], 'Missing independent review session'
    developer_sessions={phase.get('session_id') for job in completed for phase in job['phases'] if phase.get('name') in {'ai','implement'}}
    assert developer_sessions - {None} and phase_reviews[-1]['session_id'] not in developer_sessions
    # The normal session reports prose. Check only the final assistant item.
    final_messages=[]
    for line in review['output'].splitlines():
        try:
            event=json.loads(line)
        except ValueError:
            continue
        if isinstance(event,dict) and event.get('type')=='item.completed' and isinstance(event.get('item'),dict) and event['item'].get('type')=='agent_message':
            final_messages.append(event['item'].get('text',''))
    assert final_messages and review_accepted(final_messages[-1]), 'Independent review acceptance marker unavailable'
    result.update(status='PASS_STUDIO_ARM',quality='PASS_FIXTURE',pipeline_completion='PASS_FIXTURE')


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
    if args.arm in {'A','C'}:
        result=dict(status='PREFLIGHT_ONLY',arm=args.arm,fixture=str(root),base_sha=git_info(root)['log'][0]['hash'],
                    source_fingerprint_before=source_fingerprint(app),quality='NOT_TESTED',observer_events=events)
        try:
            if args.execute:
                await studio_arm(runner,hierarchy,store,app,args.arm,root,before,result)
        except Exception as error:
            result.update(status='BLOCKED',error=runner.clean(str(error),app['id']))
        return await finish(args,store,runner,hierarchy,app,result,events)
    configured=hierarchy.configure(app,dict(version=0,mode='PROJECT_NATIVE',adapter_id=detection['adapter_id'],
        contract_digest=detection['contract_digest'],role_mapping={},confirmed=True))
    goal='Read currency.py in this isolated fixture only. Describe its current missing behavior in three short lines. Do not modify any source, test, document, configuration or Git state. Do not delegate. Do not call any paid API.'
    if args.workflow=='develop':
        goal=DEVELOP_GOAL
    parent={}
    if args.arm=='D':
        binding=dict(base_sha=git_info(root)['log'][0]['hash'],source_fingerprint=source_fingerprint(app))
        master=hierarchy.reserve_master(app,goal,['currency.py'],binding)
        parent=dict(parent_task_id=master['id'])
    task=hierarchy.submit(app,dict(goal=goal,workflow=args.workflow,difficulty='LOW',expected_paths=['currency.py'],confirmed=True,**parent))
    assert task['status']=='BLOCKED' and task['job_id'] is None
    result=dict(status='PREFLIGHT_ONLY',arm=args.arm,fixture=str(root),app_id=app['id'],task_id=task['id'],**parent,
        base_sha=task['base_sha'],contract_digest=task['contract_digest'],model_policy='native_inherited_no_fallback',
        source_fingerprint_before=source_fingerprint(app),billing='ChatGPT login; no API keys passed',
        execution_budget=dict(max_stage_runs=2 if args.workflow=='develop' else 1,max_seconds_per_stage=120,max_rework=0,max_fallback=0),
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
            stage_ok=job['status']=='succeeded' and synced.get('native_status')=='REVIEW' and synced['status']=='NEEDS_REVIEW' and not synced.get('conflicts')
            if stage_ok and args.workflow=='develop':
                result['native_operator_observations']=[]
                synced=await native_pm_develop(runner,hierarchy,app,synced,root,before,result['native_operator_observations'])
            metrics=UsageLedger(store).collect(app_id=app['id'])
            passed=synced['status']=='COMPLETED' and synced['verification']['complete'] if args.workflow=='develop' else stage_ok
            after=source_files(root)
            changed={p for p in before.keys() | after.keys() if before.get(p)!=after.get(p)}
            result.update(status=('PASS_NATIVE_DEVELOP' if args.workflow=='develop' else 'PASS_CURRENT_STAGE') if passed else 'BLOCKED',
                job={key:job.get(key) for key in ('id','status','exit_code','error','phases','changed_files','output')},
                task={key:synced.get(key) for key in ('id','status','native_status','stop_reason','verification','usage_coverage')},
                metrics=metrics,source_files_unchanged=not changed,source_changes=sorted(changed),
                pipeline_completion=synced['status'] if args.workflow=='develop' else 'NOT_TESTED: inspect workflow stops at REVIEW')
            assert changed <= ({'currency.py'} if args.workflow=='develop' else set()),'Unexpected fixture source change'
            if parent:
                master=hierarchy.task(app,parent['parent_task_id'])
                result['master_status']=master['status']
                if passed:
                    assert master['status']=='COMPLETED'
            result['quality']='PASS_FIXTURE' if passed and args.workflow=='develop' else 'NOT_TESTED'
    except Exception as error:
        result.update(status='BLOCKED',error=runner.clean(str(error),app['id']))
    return await finish(args,store,runner,hierarchy,app,result,events)


async def finish(args,store,runner,hierarchy,app,result,events):
    hierarchy.trusted_execution={}
    await runner.close()
    app=store.get('apps',app['id'])
    app['settings']['permissions']={key:False for key in app['settings']['permissions']}
    store.put('apps',app)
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
    parser.add_argument('--workflow', choices=['inspect','develop'], default='inspect')
    parser.add_argument('--arm', choices=['A','B','C','D'])
    parser.add_argument('--output',default='hierarchy-native-observed.json')
    return asyncio.run(verify(parser.parse_args()))


if __name__=='__main__':
    raise SystemExit(main())
