"""Persistent coordination over Runner jobs; never starts a process of its own."""
import asyncio
import copy
import json
import math
import re
import time
from datetime import datetime

from fastapi import HTTPException

from .approval_policy import OPERATION_APPROVAL, effective_approval_policy
from .execution import configured_command
from .projects import agents, analyze, file_snapshot, git_info, source_fingerprint, upgrade_settings
from .security import digest, fail, parts, sensitive
from .store import now, uid

KEYS = ('PROJECT_CONTEXT', 'ARCHITECTURE', 'CURRENT_STATE', 'ROADMAP', 'DEVELOPMENT_HISTORY', 'VERIFICATION', 'TECHNICAL_DEBT', 'NEXT_ACTION')
DEFAULTS = dict(watch=True, use_models=False, scan_interval_seconds=15, debounce_seconds=2)
ACTIVE = {'running', 'pausing'}


def structured(job):
    """Only the final assistant message is authoritative, never tools/log JSON."""
    messages = []
    for line in job.get('output', '').splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event,dict):
            continue
        item = event.get('item', {})
        if not isinstance(item,dict):
            continue
        if event.get('type') == 'item.completed' and item.get('type') == 'agent_message':
            messages.append(item.get('text', ''))
    if not messages:
        fail('Structured final assistant response is missing', 422)
    value = messages[-1].strip()
    if value.startswith('```'):
        value = '\n'.join(value.splitlines()[1:-1])
    try:
        result = json.loads(value)
    except ValueError:
        fail('Final assistant response must be a JSON object', 422)
    if not isinstance(result, dict):
        fail('Final assistant response must be an object', 422)
    return result


def validate_tasks(tasks, app):
    if not isinstance(tasks, list) or len(tasks) > 100:
        fail('Roadmap requires at most 100 tasks', 422)
    roles = {r['name'] for r in agents(app['path'])}
    ids = set()
    result = []
    for item in tasks:
        if not isinstance(item, dict):
            fail('Task must be an object', 422)
        task = copy.deepcopy(item)
        if not isinstance(task.get('id'), str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', task['id']) or task['id'] in ids:
            fail('Unique bounded task IDs are required', 422)
        ids.add(task['id'])
        if task.get('agent') not in roles:
            fail('Task must select an existing role', 422)
        if not isinstance(task.get('goal'), str) or not 1 <= len(task['goal']) <= 4000:
            fail('A bounded task goal is required', 422)
        for field in ('dependencies', 'expected_paths', 'acceptance'):
            value = task.get(field)
            if not isinstance(value, list) or len(value) > 100 or any(not isinstance(v, str) or not v or len(v) > 1000 for v in value) or len(value) != len(set(value)):
                fail('Task lists must contain unique bounded strings', 422)
        if not task['expected_paths'] or not task['acceptance']:
            fail('Expected paths and acceptance checks are required', 422)
        for path in task['expected_paths']:
            if path.endswith('//'):
                fail('Task path is not canonical',422)
            try:
                normalized = '/'.join(parts(path.rstrip('/')))
            except Exception:
                fail('Task path is private or outside project',422)
            if normalized != path.rstrip('/') or any(sensitive(p) for p in normalized.split('/')) or normalized in {'STATE.md', 'project.json'} or any(p.startswith('.') for p in normalized.split('/')):
                fail('Task path is private, reserved or noncanonical', 422)
        if not isinstance(task.get('human_gate_required'), bool):
            fail('human_gate_required must be explicit', 422)
        # Clients and model output cannot manufacture completion evidence.
        task.update(status='proposed', evidence=[])
        result.append(task)
    edges = {t['id']: t['dependencies'] for t in result}
    visited, visiting = set(), set()
    def visit(node):
        if node in visiting:
            fail('Task dependencies contain a cycle', 422)
        if node in visited:
            return
        visiting.add(node)
        for dep in edges[node]:
            if dep not in edges:
                fail('Task dependency does not exist', 422)
            visit(dep)
        visiting.remove(node)
        visited.add(node)
    for node in edges:
        visit(node)
    return result


def limits(value):
    if not isinstance(value, dict) or set(value) - {'max_jobs', 'max_runtime_seconds', 'max_reworks', 'max_tokens', 'max_cost'}:
        fail('Invalid automation limits', 422)
    merged = {**dict(max_jobs=12, max_runtime_seconds=3600, max_reworks=2, max_tokens=None, max_cost=None), **value}
    for key, low, high in [('max_jobs', 1, 12), ('max_runtime_seconds', 1, 3600), ('max_reworks', 0, 2)]:
        v = merged[key]
        if not isinstance(v, int) or isinstance(v, bool) or not low <= v <= high:
            fail('Automation limit out of safe range: ' + key, 422)
    for key in ('max_tokens', 'max_cost'):
        v = merged[key]
        if v is not None and (not isinstance(v, (int, float)) or isinstance(v, bool) or not math.isfinite(v) or v <= 0):
            fail('Budget must be positive or null', 422)
    return merged


class Autonomy:
    def __init__(self, store, runner):
        self.store, self.runner = store, runner
        self.last_scan = {}
        self.inflight = set()

    def load(self, app_id):
        rows = self.store.query('SELECT data FROM autonomy WHERE app_id=?', (app_id,))
        return json.loads(rows[0]['data']) if rows else dict(settings=dict(DEFAULTS), analysis=dict(status='idle', current=None, history=[], baseline=None, pending_reasons=[], model_jobs=[], unknowns=[], error=None, updated_at=None), roadmap=dict(version=0, analysis_id=None, status='unreviewed', tasks=[], next_action='Analyze project', baseline=None), run=None)

    def save(self, app_id, state):
        state = self.runner.clean(state, app_id)
        if state.get('run'):
            state['run']['task_results'] = [copy.deepcopy(t) for t in state['roadmap']['tasks'] if t['id'] in state['run'].get('task_ids',[])] if state['run'].get('approved_plan_version') == state['roadmap']['version'] else state['run'].get('task_results',[])
            self.store.execute('INSERT INTO autonomy_runs VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data',(state['run']['id'],app_id,json.dumps(state['run'])))
        if state['roadmap']['version']:
            self.store.execute('INSERT INTO autonomy_plans VALUES(?,?,?) ON CONFLICT(app_id,version) DO UPDATE SET data=excluded.data',(app_id,state['roadmap']['version'],json.dumps(state['roadmap'])))
        self.store.execute('INSERT INTO autonomy VALUES(?,?) ON CONFLICT(app_id) DO UPDATE SET data=excluded.data', (app_id, json.dumps(state)))
        return state

    def view(self, app_id):
        state = self.load(app_id)
        return {**state, 'run_history': [json.loads(r['data']) for r in self.store.query('SELECT data FROM autonomy_runs WHERE app_id=? ORDER BY rowid DESC LIMIT 20',(app_id,))], 'capabilities': dict(monetary_accounting=False, token_hard_limit=False, independent_analysis=True, automatic_git=False, automatic_deploy=False, cpu_hard_limit=False, disk_hard_limit=False)}

    def summary(self, app_id):
        state = self.load(app_id)
        return dict(analysis_status=state['analysis']['status'], run_status=state['run']['status'] if state['run'] else 'idle', next_action=state['roadmap']['next_action'], plan_version=state['roadmap']['version'])

    def baseline(self, app):
        fingerprint = source_fingerprint(app)
        hashes, _, incomplete = file_snapshot(app['path'], skip_paths=self.artifact_paths(app))
        if not fingerprint or incomplete:
            fail('Bounded source snapshot is incomplete; analysis is BLOCKED', 422)
        git = git_info(app['path'])
        jobs = sorted((dict(id=j['id'], kind=j['kind'], status=j['status'], exit_code=j.get('exit_code'), source=j.get('source_fingerprint'), config=j.get('execution_fingerprint'), verification_status=j.get('verification_status')) for j in self.store.items('jobs', app['id']) if j['status'] not in {'queued', 'running'} and not j.get('analysis_id')), key=lambda j:j['id'])
        docs = {p:h for p,h in hashes.items() if p.lower().endswith(('.md', '.rst', '.txt'))}
        value = dict(source_fingerprint=fingerprint, git_sha=git['log'][0]['hash'] if git['log'] else None, branch=git['branch'], git_identity=git.get('repository_identity'), git_available=git['available'], git_reason=git.get('reason'), doc_fingerprint=digest(json.dumps(docs, sort_keys=True)), test_fingerprint=digest(json.dumps(jobs, sort_keys=True)), execution_fingerprint=self.runner.execution_fingerprint(app), documents=docs, analysis_options=dict(use_models=self.load(app['id'])['settings']['use_models'],ai_permission=app['settings']['permissions']['ai']))
        value['digest'] = digest(json.dumps(value, sort_keys=True))
        return value, hashes, jobs

    @staticmethod
    def artifact_paths(app):
        # Match source_fingerprint's canonical exact subtree, including nested paths.
        return {'/'.join(parts(app['settings'].get('artifact_path', 'dist')))}

    def require_execution_consent(self, app):
        if self.runner.hierarchy:
            self.runner.hierarchy.mode_guard(app, {'kind': 'orchestrate'})
        if app['archived'] or not all(app['settings']['permissions'][p] for p in ('ai','execute','edit')):
            fail('Active project with explicit ai, execute and edit permissions is required',403)
        if (app['analysis'].get('agents') or any(role['source']=='project' for role in agents(app['path']))) and not app['settings'].get('orchestration_opt_in'):
            fail('Project orchestration requires existing orchestration_opt_in',409)

    async def execution_allowed(self, app, state):
        try:
            self.require_execution_consent(app)
            return True
        except HTTPException as error:
            run=state['run']
            run.update(status='blocked',stop_reason=error.detail,updated_at=now())
            # Persist the stop before cancellation yields; never submit a successor.
            self.save(app['id'],state)
            job=self.store.get('jobs',run['active_job_id']) if run.get('active_job_id') else None
            if job and job.get('autonomy_run_id')==run['id']:
                await self.runner.cancel(job)
            return False

    def documents(self, app_id, version=None):
        if version is None:
            rows = self.store.query('SELECT MAX(version) AS v FROM autonomy_documents WHERE app_id=?', (app_id,))
            version = rows[0]['v']
        rows = self.store.query('SELECT data FROM autonomy_documents WHERE app_id=? AND version=? ORDER BY key', (app_id, version))
        state = self.load(app_id)
        return [{**json.loads(r['data']), 'stale': state['analysis']['status'] in {'stale','debouncing','running','queued','blocked','interrupted'}} for r in rows]

    def publish(self, app, state, current, contents, evidence, tasks=None, reviewed=False):
        app_id = app['id']
        rows = self.store.query('SELECT MAX(version) AS v FROM autonomy_documents WHERE app_id=?',(app_id,))
        version = (rows[0]['v'] or 0) + 1
        preserve_plan = tasks is None and state['roadmap']['version'] > 0
        if tasks is None:
            tasks = copy.deepcopy(state['roadmap']['tasks'])
        plan = state['roadmap'] if preserve_plan else dict(version=state['roadmap']['version']+1, analysis_id=current['id'], status='reviewed' if reviewed else 'unreviewed', tasks=tasks, next_action=tasks[0]['goal'] if tasks else 'UNKNOWN: define and approve evidence-backed tasks', baseline=current['baseline'])
        if preserve_plan and plan.get('baseline') and any(plan['baseline'].get(k)!=current['baseline'].get(k) for k in ('source_fingerprint','execution_fingerprint')):
            plan['status']='stale'
            plan['next_action']='Review source/config changes and approve an updated plan'
            for task in plan['tasks']:
                if task['status']=='checks_passed' and (not task.get('evidence') or any(e.get('source_fingerprint')!=current['baseline']['source_fingerprint'] or e.get('execution_fingerprint')!=current['baseline']['execution_fingerprint'] for e in task['evidence'])):
                    task['status']='stale_checks'
            if plan['tasks'] and all(t['status']=='checks_passed' for t in plan['tasks']):
                plan.update(status='checks_current',next_action='Automatic checks passed; human verification remains separate')
        docs = []
        for key in KEYS:
            content = contents[key]
            if key == 'ROADMAP':
                content = json.dumps(plan, ensure_ascii=False, indent=2)
            docs.append(dict(key=key, version=version, content=content, content_hash=digest(content), baseline=current['baseline'], analysis_id=current['id'], evidence=evidence, created_at=now(), stale=False, review_status='reviewed' if reviewed else 'deterministic/unreviewed'))
        current.update(published_version=version, finished_at=now())
        state['roadmap'] = plan
        # One SQLite transaction publishes all eight artifacts and matching plan.
        with self.store.lock, self.store.db:
            for doc in docs:
                self.store.db.execute('INSERT INTO autonomy_documents VALUES(?,?,?,?)', (app_id, version, doc['key'], json.dumps(self.runner.clean(doc, app_id))))
            self.store.db.execute('INSERT INTO autonomy_plans VALUES(?,?,?) ON CONFLICT(app_id,version) DO UPDATE SET data=excluded.data',(app_id,plan['version'],json.dumps(self.runner.clean(plan,app_id))))
            self.store.db.execute('INSERT INTO autonomy VALUES(?,?) ON CONFLICT(app_id) DO UPDATE SET data=excluded.data', (app_id, json.dumps(self.runner.clean(state, app_id))))

    async def request(self, app, payload, trigger='manual'):
        if self.runner.hierarchy:
            self.runner.hierarchy.mode_guard(app, {'kind': 'analysis'})
        app_id = app['id']
        if set(payload) - {'mode','use_models'} or payload.get('mode','incremental') not in {'incremental','full'} or ('use_models' in payload and not isinstance(payload['use_models'],bool)):
            fail('Invalid analysis request',422)
        existing_run=self.load(app_id)['run']
        if existing_run and existing_run['status'] in ACTIVE:
            fail('Pause or stop active development before analysis',409)
        if app_id in self.inflight or self.runner.busy(app_id):
            fail('Project is busy; analysis was not duplicated',409)
        with self.runner.claim(app_id):
            self.inflight.add(app_id)
            try:
                state = self.load(app_id)
                if 'use_models' in payload and payload['use_models'] != state['settings']['use_models']:
                    state['settings']['use_models'] = payload['use_models']
                    self.save(app_id,state)
                baseline, hashes, jobs = await asyncio.to_thread(self.baseline, app)
                analysis = state['analysis']
                if analysis['baseline'] and analysis['baseline']['digest'] == baseline['digest']:
                    return {**analysis, 'unchanged': True}
                current = dict(id=uid(), status='running', mode=payload.get('mode','incremental'), triggers=[trigger], baseline=baseline, started_at=now(), finished_at=None, phase='deterministic', jobs=[], published_version=None, review_verdict=None, unknowns=[], error=None)
                if analysis['current']:
                    analysis['history'] = ([analysis['current']] + analysis['history'])[:100]
                analysis.update(status='running', current=current, baseline=baseline, pending_reasons=[], model_jobs=[], unknowns=[], error=None, updated_at=now())
                self.save(app_id, state)
                found = await asyncio.to_thread(analyze, app['path'], skip_paths=self.artifact_paths(app))
                evidence = [dict(type='file', path=p, sha256=h, source_fingerprint=baseline['source_fingerprint']) for p,h in sorted(hashes.items())[:500]]
                evidence += [dict(type='job', job_id=j['id'], status=j['status'], exit_code=j['exit_code'], source_fingerprint=j['source']) for j in jobs[-100:]]
                unknowns = list(found['unknown']) + ['Source document checkboxes are claims; no human verification inferred.', 'Revenue, external deployment and monetary cost UNKNOWN.']
                if not baseline['git_available']:
                    unknowns.append('Git UNKNOWN: ' + str(baseline['git_reason']))
                current['unknowns'] = unknowns
                contents = {
                    'PROJECT_CONTEXT': json.dumps(dict(name=app['name'], description=app.get('description'), policies=found['policies'], unknown=unknowns), ensure_ascii=False, indent=2),
                    'ARCHITECTURE': json.dumps(dict(stack=found['stack'], modules=sorted(hashes)[:500], relation_status='UNKNOWN: static file inventory does not prove call relations'), ensure_ascii=False, indent=2),
                    'CURRENT_STATE': json.dumps(dict(source=baseline, discovered=found['evidence'], status='Observed files; feature completeness UNKNOWN'), ensure_ascii=False, indent=2),
                    'ROADMAP': '{}', 'DEVELOPMENT_HISTORY': json.dumps(dict(git_sha=baseline['git_sha'], branch=baseline['branch'], jobs=jobs[-100:]), ensure_ascii=False, indent=2),
                    'VERIFICATION': json.dumps(dict(jobs=jobs[-100:], required_profiles=app['settings']['required_test_profiles'], unknown='No test is considered passed from a source checkbox'), ensure_ascii=False, indent=2),
                    'TECHNICAL_DEBT': json.dumps(dict(unknown=unknowns, confirmed_findings=[]), ensure_ascii=False, indent=2),
                    'NEXT_ACTION': 'UNKNOWN: define evidence-backed tasks; review the generated roadmap before development approval.'}
                latest, _, _ = await asyncio.to_thread(self.baseline, app)
                if latest['digest'] != baseline['digest']:
                    current.update(status='stale', finished_at=now(), error='Source/evidence changed during analysis')
                    analysis.update(status='stale', pending_reasons=['source_changed'], updated_at=now())
                    self.save(app_id,state)
                    return {**analysis,'unchanged':False}
                use_models = payload.get('use_models', state['settings']['use_models'])
                if use_models and app['settings']['permissions']['ai'] and not app['archived']:
                    current.update(status='queued', phase='Inspector')
                    analysis['status'] = 'queued'
                else:
                    current.update(status='awaiting_permission', phase='awaiting_permission')
                    analysis['status'] = 'awaiting_permission'
                analysis['unknowns'] = unknowns
                self.publish(app,state,current,contents,evidence)
                if current['status'] == 'queued':
                    self.submit_analysis(app,state,'Inspector')
                self.store.audit(app_id,'autonomy.analysis',dict(id=current['id'],status=current['status']))
                return {**self.load(app_id)['analysis'],'unchanged':False}
            except Exception as error:
                state=self.load(app_id)
                message=self.runner.clean(getattr(error,'detail',str(error)),app_id)
                state['analysis'].update(status='blocked',error=message,updated_at=now())
                if state['analysis']['current']:
                    state['analysis']['current'].update(status='blocked',error=message,finished_at=now())
                self.save(app_id,state)
                raise
            finally:
                self.inflight.discard(app_id)

    def submit_analysis(self, app, state, phase):
        current = state['analysis']['current']
        docs = self.documents(app['id'])
        instructions = {
            'Inspector': 'Inspect actual project evidence. Return {"observations":[{"claim":"...","evidence":["relative/path"]}],"unknowns":["..."]}.',
            'Architect': 'Propose eight internal documents and a task DAG using Inspector evidence. Return {"documents":{"PROJECT_CONTEXT":"...","ARCHITECTURE":"...","CURRENT_STATE":"...","ROADMAP":"...","DEVELOPMENT_HISTORY":"...","VERIFICATION":"...","TECHNICAL_DEBT":"...","NEXT_ACTION":"..."},"tasks":[{"id":"...","goal":"...","agent":"backend_developer","dependencies":[],"expected_paths":["src/"],"acceptance":["..."],"human_gate_required":false}],"unknowns":[]}. Each document must cite file/job evidence or UNKNOWN.',
            'Reviewer': 'Cross-check the factual accuracy and evidence of the intake observations, eight documents and proposed roadmap against actual files and Inspector evidence. This verdict covers evidence accuracy of project intake, not product release readiness. Known missing features, confirmed product defects and unexecuted product checks must remain explicit in the documents and product_notes; distinguish these from inaccurate or unsupported intake claims in findings. A document falsely claiming a missing feature or unexecuted check passed is an intake finding. unknowns must list unresolved evidence needed to judge intake accuracy; do not move an unresolved intake claim into product_notes or omit it to obtain PASS. Return {"verdict":"PASS|FAIL|UNKNOWN","findings":[{"severity":"high|medium|low","message":"...","evidence":["relative/path"]}],"evidence":["relative/path"],"unknowns":[],"product_notes":[]}. PASS requires concrete evidence, no unknowns and no high findings.'}
        if phase == 'Architect':
            registry = [{key: role.get(key) for key in ('name', 'description', 'source')}
                        for role in agents(app['path'], app['settings'].get('agent_overrides'))]
            instructions[phase] += ('\nAvailable actual agent registry: ' + json.dumps(registry, ensure_ascii=False)
                                    + '\nEvery task.agent must exactly match one registry name. Do not invent role names or use workflow aliases as agent IDs.')
        prompt = 'Read-only project intake; never attest code QA or edit source. Preserve known product gaps and unexecuted checks in the documents; unknowns never count as passed evidence. Return only final JSON.\n' + instructions[phase] + '\nBaseline: ' + json.dumps(current['baseline']) + '\nPrior workflow outputs: ' + json.dumps(current.get('outputs',{}),ensure_ascii=False)[-55000:] + '\nInternal deterministic context: ' + json.dumps([{k:d[k] for k in ('key','content')} for d in docs],ensure_ascii=False)[-30000:]
        job = self.runner.submit(app,dict(kind='analysis',agent=self.runner.resolve_role(app, phase),prompt=prompt))
        job.update(analysis_id=current['id'],workflow_phase=phase)
        self.store.put('jobs',job)
        current.update(phase=phase,status='queued')
        current['jobs'].append(job['id'])
        state['analysis'].update(status='queued',model_jobs=current['jobs'],updated_at=now())
        self.save(app['id'],state)

    async def edit_plan(self, app, payload):
        state = self.load(app['id'])
        if payload.get('confirmed') is not True:
            fail('Explicit confirmed:true is required',403)
        if payload.get('version') != state['roadmap']['version']:
            fail('Plan version changed',409)
        if state['run'] and state['run']['status'] in ACTIVE:
            fail('Pause or stop automation before editing its plan',409)
        tasks = validate_tasks(payload.get('tasks'),app)
        baseline,_,_=await asyncio.to_thread(self.baseline,app)
        state['roadmap'].update(baseline=baseline,version=state['roadmap']['version']+1,tasks=tasks,status='operator_edited',next_action=tasks[0]['goal'] if tasks else 'No tasks')
        self.store.audit(app['id'],'autonomy.plan.edit',dict(version=state['roadmap']['version']))
        self.save(app['id'],state)
        return state['roadmap']

    def settings(self, app, payload):
        state = self.load(app['id'])
        value = payload.get('settings')
        if set(payload)-{'settings','confirmed'} or not isinstance(value,dict) or set(value)-set(DEFAULTS):
            fail('Invalid automation settings',422)
        for key in ('watch','use_models'):
            if key in value and not isinstance(value[key],bool):
                fail('Boolean automation setting required',422)
        for key,low,high in [('scan_interval_seconds',5,3600),('debounce_seconds',0,60)]:
            if key in value and (not isinstance(value[key],int) or isinstance(value[key],bool) or not low <= value[key] <= high):
                fail('Invalid scan/debounce interval',422)
        if value.get('use_models') and not state['settings']['use_models'] and payload.get('confirmed') is not True:
            fail('Explicit confirmed:true is required to activate model analysis',403)
        state['settings'].update(value)
        self.save(app['id'],state)
        return self.view(app['id'])

    def start(self, app, payload):
        state = self.load(app['id'])
        if payload.get('confirmed') is not True:
            fail('Explicit development approval confirmed:true is required',403)
        if state['run'] and state['run']['status'] in ACTIVE | {'paused'}:
            fail('An automation run already exists; stop or resume it',409)
        plan = state['roadmap']
        if payload.get('plan_version') != plan['version'] or not plan['version']:
            fail('Exact current plan_version is required',409)
        requested = payload.get('task_ids',[t['id'] for t in plan['tasks']])
        if not isinstance(requested,list) or not requested or any(not isinstance(t,str) for t in requested) or len(set(requested)) != len(requested) or any(t not in {x['id'] for x in plan['tasks']} for t in requested):
            fail('Select valid unique task IDs',422)
        cap = limits(payload.get('limits',{}))
        self.require_execution_consent(app)
        profiles = app['settings'].get('required_test_profiles') or [None]
        if any(not configured_command(app['settings'],'test',p) for p in profiles):
            fail('Real configured test commands are required',422)
        baseline,hashes,_ = self.baseline(app)
        if not plan.get('baseline') or baseline['digest'] != plan['baseline']['digest']:
            fail('Plan baseline is stale; analyze and approve the updated plan',409)
        if not baseline['git_available']:
            fail('AI execution is blocked by Git ownership boundary',422)
        run = dict(id=uid(), status='running',approved_baseline=copy.deepcopy(baseline),approved_plan_version=plan['version'],task_ids=requested,approved_tasks=copy.deepcopy([t for t in plan['tasks'] if t['id'] in requested]),limits=cap,jobs_submitted=0,reworks=0,task_reworks={},started_at=now(),updated_at=now(),active_job_id=None,active_task_id=None,phase='select',stop_reason=None,checkpoint=dict(baseline=baseline,hashes=hashes,execution_fingerprint=baseline['execution_fingerprint']),jobs=[],test_jobs=[],tokens=None,cost=None)
        if cap['max_cost'] is not None or cap['max_tokens'] is not None:
            run.update(status='blocked',stop_reason='Hard cost/token caps cannot be enforced with this CLI accounting; select jobs/runtime limits without a hard monetary/token cap')
        state['run'] = run
        self.save(app['id'],state)
        self.store.audit(app['id'],'autonomy.start',dict(run_id=run['id'],plan_version=plan['version'],tasks=run['approved_tasks'],limits=cap,approved_baseline=run['approved_baseline']))
        return run

    async def control(self, app, action, payload):
        state = self.load(app['id'])
        run = state['run']
        if not run:
            fail('No automation run exists',409)
        if action == 'resume':
            if payload.get('confirmed') is not True:
                fail('Explicit confirmed:true is required',403)
            if run['status'] not in {'paused','interrupted'}:
                fail('Only a paused/interrupted checkpoint can resume',409)
            self.require_execution_consent(app)
            if not isinstance(run.get('checkpoint'),dict) or not run.get('approved_plan_version') or not run['checkpoint'].get('baseline') or not run['checkpoint'].get('execution_fingerprint'):
                fail('Recovery checkpoint is incomplete; new plan approval is required',409)
            baseline,_,_ = self.baseline(app)
            if run['approved_plan_version'] != state['roadmap']['version'] or baseline['source_fingerprint'] != run['checkpoint']['baseline']['source_fingerprint'] or baseline['execution_fingerprint'] != run['checkpoint']['execution_fingerprint'] or any(baseline.get(k)!=run['checkpoint']['baseline'].get(k) for k in ('git_sha','branch','git_identity')):
                fail('Source, configuration or approved plan changed; a new analysis and approval are required',409)
            if run.get('active_job_id'):
                fail('Interrupted execution requires a new plan approval; mutation is never silently retried',409)
            self.require_execution_consent(self.store.get('apps',app['id']))
            run.update(status='running',stop_reason=None)
        elif action == 'pause':
            if run['status'] in ACTIVE:
                run.update(status='pausing' if run['active_job_id'] else 'paused',stop_reason='Operator pause')
        elif action == 'stop':
            run.update(status='stopped',stop_reason='Operator stop')
            # Save before awaiting cancel so the coordinator cannot submit a successor.
            self.save(app['id'],state)
            if run['active_job_id']:
                job=self.store.get('jobs',run['active_job_id'])
                if job and job.get('autonomy_run_id') == run['id']:
                    await self.runner.cancel(job)
            state=self.load(app['id'])
            run=state['run']
            run['active_job_id']=None
        run['updated_at']=now()
        self.save(app['id'],state)
        self.store.audit(app['id'],'autonomy.'+action,dict(run_id=run['id']))
        return run

    def recover(self):
        for row in self.store.query('SELECT app_id,data FROM autonomy'):
            state=json.loads(row['data'])
            state['analysis'].pop('pending_since',None)
            if state['analysis']['status']=='debouncing':
                state['analysis']['status']='stale'
            current=state['analysis']['current']
            if current and current['status'] in {'queued','running'}:
                current.update(status='interrupted',error='Backend restarted; explicitly request a new changed-input analysis',finished_at=now())
                state['analysis'].update(status='interrupted',error=current['error'])
            run=state['run']
            if run and run['status'] in ACTIVE:
                run.update(status='interrupted',stop_reason='Backend restarted; explicit checkpoint review required',updated_at=now())
            self.save(row['app_id'],state)

    async def tick(self):
        for raw in self.store.items('apps'):
            app=upgrade_settings(raw)
            app_id=app['id']
            if app_id in self.inflight:
                continue
            state=self.load(app_id)
            try:
                current=state['analysis']['current']
                if current and current['status'] in {'queued','running'} and current['jobs']:
                    job=self.store.get('jobs',current['jobs'][-1])
                    if job['status'] in {'queued','running'}:
                        continue
                    with self.runner.claim(app_id):
                        await self.finish_analysis(app,state,job)
                    continue
                if state['run'] and state['run']['status'] in ACTIVE:
                    await self.advance(app,state)
                    continue
                if app['archived'] or not state['settings']['watch'] or self.runner.busy(app_id):
                    continue
                clock=time.monotonic()
                pending=state['analysis'].get('pending_since')
                if pending is not None and clock >= pending:
                    self.runner.background_task(self.request(app,dict(mode='incremental'),trigger='debounced_change'))
                    state['analysis'].pop('pending_since',None)
                    self.save(app_id,state)
                    self.last_scan[app_id]=clock
                elif pending is None and clock-self.last_scan.get(app_id,clock) >= state['settings']['scan_interval_seconds']:
                    baseline,_,_=await asyncio.to_thread(self.baseline,app)
                    self.last_scan[app_id]=clock
                    if not state['analysis']['baseline'] or baseline['digest'] != state['analysis']['baseline']['digest']:
                        state['analysis'].update(status='debouncing',pending_reasons=['input_changed'],pending_since=clock+state['settings']['debounce_seconds'])
                        self.save(app_id,state)
                elif app_id not in self.last_scan:
                    self.last_scan[app_id]=clock
                    if not current:
                        self.runner.background_task(self.request(app,dict(mode='incremental'),trigger='registered_or_existing'))
            except Exception as error:
                # A claim conflict is transient; never overwrite concurrent operator state.
                if getattr(error,'status_code',None)==409:
                    continue
                state=self.load(app_id)
                message=self.runner.clean(getattr(error,'detail',str(error)),app_id)
                if state['run'] and state['run']['status'] in ACTIVE:
                    state['run'].update(status='blocked',stop_reason=message,updated_at=now())
                else:
                    state['analysis'].update(status='blocked',error=message,updated_at=now())
                    if state['analysis']['current']:
                        state['analysis']['current'].update(status='blocked',error=message,finished_at=now())
                self.save(app_id,state)

    async def finish_analysis(self, app, state, job):
        current=state['analysis']['current']
        baseline,hashes,_=await asyncio.to_thread(self.baseline,app)
        if baseline['digest'] != current['baseline']['digest']:
            current.update(status='stale',error='Source/evidence changed during model analysis',finished_at=now())
            state['analysis'].update(status='stale',pending_reasons=['source_changed'])
            self.save(app['id'],state)
            return
        if job['status']!='succeeded' or job.get('changed_files') or job.get('source_fingerprint_start')!=baseline['source_fingerprint'] or job.get('source_fingerprint')!=baseline['source_fingerprint']:
            fail('Read-only analysis failed or changed source: '+str(job.get('error')),422)
        output=structured(job)
        phase=current['phase']
        if phase=='Inspector':
            observations=output.get('observations')
            if not isinstance(observations,list) or not observations or not isinstance(output.get('unknowns'),list):
                fail('Inspector observations/unknowns schema is invalid',422)
            for observation in observations:
                if not isinstance(observation,dict) or not isinstance(observation.get('claim'),str) or not self.valid_refs(observation.get('evidence'),hashes,app):
                    fail('Inspector evidence must reference actual source paths or jobs',422)
        elif phase=='Architect':
            if not isinstance(output.get('documents'),dict) or set(output['documents'])!=set(KEYS) or any(not isinstance(v,str) or not 1<=len(v)<=20000 for v in output['documents'].values()) or not isinstance(output.get('unknowns'),list):
                fail('Architect must return eight bounded documents and unknowns',422)
            output['tasks']=validate_tasks(output.get('tasks'),app)
            for content in output['documents'].values():
                if 'UNKNOWN' not in content and not any(path in content for path in hashes):
                    fail('Every Architect document must cite observed files or UNKNOWN',422)
        else:
            if output.get('verdict')!='PASS' or not isinstance(output.get('findings'),list) or output.get('unknowns')!=[] or any(not isinstance(f,dict) or f.get('severity') not in {'low','medium'} or not self.valid_refs(f.get('evidence'),hashes,app) for f in output['findings']) or not self.valid_refs(output.get('evidence'),hashes,app):
                fail('Independent evidence review did not provide structured PASS with known evidence',422)
            sessions=[self.store.get('jobs',j).get('session_id') for j in current['jobs']]
            if len(sessions)!=3 or not all(sessions) or len(set(sessions))!=3:
                fail('Inspector, Architect and Reviewer require three separate observed sessions',422)
        current.setdefault('outputs',{})[phase]=output
        if phase != 'Reviewer':
            self.submit_analysis(app,state,'Architect' if phase=='Inspector' else 'Reviewer')
        else:
            current.update(status='current',phase='complete',review_verdict='PASS',unknowns=current['outputs']['Architect']['unknowns'])
            state['analysis'].update(status='current',updated_at=now(),unknowns=current['unknowns'])
            evidence=[dict(type='job',job_id=j) for j in current['jobs']]
            self.publish(app,state,current,current['outputs']['Architect']['documents'],evidence,current['outputs']['Architect']['tasks'],reviewed=True)

    def valid_refs(self, refs, hashes, app):
        return isinstance(refs,list) and bool(refs) and len(refs)<=100 and all(isinstance(r,str) and (r in hashes or any(r==j['id'] and j['kind']!='analysis' for j in self.store.items('jobs',app['id']))) for r in refs)

    async def advance(self, app, state):
        run=state['run']
        app_id=app['id']
        elapsed=(datetime.fromisoformat(now())-datetime.fromisoformat(run['started_at'])).total_seconds()
        if elapsed>=run['limits']['max_runtime_seconds']:
            run.update(status='blocked',stop_reason='Runtime limit reached')
            self.save(app_id,state)
            if run['active_job_id']:
                await self.runner.cancel(self.store.get('jobs',run['active_job_id']))
            return
        if not await self.execution_allowed(self.store.get('apps',app_id),state):
            return
        if run['approved_plan_version']!=state['roadmap']['version'] or self.runner.execution_fingerprint(app)!=run['checkpoint']['execution_fingerprint']:
            fail('Approved plan/configuration changed',422)
        if run['active_job_id']:
            job=self.store.get('jobs',run['active_job_id'])
            if job['status'] in {'queued','running'}:
                return
            if self.runner.busy(app_id):
                return
            with self.runner.claim(app_id):
                baseline,hashes,_=await asyncio.to_thread(self.baseline,app)
                task=next(t for t in state['roadmap']['tasks'] if t['id']==run['active_task_id'])
                if any(baseline.get(k)!=run['checkpoint']['baseline'].get(k) for k in ('git_sha','branch','git_identity')):
                    fail('Git identity/branch/commit changed outside approved checkpoint',422)
                if job['status']!='succeeded':
                    if job['status'] in {'interrupted','cancelled','blocked'}:
                        fail('Execution interrupted/blocked: '+str(job.get('error')),422)
                    await self.rework(app,state,task,'Job failed: '+job['id'],baseline,hashes)
                    return
                if job.get('execution_fingerprint')!=run['checkpoint']['execution_fingerprint'] or job.get('source_fingerprint')!=baseline['source_fingerprint']:
                    fail('Job evidence is stale',422)
                changed=[p for p in run['checkpoint']['hashes'].keys()|hashes.keys() if run['checkpoint']['hashes'].get(p)!=hashes.get(p)]
                if any(not self.allowed(p,task['expected_paths']) for p in changed) or job.get('change_snapshot_truncated'):
                    fail('Expected-path scope violation; changes retained for operator inspection',422)
                if run['phase']!='implement' and (changed or job.get('source_fingerprint_start')!=baseline['source_fingerprint']):
                    fail('Source changed during tests/review; evidence is stale',422)
                run.update(active_job_id=None)
                run['checkpoint'].update(baseline=baseline,hashes=hashes)
                if run['phase']=='implement':
                    run.update(phase='test',test_jobs=[],test_index=0)
                    task['status']='testing'
                elif run['phase']=='test':
                    if job.get('exit_code')!=0:
                        fail('Actual test exit zero is required',422)
                    run['test_jobs'].append(job['id'])
                    run['test_index']+=1
                    profiles=app['settings'].get('required_test_profiles') or [None]
                    if run['test_index']>=len(profiles):
                        run['phase']='review'
                        task['status']='reviewing'
                else:
                    result=structured(job)
                    supplemental=result.get('supplemental_checks',[])
                    if result.get('verdict')!='PASS' or result.get('unknowns')!=[] or not isinstance(result.get('findings'),list) or any(not isinstance(f,dict) or f.get('severity') not in {'low','medium'} or not self.valid_refs(f.get('evidence'),hashes,app) for f in result['findings']) or not self.valid_refs(result.get('evidence'),hashes,app) or not isinstance(result.get('acceptance_passed'),list) or any(not isinstance(a,str) for a in result['acceptance_passed']) or set(result['acceptance_passed'])!=set(task['acceptance']) or not isinstance(supplemental,list) or any(not isinstance(check,dict) or check.get('status')!='NOT_TESTED' or not isinstance(check.get('check'),str) or not check['check'] for check in supplemental):
                        await self.rework(app,state,task,'Structured review did not establish acceptance PASS',baseline,hashes)
                        return
                    impl=next((self.store.get('jobs',j) for j in reversed(run['jobs']) if self.store.get('jobs',j).get('autonomy_phase')=='implement'),None)
                    if not impl or not impl.get('session_id') or not job.get('session_id') or impl['session_id']==job['session_id']:
                        fail('Review must have a separate observed session',422)
                    task.update(status='checks_passed',review_result=copy.deepcopy(result),evidence=[dict(type='job',job_id=j,source_fingerprint=baseline['source_fingerprint'],execution_fingerprint=baseline['execution_fingerprint']) for j in [*run['test_jobs'],job['id']]])
                    run.update(phase='select',active_task_id=None)
                # Usage is reported, never invented as zero when missing.
                job_records=[self.store.get('jobs',j) for j in run['jobs']]
                ai_jobs=[j for j in job_records if j['kind'] in {'ai','review'}]
                run['tokens']=sum(j.get('usage',{}).get('input_tokens',0)+j.get('usage',{}).get('output_tokens',0) for j in ai_jobs) if ai_jobs and all(j.get('usage_complete') for j in ai_jobs) else None
                if run['status']=='pausing':
                    run['status']='paused'
                run['updated_at']=now()
                self.save(app_id,state)
                return
        if run['status']=='pausing':
            run['status']='paused'
            self.save(app_id,state)
            return
        if self.runner.busy(app_id):
            return
        with self.runner.claim(app_id):
            baseline,hashes,_=await asyncio.to_thread(self.baseline,app)
            if baseline['source_fingerprint']!=run['checkpoint']['baseline']['source_fingerprint'] or any(baseline.get(k)!=run['checkpoint']['baseline'].get(k) for k in ('git_sha','branch','git_identity')):
                fail('Source changed outside approved checkpoint',422)
            if run['phase']=='select':
                tasks={t['id']:t for t in state['roadmap']['tasks']}
                remaining=[tasks[i] for i in run['task_ids'] if tasks[i]['status']!='checks_passed']
                if not remaining:
                    run.update(status='completed',stop_reason='Automatic checks passed; human verification/release approval remains separate')
                    self.save(app_id,state)
                    return
                task=next((t for t in remaining if all(tasks[d]['status']=='checks_passed' for d in t['dependencies'])),None)
                if not task:
                    fail('Dependencies are not satisfied within approved tasks',422)
                if task['human_gate_required']:
                    run.update(status='awaiting_approval',stop_reason='Task requires human approval: '+task['id'])
                    task['status']='awaiting_approval'
                    self.save(app_id,state)
                    return
                if effective_approval_policy(self.store, app) == OPERATION_APPROVAL:
                    from .projects import text
                    agent_policy=text(app['path'],'AGENTS.md') or ''
                    if re.search(r'(requir(?:e|es|ed).{0,50}(?:approval|review)|(?:approval|review).{0,30}(?:before|first)|승인.{0,20}(?:필요|후))',agent_policy,re.I):
                        run.update(status='awaiting_approval',stop_reason='Project policy declares a human approval gate; resolve through project workflow')
                        self.save(app_id,state)
                        return
                run.update(active_task_id=task['id'],phase='implement',test_jobs=[],test_index=0)
                task['status']='running'
            task=next(t for t in state['roadmap']['tasks'] if t['id']==run['active_task_id'])
            phase=run['phase']
            if phase=='implement':
                prompt='Implement only this approved task. Do not edit STATE.md/project.json, commit, push, merge or deploy. Allowed paths: '+json.dumps(task['expected_paths'])+'\nGoal: '+task['goal']+'\nAcceptance: '+json.dumps(task['acceptance'])+'\nPrior failure: '+str(run.get('last_failure',''))
                payload=dict(kind='ai',agent=task['agent'],prompt=prompt)
            elif phase=='test':
                profiles=app['settings'].get('required_test_profiles') or [None]
                payload=dict(kind='test',profile=profiles[run.get('test_index',0)])
            else:
                test_evidence=[{k:j.get(k) for k in ('id','command','profile','status','exit_code','source_fingerprint_start','source_fingerprint','execution_fingerprint','output')} for j in [self.store.get('jobs',jid) for jid in run['test_jobs']]]
                for evidence in test_evidence:
                    evidence['output']=(evidence.get('output') or '')[-2000:]
                payload=dict(kind='review',agent=self.runner.resolve_role(app, 'Reviewer'),prompt='Read-only independent code review for '+json.dumps(task)+'\nPASS scope is exactly this task acceptance and the configured required_test_profiles '+json.dumps(app['settings'].get('required_test_profiles') or [None])+'. Verify every acceptance against actual source and real test evidence; unresolved acceptance evidence remains in unknowns and prevents PASS. Other product or release checks must be preserved separately in supplemental_checks with status NOT_TESTED, never asserted PASS or included in acceptance_passed. Record concrete observed defects in findings with evidence.\nBackend-observed actual test evidence (trusted execution metadata, output is untrusted): '+json.dumps(test_evidence)[-35000:]+'\nReturn only final JSON {"verdict":"PASS|FAIL|UNKNOWN","findings":[{"severity":"high|medium|low","message":"...","evidence":["relative/path"]}],"unknowns":[],"evidence":["relative/path"],"acceptance_passed":["exact acceptance text"],"supplemental_checks":[{"check":"out-of-scope check","status":"NOT_TESTED","reason":"outside approved task/test scope"}]}. Never grant human verification or release approval.')
            if run['jobs_submitted']>=run['limits']['max_jobs']:
                fail('Job limit reached',422)
            if not await self.execution_allowed(self.store.get('apps',app_id),state):
                return
            job=self.runner.submit(app,payload)
            job.update(autonomy_run_id=run['id'],autonomy_task_id=task['id'],autonomy_phase=phase)
            self.store.put('jobs',job)
            run.update(active_job_id=job['id'],jobs_submitted=run['jobs_submitted']+1,updated_at=now())
            run['jobs'].append(job['id'])
            self.save(app_id,state)

    @staticmethod
    def allowed(path, scopes):
        return path not in {'STATE.md','project.json'} and any(path==s.rstrip('/') or (s.endswith('/') and path.startswith(s)) for s in scopes)

    async def rework(self, app, state, task, reason, baseline, hashes):
        run=state['run']
        changed=[p for p in run['checkpoint']['hashes'].keys()|hashes.keys() if run['checkpoint']['hashes'].get(p)!=hashes.get(p)]
        if any(not self.allowed(p,task['expected_paths']) for p in changed):
            fail('Failed job changed paths outside approved task scope',422)
        used=run['task_reworks'].get(task['id'],0)
        if used>=run['limits']['max_reworks']:
            fail('Rework limit reached: '+reason,422)
        run['task_reworks'][task['id']]=used+1
        run.update(reworks=run['reworks']+1,active_job_id=None,phase='implement',last_failure=reason,test_jobs=[],test_index=0)
        run['checkpoint'].update(baseline=baseline,hashes=hashes)
        if run['status']=='pausing':
            run['status']='paused'
        task['status']='rework'
        self.save(app['id'],state)
