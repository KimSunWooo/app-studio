"""Deferred real-API UI checks. Do not run during the HIER implementation session.

Requires an already-running isolated server and an already-registered fixture whose
watch/use_models and execution gates are OFF. No fixture, server or model is created.
No API response is mocked. The operator must verify those prerequisites separately.
"""
import argparse
import csv
import datetime
import hashlib
import io
import json
import os
import re
import time
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from playwright.sync_api import expect, sync_playwright


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--base-url', required=True)
    parser.add_argument('--app-id', required=True)
    parser.add_argument('--token-file', type=Path, required=True)
    parser.add_argument('--evidence-prefix', type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(root / 'data/browsers'))
    checks, errors, writes, observations = [], [], [], []
    token = args.token_file.read_text().strip()
    base = args.base_url.rstrip('/')
    prefix = args.evidence_prefix
    if prefix:
        prefix.parent.mkdir(parents=True, exist_ok=True)
        if Path(f'{prefix}-results.json').exists():
            parser.error('Evidence prefix already has results; choose a new run label')
    started = datetime.datetime.now(datetime.timezone.utc).isoformat()
    clock = time.monotonic()
    phase = 'login'
    screenshots = []
    view = None

    def screenshot(page, label):
        if prefix:
            target = Path(f'{prefix}-{label}.png')
            page.evaluate('window.scrollTo(0, 0)')
            page.screenshot(path=str(target), full_page=True)
            screenshots.append({'path': str(target), 'sha256': hashlib.sha256(target.read_bytes()).hexdigest()})

    def report(status, error=None):
        result = {'status': status, 'started_at': started,
                  'finished_at': datetime.datetime.now(datetime.timezone.utc).isoformat(),
                  'duration_seconds': round(time.monotonic() - clock, 3),
                  'app_id': args.app_id, 'mode': view['config']['mode'] if view else None,
                  'phase': phase, 'checks': checks, 'page_errors': errors,
                  'non_auth_mutations': writes, 'screenshots': screenshots,
                  'observations': observations, 'exit_code': 0 if status == 'PASS' else 1,
                  'harness_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
        if error:
            result['error'] = error
        if prefix:
            Path(f'{prefix}-results.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
        print(json.dumps(result, ensure_ascii=False, indent=2))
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
            # The actual gallery h1 includes its live project count, e.g. Applications 02.
            # Keep an exact semantic heading pattern rather than dropping the login check.
            expect(page.get_by_role('heading', name=re.compile(r'^Applications\s+\d+$'), level=1)).to_be_visible()
            checks.append('Actual counted Applications h1 confirms login reached the gallery')
            phase = 'orchestration'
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
            screenshot(page, 'overview-1440-light')

            phase = 'direct-entry-guards'
            for section, button in [('develop', '작업 실행'), ('tests', '독립 AI 검수')]:
                page.goto(f'{base}/apps/{args.app_id}/{section}', wait_until='networkidle')
                if view['config']['mode'] == 'PROJECT_NATIVE' or view['ownership'] or view['conflicts']:
                    expect(page.get_by_role('button', name=button, exact=True)).to_be_disabled()
                elif view['config']['mode'] == 'MANUAL':
                    if section == 'develop':
                        page.get_by_label('개발 요청', exact=True).fill('Deferred guard check only; do not submit.')
                        expect(page.get_by_role('button', name=button, exact=True)).to_be_enabled()
                        page.get_by_role('combobox', name='작업 방식', exact=True).select_option('orchestrate')
                        expect(page.get_by_role('button', name=button, exact=True)).to_be_disabled()
                        page.get_by_role('combobox', name='작업 방식', exact=True).select_option('review')
                        expect(page.get_by_role('button', name=button, exact=True)).to_be_enabled()
                    else:
                        expect(page.get_by_role('button', name=button, exact=True)).to_be_enabled()
            checks.append('Direct Studio entry points respect real mode/ownership')

            phase = 'settings'
            page.goto(f'{base}/apps/{args.app_id}/settings', wait_until='networkidle')
            settings = page.locator('#orchestration-settings')
            expect(settings.get_by_label('요청 모드 (적용 전)')).to_have_value(view['config']['mode'])
            assert settings.locator('input:not([readonly])').count() == 0
            checks.append('Settings reflect applied mode without automatically saving a recommendation')

            phase = 'roles'
            page.goto(f'{base}/apps/{args.app_id}/agents', wait_until='networkidle')
            expect(page.get_by_role('heading', name='역할 연결과 원본 모델 정책', exact=True)).to_be_visible()
            for standard in ('Orchestrator', 'Inspector', 'Architect', 'Developer', 'Reviewer', 'Publisher'):
                expect(page.locator('.hierarchy-panel').first).to_contain_text(standard)
            for role in view.get('native_roles', []):
                expect(page.locator('.hierarchy-panel').first).to_contain_text(role['name'])
            checks.append('Six standard responsibilities and separate native registry policy remain readable')

            phase = 'metrics-and-export'
            page.goto(f'{base}/apps/{args.app_id}/usage', wait_until='networkidle')
            metrics = page.locator('#hierarchy-metrics')
            # A wrapping <label> contains all select option text for label-text
            # matching; use the control's actual accessible name instead.
            metrics.get_by_role('combobox', name='묶기', exact=True).select_option('phase')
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

            def verify_exports(expected, label):
                for format in ('json', 'csv'):
                    with page.expect_response(lambda value: value.request.method == 'GET'
                                              and urlparse(value.url).path.endswith('/metrics/export')
                                              and parse_qs(urlparse(value.url).query).get('format') == [format]) as exported:
                        with page.expect_download() as downloaded:
                            metrics.get_by_role('button', name=f'{format.upper()} 내보내기', exact=True).click()
                    result = exported.value
                    assert result.ok
                    query = parse_qs(urlparse(result.url).query)
                    for key in ('group_by', 'mode', 'agent', 'since', 'until'):
                        value = expected['filters'].get(key)
                        assert query.get(key) == ([value] if value else None), (key, query)
                    payload = Path(downloaded.value.path()).read_bytes()
                    assert payload == result.body(), 'Downloaded bytes differ from the real API response'
                    if format == 'json':
                        assert json.loads(payload) == expected, 'JSON export differs from the displayed query'
                    else:
                        rows = list(csv.DictReader(io.StringIO(payload.decode('utf-8-sig'))))
                        assert len(rows) == len(expected['rows'])
                    observations.append({'kind': 'export', 'filter_set': label, 'format': format,
                                         'filters': expected['filters'], 'row_count': len(expected['rows']),
                                         'download_bytes': len(payload), 'sha256': hashlib.sha256(payload).hexdigest()})

            # Editing controls changes the draft only: exports must retain the
            # displayed/applied query until the operator explicitly presses 조회.
            metrics.get_by_role('combobox', name='모드', exact=True).select_option(view['config']['mode'])
            agent = metrics.get_by_role('combobox', name='역할', exact=True)
            expect(agent.locator('option').nth(1)).to_be_attached()
            agent.select_option(agent.locator('option').nth(1).get_attribute('value'))
            metrics.get_by_label('시작 날짜 (UTC 포함)', exact=True).fill('2000-01-01')
            metrics.get_by_label('종료 날짜 (UTC 미포함)', exact=True).fill('2000-01-02')
            metrics.get_by_role('button', name='일', exact=True).click()
            await_filters = {'group_by': ['day'], 'mode': [view['config']['mode']],
                             'agent': [agent.input_value()], 'since': ['2000-01-01'], 'until': ['2000-01-02']}
            verify_exports(body, 'applied-phase-with-unapplied-draft')
            with page.expect_response(lambda value: value.request.method == 'GET'
                                      and urlparse(value.url).path.endswith(f'/apps/{args.app_id}/metrics')
                                      and parse_qs(urlparse(value.url).query) == await_filters) as filtered:
                metrics.get_by_role('button', name='조회', exact=True).click()
            assert filtered.value.ok
            empty = filtered.value.json()
            assert empty['rows'] == [], 'The isolated fixture unexpectedly contains a year-2000 observation'
            expect(metrics).to_contain_text('관측 기록 없음')
            verify_exports(empty, 'applied-mode-agent-utc-date-day')
            observations.append({'kind': 'filtered-empty-result', 'filters': empty['filters'],
                                 'row_count': len(empty['rows']), 'model_calls': empty['summary']['model_calls']})
            checks.append('Real server grouping, unknowns, empty results and both exports share applied filters')
            checks.append('Draft filters stay unapplied; actual mode/role/UTC dates/day filter and downloaded JSON/CSV match')

            phase = 'comparison-readout'
            comparisons = page.locator('#hierarchy-comparisons')
            comparisons.locator('summary').filter(has_text='실행 방식 비교').click()
            expect(comparisons).to_contain_text('검증용 제품 모델·benchmark는 실행하지 않았습니다.')
            expect(comparisons).to_contain_text('NOT TESTED')
            checks.append('Comparison planning is separate from unexecuted benchmark results')

            phase = 'layout-and-keyboard'
            for width in (1440, 390):
                page.set_viewport_size({'width': width, 'height': 1000})
                for dark in (False, True):
                    page.evaluate("dark => document.documentElement.dataset.theme = dark ? 'dark' : 'light'", dark)
                    assert page.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1')
                    screenshot(page, f'usage-{width}-{"dark" if dark else "light"}')
            page.keyboard.press('Tab')
            assert page.evaluate("document.activeElement !== document.body")
            checks.append('Light/dark 1440/390 panel overflow and basic keyboard focus')
            phase = 'offline'
            page.context.set_offline(True)
            metrics.get_by_role('button', name='조회', exact=True).click()
            expect(page.get_by_role('alert').filter(has_text='백엔드 연결 실패').first).to_be_visible()
            for format in ('JSON', 'CSV'):
                expect(metrics.get_by_role('button', name=f'{format} 내보내기', exact=True)).to_be_disabled()
            screenshot(page, 'offline-stale-disabled-exports')
            page.context.set_offline(False)
            metrics.get_by_role('button', name='조회', exact=True).click()
            expect(metrics.get_by_role('button', name='JSON 내보내기', exact=True)).to_be_enabled()
            expect(metrics.get_by_role('alert')).to_have_count(0)
            checks.append('Real offline fetch failure is shown, without fabricated fallback results')
            checks.append('Offline stale exports are disabled and a real online refresh recovers')
            assert not writes, f'Unexpected non-auth mutation paths: {writes}'
            assert not errors, errors
            phase = 'complete'
            report('PASS')
        except Exception as error:
            screenshot(page, 'failure')
            report('FAIL', f'{type(error).__name__}: {error}')
            raise
        finally:
            browser.close()


if __name__ == '__main__':
    main()
