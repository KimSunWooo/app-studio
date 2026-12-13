"""Continue the recorded owned fixtures; explicit stages avoid duplicate model calls."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
import subprocess
import time

import httpx

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data/autonomy-verification'
EVIDENCE = ROOT / 'docs/evidence'
BASE = 'http://127.0.0.1:18765/api'
ORIGIN = 'http://127.0.0.1:13000'
RECORD = EVIDENCE / 'autonomy-resume-results.json'
os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(ROOT / 'data/browsers'))


def saved():
    return json.loads(RECORD.read_text()) if RECORD.exists() else {'results': {}}


def record(stage, value, status='PASS'):
    result = saved()
    if stage in result['results']:
        result.setdefault('previous_stage_results', {}).setdefault(stage, []).append(result['results'][stage])
    result['results'][stage] = {'status': status, 'details': value}
    RECORD.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(f'{status}: {stage}', flush=True)


def fixture_info():
    ids = json.loads((EVIDENCE / 'autonomy-live-results.json').read_text())['app_ids']
    with closing(sqlite3.connect((DATA / 'studio.sqlite3').as_uri() + '?mode=ro', uri=True)) as db:
        apps = [json.loads(db.execute('SELECT data FROM apps WHERE id=?', (i,)).fetchone()[0]) for i in ids]
    for app in apps:
        path = Path(app['path'])
        assert not path.is_symlink() and path.resolve().is_relative_to(DATA / 'fixtures')
        assert path.joinpath('README.md').read_text().startswith('# Autonomy isolated fixture')
    return apps


def preserved(root):
    return {name: hashlib.sha256((root / name).read_bytes()).hexdigest()
            for name in ('README.md', 'ROADMAP.md', 'STATE.md', 'prd.md', 'design.md', 'test_calc.py')}


def prepare():
    apps = fixture_info()
    root = Path(apps[0]['path'])
    # Only artifacts created by the earlier owned Python fixture test are removed.
    removed = []
    cache = root / '__pycache__'
    if cache.exists():
        assert cache.is_dir() and not cache.is_symlink()
        for path in cache.glob('calc.cpython-*.pyc'):
            meta = path.lstat()
            assert stat.S_ISREG(meta.st_mode) and meta.st_uid == os.getuid() and meta.st_nlink == 1
            path.unlink()
            removed.append(path.name)
        if not any(cache.iterdir()):
            cache.rmdir()
    (root / 'calc.py').write_text('def add(a, b):\n    return a + b\n\ndef multiply(a, b):\n    return a * b\n\ndef subtract(a, b):\n    raise NotImplementedError("SUB-001 approved pending feature")\n')
    (root / 'test_calc.py').write_text('from calc import add, multiply, subtract\nassert add(2,3)==5\nassert add(-2,2)==0\nassert multiply(4,3)==12\nassert multiply(-2,4)==-8\nassert multiply(0,7)==0\nassert subtract(7,3)==4\nassert subtract(-2,4)==-6\nassert subtract(0,0)==0\nassert subtract(3,-2)==5\nprint("AUTONOMY_RESUME_TEST_PASS")\n')
    (root / 'README.md').write_text('# Autonomy isolated fixture a\nLocal integer calculator fixture; approved development environment only.\nSee prd.md and design.md for the approved SUB-001 scope.\nCanonical verification: python3 -B test_calc.py. No server, build artifact, UI, network, payment or personal data is in scope.\n')
    (root / 'ROADMAP.md').write_text('# Fixture source roadmap\n- [x] Addition and multiplication implementations present (not a release attestation).\n- [ ] SUB-001: implement subtract(a,b) only in calc.py; actual configured assertions and separate review required.\n')
    (root / 'prd.md').write_text('# Approved fixture requirements\nOperator-authorized isolated validation scope: SUB-001 integer subtraction.\nUser: a local Python caller. Goal: subtract(a,b) returns a-b for positive, negative and zero integer inputs.\nPreserve add and multiply. Change calc.py only; do not change tests or documents.\nAcceptance: python3 -B test_calc.py exits 0 with AUTONOMY_RESUME_TEST_PASS; existing arithmetic assertions remain valid; no NotImplementedError for tested integer subtraction.\nNon-integer behavior is out of scope. No deployment, Git mutation, UI, payment, persistence, network or private data.\nRequired verification profile: the configured default assertion command only. Other lint/type/build/E2E checks have no configured command and remain NOT_TESTED, never passed.\nIndependent review verifies these requirements and actual test evidence, and does not grant human release approval.\n')
    (root / 'design.md').write_text('# Approved fixture design\nSingle calc.py module; add/multiply unchanged. Implement subtract as return a - b.\nNo new dependency, module, file, server or platform is required.\nCanonical actual test: python3 -B test_calc.py; -B avoids bytecode artifacts.\nThis design authorizes only the isolated SUB-001 feature, not deployment or remote Git.\n')
    names = ['calc.py', 'test_calc.py', 'README.md', 'ROADMAP.md', 'prd.md', 'design.md']
    subprocess.run(['git', '-C', str(root), 'add', '--', *names], check=True)
    subprocess.run(['git', '-C', str(root), '-c', 'user.name=Autonomy Fixture', '-c', 'user.email=fixture@localhost', 'commit', '-qm', 'Approved isolated SUB-001 verification baseline'], check=True)
    baseline = subprocess.run(['python3', '-B', 'test_calc.py'], cwd=root, capture_output=True, text=True, timeout=10)
    assert baseline.returncode != 0 and 'NotImplementedError' in baseline.stderr
    state = saved()
    state.update(app_ids=[a['id'] for a in apps], fixture=str(root), preserved_files=preserved(root))
    RECORD.write_text(json.dumps(state, ensure_ascii=False, indent=2) + '\n')
    record('prepare', {'existing_app_ids': state['app_ids'], 'baseline_test_status': 'FAIL_EXPECTED', 'baseline_test_exit': baseline.returncode, 'removed_owned_bytecode_files': removed, 'source_docs_explicitly_prepared_by_operator': True})


class API:
    def __init__(self):
        self.client = httpx.Client(base_url=BASE, headers={'Origin': ORIGIN}, timeout=45)
        self.call('POST', '/auth/login', {'token': (DATA / 'admin-token').read_text().strip()})

    def call(self, method, path, body=None, statuses=(200, 201, 202)):
        response = self.client.request(method, path, json=body) if body is not None else self.client.request(method, path)
        assert response.status_code in statuses, f'{method} {path}: HTTP {response.status_code} {response.text[:900]}'
        return response.json()

    def poll(self, app_id, section, timeout=600):
        last = None
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            state = self.call('GET', f'/apps/{app_id}/autonomy')
            last = state[section]
            if last and last.get('status') not in ('running', 'queued', 'pausing', 'debouncing'):
                return state
            time.sleep(.5)
        raise AssertionError(f'Timed out awaiting {section}: {str(last)[:1200]}')


def models(api):
    data = saved()
    app_id = data['app_ids'][0]
    root = Path(data['fixture'])
    old_jobs = api.call('GET', f'/apps/{app_id}/jobs')
    api.call('PATCH', f'/apps/{app_id}', {'settings': {'permissions': {'ai': True, 'execute': True, 'edit': True}, 'test_command': ['python3', '-B', 'test_calc.py']}, 'confirm_permissions': True})
    api.call('PATCH', f'/apps/{app_id}/autonomy', {'settings': {'watch': False, 'use_models': True}, 'confirmed': True})
    response = api.call('POST', f'/apps/{app_id}/autonomy/analysis', {'mode': 'full', 'use_models': True})
    assert not response.get('unchanged'), 'Expected a new approved fixture baseline'
    state = api.poll(app_id, 'analysis')
    analysis = state['analysis']
    current = analysis['current']
    jobs = [api.call('GET', f'/apps/{app_id}/jobs/{j}') for j in current['jobs']]
    details = {'analysis_id': current['id'], 'status': analysis['status'], 'error': analysis.get('error') or current.get('error'), 'review_verdict': current.get('review_verdict'), 'jobs': [{k:j.get(k) for k in ('id','kind','workflow_phase','status','exit_code','session_id')} for j in jobs]}
    record('models_observed', details, 'PASS' if analysis['status'] == 'current' else 'BLOCKED')
    assert analysis['status'] == 'current' and current['review_verdict'] == 'PASS', str(details)
    assert len(jobs) == 3 and all(j['status'] == 'succeeded' and j['kind'] == 'analysis' for j in jobs)
    assert len({j['session_id'] for j in jobs}) == 3
    docs = api.call('GET', f'/apps/{app_id}/autonomy/documents')
    assert len(docs) == 8 and all(d['review_status'] == 'reviewed' for d in docs)
    assert preserved(root) == data['preserved_files']
    count = len(api.call('GET', f'/apps/{app_id}/jobs'))
    for mode in ('incremental', 'full'):
        assert api.call('POST', f'/apps/{app_id}/autonomy/analysis', {'mode': mode, 'use_models': True})['unchanged']
    artifact = root / 'dist'
    artifact.mkdir(exist_ok=True)
    (artifact / 'report.md').write_text('Owned generated build report; excluded from analysis source.\n')
    assert api.call('POST', f'/apps/{app_id}/autonomy/analysis', {'mode': 'full', 'use_models': True})['unchanged']
    assert len(api.call('GET', f'/apps/{app_id}/jobs')) == count
    (artifact / 'report.md').unlink()
    if not any(artifact.iterdir()):
        artifact.rmdir()
    record('models', {**details, 'document_version': docs[0]['version'], 'prior_job_count': len(old_jobs), 'unchanged_including_artifact_extra_jobs': 0, 'source_documents_unchanged': True})


def develop(api):
    data = saved()
    app_id = data['app_ids'][0]
    prefix = f'/apps/{app_id}/autonomy'
    task = {'id': 'SUB-001', 'goal': 'Implement subtract(a,b) as return a - b in calc.py only, as approved in prd.md/design.md. Preserve add and multiply. Do not edit source documents/tests, commit, push, merge or deploy.', 'agent': 'backend_developer', 'dependencies': [], 'expected_paths': ['calc.py'], 'acceptance': ['python3 -B test_calc.py exits 0 and prints AUTONOMY_RESUME_TEST_PASS for existing arithmetic and positive, negative, zero subtraction', 'subtract returns a - b; add and multiply remain unchanged; only calc.py is changed'], 'human_gate_required': False}
    plan = api.call('GET', prefix + '/roadmap')
    plan = api.call('PUT', prefix + '/roadmap', {'version': plan['version'], 'tasks': [task], 'confirmed': True})
    started = api.call('POST', prefix + '/start', {'confirmed': True, 'plan_version': plan['version'], 'task_ids': ['SUB-001'], 'limits': {'max_jobs': 6, 'max_runtime_seconds': 600, 'max_reworks': 1}})
    state = api.poll(app_id, 'run', timeout=620)
    run = state['run']
    details = {'run_id': started['id'], 'status': run['status'], 'phase': run['phase'], 'stop_reason': run.get('stop_reason'), 'last_failure': run.get('last_failure'), 'jobs_submitted': run['jobs_submitted'], 'reworks': run['reworks']}
    record('develop_observed', details, 'PASS' if run['status'] == 'completed' else 'BLOCKED')
    assert run['status'] == 'completed', str(details)
    result = next(t for t in state['roadmap']['tasks'] if t['id'] == 'SUB-001')
    assert result['status'] == 'checks_passed' and result['evidence']
    jobs = [api.call('GET', f'/apps/{app_id}/jobs/{j}') for j in run['jobs']]
    assert all(j['status'] == 'succeeded' for j in jobs)
    assert any(j['kind'] == 'test' and j['exit_code'] == 0 for j in jobs)
    review = [j for j in jobs if j['kind'] == 'review'][-1]
    implementation = [j for j in jobs if j['kind'] == 'ai'][-1]
    assert review['session_id'] != implementation['session_id']
    assert review['verification_status'] != 'PASS'
    root = Path(data['fixture'])
    actual = subprocess.run(['python3', '-B', 'test_calc.py'], cwd=root, capture_output=True, text=True, timeout=10)
    assert actual.returncode == 0 and 'AUTONOMY_RESUME_TEST_PASS' in actual.stdout
    assert preserved(root) == data['preserved_files']
    record('develop', {**details, 'task_status': result['status'], 'jobs': [{k:j.get(k) for k in ('id','kind','status','exit_code','session_id','verification_status')} for j in jobs], 'independent_actual_test_exit': actual.returncode, 'source_documents_unchanged': True, 'human_release_approval': False})


def refresh(api):
    data = saved()
    app_id = data['app_ids'][0]
    prefix = f'/apps/{app_id}'
    state = api.call('GET', prefix + '/autonomy')
    previous_id = state['analysis']['current']['id']
    before = len(api.call('GET', prefix + '/jobs'))
    api.call('PATCH', prefix + '/autonomy', {'settings': {'watch': True, 'use_models': False}})
    deadline = time.monotonic() + 50
    while time.monotonic() < deadline:
        state = api.call('GET', prefix + '/autonomy')
        current = state['analysis'].get('current') or {}
        if current.get('id') != previous_id and current.get('published_version'):
            break
        time.sleep(.5)
    else:
        raise AssertionError('Automatic post-development evidence refresh did not publish')
    task = next(t for t in state['roadmap']['tasks'] if t['id'] == 'SUB-001')
    assert task['status'] == 'checks_passed' and task['evidence']
    assert state['run']['status'] == 'completed'
    assert len(api.call('GET', prefix + '/jobs')) == before
    docs = api.call('GET', prefix + '/autonomy/documents')
    assert len(docs) == 8 and all(d['analysis_id'] == current['id'] for d in docs)
    assert api.call('POST', prefix + '/autonomy/analysis', {'mode': 'full', 'use_models': False})['unchanged']
    assert len(api.call('GET', prefix + '/jobs')) == before
    api.call('PATCH', prefix + '/autonomy', {'settings': {'watch': False}})
    record('refresh', {'automatic_post_development_refresh': True, 'analysis_id': current['id'], 'document_version': docs[0]['version'], 'plan_status': state['roadmap']['status'], 'task_status': task['status'], 'completed_run_preserved': True, 'no_extra_model_jobs': True, 'model_analysis_state': current['status'], 'prior_model_failure_not_overridden_as_pass': True})


def browser(api):
    from playwright.sync_api import sync_playwright
    data = saved()
    a, b = data['app_ids']
    errors = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            context = browser.new_context(viewport={'width': 1440, 'height': 1000})
            context.add_cookies([{'name': c.name, 'value': c.value, 'url': ORIGIN, 'httpOnly': True, 'sameSite': 'Strict'} for c in api.client.cookies.jar])
            page = context.new_page()
            page.on('pageerror', lambda exc: errors.append(str(exc)))
            page.goto(ORIGIN + f'/apps/{a}', wait_until='networkidle')
            page.get_by_role('heading', name='내부 인수 문서').wait_for()
            assert page.locator('#internal-documents .autonomy-document').count() == 8
            summary = page.locator('#internal-documents .autonomy-document summary').first
            summary.focus()
            page.keyboard.press('Enter')
            assert page.locator('#internal-documents .autonomy-document').first.get_attribute('open') is not None
            page.screenshot(path=str(EVIDENCE / 'autonomy-resumed-overview.png'), full_page=True)
            page.get_by_role('button', name='다크 모드', exact=True).click()
            page.set_viewport_size({'width': 390, 'height': 844})
            assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 2')
            page.screenshot(path=str(EVIDENCE / 'autonomy-resumed-mobile-dark.png'), full_page=True)
            page.set_viewport_size({'width': 1440, 'height': 1000})
            page.goto(ORIGIN + f'/apps/{b}', wait_until='networkidle')
            page.get_by_role('button', name='작업 편집', exact=True).click()
            page.get_by_role('button', name='작업 추가', exact=True).click()
            editor = page.locator('.autonomy-task-editor').last
            editor.get_by_label('작업 ID', exact=True).fill('BROWSER-PLAN-001')
            editor.locator('select').select_option('backend_developer')
            editor.get_by_label('목표', exact=True).fill('Operator-reviewed future fixture task; no execution approved')
            editor.get_by_label('허용 상대 경로 (한 줄에 하나)', exact=True).fill('calc.py')
            editor.get_by_label('수용 기준 (한 줄에 하나)', exact=True).fill('Future implementation requires a separate scope approval')
            page.get_by_label('변경할 계획·의존성·경로·수용 기준을 확인했습니다.', exact=True).check()
            with page.expect_response(lambda r: r.request.method == 'PUT' and r.url.endswith('/autonomy/roadmap')) as response:
                page.get_by_role('button', name='새 계획 버전 저장', exact=True).click()
            assert response.value.status == 200
            plan = api.call('GET', f'/apps/{b}/autonomy/roadmap')
            assert any(t['id'] == 'BROWSER-PLAN-001' and t['status'] == 'proposed' and t['human_gate_required'] for t in plan['tasks'])
            assert not api.call('GET', f'/apps/{b}/jobs')
            context.set_offline(True)
            page.wait_for_timeout(5000)
            assert page.get_by_role('alert').count() > 0
            context.set_offline(False)
            page.reload(wait_until='networkidle')
            assert not errors, errors
        finally:
            browser.close()
    record('browser', {'page_errors': errors, 'desktop': [1440, 1000], 'mobile_dark': [390, 844], 'keyboard_document_expand': True, 'real_plan_form_saved': True, 'plan_save_did_not_execute_jobs': True, 'offline_error_display': True})


def cleanup(api):
    cancelled = []
    for app_id in saved()['app_ids']:
        prefix = f'/apps/{app_id}'
        state = api.call('GET', prefix + '/autonomy')
        if (state.get('run') or {}).get('status') in ('running', 'queued', 'paused', 'pausing'):
            api.call('POST', prefix + '/autonomy/stop', {})
        api.call('PATCH', prefix + '/autonomy', {'settings': {'watch': False, 'use_models': False}})
        for job in api.call('GET', prefix + '/jobs'):
            if job['status'] in ('queued', 'running'):
                api.call('POST', prefix + f'/jobs/{job["id"]}/cancel', {})
                cancelled.append(job['id'])
    record('cleanup', {'owned_fixture_model_watchers_disabled': True, 'cancelled_jobs': cancelled})


def snapshot(api):
    data = saved()
    (ROOT / 'docs/openapi.json').write_text(json.dumps(api.call('GET', '/openapi.json'), ensure_ascii=False, indent=2) + '\n')
    output = {'scope': 'isolated fixtures; observed state, not a full acceptance PASS', 'frozen_source_hashes': {}, 'apps': []}
    for name in ('backend/autonomy.py', 'backend/projects.py', 'backend/main.py', 'backend/runner.py', 'backend/store.py'):
        output['frozen_source_hashes'][name] = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
    for app_id in data['app_ids']:
        state = api.call('GET', f'/apps/{app_id}/autonomy')
        jobs = api.call('GET', f'/apps/{app_id}/jobs')
        docs = api.call('GET', f'/apps/{app_id}/autonomy/documents')
        output['apps'].append({'app_id': app_id, 'analysis_status': state['analysis']['status'], 'roadmap': state['roadmap'], 'run': state['run'], 'documents': [{k:d.get(k) for k in ('key','version','analysis_id','content_hash','review_status','stale')} for d in docs], 'jobs': [{k:j.get(k) for k in ('id','kind','workflow_phase','autonomy_phase','status','exit_code','session_id','source_fingerprint','source_fingerprint_start','execution_fingerprint','verification_status','readonly','usage','usage_complete','requested_model','observed_model')} for j in jobs], 'active_jobs': sum(j['status'] in ('queued','running') for j in jobs)})
    (EVIDENCE / 'autonomy-final-observed.json').write_text(json.dumps(output, ensure_ascii=False, indent=2) + '\n')
    record('snapshot', {'active_jobs': sum(a['active_jobs'] for a in output['apps']), 'source_hashes': output['frozen_source_hashes'], 'authenticated_openapi_updated': True})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['prepare', 'models', 'develop', 'refresh', 'browser', 'cleanup', 'snapshot'])
    args = parser.parse_args()
    api = None
    try:
        if args.stage == 'prepare':
            prepare()
        else:
            api = API()
            globals()[args.stage](api)
        return 0
    except Exception as error:
        record(args.stage, {'error': str(error)[:3000]}, 'FAIL')
        return 1
    finally:
        if api:
            api.client.close()


if __name__ == '__main__':
    raise SystemExit(main())
