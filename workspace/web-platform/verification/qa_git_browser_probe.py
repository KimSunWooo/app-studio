"""Verify a real failing Git action is an error in the actual browser UI."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

import httpx
from playwright.sync_api import sync_playwright

PLATFORM = Path(__file__).resolve().parents[1]
os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(PLATFORM / 'data/browsers'))
base = PLATFORM / 'docs/evidence'
token = (PLATFORM / 'data/verification/admin-token').read_text().strip()
client = httpx.Client(base_url='http://127.0.0.1:8765/api', headers={'Origin': 'http://127.0.0.1:3000'}, timeout=10)
assert client.post('/auth/login', json={'token': token}).status_code == 200

with tempfile.TemporaryDirectory(prefix='qa-git-browser-', dir=base) as temporary:
    root = Path(temporary) / 'project'
    root.mkdir()
    (root / 'README.md').write_text('# QA owned unstaged fixture\n')
    subprocess.run(['git', 'init', '-q'], cwd=root, check=True)
    registered = client.post('/apps', json={'name': 'QA Git failure fixture', 'path': str(root)})
    assert registered.status_code == 201
    item = registered.json()
    app_id = item['id']
    assert client.patch('/apps/' + app_id, json={'settings': {'permissions': {'git_write': True}}, 'confirm_permissions': True}).status_code == 200
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            context = browser.new_context(viewport={'width': 1440, 'height': 1000})
            context.add_cookies([{'name': name, 'value': value, 'domain': '127.0.0.1', 'path': '/', 'httpOnly': True, 'sameSite': 'Strict'} for name, value in client.cookies.items()])
            page = context.new_page()
            page.goto(f'http://127.0.0.1:3000/apps/{app_id}/git', wait_until='networkidle')
            page.get_by_label('커밋 메시지', exact=True).fill('QA no staged files failure')
            page.get_by_role('button', name='승인 요청', exact=True).click()
            page.get_by_role('button', name='승인 및 실행', exact=True).click()
            page.get_by_role('alert').filter(has_text='실패').wait_for(timeout=10000)
            assert not page.get_by_text('승인된 Git 작업이 완료되었습니다.', exact=True).is_visible()
            page.screenshot(path=str(base / 'qa-git-failure.png'), full_page=True)
            report = {'status': 'PASS', 'failed_git_visible_as_error': True, 'false_success_message': False, 'scope': 'real browser/API, disposable QA-only repository; no remote operations'}
            print(json.dumps(report, indent=2))
            (base / 'qa-git-browser-probe.json').write_text(json.dumps(report, indent=2))
            browser.close()
    finally:
        removed = client.delete('/apps/' + app_id)
        assert removed.status_code == 200
client.close()
