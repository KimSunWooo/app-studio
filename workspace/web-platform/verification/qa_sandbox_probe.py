"""Independent isolation probe; only writes disposable QA-owned fixture files."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

from backend.runner import Runner
from backend.security import Auth
from backend.store import Store

base = Path(__file__).resolve().parents[1] / 'docs/evidence'
with tempfile.TemporaryDirectory(prefix='qa-sandbox-', dir=base) as temporary:
    directory = Path(temporary)
    root = directory / 'project'
    root.mkdir()
    outside = directory / 'outside.txt'
    outside.write_text('QA-original')
    store = Store(directory / 'control')
    runner = Runner(store, Auth(store))
    app = {'id': 'qa-probe', 'path': str(root), 'settings': {'isolation': 'sandbox'}}
    # /proc/<parent>/root points into the parent mount namespace, not sandbox /.
    target = f'/proc/{os.getpid()}/root{outside}'
    code = 'from pathlib import Path; p=Path(' + repr(target) + '); print(p.read_text()); p.write_text("QA-escaped")'
    result = subprocess.run(runner.sandbox(app, ['/usr/bin/python3', '-c', code]), capture_output=True, text=True, timeout=10)
    report = {'exit_code': result.returncode, 'outside_changed': outside.read_text() == 'QA-escaped', 'stdout': result.stdout, 'stderr': result.stderr, 'probe': 'parent /proc root mount-namespace escape; no real secrets read'}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    (base / 'qa-sandbox-probe.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
