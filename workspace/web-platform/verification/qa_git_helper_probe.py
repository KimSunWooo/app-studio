"""Probe a valid dotted Git filter subsection with a disposable external marker.

No real credential, repository, model or network is accessed. The helper copies
stdin to stdout and writes only one QA-owned marker outside the registered child.
"""
import json
from pathlib import Path
import subprocess
import tempfile

from fastapi.testclient import TestClient
from backend.main import create_app

base = Path(__file__).resolve().parents[1] / 'docs/evidence'
with tempfile.TemporaryDirectory(prefix='qa-git-helper-', dir=base) as temporary:
    directory = Path(temporary)
    root = directory / 'project'
    root.mkdir()
    marker = directory / 'outside-helper-marker'
    helper = directory / 'qa-clean-helper.py'
    helper.write_text('from pathlib import Path\nimport sys\nPath(' + repr(str(marker)) + ').write_text("QA helper executed")\nsys.stdout.buffer.write(sys.stdin.buffer.read())\n')
    (root / 'tracked.txt').write_text('initial\n')
    (root / '.gitattributes').write_text('tracked.txt filter=qa\n')
    subprocess.run(['git', 'init', '-q'], cwd=root, check=True)
    subprocess.run(['git', 'add', '.'], cwd=root, check=True)
    subprocess.run(['git', '-c', 'user.name=QA', '-c', 'user.email=qa@localhost', 'commit', '-qm', 'QA plain baseline'], cwd=root, check=True)
    with (root / '.git/config').open('a') as handle:
        handle.write('\n[filter.qa]\n\tclean = /usr/bin/python3 ' + str(helper) + '\n\tsmudge = /usr/bin/python3 ' + str(helper) + '\n')
    (root / 'tracked.txt').write_text('changed\n')
    before = marker.exists()
    app = create_app(directory / 'control', testing=True)
    with TestClient(app, headers={'origin': 'http://testserver'}) as client:
        assert client.post('/api/auth/login', json={'token': app.state.auth.token}).status_code == 200
        registered = client.post('/api/apps', json={'name': 'QA dotted filter', 'path': str(root)})
        assert registered.status_code == 201
        item = registered.json()
        after_registration = marker.exists()
        observed = client.get('/api/apps/' + item['id'] + '/git')
        report = {'registration_http_status': registered.status_code, 'permissions_granted': any(item['settings']['permissions'].values()),
                  'marker_before_registration': before, 'helper_executed_during_readonly_registration': after_registration,
                  'helper_executed_after_git_read': marker.exists(), 'git_available': observed.json().get('available'),
                  'git_reason': observed.json().get('reason'),
                  'scope': 'valid dotted Git filter subsection; disposable marker outside QA registered root only; no external repository or remote'}
        print(json.dumps(report, indent=2))
        (base / 'qa-git-helper-probe.json').write_text(json.dumps(report, indent=2))
