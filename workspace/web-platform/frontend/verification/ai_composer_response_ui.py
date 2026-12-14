"""Exercise the AI forms and job views in Chromium against intercepted local fixtures."""

import argparse
import json
import os
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright


APP = 'response-ui-fixture'
JOB = 'synthetic-job-id'
STAMP = '2026-12-14T10:00:00+09:00'
RAW = 'internal-search-command-marker'
ERROR = 'synthetic stack trace marker'
AGENT = 'backend_developer'
MARKDOWN = (
    '## 변경 결과\n\n요청 범위를 **확인**했습니다.\n\n'
    '- 첫 번째 작업\n- 두 번째 작업\n\n'
    '| 검증 | 판정 |\n| --- | --- |\n| 단위 | 실패 |\n\n'
    '```json\n{"hiddenCode":true}\n```\n\n'
    '<img src="fixture-unsafe-html" onerror="alert(1)">'
)


class Fixtures:
    def __init__(self):
        self.posts = []
        self.plan_posts = []
        self.failed_post = False
        self.streams = []
        self.stream_message = False

    def reply(self, route, value, status=200):
        route.fulfill(status=status, content_type='application/json', body=json.dumps(value, ensure_ascii=False))

    def job(self):
        voice = [{'text': MARKDOWN, 'agent': AGENT, 'phase': '구현'}]
        if self.stream_message:
            voice.append({'text': '새 자연어 진행 상황을 받았습니다.', 'agent': AGENT, 'phase': '구현'})
        return {
            'id': JOB, 'created_at': STAMP, 'kind': 'ai', 'status': 'failed', 'agent': AGENT,
            'prompt': '화면 회귀 테스트', 'session_id': 'thread-internal-marker', 'output': RAW, 'error': ERROR,
            'changed_files': ['src/example.ts'], 'phases': [],
            'user_response': {
                'status': 'failed', 'phase': '구현', 'agents': [AGENT], 'messages': voice + voice,
                'changed_count': 1, 'test_status': 'FAIL', 'review_status': 'NOT_TESTED', 'needs_approval': True,
                'error_summary': '테스트 중 오류가 발생했습니다. 검증 근거를 확인하세요.', 'next_action': '실패 원인을 확인합니다.',
            },
        }

    def dispatch(self, route):
        request = route.request
        url = urlsplit(request.url)
        path = url.path.removeprefix(f'/api/apps/{APP}')
        if path in ('/api/auth/session', '/api/system', '/overview'):
            self.reply(route, {})
        elif path == '':
            self.reply(route, {'id': APP, 'name': 'AI 응답 검증', 'path': '/fixture', 'stack': [], 'settings': {'permissions': {'ai': True}}})
        elif path == '/agents':
            self.reply(route, [{'name': AGENT, 'description': '검증용 에이전트'}])
        elif path == '/jobs' and request.method == 'POST':
            self.posts.append(request.post_data_json)
            if self.failed_post:
                self.reply(route, {'detail': ERROR}, status=409)
            else:
                self.reply(route, self.job())
        elif path == '/jobs':
            self.reply(route, [self.job()])
        elif path == f'/jobs/{JOB}':
            self.reply(route, self.job())
        elif path == '/events':
            query = parse_qs(url.query)
            self.streams.append(query.get('view'))
            signal = {'id': len(self.streams), 'type': 'job.response', 'job_id': JOB, 'data': {}}
            if len(self.streams) > 1:
                self.stream_message = True
            route.fulfill(content_type='text/event-stream', body='data: ' + json.dumps(signal) + '\n\n')
        elif path == '/logs':
            self.reply(route, [{'id': 1, 'created_at': STAMP, 'type': 'job.output', 'job_id': JOB, 'data': RAW}])
        elif path == '/orchestration':
            self.reply(route, {
                'config': {'mode': 'STUDIO_MANAGED', 'version': 1}, 'roles': [], 'role_mapping': {}, 'native_roles': [],
                'detection': {}, 'ownership': [], 'conflicts': [],
                'capabilities': {'plan': {'supported': True, 'status': 'SUPPORTED'}},
            })
        elif path == '/orchestration/plan':
            self.plan_posts.append(request.post_data_json)
            self.reply(route, {'plan': 'isolated plan fixture'})
        elif path == '/orchestration/tasks':
            self.reply(route, [])
        else:
            self.reply(route, {}, status=404)


def expect_status(page, text):
    expect(page.get_by_text(text, exact=True)).to_be_visible()


def exercise_views(page, base, fixture):
    page.goto(f'{base}/apps/{APP}/develop')
    detail = page.get_by_role('heading', name='작업 응답').locator('..').locator('..')
    expect(detail.get_by_role('radio', name='자연어 요약')).to_be_checked()
    expect(detail.get_by_role('heading', name='변경 결과')).to_have_count(1)
    expect(detail.get_by_role('listitem')).to_have_count(2)
    expect(detail.get_by_role('table')).to_be_visible()
    expect(detail.get_by_text('테스트 중 오류가 발생했습니다. 검증 근거를 확인하세요.')).to_be_visible()
    expect(detail.get_by_text('작업 실행에 실패했습니다.')).to_be_visible()
    expect(detail.get_by_text('새 자연어 진행 상황을 받았습니다.')).to_be_visible()
    for marker in (RAW, ERROR, 'thread-internal-marker', 'hiddenCode'):
        expect(detail.get_by_text(marker, exact=False)).to_have_count(0)
    expect(detail.locator('img')).to_have_count(0)
    expect(detail.get_by_role('link', name='변경사항 보기')).to_have_attribute('href', f'/apps/{APP}/git')
    detail.get_by_role('radio', name='상세 개발').check()
    expect(detail.get_by_role('link', name='src/example.ts')).to_have_attribute('href', f'/apps/{APP}/code?file=src%2Fexample.ts')
    expect(detail.get_by_text(RAW)).to_have_count(0)
    detail.get_by_role('button', name='상세 실행 로그 보기').click()
    expect(detail.get_by_label('원본 실행 출력')).to_have_text(RAW)
    expect_status(page, ERROR)
    page.reload()
    expect(detail.get_by_role('radio', name='원본 로그')).to_be_checked()
    expect(detail.get_by_label('원본 실행 출력')).to_have_text(RAW)
    detail.get_by_role('link', name='로그 메뉴에서 보기').click()
    expect(page.get_by_role('textbox', name='로그 검색')).to_have_value(JOB)
    expect_status(page, RAW)
    assert ['summary'] in fixture.streams
    page.goto(f'{base}/apps/{APP}/develop')
    detail.get_by_role('radio', name='자연어 요약').check()


def exercise_composer(page, fixture):
    prompt = page.get_by_role('textbox', name='개발 요청')
    button = page.get_by_role('button', name='작업 실행')
    prompt.fill('   ')
    prompt.press('Enter')
    assert fixture.posts == []
    prompt.fill('첫 줄')
    prompt.press('End')
    prompt.press('Shift+Enter')
    page.keyboard.insert_text('둘째 줄')
    expect(prompt).to_have_value('첫 줄\n둘째 줄')
    prompt.dispatch_event('compositionstart')
    prompt.dispatch_event('keydown', {'key': 'Enter', 'isComposing': True})
    prompt.dispatch_event('compositionend')
    prompt.dispatch_event('keydown', {'key': 'Enter', 'keyCode': 229})
    prompt.dispatch_event('keydown', {'key': 'Enter'})
    prompt.dispatch_event('keyup', {'key': 'Enter'})
    prompt.dispatch_event('keydown', {'key': 'Enter', 'repeat': True})
    assert fixture.posts == []
    expect(button).to_be_enabled()
    prompt.evaluate("el => { el.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true, cancelable: true})); el.form.requestSubmit(); }")
    expect_status(page, '개발 요청이 백엔드 작업 큐에 등록되었습니다.')
    expect(prompt).to_have_value('')
    assert len(fixture.posts) == 1 and fixture.posts[0]['prompt'] == '첫 줄\n둘째 줄'
    assert parse_qs(urlsplit(page.url).query)['job'] == [JOB]

    fixture.failed_post = True
    long_draft = '\n'.join(f'여러 줄 붙여넣기 {index}' for index in range(25))
    prompt.focus()
    page.keyboard.insert_text(long_draft)
    expect(prompt).to_have_value(long_draft)
    assert prompt.evaluate('el => el.scrollHeight > el.clientHeight && el.clientHeight <= 260')
    button.click()
    expect(page.get_by_role('alert').get_by_text('현재 작업 상태 또는 다른 실행과 충돌했습니다.', exact=False)).to_be_visible()
    expect(prompt).to_have_value(long_draft)
    expect(page.get_by_text(ERROR, exact=True)).to_be_hidden()
    page.get_by_text('상세 오류 보기', exact=True).click()
    expect_status(page, ERROR)
    assert len(fixture.posts) == 2 and fixture.posts[-1]['prompt'] == long_draft
    fixture.failed_post = False


def exercise_other_forms(page, base, fixture):
    page.goto(f'{base}/apps/{APP}/agents')
    page.get_by_role('button', name='backend_developer', exact=False).click()
    prompt = page.get_by_role('textbox', name='이 에이전트에 요청할 작업')
    prompt.fill('에이전트 실행\n범위 확인')
    expect(page.get_by_role('button', name='작업 요청', exact=True)).to_be_enabled()
    prompt.press('Enter')
    expect_status(page, '역할별 작업이 백엔드 큐에 등록되었습니다.')
    expect(prompt).to_have_value('')
    assert len(fixture.posts) == 3 and fixture.posts[-1]['prompt'] == '에이전트 실행\n범위 확인'

    page.goto(f'{base}/apps/{APP}')
    page.get_by_text('상위·하위 작업과 실행 준비', exact=True).click()
    goal = page.get_by_role('textbox', name='목표', exact=True)
    goal.fill('계획 목표\n추가 검토')
    expect(page.get_by_role('button', name='계획 확인')).to_be_enabled()
    goal.press('Enter')
    expect_status(page, '실행 없는 준비 계획을 조회했습니다.')
    expect(goal).to_have_value('')
    expect(page.get_by_role('button', name='작업 제출', exact=True)).to_be_disabled()
    assert fixture.plan_posts == [{'goal': '계획 목표\n추가 검토'}]
    assert len(fixture.posts) == 3


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', required=True, help='isolated App Studio frontend URL')
    args = parser.parse_args()
    base = args.base_url.rstrip('/')
    os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(Path(__file__).resolve().parents[2] / 'data/browsers'))
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=['--no-sandbox'])
        page = browser.new_page()
        try:
            fixture = Fixtures()
            page.route('**/api/**', fixture.dispatch)
            exercise_views(page, base, fixture)
            exercise_composer(page, fixture)
            exercise_other_forms(page, base, fixture)
        finally:
            browser.close()
    print('PASS: response modes, SSE rendering, logs, IME, multiline, duplicate request guard, draft retention, Agents and Hierarchy plan')


if __name__ == '__main__':
    main()
