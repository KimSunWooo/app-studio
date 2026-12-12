"""Independent bounded probe for special files in source evidence generation."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

base = Path(__file__).resolve().parents[1] / 'docs/evidence'
with tempfile.TemporaryDirectory(prefix='qa-fingerprint-', dir=base) as temporary:
    root = Path(temporary) / 'project'
    root.mkdir()
    os.mkfifo(root / 'build.pipe')
    code = 'from backend.projects import source_fingerprint; print(source_fingerprint({"path":' + repr(str(root)) + ',"settings":{"artifact_path":"dist"}}))'
    try:
        completed = subprocess.run(['.venv/bin/python', '-c', code], capture_output=True, text=True, timeout=1)
        report = {'status': 'RETURNED', 'exit_code': completed.returncode, 'stdout': completed.stdout, 'stderr': completed.stderr}
    except subprocess.TimeoutExpired:
        report = {'status': 'HUNG', 'timeout_seconds': 1, 'probe': 'source_fingerprint opens FIFO indefinitely; disposable child killed by subprocess timeout'}
    print(json.dumps(report, indent=2))
    (base / 'qa-fingerprint-probe.json').write_text(json.dumps(report, indent=2))
