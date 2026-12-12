"""Independent QA-12 matrix with real temporary Git and no remote/model calls."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from unittest.mock import patch

from fastapi.testclient import TestClient
from backend.main import create_app

base = Path(__file__).resolve().parents[1] / 'docs/evidence'


def git(root, *args):
    return subprocess.run(['git', '-c', 'core.hooksPath=/dev/null', '-c', 'commit.gpgsign=false', *args], cwd=root, capture_output=True, text=True, check=True)


def repository(directory):
    directory.mkdir()
    (directory / 'main.py').write_text('value = 1\n')
    git(directory, 'init', '-q')
    git(directory, 'add', '.')
    git(directory, '-c', 'user.name=QA fixture', '-c', 'user.email=qa@localhost', 'commit', '-qm', 'QA baseline')
    return directory


with tempfile.TemporaryDirectory(prefix='qa-git-boundary-', dir=base) as temporary:
    directory = Path(temporary)
    positive = repository(directory / 'positive')
    foreign = repository(directory / 'foreign')
    home = directory / 'controlled-home'
    home.mkdir()
    marker = directory / 'unsafe-helper-marker'
    executable = directory / 'unsafe-helper'
    executable.write_text('#!/bin/sh\nprintf unsafe > ' + str(marker) + '\n')
    executable.chmod(0o700)
    (home / '.gitconfig').write_text('[user]\n name = QA Benign Identity\n email = qa-author@localhost\n[include]\n path = ' + str(directory / 'unused-include') + '\n[core]\n fsmonitor = ' + str(executable) + '\n hooksPath = ' + str(directory) + '\n')
    (directory / 'unused-include').write_text('[alias]\n bad = !' + str(executable) + '\n')
    injected = {'HOME': str(home), 'GIT_DIR': str(foreign / '.git'), 'GIT_WORK_TREE': str(foreign),
                'GIT_INDEX_FILE': str(foreign / '.git/index'), 'GIT_CONFIG_COUNT': '1',
                'GIT_CONFIG_KEY_0': 'core.fsmonitor', 'GIT_CONFIG_VALUE_0': str(executable),
                'GIT_CONFIG_GLOBAL': str(home / '.gitconfig')}
    app = create_app(directory / 'control', testing=True)
    with TestClient(app, headers={'origin': 'http://testserver'}) as client:
        assert client.post('/api/auth/login', json={'token': app.state.auth.token}).status_code == 200
        item = client.post('/api/apps', json={'name': 'QA positive owned repository', 'path': str(positive)}).json()
        prefix = '/api/apps/' + item['id']
        assert client.patch(prefix, json={'settings': {'permissions': {'git_write': True}}, 'confirm_permissions': True}).status_code == 200

        def approved(action, parameters):
            response = client.post(prefix + '/approvals', json={'action': 'git:' + action, 'reason': 'QA only exact local operation', 'parameters': parameters})
            assert response.status_code == 201, response.text
            approval = response.json()['id']
            assert client.post(prefix + '/approvals/' + approval + '/approve', json={'confirmed': True}).status_code == 200
            return approval

        with patch.dict(os.environ, injected):
            safe_read = client.get(prefix + '/git')
            assert safe_read.status_code == 200 and safe_read.json()['available']
            branch_approval = approved('branch', {'branch': 'qa-owned-positive'})
            branch_result = client.post(prefix + '/git', json={'action': 'branch', 'branch': 'qa-owned-positive', 'approval_id': branch_approval})
        assert branch_result.json()['exit_code'] == 0
        own_branch = git(positive, 'show-ref', '--verify', 'refs/heads/qa-owned-positive').returncode == 0
        foreign_branch = subprocess.run(['git', 'show-ref', '--verify', '--quiet', 'refs/heads/qa-owned-positive'], cwd=foreign).returncode == 0
        (positive / 'main.py').write_text('value = 2\n')
        git(positive, 'add', 'main.py')
        with patch.dict(os.environ, injected):
            commit_approval = approved('commit', {'message': 'QA real owned commit'})
            commit_result = client.post(prefix + '/git', json={'action': 'commit', 'message': 'QA real owned commit', 'approval_id': commit_approval})
        author = git(positive, 'log', '-1', '--format=%an|%ae').stdout.strip()

        swap_approval = approved('branch', {'branch': 'qa-after-swap'})
        (positive / '.git').rename(directory / 'retired-metadata')
        shutil.copytree(foreign / '.git', positive / '.git')
        swapped = client.post(prefix + '/git', json={'action': 'branch', 'branch': 'qa-after-swap', 'approval_id': swap_approval})

        cases = {}
        for name in ('foreign-pointer', 'metadata-symlink', 'metadata-hardlink', 'metadata-fifo', 'alternates', 'commondir', 'standard-filter', 'local-include'):
            root = repository(directory / name)
            metadata = root / '.git'
            if name == 'foreign-pointer':
                metadata.rename(directory / (name + '-original'))
                metadata.write_text('gitdir: ' + str(foreign / '.git') + '\n')
            elif name == 'metadata-symlink':
                (metadata / 'HEAD').rename(metadata / 'HEAD-owned')
                (metadata / 'HEAD').symlink_to(foreign / '.git/HEAD')
            elif name == 'metadata-hardlink':
                os.link(metadata / 'config', directory / 'shared-config-link')
            elif name == 'metadata-fifo':
                (metadata / 'config').rename(metadata / 'config-owned')
                os.mkfifo(metadata / 'config')
            elif name == 'alternates':
                (metadata / 'objects/info/alternates').write_text(str(foreign / '.git/objects') + '\n')
            elif name == 'commondir':
                (metadata / 'commondir').write_text(str(foreign / '.git') + '\n')
            elif name == 'standard-filter':
                with (metadata / 'config').open('a') as handle:
                    handle.write('\n[filter "qa"]\n clean = ' + str(executable) + '\n')
            else:
                with (metadata / 'config').open('a') as handle:
                    handle.write('\n[include]\n path = ' + str(directory / 'unused-include') + '\n')
            registration = client.post('/api/apps', json={'name': 'QA ' + name, 'path': str(root)})
            assert registration.status_code == 201
            response = client.get('/api/apps/' + registration.json()['id'] + '/git')
            observed = response.json()
            cases[name] = {'available': observed.get('available'), 'blocked': observed.get('blocked'), 'has_reason': bool(observed.get('reason')), 'empty_siblings': not observed.get('status') and not observed.get('log') and not observed.get('remotes')}

        main = repository(directory / 'worktree-main')
        linked = directory / 'linked-worktree'
        git(main, 'worktree', 'add', '-qb', 'qa-linked', str(linked))
        separate = directory / 'separate-worktree'
        separate.mkdir()
        git(separate, 'init', '-q', '--separate-git-dir=' + str(directory / 'separate-metadata'))
        for name, root in (('linked-worktree', linked), ('shared-main-worktree', main), ('separate-worktree', separate)):
            registration = client.post('/api/apps', json={'name': 'QA ' + name, 'path': str(root)})
            assert registration.status_code == 201
            observed = client.get('/api/apps/' + registration.json()['id'] + '/git').json()
            cases[name] = {'available': observed.get('available'), 'blocked': observed.get('blocked'), 'has_reason': bool(observed.get('reason')), 'empty_siblings': not observed.get('status') and not observed.get('log') and not observed.get('remotes')}
        report = {'owned_branch_succeeded': own_branch and branch_result.json().get('status') == 'succeeded',
                  'foreign_branch_created': foreign_branch,
                  'owned_commit_succeeded': commit_result.json().get('status') == 'succeeded' and commit_result.json().get('exit_code') == 0,
                  'benign_global_author_preserved': author == 'QA Benign Identity|qa-author@localhost',
                  'unsafe_helpers_executed': marker.exists(), 'changed_identity_action_http_status': swapped.status_code,
                  'unsupported_metadata_cases': cases,
                  'scope': 'actual QA-owned local Git only; controlled HOME/env; no real global configuration, existing repository, model or remote touched'}
        report['status'] = 'PASS' if report['owned_branch_succeeded'] and not foreign_branch and report['owned_commit_succeeded'] and report['benign_global_author_preserved'] and not marker.exists() and swapped.status_code == 409 and all(not row['available'] and row['blocked'] and row['has_reason'] and row['empty_siblings'] for row in cases.values()) else 'FAIL'
        print(json.dumps(report, indent=2))
        (base / 'qa-git-boundary-probe.json').write_text(json.dumps(report, indent=2))
