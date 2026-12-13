"""Offline regression specifications. Authored only; NOT TESTED this session."""
import json

import pytest

from backend.execution import observe_usage_event
from backend.store import Store
from backend.usage_ledger import UsageLedger, normalize, SEMANTICS, csv_document


def row(**values):
    return normalize(dict(source='native_attempt', project_id='p', source_identity='p:run:primary.json',
        session_id='session', cli_invocation_id='run', input_tokens=100, cached_input_tokens=40,
        output_tokens=20, reasoning_tokens=10, token_semantics=SEMANTICS, **values))


def test_subsets_are_not_added_twice():
    value=row()
    assert value['total_tokens']==120
    assert value['cost'] is None and value['model_calls'] is None


def test_missing_is_unknown_but_reported_zero_is_zero():
    unknown=normalize({'tokens':{},'semantics':SEMANTICS})
    zero=normalize({'tokens':{'input_tokens':0,'output_tokens':0},'semantics':SEMANTICS})
    assert unknown['total_tokens'] is None
    assert zero['total_tokens']==0 and zero['usage_complete']


@pytest.mark.parametrize('extra',[{'cached_input_tokens':101},{'reasoning_tokens':21},{'reported_total_tokens':999}])
def test_contradictions_never_become_complete_totals(extra):
    value=normalize({**row(),**extra})
    assert value['total_tokens'] is None and value['issues']


def test_unknown_semantics_and_subscription_have_no_inferred_total_or_cost():
    value=normalize(dict(input_tokens=5,output_tokens=2,token_semantics='unknown',
                         billing='chatgpt_subscription',cost_source='provider_reported',cost=1,currency='USD'))
    assert value['total_tokens'] is None and value['cost'] is None


def test_native_mirror_and_parent_envelope_count_once():
    native=row()
    mirror={**native,'source':'studio_phase','source_identity':'studio:job:0','observation_id':'studio:job:0:turn'}
    envelope=normalize({'source':'native_envelope','project_id':'p','observation_id':'envelope','accounting':'envelope'})
    rows,duplicates=UsageLedger._deduplicate([native,mirror,envelope,native.copy()])
    summary=UsageLedger.summarize(rows)
    assert duplicates==2 and summary['total_tokens']==120
    assert summary['sessions']==1 and summary['model_calls'] is None


def test_conflicting_same_source_is_not_summed():
    original=row()
    conflict={**original,'output_tokens':21,'total_tokens':121}
    rows,_=UsageLedger._deduplicate([original,conflict])
    assert rows[0]['record_status']=='CONFLICT'
    assert UsageLedger.summarize(rows)['total_tokens'] is None


def test_different_native_attempts_with_equal_tokens_remain_distinct():
    first=row()
    second={**first,'source_identity':'p:other:primary.json','session_id':'other','cli_invocation_id':'other'}
    rows,_=UsageLedger._deduplicate([first,second])
    assert UsageLedger.summarize(rows)['total_tokens']==240


def test_partial_sums_have_field_coverage_without_fake_complete_total():
    complete=row()
    incomplete=normalize(dict(source='native_attempt',source_identity='second',input_tokens=10,token_semantics=SEMANTICS))
    summary=UsageLedger.summarize([complete,incomplete])
    assert summary['total_tokens'] is None
    assert summary['known_sums']['total_tokens']==120
    assert summary['coverage']['output_tokens']=={'reported':1,'expected':2}


def test_turn_replay_is_deduplicated_but_equal_other_turn_is_counted():
    job={'phases':[{'ai':True}]}
    observe_usage_event(job,{'type':'thread.started','thread_id':'s'})
    event={'type':'turn.completed','turn_id':'turn-1','usage':{'input_tokens':5,'output_tokens':2}}
    observe_usage_event(job,event); observe_usage_event(job,event)
    observe_usage_event(job,{**event,'turn_id':'turn-2'})
    assert job['usage']['input_tokens']==10
    assert len(job['phases'][0]['usage_observations'])==2
    assert job['phases'][0]['duplicate_usage_events']==1


def test_response_alias_does_not_duplicate_authoritative_turn_usage():
    job={'phases':[{'ai':True}]}
    usage={'input_tokens':8,'output_tokens':3,'input_tokens_details':{'cached_tokens':4},'output_tokens_details':{'reasoning_tokens':2}}
    observe_usage_event(job,{'type':'response.completed','response':{'id':'r','usage':usage}})
    observe_usage_event(job,{'type':'turn.completed','turn_id':'t','usage':usage})
    observe_usage_event(job,{'type':'response.completed','response':{'id':'r','usage':usage}})
    assert job['usage']=={'input_tokens':8,'output_tokens':3,'cached_input_tokens':4,'reasoning_tokens':2}


def test_utc_boundaries_agent_mode_and_export_match(tmp_path):
    store=Store(tmp_path/'db')
    store.put('apps',{'id':'p','path':str(tmp_path/'project')})
    store.put('hierarchy_tasks',dict(id='task',app_id='p',native_task_id='native',mode='PROJECT_NATIVE',usage=[
        dict(source_identity='p:one',input_tokens=3,output_tokens=1,token_semantics=SEMANTICS,agent='developer',at='2026-12-12T23:59:59+00:00'),
        dict(source_identity='p:two',input_tokens=5,output_tokens=2,token_semantics=SEMANTICS,agent='reviewer',at='2026-12-13T00:00:00+00:00')]))
    ledger=UsageLedger(store)
    filters=dict(since='2026-12-13',until='2026-12-14',agent='reviewer',mode='PROJECT_NATIVE',group_by='day')
    result=ledger.collect('p',**filters)
    exported=json.loads(ledger.export('p',**filters))
    assert result==exported and result['summary']['total_tokens']==7
    assert result['groups'][0]['key']=='2026-12-13'
    assert len(ledger.collect('other')['rows'])==0
    store.db.close()


def test_csv_blocks_formula_metadata():
    value=csv_document([{'agent':'=CMD()','cost':None}])
    assert "'=CMD()" in value and 'UNKNOWN' in value


def test_global_export_masks_project_environment_secret(tmp_path):
    store=Store(tmp_path/'db')
    store.put('apps',{'id':'p','path':str(tmp_path/'project')})
    secret='fixture-private-value-12345'
    store.execute('INSERT INTO environments VALUES(?,?)',('p',json.dumps({'CUSTOM_SECRET':secret})))
    store.put('jobs',dict(id='job',app_id='p',kind='ai',agent=secret,phases=[]))
    exported=UsageLedger(store).export()
    assert secret not in exported and 'REDACTED' in exported
    store.db.close()


def test_undated_native_failure_cannot_disappear_into_complete_period(tmp_path):
    store=Store(tmp_path/'db')
    store.put('apps',{'id':'p','path':str(tmp_path/'project')})
    store.put('hierarchy_tasks',dict(id='task',app_id='p',usage=[
        dict(source_identity='known',input_tokens=3,output_tokens=1,token_semantics=SEMANTICS,created_at='2026-12-13T00:00:00Z'),
        dict(source_identity='unknown',input_tokens=None,output_tokens=None,usage_complete=False,created_at=None)]))
    result=UsageLedger(store).collect('p',since='2026-12-13',until='2026-12-14')
    assert result['undated_records_excluded']==1
    assert result['summary']['total_tokens'] is None
    assert result['summary']['known_sums']['total_tokens']==4
    assert not result['summary']['usage_complete']
    store.db.close()
