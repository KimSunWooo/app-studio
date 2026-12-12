"""Two-stage real restart validation. Stop/start the managed launcher between stages."""
import argparse
import json
from pathlib import Path
import time

import httpx

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['prepare', 'verify'])
    args = parser.parse_args()
    data = ROOT / 'data/verification'
    evidence = ROOT / 'docs/evidence'
    client = httpx.Client(base_url='http://127.0.0.1:8765/api', headers={'Origin': 'http://127.0.0.1:3000'}, timeout=10)

    def call(method, path, body=None):
        response = client.request(method, path, json=body) if body is not None else client.request(method, path)
        assert response.status_code in {200, 201, 202}, f'{method} {path}: {response.status_code} {response.text[:500]}'
        return response.json()

    call('POST', '/auth/login', {'token': (data / 'admin-token').read_text().strip()})
    if args.stage == 'prepare':
        apps = call('GET', '/apps')
        ids = json.loads((evidence / 'live-results.json').read_text())['app_ids']
        app = call('GET', '/apps/' + ids[1])
        old_command = app['settings']['test_command']
        call('PATCH', '/apps/' + app['id'], {'settings': {'test_command': ['python3', '-c', 'import time; print("RESTART_REAL_CHILD_READY",flush=True); time.sleep(45)']}})
        job = call('POST', f'/apps/{app["id"]}/jobs', {'kind': 'test'})
        for _ in range(100):
            current = call('GET', f'/apps/{app["id"]}/jobs/{job["id"]}')
            if 'RESTART_REAL_CHILD_READY' in current.get('output', ''):
                break
            time.sleep(.1)
        assert current['status'] == 'running' and 'RESTART_REAL_CHILD_READY' in current['output']
        preview = call('POST', f'/apps/{app["id"]}/preview/start')
        assert preview['status'] == 'running'
        snapshot = {'app_ids': [a['id'] for a in apps], 'job_id': job['id'], 'app_id': app['id'], 'old_command': old_command, 'preview': preview}
        (evidence / 'restart-before.json').write_text(json.dumps(snapshot, ensure_ascii=False, indent=2))
        print('PASS: actual running child and preview prepared; gracefully stop/restart the managed launcher now.')
    else:
        before = json.loads((evidence / 'restart-before.json').read_text())
        apps = call('GET', '/apps')
        assert set(before['app_ids']) <= {a['id'] for a in apps}
        job = call('GET', f'/apps/{before["app_id"]}/jobs/{before["job_id"]}')
        assert job['status'] == 'interrupted', job
        assert 'RESTART_REAL_CHILD_READY' in job['output']
        preview = call('GET', f'/apps/{before["app_id"]}/preview')
        assert preview['status'] == 'stopped' and not preview['healthy']
        assert call('GET', f'/apps/{before["app_id"]}')['active_job'] is None
        ids = json.loads((evidence / 'live-results.json').read_text())['app_ids']
        deployments = call('GET', f'/apps/{ids[0]}/deployments')
        assert deployments and not any(d['status'] == 'active' or d['healthy'] for d in deployments)
        ai = json.loads((evidence / 'actual-ai-job.json').read_text())
        recovered = call('GET', f'/apps/{ids[0]}/jobs/{ai["id"]}')
        assert recovered['session_id'] == ai['session_id'] and recovered['status'] == 'succeeded'
        logs = call('GET', f'/apps/{before["app_id"]}/logs')
        assert any(e.get('job_id') == before['job_id'] for e in logs)
        call('PATCH', '/apps/' + before['app_id'], {'settings': {'test_command': before['old_command']}})
        report = {'status': 'PASS', 'scope': 'actual graceful managed-server restart; not forced power-loss recovery', 'registry_count': len(apps), 'job_status': job['status'], 'preview_status': preview['status'], 'deployment_states': [d['status'] for d in deployments], 'ai_session_preserved': True, 'events_preserved': True}
        (evidence / 'restart-results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
        print(json.dumps(report, ensure_ascii=False, indent=2))
    client.close()


if __name__ == '__main__':
    main()
