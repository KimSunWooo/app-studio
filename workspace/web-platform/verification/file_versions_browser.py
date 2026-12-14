"""Exercise file restore or terminal reconnection in an owned local fixture."""
import argparse
import json
import os
import re
from pathlib import Path
import shutil
import socket
import subprocess
import tempfile
import time

import httpx
import psutil
from playwright.sync_api import expect, sync_playwright

from hierarchy_validation_runtime import ROOT, isolated_backend


def free_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def check_browser(base, fixture, app_id, token):
    os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(ROOT / 'data/browsers'))
    errors = []
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={'width': 1100, 'height': 850})
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(f'{base}/apps/{app_id}/code')
            page.get_by_label('로컬 운영자 토큰').fill(token)
            page.get_by_role('button', name='App Studio 시작').click()
            page.get_by_role('button', name='README.md', exact=True).press('Enter')
            page.get_by_role('button', name='텍스트 편집기로 전환').press('Enter')
            editor = page.get_by_role('textbox', name='파일 내용', exact=True)
            editor.fill('Edited through the browser.\n')
            page.get_by_role('button', name='저장', exact=True).press('Enter')
            expect(page.get_by_role('status').filter(has_text='파일이 저장되었습니다.')).to_be_visible()
            summary = page.get_by_text('파일 버전 복원', exact=True)
            summary.press('Enter')
            page.get_by_role('button', name=re.compile(r'^버전 \d+ ·')).first.press('Enter')
            expect(page.get_by_role('textbox', name=re.compile(r'^버전 \d+ 내용$'))).to_have_value('# Original browser fixture\n')
            apply = page.get_by_role('button', name='선택한 버전 복원', exact=True)
            editor.fill('Unsaved draft\n')
            expect(apply).to_be_disabled()
            editor.fill('Edited through the browser.\n')
            page.once('dialog', lambda dialog: dialog.dismiss())
            apply.press('Enter')
            expect(editor).to_have_value('Edited through the browser.\n')
            page.once('dialog', lambda dialog: dialog.accept())
            apply.press('Enter')
            expect(page.get_by_role('status').filter(has_text='선택한 버전을 복원했습니다.')).to_be_visible()
            expect(summary).to_be_focused()
            expect(editor).to_have_value('# Original browser fixture\n')
            assert fixture.read_text() == '# Original browser fixture\n'
            expect(page.get_by_role('button', name=re.compile(r'^버전 \d+ ·'))).to_have_count(2)
            assert not errors, errors
        finally:
            browser.close()
    return {'status': 'PASS', 'keyboard': True, 'unsigned_draft_guard': True, 'cancel_then_restore': True,
            'focus_returns_to_summary': True, 'undo_version_preserved': True, 'page_errors': errors}


def check_terminal(base, app_id, token):
    os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(ROOT / 'data/browsers'))
    errors = []
    sockets = []
    marker = 'browser_fixture_held'
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            page = browser.new_page(viewport={'width': 1100, 'height': 850})
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.add_init_script("""{
              const NativeWebSocket = window.WebSocket;
              window.WebSocket = class extends NativeWebSocket {
                constructor(url, ...args) {
                  super(url, ...args);
                  if (new URL(url).pathname.endsWith('/terminal')) {
                    window.fixtureTerminalSocket = this;
                  }
                }
              };
            }""")

            def observe(ws):
                if '/terminal' in ws.url:
                    state = {'ws': ws, 'chunks': []}
                    sockets.append(state)
                    ws.on('framereceived', lambda payload: state['chunks'].append(payload) if isinstance(payload, str) else None)

            def shell_identity(index, setup=False):
                terminal = page.locator('.xterm-helper-textarea')
                expect(terminal).to_be_focused()
                if setup:
                    page.keyboard.type(f'studio_fixture_marker={marker}')
                    page.keyboard.press('Enter')
                # Match expanded shell output and exclude the echoed printf command.
                page.keyboard.type("printf '\\nPTY_RESULT=%s:%s\\n' \"$$\" \"$studio_fixture_marker\"")
                page.keyboard.press('Enter')
                deadline = time.monotonic() + 6
                while time.monotonic() < deadline:
                    if index < len(sockets):
                        found = re.search(r'(?:^|\n)PTY_RESULT=(\d+):([^\r\n]*)\r?\n', ''.join(sockets[index]['chunks']))
                        if found:
                            return int(found.group(1)), found.group(2)
                    page.wait_for_timeout(40)
                raise AssertionError('Expected actual expanded shell output was not observed.')

            page.on('websocket', observe)
            page.goto(f'{base}/apps/{app_id}/terminal')
            page.get_by_label('로컬 운영자 토큰').fill(token)
            page.get_by_role('button', name='App Studio 시작').click()
            connect = page.get_by_role('button', name='터미널 연결', exact=True)
            status = page.get_by_role('status').filter(has_text='프로젝트 터미널 연결됨')
            connect.press('Enter')
            expect(status).to_be_visible()
            pid, value = shell_identity(0, setup=True)
            assert value == marker
            birth = psutil.Process(pid).create_time()
            page.reload(wait_until='domcontentloaded')
            connect.press('Enter')
            expect(status).to_be_visible()
            resumed = shell_identity(1)
            assert resumed == (pid, marker)
            assert psutil.Process(pid).create_time() == birth
            with page.expect_response(lambda response: response.request.method == 'DELETE' and response.url.endswith('/terminal')) as stopped:
                page.get_by_role('button', name='세션 종료', exact=True).press('Enter')
            assert stopped.value.ok and stopped.value.json() == {'terminated': True}
            expect(page.get_by_role('status').filter(has_text='세션 종료')).to_be_visible()
            records = page.request.get(f'{base}/api/apps/{app_id}/audit').json()
            assert len([entry for entry in records if entry['operation'] == 'terminal.open']) == 1
            assert len([entry for entry in records if entry['operation'] == 'terminal.reattach']) == 1
            assert any(entry['operation'] == 'terminal.close' and json.loads(entry['data'])['reason'] == 'operator_close' for entry in records)
            assert marker not in json.dumps(records)
            assert len(sockets) == 2
            # CDP discards the old document's socket during reload. Check the
            # currently attached browser socket directly after operator stop.
            page.wait_for_function('window.fixtureTerminalSocket?.readyState === WebSocket.CLOSED')
            assert not psutil.pid_exists(pid) or psutil.Process(pid).create_time() != birth
            assert not errors, errors
        finally:
            browser.close()
    return {'status': 'PASS', 'production_chromium': True, 'same_pid_after_reload': True,
            'shell_variable_preserved': True, 'explicit_termination': True, 'audit_without_shell_content': True,
            'observed_websockets': 2, 'active_socket_closed': True, 'no_owned_shell_left': True, 'page_errors': errors}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--terminal', action='store_true')
    args = parser.parse_args()
    (ROOT / 'data').mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='file-versions-', dir=ROOT / 'data') as temporary:
        work = Path(temporary)
        frontend = work / 'frontend'
        source = ROOT / 'frontend'
        shutil.copytree(source, frontend, ignore=shutil.ignore_patterns('node_modules', '.next', '*.tsbuildinfo', 'verification', '.env*'))
        (frontend / 'node_modules').symlink_to(source / 'node_modules', target_is_directory=True)
        backend_port, frontend_port = free_port(), free_port()
        assert backend_port != frontend_port
        base = f'http://127.0.0.1:{frontend_port}'
        env = {**os.environ, 'NEXT_TELEMETRY_DISABLED': '1', 'STUDIO_API_BASE': f'http://127.0.0.1:{backend_port}'}
        subprocess.run(['npm', 'run', 'build'], cwd=frontend, env=env, check=True, timeout=120)
        directory = work / 'state'
        fixture = work / 'project' / 'README.md'
        fixture.parent.mkdir()
        fixture.write_text('# Original browser fixture\n')
        label = 'terminal-browser' if args.terminal else 'file-versions'
        with isolated_backend(directory, backend_port, frontend_port, label):
            token = (directory / 'admin-token').read_text().strip()
            with httpx.Client(base_url=env['STUDIO_API_BASE'], headers={'Origin': base}, trust_env=False, timeout=5) as api:
                api.post('/api/auth/login', json={'token': token}).raise_for_status()
                app = api.post('/api/apps', json={'name': 'Owned editor verification', 'path': str(fixture.parent)}).raise_for_status().json()
                settings = {'permissions': {'edit': True}}
                if args.terminal:
                    settings = {'permissions': {'terminal': True, 'execute': True}, 'isolation': 'trusted'}
                api.patch(f'/api/apps/{app["id"]}', json={'settings': settings, 'confirm_permissions': True}).raise_for_status()
            with (work / 'frontend.log').open('w+') as log:
                node = subprocess.Popen(['node', 'node_modules/next/dist/bin/next', 'start', '-H', '127.0.0.1',
                                         '-p', str(frontend_port)], cwd=frontend, env=env, stdout=log, stderr=subprocess.STDOUT)
                try:
                    with httpx.Client(trust_env=False, timeout=1) as client:
                        deadline = time.monotonic() + 15
                        while node.poll() is None and time.monotonic() < deadline:
                            try:
                                if client.get(base).status_code < 500:
                                    break
                            except httpx.HTTPError:
                                pass
                            time.sleep(0.15)
                        else:
                            log.seek(0)
                            raise RuntimeError('Frontend startup failed: ' + log.read()[-1000:])
                    result = check_terminal(base, app['id'], token) if args.terminal else check_browser(base, fixture, app['id'], token)
                finally:
                    if node.poll() is None:
                        node.terminate()
                        try:
                            node.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            node.kill()
                            node.wait(timeout=5)
        if args.terminal:
            for port in (backend_port, frontend_port):
                with socket.socket() as sock:
                    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                    sock.bind(('127.0.0.1', port))
            result['server_ports_released'] = True
            report = ROOT / 'docs/evidence/local-terminal-browser.json'
            report.write_text(json.dumps(result, indent=2) + '\n')
        print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
