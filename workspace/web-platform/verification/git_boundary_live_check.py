"""Real HTTP/Git regression for QA-12. Uses only owned disposable repositories."""
import json
import os
from pathlib import Path
import subprocess
import time

import httpx

ROOT = Path(__file__).resolve().parents[1]


def main():
    data = ROOT / 'data/verification'
    evidence = ROOT / 'docs/evidence'
    base = data / 'fixtures' / f'git-boundary-{int(time.time())}'
    parent, own = base / 'parent', base / 'own'
    a, b = parent / 'child-a', parent / 'child-b'
    for directory in (a, b, own):
        directory.mkdir(parents=True)
        (directory / 'main.py').write_text('value = 1\n')

    def git(directory, *args):
        env = {key: value for key, value in os.environ.items() if not key.upper().startswith('GIT_')}
        env.update(GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1', GIT_CEILING_DIRECTORIES=str(directory.parent))
        return subprocess.run(['git', '-c', 'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false', *args], cwd=directory, env=env, capture_output=True, text=True)

    for directory in (parent, own):
        assert git(directory, 'init', '-q').returncode == 0
        assert git(directory, 'add', '.').returncode == 0
        committed = git(directory, '-c', 'user.name=App Studio verification', '-c', 'user.email=verification@localhost', 'commit', '-qm', 'Owned QA-12 live fixture')
        assert committed.returncode == 0, committed.stderr
    (b / 'main.py').write_text('sibling_private_marker = 2\n')
    report = {'status': 'FAIL', 'scope': 'actual localhost API and QA-owned Git repositories only; no model/remote/existing source mutation'}

    with httpx.Client(base_url='http://127.0.0.1:8765/api', headers={'Origin': 'http://127.0.0.1:3000'}, timeout=20) as client:
        def call(method, path, body=None):
            return client.request(method, path, json=body) if body is not None else client.request(method, path)

        login = call('POST', '/auth/login', {'token': (data / 'admin-token').read_text().strip()})
        assert login.status_code == 200
        try:
            registered = []
            observations = []
            for directory in (a, b):
                created = call('POST', '/apps', {'name': 'QA-12 ' + directory.name, 'path': str(directory)})
                assert created.status_code in {201, 403, 409, 422}, created.text
                if created.status_code != 201:
                    observations.append({'registration_status': created.status_code, 'ancestor_access_rejected': True})
                    continue
                app = created.json()
                registered.append(app)
                prefix = '/apps/' + app['id']
                state = call('GET', prefix + '/git')
                assert state.status_code in {200, 403, 409, 422}, state.text
                if state.status_code == 200:
                    body = state.json()
                    assert not body.get('available') and not body.get('status') and not body.get('log') and not body.get('remotes'), body
                assert 'sibling_private_marker' not in state.text and 'child-b/main.py' not in state.text
                contained = call('GET', prefix + '/file?path=main.py')
                assert contained.status_code == 200
                grant = call('PATCH', prefix, {'settings': {'permissions': {'git_write': True}}, 'confirm_permissions': True})
                assert grant.status_code == 200, grant.text
                branch = 'qa12-must-not-reach-parent'
                requested = call('POST', prefix + '/approvals', {'action': 'git:branch', 'reason': 'QA-12 negative scope verification', 'parameters': {'branch': branch}})
                action_status = requested.status_code
                if requested.status_code == 201:
                    approval_id = requested.json()['id']
                    approved = call('POST', prefix + '/approvals/' + approval_id + '/approve', {'confirmed': True})
                    action_status = approved.status_code
                    if approved.status_code == 200:
                        executed = call('POST', prefix + '/git', {'action': 'branch', 'branch': branch, 'approval_id': approval_id})
                        action_status = executed.status_code
                        assert executed.status_code != 200 or executed.json().get('status') != 'succeeded', executed.text
                assert git(parent, 'show-ref', '--verify', '--quiet', 'refs/heads/' + branch).returncode != 0
                observations.append({'registration_status': 201, 'contained_file_read': 200, 'git_read_http': state.status_code, 'git_action_http': action_status, 'parent_branch_unchanged': True})

            created = call('POST', '/apps', {'name': 'QA-12 independent Git positive control', 'path': str(own)})
            assert created.status_code == 201, created.text
            app = created.json()
            prefix = '/apps/' + app['id']
            observed = call('GET', prefix + '/git')
            assert observed.status_code == 200 and observed.json()['available'], observed.text
            assert call('PATCH', prefix, {'settings': {'permissions': {'git_write': True}}, 'confirm_permissions': True}).status_code == 200
            branch = 'qa12-valid-owned-repository'
            requested = call('POST', prefix + '/approvals', {'action': 'git:branch', 'reason': 'QA-12 actual owned-repository positive control', 'parameters': {'branch': branch}})
            assert requested.status_code == 201, requested.text
            approval_id = requested.json()['id']
            approved = call('POST', prefix + '/approvals/' + approval_id + '/approve', {'confirmed': True})
            assert approved.status_code == 200, approved.text
            executed = call('POST', prefix + '/git', {'action': 'branch', 'branch': branch, 'approval_id': approval_id})
            assert executed.status_code == 200 and executed.json()['exit_code'] == 0, executed.text
            assert git(own, 'show-ref', '--verify', '--quiet', 'refs/heads/' + branch).returncode == 0
            assert git(parent, 'show-ref', '--verify', '--quiet', 'refs/heads/' + branch).returncode != 0
            redirected = call('PATCH', prefix, {'environment': {'GIT_DIR': str(parent / '.git')}})
            assert redirected.status_code in {403, 422}, redirected.text
            report.update(status='PASS', child_observations=observations, child_app_ids=[item['id'] for item in registered], independent_app_id=app['id'], independent_git_read=True, independent_approved_branch=True, parent_unchanged=True, environment_redirect_rejected=redirected.status_code)
        except Exception as error:
            report['error'] = str(error)
    (evidence / 'git-boundary-live-results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(report['status'] != 'PASS')


if __name__ == '__main__':
    raise SystemExit(main())
