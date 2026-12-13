"""Independent offline QA probes: synthetic records only, never native/model execution."""
import asyncio
import copy
import json
import shutil
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from backend.adapters import PortfolioAdapter
from backend.comparisons import compare
from backend.hierarchy import Hierarchy
from backend.projects import defaults
from backend.store import Store
from backend.usage_ledger import UsageLedger
from test_hierarchy import FIXTURE, BASE, saved_native_completion


@pytest.fixture
def isolated(tmp_path, monkeypatch):
    root = tmp_path / 'native'
    shutil.copytree(FIXTURE, root)
    store = Store(tmp_path / 'db')
    calls = []
    runner = SimpleNamespace(clean=lambda value, app_id=None: value, busy=lambda app_id: False,
                             submit=lambda *args: calls.append(args))
    service = Hierarchy(store, runner)
    app = dict(id='qa-project', path=str(root), archived=False,
               settings=defaults(dict(dev_command=[], build_command=[], test_command=[], port=None)))
    app['settings'].update(permissions={'ai': True, 'edit': True, 'execute': True}, isolation='trusted', orchestration_opt_in=True)
    store.put('apps', app)
    monkeypatch.setattr('backend.hierarchy.git_info', lambda path: dict(available=True, changed_files=[], conflicts=[], log=[{'hash': BASE}]))
    monkeypatch.setattr('backend.hierarchy.source_fingerprint', lambda app: 'qa-source')
    detected = service.registry.detect(root)
    def configure(**extra):
        payload = dict(version=service.config(app)['version'], mode='PROJECT_NATIVE',
            adapter_id=detected['adapter_id'], contract_digest=detected['contract_digest'], role_mapping={}, confirmed=True)
        payload.update(extra)
        return service.configure(app, payload)
    configure()
    yield service, app, root, calls, configure
    store.db.close()


def task(service, app):
    return service.submit(app, dict(goal='QA synthetic change', expected_paths=['main.py'], workflow='develop', confirmed=True))


def test_unknown_actual_role_rejected_without_calls(isolated):
    service, app, root, calls, configure = isolated
    detected = service.registry.detect(root)
    with pytest.raises(HTTPException) as error:
        service.configure(app, dict(version=1, mode='PROJECT_NATIVE', adapter_id=detected['adapter_id'],
            contract_digest=detected['contract_digest'], role_mapping={'Developer': 'imaginary-admin'}, confirmed=True))
    assert error.value.status_code == 422 and not calls


def test_mutable_mode_input_returns_validation_error(isolated):
    service, app, root, calls, configure = isolated
    with pytest.raises(HTTPException) as error:
        service.configure(app, dict(version=1, mode=[], role_mapping={}, confirmed=True))
    assert error.value.status_code == 422 and not calls


def test_configuration_generation_change_prevents_old_completion_promotion(isolated):
    service, app, root, calls, configure = isolated
    child = task(service, app)
    assert child['status'] == 'BLOCKED'
    configure()  # Explicitly creates generation 2; original child is generation 1.
    saved_native_completion(root, child)
    result = asyncio.run(service.action(app, child['id'], 'sync'))
    assert result['status'] in {'STALE', 'CONFLICT'}, result
    assert result.get('verification', {}).get('complete') is not True
    assert not calls


def test_cancelled_handoff_does_not_reacquire_completion(isolated):
    service, app, root, calls, configure = isolated
    child = task(service, app)
    asyncio.run(service.action(app, child['id'], 'cancel'))
    saved_native_completion(root, child)
    result = asyncio.run(service.action(app, child['id'], 'sync'))
    assert result['status'] != 'COMPLETED', result
    assert not calls


def test_wrong_native_request_binding_cannot_complete(isolated):
    service, app, root, calls, configure = isolated
    child = task(service, app)
    target, record = saved_native_completion(root, child)
    record['request'] = 'different request'
    target.write_text(json.dumps(record))
    result = asyncio.run(service.action(app, child['id'], 'sync'))
    assert result['status'] == 'CONFLICT' and not result['verification']['complete'] and not calls


def test_reviewer_prompt_tampering_cannot_complete(isolated):
    service, app, root, calls, configure = isolated
    child = task(service, app)
    saved_native_completion(root, child)
    (root / '.codex/agents/reviewer.toml').write_text('model = "changed"\n')
    result = asyncio.run(service.action(app, child['id'], 'sync'))
    assert result['status'] in {'STALE', 'CONFLICT'} and not calls


def test_known_usage_survives_deleted_native_record_with_partial_coverage(isolated):
    service, app, root, calls, configure = isolated
    child = task(service, app)
    target, record = saved_native_completion(root, child)
    asyncio.run(service.action(app, child['id'], 'sync'))
    before = UsageLedger(service.store).collect(app['id'])
    assert before['summary']['total_tokens'] == 24
    target.unlink()
    asyncio.run(service.action(app, child['id'], 'sync'))
    after = UsageLedger(service.store).collect(app['id'])
    assert after['summary']['total_tokens'] is None
    assert after['summary']['known_sums']['total_tokens'] == 24 and not calls


def test_no_quality_claim_on_missing_usage_or_failed_independent_review():
    controls = dict(model='qa', reasoning='high', environment='same', context_fingerprint='same', cache_policy='same')
    result = dict(completion='PASS', tests='PASS', review='PASS', independent_review=True, evidence_valid=True,
                  unresolved_defects=0, observed_controls=controls, total_tokens=10, usage_complete=True)
    arms = [dict(id=arm, runs=[dict(result=copy.deepcopy(result))]) for arm in 'ABCD']
    for change in ({'usage_complete': False}, {'independent_review': False}, {'unresolved_defects': 1}, {'evidence_valid': False}):
        candidate = copy.deepcopy(arms)
        candidate[-1]['runs'][0]['result'].update(change)
        observed = compare(candidate, controls)
        assert observed['eligible'] is False and observed['token_savings_vs_A'] is None
