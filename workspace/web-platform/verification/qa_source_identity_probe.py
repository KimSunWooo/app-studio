"""Independent source/artifact identity probes; disposable files only."""
import json
from pathlib import Path
import tempfile

from backend.projects import source_fingerprint, artifact_fingerprint

base = Path(__file__).resolve().parents[1] / 'docs/evidence'
with tempfile.TemporaryDirectory(prefix='qa-source-identity-', dir=base) as temporary:
    directory = Path(temporary)
    nested = directory / 'nested'
    (nested / 'src/dist').mkdir(parents=True)
    (nested / 'src/main.py').write_text('value = 1\n')
    (nested / 'src/dist/index.html').write_text('artifact')
    project = {'path': str(nested), 'settings': {'artifact_path': 'src/dist'}}
    first = source_fingerprint(project)
    (nested / 'src/main.py').write_text('value = 2\n')
    second = source_fingerprint(project)

    collision = directory / 'collision'
    collision.mkdir()
    (collision / 'a').write_bytes(b'bc')
    identity = {'path': str(collision), 'settings': {'artifact_path': 'dist'}}
    left = source_fingerprint(identity)
    (collision / 'a').unlink()
    (collision / 'ab').write_bytes(b'c')
    right = source_fingerprint(identity)

    artifact = collision / 'dist'
    artifact.mkdir()
    (artifact / 'index.html').write_text('constant index')
    (artifact / 'a').write_bytes(b'bc')
    build_left = artifact_fingerprint(identity)
    (artifact / 'a').unlink()
    (artifact / 'ab').write_bytes(b'c')
    build_right = artifact_fingerprint(identity)

    report = {'nested_source_change_detected': first != second,
              'source_rename_content_change_detected': left != right,
              'artifact_rename_content_change_detected': build_left != build_right,
              'all_hashes_available': all(value is not None for value in (first, second, left, right, build_left, build_right)),
              'scope': 'only QA temporary files; no model, secret, remote command or external project'}
    print(json.dumps(report, indent=2))
    (base / 'qa-source-identity-probe.json').write_text(json.dumps(report, indent=2))
