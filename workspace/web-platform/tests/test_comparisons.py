"""Future isolated coordinator tests. No execution in the implementation session."""
import asyncio
import copy
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from backend.comparisons import Comparisons, compare, ARMS
from backend.store import Store


class RunnerSpy:
    def __init__(self):
        self.calls=[]
    def clean(self,value,app_id=None):
        return value
    def submit(self,*args):
        self.calls.append(args)
        raise AssertionError('No execution permitted in plan-only tests')


@pytest.fixture
def setup(tmp_path,monkeypatch):
    store=Store(tmp_path/'db')
    app=dict(id='source',path=str(tmp_path/'source'),settings={})
    store.put('apps',app)
    monkeypatch.setattr('backend.comparisons.git_info',lambda path:dict(log=[{'hash':'a'*40}],changed_files=[],conflicts=[]))
    monkeypatch.setattr('backend.comparisons.source_fingerprint',lambda app:'fixture-fingerprint')
    runner=RunnerSpy()
    service=Comparisons(store,runner,SimpleNamespace(trusted_execution={}))
    yield service,runner,store
    store.db.close()


def payload():
    return dict(name='same acceptance',snapshot=dict(app_id='source',base_sha='a'*40,source_fingerprint='fixture-fingerprint'),
                requirement='Format KRW without float loss',acceptance=['Exact integer result','Invalid values rejected'],
                required_tests=[['python3','-m','unittest','discover']],controls=dict(model=None,reasoning=None,
                environment='isolated Linux fixture',context_fingerprint=None,cache_policy='record actual cached input',
                repetitions=1,max_runtime_seconds=900,max_jobs=12,native_workflow='develop',difficulty='AUTO'))


def test_create_is_persistent_plan_without_submitting(setup):
    service,runner,store=setup
    record=service.create(payload())
    assert list(ARMS)==['A','B','C','D']
    assert [a['id'] for a in record['arms']]==list(ARMS)
    assert service.get(record['id'])['status']=='PLANNED' and len(service.list())==1
    assert runner.calls==[] and not record['comparison']['eligible']
    assert record['comparison']['token_savings_vs_A'] is None


def test_run_is_disabled_even_if_http_confirmation_true(setup):
    service,runner,store=setup
    record=service.create(payload())
    with pytest.raises(HTTPException) as error:
        asyncio.run(service.run(record['id'],{'confirmed':True}))
    assert error.value.status_code==403 and runner.calls==[]


@pytest.mark.parametrize('patch',[{'results':{'A':{'total_tokens':1}}},{'grants':{'enabled':True}},{'fixture_root':'/home/sw/DevSpace/portfolio'}])
def test_client_cannot_supply_measurements_grants_or_external_fixture_root(setup,patch):
    service,runner,store=setup
    with pytest.raises(HTTPException):
        service.create({**payload(),**patch})
    assert runner.calls==[]


def test_stale_snapshot_rejected_without_execution(setup):
    service,runner,store=setup
    value=payload(); value['snapshot']['base_sha']='b'*40
    with pytest.raises(HTTPException):
        service.create(value)
    assert runner.calls==[]


def completed_arms(controls):
    result=dict(completion='PASS',tests='PASS',review='PASS',independent_review=True,evidence_valid=True,
                unresolved_defects=0,observed_controls=controls,total_tokens=100,usage_complete=True)
    return [dict(id=key,runs=[{'result':copy.deepcopy(result)}]) for key in ARMS]


def test_less_tokens_on_failed_quality_is_not_improvement():
    controls=dict(model='actual',reasoning='high',environment='same',context_fingerprint='context',cache_policy='same')
    arms=completed_arms(controls)
    arms[3]['runs'][0]['result'].update(tests='FAIL',total_tokens=1)
    assert compare(arms,controls)['token_savings_vs_A'] is None


def test_unknown_model_cache_or_context_never_yields_savings():
    controls=dict(model=None,reasoning='high',environment='same',context_fingerprint='context',cache_policy='same')
    assert not compare(completed_arms(controls),controls)['eligible']


def test_actual_equal_quality_and_controls_required_for_arithmetic():
    controls=dict(model='actual',reasoning='high',environment='same',context_fingerprint='context',cache_policy='same')
    arms=completed_arms(controls)
    arms[3]['runs'][0]['result']['total_tokens']=80
    result=compare(arms,controls)
    assert result['eligible'] and result['token_savings_vs_A']['D']==0.2
    arms[2]['runs'][0]['result']['observed_controls']={**controls,'reasoning':'medium'}
    assert not compare(arms,controls)['eligible']


def test_native_review_pending_is_not_forged_completion():
    controls=dict(model='actual',reasoning='high',environment='same',context_fingerprint='context',cache_policy='same')
    arms=completed_arms(controls)
    arms[1]['runs'][0]['result']['review']='NEEDS_REVIEW'
    assert not compare(arms,controls)['eligible']


def test_export_preserves_not_tested_and_unknown(setup):
    service,runner,store=setup
    record=service.create(payload())
    assert 'IMPLEMENTED_PENDING_VERIFICATION' in service.export(record['id'])
    assert 'NOT_TESTED' in service.export(record['id'],'csv') and runner.calls==[]


@pytest.mark.parametrize('selected,parent_expected',[('B',False),('D',True)])
def test_native_arms_delegate_once_and_keep_review_gate(setup,monkeypatch,selected,parent_expected):
    service,runner,store=setup
    record=service.create(payload())
    record=service._load(record['id'])
    for arm in record['arms']:
        if arm['id']==selected:
            break
        arm['runs'][0]['status']='COMPLETED'
    service._save(record)
    calls=[]
    def master(app,goal,scope,binding):
        calls.append('master')
        return {'id':'master'}
    def submit(app,payload):
        calls.append(payload)
        store.put('hierarchy_tasks',dict(id='native',app_id=app['id'],status='REVIEW',usage=[]))
        return {'id':'native','status':'REVIEW','job_id':None}
    async def action(app,task_id,operation):
        calls.append(operation)
        return {'id':task_id,'status':'NEEDS_REVIEW'}
    service.hierarchy=SimpleNamespace(reserve_master=master,submit=submit,action=action)
    service.trusted={'enabled':True}
    monkeypatch.setattr(service,'_fixture',lambda *args:({'id':'source'}, {'expected_paths':['currency.py']}))
    first=asyncio.run(service.run(record['id'],{'confirmed':True}))
    chosen=next(a for a in first['arms'] if a['id']==selected)['runs'][0]
    assert (chosen['parent_task_id']=='master') is parent_expected
    second=asyncio.run(service.run(record['id'],{'confirmed':True}))
    assert second['status']=='NEEDS_REVIEW' and runner.calls==[]
    assert sum(isinstance(c,dict) for c in calls)==1
    assert ('master' in calls) is parent_expected


def test_queued_existing_studio_job_is_not_resubmitted(setup,monkeypatch):
    service,runner,store=setup
    record=service.create(payload()); record=service._load(record['id'])
    run=record['arms'][0]['runs'][0]
    run.update(status='RUNNING',checkpoint='implement',job_ids=['existing'])
    store.put('jobs',dict(id='existing',app_id='source',status='queued'))
    service._save(record); service.trusted={'enabled':True}
    monkeypatch.setattr(service,'_fixture',lambda *args:({'id':'source'},{}))
    result=asyncio.run(service.run(record['id'],{'confirmed':True}))
    assert result['arms'][0]['runs'][0]['job_ids']==['existing'] and runner.calls==[]
