"""Canonical, reported-only usage over existing jobs and native attempt records.

No model, native script or process is invoked here. Parent envelopes never become
billable observations. Unknown counters remain null; known partial sums are separate.
"""
from collections import defaultdict
import csv
from datetime import datetime, time, timezone
import hashlib
import io
import json
import math
import os

from .execution import OBSERVED_TOKEN_FIELDS, valid_usage_report
from .security import fail, redact

SCHEMA = 1
SEMANTICS = 'codex_input_output_subsets_v1'
MODES = {'PROJECT_NATIVE', 'STUDIO_MANAGED', 'MANUAL'}
GROUPS = {'project','agent','task','parent_task','phase','attempt_kind','milestone','mode','day','week','month'}
COUNTERS = (*OBSERVED_TOKEN_FIELDS, 'total_tokens', 'model_calls')


def redact_records(store, value):
    secrets = [v for k,v in os.environ.items() if any(name in k.upper() for name in ('KEY','TOKEN','SECRET','PASSWORD'))]
    # Global exports must mask known per-project secrets as well as host secrets.
    for entry in store.query('SELECT data FROM environments'):
        try:
            settings=json.loads(entry['data'])
            secrets.extend(v for v in settings.values() if isinstance(v,str))
        except (ValueError,TypeError,AttributeError):
            continue
    return redact(value,secrets)


def number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value >= 0 else None


def count(value):
    return value if type(value) is int and value >= 0 else None


def moment(value):
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(timezone.utc)
    except ValueError:
        return None


def boundary(value):
    if not value:
        return None
    try:
        if len(value) == 10:
            return datetime.combine(datetime.strptime(value, '%Y-%m-%d').date(), time(), timezone.utc)
    except (ValueError, TypeError):
        pass
    parsed = moment(value)
    if parsed is None:
        fail('Use YYYY-MM-DD or an ISO 8601 timestamp with timezone', 422)
    return parsed


def json_cell(value):
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return 'UNKNOWN' if value is None else value


def csv_document(rows):
    output = io.StringIO(newline='')
    columns = sorted({key for row in rows for key in row}) or ['status']
    writer = csv.DictWriter(output, columns)
    writer.writeheader()
    for row in rows:
        encoded = {}
        for key in columns:
            value = json_cell(row.get(key))
            # Metadata can originate in untrusted project records; avoid formulas.
            encoded[key] = "'" + value if isinstance(value, str) and value.startswith(('=', '+', '-', '@', '\t', '\r')) else value
        writer.writerow(encoded)
    return output.getvalue()


def normalize(source):
    row = dict(source)
    tokens = valid_usage_report(source.get('tokens', source))
    row.update({key:tokens.get(key) for key in OBSERVED_TOKEN_FIELDS})
    row['token_semantics'] = source.get('token_semantics', source.get('semantics'))
    issues = list(source.get('issues', [])) if isinstance(source.get('issues', []), list) else []
    inside = row['input_tokens']
    outside = row['output_tokens']
    cached = row['cached_input_tokens']
    reasoning = row['reasoning_tokens']
    valid_subsets = not ((inside is not None and cached is not None and cached > inside) or
                         (outside is not None and reasoning is not None and reasoning > outside))
    if not valid_subsets:
        issues.append('TOKEN_SUBSET_CONFLICT')
    total = inside + outside if inside is not None and outside is not None and row['token_semantics'] == SEMANTICS and valid_subsets else None
    reported_total = count(source.get('reported_total_tokens', source.get('total_tokens')))
    if reported_total is not None and total is not None and reported_total != total:
        issues.append('REPORTED_TOTAL_CONFLICT')
        total = None
    row['total_tokens'] = total
    row['reported_total_tokens'] = reported_total
    row['usage_complete'] = bool(source.get('usage_complete', inside is not None and outside is not None)) and total is not None
    row['model_calls'] = count(source.get('model_calls'))
    row['duration_seconds'] = number(source.get('duration_seconds'))
    row['reworks'] = count(source.get('reworks', source.get('rework')))
    row['attempt_kind'] = source.get('attempt_kind') or ('rework' if row['reworks'] else 'initial' if row['reworks'] == 0 else 'UNKNOWN')
    row['cost'] = number(source.get('cost')) if source.get('cost_source') == 'provider_reported' and source.get('billing') != 'chatgpt_subscription' else None
    row['currency'] = source.get('currency') if row['cost'] is not None and isinstance(source.get('currency'), str) else None
    if row['currency'] is None:
        row['cost'] = None
    row['issues'] = issues
    row['record_status'] = 'CONFLICT' if issues else 'OBSERVED' if any(tokens.values()) or tokens else 'UNKNOWN'
    return row


class UsageLedger:
    def __init__(self, store):
        self.store = store

    def _native(self, app_id):
        if not self.store.query("SELECT name FROM sqlite_master WHERE type='table' AND name='hierarchy_tasks'"):
            return []
        sql = 'SELECT data FROM hierarchy_tasks' + (' WHERE app_id=?' if app_id else '')
        rows = []
        for entry in self.store.query(sql, (app_id,) if app_id else ()):
            try:
                task = json.loads(entry['data'])
            except (ValueError, TypeError):
                continue
            observations = task.get('usage')
            if isinstance(observations, dict):
                observations = observations.get('rows', [])
            if not isinstance(observations, list):
                observations = []
            for index, value in enumerate(observations):
                if not isinstance(value, dict):
                    continue
                row = {**value, 'source':'native_attempt', 'project_id':task.get('app_id'),
                       'parent_task_id':task.get('parent_task_id'), 'child_task_id':task.get('child_task_id'),
                       'task_id':task.get('native_task_id') or task.get('id'), 'hierarchy_task_id':task.get('id'),
                       'job_id':task.get('job_id'), 'mode':task.get('mode','PROJECT_NATIVE')}
                row.setdefault('created_at', value.get('at') or task.get('created_at'))
                row.setdefault('source_identity', value.get('evidence') or value.get('attempt_id'))
                row.setdefault('observation_id', row.get('source_identity'))
                row.setdefault('cli_invocation_id', row.get('source_identity'))
                rows.append(normalize(row))
            if not observations:
                rows.append(normalize(dict(source='native_envelope', project_id=task.get('app_id'),
                    task_id=task.get('id'), parent_task_id=task.get('parent_task_id'), child_task_id=task.get('child_task_id'),
                    job_id=task.get('job_id'), mode=task.get('mode','PROJECT_NATIVE'), agent=None,
                    phase='native_delegation', created_at=task.get('created_at'),
                    observation_id='native-envelope:' + str(task.get('id')), accounting='envelope',
                    duration_seconds=None, envelope_duration_seconds=number(task.get('duration_seconds')))))
        return rows

    def _studio(self, app_id):
        rows = []
        for job in self.store.items('jobs', app_id):
            if job.get('kind') == 'native' or job.get('execution_owner') in {'project_native','PROJECT_NATIVE'}:
                continue  # Native attempts, not wrapper totals, are authoritative.
            phases = job.get('phases') or []
            if not phases:
                phases = [dict(name=job.get('kind'), agent=job.get('agent'), ai=job.get('kind') in {'ai','analysis','review','orchestrate'}, usage=job.get('usage',{}), usage_complete=job.get('usage_complete',False), session_id=job.get('session_id'), duration_seconds=job.get('duration_seconds'))]
            for phase_index, phase in enumerate(phases):
                if not phase.get('ai'):
                    continue
                invocation = f'studio:{job["id"]}:{phase_index}'
                observations = phase.get('usage_observations')
                if not isinstance(observations, list) or not observations:
                    raw = phase.get('usage_reports')
                    reports = [valid_usage_report(v) for v in raw] if isinstance(raw,list) else [valid_usage_report(phase.get('usage',{}))]
                    merged = {key:sum(v[key] for v in reports) if reports and all(key in v for v in reports) else None for key in OBSERVED_TOKEN_FIELDS}
                    observations = [dict(tokens=merged, event_id='legacy-phase-total', semantics=SEMANTICS,
                                         usage_complete=phase.get('usage_complete', bool(reports) and all('input_tokens' in v and 'output_tokens' in v for v in reports)))]
                for index, observation in enumerate(observations):
                    if not isinstance(observation, dict):
                        continue
                    phase_time = moment(phase.get('started_at'))
                    phase_end = moment(phase.get('finished_at'))
                    duration = (phase_end-phase_time).total_seconds() if phase_time and phase_end else number(phase.get('duration_seconds'))
                    session = observation.get('session_id') or phase.get('session_id') or (job.get('session_id') if len(phases)==1 else None)
                    event_id = observation.get('event_id', str(index))
                    row = dict(source='studio_phase', project_id=job['app_id'], job_id=job['id'],
                        parent_task_id=job.get('parent_task_id'), child_task_id=job.get('child_task_id'),
                        task_id=job.get('autonomy_task_id') or job.get('task_id') or job['id'],
                        milestone=job.get('milestone'), mode=job.get('execution_mode',job.get('mode','STUDIO_MANAGED')),
                        agent=phase.get('agent') or job.get('agent'), phase=phase.get('name'),
                        attempt_kind='rework' if job.get('retry_attempt',0) or job.get('autonomy_rework',0) else 'initial',
                        reworks=count(job.get('retry_attempt',0)), session_id=session,
                        source_identity=invocation, cli_invocation_id=invocation if session else None,
                        observation_id=f'{invocation}:{event_id}', event_id=event_id,
                        tokens=observation.get('tokens', {}), token_semantics=observation.get('semantics',SEMANTICS),
                        reported_total_tokens=observation.get('reported_total_tokens'), model_calls=observation.get('model_calls'),
                        requested_model=phase.get('requested_model'), observed_model=phase.get('observed_model') or (job.get('observed_model') if len(phases)==1 else None),
                        requested_reasoning=phase.get('requested_reasoning'), observed_reasoning=phase.get('observed_reasoning'),
                        model_policy_source=phase.get('model_policy_source'),
                        duration_seconds=duration if index==0 else None, created_at=phase.get('started_at') or job.get('started_at') or job.get('created_at'),
                        finished_at=phase.get('finished_at') or job.get('finished_at'),
                        status=phase.get('status',job.get('status')), review_status=job.get('verification_status'),
                        test_status=job.get('test_status'), first_review_pass=job.get('first_review_pass'),
                        usage_complete=observation.get('usage_complete', phase.get('usage_complete',False)),
                        cost=None, currency=None, billing='codex_account_unknown')
                    rows.append(normalize(row))
        return rows

    @staticmethod
    def _deduplicate(rows):
        native_sessions = {(r.get('project_id'),r.get('session_id')) for r in rows if r['source']=='native_attempt' and r.get('session_id')}
        chosen, duplicates = {}, 0
        for row in rows:
            if row['source']=='studio_phase' and (row.get('project_id'),row.get('session_id')) in native_sessions:
                duplicates += 1
                continue
            identity = row.get('source_identity') if row['source']=='native_attempt' else row.get('observation_id')
            if not identity:
                row['issues'].append('EXECUTION_IDENTITY_UNKNOWN')
                row['accounting']='unattributed'
                identity='unattributed:'+str(len(chosen))
            key=(row.get('project_id'),identity)
            if key not in chosen:
                chosen[key]=row
                continue
            duplicates += 1
            old=chosen[key]
            if any(old.get(f)!=row.get(f) for f in (*COUNTERS,'session_id','observed_model')):
                old['issues'].append('DUPLICATE_SOURCE_CONFLICT')
                old.update({f:None for f in COUNTERS})
                old['usage_complete']=False
                old['record_status']='CONFLICT'
        return list(chosen.values()), duplicates

    @staticmethod
    def summarize(rows):
        counted=[r for r in rows if r.get('accounting') not in {'envelope','unattributed'}]
        output=dict(observations=len(rows), accountable_observations=len(counted), known_sums={}, coverage={},
                    cost=None,currency=None,model_calls=None,duplicate_model_calls=None,
                    usage_complete=bool(counted) and all(r['usage_complete'] for r in counted))
        for field in COUNTERS:
            known=[r[field] for r in counted if r.get(field) is not None]
            output[field]=sum(known) if counted and len(known)==len(counted) else None
            output['known_sums'][field]=sum(known) if known else None
            output['coverage'][field]=dict(reported=len(known),expected=len(counted))
        if not output['usage_complete']:
            output['total_tokens']=None
        sessions={(r.get('project_id'),r['session_id']) for r in counted if r.get('session_id')}
        invocations={r['cli_invocation_id'] for r in counted if r.get('cli_invocation_id')}
        output['sessions']=len(sessions) if sessions else None
        output['cli_invocations']=len(invocations) if invocations else None
        durations={}
        for row in counted:
            key=row.get('cli_invocation_id') or row.get('source_identity')
            if key and row['duration_seconds'] is not None:
                durations.setdefault(key,row['duration_seconds'])
        output['duration_seconds']=sum(durations.values()) if durations else None
        output['duration_basis']='sum_of_disjoint_observed_execution_durations; not project wall clock'
        costs=[r for r in counted if r.get('cost') is not None and r.get('currency')]
        currencies={r['currency'] for r in costs}
        if counted and len(costs)==len(counted) and len(currencies)==1:
            output.update(cost=sum(r['cost'] for r in costs),currency=next(iter(currencies)))
        review_rows={r.get('source_identity'):r for r in counted if r.get('phase') in {'review','reviewer'} or r.get('standard_role')=='Reviewer'}
        output['review_attempts']=len(review_rows) if review_rows else None
        review_outcomes=[r.get('review_status') for r in review_rows.values()]
        output['final_review_result']='PASS' if review_outcomes and all(v=='PASS' for v in review_outcomes) else 'FAIL' if 'FAIL' in review_outcomes else None
        first_by_task={}
        for row in counted:
            if isinstance(row.get('first_review_pass'),bool):
                key=(row.get('project_id'),row.get('task_id'))
                first_by_task.setdefault(key,set()).add(row['first_review_pass'])
        first=[next(iter(values)) for values in first_by_task.values() if len(values)==1]
        output['first_review_pass_rate']=sum(first)/len(first) if first else None
        output['rework_tokens']=sum(r['total_tokens'] for r in counted if r.get('attempt_kind')=='rework') if counted and all(r['total_tokens'] is not None for r in counted) else None
        output['issues']=sorted({issue for r in rows for issue in r['issues']})
        return output

    def collect(self, app_id=None, group_by='project', since=None, until=None, mode=None, agent=None):
        if group_by not in GROUPS or (mode is not None and mode not in MODES):
            fail('Unsupported metrics group or execution mode',422)
        if agent is not None and (not isinstance(agent,str) or len(agent)>100):
            fail('Invalid agent filter',422)
        start,end=boundary(since),boundary(until)
        if start and end and start>=end:
            fail('until must be later than since',422)
        rows,duplicates=self._deduplicate(self._native(app_id)+self._studio(app_id))
        filtered=[]
        undated=0
        for row in rows:
            stamp=moment(row.get('created_at'))
            if mode and row.get('mode')!=mode or agent and row.get('agent')!=agent:
                continue
            if (start or end) and stamp is None:
                undated+=1
                continue
            if start and stamp<start or end and stamp>=end:
                continue
            filtered.append(row)
        groups=defaultdict(list)
        fields={'project':'project_id','agent':'agent','task':'task_id','parent_task':'parent_task_id',
                'phase':'phase','attempt_kind':'attempt_kind','milestone':'milestone','mode':'mode'}
        for row in filtered:
            if group_by in {'day','week','month'}:
                stamp=moment(row.get('created_at'))
                key=stamp.strftime('%Y-%m-%d') if stamp and group_by=='day' else stamp.strftime('%G-W%V') if stamp and group_by=='week' else stamp.strftime('%Y-%m') if stamp else 'UNKNOWN'
            else:
                key=row.get(fields[group_by]) or 'UNKNOWN'
            groups[str(key)].append(row)
        summary=self.summarize(filtered)
        summary['duplicate_usage_records_removed']=duplicates
        grouped=[dict(key=k,group_by=group_by,**self.summarize(v)) for k,v in sorted(groups.items())]
        if undated:
            # A date filter cannot prove that undated attempts fall outside it.
            # Preserve observed partial sums, but do not present a complete period.
            for value in [summary,*grouped]:
                value.update(usage_complete=False,period_coverage='UNKNOWN')
                value['issues']=sorted(set(value['issues'])|{'UNDATED_EXECUTION_COVERAGE_UNKNOWN'})
                for field in COUNTERS:
                    value[field]=None
                    value['coverage'][field]['expected']+=undated
                for field in ('cost','duration_seconds','cli_invocations','sessions','rework_tokens'):
                    value['known_sums'][field]=value.get(field)
                    value[field]=None
                value['currency']=None
        return redact_records(self.store,dict(schema_version=SCHEMA,verification_status='IMPLEMENTED_PENDING_VERIFICATION',
                    filters=dict(app_id=app_id,group_by=group_by,since=since,until=until,mode=mode,agent=agent),
                    rows=filtered,groups=grouped,
                    summary=summary,unknowns=['Actual provider request count/currency cost are UNKNOWN when not reported.',
                    'Completed CLI turns are not provider-call counts; cached/reasoning subsets are not added twice.'],
                    undated_records_excluded=undated))

    def export(self, app_id=None, format='json', **filters):
        if format not in {'json','csv'}:
            fail('Export format must be json or csv',422)
        result=self.collect(app_id=app_id,**filters)
        return json.dumps(result,ensure_ascii=False,indent=2) if format=='json' else csv_document(result['rows'])
