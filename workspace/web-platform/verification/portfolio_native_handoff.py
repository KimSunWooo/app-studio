"""Operator harness for the separately approved Portfolio shop task.

Run the write-capable stages inside the disposable mount/PID namespace.
The native operator advances a stage only after real, saved evidence.
"""
import argparse
import asyncio
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import time

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.adapters import AdapterRegistry, bounded_read, names
from backend.hierarchy import Hierarchy
from backend.projects import file_snapshot, git_info, register, source_fingerprint
from backend.runner import Runner
from backend.security import Auth
from backend.store import Store
from backend.usage_ledger import UsageLedger

CASE = ROOT / 'data/portfolio-intake-6fe9b3e'
WORKSPACE = CASE / 'workspace'
STATE_DIR = CASE / 'native-db'
RESULT = CASE / 'portfolio-native-observations.json'
SCOPE = ['frontend/src/app/shop/page.tsx', 'frontend/e2e/product-network.spec.ts']
BASE = '6fe9b3eec965aebc51817acf30f335a7baa3e4a3'
GOAL = (
    '사용자가 정확히 허용한 /shop 검색어 및 카테고리 URL 저장·복원 업무다. '
    'frontend/src/app/shop/page.tsx와 frontend/e2e/product-network.spec.ts(신규 사례 추가만)만 변경할 수 있다. '
    '직접 연 URL·새로고침·뒤로가기에서 category/search와 컨트롤이 복원되고 기존 /api/products 요청에 반영되어야 한다. '
    '검색 제출 전에는 URL을 갱신하지 않고 빈 검색 및 잘못된 category는 기본값 처리한다. '
    '동시 요청의 기존 경합 보호와 오류·빈 결과를 유지한다. 정렬·다른 화면·API·DB·운영·Git은 제외다. '
    '새 Playwright 사례 제목에 shop URL filters를 포함하고 읽기 전용 실제 GET 요청만 사용한다. '
    '기존 테스트와 실행 정책을 유지하고 추가 의존성 없이 구현한다. '
    'Inspector와 Reviewer는 읽기만 수행한다. PM이 별도로 타입 검사, 단위 테스트 및 실제 브라우저를 실행한다. '
    'Reviewer는 검증된 소스·테스트에 문제 없을 때만 최종 문장의 마지막 줄에 STUDIO_PORTFOLIO_REVIEW_PASS를 쓴다. '
    '각 역할의 최종 작업 결과는 한국어 자연어로 설명한다.'
)


def isolated():
    return Path('/proc/1/comm').read_text().strip() == 'bwrap' and not Path('/home/sw/DevSpace/portfolio').exists()


def observer(app, task):
    inaccessible = False
    owned = False
    for process in psutil.process_iter(['uids', 'cwd', 'status']):
        info = process.info
        if not info['uids'] or info['uids'].real != os.getuid() or info['status'] == psutil.STATUS_ZOMBIE:
            continue
        cwd = info.get('cwd')
        if not cwd:
            inaccessible = True
        elif Path(cwd).is_relative_to(WORKSPACE):
            owned = True
    leases = names(WORKSPACE, 'tmp/orchestration-runs/active', '.json')
    return {'external_sessions': 'UNKNOWN' if inaccessible or not isolated() else 'CLEAR',
            'native_leases': 'UNKNOWN' if leases else 'CLEAR',
            'processes': 'UNKNOWN' if owned or inaccessible else 'CLEAR'}


async def manage(stage):
    if not isolated():
        raise RuntimeError('Exclusive PID/mount namespace is required')
    store = Store(STATE_DIR)
    runner = Runner(store, Auth(store))
    hierarchy = Hierarchy(store, runner, registry=AdapterRegistry(), observer=observer)
    runner.hierarchy = hierarchy
    saved = json.loads(RESULT.read_text()) if RESULT.exists() else {'observations': []}
    if RESULT.exists() and stage == 'develop':
        raise RuntimeError('Existing attempt must be inspected before any retry')
    results = saved['observations']
    try:
        app = store.get('apps', saved['app_id']) if 'app_id' in saved else register(
            store, dict(name='Portfolio Native 격리 검증', path=str(WORKSPACE), kind='web'))
        app['settings'].update(permissions={key:key in {'edit','execute','ai'} for key in app['settings']['permissions']},
            isolation='trusted', orchestration_opt_in=True, timeout_seconds=150)
        store.put('apps',app)
        adapter = hierarchy.registry.get('portfolio-cli-v1')
        detect = adapter.detect(WORKSPACE)
        git = git_info(WORKSPACE)
        assert git['log'][0]['hash'] == BASE and detect['detected']
        if stage == 'develop':
            assert not git['changed_files']
            config = hierarchy.configure(app, dict(version=0,mode='PROJECT_NATIVE',adapter_id=adapter.id,
                contract_digest=detect['contract_digest'],role_mapping={},confirmed=True))['config']
            master = hierarchy.reserve_master(app, GOAL, SCOPE,
                dict(base_sha=BASE,source_fingerprint=source_fingerprint(app)))
            task = hierarchy.submit(app,dict(goal=GOAL,workflow='bugfix',difficulty='MEDIUM',
                expected_paths=SCOPE,parent_task_id=master['id'],confirmed=True))
            assert task['status']=='BLOCKED' and task['job_id'] is None
            saved.update(app_id=app['id'],task_id=task['id'],master_id=master['id'],native_id=task['native_task_id'],
                base_sha=BASE,scope=SCOPE,operator_approval='사용자 +승인',contract_digest=config['contract_digest'])
            RESULT.write_text(json.dumps(saved,ensure_ascii=False,indent=2)+'\n')
            await runner.start()
            hierarchy.trusted_execution={'enabled':True,'grants':{app['id']:dict(execute=True,metadata_write=True,
                authority='native_cli_pinned',task_id=task['id'],contract_digest=task['contract_digest'],config_version=config['version'])}}
            submitted=await hierarchy.action(app,task['id'],'resume')
            deadline=time.monotonic()+180
            while time.monotonic()<deadline:
                job = store.get('jobs', submitted['job_id'])
                if job['status'] not in {'queued','running'}:
                    break
                await asyncio.sleep(.25)
            results.append(dict(step='studio_inspector',status=job['status'],exit_code=job['exit_code'],error=job.get('error')))
            synced=await hierarchy.action(app,task['id'],'sync')
            assert job['status']=='succeeded' and synced['status']=='NEEDS_REVIEW',synced.get('stop_reason')
        else:
            task=hierarchy.task(app,saved['task_id'])
            assert detect['contract_digest']==task['contract_digest'] and hierarchy.current_binding(app,task)
        native_id=task['native_task_id']
        artifacts=Path('tmp/orchestration-artifacts')/native_id/'operator'
        (WORKSPACE/artifacts).mkdir(parents=True,exist_ok=True)
        cli=[sys.executable,adapter.cli]

        async def command(argv,label,timeout=160):
            process=await asyncio.create_subprocess_exec(*argv,cwd=WORKSPACE,env=runner.environment(app['id']),
                stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.STDOUT,start_new_session=True)
            try:
                output,_=await asyncio.wait_for(process.communicate(),timeout)
            finally:
                if process.returncode is None:
                    await runner.kill(process)
            results.append(dict(step=label,exit_code=process.returncode))
            if process.returncode:
                results[-1]['diagnostic']=runner.clean(output.decode(errors='replace')[-1200:],app['id'])
                raise RuntimeError(label+' failed')
            return output

        def current_source_guard(allowed):
            snapshot,_,truncated=file_snapshot(WORKSPACE)
            assert not truncated
            delta=sorted(p for p in snapshot.keys() | task['source_baseline'].keys()
                if snapshot.get(p)!=task['source_baseline'].get(p)
                and p!=adapter.task_dir+'/'+native_id+'.json'
                and not p.startswith(('tmp/orchestration-runs/'+native_id+'/', 'tmp/orchestration-artifacts/'+native_id+'/'))
                and not (p in adapter.lock_paths(task) and snapshot.get(p)==hashlib.sha256(b'').hexdigest()))
            assert set(delta)<=set(allowed),(delta,allowed)
            return delta

        async def accept(role, checks):
            record=adapter.status(WORKSPACE,native_id)
            phase=record['stages'][record['stage_index']]
            assert record['status']=='REVIEW' and phase['role']==role and phase['session']
            attempt=phase['attempts'][-1]
            assert attempt['exit_code']==0 and attempt['telemetry']['stream_complete'] is True
            if role=='reviewer':
                report=json.loads(bounded_read(WORKSPACE,attempt['evidence']))
                assert report['output'].strip().splitlines()[-1]=='STUDIO_PORTFOLIO_REVIEW_PASS'
                assert phase['session']!=record['stages'][1]['session']
            await command([*cli,'task','result',native_id,'--status','PASS','--command',checks['command'],
                '--exit-code','0','--evidence',checks['path'],'--evidence',attempt['evidence'],
                '--session',phase['session'],'--summary',checks['summary']],role+'_result',20)
            await command([*cli,'task','next',native_id],role+'_next',20)

        def check_owner():
            assert all(value=='CLEAR' for value in observer(app,task).values())
            assert git_info(WORKSPACE)['log'][0]['hash']==BASE and adapter.detect(WORKSPACE)['contract_digest']==task['contract_digest']

        if stage=='develop':
            check_owner()
            assert current_source_guard([])==[]
            argv=['git','diff','--exit-code','HEAD','--',*SCOPE]
            await command(argv,'inspection_preserved_source',20)
            state=adapter.status(WORKSPACE,native_id)
            attempt=state['stages'][0]['attempts'][-1]
            await accept('inspector',dict(command=shlex.join(argv),path=attempt['evidence'],summary='실제 Inspector 실행 및 지정 소스 보존 확인'))
            check_owner()
            await command(adapter.run(task),'developer_native_run')
            saved['source_changes']=current_source_guard(SCOPE)
            assert set(saved['source_changes'])==set(SCOPE)
            saved['status']='DEVELOPER_REVIEW_PENDING_TESTS'
        else:
            assert current_source_guard(SCOPE)==sorted(SCOPE)
            checks=json.loads((CASE/'shop-acceptance.json').read_text())
            def scope_hashes():
                return {path:hashlib.sha256(bounded_read(WORKSPACE,path)).hexdigest() for path in SCOPE}
            assert checks['status']=='PASS' and checks['source_hashes']==scope_hashes()
            evidence=artifacts/'shop-acceptance.json'
            shutil.copyfile(CASE/'shop-acceptance.json',WORKSPACE/evidence)
            validation=dict(command=checks['command'],path=str(evidence),summary='실제 타입·단위·브라우저 검증과 허용 파일 경계 확인')
            check_owner()
            record=adapter.status(WORKSPACE,native_id)
            if record['status']=='BLOCKED':
                assert not record.get('running')
                synced=await hierarchy.action(app,task['id'],'sync')
                saved.update(task_status=synced['status'],native_status=synced['native_status'],
                    task_verification=synced['verification'],master_status=hierarchy.task(app,saved['master_id'])['status'],
                    metrics=UsageLedger(store).collect(app_id=app['id'])['summary'])
                raise RuntimeError('Native developer is blocked; the project CLI cannot advance that stage')
            await accept('developer',validation)
            check_owner()
            await command(adapter.run(task),'reviewer_native_run')
            assert current_source_guard(SCOPE)==sorted(SCOPE)
            assert checks['source_hashes']==scope_hashes()
            await accept('reviewer',validation)
            saved['status']='SYNC_PENDING'
        synced=await hierarchy.action(app,task['id'],'sync')
        saved.update(task_status=synced['status'],native_status=synced.get('native_status'),
            task_verification=synced.get('verification'),master_status=hierarchy.task(app,saved['master_id'])['status'],
            metrics=UsageLedger(store).collect(app_id=app['id'])['summary'])
        if stage=='review':
            assert synced['status']=='COMPLETED' and saved['master_status']=='COMPLETED',synced.get('stop_reason')
            saved['status']='PASS'
    except Exception as error:
        saved.update(status='BLOCKED',error=runner.clean(str(error),saved.get('app_id')))
    finally:
        hierarchy.trusted_execution={}
        await runner.close()
        if saved.get('app_id'):
            app=store.get('apps',saved['app_id'])
            app['settings']['permissions']={key:False for key in app['settings']['permissions']}
            store.put('apps',app)
        saved['active_jobs']=sum(job['status'] in {'queued','running'} for job in store.items('jobs'))
        RESULT.write_text(json.dumps(saved,ensure_ascii=False,indent=2)+'\n')
        store.db.close()
    print(json.dumps({k:saved.get(k) for k in ('status','task_status','master_status','error','active_jobs')},ensure_ascii=False))
    return int(saved['status']=='BLOCKED')


async def independent_review():
    if not isolated():
        raise RuntimeError('Exclusive PID/mount namespace is required')
    workspace=CASE/'review-workspace'
    checks=json.loads((CASE/'shop-acceptance.json').read_text())
    output_path=CASE/'portfolio-native-independent-review.json'
    if checks['status']!='PASS' or output_path.exists():
        raise RuntimeError('Independent review requires a validated source snapshot and a fresh run')
    adapter=AdapterRegistry().get('portfolio-cli-v1')
    assert adapter.detect(workspace)['detected'] and git_info(workspace)['log'][0]['hash']==BASE
    before,_,truncated=file_snapshot(workspace)
    assert not truncated and {path:before[path] for path in SCOPE}==checks['source_hashes']
    review_id='studio-shop-independent-review'
    cli=[sys.executable,adapter.cli]
    evidence=Path('tmp/orchestration-artifacts')/review_id/'acceptance.json'
    (workspace/evidence.parent).mkdir(parents=True,exist_ok=True)
    shutil.copyfile(CASE/'shop-acceptance.json',workspace/evidence)
    report={'status':'BLOCKED','base_sha':BASE,'source_hashes':checks['source_hashes'],'steps':[]}

    async def invoke(step,argv):
        process=await asyncio.create_subprocess_exec(*argv,cwd=workspace,
            stdout=asyncio.subprocess.PIPE,stderr=asyncio.subprocess.STDOUT)
        await process.communicate()
        report['steps'].append({'step':step,'exit_code':process.returncode})
        if process.returncode:
            raise RuntimeError(step+' failed')

    try:
        goal=GOAL+' 독립 검수에서는 현재 두 파일의 Git diff와 제공된 실제 테스트 근거를 읽기 전용으로 대조한다.'
        await invoke('init',[*cli,'task','init',review_id,'--workflow','review','--difficulty','MEDIUM',
            '--request',goal,'--approval','사용자 +승인','--evidence',str(evidence),*sum((['--files',p] for p in SCOPE),[])])
        await invoke('review',[*cli,'run',review_id,'--execute','--cwd','.'])
        record=adapter.status(workspace,review_id)
        stage=record['stages'][0]
        attempt=stage['attempts'][-1]
        body=json.loads(bounded_read(workspace,attempt['evidence']))
        assert record['status']=='REVIEW' and stage['role']=='reviewer' and stage['session']
        assert attempt['exit_code']==0 and attempt['telemetry']['stream_complete']
        report['review_output']=body['output']
        assert body['output'].strip().splitlines()[-1]=='STUDIO_PORTFOLIO_REVIEW_PASS'
        await invoke('result',[*cli,'task','result',review_id,'--status','PASS','--command',checks['command'],
            '--exit-code','0','--evidence',str(evidence),'--evidence',attempt['evidence'],'--session',stage['session'],
            '--summary','격리 복사본의 소스 해시와 PM 테스트 결과를 별도 Native Reviewer가 독립 검수'])
        await invoke('next',[*cli,'task','next',review_id])
        assert adapter.status(workspace,review_id)['status']=='COMPLETED'
        after,_,truncated=file_snapshot(workspace)
        assert not truncated and {path:after[path] for path in SCOPE}==checks['source_hashes']
        assert all(before[p]==after.get(p) for p in before)
        report['status']='PASS'
        report['telemetry']=attempt['telemetry']
    except Exception as error:
        report['reason']=str(error)
    finally:
        output_path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({key:report.get(key) for key in ('status','reason','steps')},ensure_ascii=False))
    return int(report['status']!='PASS')


def launch(stage):
    codex=Path(shutil.which('codex')).parent.parent
    home='/tmp/studio-home'
    auth=Path.home()/'.codex/auth.json'
    assert not WORKSPACE.is_symlink() and WORKSPACE.resolve()==WORKSPACE and auth.is_file() and not auth.is_symlink()
    command=['bwrap','--die-with-parent','--new-session','--unshare-pid','--unshare-ipc','--unshare-uts',
        '--clearenv','--proc','/proc','--dev','/dev','--tmpfs','/tmp','--ro-bind','/usr','/usr',
        '--symlink','usr/bin','/bin','--symlink','usr/lib','/lib','--symlink','usr/lib64','/lib64',
        '--dir',home,'--dir',home+'/.codex','--ro-bind',str(auth),home+'/.codex/auth.json']
    readonly=[codex, ROOT/'.venv',ROOT/'backend',ROOT/'verification', ROOT.parents[1]/'.codex/agents',Path('/etc/ssl/certs')]
    readonly.extend(Path('/etc')/name for name in ('passwd','group','nsswitch.conf','hosts','resolv.conf','ld.so.cache'))
    for path in readonly:
        command += ['--ro-bind',str(path.resolve()),str(path)]
    command += ['--bind',str(CASE),str(CASE),'--setenv','PATH',str(codex/'bin')+':/usr/local/bin:/usr/bin:/bin',
        '--setenv','HOME',home,'--setenv','USER','sw','--setenv','LANG','C.UTF-8',
        '--setenv','PYTHONDONTWRITEBYTECODE','1','--chdir',str(ROOT),'--',
        str(ROOT/'.venv/bin/python'),str(Path(__file__).resolve()),stage,'--inside']
    with (CASE/'native.lock').open('a') as lease:
        fcntl.flock(lease.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        return subprocess.run(command,timeout=400,check=False).returncode


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['develop','review','review-independent'])
    parser.add_argument('--inside',action='store_true')
    args=parser.parse_args()
    if args.inside:
        sys.exit(asyncio.run(independent_review() if args.stage=='review-independent' else manage(args.stage)))
    sys.exit(launch(args.stage))
