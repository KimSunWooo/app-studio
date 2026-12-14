"""Future synthetic tests only. NOT RUN in the implementation session.

No models, subprocess executors, original Portfolio paths, or native imports.
The fake executor below records intent and writes synthetic records only.
"""
import asyncio
import copy
import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from backend.adapters import AdapterRegistry, PortfolioAdapter, bounded_read, sha
from backend.hierarchy import Hierarchy
from backend.projects import defaults
from backend.runner import Runner
from backend.store import Store

FIXTURE = Path(__file__).parent / 'fixtures/hierarchy/native-profile'
BASE = 'a' * 40


class FakeRunner:
    def __init__(self, store):
        self.store, self.calls = store, []
        self.hierarchy = None

    def clean(self, value, app_id=None):
        return value

    def busy(self, app_id):
        return False

    def submit(self, app, payload):
        self.hierarchy.mode_guard(app, payload)
        job = dict(id='job-' + str(len(self.calls)), app_id=app['id'], status='queued', phases=[], **payload)
        self.calls.append(copy.deepcopy(payload))
        self.store.put('jobs', job)
        return job

    async def cancel(self, job):
        self.calls.append({'cancel': job['id']})
        job['status'] = 'cancelled'
        self.store.put('jobs', job)
        return job


@pytest.fixture
def setup(tmp_path, monkeypatch):
    root = tmp_path / 'native'
    shutil.copytree(FIXTURE, root)
    store = Store(tmp_path / 'db')
    runner = FakeRunner(store)
    hierarchy = Hierarchy(store, runner)
    runner.hierarchy = hierarchy
    app = dict(id='fixture-project', path=str(root), archived=False,
               analysis={'agents': [], 'dev_command': [], 'test_command': [], 'build_command': [], 'port': None},
               settings=defaults({'dev_command': [], 'test_command': [], 'build_command': [], 'port': None}))
    app['settings'].update(permissions={'ai': True, 'edit': True, 'execute': True}, isolation='trusted', orchestration_opt_in=True)
    store.put('apps', app)
    monkeypatch.setattr('backend.hierarchy.git_info', lambda path: dict(available=True, changed_files=[], conflicts=[], log=[{'hash': BASE}]))
    monkeypatch.setattr('backend.hierarchy.source_fingerprint', lambda app: 'fixture-source')
    yield hierarchy, runner, app, root
    store.db.close()


def native(hierarchy, app):
    detected = hierarchy.registry.detect(app['path'])
    return hierarchy.configure(app, dict(version=hierarchy.config(app)['version'], mode='PROJECT_NATIVE', adapter_id=detected['adapter_id'],
                                        role_mapping={}, contract_digest=detected['contract_digest'], confirmed=True))


def submit(hierarchy, app):
    return hierarchy.submit(app, dict(goal='Change one fixture source', expected_paths=['main.py'], workflow='develop', confirmed=True))


def grant(hierarchy, app, task):
    hierarchy.trusted_execution = {'enabled': True, 'grants': {app['id']: dict(execute=True, metadata_write=True,
        authority='native_cli_pinned', task_id=task['id'], contract_digest=task['contract_digest'], config_version=task['config_version'])}}
    hierarchy.observer = lambda app, task: dict(external_sessions='CLEAR', native_leases='CLEAR', processes='CLEAR')


def test_01_detection_is_static_and_does_not_apply_mode(setup):
    hierarchy, runner, app, root = setup
    result = hierarchy.view(app)
    assert result['detection']['detected'] is True
    assert result['config']['mode'] == 'STUDIO_MANAGED'
    assert result['verification_status'] == 'NOT_TESTED'
    assert runner.calls == []


def test_02_unknown_project_falls_back_without_native_capabilities(tmp_path):
    result = AdapterRegistry().detect(tmp_path)
    assert result['detected'] is False and result['recommended_mode'] == 'STUDIO_MANAGED'


def test_03_exact_contract_confirmation_required(setup):
    hierarchy, runner, app, root = setup
    with pytest.raises(HTTPException):
        hierarchy.configure(app, dict(version=0, mode='PROJECT_NATIVE', adapter_id='portfolio-cli-v1', role_mapping={}, confirmed=True, contract_digest='wrong'))
    assert hierarchy.config(app)['version'] == 0


def test_04_toml_aliases_specialists_and_orchestrator_prompt_are_distinct(setup):
    hierarchy, runner, app, root = setup
    native(hierarchy, app)
    roles = hierarchy.roles(app)
    wrapper = next(r for r in roles if r['source'] == 'native_wrapper' and r['name'] == 'orchestrator')
    specialist = next(r for r in roles if r['name'] == 'backend-reviewer')
    alias = next(r for r in roles if r['name'] == 'plan')
    assert wrapper['config_path'].endswith('START.md')
    assert specialist['invokable'] is False and alias['invokable'] is False


def test_05_readonly_reviewer_mapping_enforced(setup):
    hierarchy, runner, app, root = setup
    detected = hierarchy.registry.detect(root)
    with pytest.raises(HTTPException):
        hierarchy.configure(app, dict(version=0, mode='PROJECT_NATIVE', adapter_id=detected['adapter_id'],
            contract_digest=detected['contract_digest'], role_mapping={'Reviewer': 'developer'}, confirmed=True))


def test_06_native_plan_stops_at_current_stage_and_preserves_models(setup):
    hierarchy, runner, app, root = setup
    native(hierarchy, app)
    app['settings']['agent_overrides'] = {'developer': {'model': 'forbidden-studio-override'}}
    plan = hierarchy.plan(app, dict(goal='Fixture change', workflow='develop'))
    assert plan['plan']['execution_unit'] == 'current_stage_only'
    assert plan['plan']['after_execution'] == 'REVIEW'
    assert next(r for r in hierarchy.roles(app) if r['name'] == 'developer' and r['source'] == 'native_wrapper')['model'] == 'fixture-native'
    assert runner.calls == []


def test_07_gate_default_off_persists_blocked_checkpoint(setup):
    hierarchy, runner, app, root = setup
    native(hierarchy, app)
    task = submit(hierarchy, app)
    assert task['status'] == 'BLOCKED' and task['job_id'] is None
    assert 'feature gate' in task['stop_reason'] and runner.calls == []
    assert hierarchy.task(app, task['id'])['base_sha'] == BASE


def test_08_dirty_unknown_process_and_lease_fail_closed(setup, monkeypatch):
    hierarchy, runner, app, root = setup
    native(hierarchy, app)
    task = submit(hierarchy, app)
    grant(hierarchy, app, task)
    monkeypatch.setattr('backend.hierarchy.git_info', lambda path: dict(available=True, changed_files=['main.py'], conflicts=[], log=[{'hash': BASE}]))
    with pytest.raises(HTTPException, match=''):
        hierarchy.execution_guard(app, task)
    monkeypatch.setattr('backend.hierarchy.git_info', lambda path: dict(available=True, changed_files=[], conflicts=[], log=[{'hash': BASE}]))
    hierarchy.observer = None
    with pytest.raises(HTTPException):
        hierarchy.execution_guard(app, task)


def test_09_contract_change_blocks_execution(setup):
    hierarchy, runner, app, root = setup
    native(hierarchy, app)
    task = submit(hierarchy, app)
    grant(hierarchy, app, task)
    (root / 'scripts/orchestration/permissions.py').write_text('# changed policy\n')
    with pytest.raises(HTTPException):
        hierarchy.execution_guard(app, task)


def test_10_modes_block_duplicate_studio_and_autonomy_jobs(setup):
    hierarchy, runner, app, root = setup
    hierarchy.observer = lambda app, context: dict(external_sessions='CLEAR', native_leases='CLEAR', processes='CLEAR')
    hierarchy.mode_guard(app, dict(kind='ai'))
    native(hierarchy, app)
    for kind in ('ai', 'analysis', 'orchestrate', 'review', 'test', 'build'):
        with pytest.raises(HTTPException):
            hierarchy.mode_guard(app, dict(kind=kind))


def test_11_manual_mode_and_version_conflict(setup):
    hierarchy, runner, app, root = setup
    hierarchy.configure(app, dict(version=0, mode='MANUAL', role_mapping={}, confirmed=True))
    with pytest.raises(HTTPException):
        hierarchy.configure(app, dict(version=0, mode='STUDIO_MANAGED', role_mapping={}, confirmed=True))
    hierarchy.observer = lambda app, context: dict(external_sessions='CLEAR', native_leases='CLEAR', processes='CLEAR')
    for kind in ('ai', 'review', 'test', 'build'):
        hierarchy.mode_guard(app, dict(kind=kind))
    for kind in ('analysis', 'orchestrate'):
        with pytest.raises(HTTPException):
            hierarchy.mode_guard(app, dict(kind=kind))


def test_12_ownership_cross_project_and_recovery(setup):
    hierarchy, runner, app, root = setup
    native(hierarchy, app)
    task = submit(hierarchy, app)
    with pytest.raises(HTTPException):
        hierarchy.task({**app, 'id': 'another-project'}, task['id'])
    task['status'] = 'RUNNING'
    hierarchy.save(task)
    hierarchy.recover()
    recovered = hierarchy.task(app, task['id'])
    assert recovered['status'] == 'INTERRUPTED' and recovered['checkpoint']['process_ended'] is False


def test_13_cancel_never_calls_missing_native_command(setup):
    hierarchy, runner, app, root = setup
    native(hierarchy, app)
    task = submit(hierarchy, app)
    result = asyncio.run(hierarchy.action(app, task['id'], 'cancel'))
    assert result['status'] == 'CANCELLED' and runner.calls == []
    assert PortfolioAdapter().capabilities()['cancel']['status'] == 'UNSUPPORTED'


def test_14_symlink_and_hardlink_metadata_rejected(setup, tmp_path):
    hierarchy, runner, app, root = setup
    link = root / 'linked'
    link.symlink_to(root / 'main.py')
    with pytest.raises(Exception):
        bounded_read(root, 'linked')
    import os
    os.link(root / 'main.py', root / 'hardlink')
    with pytest.raises(Exception):
        bounded_read(root, 'hardlink')


def test_15_real_runner_reviewer_session_and_native_argv_guard(setup):
    hierarchy, fake, app, root = setup
    runner = Runner(hierarchy.store, SimpleNamespace(token='fixture-token'))
    runner.hierarchy = hierarchy
    app['settings']['permissions']['ai'] = True
    with pytest.raises(HTTPException):
        runner.submit(app, dict(kind='review', agent='reviewer', prompt='Review', session_id='session-fixture'))
    native(hierarchy, app)
    task = submit(hierarchy, app)
    grant(hierarchy, app, task)
    task['job_id'] = 'native-owned'
    hierarchy.save(task)
    job = dict(id='native-owned', app_id=app['id'], hierarchy_task_id=task['id'])
    with pytest.raises(HTTPException):
        hierarchy.native_command(app, job, ['sh', '-c', 'false'])


@pytest.mark.parametrize('lock_contents', [b'', b'unexpected payload'])
def test_16_future_native_handoff_uses_fake_executor_only(setup, lock_contents):
    hierarchy, runner, app, root = setup
    native(hierarchy, app)
    task = submit(hierarchy, app)
    grant(hierarchy, app, task)
    task['job_id'] = 'fake-owned'
    hierarchy.save(task)
    job = dict(id='fake-owned', app_id=app['id'], hierarchy_task_id=task['id'], phases=[])
    calls = []

    async def fake_execute(project, job, argv, native=False):
        assert native is True
        hierarchy.native_command(project, job, argv)
        calls.append(argv)
        if 'init' in argv:
            directory = root / PortfolioAdapter.task_dir
            directory.mkdir(parents=True, exist_ok=True)
            (directory / (task['native_task_id'] + '.json')).write_text(json.dumps({'id': task['native_task_id'], 'status': 'PENDING', 'stages': []}))
            # The actual task init creates this empty lock in addition to the JSON.
            lock = root / 'tmp/orchestration-runs/locks' / f"task-{task['native_task_id']}.lock"
            lock.parent.mkdir(parents=True)
            lock.write_bytes(lock_contents)
        return 0

    runner.execute = fake_execute
    if lock_contents:
        with pytest.raises(HTTPException, match='native execution source changed'):
            asyncio.run(hierarchy.run(app, job))
        assert len(calls) == 1
        return
    assert asyncio.run(hierarchy.run(app, job)) == 0
    assert len(calls) == 2 and calls[-1][-3:] == ['--execute', '--cwd', '.']
    assert calls[-1][2:4] == ['run', task['native_task_id']]
    assert hierarchy.task(app, task['id'])['status'] == 'NEEDS_REVIEW'


def test_17_evidence_tampering_is_conflict_not_complete(setup):
    hierarchy, runner, app, root = setup
    native(hierarchy, app)
    task = submit(hierarchy, app)
    folder = root / PortfolioAdapter.task_dir
    folder.mkdir(parents=True, exist_ok=True)
    (folder / (task['native_task_id'] + '.json')).write_text(json.dumps({'id': task['native_task_id'], 'status': 'PASS',
        'stages': [{'role': 'developer', 'attempts': [{'evidence': 'outside.json', 'evidence_sha256': '0' * 64}]}]}))
    result = asyncio.run(hierarchy.action(app, task['id'], 'sync'))
    assert result['status'] == 'CONFLICT' and result['usage']
    assert all(row['input_tokens'] is None and row['usage_complete'] is False for row in result['usage'])


def test_18_master_child_binding_and_scope_are_durable(setup):
    hierarchy, runner, app, root = setup
    native(hierarchy, app)
    master = hierarchy.reserve_master(app, 'Master goal', ['main.py'], {'base_sha': BASE, 'source_fingerprint': 'fixture-source'})
    child = hierarchy.submit(app, dict(goal='Child goal', expected_paths=['main.py'], parent_task_id=master['id'], confirmed=True))
    assert child['parent_task_id'] == master['id']
    assert hierarchy.task(app, master['id'])['child_task_id'] == child['id']
    assert runner.calls == []
    with pytest.raises(HTTPException):
        hierarchy.submit(app, dict(goal='Out of scope', expected_paths=['README.md'], parent_task_id=master['id'], confirmed=True))


def test_19_saved_native_usage_hash_source_and_unknowns(setup):
    hierarchy, runner, app, root = setup
    native(hierarchy, app)
    task = submit(hierarchy, app)
    adapter = PortfolioAdapter()
    path = 'tmp/orchestration-runs/' + task['native_task_id'] + '/' + '1' * 32 + '/primary.json'
    record = dict(id=task['native_task_id'], workflow='develop', base_sha=BASE, request=task['goal'], files=['main.py'], stage_index=0, status='REVIEW', history=[])
    request_fields = {key: record[key] for key in ('id', 'workflow', 'base_sha', 'request', 'files')}
    binding = dict(git_sha=BASE, request_sha256=sha(json.dumps(request_fields, ensure_ascii=False, sort_keys=True).encode()),
                   prompt_sha256='f' * 64, sources_after=[{'path': 'main.py', 'sha256': sha((root / 'main.py').read_bytes())}], prompt_files=[])
    report = dict(at='2026-12-13T00:00:00+00:00', requested={'model': 'gpt-fixture', 'effort': 'medium'},
                  observed={'model': 'gpt-fixture', 'effort': 'medium', 'session': 'fixture-session'}, input=binding,
                  telemetry={'stream_complete': True, 'tokens': {'input_tokens': 10, 'cached_input_tokens': 4, 'output_tokens': 3},
                             'duration_ms': 100, 'billing': 'chatgpt_subscription'}, exit_code=0, failure=None)
    raw = json.dumps(report).encode()
    (root / path).parent.mkdir(parents=True)
    (root / path).write_bytes(raw)
    record['stages'] = [{'role': 'developer', 'attempts': [{**report, 'evidence': path, 'evidence_sha256': sha(raw)}]}]
    folder = root / adapter.task_dir
    folder.mkdir(parents=True)
    (folder / (task['native_task_id'] + '.json')).write_text(json.dumps(record))
    result = adapter.collect_result(root, task)
    row = result['usage'][0]
    assert row['reasoning_tokens'] is None and row['cost'] is None and row['model_calls'] is None
    assert row['source_identity'].endswith(path) and row['token_semantics'] == 'codex_input_output_subsets_v1'
    assert result['verification']['status'] == 'NEEDS_REVIEW'
    (root / 'main.py').write_text('changed after evidence\n')
    changed = adapter.collect_result(root, task)
    assert changed['verification']['status'] == 'CONFLICT'
    assert changed['usage'][0]['input_tokens'] == 10 and changed['usage'][0]['evidence_status'] == 'HASH_VERIFIED'


def test_20_default_studio_legacy_role_mapping_without_local_roles(tmp_path):
    store = Store(tmp_path / 'data')
    runner = FakeRunner(store)
    hierarchy = Hierarchy(store, runner)
    root = tmp_path / 'plain'
    root.mkdir()
    app = {'id': 'plain', 'path': str(root), 'settings': {'agent_overrides': {}}}
    assert hierarchy.config(app)['mode'] == 'STUDIO_MANAGED'
    assert hierarchy.role(app, 'Architect') == 'product_planner'
    assert hierarchy.role(app, 'Developer') == 'backend_developer'
    assert hierarchy.role(app, 'Reviewer') == 'qa_reviewer'
    store.db.close()


def saved_native_completion(root, task, *, same_session=False, missing_result=False, native_status='COMPLETED'):
    """Synthetic native PM data only. No command/model/native CLI execution."""
    adapter = PortfolioAdapter()
    record = dict(schema_version=1, id=task['native_task_id'], workflow='develop', base_sha=BASE,
                  request=task['goal'], files=task['scope'], stage_index=1, status=native_status, history=[])
    fields = {key: record[key] for key in ('id', 'workflow', 'base_sha', 'request', 'files')}
    request_hash = sha(json.dumps(fields, ensure_ascii=False, sort_keys=True).encode())
    sources = [{'path': p, 'sha256': sha((root / p).read_bytes())} for p in task['scope']]
    stages = []
    for index, role in enumerate(('developer', 'reviewer')):
        session = 'fixture-session' if same_session else 'fixture-' + role
        path = 'tmp/orchestration-runs/' + task['native_task_id'] + '/' + str(index + 1) * 32 + '/primary.json'
        prompt = '.codex/agents/' + role + '.toml'
        report = dict(at='2026-12-13T00:00:00+00:00', requested={'model': 'gpt-fixture', 'effort': 'medium'},
                      observed={'model': 'gpt-fixture', 'effort': 'medium', 'session': session},
                      input=dict(git_sha=BASE, request_sha256=request_hash, prompt_sha256='f' * 64,
                                 sources_after=sources, prompt_files=[{'path': prompt, 'sha256': sha((root / prompt).read_bytes())}]),
                      telemetry=dict(stream_complete=True, rework=0, tokens={'input_tokens': 10, 'output_tokens': 2}), exit_code=0, failure=None)
        raw = json.dumps(report).encode()
        (root / path).parent.mkdir(parents=True, exist_ok=True)
        (root / path).write_bytes(raw)
        attempt = {**report, 'evidence': path, 'evidence_sha256': sha(raw)}
        stage = dict(role=role, status='PASS', session=session, attempts=[attempt])
        if not missing_result or role != 'reviewer':
            stage['result'] = dict(status='PASS', summary='Synthetic external native PM record', command='synthetic recorded command; not executed',
                                   exit_code=0, session=session, git_sha=BASE, sources=sources, attempt=copy.deepcopy(attempt),
                                   evidence=[{'path': path, 'sha256': sha(raw)}])
        stages.append(stage)
    record['stages'] = stages
    folder = root / adapter.task_dir
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / (task['native_task_id'] + '.json')
    target.write_text(json.dumps(record))
    return target, record


def test_21_external_native_completed_pass_syncs_child_and_master_without_calls(setup):
    hierarchy, runner, app, root = setup
    native(hierarchy, app)
    master = hierarchy.reserve_master(app, 'Master goal', ['main.py'], {'base_sha': BASE, 'source_fingerprint': 'fixture-source'})
    task = hierarchy.submit(app, dict(goal='Child goal', expected_paths=['main.py'], workflow='develop', parent_task_id=master['id'], confirmed=True))
    saved_native_completion(root, task)
    result = asyncio.run(hierarchy.action(app, task['id'], 'sync'))
    assert result['status'] == 'COMPLETED' and result['verification']['status'] == 'PASS'
    parent = hierarchy.task(app, master['id'])
    assert parent['status'] == 'COMPLETED' and parent['verification']['complete'] is True
    assert parent['usage'] == [] and parent['job_id'] is None and runner.calls == []


@pytest.mark.parametrize('options', [{'native_status': 'REVIEW'}, {'missing_result': True}, {'same_session': True}])
def test_22_partial_or_shared_session_native_completion_never_promotes(setup, options):
    hierarchy, runner, app, root = setup
    native(hierarchy, app)
    task = submit(hierarchy, app)
    saved_native_completion(root, task, **options)
    result = asyncio.run(hierarchy.action(app, task['id'], 'sync'))
    assert result['status'] in {'NEEDS_REVIEW', 'CONFLICT'}
    assert result['verification']['complete'] is False and result['verification']['partial_reasons']
    assert runner.calls == []


def test_23_completed_native_result_hash_tampering_demotes_synced_master(setup):
    hierarchy, runner, app, root = setup
    native(hierarchy, app)
    master = hierarchy.reserve_master(app, 'Master goal', ['main.py'], {'base_sha': BASE, 'source_fingerprint': 'fixture-source'})
    task = hierarchy.submit(app, dict(goal='Child goal', expected_paths=['main.py'], workflow='develop', parent_task_id=master['id'], confirmed=True))
    path, record = saved_native_completion(root, task)
    assert asyncio.run(hierarchy.action(app, task['id'], 'sync'))['status'] == 'COMPLETED'
    record['stages'][-1]['result']['evidence'][0]['sha256'] = '0' * 64
    path.write_text(json.dumps(record))
    result = asyncio.run(hierarchy.action(app, task['id'], 'sync'))
    assert result['status'] == 'NEEDS_REVIEW' and result['verification']['complete'] is False
    assert hierarchy.task(app, master['id'])['status'] == 'NEEDS_REVIEW' and runner.calls == []


@pytest.mark.parametrize('mode', ['STUDIO_MANAGED', 'MANUAL'])
def test_24_detected_native_studio_writer_blocks_dirty_and_unknown_sessions(setup, monkeypatch, mode):
    hierarchy, runner, app, root = setup
    if mode == 'MANUAL':
        hierarchy.configure(app, dict(version=0, mode=mode, role_mapping={}, confirmed=True))
    for kind in ('ai', 'orchestrate') if mode == 'STUDIO_MANAGED' else ('ai',):
        with pytest.raises(HTTPException):
            hierarchy.mode_guard(app, dict(kind=kind, agent='developer'))
    hierarchy.observer = lambda app, context: dict(external_sessions='CLEAR', native_leases='CLEAR', processes='CLEAR')
    hierarchy.mode_guard(app, dict(kind='ai', agent='developer'))
    monkeypatch.setattr('backend.hierarchy.git_info', lambda path: dict(available=True, changed_files=['main.py'], conflicts=[], log=[{'hash': BASE}]))
    with pytest.raises(HTTPException):
        hierarchy.mode_guard(app, dict(kind='ai', agent='developer'))
    hierarchy.mode_guard(app, dict(kind='review', agent='reviewer'))
    if mode == 'STUDIO_MANAGED':
        hierarchy.mode_guard(app, dict(kind='analysis', agent='reviewer'))
    assert runner.calls == []


def test_25_actual_phase_writer_guard_reobserves_external_session_and_native_lease(setup):
    hierarchy, runner, app, root = setup
    observations = []
    def observer(app, context):
        observations.append(context)
        return dict(external_sessions='CLEAR' if len(observations) == 1 else 'UNKNOWN', native_leases='CLEAR', processes='CLEAR')
    hierarchy.observer = observer
    hierarchy.mode_guard(app, dict(kind='ai', agent='developer'))
    with pytest.raises(HTTPException):
        hierarchy.writer_guard(app, dict(kind='ai', id='already-queued-job', agent='developer'))
    assert observations[-1]['job_id'] == 'already-queued-job' and runner.calls == []
    hierarchy.observer = lambda app, context: dict(external_sessions='CLEAR', native_leases='CLEAR', processes='CLEAR')
    folder = root / PortfolioAdapter.lease_dir
    folder.mkdir(parents=True)
    (folder / ('1' * 32 + '.json')).write_text(json.dumps({'run_id': '1' * 32, 'task_id': 'external-task', 'phase': 'tracked', 'writing': True}))
    with pytest.raises(HTTPException):
        hierarchy.writer_guard(app, dict(kind='ai', id='already-queued-job', agent='developer'))


def test_26_non_native_studio_writer_preserves_legacy_dirty_behavior(tmp_path, monkeypatch):
    store = Store(tmp_path / 'data')
    runner = FakeRunner(store)
    hierarchy = Hierarchy(store, runner)
    root = tmp_path / 'legacy'
    root.mkdir()
    app = {'id': 'legacy', 'path': str(root), 'settings': {'agent_overrides': {}}}
    monkeypatch.setattr('backend.hierarchy.git_info', lambda path: pytest.fail('Non-native writer must not introduce a new dirty-tree guard'))
    hierarchy.mode_guard(app, dict(kind='ai', agent='backend_developer'))
    hierarchy.mode_guard(app, dict(kind='orchestrate'))
    store.db.close()


def test_27_historical_failed_rework_fallback_usage_survives_source_mismatch(setup):
    hierarchy, runner, app, root = setup
    native(hierarchy, app)
    task = submit(hierarchy, app)
    target, record = saved_native_completion(root, task)
    attempt = copy.deepcopy(record['stages'][0]['attempts'][0])
    path = 'tmp/orchestration-runs/' + task['native_task_id'] + '/' + '3' * 32 + '/fallback.json'
    report = {key: value for key, value in attempt.items() if key not in {'evidence', 'evidence_sha256'}}
    report['failure'], report['exit_code'] = 'timeout', 124
    report['input']['sources_after'] = [{'path': 'main.py', 'sha256': '0' * 64}]
    report['telemetry'].update(rework=1, stream_complete=False, tokens={'input_tokens': 7, 'cached_input_tokens': 2})
    raw = json.dumps(report).encode()
    (root / path).parent.mkdir(parents=True)
    (root / path).write_bytes(raw)
    historical = {'role': 'developer', 'status': 'FAIL', 'attempts': [{**report, 'evidence': path, 'evidence_sha256': sha(raw)}]}
    record['history'] = [{'action': 'rework', 'invalidated': [historical]}, {'invalidated_stages': [copy.deepcopy(historical)]}]
    target.write_text(json.dumps(record))
    result = PortfolioAdapter().collect_result(root, task)
    rows = [r for r in result['usage'] if r['evidence'] == path]
    assert len(rows) == 1 and rows[0]['historical'] is True
    assert rows[0]['input_tokens'] == 7 and rows[0]['output_tokens'] is None
    assert rows[0]['attempt_kind'] == 'rework' and rows[0]['implementation_attempt_kind'] == 'fallback'
    assert rows[0]['evidence_status'] == 'HASH_VERIFIED' and rows[0]['usage_complete'] is False
    assert result['usage_coverage']['status'] == 'PARTIAL' and runner.calls == []


def test_28_unverifiable_history_and_cancelled_missing_attempts_block_usage_completeness(setup):
    hierarchy, runner, app, root = setup
    native(hierarchy, app)
    task = submit(hierarchy, app)
    target, record = saved_native_completion(root, task)
    missing = copy.deepcopy(record['stages'][0]['attempts'][0])
    missing['evidence'] = 'tmp/orchestration-runs/' + task['native_task_id'] + '/' + '4' * 32 + '/primary.json'
    record['history'] = [{'action': 'rework', 'invalidated': [dict(role='developer', status='FAIL', attempts=[missing]),
                                                            dict(role='reviewer', status='CANCELLED', attempts=[])]}]
    target.write_text(json.dumps(record))
    result = PortfolioAdapter().collect_result(root, task)
    known = [r for r in result['usage'] if r['evidence_status'] == 'HASH_VERIFIED']
    unknown = [r for r in result['usage'] if r['evidence_status'] == 'UNKNOWN']
    assert len(known) == 2 and len(unknown) == 2
    assert all(r['input_tokens'] == 10 for r in known)
    assert all(r['usage_complete'] is False and r['input_tokens'] is None and r['accounting'] == 'execution' for r in unknown)
    assert result['verification']['complete'] is True and result['usage_coverage']['status'] == 'PARTIAL'


def test_29_conflicting_history_copy_preserves_known_usage_and_marks_coverage_partial(setup):
    hierarchy, runner, app, root = setup
    native(hierarchy, app)
    task = submit(hierarchy, app)
    target, record = saved_native_completion(root, task)
    tampered_copy = copy.deepcopy(record['stages'][0])
    tampered_copy['attempts'][0]['evidence_sha256'] = '0' * 64
    record['history'] = [{'action': 'rework', 'invalidated': [tampered_copy]}]
    target.write_text(json.dumps(record))
    result = PortfolioAdapter().collect_result(root, task)
    developer = next(r for r in result['usage'] if r['agent'] == 'developer')
    assert len(result['usage']) == 2 and developer['input_tokens'] == 10
    assert developer['usage_complete'] is False and 'NATIVE_ATTEMPT_METADATA_CONFLICT' in developer['issues']
    assert result['usage_coverage']['status'] == 'PARTIAL'


@pytest.mark.parametrize('change', [
    {'mode': []}, {'mode': {}}, {'mode': None}, {'version': True}, {'version': 0.0},
    {'version': []}, {'version': '0'}, {'version': -1}, {'adapter_id': []},
    {'contract_digest': {}}, {'role_mapping': []}, {'role_mapping': {'Developer': []}},
])
def test_30_configuration_bad_types_are_422_and_do_not_mutate(setup, change):
    hierarchy, runner, app, root = setup
    payload = dict(version=0, mode='MANUAL', role_mapping={}, confirmed=True)
    payload.update(change)
    with pytest.raises(HTTPException) as error:
        hierarchy.configure(app, payload)
    assert error.value.status_code == 422
    assert hierarchy.config(app)['version'] == 0 and runner.calls == []


@pytest.mark.parametrize('change', [
    {'workflow': []}, {'difficulty': {}}, {'parent_task_id': []},
    {'expected_paths': {}}, {'expected_paths': [42]}, {'goal': []},
])
def test_31_handoff_bad_types_are_422_without_task_or_execution(setup, change):
    hierarchy, runner, app, root = setup
    native(hierarchy, app)
    payload = dict(goal='Bounded synthetic goal', expected_paths=['main.py'], confirmed=True)
    payload.update(change)
    with pytest.raises(HTTPException) as error:
        hierarchy.submit(app, payload)
    assert error.value.status_code == 422
    assert hierarchy.tasks(app['id']) == [] and runner.calls == []


@pytest.mark.parametrize('mode', ['PROJECT_NATIVE', 'STUDIO_MANAGED', 'MANUAL'])
def test_32_prior_generation_cannot_adopt_completion_after_mode_confirmation(setup, mode):
    hierarchy, runner, app, root = setup
    native(hierarchy, app)
    task = submit(hierarchy, app)
    if mode == 'PROJECT_NATIVE':
        native(hierarchy, app)
    else:
        hierarchy.configure(app, dict(version=1, mode=mode, confirmed=True))
    saved_native_completion(root, task)
    for _ in range(2):
        result = asyncio.run(hierarchy.action(app, task['id'], 'sync'))
        assert result['status'] == 'STALE' and result['verification']['complete'] is False
        assert result['verification']['status'] != 'PASS' and 'completed_at' not in result
    assert runner.calls == []


def test_33_cancelled_prepared_handoff_remains_cancelled_and_cannot_resume(setup):
    hierarchy, runner, app, root = setup
    native(hierarchy, app)
    task = submit(hierarchy, app)
    cancelled = asyncio.run(hierarchy.action(app, task['id'], 'cancel'))
    saved_native_completion(root, task)
    for _ in range(2):
        result = asyncio.run(hierarchy.action(app, task['id'], 'sync'))
        assert result['status'] == 'CANCELLED'
        assert result['verification']['complete'] is False and result['verification']['status'] == 'CANCELLED'
        assert result['cancel_requested_at'] == cancelled['cancel_requested_at']
        assert 'completed_at' not in result
    with pytest.raises(HTTPException) as error:
        asyncio.run(hierarchy.action(app, task['id'], 'resume'))
    assert error.value.status_code == 409 and runner.calls == []


def completed_master_child(hierarchy, app, root):
    native(hierarchy, app)
    master = hierarchy.reserve_master(app, 'Master goal', ['main.py'], {'base_sha': BASE, 'source_fingerprint': 'fixture-source'})
    task = hierarchy.submit(app, dict(goal='Child goal', expected_paths=['main.py'], workflow='develop', parent_task_id=master['id'], confirmed=True))
    saved_native_completion(root, task)
    assert asyncio.run(hierarchy.action(app, task['id'], 'sync'))['status'] == 'COMPLETED'
    return master, task


@pytest.mark.parametrize('change', ['cancel_child', 'cancel_master', 'generation', 'source_binding'])
def test_34_completed_master_demotes_on_child_or_approval_invalidation_without_losing_usage(setup, change):
    from backend.usage_ledger import UsageLedger
    hierarchy, runner, app, root = setup
    master, child = completed_master_child(hierarchy, app, root)
    assert UsageLedger(hierarchy.store).collect(app['id'])['summary']['total_tokens'] == 24
    if change == 'cancel_child':
        asyncio.run(hierarchy.action(app, child['id'], 'cancel'))
        assert hierarchy.task(app, master['id'])['status'] == 'NEEDS_REVIEW'
    elif change == 'cancel_master':
        asyncio.run(hierarchy.action(app, master['id'], 'cancel'))
    elif change == 'generation':
        native(hierarchy, app)
    else:
        stored = hierarchy.task(app, master['id'])
        stored['source_fingerprint'] = 'different-master-source'
        hierarchy.save(stored)
    result = asyncio.run(hierarchy.action(app, child['id'], 'sync'))
    parent = hierarchy.task(app, master['id'])
    assert result['status'] != 'COMPLETED' and result['verification']['complete'] is False
    assert result['verification']['status'] != 'PASS' and 'completed_at' not in result
    assert parent['status'] != 'COMPLETED' and parent['verification']['complete'] is False
    assert 'completed_at' not in parent and parent['usage'] == []
    assert UsageLedger(hierarchy.store).collect(app['id'])['summary']['total_tokens'] == 24
    assert all(row['review_status'] is None and row['quality_verification_status'] != 'PASS' for row in result['usage'])
    assert runner.calls == []


@pytest.mark.parametrize('change', ['missing_record', 'source_delta', 'source_sha', 'contract'])
def test_35_previous_complete_flag_is_cleared_when_evidence_or_source_becomes_invalid(setup, monkeypatch, change):
    hierarchy, runner, app, root = setup
    native(hierarchy, app)
    child = submit(hierarchy, app)
    target, record = saved_native_completion(root, child)
    assert asyncio.run(hierarchy.action(app, child['id'], 'sync'))['verification']['complete'] is True
    if change == 'missing_record':
        target.unlink()
    elif change == 'source_delta':
        (root / 'unexpected.py').write_text('unexpected = True\n')
    elif change == 'source_sha':
        monkeypatch.setattr('backend.hierarchy.git_info', lambda path: dict(available=True, changed_files=[], conflicts=[], log=[{'hash': 'b' * 40}]))
    else:
        (root / 'scripts/orchestration/permissions.py').write_text('# changed native contract\n')
    result = asyncio.run(hierarchy.action(app, child['id'], 'sync'))
    assert result['status'] in {'STALE', 'CONFLICT'}
    assert result['verification']['complete'] is False and result['verification']['status'] != 'PASS'
    assert 'completed_at' not in result and runner.calls == []
