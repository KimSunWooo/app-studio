"""Real isolated HTTP intake/change/model/automation checks; no mocked executor.

Requires run.py on 18765/13000 with data/autonomy-verification. --models enables
the already-authorized isolated Codex analysis. --automation enables a bounded
fixture-only code change. Both are explicit to avoid incidental model invocations.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import time
import traceback

import httpx

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(ROOT / 'data/browsers'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=ROOT / 'data/autonomy-verification')
    parser.add_argument('--backend-port', type=int, default=18765)
    parser.add_argument('--frontend-port', type=int, default=13000)
    parser.add_argument('--models', action='store_true')
    parser.add_argument('--automation', action='store_true')
    parser.add_argument('--browser', action='store_true')
    args = parser.parse_args()
    directory = args.data_dir.resolve()
    evidence = ROOT / 'docs/evidence/autonomy-live-results.json'
    results, apps, sources = [], [], {}
    stamp = str(time.time_ns())
    base = f'http://127.0.0.1:{args.backend_port}'
    origin = f'http://127.0.0.1:{args.frontend_port}'
    client = httpx.Client(base_url=base + '/api', headers={'Origin': origin}, timeout=45)

    def call(method, path, body=None, expected=(200, 201, 202)):
        response = client.request(method, path, json=body) if body is not None else client.request(method, path)
        assert response.status_code in expected, f'{method} {path}: {response.status_code} {response.text[:900]}'
        return response.json()

    def write():
        evidence.write_text(json.dumps({'results': results, 'app_ids': apps,
                                      'scope': 'isolated owned fixture; no operating source or remote writes'},
                                      ensure_ascii=False, indent=2))

    def record(name, action):
        started = time.monotonic()
        try:
            detail = action()
            results.append(dict(name=name, status='PASS', details=detail))
        except Exception as exc:
            results.append(dict(name=name, status='FAIL', details=str(exc)[:1800], traceback=traceback.format_exc()[-2400:]))
        results[-1]['duration_seconds'] = round(time.monotonic() - started, 2)
        write()
        print(f'{results[-1]["status"]}: {name}', flush=True)
        return results[-1]['status'] == 'PASS'

    def poll(app_id, predicate, timeout=40):
        deadline = time.monotonic() + timeout
        state = None
        while time.monotonic() < deadline:
            state = call('GET', f'/apps/{app_id}/autonomy')
            if predicate(state):
                return state
            time.sleep(.4)
        raise AssertionError(f'Timed out: {str(state)[:1600]}')

    call('POST', '/auth/login', {'token': (directory / 'admin-token').read_text().strip()})

    def registration():
        assert call('GET', '/runtime')['backend_port'] == args.backend_port
        for label in ('a', 'b'):
            root = directory / 'fixtures' / stamp / f'autonomy-{label}'
            root.mkdir(parents=True)
            (root / 'README.md').write_text(f'# Autonomy isolated fixture {label}\nPurpose: integer calculator.\n')
            (root / 'ROADMAP.md').write_text('- [x] Document fixture\n- [ ] Implement integer multiply in calc.py and verify test_calc.py\n')
            (root / 'STATE.md').write_text('Fixture operator document. Preserve verbatim.\n')
            (root / 'calc.py').write_text('def add(a, b):\n    return a + b\n\ndef multiply(a, b):\n    raise NotImplementedError("next approved task")\n')
            (root / 'test_calc.py').write_text('from calc import add, multiply\nassert add(2,3) == 5\nassert multiply(4,3) == 12\nassert multiply(-2,4) == -8\nassert multiply(0,7) == 0\nprint("AUTONOMY_TEST_PASS")\n')
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            subprocess.run(['git', '-C', str(root), 'add', '.'], check=True)
            subprocess.run(['git', '-C', str(root), '-c', 'user.name=Autonomy Fixture', '-c', 'user.email=fixture@localhost', 'commit', '-qm', 'Owned isolated intake fixture'], check=True)
            item = call('POST', '/apps', {'name': f'Autonomy {label.upper()} {stamp}', 'path': str(root)})
            apps.append(item['id'])
            sources[item['id']] = {'root': root, 'documents': {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in ('README.md', 'ROADMAP.md', 'STATE.md')}}
            state = poll(item['id'], lambda s: bool((s.get('analysis', {}).get('current') or {}).get('published_version')))
            docs = call('GET', f'/apps/{item["id"]}/autonomy/documents')
            assert len(docs) == 8, str(docs)[:700]
            assert {doc['key'] for doc in docs} == {'PROJECT_CONTEXT','ARCHITECTURE','CURRENT_STATE','ROADMAP','DEVELOPMENT_HISTORY','VERIFICATION','TECHNICAL_DEBT','NEXT_ACTION'}
            assert not call('GET', f'/apps/{item["id"]}/jobs')
        return {'app_ids': apps, 'documents_each': 8, 'automatic_model_jobs': 0, 'ports': [args.backend_port, args.frontend_port]}

    if not record('actual registration and internal evidence without model permission', registration):
        client.close()
        return 1
    a, b = apps

    def unchanged():
        before = call('GET', f'/apps/{a}/jobs')
        responses = [call('POST', f'/apps/{a}/autonomy/analysis', {'mode': mode, 'use_models': False}) for mode in ('incremental', 'full')]
        assert all(response.get('unchanged') for response in responses), str(responses)[:1300]
        assert call('GET', f'/apps/{a}/jobs') == before
        return {'unchanged': True, 'extra_model_jobs': 0}

    record('no-change incremental and full requests do not invoke models', unchanged)

    def runtime_connections():
        from websockets.sync.client import connect
        with httpx.Client(base_url=origin + '/api', headers={'Origin': origin}, timeout=8) as proxy:
            response = proxy.post('/auth/login', json={'token': (directory / 'admin-token').read_text().strip()})
            assert response.status_code == 200
            assert 'HttpOnly' in response.headers['set-cookie'] and 'SameSite=strict' in response.headers['set-cookie']
            runtime = proxy.get('/runtime').json()
            assert runtime['backend_port'] == args.backend_port
            assert proxy.get('/runtime', headers={'Origin': 'http://127.0.0.1:3000'}).status_code == 403
            started = time.monotonic()
            with proxy.stream('GET', f'/apps/{a}/events') as stream:
                assert stream.status_code == 200 and 'text/event-stream' in stream.headers['content-type']
                first_line = next(line for line in stream.iter_lines() if line)
                assert first_line.startswith(('id:', ': heartbeat')), first_line
                assert time.monotonic() - started < 5, 'SSE must stream before request completion'
            call('PATCH', f'/apps/{b}', {'settings': {'permissions': {'execute': True, 'terminal': True}}, 'confirm_permissions': True})
            cookie = '; '.join(f'{key}={value}' for key, value in proxy.cookies.items())
            with connect(f'ws://127.0.0.1:{runtime["backend_port"]}/api/apps/{b}/terminal', origin=origin, additional_headers={'Cookie': cookie}, open_timeout=8) as ws:
                ws.send(json.dumps({'type': 'input', 'data': 'echo STUDIO_PTY_CHECK_$((7+8))\r'}))
                output = ''
                deadline = time.monotonic() + 8
                while time.monotonic() < deadline and 'STUDIO_PTY_CHECK_15' not in output:
                    output += ws.recv(timeout=3)
                assert 'STUDIO_PTY_CHECK_15' in output
                ws.send(json.dumps({'type': 'input', 'data': 'exit\r'}))
        return {'runtime_backend_port': args.backend_port, 'proxy_cookie': 'HttpOnly SameSite=strict', 'old_origin_rejected': 403, 'real_sse_stream': True, 'real_pty_output': 'STUDIO_PTY_CHECK_15'}

    record('production runtime proxy cookie Origin SSE and real configured-port PTY', runtime_connections)

    def changes():
        root = sources[a]['root']
        before = call('GET', f'/apps/{a}/autonomy/analysis')
        old_id = before.get('current', {}).get('id')
        (root / 'feature.txt').write_text('External-tool file change, isolated fixture.\n')
        updated = poll(a, lambda s: s['analysis'].get('current', {}).get('id') != old_id and bool(s['analysis'].get('current', {}).get('published_version')), timeout=50)
        subprocess.run(['git', '-C', str(root), 'add', 'feature.txt'], check=True)
        subprocess.run(['git', '-C', str(root), '-c', 'user.name=Autonomy Fixture', '-c', 'user.email=fixture@localhost', 'commit', '-qm', 'Incremental fixture commit'], check=True)
        old_id = updated['analysis']['current']['id']
        committed = poll(a, lambda s: s['analysis'].get('current', {}).get('id') != old_id and bool(s['analysis'].get('current', {}).get('published_version')), timeout=50)
        assert call('GET', f'/apps/{b}/autonomy/analysis')['current']['id'] != committed['analysis']['current']['id']
        assert not call('GET', f'/apps/{a}/jobs')
        return {'external_file_refresh': True, 'git_commit_refresh': True, 'projects_isolated': True, 'model_jobs': 0}

    record('debounced external file and Git changes with two-project isolation', changes)

    if args.models:
        def models():
            call('PATCH', f'/apps/{a}', {'settings': {'permissions': {'ai': True}}, 'confirm_permissions': True})
            call('PATCH', f'/apps/{a}/autonomy', {'settings': {'use_models': True}, 'confirmed': True})
            call('POST', f'/apps/{a}/autonomy/analysis', {'mode': 'incremental', 'use_models': True})
            state = poll(a, lambda s: s['analysis'].get('current', {}).get('phase') in ('complete', 'completed') or s['analysis'].get('status') in ('current', 'blocked', 'failed', 'stale'), timeout=600)
            current = state['analysis']['current']
            jobs = call('GET', f'/apps/{a}/jobs')
            pipeline = [job for job in jobs if job['kind'] == 'analysis']
            assert len(pipeline) >= 3, str(state)[:1600]
            assert all(job['status'] == 'succeeded' for job in pipeline), str([(j['id'], j['status'], j.get('error')) for j in pipeline])
            assert current.get('review_verdict') in ('PASS', 'pass'), str(current)[:1600]
            count = len(jobs)
            response = call('POST', f'/apps/{a}/autonomy/analysis', {'mode': 'full', 'use_models': True})
            assert response['unchanged']
            time.sleep(2)
            assert len(call('GET', f'/apps/{a}/jobs')) == count
            return {'analysis_id': current['id'], 'jobs': [{'id': j['id'], 'role': j.get('agent'), 'status': j['status'], 'session_id': j.get('session_id')} for j in pipeline], 'review_verdict': current.get('review_verdict'), 'unchanged_extra_models': 0}
        record('actual existing Codex Inspector Architect separate Reviewer and no-op', models)

    if args.automation:
        def automation():
            call('PATCH', f'/apps/{a}', {'settings': {'permissions': {'ai': True, 'execute': True, 'edit': True}, 'test_command': ['python3', 'test_calc.py']}, 'confirm_permissions': True})
            plan = call('GET', f'/apps/{a}/autonomy/roadmap')
            task = {'id': 'fixture-multiply', 'goal': 'Implement multiply(a,b) in calc.py using integer multiplication. Preserve add. Change calc.py only. Do not alter tests/documents or Git state. Run the configured test.', 'agent': 'backend_developer', 'dependencies': [], 'expected_paths': ['calc.py'], 'acceptance': ['Configured python3 test_calc.py actually exits 0 for positive, negative and zero multiplication', 'multiply uses arithmetic multiplication, preserves add, and changes only calc.py'], 'status': 'pending', 'evidence': [], 'human_gate_required': False}
            approved = call('PUT', f'/apps/{a}/autonomy/roadmap', {'version': plan['version'], 'tasks': [task], 'confirmed': True})
            run = call('POST', f'/apps/{a}/autonomy/start', {'confirmed': True, 'plan_version': approved['version'], 'task_ids': [task['id']], 'limits': {'max_jobs': 8, 'max_runtime_seconds': 600, 'max_reworks': 1}})
            state = poll(a, lambda s: s.get('run', {}).get('status') not in ('running', 'queued', 'pausing'), timeout=650)
            actual = state['run']
            final_plan = call('GET', f'/apps/{a}/autonomy/roadmap')
            assert any(t['id'] == task['id'] and t['status'].lower() == 'checks_passed' for t in final_plan['tasks']), str(actual)[:1400]
            result = subprocess.run(['python3', 'test_calc.py'], cwd=sources[a]['root'], capture_output=True, text=True, timeout=10)
            assert result.returncode == 0 and 'AUTONOMY_TEST_PASS' in result.stdout
            return {'run_id': run['id'], 'status': actual['status'], 'jobs_submitted': actual.get('jobs_submitted'), 'test_exit_code': result.returncode, 'human_attestation_granted': False}
        record('approved bounded actual fixture development test and independent review', automation)

    def source_preserved():
        for app_id, source in sources.items():
            for name, original in source['documents'].items():
                assert hashlib.sha256((source['root'] / name).read_bytes()).hexdigest() == original, name
        return {'original_documents_unchanged': True}
    record('source documents never overwritten by intake or automation', source_preserved)

    if args.browser:
        def browser():
            from playwright.sync_api import sync_playwright
            errors = []
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True)
                context = browser.new_context(viewport={'width': 1440, 'height': 1000})
                cookies = [{'name': c.name, 'value': c.value, 'url': origin, 'httpOnly': True, 'sameSite': 'Strict'} for c in client.cookies.jar]
                context.add_cookies(cookies)
                page = context.new_page()
                page.on('pageerror', lambda exc: errors.append(str(exc)))
                page.goto(origin + f'/apps/{a}', wait_until='networkidle', timeout=60000)
                page.wait_for_timeout(1500)
                text = page.locator('body').inner_text()
                assert 'Autonomy A' in text
                assert '404' not in page.title()
                page.screenshot(path=str(ROOT / 'docs/evidence/autonomy-overview.png'), full_page=True)
                page.set_viewport_size({'width': 390, 'height': 844})
                page.wait_for_timeout(500)
                assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 2'), 'Mobile horizontal overflow'
                page.screenshot(path=str(ROOT / 'docs/evidence/autonomy-mobile.png'), full_page=True)
                assert not errors, str(errors)
                browser.close()
            return {'errors': errors, 'desktop': [1440, 1000], 'mobile': [390, 844], 'real_runtime_proxy': True}
        record('real authenticated browser configurable runtime overview and mobile', browser)
    def cleanup():
        cancelled = []
        for app_id in apps:
            state = call('GET', f'/apps/{app_id}/autonomy')
            if (state.get('run') or {}).get('status') in ('running', 'pausing', 'paused'):
                call('POST', f'/apps/{app_id}/autonomy/stop', {})
            call('PATCH', f'/apps/{app_id}/autonomy', {'settings': {'watch': False, 'use_models': False}})
            for job in call('GET', f'/apps/{app_id}/jobs'):
                if job['status'] in ('queued', 'running'):
                    call('POST', f'/apps/{app_id}/jobs/{job["id"]}/cancel', {})
                    cancelled.append(job['id'])
        return {'cancelled_fixture_jobs': cancelled, 'fixture_model_watchers_disabled': True}
    record('owned fixture jobs and model watchers cleaned', cleanup)
    client.close()
    return int(any(result['status'] == 'FAIL' for result in results))


if __name__ == '__main__':
    raise SystemExit(main())
