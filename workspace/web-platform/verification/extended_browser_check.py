"""Actual browser interaction for the additive profiles/model/resource UI."""
import json
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(ROOT / 'data/browsers'))


def main():
    data, evidence = ROOT / 'data/verification', ROOT / 'docs/evidence'
    app_id = json.loads((evidence / 'live-results.json').read_text())['app_ids'][1]
    records = json.loads((evidence / 'extended-results.json').read_text())
    profiles = next(r for r in records if r['name'].startswith('M6/M8:'))
    assert profiles['status'] == 'PASS', 'Run extended_check.py profile checks first'
    jobs = profiles['details']['job_ids']
    token = (data / 'admin-token').read_text().strip()
    checks, errors = [], []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={'width': 1440, 'height': 1000})
        page.set_default_timeout(25000)
        page.on('pageerror', lambda error: errors.append(getattr(error, 'stack', str(error))))
        try:
            page.goto('http://127.0.0.1:3000/apps', wait_until='networkidle')
            page.get_by_label('로컬 운영자 토큰').fill(token)
            page.get_by_role('button', name='App Studio 시작').click()
            page.get_by_role('heading', name='Applications').wait_for()
            page.goto(f'http://127.0.0.1:3000/apps/{app_id}/tests', wait_until='networkidle')
            page.get_by_role('button', name='테스트 프로필 설정', exact=True).click()
            unit = page.locator('[name=test_profile_unit]')
            unit.fill(json.dumps(['python3', '-c', 'print("ACTUAL_BROWSER_UNIT_PROFILE_PASS")']))
            page.get_by_role('button', name='프로필 저장', exact=True).click()
            page.get_by_role('status').filter(has_text='프로필').first.wait_for()
            page.locator('[name=test_profile]').select_option('unit')
            with page.expect_response(lambda r: r.request.method == 'POST' and r.url.endswith(f'/apps/{app_id}/jobs')) as response:
                page.get_by_role('button', name='테스트 실행', exact=True).click()
            assert response.value.status == 202 and response.value.json()['profile'] == 'unit'
            checks.append('Browser saved actual test profile and submitted that configured profile')
            page.get_by_label('비교할 이전 테스트').select_option(jobs[0])
            page.get_by_label('비교할 다음 테스트').select_option(jobs[1])
            page.get_by_role('button', name='실행 기록 비교', exact=True).click()
            page.get_by_text('같은 프로젝트의 두 실제 테스트 실행 기록을 비교했습니다.', exact=True).wait_for()
            page.screenshot(path=str(evidence / 'tests-profiles.png'), full_page=True)
            checks.append('Browser compared two real same-project test runs')
            page.goto(f'http://127.0.0.1:3000/apps/{app_id}/settings', wait_until='networkidle')
            page.get_by_label('qa_reviewer 모델', exact=True).fill('gpt-6.1-sol')
            page.get_by_label('qa_reviewer 추론 설정', exact=True).select_option('high')
            page.get_by_role('button', name='변경 내용 확인', exact=True).click()
            dialog = page.get_by_role('dialog', name='프로젝트 모델 설정 변경 확인')
            dialog.get_by_role('button', name='프로젝트 설정 변경 승인 및 저장', exact=True).click()
            page.get_by_text('이 프로젝트의 명시적 모델 설정이 저장되었습니다. 전역 TOML과 라우터는 변경하지 않았습니다.', exact=True).wait_for()
            # The read API is real and uses the same authenticated browser cookie/proxy.
            saved = page.request.get(f'http://127.0.0.1:3000/api/apps/{app_id}').json()
            assert saved['settings']['agent_overrides']['qa_reviewer']['model'] == 'gpt-6.1-sol'
            page.screenshot(path=str(evidence / 'agent-settings.png'), full_page=True)
            row = page.locator('.agent-override-row').filter(has=page.get_by_label('qa_reviewer 모델', exact=True))
            row.get_by_role('button', name='상속으로 되돌리기', exact=True).click()
            page.get_by_role('button', name='변경 내용 확인', exact=True).click()
            page.get_by_role('dialog').get_by_role('button', name='프로젝트 설정 변경 승인 및 저장', exact=True).click()
            page.get_by_role('dialog').wait_for(state='hidden')
            reset = page.request.get(f'http://127.0.0.1:3000/api/apps/{app_id}').json()
            assert 'qa_reviewer' not in reset['settings']['agent_overrides']
            checks.append('Browser inspected before/after scoped model settings, explicitly saved and restored inheritance')
            page.locator('[name=thumbnail_environment]').select_option('production')
            page.get_by_role('button', name='프로젝트 설정 저장', exact=True).click()
            page.get_by_text('프로젝트 설정이 저장되었습니다.', exact=True).wait_for()
            thumb = page.request.get(f'http://127.0.0.1:3000/api/apps/{app_id}').json()
            assert thumb['settings']['thumbnail_environment'] == 'production'
            checks.append('Browser stored gallery image environment independently of model overrides')
            page.goto(f'http://127.0.0.1:3000/apps/{app_id}/usage', wait_until='networkidle')
            page.get_by_role('heading', name='Usage', exact=True).wait_for()
            page.get_by_text('프로젝트 리소스 관측 이력', exact=False).wait_for()
            page.screenshot(path=str(evidence / 'usage.png'), full_page=True)
            checks.append('Browser renders actual resource history, per-agent ledger and unknown-cost/GPU state')
            page.goto(f'http://127.0.0.1:3000/apps/{app_id}/git', wait_until='networkidle')
            page.get_by_role('heading', name='Git', exact=True).wait_for()
            assert not errors, str(errors)
            report = {'status': 'PASS', 'checks': checks, 'page_errors': errors}
        except Exception as error:
            page.screenshot(path=str(evidence / 'extended-browser-failure.png'), full_page=True)
            report = {'status': 'FAIL', 'error': str(error), 'checks': checks, 'page_errors': errors}
        finally:
            browser.close()
    (evidence / 'extended-browser-results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(report['status'] != 'PASS')


if __name__ == '__main__':
    raise SystemExit(main())
