"""Verify editor/terminal keyboard boundaries and retry behavior in an isolated Chromium."""

import argparse
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

from ai_composer_response_ui import APP, Fixtures


class QA(Fixtures):
    post_status = None

    def dispatch(self, route):
        path = urlsplit(route.request.url).path.removeprefix(f'/api/apps/{APP}')
        if path == '':
            return self.reply(route, {'id': APP, 'name': 'Browser scope fixture', 'path': '/fixture', 'stack': [],
                                      'settings': {'permissions': dict(ai=True, edit=True, terminal=True, execute=True)}})
        if path == '/files':
            return self.reply(route, [{'type': 'file', 'name': 'fixture.txt', 'path': 'fixture.txt'}])
        if path == '/file':
            return self.reply(route, {'path': 'fixture.txt', 'content': '첫 줄', 'etag': 'fixture-v1'})
        if path == '/api/runtime':
            return self.reply(route, {'backend_port': 48742})
        if path == '/jobs' and route.request.method == 'POST' and self.post_status is not None:
            self.posts.append(route.request.post_data_json)
            if self.post_status == 403:
                return self.reply(route, {'detail': 'qa-permission-private-detail'}, status=403)
            return route.abort('internetdisconnected')
        return super().dispatch(route)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', required=True)
    args = parser.parse_args()
    base = args.base_url.rstrip('/') + f'/apps/{APP}'
    os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(Path(__file__).resolve().parents[2] / 'data/browsers'))
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(args=['--no-sandbox'])
        try:
            page = browser.new_page()
            page.set_default_timeout(8000)
            fixture = QA()
            page.route('**/api/**', fixture.dispatch)
            page.goto(base + '/code')
            page.get_by_role('button', name='fixture.txt').click()
            page.get_by_role('button', name='텍스트 편집기로 전환').click()
            code = page.get_by_role('textbox', name='파일 내용')
            code.press('End')
            code.press('Enter')
            page.keyboard.insert_text('둘째 줄')
            expect(code).to_have_value('첫 줄\n둘째 줄')
            expect(page.get_by_text('저장하지 않은 변경사항')).to_be_visible()

            inputs = []

            def record(message):
                event = json.loads(message)
                if event['type'] == 'input':
                    inputs.append(event['data'])

            page.route_web_socket(f'ws://127.0.0.1:48742/api/apps/{APP}/terminal', lambda socket: socket.on_message(record))
            page.goto(base + '/terminal')
            page.get_by_role('button', name='터미널 연결').click()
            expect(page.get_by_text('프로젝트 터미널 연결됨', exact=True)).to_be_visible()
            page.locator('.xterm-helper-textarea').press('Enter')
            page.wait_for_timeout(100)
            assert inputs == ['\r'], inputs
            assert fixture.posts == []
            print('PASS plain editor Enter is a newline; xterm terminal Enter is terminal input')

            page.goto(base + '/develop')
            prompt = page.get_by_role('textbox', name='개발 요청')
            send = page.get_by_role('button', name='작업 실행')
            draft = '권한과 연결을 확인합니다.\n둘째 줄'
            prompt.fill(draft)
            expect(send).to_be_enabled()
            fixture.post_status = 403
            prompt.press('Enter')
            expect(page.get_by_role('alert').get_by_text('프로젝트 권한이 필요합니다.', exact=False)).to_be_visible()
            expect(page.get_by_text('qa-permission-private-detail', exact=True)).to_be_hidden()
            expect(prompt).to_have_value(draft)
            fixture.post_status = 0
            send.click()
            expect(page.get_by_role('alert').get_by_text('App Studio에 연결할 수 없습니다.', exact=False)).to_be_visible()
            expect(prompt).to_have_value(draft)
            fixture.post_status = None
            prompt.press('Enter')
            expect(prompt).to_have_value('')
            assert [request['prompt'] for request in fixture.posts] == [draft] * 3
            print('PASS denied and offline submissions retain the draft; successful retry alone clears it')
        finally:
            browser.close()


if __name__ == '__main__':
    main()
