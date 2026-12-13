"""Deferred real-API UI checks. Do not run during the HIER implementation session.

Requires an already-running isolated server and an already-registered fixture whose
watch/use_models and execution gates are OFF. No fixture, server or model is created.
No API response is mocked. The operator must verify those prerequisites separately.
"""
import argparse
import json
import os
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import expect, sync_playwright


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base-url', required=True)
    parser.add_argument('--app-id', required=True)
    parser.add_argument('--token-file', type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(root / 'data/browsers'))
    checks, errors, writes = [], [], []
    token = args.token_file.read_text().strip()
    base = args.base_url.rstrip('/')
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={'width': 1440, 'height': 1000}, accept_downloads=True)
        page.set_default_timeout(20000)
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.on('request', lambda request: writes.append(urlparse(request.url).path)
                if request.method not in {'GET', 'HEAD', 'OPTIONS'} and '/auth/' not in request.url else None)
        try:
            page.goto(f'{base}/apps', wait_until='networkidle')
            page.get_by_label('로컬 운영자 토큰').fill(token)
            page.get_by_role('button', name='App Studio 시작', exact=True).click()
            page.get_by_role('heading', name='Applications', exact=True).wait_for()
            response = page.request.get(f'{base}/api/apps/{args.app_id}/orchestration')
            assert response.ok, f'orchestration HTTP {response.status}'
            view = response.json()
            assert view['verification_status'] == 'NOT_TESTED'
            page.goto(f'{base}/apps/{args.app_id}', wait_until='networkidle')
            panel = page.locator('#project-orchestration')
            expect(panel).to_contain_text(view['config']['mode'])
            panel.locator('summary').filter(has_text='상위·하위 작업과 실행 준비').click()
            expect(panel.get_by_role('button', name='작업 제출', exact=True)).to_be_disabled()
            checks.append('Real orchestration mode is shown; unverified hierarchy submit stays disabled')

            for section, button in [('develop', '작업 실행'), ('tests', '독립 AI 검수')]:
                page.goto(f'{base}/apps/{args.app_id}/{section}', wait_until='networkidle')
                if view['config']['mode'] == 'PROJECT_NATIVE' or view['ownership'] or view['conflicts']:
                    expect(page.get_by_role('button', name=button, exact=True)).to_be_disabled()
                elif view['config']['mode'] == 'MANUAL':
                    if section == 'develop':
                        page.get_by_label('개발 요청', exact=True).fill('Deferred guard check only; do not submit.')
                        expect(page.get_by_role('button', name=button, exact=True)).to_be_enabled()
                        page.get_by_label('작업 방식', exact=True).select_option('orchestrate')
                        expect(page.get_by_role('button', name=button, exact=True)).to_be_disabled()
                        page.get_by_label('작업 방식', exact=True).select_option('review')
                        expect(page.get_by_role('button', name=button, exact=True)).to_be_enabled()
                    else:
                        expect(page.get_by_role('button', name=button, exact=True)).to_be_enabled()
            checks.append('Direct Studio entry points respect real mode/ownership')

            page.goto(f'{base}/apps/{args.app_id}/settings', wait_until='networkidle')
            settings = page.locator('#orchestration-settings')
            expect(settings.get_by_label('요청 모드 (적용 전)')).to_have_value(view['config']['mode'])
            assert settings.locator('input:not([readonly])').count() == 0
            checks.append('Settings reflect applied mode without automatically saving a recommendation')

            page.goto(f'{base}/apps/{args.app_id}/agents', wait_until='networkidle')
            expect(page.get_by_role('heading', name='역할 연결과 원본 모델 정책', exact=True)).to_be_visible()
            for standard in ('Orchestrator', 'Inspector', 'Architect', 'Developer', 'Reviewer', 'Publisher'):
                expect(page.locator('.hierarchy-panel').first).to_contain_text(standard)
            for role in view.get('native_roles', []):
                expect(page.locator('.hierarchy-panel').first).to_contain_text(role['name'])
            checks.append('Six standard responsibilities and separate native registry policy remain readable')

            page.goto(f'{base}/apps/{args.app_id}/usage', wait_until='networkidle')
            metrics = page.locator('#hierarchy-metrics')
            metrics.get_by_label('묶기', exact=True).select_option('phase')
            with page.expect_response(lambda value: value.request.method == 'GET'
                                      and urlparse(value.url).path.endswith(f'/apps/{args.app_id}/metrics')
                                      and parse_qs(urlparse(value.url).query).get('group_by') == ['phase']) as loaded:
                metrics.get_by_role('button', name='조회', exact=True).click()
            body = loaded.value.json()
            assert loaded.value.ok
            if not body['rows']:
                expect(metrics).to_contain_text('관측 기록 없음')
            if body['summary']['model_calls'] is None:
                expect(metrics.locator('.usage-ledger').first).to_contain_text('미확인')
            for format in ('json', 'csv'):
                with page.expect_response(lambda value: value.request.method == 'GET'
                                          and urlparse(value.url).path.endswith('/metrics/export')
                                          and parse_qs(urlparse(value.url).query).get('format') == [format]
                                          and parse_qs(urlparse(value.url).query).get('group_by') == ['phase']) as exported:
                    with page.expect_download():
                        metrics.get_by_role('button', name=f'{format.upper()} 내보내기', exact=True).click()
                assert exported.value.ok
            checks.append('Real server grouping, unknowns, empty results and both exports share applied filters')

            comparisons = page.locator('#hierarchy-comparisons')
            comparisons.locator('summary').filter(has_text='실행 방식 비교').click()
            expect(comparisons).to_contain_text('검증용 제품 모델·benchmark는 실행하지 않았습니다.')
            expect(comparisons).to_contain_text('NOT TESTED')
            checks.append('Comparison planning is separate from unexecuted benchmark results')

            for width in (1440, 390):
                page.set_viewport_size({'width': width, 'height': 1000})
                for dark in (False, True):
                    page.evaluate("dark => document.documentElement.dataset.theme = dark ? 'dark' : 'light'", dark)
                    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1')
            page.keyboard.press('Tab')
            assert page.evaluate("document.activeElement !== document.body")
            checks.append('Light/dark 1440/390 panel overflow and basic keyboard focus')
            page.context.set_offline(True)
            metrics.get_by_role('button', name='조회', exact=True).click()
            expect(page.get_by_role('alert').filter(has_text='백엔드 연결 실패').first).to_be_visible()
            page.context.set_offline(False)
            checks.append('Real offline fetch failure is shown, without fabricated fallback results')
            assert not writes, f'Unexpected non-auth mutation paths: {writes}'
            assert not errors, errors
            print(json.dumps({'status': 'PASS', 'checks': checks, 'page_errors': errors,
                              'non_auth_mutations': writes}, ensure_ascii=False, indent=2))
        finally:
            browser.close()


if __name__ == '__main__':
    main()
