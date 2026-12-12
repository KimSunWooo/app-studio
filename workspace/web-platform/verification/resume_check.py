"""Resume a real completed readonly Codex session, bound to its registered project."""
import json
from pathlib import Path
import time

import httpx

ROOT = Path(__file__).resolve().parents[1]


def main():
    evidence = ROOT / 'docs/evidence'
    old = json.loads((evidence / 'actual-review-job.json').read_text())
    app_id = old['app_id']
    client = httpx.Client(base_url='http://127.0.0.1:8765/api', headers={'Origin': 'http://127.0.0.1:3000'}, timeout=20)
    response = client.post('/auth/login', json={'token': (ROOT / 'data/verification/admin-token').read_text().strip()})
    assert response.status_code == 200
    response = client.post(f'/apps/{app_id}/jobs', json={'kind': 'review', 'agent': 'qa_reviewer', 'session_id': old['session_id'], 'prompt': 'Resume this same isolated local fixture session. Read calc.py and test_calc.py only and report whether multiply and its persistent regression tests are now present. Do not edit, delegate, run deployments or re-review the entire platform. This is a session-resume integration check, not production release approval.'})
    assert response.status_code == 202, response.text
    job = response.json()
    # The HTTP requester is closed while the backend continues the actual CLI job.
    client.close()
    with httpx.Client(base_url='http://127.0.0.1:8765/api', headers={'Origin': 'http://127.0.0.1:3000'}, timeout=20) as observer:
        assert observer.post('/auth/login', json={'token': (ROOT / 'data/verification/admin-token').read_text().strip()}).status_code == 200
        deadline = time.monotonic() + 150
        while time.monotonic() < deadline:
            job = observer.get(f'/apps/{app_id}/jobs/{job["id"]}').json()
            if job['status'] not in {'queued', 'running'}:
                break
            time.sleep(.4)
        (evidence / 'actual-resume-job.json').write_text(json.dumps(job, ensure_ascii=False, indent=2))
        assert job['status'] == 'succeeded' and job['exit_code'] == 0, str(job.get('error')) + job.get('output', '')[-1500:]
        assert job['session_id'] == old['session_id'], 'CLI session identity changed unexpectedly'
        assert job['changed_files'] == [], job['changed_files']
        print(json.dumps({'status': 'PASS', 'job_id': job['id'], 'same_session': True, 'read_only_changes': job['changed_files'], 'requester_closed_while_running': True}, indent=2))


if __name__ == '__main__':
    main()
