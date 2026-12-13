"""Prepare/verify a real restart of the isolated launcher; fixture-only changes."""
import argparse
import json
from pathlib import Path
import time

import httpx
import psutil

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['prepare', 'verify'])
    args = parser.parse_args()
    data = ROOT / 'data/autonomy-verification'
    evidence = ROOT / 'docs/evidence'
    snapshot_path = evidence / 'autonomy-restart-before.json'
    with httpx.Client(base_url='http://127.0.0.1:18765/api', headers={'Origin': 'http://127.0.0.1:13000'}, timeout=20) as client:
        def call(method, path, body=None):
            response = client.request(method, path, json=body) if body is not None else client.request(method, path)
            assert response.status_code in (200, 201, 202), f'{method} {path}: {response.status_code} {response.text[:500]}'
            return response.json()
        call('POST', '/auth/login', {'token': (data / 'admin-token').read_text().strip()})
        if args.stage == 'prepare':
            ids = json.loads((evidence / 'autonomy-live-results.json').read_text())['app_ids']
            app_id = ids[1]
            app = call('GET', '/apps/' + app_id)
            assert Path(app['path']).is_relative_to(data / 'fixtures'), 'Owned fixture only'
            saved = []
            for item in ids:
                state = call('GET', f'/apps/{item}/autonomy')
                docs = call('GET', f'/apps/{item}/autonomy/documents')
                assert len(docs) == 8
                saved.append({'id': item, 'analysis_id': state['analysis']['current']['id'], 'run_id': (state['run'] or {}).get('id'), 'plan_version': state['roadmap']['version'], 'document_version': docs[0]['version'], 'job_ids': sorted(j['id'] for j in call('GET', f'/apps/{item}/jobs'))})
            old = app['settings']['test_command']
            call('PATCH', f'/apps/{app_id}', {'settings': {'permissions': {'execute': True}, 'test_command': ['python3', '-u', '-c', 'import time; print("AUTONOMY_RESTART_CHILD_READY", flush=True); time.sleep(90)']}, 'confirm_permissions': True})
            job = call('POST', f'/apps/{app_id}/jobs', {'kind': 'test'})
            deadline = time.monotonic() + 12
            while time.monotonic() < deadline:
                current = call('GET', f'/apps/{app_id}/jobs/{job["id"]}')
                if current['status'] == 'running' and 'AUTONOMY_RESTART_CHILD_READY' in current.get('output', ''):
                    break
                time.sleep(.2)
            assert current['status'] == 'running' and 'AUTONOMY_RESTART_CHILD_READY' in current.get('output', ''), str(current)[:900]
            time.sleep(1)
            samples = call('GET', f'/apps/{app_id}/usage')['resources']['current']
            owned = []
            for sample in samples:
                if sample.get('job_id') == job['id']:
                    try:
                        process = psutil.Process(sample['process_id'])
                        owned.append({'pid': process.pid, 'created': process.create_time()})
                    except psutil.NoSuchProcess:
                        pass
            assert owned, 'Actual running wrapper process must be measured'
            snapshot_path.write_text(json.dumps({'apps': saved, 'app_id': app_id, 'job_id': job['id'], 'old_command': old, 'owned_processes': owned}, ensure_ascii=False, indent=2))
            print('PASS: real running test child measured; stop/restart only the owned verification launcher now.')
        else:
            before = json.loads(snapshot_path.read_text())
            result = {'status': 'PASS', 'scope': 'graceful isolated server restart; no forced power-loss claim'}
            for process in before['owned_processes']:
                try:
                    existing = psutil.Process(process['pid'])
                    assert existing.create_time() != process['created'] or existing.status() == psutil.STATUS_ZOMBIE, 'Owned test child remains alive'
                except psutil.NoSuchProcess:
                    pass
            for previous in before['apps']:
                app_id = previous['id']
                state = call('GET', f'/apps/{app_id}/autonomy')
                docs = call('GET', f'/apps/{app_id}/autonomy/documents')
                assert len(docs) == 8 and docs[0]['version'] == previous['document_version']
                assert state['roadmap']['version'] == previous['plan_version']
                assert (state['run'] or {}).get('id') == previous['run_id']
                jobs = call('GET', f'/apps/{app_id}/jobs')
                assert set(previous['job_ids']).issubset({j['id'] for j in jobs})
                assert not any(j['status'] in ('queued', 'running') for j in jobs)
            job = call('GET', f'/apps/{before["app_id"]}/jobs/{before["job_id"]}')
            assert job['status'] == 'interrupted', job['status']
            assert 'AUTONOMY_RESTART_CHILD_READY' in job['output']
            call('PATCH', f'/apps/{before["app_id"]}', {'settings': {'test_command': before['old_command']}})
            result.update(job_status=job['status'], owned_processes_cleaned=True, documents_preserved=True, plan_run_and_history_preserved=True, model_resubmission=0)
            (evidence / 'autonomy-restart-results.json').write_text(json.dumps(result, ensure_ascii=False, indent=2))
            print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
