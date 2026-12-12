"""Build an owned FROM-scratch image through the actual configured Docker profile.

No base-image pull, RUN command, container start, remote daemon or production update.
Leaves the tiny verification image under its recorded unique tag for inspection.
"""
import json
from pathlib import Path
import subprocess
import time

import httpx

ROOT = Path(__file__).resolve().parents[1]


def main():
    data, evidence = ROOT / 'data/verification', ROOT / 'docs/evidence'
    fixture = data / 'fixtures' / f'docker-{int(time.time())}'
    fixture.mkdir(parents=True)
    tag = 'app-studio-verification:' + str(int(time.time()))
    docker = ['docker', '--host', 'unix:///var/run/docker.sock']
    assert subprocess.run([*docker, 'image', 'inspect', tag], capture_output=True).returncode != 0, 'Never replace an existing image tag'
    (fixture / 'Dockerfile').write_text('FROM scratch\nLABEL purpose="isolated App Studio build verification"\nCOPY index.html /index.html\n')
    (fixture / 'index.html').write_text('<!doctype html><title>Isolated Docker build fixture</title><p>Actual local build, no container execution.</p>')
    subprocess.run(['git', 'init', '-q'], cwd=fixture, check=True)
    with httpx.Client(base_url='http://127.0.0.1:8765/api', headers={'Origin': 'http://127.0.0.1:3000'}, timeout=30) as client:
        assert client.post('/auth/login', json={'token': (data / 'admin-token').read_text().strip()}).status_code == 200
        response = client.post('/apps', json={'name': 'Actual Docker build fixture', 'path': str(fixture), 'kind': 'backend'})
        assert response.status_code == 201, response.text
        app = response.json()
        prefix = '/apps/' + app['id']
        command = [*docker, 'build', '--network=none', '--pull=false', '--no-cache', '-t', tag, '.']
        response = client.patch(prefix, json={'settings': {'docker_build_command': command, 'isolation': 'trusted', 'permissions': {'execute': True}, 'timeout_seconds': 90}, 'confirm_permissions': True})
        assert response.status_code == 200, response.text
        response = client.post(prefix + '/jobs', json={'kind': 'build', 'profile': 'docker'})
        assert response.status_code == 202, response.text
        job = response.json()
        end = time.monotonic() + 100
        while time.monotonic() < end:
            job = client.get(prefix + '/jobs/' + job['id']).json()
            if job['status'] not in {'queued', 'running'}:
                break
            time.sleep(.3)
        (evidence / 'actual-docker-job.json').write_text(json.dumps(job, ensure_ascii=False, indent=2))
        inspected = subprocess.run([*docker, 'image', 'inspect', '--format', '{{.Id}}', tag], capture_output=True, text=True)
        if job['status'] == 'succeeded' and job['exit_code'] == 0 and inspected.returncode == 0:
            report = {'status': 'PASS', 'job_id': job['id'], 'app_id': app['id'], 'image_tag': tag, 'image_id': inspected.stdout.strip(), 'actual_docker_profile': True, 'scope': 'FROM scratch + COPY only; no pull, RUN, container start or production deployment', 'limit': 'trusted local Docker profile; shared daemon CPU/RAM not attributed to the CLI child'}
        else:
            report = {'status': 'BLOCKED', 'job_status': job['status'], 'exit_code': job.get('exit_code'), 'error': job.get('error'), 'output': job.get('output', '')[-2000:]}
        # Revoke the fixture's broad trusted-host permission after this one actual build.
        response = client.patch(prefix, json={'settings': {'isolation': 'sandbox', 'permissions': {'execute': False}}})
        assert response.status_code == 200, response.text
    (evidence / 'docker-results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(report['status'] != 'PASS')


if __name__ == '__main__':
    raise SystemExit(main())
