"""Real HTTP/browser/PTY/Codex checks. No API mocks. Requires the isolated live servers.

Run with .venv/bin/python verification/live_check.py --data-dir data/verification.
Use --ai for the separately recorded real Codex edit + review attempt.
"""
import argparse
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
    parser.add_argument('--data-dir', type=Path, default=ROOT / 'data/verification')
    parser.add_argument('--ai', action='store_true')
    parser.add_argument('--skip-browser', action='store_true')
    args = parser.parse_args()
    data = args.data_dir.resolve()
    evidence = ROOT / 'docs/evidence'
    evidence.mkdir(parents=True, exist_ok=True)
    results = []
    app_ids = []
    run_id = str(int(time.time()))
    token = (data / 'admin-token').read_text().strip()
    client = httpx.Client(base_url='http://127.0.0.1:8765', headers={'Origin': 'http://127.0.0.1:3000'}, timeout=30)

    def call(method, path, body=None, expected=200):
        response = client.request(method, '/api' + path, json=body) if body is not None else client.request(method, '/api' + path)
        assert response.status_code == expected, f'{method} {path}: HTTP {response.status_code}, {response.text[:700]}'
        return response.json() if response.content and 'json' in response.headers.get('content-type', '') else response

    def record(name, action):
        started = time.monotonic()
        try:
            details = action()
            item = dict(name=name, status='PASS', details=details)
        except Exception as error:
            item = dict(name=name, status='FAIL', details=str(error)[:2000], traceback=traceback.format_exc()[-3000:])
        item['duration_seconds'] = round(time.monotonic() - started, 2)
        results.append(item)
        print(f"{item['status']}: {name}", flush=True)
        (evidence / 'live-results.json').write_text(json.dumps(dict(results=results, app_ids=app_ids), ensure_ascii=False, indent=2))

    def wait_job(app_id, job, timeout=90):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            current = call('GET', f'/apps/{app_id}/jobs/{job["id"]}')
            if current['status'] not in ('queued', 'running'):
                return current
            time.sleep(.3)
        call('POST', f'/apps/{app_id}/jobs/{job["id"]}/cancel')
        raise AssertionError(f'Job timed out and was cancelled: {job["id"]}')

    call('POST', '/auth/login', {'token': token})

    def registration():
        for letter in ('a', 'b'):
            fixture = data / 'fixtures' / run_id / f'project-{letter}'
            fixture.mkdir(parents=True, exist_ok=True)
            (fixture / 'docs').mkdir(exist_ok=True)
            (fixture / 'README.md').write_text(f'# Live verification project {letter.upper()}\nReal isolated fixture; not an operating service.\n')
            (fixture / 'ROADMAP.md').write_text('- [x] Create isolated fixture\n- [ ] Add next feature\n')
            (fixture / 'calc.py').write_text('def add(a, b):\n    return a + b\n')
            (fixture / 'test_calc.py').write_text('from calc import add\nassert add(2, 3) == 5\nprint("TEST_EVIDENCE_PASS")\n')
            (fixture / 'build.py').write_text('from pathlib import Path\np=Path("dist");p.mkdir(exist_ok=True)\n(p/"index.html").write_text("<!doctype html><title>App Studio live fixture</title><h1>Actual preview fixture</h1><p>Built locally, served by a managed process.</p>")\nprint("BUILD_EVIDENCE_PASS")\n')
            (fixture / 'docs/prd.md').write_text('Approved isolated fixture: validate App Studio real file/AI/test/dev workflows.\n')
            (fixture / 'docs/design.md').write_text('Approved design: static local HTML and a calculator function.\n')
            subprocess.run(['git', 'init', '-q'], cwd=fixture, check=True)
            subprocess.run(['git', 'add', '.'], cwd=fixture, check=True)
            subprocess.run(['git', '-c', 'user.name=App Studio verification', '-c', 'user.email=verification@localhost', 'commit', '-qm', 'Isolated verification fixture'], cwd=fixture, check=True)
            app = call('POST', '/apps', {'name': f'Live Fixture {letter.upper()}', 'description': '실제 로컬 Git·테스트·프리뷰 검증용 격리 프로젝트', 'path': str(fixture)}, expected=201)
            app_ids.append(app['id'])
            assert not any(app['settings']['permissions'].values())
            assert app['path'] == str(fixture)
            assert (fixture / 'README.md').read_text().startswith('# Live verification')
            settings = app['settings']
            settings.update(test_command=['python3', 'test_calc.py'], build_command=['python3', 'build.py'], dev_command=['python3', '-m', 'http.server', '{port}', '--bind', '127.0.0.1'], artifact_path='dist')
            settings['permissions'] = {key: True for key in settings['permissions']}
            call('PATCH', f'/apps/{app["id"]}', {'settings': settings, 'confirm_permissions': True})
        assert len(call('GET', '/apps')) >= 2
        overview = call('GET', f'/apps/{app_ids[0]}/overview')
        assert overview['progress'] == 50
        return {'app_ids': app_ids, 'roadmap_progress': overview['progress'], 'source_moved': False}

    record('A/D: actual local Git registrations and evidence-based roadmap', registration)
    if len(app_ids) != 2:
        return 1
    a, b = app_ids

    def file_safety():
        opened = call('GET', f'/apps/{a}/file?path=README.md')
        saved = call('PUT', f'/apps/{a}/file', {'path': 'README.md', 'content': opened['content'] + '\nEdited through real file API.\n', 'etag': opened['etag']})
        assert saved['etag'] != opened['etag']
        call('PUT', f'/apps/{a}/file', {'path': 'README.md', 'content': 'stale overwrite', 'etag': opened['etag']}, expected=409)
        for path in ('../admin-token', '.env', '.git/config'):
            call('GET', f'/apps/{a}/file?path={path}', expected=403)
        link = data / 'fixtures' / run_id / 'project-a/escape-link'
        link.symlink_to(data / 'fixtures' / run_id / 'project-b/README.md')
        try:
            call('GET', f'/apps/{a}/file?path=escape-link', expected=403)
        finally:
            link.unlink()  # Only the exact disposable link created above, never its target.
        return {'stale_save': '409', 'traversal_secret_git_symlink': '403'}

    record('M4/M9: real edit, stale ETag and cross-project path rejection', file_safety)

    def test_build():
        jobs = []
        for app_id, kind in ((a, 'test'), (b, 'test'), (a, 'build')):
            current = wait_job(app_id, call('POST', f'/apps/{app_id}/jobs', {'kind': kind}, expected=202))
            jobs.append({key: current.get(key) for key in ('id', 'status', 'exit_code', 'output')})
            assert current['status'] == 'succeeded' and current['exit_code'] == 0, str(jobs[-1])
        call('GET', f'/apps/{b}/jobs/{jobs[0]["id"]}', expected=404)
        return {'jobs': jobs, 'cross_project_job': '404'}

    record('M3/M6: real isolated test/build subprocesses and project-scoped jobs', test_build)

    def preview():
        first = call('POST', f'/apps/{a}/preview/start')
        assert first['status'] == 'running' and first['port']
        url = first['url']
        assert httpx.get(url, timeout=10).status_code == 200
        app_b = call('GET', f'/apps/{b}')
        settings = app_b['settings']
        settings['port'] = first['port']
        call('PATCH', f'/apps/{b}', {'settings': settings})
        call('POST', f'/apps/{b}/preview/start', expected=409)
        settings['port'] = None
        call('PATCH', f'/apps/{b}', {'settings': settings})
        second = call('POST', f'/apps/{b}/preview/start')
        assert first['port'] != second['port']
        image = call('POST', f'/apps/{a}/thumbnail', {'environment': 'development'})
        thumbnail = call('GET', f'/apps/{a}/thumbnail')
        assert thumbnail.status_code == 200 and thumbnail.headers['content-type'].startswith('image/')
        call('POST', f'/apps/{b}/preview/stop')
        call('POST', f'/apps/{a}/preview/stop')
        restarted = call('POST', f'/apps/{a}/preview/start')
        assert restarted['status'] == 'running'
        call('POST', f'/apps/{a}/preview/stop')
        return {'ports': [first['port'], second['port']], 'collision': '409', 'capture': image, 'restart': restarted['status']}

    record('C/D: actual managed previews, port collision, capture and restart', preview)

    def terminal():
        from websockets.sync.client import connect
        cookie = '; '.join(f'{key}={value}' for key, value in client.cookies.items())
        chunks = ''
        with connect(f'ws://127.0.0.1:8765/api/apps/{a}/terminal', origin='http://127.0.0.1:3000', additional_headers={'Cookie': cookie}, open_timeout=10) as ws:
            ws.send(json.dumps({'type': 'input', 'data': "printf 'PTY_LIVE_OK\\n'\r"}))
            for _ in range(10):
                chunks += str(ws.recv(timeout=5))
                if 'PTY_LIVE_OK' in chunks:
                    break
        assert 'PTY_LIVE_OK' in chunks
        return {'actual_pty': True, 'output_marker': 'PTY_LIVE_OK'}

    record('M4: authenticated actual PTY execution and disconnect cleanup', terminal)

    def browser():
        from playwright.sync_api import sync_playwright
        errors = []
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            page = browser.new_page(viewport={'width': 1440, 'height': 1000})
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto('http://127.0.0.1:3000/apps', wait_until='networkidle')
            page.get_by_label('로컬 운영자 토큰').fill(token)
            page.get_by_role('button', name='App Studio 시작').click()
            page.get_by_role('heading', name='Applications').wait_for()
            page.get_by_role('link').filter(has_text='Live Fixture A').first.wait_for()
            page.screenshot(path=str(evidence / 'gallery-light.png'), full_page=True)
            page.get_by_role('button', name='다크 모드', exact=True).click()
            assert page.locator('html').get_attribute('data-theme') == 'dark'
            page.screenshot(path=str(evidence / 'gallery-dark.png'), full_page=True)
            page.get_by_role('link').filter(has_text='Live Fixture A').first.click()
            page.wait_for_url(f'**/apps/{a}')
            page.get_by_role('heading', name='Overview', exact=True).wait_for()
            page.screenshot(path=str(evidence / 'workspace.png'), full_page=True)
            for section in ('develop', 'code', 'terminal', 'preview', 'agents', 'git', 'tests', 'deploy', 'logs', 'usage', 'settings'):
                page.goto(f'http://127.0.0.1:3000/apps/{a}/{section}', wait_until='networkidle')
                assert page.locator('main').count(), section
            page.set_viewport_size({'width': 760, 'height': 900})
            page.goto('http://127.0.0.1:3000/apps', wait_until='networkidle')
            assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1')
            page.screenshot(path=str(evidence / 'gallery-responsive.png'), full_page=True)
            browser.close()
        assert not errors, str(errors)
        return {'page_errors': errors, 'routes_checked': 12, 'screenshots': ['gallery-light.png', 'gallery-dark.png', 'workspace.png', 'gallery-responsive.png']}

    if not args.skip_browser:
        record('A/M9: real browser login, gallery click, all workspace routes and responsive themes', browser)

    if args.ai:
        def ai():
            prompt = 'This is an explicitly approved isolated App Studio integration fixture. Add multiply(a,b) to calc.py returning a*b; preserve add. Run python3 test_calc.py and python3 -c "from calc import multiply; assert multiply(6,7)==42". Modify only calc.py. Do not delegate, deploy, contact network, or change any configuration. Report actual commands and results.'
            job = wait_job(a, call('POST', f'/apps/{a}/jobs', {'kind': 'ai', 'agent': 'backend_developer', 'prompt': prompt}, expected=202), 180)
            (evidence / 'actual-ai-job.json').write_text(json.dumps(job, ensure_ascii=False, indent=2))
            assert job['status'] == 'succeeded' and job['exit_code'] == 0, f'{job["status"]}: {job.get("error")} {job.get("output", "")[-1600:]}'
            calc = call('GET', f'/apps/{a}/file?path=calc.py')['content']
            assert 'multiply' in calc
            fixture = data / 'fixtures' / run_id / 'project-a'
            test = subprocess.run(['python3', '-c', 'from calc import multiply; assert multiply(6,7)==42'], cwd=fixture, capture_output=True, text=True)
            assert test.returncode == 0, test.stderr
            review = wait_job(a, call('POST', f'/apps/{a}/jobs', {'kind': 'review', 'agent': 'qa_reviewer', 'prompt': 'Read calc.py and test_calc.py. Independently review the actual change and report correctness/security and NOT TESTED limits; do not modify files or delegate.'}, expected=202), 180)
            (evidence / 'actual-review-job.json').write_text(json.dumps(review, ensure_ascii=False, indent=2))
            assert review['status'] == 'succeeded', str(review.get('error'))
            return {'job_id': job['id'], 'review_id': review['id'], 'real_file_change_verified': True, 'python_assertion_exit': test.returncode}

        record('B: actual inherited Codex edit, independent local assertion and read-only role review', ai)
    else:
        results.append(dict(name='B: actual Codex edit/review', status='NOT TESTED', details='Run with --ai to invoke the installed model once.'))

    (evidence / 'live-results.json').write_text(json.dumps(dict(results=results, app_ids=app_ids), ensure_ascii=False, indent=2))
    client.close()
    return int(any(item['status'] == 'FAIL' for item in results))


if __name__ == '__main__':
    raise SystemExit(main())
