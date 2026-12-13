"""Crash only the owned verification backend before a gated run submits any job.

This proves persistent active-run recovery, not power-loss recovery or an active
AI-child crash. A required human gate prevents model execution in every ordering.
"""
from contextlib import closing
import argparse
import hashlib
import json
from pathlib import Path
import signal
import sqlite3
import sys

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'verification'))
from autonomy_resume_check import API, DATA, EVIDENCE, fixture_info, saved

BEFORE = EVIDENCE / 'autonomy-checkpoint-crash-before.json'


def owned_backend():
    matches = []
    for process in psutil.process_iter(['pid', 'cmdline', 'cwd']):
        try:
            cmd = process.info['cmdline'] or []
            if process.info['cwd'] != str(ROOT) or 'backend.main:app' not in cmd or 'uvicorn' not in cmd:
                continue
            if cmd[cmd.index('--port') + 1] != '18765' or cmd[cmd.index('--host') + 1] != '127.0.0.1':
                continue
            parent = process.parent()
            args = parent.cmdline()
            if parent.cwd() != str(ROOT) or not any(Path(x).name == 'run.py' for x in args):
                continue
            if args[args.index('--backend-port') + 1] != '18765' or args[args.index('--frontend-port') + 1] != '13000':
                continue
            if (ROOT / args[args.index('--data-dir') + 1]).resolve() != DATA:
                continue
            matches.append((process, parent))
        except (psutil.Error, ValueError, IndexError):
            continue
    assert len(matches) == 1, 'Exactly one owned verification backend/launcher pair required'
    return matches[0]


def prepare(api):
    apps = fixture_info()
    app_id = apps[1]['id']
    prefix = f'/apps/{app_id}'
    backend, launcher = owned_backend()
    assert not any(j['status'] in ('queued', 'running') for a in apps for j in api.call('GET', f'/apps/{a["id"]}/jobs'))
    api.call('PATCH', prefix, {'settings': {'permissions': {'ai': True, 'execute': True, 'edit': True}, 'test_command': ['python3', '-B', 'test_calc.py']}, 'confirm_permissions': True})
    api.call('PATCH', prefix + '/autonomy', {'settings': {'watch': False, 'use_models': False}})
    plan = api.call('GET', prefix + '/autonomy/roadmap')
    task = {'id': 'CHECKPOINT-GATE', 'goal': 'Future fixture inspection; stop for explicit human approval before any job', 'agent': 'backend_developer', 'dependencies': [], 'expected_paths': ['calc.py'], 'acceptance': ['No source mutation or job before the human gate is resolved'], 'human_gate_required': True}
    plan = api.call('PUT', prefix + '/autonomy/roadmap', {'version': plan['version'], 'tasks': [task], 'confirmed': True})
    jobs_before = [j['id'] for j in api.call('GET', prefix + '/jobs')]
    docs_before = api.call('GET', prefix + '/autonomy/documents')
    baseline_files = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in Path(apps[1]['path']).iterdir() if p.is_file() and not p.name.startswith('.')}
    run = api.call('POST', prefix + '/autonomy/start', {'confirmed': True, 'plan_version': plan['version'], 'task_ids': [task['id']], 'limits': {'max_jobs': 1, 'max_runtime_seconds': 60, 'max_reworks': 0}})
    assert run['status'] == 'running' and run['jobs_submitted'] == 0
    stopped = False
    killed = False
    try:
        backend.send_signal(signal.SIGSTOP)
        stopped = True
        with closing(sqlite3.connect((DATA / 'studio.sqlite3').as_uri() + '?mode=ro', uri=True, timeout=2)) as db:
            actual = json.loads(db.execute('SELECT data FROM autonomy WHERE app_id=?', (app_id,)).fetchone()[0])['run']
        assert actual['status'] == 'running' and actual['jobs_submitted'] == 0, 'Scheduler reached the human gate before suspension; no active-run crash claimed'
        report = {'app_id': app_id, 'run_id': actual['id'], 'plan_version': actual['approved_plan_version'], 'checkpoint': actual['checkpoint'], 'jobs_before': jobs_before, 'document_version': docs_before[0]['version'], 'source_files': baseline_files, 'backend_pid': backend.pid, 'backend_created': backend.create_time(), 'launcher_pid': launcher.pid, 'scope': 'actual running autonomy checkpoint before first submission; human gate guarantees no model execution'}
        BEFORE.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
        backend.kill()
        killed = True
        backend.wait(timeout=8)
        print('PASS: owned backend crashed with an actual running gated checkpoint; zero jobs submitted. Restart only the verification launcher.')
    finally:
        if stopped and not killed:
            backend.send_signal(signal.SIGCONT)


def verify(api):
    before = json.loads(BEFORE.read_text())
    prefix = f'/apps/{before["app_id"]}'
    state = api.call('GET', prefix + '/autonomy')
    run = state['run']
    assert run['id'] == before['run_id'] and run['status'] == 'interrupted'
    assert run['jobs_submitted'] == 0 and run['active_job_id'] is None
    assert run['checkpoint'] == before['checkpoint']
    assert state['roadmap']['version'] == before['plan_version']
    assert [j['id'] for j in api.call('GET', prefix + '/jobs')] == before['jobs_before']
    docs = api.call('GET', prefix + '/autonomy/documents')
    assert len(docs) == 8 and docs[0]['version'] == before['document_version']
    root = Path(api.call('GET', prefix)['path'])
    assert {p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in root.iterdir() if p.is_file() and not p.name.startswith('.')} == before['source_files']
    try:
        assert psutil.Process(before['backend_pid']).create_time() != before['backend_created']
    except psutil.NoSuchProcess:
        pass
    report = {'status': 'PASS', 'scope': before['scope'], 'recovered_run_status': run['status'], 'checkpoint_unchanged': True, 'source_documents_and_files_unchanged': True, 'automatic_model_submissions': 0, 'document_count': len(docs), 'old_backend_gone': True, 'power_loss_or_active_ai_child_crash_tested': False}
    (EVIDENCE / 'autonomy-checkpoint-crash-results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    api.call('POST', prefix + '/autonomy/stop', {})
    print('PASS: actual active autonomy checkpoint recovered interrupted; zero replay, original files/checkpoint/8docs preserved')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['prepare', 'verify'])
    args = parser.parse_args()
    api = API()
    try:
        globals()[args.stage](api)
    finally:
        api.client.close()


if __name__ == '__main__':
    main()
