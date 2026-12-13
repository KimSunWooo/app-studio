"""Persisted, opt-in comparison coordinator over the existing execution engines.

Creating/exporting plans never executes anything. A trusted host must bind isolated
fixtures and enable execution; HTTP input cannot supply grants or quality results.
Native engines retain their own review/next/result gates. Repeated run requests
advance checkpoints, rather than resubmitting an already running execution.
"""
import copy
import json
from pathlib import Path
import threading

from .projects import git_info, source_fingerprint
from .security import digest, fail, parts, read_bytes
from .store import now, uid
from .usage_ledger import UsageLedger, csv_document, moment, redact_records

ARMS = {'A': 'single_codex', 'B': 'project_native', 'C': 'studio_managed', 'D': 'hierarchical'}
FINAL = {'succeeded', 'failed', 'blocked', 'cancelled', 'interrupted'}


def text(value, name, limit=16000):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        fail('A bounded nonempty ' + name + ' is required', 422)
    return value.strip()


def quality_eligible(result):
    return (result.get('completion') == 'PASS' and result.get('tests') == 'PASS'
            and result.get('review') == 'PASS' and result.get('independent_review') is True
            and result.get('evidence_valid') is True and type(result.get('unresolved_defects')) is int and result['unresolved_defects'] == 0)


def compare(arms, controls):
    """Only equally completed, verified tasks with observed controls are comparable."""
    results = [run.get('result') or {} for arm in arms for run in arm['runs']]
    unknown = dict(eligible=False, reason='All repetitions require actual completion, mandatory tests, independent review and matching observed controls',
                   token_savings_vs_A=None, tokens_per_successful_task=None, orchestration_overhead_tokens=None,
                   context_reuse_effect=None, duplicate_model_calls=None)
    if {a['id'] for a in arms}!=set(ARMS) or not results or not all(quality_eligible(r) for r in results):
        return unknown
    expected = {k: controls.get(k) for k in ('model', 'reasoning', 'environment', 'context_fingerprint', 'cache_policy')}
    if any(v is None for v in expected.values()) or any(r.get('observed_controls') != expected for r in results):
        return {**unknown, 'reason': 'Observed model/effort/environment/context/cache conditions are unknown or differ'}
    if any(not r.get('usage_complete') or r.get('total_tokens') is None for r in results):
        return {**unknown, 'reason': 'Complete, deduplicated token observations are required'}
    totals = {a['id']: sum(r['result']['total_tokens'] for r in a['runs']) for a in arms}
    baseline = totals['A']
    return {**unknown, 'eligible': True, 'reason': 'Equal observed quality and controls', 'total_tokens': totals,
            'tokens_per_successful_task': {a['id']: totals[a['id']]/len(a['runs']) for a in arms},
            'token_savings_vs_A': {k: (baseline-v)/baseline if baseline > 0 else None for k,v in totals.items()},
            'orchestration_overhead_tokens': None}  # Requires disjoint, observed orchestration phases.


class Comparisons:
    def __init__(self, store, runner, hierarchy, trusted=None, evaluator=None):
        self.store, self.runner, self.hierarchy = store, runner, hierarchy
        self.trusted = trusted if trusted is not None else hierarchy.trusted_execution.get('benchmarks', {})
        self.evaluator = evaluator
        self.lock = threading.Lock()
        self.store.execute('CREATE TABLE IF NOT EXISTS comparison_experiments(id TEXT PRIMARY KEY, data TEXT NOT NULL)')

    def _save(self, record):
        record['updated_at'] = now()
        self.store.execute('INSERT INTO comparison_experiments VALUES(?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data',
                           (record['id'], json.dumps(record)))
        return self.get(record['id'])

    def list(self):
        return [self.get(r['id']) for r in self.store.query('SELECT id FROM comparison_experiments ORDER BY rowid DESC')]

    def _load(self, experiment_id):
        rows = self.store.query('SELECT data FROM comparison_experiments WHERE id=?', (experiment_id,))
        if not rows:
            fail('Comparison not found', 404)
        return json.loads(rows[0]['data'])

    def get(self, experiment_id):
        record = self._load(experiment_id)
        record['comparison'] = compare(record['arms'], record['controls'])
        return self.runner.clean(redact_records(self.store,record))

    def create(self, payload):
        if not isinstance(payload, dict) or set(payload) - {'name','snapshot','requirement','acceptance','required_tests','controls','fixture_root'}:
            fail('Unsupported comparison input; results and grants cannot be supplied by clients', 422)
        snapshot = payload.get('snapshot')
        if not isinstance(snapshot, dict) or set(snapshot) != {'app_id','base_sha','source_fingerprint'}:
            fail('A project, Git SHA and source fingerprint snapshot are required', 422)
        for key in snapshot:
            text(snapshot[key], 'snapshot '+key,256)
        app = self.store.get('apps', snapshot['app_id'])
        if not app:
            fail('Snapshot project not found', 404)
        self._baseline(app, snapshot)
        acceptance = payload.get('acceptance')
        commands = payload.get('required_tests')
        if not isinstance(acceptance, list) or not 1 <= len(acceptance) <= 64:
            fail('Bounded acceptance criteria are required', 422)
        acceptance = [text(v, 'acceptance criterion', 2000) for v in acceptance]
        if not isinstance(commands, list) or not 1 <= len(commands) <= 16:
            fail('Mandatory test argv arrays are required', 422)
        for argv in commands:
            if not isinstance(argv, list) or not 1 <= len(argv) <= 64:
                fail('Each test must be a bounded argv array', 422)
            for arg in argv:
                if not isinstance(arg, str) or not arg or len(arg) > 4096 or '\x00' in arg:
                    fail('Invalid test argument', 422)
        controls = payload.get('controls')
        required = {'model','reasoning','environment','context_fingerprint','cache_policy','repetitions','max_runtime_seconds','max_jobs','native_workflow','difficulty'}
        if not isinstance(controls, dict) or set(controls) != required:
            fail('Explicit comparison controls and limits are required', 422)
        for key, ceiling in (('repetitions',10), ('max_runtime_seconds',3600), ('max_jobs',12)):
            if type(controls[key]) is not int or not 1 <= controls[key] <= ceiling:
                fail('Invalid comparison limit: ' + key, 422)
        for key in ('environment','cache_policy','native_workflow','difficulty'):
            text(controls[key], key, 1000)
        for key in ('model','reasoning','context_fingerprint'):
            if controls[key] is not None:
                text(controls[key], key, 256)
        if controls['difficulty'] not in {'AUTO','LOW','MEDIUM','HIGH','CRITICAL'}:
            fail('Unsupported native difficulty',422)
        experiment_id = uid()
        private = (self.store.directory / 'comparisons' / experiment_id).absolute()
        if payload.get('fixture_root') is not None and (not isinstance(payload['fixture_root'],str) or len(payload['fixture_root'])>4096 or '\x00' in payload['fixture_root']):
            fail('Invalid private fixture path',422)
        candidate = Path(payload.get('fixture_root') or private).absolute()
        # The web form can reserve a private child directory, never an external repo.
        if not candidate.is_relative_to(private) or any(p.is_symlink() for p in [candidate,*candidate.parents]):
            fail('Fixtures must remain under this experiment private data directory',403)
        record = dict(id=experiment_id, name=text(payload.get('name'), 'name',120), snapshot=copy.deepcopy(snapshot),
                      requirement=text(payload.get('requirement'), 'requirement'), acceptance=acceptance,
                      required_tests=commands, controls=copy.deepcopy(controls), fixture_root=str(candidate),
                      status='PLANNED', verification_status='IMPLEMENTED_PENDING_VERIFICATION', created_at=now(), updated_at=now(),
                      started_at=None, jobs_submitted=0, arms=[], results={},
                      execution_order=[list(ARMS)[i % 4:]+list(ARMS)[:i % 4] for i in range(controls['repetitions'])],
                      unknowns=['No execution/quality/usage result exists until isolated verification is authorized.'],
                      confounders=['Native model policy is retained; observed model/effort must be checked before comparison.'])
        record['condition_digest'] = digest(json.dumps({k:record[k] for k in ('snapshot','requirement','acceptance','required_tests','controls')}, sort_keys=True))
        for arm_id, label in ARMS.items():
            record['arms'].append(dict(id=arm_id,label=label,status='NOT_TESTED',runs=[dict(repetition=i+1,status='NOT_TESTED',
                   job_ids=[],task_id=None,parent_task_id=None,checkpoint='prepared',result=None) for i in range(controls['repetitions'])]))
        self.store.audit(app['id'], 'comparison.plan', {'id':experiment_id,'condition_digest':record['condition_digest']})
        return self._save(record)

    def _baseline(self, app, snapshot):
        git = git_info(app['path'])
        head = git['log'][0]['hash'] if git.get('log') else None
        fingerprint=source_fingerprint(app)
        if not head or not fingerprint or head != snapshot.get('base_sha') or fingerprint != snapshot.get('source_fingerprint'):
            fail('Comparison source snapshot is STALE',409)

    def _fixture(self, record, arm, run):
        bindings = self.trusted.get('fixtures',{}).get(record['id'],{})
        binding = bindings.get(f'{arm["id"]}:{run["repetition"]}')
        if not isinstance(binding,dict) or binding.get('condition_digest') != record['condition_digest']:
            fail('Trusted, snapshot-bound isolated fixture registration is required',409)
        app = self.store.get('apps',binding.get('app_id'))
        if not app or app['id'] == record['snapshot']['app_id']:
            fail('The source project cannot be used as a benchmark fixture',403)
        root = Path(app['path']).absolute()
        if root != Path(record['fixture_root']) / arm['id'] / str(run['repetition']) or any(p.is_symlink() for p in [root,*root.parents]):
            fail('Benchmark fixture path is not an independent private directory',403)
        # Separate repositories, not linked worktrees sharing a writable Git directory.
        if not (root/'.git').is_dir() or (root/'.git').is_symlink():
            fail('An independent fixture Git repository is required',403)
        scope=binding.get('expected_paths')
        if not isinstance(scope,list) or not scope or len(scope)>64:
            fail('A trusted exact expected-file scope is required',422)
        for path in scope:
            parts(path)
        if run['checkpoint']=='prepared':
            self._baseline(app,record['snapshot'])
            git=git_info(app['path'])
            if git.get('changed_files') or git.get('conflicts'):
                fail('Comparison fixtures must start from a clean, committed snapshot',409)
        expected_mode = 'PROJECT_NATIVE' if arm['id'] in {'B','D'} else 'STUDIO_MANAGED'
        if self.hierarchy.config(app)['mode'] != expected_mode:
            fail('Fixture mode must be approved independently before running',409)
        settings=app['settings']
        configured=settings.get('test_profiles') or {}
        selected=[settings.get('test_command') if p=='default' else configured.get(p) for p in settings.get('required_test_profiles',[])]
        if not selected:
            selected=[settings.get('test_command')]
        if selected != record['required_tests']:
            fail('Fixture configured mandatory commands differ from comparison criteria',409)
        if settings.get('timeout_seconds',3601)>record['controls']['max_runtime_seconds']:
            fail('Fixture job timeout exceeds comparison runtime cap',409)
        return app,binding

    async def run(self, experiment_id, payload):
        if payload != {'confirmed':True}:
            fail('Comparison run requires confirmation only; clients cannot inject results or grants',422)
        if self.trusted.get('enabled') is not True:
            fail('Benchmark execution is disabled; this delivery stops before validation',403)
        if not self.lock.acquire(blocking=False):
            fail('A comparison checkpoint is already being advanced',409)
        try:
            record=self._load(experiment_id)
            if not record['started_at']:
                record['started_at']=now()
            if (moment(now())-moment(record['started_at'])).total_seconds()>record['controls']['max_runtime_seconds']:
                for arm in record['arms']:
                    for run in arm['runs']:
                        for job_id in run['job_ids']:
                            job=self.store.get('jobs',job_id)
                            if job and job['status'] in {'queued','running'}:
                                await self.runner.cancel(job)
                record.update(status='STOPPED',stop_reason='Experiment runtime limit reached; no new work submitted')
                return self._save(record)
            for repetition in range(record['controls']['repetitions']):
                for arm_id in record['execution_order'][repetition]:
                    arm=next(value for value in record['arms'] if value['id']==arm_id)
                    run=arm['runs'][repetition]
                    if run['status'] in {'COMPLETED','FAILED','CANCELLED'}:
                        continue
                    app,binding=self._fixture(record,arm,run)
                    if run['checkpoint']=='prepared':
                        if record['jobs_submitted']>=record['controls']['max_jobs']:
                            fail('Benchmark job budget exhausted',409)
                        prompt=record['requirement']+'\nAcceptance:\n'+'\n'.join(record['acceptance'])
                        if arm['id'] in {'B','D'}:
                            parent=None
                            if arm['id']=='D':
                                master=self.hierarchy.reserve_master(app,prompt,binding['expected_paths'],record['snapshot'])
                                parent=master['id']
                            task=self.hierarchy.submit(app,dict(goal=prompt,expected_paths=binding['expected_paths'],
                                workflow=record['controls']['native_workflow'],difficulty=record['controls']['difficulty'],parent_task_id=parent,confirmed=True))
                            run.update(task_id=task['id'],parent_task_id=parent,checkpoint='native',status=task['status'])
                            if task.get('job_id'):
                                run['job_ids'].append(task['job_id']); record['jobs_submitted']+=1
                        else:
                            job=self.runner.submit(app,dict(kind='ai' if arm['id']=='A' else 'orchestrate',
                                agent=self.hierarchy.role(app,'Developer') if arm['id']=='A' else None,prompt=prompt))
                            run.update(job_ids=[job['id']],checkpoint='implement' if arm['id']=='A' else 'orchestrate',status='RUNNING')
                            record['jobs_submitted']+=1
                        arm['status']=run['status']; record['status']='RUNNING'
                        return self._save(record)
                    if run['checkpoint']=='native':
                        owned=[j for j in self.store.items('jobs',app['id']) if j.get('hierarchy_task_id')==run['task_id']]
                        for job in owned:
                            if job['id'] not in run['job_ids']:
                                if record['jobs_submitted']>=record['controls']['max_jobs']:
                                    fail('Native resume exceeded benchmark job budget',409)
                                run['job_ids'].append(job['id']); record['jobs_submitted']+=1
                        task=self.hierarchy.action(app,run['task_id'],'sync')
                        if hasattr(task,'__await__'):
                            task=await task
                        run['status']=task['status']
                        # REVIEW needs the native PM/result/next contract. Never duplicate it.
                        if task['status']!='COMPLETED':
                            record['status']='NEEDS_REVIEW'; arm['status']=run['status']
                            return self._save(record)
                    else:
                        job=self.store.get('jobs',run['job_ids'][-1])
                        if not job or job['status'] not in FINAL:
                            return self._save(record)
                        if job['status']!='succeeded':
                            run.update(status='FAILED',stop_reason=job.get('error')); arm['status']='FAILED'
                            return self._save(record)
                        if arm['id']=='A' and run['checkpoint']!='review':
                            profiles=app['settings'].get('required_test_profiles',[]) or [None]
                            index=run.get('test_index',0)
                            if record['jobs_submitted']>=record['controls']['max_jobs']:
                                fail('Benchmark job budget exhausted',409)
                            if run['checkpoint']=='implement' or index<len(profiles):
                                job=self.runner.submit(app,dict(kind='test',profile=profiles[index]))
                                run.update(checkpoint='test',test_index=index+1)
                            else:
                                job=self.runner.submit(app,dict(kind='review',prompt=record['requirement']+'\nIndependently check acceptance:\n'+'\n'.join(record['acceptance'])))
                                run['checkpoint']='review'
                            run['job_ids'].append(job['id']); record['jobs_submitted']+=1
                            return self._save(record)
                    run['result']=self._result(record,app,run)
                    run['status']='COMPLETED' if quality_eligible(run['result']) else 'NEEDS_REVIEW'
                    arm['status']=run['status']
                    if run['status']!='COMPLETED':
                        record['status']='NEEDS_REVIEW'
                        return self._save(record)
            record['status']='FINISHED_WITH_FAILURES' if any(r['status'] in {'FAILED','CANCELLED'} for a in record['arms'] for r in a['runs']) else 'COMPLETED'
            return self._save(record)
        finally:
            self.lock.release()

    def _result(self, record, app, run):
        ledger=UsageLedger(self.store).collect(app_id=app['id'],group_by='phase')
        # Fixtures are dedicated; refuse unrelated jobs rather than count other work.
        foreign=[j for j in self.store.items('jobs',app['id']) if j['id'] not in run['job_ids']]
        proof=self.evaluator(record,app,run) if callable(self.evaluator) and not foreign else {}
        proof=proof if isinstance(proof,dict) else {}
        git=git_info(app['path']); head=git['log'][0]['hash'] if git.get('log') else None
        valid=bool(proof.get('evidence')) and proof.get('base_sha')==head and proof.get('source_fingerprint')==source_fingerprint(app)
        if valid:
            try:
                valid=all(digest(read_bytes(app['path'],e['path']))==e['sha256'] for e in proof['evidence'])
            except Exception:
                valid=False
        if proof.get('condition_digest')!=record['condition_digest'] or proof.get('required_tests')!=record['required_tests']:
            valid=False
        summary=ledger['summary']
        observed_controls=proof.get('observed_controls')
        # A requested control or host assertion cannot replace actual model metadata.
        if isinstance(observed_controls,dict):
            observed_controls=copy.deepcopy(observed_controls)
            for key,field in (('model','observed_model'),('reasoning','observed_reasoning')):
                values=[r.get(field) for r in ledger['rows'] if r.get('accounting')!='envelope']
                if not values or any(v is None for v in values) or len(set(values))!=1 or observed_controls.get(key)!=values[0]:
                    observed_controls[key]=None
        return {**summary,'completion':proof.get('completion','UNKNOWN'),'tests':proof.get('tests','NOT_TESTED'),
                'review':proof.get('review','NOT_TESTED'),'independent_review':proof.get('independent_review') is True,
                'evidence_valid':valid,'unresolved_defects':proof.get('unresolved_defects'),
                'observed_controls':observed_controls,'defects_found':proof.get('defects_found'),
                'mandatory_tests_passed':proof.get('mandatory_tests_passed'),'mandatory_tests_total':len(record['required_tests']),
                'first_review_pass':proof.get('first_review_pass') if isinstance(proof.get('first_review_pass'),bool) else None,
                'phase_tokens':{g['key']:g['total_tokens'] for g in ledger['groups']},
                'phase_token_share':{g['key']:g['total_tokens']/summary['total_tokens'] if g['total_tokens'] is not None and summary.get('total_tokens') else None for g in ledger['groups']},
                'rework_token_share':summary['rework_tokens']/summary['total_tokens'] if summary.get('rework_tokens') is not None and summary.get('total_tokens') else None,
                'model_observations':[{k:r.get(k) for k in ('requested_model','observed_model','requested_reasoning','observed_reasoning','cached_input_tokens','source_identity')} for r in ledger['rows']],
                'evidence':proof.get('evidence',[]),'quality_source':'trusted_host_evaluator' if proof else 'UNKNOWN',
                'verification_status':'NOT_TESTED' if not proof else 'EVIDENCE_RECORDED'}

    def export(self, experiment_id, format='json'):
        record=self.get(experiment_id)
        if format=='json':
            return json.dumps(record,ensure_ascii=False,indent=2)
        if format!='csv':
            fail('Export format must be json or csv',422)
        return csv_document([dict(experiment_id=record['id'],arm=a['id'],condition_digest=record['condition_digest'],
                   **r,comparison=record['comparison']) for a in record['arms'] for r in a['runs']])
