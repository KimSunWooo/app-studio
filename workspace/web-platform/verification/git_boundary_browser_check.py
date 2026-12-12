"""Real browser boundary UX plus an approved branch in a genuinely owned repository."""
import json
import os
from pathlib import Path
import time

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(ROOT / 'data/browsers'))


def main():
    evidence = ROOT / 'docs/evidence'
    live = json.loads((evidence / 'git-boundary-live-results.json').read_text())
    assert live['status'] == 'PASS'
    child = live['child_app_ids'][0]
    owned = live['independent_app_id']
    errors, checks = [], []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={'width': 1440, 'height': 1000})
        page.set_default_timeout(20000)
        page.on('pageerror', lambda error: errors.append(getattr(error, 'stack', str(error))))
        try:
            page.goto('http://127.0.0.1:3000/apps', wait_until='networkidle')
            page.get_by_label('로컬 운영자 토큰').fill((ROOT / 'data/verification/admin-token').read_text().strip())
            page.get_by_role('button', name='App Studio 시작').click()
            page.get_by_role('heading', name='Applications').wait_for()
            page.goto(f'http://127.0.0.1:3000/apps/{child}/git', wait_until='networkidle')
            page.get_by_role('heading', name='독립 Git 저장소를 확인할 수 없습니다', exact=True).wait_for()
            assert page.get_by_role('button', name='승인 요청', exact=True).count() == 0
            assert page.get_by_role('button', name='GitHub PR 실제 조회', exact=True).count() == 0
            assert 'sibling_private_marker' not in page.locator('body').inner_text()
            page.screenshot(path=str(evidence / 'qa12-git-blocked-ui.png'), full_page=True)
            checks.append('Directory-only child displays boundary reason without Git/PR controls or sibling metadata')
            page.goto(f'http://127.0.0.1:3000/apps/{child}/code', wait_until='networkidle')
            page.get_by_role('button', name='main.py', exact=True).click()
            page.locator('.monaco-editor').wait_for()
            response = page.request.get(f'http://127.0.0.1:3000/api/apps/{child}/file?path=main.py')
            assert response.status == 200 and response.json()['content'] == 'value = 1\n'
            checks.append('Contained files and real editor remain available for non-Git child')
            page.goto(f'http://127.0.0.1:3000/apps/{owned}/git', wait_until='networkidle')
            page.get_by_role('heading', name='Git 작업', exact=True).wait_for()
            page.get_by_role('combobox').select_option('branch')
            branch = 'qa12-browser-' + str(int(time.time()))
            page.get_by_label('브랜치명', exact=True).fill(branch)
            page.get_by_role('button', name='승인 요청', exact=True).click()
            with page.expect_response(lambda r: r.request.method == 'POST' and r.url.endswith(f'/apps/{owned}/git')) as result:
                page.get_by_role('button', name='승인 및 실행', exact=True).click()
            assert result.value.status == 200
            outcome = result.value.json()
            assert outcome['status'] == 'succeeded' and outcome['exit_code'] == 0
            branches = page.request.get(f'http://127.0.0.1:3000/api/apps/{owned}/git/branches').json()
            assert any(row['name'] == branch for row in branches)
            page.screenshot(path=str(evidence / 'qa12-owned-git-ui.png'), full_page=True)
            checks.append('Owned repository retains actual browser approval and successful Git branch creation')
            assert not errors, str(errors)
            report = {'status': 'PASS', 'checks': checks, 'page_errors': errors}
        except Exception as error:
            page.screenshot(path=str(evidence / 'qa12-browser-failure.png'), full_page=True)
            report = {'status': 'FAIL', 'error': str(error), 'checks': checks, 'page_errors': errors}
        finally:
            browser.close()
    (evidence / 'git-boundary-browser-results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(report['status'] != 'PASS')


if __name__ == '__main__':
    raise SystemExit(main())
