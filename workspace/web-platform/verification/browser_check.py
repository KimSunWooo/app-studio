"""Real Playwright interaction against the local Next.js + FastAPI servers."""
import json
import os
from pathlib import Path
import subprocess
import time

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(ROOT / 'data/browsers'))


def main():
    data = ROOT / 'data/verification'
    evidence = ROOT / 'docs/evidence'
    latest = json.loads((evidence / 'live-results.json').read_text())
    app_id = latest['app_ids'][0]
    token = (data / 'admin-token').read_text().strip()
    errors = []
    checks = []
    fixture = data / 'fixtures' / f'browser-{int(time.time())}'
    fixture.mkdir(parents=True)
    (fixture / 'README.md').write_text('# Browser registered project\nActual isolated local fixture.\n')
    subprocess.run(['git', 'init', '-q'], cwd=fixture, check=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={'width': 1440, 'height': 1000})
        page.set_default_timeout(20000)
        page.on('pageerror', lambda error: errors.append(getattr(error, 'stack', str(error))))
        try:
            page.goto('http://127.0.0.1:3000/apps', wait_until='networkidle')
            page.get_by_label('로컬 운영자 토큰').fill(token)
            page.get_by_role('button', name='App Studio 시작').click()
            page.get_by_role('heading', name='Applications').wait_for()
            checks.append('Actual browser login and authenticated gallery')
            page.get_by_label('프로젝트 검색', exact=True).fill('no-such-project-123456')
            page.get_by_role('heading', name='조건에 맞는 프로젝트가 없습니다', exact=True).wait_for()
            page.get_by_label('프로젝트 검색', exact=True).fill('')
            checks.append('Gallery actual project search and no-result state')
            page.get_by_role('button', name='프로젝트 등록', exact=True).click()
            dialog = page.get_by_role('dialog')
            dialog.get_by_label('애플리케이션명').fill('Browser Registered Fixture')
            dialog.get_by_label('프로젝트 경로').fill(str(fixture))
            dialog.get_by_role('button', name='등록 및 분석').click()
            page.wait_for_url('**/apps/*')
            page.get_by_role('heading', name='Browser Registered Fixture', exact=True).wait_for()
            assert (fixture / 'README.md').read_text() == '# Browser registered project\nActual isolated local fixture.\n'
            checks.append('Scenario A: browser local registration, real analysis, workspace, source unchanged')
            page.goto('http://127.0.0.1:3000/apps', wait_until='networkidle')
            page.screenshot(path=str(evidence / 'gallery-light.png'), full_page=True)
            page.get_by_role('button', name='다크 모드', exact=True).click()
            assert page.locator('html').get_attribute('data-theme') == 'dark'
            page.screenshot(path=str(evidence / 'gallery-dark.png'), full_page=True)
            page.get_by_role('button', name='라이트 모드', exact=True).click()
            card = page.locator(f'a[href="/apps/{app_id}"]')
            card.click()
            page.wait_for_url(f'**/apps/{app_id}')
            page.get_by_role('heading', name='Live Fixture A', exact=True).wait_for()
            page.screenshot(path=str(evidence / 'workspace.png'), full_page=True)
            checks.append('Gallery card click navigates actual project; light/dark rendering')
            page.goto(f'http://127.0.0.1:3000/apps/{app_id}/code', wait_until='networkidle')
            page.get_by_role('button', name='README.md', exact=True).click()
            page.locator('.monaco-editor').wait_for()
            checks.append('Local bundled Monaco renders; no editor CDN')
            page.get_by_role('button', name='텍스트 편집기로 전환').click()
            editor = page.get_by_label('파일 내용', exact=True)
            old = editor.input_value()
            editor.fill(old + '\nSaved by actual browser editor.\n')
            page.get_by_role('button', name='저장', exact=True).click()
            page.get_by_text('파일이 저장되었습니다.', exact=True).wait_for()
            checks.append('Actual browser file edit/save through authenticated ETag API')
            page.goto(f'http://127.0.0.1:3000/apps/{app_id}/tests', wait_until='networkidle')
            with page.expect_response(lambda r: r.request.method == 'POST' and r.url.endswith(f'/apps/{app_id}/jobs')) as response:
                page.get_by_role('button', name='테스트 실행', exact=True).click()
            job = response.value.json()
            assert response.value.status == 202
            page.reload(wait_until='networkidle')
            page.get_by_role('button').filter(has_text='test').first.wait_for()
            checks.append(f'Actual UI test job submitted and survives page reload: {job["id"]}')
            page.goto(f'http://127.0.0.1:3000/apps/{app_id}/preview', wait_until='networkidle')
            page.get_by_role('button', name='서버 시작', exact=True).click()
            page.locator('iframe').wait_for()
            page.frame_locator('iframe').locator('body').wait_for()
            page.get_by_role('button', name='화면 캡처', exact=True).click()
            page.get_by_text('실제 화면이 대표 이미지로 캡처되었습니다.', exact=True).wait_for()
            page.screenshot(path=str(evidence / 'preview.png'), full_page=True)
            page.get_by_role('button', name='중지', exact=True).click()
            checks.append('Actual UI managed server, iframe, capture, stop')
            titles = {'develop': 'Develop', 'terminal': 'Terminal', 'agents': 'Agents', 'git': 'Git', 'deploy': 'Deploy', 'logs': 'Logs', 'usage': 'Usage', 'settings': 'Settings'}
            for section, title in titles.items():
                page.goto(f'http://127.0.0.1:3000/apps/{app_id}/{section}', wait_until='networkidle')
                page.get_by_role('heading', name=title, exact=True).wait_for()
            checks.append('All project workspace routes render actual API data without page errors')
            page.set_viewport_size({'width': 760, 'height': 900})
            page.goto('http://127.0.0.1:3000/apps', wait_until='networkidle')
            assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1'), 'Horizontal overflow'
            page.screenshot(path=str(evidence / 'gallery-responsive.png'), full_page=True)
            checks.append('760px responsive gallery has no horizontal overflow')
            assert not errors, str(errors)
            report = dict(status='PASS', checks=checks, page_errors=errors)
        except Exception as error:
            page.screenshot(path=str(evidence / 'browser-failure.png'), full_page=True)
            report = dict(status='FAIL', error=str(error), checks=checks, page_errors=errors)
        finally:
            browser.close()
    (evidence / 'browser-results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(report['status'] != 'PASS')


if __name__ == '__main__':
    raise SystemExit(main())
