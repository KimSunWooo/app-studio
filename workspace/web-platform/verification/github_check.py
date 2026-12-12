"""Verify real read-only GitHub branch discovery and owned public-repo clone."""
import json
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]


def main():
    evidence = ROOT / 'docs/evidence'
    url = 'https://github.com/octocat/Hello-World.git'
    with httpx.Client(base_url='http://127.0.0.1:8765/api', headers={'Origin': 'http://127.0.0.1:3000'}, timeout=130) as client:
        assert client.post('/auth/login', json={'token': (ROOT / 'data/verification/admin-token').read_text().strip()}).status_code == 200
        auth = client.get('/github/status').json()
        branches = client.get('/github/branches', params={'url': url})
        if branches.status_code != 200:
            report = {'status': 'BLOCKED', 'stage': 'real remote branch discovery', 'http_status': branches.status_code, 'detail': branches.json(), 'cli_auth': auth, 'remote': url}
        else:
            heads = branches.json()
            assert any(head['name'] == 'master' for head in heads)
            cloned = client.post('/apps/github', json={'name': 'Public GitHub registration verification', 'url': url, 'branch': 'master'})
            if cloned.status_code != 201:
                report = {'status': 'BLOCKED', 'stage': 'real clone', 'http_status': cloned.status_code, 'detail': cloned.json(), 'cli_auth': auth, 'remote': url, 'heads': heads}
            else:
                app = cloned.json()
                root = Path(app['path'])
                assert root.is_relative_to(ROOT / 'data/verification/projects') and (root / '.git').is_dir()
                assert (root / 'README').is_file() or (root / 'README.md').is_file()
                assert not any(app['settings']['permissions'].values())
                git = client.get('/apps/' + app['id'] + '/git').json()
                assert git['branch'] == 'master' and git['log']
                pulls = client.get('/apps/' + app['id'] + '/git/pulls').json()
                report = {'status': 'PASS', 'scope': 'public remote read/clone only; no push/PR/comment/account mutation', 'app_id': app['id'], 'remote': url, 'heads': heads, 'branch': git['branch'], 'commit': git['log'][0]['hash'], 'cli_auth': auth, 'pull_requests': {'status': 'PASS' if pulls.get('available') else 'BLOCKED', 'available': pulls.get('available'), 'observed_count': len(pulls.get('items', [])) if pulls.get('available') else None, 'error': pulls.get('error')}}
    (evidence / 'github-results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(report['status'] != 'PASS')


if __name__ == '__main__':
    raise SystemExit(main())
