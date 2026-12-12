"""Regression evidence for the original gate CLI, without modifying its repository."""
import importlib.util
import json
from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('legacy_studio', ROOT / 'scripts/studio.py')
studio = importlib.util.module_from_spec(spec)
spec.loader.exec_module(studio)


@pytest.fixture
def legacy(tmp_path, monkeypatch):
    monkeypatch.setattr(studio, 'ROOT', tmp_path)
    (tmp_path / 'workspace').mkdir()

    def run(*args):
        monkeypatch.setattr(sys, 'argv', ['studio.py', *args])
        return studio.main()

    return tmp_path, run


def test_initialization_and_sequential_evidence_gates(legacy):
    root, run = legacy
    run('init', 'fixture')
    project = root / 'workspace/fixture'
    assert json.loads((project / 'project.json').read_text())['stage'] == 'research'
    with pytest.raises(SystemExit, match='Missing evidence'):
        run('advance', 'fixture', '--to', 'decision')
    for name in ('market.md', 'business.md'):
        (project / 'docs' / name).write_text('Isolated regression evidence, not actual research.')
    run('advance', 'fixture', '--to', 'decision')
    with pytest.raises(SystemExit, match='Explicit user approval'):
        run('advance', 'fixture', '--to', 'design')
    run('advance', 'fixture', '--to', 'design', '--approved')
    with pytest.raises(SystemExit, match='Only next stage'):
        run('advance', 'fixture', '--to', 'qa')
    with pytest.raises(SystemExit, match='Rework only from qa'):
        run('rework', 'fixture')


def test_paths_reject_traversal_and_symlink(legacy):
    root, run = legacy
    for slug in ('../outside', '/tmp/escape', 'UPPER', 'a/b', ''):
        with pytest.raises(SystemExit, match='Invalid slug'):
            run('init', slug)
    (root / 'workspace/linked').symlink_to(root, target_is_directory=True)
    with pytest.raises(SystemExit, match='Symlink workspace'):
        run('status', 'linked')
