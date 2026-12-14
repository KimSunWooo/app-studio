"""Verify pre-upgrade jobs in Chromium with a read-only backup of a local database."""

import argparse
import hashlib
import json
import os
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import httpx
from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_SIZE = 1_000


def readonly(path):
    return sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)


def prepare(source, target):
    with readonly(source) as original, sqlite3.connect(target) as copy:
        original.backup(copy)
        records = [json.loads(data) for data, in copy.execute('SELECT data FROM jobs')]
        legacy = [job for job in records if job['kind'] == 'ai' and job['status'] == 'succeeded'
                  and 'response_messages' not in job and 'item.completed' in (job.get('output') or '')]
        if not legacy:
            raise RuntimeError('A completed pre-upgrade Codex job is required')
        if any(job['status'] in {'queued', 'running'} for job in records):
            raise RuntimeError('Select a backup with only inactive jobs')
        copy.execute("UPDATE autonomy SET data=json_set(data,'$.settings.watch',json('false'), '$.settings.use_models',json('false'))")
        copy.execute('DELETE FROM sessions')
        fragment = '검증 전용 원시 출력.\n' * 5_000
        sample = dict(app_id=legacy[0]['app_id'], kind='test', status='succeeded', created_at='2000-01-01T00:00:00Z',
                      output=fragment)
        fixtures = [{**sample, 'id': f'archive-fixture-{index:04d}', 'exit_code': 0}
                    for index in range(ARCHIVE_SIZE)]
        fixtures[0].update(kind='review', status='awaiting_approval', exit_code=None)
        copy.executemany('INSERT INTO jobs(id,app_id,data) VALUES(?,?,?)', (
            (fixture['id'], fixture['app_id'], json.dumps(fixture, ensure_ascii=False)) for fixture in fixtures
        ))
    return legacy, len(records), len(fragment.encode()) * ARCHIVE_SIZE


def history_digest(path):
    """Compare saved rows, including their original text bytes, outside view adapters."""
    digest = hashlib.sha256()
    with readonly(path) as database:
        for sql in ('SELECT id,data FROM jobs ORDER BY id',
                    'SELECT id,app_id,job_id,type,data,created_at FROM events ORDER BY id',
                    'SELECT id,data FROM audits WHERE operation=? ORDER BY id'):
            for row in database.execute(sql, ('job.submit',) if '?' in sql else ()):
                digest.update(json.dumps(row).encode())
    return digest.hexdigest()


def free_port():
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        return probe.getsockname()[1]


@contextmanager
def service(argv, cwd, env, ready, log):
    with log.open('w') as output:
        child = subprocess.Popen(argv, cwd=cwd, env=env, stdout=output, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline and child.poll() is None:
                try:
                    if httpx.get(ready, timeout=1, trust_env=False).status_code == 200:
                        break
                except httpx.RequestError:
                    pass
                time.sleep(.15)
            else:
                raise RuntimeError(f'{log.name} did not become ready')
            yield
        finally:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
                try:
                    child.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    os.killpg(child.pid, signal.SIGKILL)
                    child.wait()


def exercise(front, data, legacy, raw_bytes, restart=False):
    with sync_playwright() as playwright, playwright.chromium.launch() as browser:
        context = browser.new_context(base_url=front, extra_http_headers={'Origin': front})
        client = context.request
        assert client.post('/api/auth/login', data={'token': (data / 'admin-token').read_text().strip()}).ok
        page = context.new_page()
        for saved in legacy:
            prefix = f'/api/apps/{saved["app_id"]}'
            job = client.get(f'{prefix}/jobs/{saved["id"]}').json()
            assert all(job.get(key) == saved.get(key) for key in ('id', 'status', 'agent', 'created_at', 'output', 'usage'))
            assert job['user_response']['messages'], 'Saved assistant evidence was not reconstructed'
        primary = legacy[0]
        app = primary['app_id']
        prefix = f'/api/apps/{app}'
        job_id = primary['id']
        page.goto(f'/apps/{app}/develop?job={job_id}', wait_until='domcontentloaded')
        detail = page.locator('.job-detail')
        expect(detail.get_by_role('radio', name='자연어 요약')).to_be_checked()
        thread = detail.get_by_label('에이전트 응답')
        expect(thread.locator('article').first).to_be_visible(timeout=15_000)
        natural = thread.inner_text()
        assert all(marker not in natural for marker in ('aggregated_output', 'thread.started', 'command_execution'))
        expect(detail.get_by_label('원본 실행 출력')).to_have_count(0)
        if restart:
            return {'response_hash': hashlib.sha256(natural.encode()).hexdigest()}
        expect(page.get_by_role('button', name='이전 작업 더 보기')).to_be_visible()
        initial_rows = page.locator('.job-list .job-item').count()
        page.get_by_role('button', name='이전 작업 더 보기').click()
        expect(page.locator('.job-list .job-item')).to_have_count(initial_rows + 50)
        detail.get_by_role('radio', name='원본 로그').check()
        expect(detail.get_by_label('원본 실행 출력')).to_contain_text('item.completed')
        detail.get_by_role('radio', name='자연어 요약').check()
        detail.get_by_role('link', name='로그 메뉴에서 보기').click()
        expect(page.get_by_role('textbox', name='로그 검색')).to_have_value(job_id)
        expect(page.locator('.event-console .event-line').first).to_be_visible()
        download = client.get(f'{prefix}/logs/download?job_id={job_id}')
        assert download.ok
        events = [json.loads(line) for line in download.text().splitlines() if line]
        assert events and all(row['job_id'] == job_id and row['app_id'] == app for row in events)
        assert any(row['type'] == 'output' and 'item.completed' in row['data']['text'] for row in events)
        page.goto(f'/apps/{app}/develop?job=archive-fixture-0000', wait_until='domcontentloaded')
        expect(detail.get_by_text('저장된 작업이 승인을 기다리고 있습니다.')).to_be_visible()
        expect(detail.get_by_text('승인 대기', exact=True)).to_be_visible()

        samples = []
        for _ in range(3):
            start = time.perf_counter()
            response = client.get(prefix + '/jobs?view=history')
            samples.append(round((time.perf_counter() - start) * 1000, 1))
            data_rows = response.json()
            assert response.ok and len(data_rows) >= ARCHIVE_SIZE
            assert all('output' not in row and 'user_response' not in row for row in data_rows)
            assert len(response.body()) < raw_bytes // 100
        return dict(response_hash=hashlib.sha256(natural.encode()).hexdigest(), recent_job_event_count=len(events),
                    archived_approval_state_visible=True,
                    archive_size=len(data_rows), history_response_bytes=len(response.body()), history_latency_ms=samples)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-db', type=Path, required=True)
    parser.add_argument('--frontend-build', type=Path, required=True)
    parser.add_argument('--evidence', type=Path, required=True)
    args = parser.parse_args()
    if not (args.frontend_build / '.next/BUILD_ID').is_file():
        parser.error('An isolated production build is required')
    with tempfile.TemporaryDirectory(prefix='studio-history-check-') as temporary:
        data = Path(temporary)
        db = data / 'studio.sqlite3'
        legacy, original_count, raw_bytes = prepare(args.source_db, db)
        before = history_digest(db)
        api_port, web_port = free_port(), free_port()
        assert api_port != web_port
        back, front = (f'http://127.0.0.1:{port}' for port in (api_port, web_port))
        env = {key: value for key, value in os.environ.items() if key in {'PATH', 'LANG', 'LC_ALL'}}
        env.update(STUDIO_DATA_DIR=str(data), STUDIO_API_BASE=back, STUDIO_FRONTEND_ORIGIN=front,
                   STUDIO_BACKEND_PORT=str(api_port), NEXT_TELEMETRY_DISABLED='1')
        os.environ['PLAYWRIGHT_BROWSERS_PATH'] = str(ROOT / 'data/browsers')
        api = [sys.executable, '-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1', '--port', str(api_port),
               '--timeout-graceful-shutdown', '5']
        web = ['node', 'node_modules/next/dist/bin/next', 'start', '-H', '127.0.0.1', '-p', str(web_port)]
        with service(web, args.frontend_build, env, front + '/apps', data / 'next.log'):
            with service(api, ROOT, env, back + '/health', data / 'first.log'):
                result = exercise(front, data, legacy, raw_bytes)
            with service(api, ROOT, env, back + '/health', data / 'restart.log'):
                after_restart = exercise(front, data, legacy, raw_bytes, restart=True)
        assert result['response_hash'] == after_restart['response_hash']
        assert before == history_digest(db)
        result.update(result='PASS', original_jobs=original_count, legacy_ai_jobs=len(legacy),
                      restart_consistent=True, job_and_event_rows_unchanged=True,
                      new_job_submissions=0, archive_fixture_raw_bytes=raw_bytes)
        args.evidence.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
        print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
