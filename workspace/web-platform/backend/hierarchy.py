"""Durable execution ownership and fail-closed native handoff."""
import json
from pathlib import PurePosixPath

from .adapters import AdapterRegistry, DEFAULT_MAPPING, MODES, NATIVE_MAPPING, bounded_read, sha
from .projects import agents, file_snapshot, git_info, source_fingerprint
from .security import digest, fail, parts
from .store import now, uid

ACTIVE = {'QUEUED', 'RUNNING', 'REVIEW', 'NEEDS_REVIEW', 'CONFLICT', 'STALE', 'INTERRUPTED'}


def native_snapshot(root, adapter, task, metadata_path):
    hashes, _, truncated = file_snapshot(root, skip_paths={metadata_path})
    locks = adapter.lock_paths(task, initialization=True) if hasattr(adapter, 'lock_paths') else set()
    for path in locks:
        if hashes.get(path) == digest(b''):
            hashes.pop(path)
    return hashes, truncated


class Hierarchy:
    def __init__(self, store, runner, registry=None, trusted_execution=None, observer=None):
        self.store, self.runner = store, runner
        self.registry = registry or AdapterRegistry()
        # Only a trusted host constructor can supply a grant/observer. API never can.
        self.trusted_execution = trusted_execution or {}
        self.observer = observer

    def config(self, app):
        rows = self.store.query('SELECT data FROM hierarchy_state WHERE app_id=?', (app['id'],))
        return json.loads(rows[0]['data']) if rows else dict(version=0, mode='STUDIO_MANAGED', adapter_id=None,
                   role_mapping={}, confirmed_at=None, contract_digest=None)

    def tasks(self, app_id):
        return self.store.items('hierarchy_tasks', app_id)

    def task(self, app, task_id):
        task = self.store.get('hierarchy_tasks', task_id)
        if not task or task['app_id'] != app['id']:
            fail('Orchestration task not found', 404)
        return task

    def save(self, task):
        task['updated_at'] = now()
        return self.store.put('hierarchy_tasks', self.runner.clean(task, task['app_id']))

    def current_binding(self, app, task):
        config = self.config(app)
        return (config['mode'] == task.get('mode') == 'PROJECT_NATIVE'
                and task.get('config_version') == config['version']
                and task.get('contract_digest') == config['contract_digest']
                and task.get('adapter_id', config['adapter_id']) == config['adapter_id'])

    def parent_binding(self, app, task):
        if not task.get('parent_task_id'):
            return True
        master = self.task(app, task['parent_task_id'])
        return (master.get('execution_owner') == 'studio_master' and self.current_binding(app, master)
                and not master.get('cancel_requested_at') and master['status'] != 'CANCELLED'
                and task['id'] in master.get('child_task_ids', []) and not set(task['scope']) - set(master['scope'])
                and all(task.get(key) == master.get(key) for key in ('base_sha', 'source_fingerprint', 'config_version', 'contract_digest')))

    def invalidate_completion(self, task):
        """Quality is task-bound; immutable usage observations remain accountable."""
        verification = dict(task.get('verification', {}))
        reason = task.get('stop_reason') or 'Task is not currently completed'
        verification.update(status=task['status'], complete=False,
                            partial_reasons=list(dict.fromkeys(verification.get('partial_reasons', []) + [reason])))
        task['verification'] = verification
        task.pop('completed_at', None)
        for row in task.get('usage', []):
            row.update(verification_status=task['status'], quality_verification_status=task['status'], review_status=None)

    def roles(self, app, config=None):
        config = config or self.config(app)
        if config['mode'] == 'PROJECT_NATIVE':
            return self.registry.get(config['adapter_id']).roles(app['path'])
        mapping = self.mapping(app, config)
        return [{**role, 'standard_roles': [key for key, value in mapping.items() if value == role['name']],
                 'config_path': role.get('config_path'), 'invokable': True,
                 'readonly': role['name'] in {mapping['Reviewer'], mapping['Inspector'], mapping['Architect']},
                 'execution_readonly': role['name'] in {mapping['Reviewer'], mapping['Inspector'], mapping['Architect']}}
                for role in agents(app['path'], app['settings'].get('agent_overrides'))]

    def mapping(self, app, config=None):
        config = config or self.config(app)
        mapping = dict(NATIVE_MAPPING if config['mode'] == 'PROJECT_NATIVE' else DEFAULT_MAPPING)
        if config['mode'] != 'PROJECT_NATIVE':
            for role in agents(app['path']):
                if role['source'] != 'project':
                    continue
                for standard in DEFAULT_MAPPING:
                    if standard in role.get('standard_roles', []) or role['name'] in {standard.lower(), DEFAULT_MAPPING[standard]}:
                        mapping[standard] = role['name']
        return {**mapping, **config['role_mapping']}

    def role(self, app, standard):
        config = self.config(app)
        if standard not in DEFAULT_MAPPING:
            fail('Unknown standard role', 422)
        mapping = self.mapping(app, config)
        selected = mapping[standard]
        role = next((r for r in self.roles(app, config) if r['name'] == selected and r['invokable']), None)
        if not role:
            fail('Standard role has no supported actual role mapping: ' + standard, 422)
        if standard == 'Reviewer' and not role['readonly']:
            fail('Reviewer requires a real read-only execution path', 422)
        return selected

    def view(self, app):
        config = self.config(app)
        detection = self.registry.detect(app['path'])
        adapter = self.registry.get(config['adapter_id'] or detection['adapter_id']) if config['adapter_id'] or detection['adapter_id'] else None
        conflicts = []
        native_roles = []
        inspection = {}
        if detection['detected']:
            detected_adapter = self.registry.get(detection['adapter_id'])
            inspection = detected_adapter.inspect(app['path'])
            try:
                native_roles = detected_adapter.roles(app['path'])
            except Exception:
                conflicts.append('CONFLICT: native role metadata unavailable')
            git = git_info(app['path'])
            if not git.get('available') or git.get('changed_files') or git.get('conflicts'):
                conflicts.append('CONFLICT: repository dirty or Git ownership unavailable')
            if inspection.get('leases'):
                conflicts.append('CONFLICT: native lease metadata exists; active state requires inspection')
            if inspection.get('external_sessions') != 'CLEAR':
                conflicts.append('CONFLICT: external Codex session ownership UNKNOWN')
        if config['contract_digest'] and detection['contract_digest'] != config['contract_digest']:
            conflicts.append('Native contract changed; explicit reapproval required')
        owned = [t for t in self.tasks(app['id']) if t['status'] in ACTIVE]
        conflicts.extend(c for t in owned for c in t.get('conflicts', []))
        try:
            roles = self.roles(app, config)
        except Exception:
            roles = []
            conflicts.append('Configured role metadata unavailable')
        return dict(config=config, detection=detection, roles=roles,
                    role_mapping=self.mapping(app, config),
                    capabilities=adapter.capabilities(bool(self.trusted_execution.get('enabled'))) if adapter else {},
                    ownership=owned, conflicts=conflicts, native_roles=native_roles, inspection=inspection, verification_status='NOT_TESTED',
                    execution_availability='BLOCKED' if not self.trusted_execution.get('enabled') or conflicts else 'NOT_TESTED')

    def configure(self, app, payload):
        if not isinstance(payload, dict) or set(payload) - {'version', 'mode', 'adapter_id', 'role_mapping', 'confirmed', 'contract_digest'} or payload.get('confirmed') is not True:
            fail('Explicit confirmation and supported orchestration fields required', 422)
        mode = payload.get('mode')
        mapping = payload.get('role_mapping', {})
        if (type(payload.get('version')) is not int or payload['version'] < 0
                or not isinstance(mode, str) or mode not in MODES
                or not isinstance(mapping, dict) or set(mapping) - set(DEFAULT_MAPPING)
                or any(not isinstance(v, str) for v in mapping.values())
                or any(payload.get(k) is not None and not isinstance(payload[k], str) for k in ('adapter_id', 'contract_digest'))):
            fail('Invalid configuration version, mode, adapter, contract or role mapping', 422)
        old = self.config(app)
        if payload.get('version') != old['version']:
            fail('Orchestration configuration version changed', 409)
        if self.runner.busy(app['id']) or any(t['status'] in ACTIVE for t in self.tasks(app['id'])):
            fail('Execution ownership must be released before changing modes', 409)
        detected = self.registry.detect(app['path'])
        adapter_id, contract = None, None
        if mode == 'PROJECT_NATIVE':
            adapter_id = payload.get('adapter_id')
            if not detected['detected'] or adapter_id != detected['adapter_id'] or payload.get('contract_digest') != detected['contract_digest']:
                fail('Native configuration requires approval of the exact detected contract digest', 409)
            contract = detected['contract_digest']
        config = dict(version=old['version'] + 1, mode=mode, adapter_id=adapter_id, role_mapping=mapping,
                      confirmed_at=now(), contract_digest=contract)
        roles = self.roles(app, config)
        default = NATIVE_MAPPING if mode == 'PROJECT_NATIVE' else DEFAULT_MAPPING
        for standard, actual in mapping.items():
            role = next((r for r in roles if r['name'] == actual and r['invokable']), None)
            if not role or (standard == 'Reviewer' and not role['readonly']):
                fail('Unsupported role mapping or writable Reviewer', 422)
        if mode == 'PROJECT_NATIVE' and not any(r['name'] == mapping.get('Reviewer', default['Reviewer']) and r['readonly'] for r in roles):
            fail('Native Reviewer must declare read-only sandbox', 422)
        self.store.execute('INSERT INTO hierarchy_state VALUES(?,?) ON CONFLICT(app_id) DO UPDATE SET data=excluded.data', (app['id'], json.dumps(config)))
        self.store.audit(app['id'], 'orchestration.configure', {'version': config['version'], 'mode': mode, 'contract_digest': contract})
        return self.view(app)

    def inspect(self, app):
        result = self.view(app)
        detection = result['detection']
        result['inspection'] = self.registry.get(detection['adapter_id']).inspect(app['path']) if detection['detected'] else {}
        return self.runner.clean(result, app['id'])

    def plan(self, app, payload):
        if not isinstance(payload, dict) or not isinstance(payload.get('goal'), str) or not 1 <= len(payload['goal'].strip()) <= 16000:
            fail('A bounded goal is required', 422)
        scope = payload.get('expected_paths', [])
        if not isinstance(scope, list) or len(scope) > 64 or any(not isinstance(path, str) for path in scope):
            fail('Expected paths must be a bounded list of file path strings', 422)
        if any(payload.get(k) is not None and not isinstance(payload[k], str) for k in ('workflow', 'difficulty', 'parent_task_id')):
            fail('Workflow, difficulty and parent task must be strings', 422)
        config = self.config(app)
        native = config['mode'] == 'PROJECT_NATIVE'
        adapter = self.registry.get(config['adapter_id']) if native else None
        return dict(mode=config['mode'], owner='project_native' if native else 'manual' if config['mode'] == 'MANUAL' else 'studio',
                    adapter_id=config['adapter_id'], scope=payload.get('expected_paths', []),
                    capabilities=adapter.capabilities() if adapter else {},
                    plan=adapter.plan(app['path'], payload) if native else {'roles': {s: self.role(app, s) for s in DEFAULT_MAPPING}, 'goal': payload['goal']},
                    status='NOT_TESTED', limitations=['No CLI/model executed; feature gate remains off by default'])

    def mode_guard(self, app, payload):
        config = self.config(app)
        kind = payload.get('kind')
        task_id = payload.get('hierarchy_task_id')
        if kind == 'native':
            if config['mode'] != 'PROJECT_NATIVE' or not task_id:
                fail('Native jobs require a durable project-native owner', 409)
            task = self.task(app, task_id)
            if task.get('job_id') and task.get('job_id') != payload.get('id'):
                fail('Native task already owns a different job', 409)
            return
        if config['mode'] == 'PROJECT_NATIVE':
            fail('Project-native mode reserves execution for the native handoff', 409)
        if config['mode'] == 'MANUAL' and kind in {'orchestrate', 'analysis'}:
            fail('Manual mode requires explicitly selected single jobs; automated workflows are blocked', 409)
        if any(t['status'] in ACTIVE for t in self.tasks(app['id'])):
            fail('Native ownership is unresolved; duplicate Studio execution is blocked', 409)
        self.writer_guard(app, payload)

    def writer_guard(self, app, payload):
        """Native detection reserves conflict safety even in explicit Studio/manual mode."""
        kind = payload.get('kind')
        if kind not in {'ai', 'orchestrate'}:
            return
        if kind == 'ai' and payload.get('agent') == self.role(app, 'Reviewer'):
            return  # Runner always enforces this actual role as read-only/fresh-session.
        detected = self.registry.detect(app['path'])
        if not detected['detected']:
            return  # Existing Studio projects keep their previous dirty-tree behavior.
        git = git_info(app['path'])
        if not git.get('available') or git.get('changed_files') or git.get('conflicts'):
            fail('CONFLICT: native-detected project has user changes or unverifiable Git; Studio writing is blocked', 409)
        inspection = self.registry.get(detected['adapter_id']).inspect(app['path'])
        if inspection.get('leases') or inspection.get('conflicts'):
            fail('CONFLICT: native lease metadata is unresolved; Studio writing is blocked', 409)
        try:
            observed = self.observer(app, dict(execution_owner='studio', mode=self.config(app)['mode'],
                kind=kind, job_id=payload.get('id'), agent=payload.get('agent'), contract_digest=detected['contract_digest'])) if self.observer else {}
        except Exception:
            observed = {}
        if not isinstance(observed, dict) or any(observed.get(key) != 'CLEAR' for key in ('external_sessions', 'native_leases', 'processes')):
            fail('CONFLICT: fresh trusted external Codex/native lease/process ownership is UNKNOWN; Studio writing is blocked', 409)

    def execution_guard(self, app, task, initial=False):
        config = self.config(app)
        if app['archived'] or not all(app['settings']['permissions'].get(k) for k in ('ai', 'execute', 'edit')) or not app['settings'].get('orchestration_opt_in'):
            fail('Native execution requires explicit ai/execute/edit permissions and native opt-in', 403)
        grant = self.trusted_execution.get('grants', {}).get(app['id'], {})
        if not self.trusted_execution.get('enabled') or grant.get('execute') is not True or grant.get('metadata_write') is not True:
            fail('BLOCKED: native execution/metadata write feature gate requires a trusted explicit grant', 403)
        if app['settings'].get('isolation') != 'trusted' or grant.get('authority') != 'native_cli_pinned':
            fail('BLOCKED: no approved native permission authority; Studio sandbox cannot be bypassed', 403)
        detected = self.registry.detect(app['path'])
        if config['mode'] != 'PROJECT_NATIVE' or task['config_version'] != config['version'] or task['contract_digest'] != config['contract_digest'] or detected['contract_digest'] != task['contract_digest']:
            fail('STALE: native contract/configuration changed', 409)
        if grant.get('contract_digest') != task['contract_digest'] or grant.get('config_version') != config['version'] or grant.get('task_id') != task['id']:
            fail('BLOCKED: native grant is not pinned to this task/contract/config version', 403)
        git = git_info(app['path'])
        current_sha = git['log'][0]['hash'] if git.get('log') else None
        adapter = self.registry.get(config['adapter_id'])
        metadata_path = adapter.task_dir + '/' + task['native_task_id'] + '.json'
        checkpoint = task.get('checkpoint', {})
        initialized = checkpoint.get('step') == 'run_ready'
        dirty = git.get('changed_files') or []
        if not git.get('available') or not current_sha or git.get('conflicts') or (dirty and (not initialized or set(dirty) - {metadata_path})):
            fail('CONFLICT: native writes require a verifiable clean repository', 409)
        source_matches = source_fingerprint(app) == task['source_fingerprint']
        if initialized:
            hashes, truncated = native_snapshot(app['path'], adapter, task, metadata_path)
            source_matches = not truncated and digest(json.dumps(hashes, sort_keys=True)) == checkpoint.get('source_without_metadata')
            if sha(bounded_read(app['path'], metadata_path)) != checkpoint.get('metadata_fingerprint'):
                fail('CONFLICT: native metadata changed after owned initialization', 409)
        if current_sha != task['base_sha'] or not source_matches:
            fail('STALE: native execution source changed', 409)
        # Observer must be a host-owned fresh process/lease inspection, never API/project assertions.
        observed = self.observer(app, task) if self.observer else {}
        if observed.get('external_sessions') != 'CLEAR' or observed.get('native_leases') != 'CLEAR' or observed.get('processes') != 'CLEAR':
            fail('CONFLICT: external Codex/native lease or process ownership is UNKNOWN', 409)
        if any(t['id'] != task['id'] and t.get('execution_owner') == 'project_native' and t['status'] in ACTIVE for t in self.tasks(app['id'])):
            fail('CONFLICT: another native task owns this project', 409)
        return adapter

    def submit(self, app, payload):
        if not isinstance(payload, dict) or payload.get('confirmed') is not True:
            fail('Native handoff requires explicit confirmation', 422)
        prepared = self.plan(app, payload)
        if prepared['mode'] != 'PROJECT_NATIVE':
            fail('Native handoff requires PROJECT_NATIVE mode', 409)
        scope = payload.get('expected_paths')
        if not isinstance(scope, list) or not scope or len(scope) > 64:
            fail('Native handoff requires bounded explicit expected_paths', 422)
        for path in scope:
            parts(path)
            if path.endswith('/') or path.startswith(('docs/ai/orchestration/', 'tmp/orchestration-')):
                fail('Native scope must list exact source files outside native metadata', 422)
        config = self.config(app)
        parent = payload.get('parent_task_id')
        master = None
        if parent:
            master = self.task(app, parent)
            if master.get('execution_owner') != 'studio_master' or master['status'] not in {'PLANNED', 'NEEDS_REVIEW'} or set(scope) - set(master['scope']):
                fail('Native child must belong to a planned master with matching exact scope', 409)
        git = git_info(app['path'])
        task_id = uid()
        task = dict(id=task_id, app_id=app['id'], parent_task_id=parent, child_task_id=None,
                    mode=config['mode'], adapter_id=config['adapter_id'], execution_owner='project_native', scope=scope, goal=payload['goal'], status='BLOCKED',
                    native_task_id='studio-' + task_id, job_id=None, base_sha=git['log'][0]['hash'] if git['log'] else None,
                    source_fingerprint=source_fingerprint(app), contract_digest=config['contract_digest'], config_version=config['version'],
                    checkpoint={'step': 'prepared', 'process_ended': True}, evidence=[], verification={'status': 'NOT_TESTED'},
                    usage=[], conflicts=[], stop_reason=None, plan=prepared['plan'], created_at=now(), updated_at=now())
        snapshot, _, truncated = file_snapshot(app['path'])
        task['source_baseline'] = snapshot if not truncated else None
        if master and (master['base_sha'] != task['base_sha'] or master['source_fingerprint'] != task['source_fingerprint'] or master['config_version'] != task['config_version']):
            fail('Master/child source and configuration binding changed', 409)
        self.save(task)
        if master:
            master['child_task_id'] = task['id']
            master.setdefault('child_task_ids', []).append(task['id'])
            self.save(master)
        try:
            self.execution_guard(app, task, initial=True)
            if self.runner.busy(app['id']):
                fail('Project already claimed', 409)
            job = self.runner.submit(app, dict(kind='native', hierarchy_task_id=task['id'], prompt=task['goal']))
            task.update(job_id=job['id'], status='QUEUED', checkpoint={'step': 'init', 'process_ended': True})
        except Exception as error:
            task.update(stop_reason=str(getattr(error, 'detail', error)), conflicts=[str(getattr(error, 'detail', error))])
        return self.save(task)

    def reserve_master(self, app, goal, scope, base_binding):
        """Reserve a Studio DAG envelope only; no model, native file, or process writes."""
        if not isinstance(goal, str) or not goal.strip() or len(goal) > 16000 or not isinstance(scope, list) or not scope or len(scope) > 64 or any(not isinstance(path, str) for path in scope):
            fail('Master requires a bounded goal and exact file scope', 422)
        for path in scope:
            parts(path)
        config = self.config(app)
        git = git_info(app['path'])
        head = git['log'][0]['hash'] if git.get('log') else None
        fingerprint = source_fingerprint(app)
        if not head or not fingerprint or not isinstance(base_binding, dict) or base_binding.get('base_sha') != head or base_binding.get('source_fingerprint') != fingerprint:
            fail('Master reservation requires the exact current source binding', 409)
        task = dict(id=uid(), app_id=app['id'], parent_task_id=None, child_task_id=None, child_task_ids=[],
                    mode=config['mode'], adapter_id=config['adapter_id'], execution_owner='studio_master', scope=scope, goal=goal, status='PLANNED',
                    native_task_id=None, job_id=None, base_sha=head, source_fingerprint=fingerprint,
                    contract_digest=config['contract_digest'], config_version=config['version'],
                    checkpoint={'step': 'master_reserved', 'process_ended': True}, evidence=[], verification={'status': 'NOT_TESTED'},
                    usage=[], conflicts=[], stop_reason=None, created_at=now(), updated_at=now())
        return self.save(task)

    def authority(self, app, job):
        task = self.task(app, job['hierarchy_task_id'])
        if task['job_id'] != job['id']:
            fail('Native job/parent ownership mismatch', 409)
        adapter = self.execution_guard(app, task)
        return task, adapter

    def native_command(self, app, job, argv):
        task, adapter = self.authority(app, job)
        allowed = [adapter.submit(task), adapter.resume(task), adapter.run(task)]
        if argv not in allowed:
            fail('BLOCKED: native argv is outside the pinned adapter command contract', 403)

    async def run(self, app, job):
        task, adapter = self.authority(app, job)
        task['status'] = 'RUNNING'
        self.save(task)
        # Every mutation uses the existing bounded Runner process lifecycle.
        metadata_path = adapter.task_dir + '/' + task['native_task_id'] + '.json'
        hashes, truncated = native_snapshot(app['path'], adapter, task, metadata_path)
        if truncated:
            fail('BLOCKED: native metadata delta baseline is unverifiable', 409)
        baseline = digest(json.dumps(hashes, sort_keys=True))
        commands = [('resume', adapter.resume(task))] if task['checkpoint']['step'] == 'resume' else [('init', adapter.submit(task))]
        commands.append(('run', adapter.run(task)))
        for step, argv in commands:
            self.authority(app, job)
            job['phases'].append(dict(name='native_' + step, ai=False, status='running', started_at=now(), agent=None))
            code = await self.runner.execute(app, job, argv, native=True)
            job['phases'][-1].update(status='succeeded' if code == 0 else 'failed', exit_code=code, finished_at=now())
            task['checkpoint'] = dict(step=step, process_ended=True, exit_code=code)
            self.save(task)
            if code:
                task.update(status='BLOCKED', stop_reason='Native metadata command failed; do not retry before sync')
                self.save(task)
                return code
            if step != 'run':
                task['checkpoint'] = dict(step='run_ready', process_ended=True, source_without_metadata=baseline,
                                          metadata_fingerprint=sha(bounded_read(app['path'], metadata_path)))
                self.save(task)
        task.update(status='NEEDS_REVIEW', stop_reason='Native current stage returned; native operator REVIEW/result/next remains required')
        task['checkpoint'] = dict(step='stage_returned', process_ended=True, exit_code=0)
        self.save(task)
        return 0

    async def action(self, app, task_id, action):
        task = self.task(app, task_id)
        if action in ('sync', 'resume') and task.get('execution_owner') != 'project_native':
            fail('Only native child tasks support sync/resume', 409)
        if action == 'cancel':
            job = self.store.get('jobs', task.get('job_id')) if task.get('job_id') else None
            if job and job.get('hierarchy_task_id') == task['id'] and job['status'] in {'queued', 'running'}:
                await self.runner.cancel(job)
            never_submitted = not task.get('job_id') and task['checkpoint']['step'] == 'prepared'
            task.update(status='CANCELLED' if never_submitted else 'NEEDS_REVIEW',
                        cancel_requested_at=task.get('cancel_requested_at') or now(),
                        stop_reason='Prepared handoff cancelled before execution' if never_submitted else 'Owned Studio process stopped only; native child/lease cancellation is UNSUPPORTED')
        elif action == 'sync':
            # Cancelled consent and old generations cannot adopt newly saved completion.
            if task['status'] == 'CANCELLED' or task.get('cancel_requested_at') or not self.current_binding(app, task):
                if task['status'] != 'CANCELLED' and task.get('cancel_requested_at'):
                    task.update(status='NEEDS_REVIEW', stop_reason='Cancelled handoff requires explicit operator review; completion adoption is blocked')
                elif task['status'] != 'CANCELLED':
                    task.update(status='STALE', stop_reason='Native mode, configuration generation or contract approval changed')
                self.invalidate_completion(task)
                saved = self.save(task)
                if saved.get('parent_task_id'):
                    self.reconcile_master(app, saved)
                return saved
            adapter = self.registry.get(self.config(app)['adapter_id'])
            try:
                result = adapter.collect_result(app['path'], task)
                task.update(evidence=result['verification']['evidence'], verification=result['verification'], usage=result['usage'], usage_coverage=result.get('usage_coverage'),
                            native_status=result['native_status'], conflicts=result['verification']['conflicts'])
                detected = adapter.detect(app['path'])
                git = git_info(app['path'])
                head = git['log'][0]['hash'] if git.get('log') else None
                hashes, _, truncated = file_snapshot(app['path'])
                baseline = task.get('source_baseline')
                metadata = {adapter.task_dir + '/' + task['native_task_id'] + '.json',
                            'tmp/orchestration-runs/' + task['native_task_id'], 'tmp/orchestration-artifacts/' + task['native_task_id']}
                locks = adapter.lock_paths(task) if hasattr(adapter, 'lock_paths') else set()
                def outside_scope(path):
                    owned_lock = path in locks and hashes.get(path) == digest(b'')
                    return not owned_lock and path not in task['scope'] and not any(path == p or path.startswith(p + '/') for p in metadata)
                changes = [p for p in set(hashes) | set(baseline or {}) if outside_scope(p) and hashes.get(p) != (baseline or {}).get(p)]
                if not self.parent_binding(app, task):
                    task.update(status='CONFLICT', stop_reason='Master/child task binding or approval changed')
                elif truncated or baseline is None or changes:
                    task.update(status='CONFLICT', stop_reason='Unverifiable or out-of-scope source delta', conflicts=task['conflicts'] + changes[:64])
                elif detected['contract_digest'] != task['contract_digest'] or head != task['base_sha']:
                    task.update(status='STALE', stop_reason='Source SHA or native contract changed')
                elif result['verification']['status'] == 'CONFLICT':
                    task['status'] = 'CONFLICT'
                elif task.get('job_id') and self.store.get('jobs', task['job_id'])['status'] in {'queued', 'running'}:
                    task['status'] = 'RUNNING'
                elif result['native_status'] == 'COMPLETED' and result['verification'].get('complete') and result['verification']['status'] == 'PASS':
                    task.update(status='COMPLETED', stop_reason=None, completed_at=now(),
                                checkpoint={**task['checkpoint'], 'step': 'native_completion_synced', 'process_ended': True})
                else:
                    task['status'] = 'NEEDS_REVIEW'
                    task['stop_reason'] = '; '.join(result['verification'].get('partial_reasons') or ['Native operator result/next review required; exit zero does not prove completion'])
            except Exception:
                unknown_identity = task['app_id'] + ':' + task['native_task_id'] + ':unknown-native-record'
                prior = [row for row in task.get('usage', []) if row.get('source_identity') != unknown_identity]
                prior.append(dict(source='native_attempt', source_identity=unknown_identity, project_id=task['app_id'],
                    task_id=task['id'], parent_task_id=task.get('parent_task_id'), job_id=task.get('job_id'), mode=task['mode'],
                    agent=None, phase=None, attempt_kind='UNKNOWN', implementation_attempt_kind=None,
                    evidence_status='UNKNOWN', accounting='execution', usage_complete=False,
                    input_tokens=None, cached_input_tokens=None, output_tokens=None, reasoning_tokens=None, total_tokens=None,
                    cost=None, currency=None, model_calls=None, duration_seconds=None, created_at=None,
                    issues=['NATIVE_RECORD_COVERAGE_UNKNOWN']))
                task.update(status='CONFLICT', stop_reason='Native record/evidence unavailable or unsafe', usage=prior,
                            usage_coverage=dict(status='PARTIAL', unknown=1, basis='Native saved record unavailable; prior observations retained'))
        elif action == 'resume':
            if task['status'] == 'CANCELLED' or task.get('cancel_requested_at'):
                fail('Cancelled handoff cannot resume; create a newly approved task', 409)
            self.execution_guard(app, task)
            previous = self.store.get('jobs', task['job_id']) if task.get('job_id') else None
            if self.runner.busy(app['id']) or (previous and previous['status'] in {'queued', 'running'}):
                fail('Resume cannot overlap an owned queued/running job', 409)
            if task['status'] not in {'INTERRUPTED', 'BLOCKED'}:
                fail('Resume requires ended-process checkpoint and explicit fresh native grant; REVIEW is sync-only', 409)
            previous_job = task.get('job_id')
            step = 'init' if task['checkpoint']['step'] == 'prepared' else 'resume'
            task.update(job_id=None, checkpoint={**task['checkpoint'], 'step': step})
            self.save(task)
            job = self.runner.submit(app, dict(kind='native', hierarchy_task_id=task['id'], prompt=task['goal']))
            task.update(job_id=job['id'], previous_job_id=previous_job, status='QUEUED')
        else:
            fail('Unsupported task action', 422)
        if task['status'] != 'COMPLETED':
            self.invalidate_completion(task)
        saved = self.save(task)
        if action in ('sync', 'cancel') and saved.get('parent_task_id'):
            self.reconcile_master(app, saved)
        return saved

    def reconcile_master(self, app, child):
        """Reflect child evidence only; parent envelopes create no jobs or usage."""
        master = self.task(app, child['parent_task_id'])
        if master.get('execution_owner') != 'studio_master' or child['id'] not in master.get('child_task_ids', []):
            if master.get('execution_owner') == 'studio_master':
                master.update(status='CONFLICT', stop_reason='Master/child ownership relation changed')
                self.invalidate_completion(master)
                self.save(master)
            fail('Master/child ownership relation changed', 409)
        children = [self.task(app, task_id) for task_id in master['child_task_ids']]
        bindings = all(c.get('execution_owner') == 'project_native' and c.get('parent_task_id') == master['id'] and c['base_sha'] == master['base_sha']
                       and c['source_fingerprint'] == master['source_fingerprint']
                       and self.current_binding(app, c) and not c.get('cancel_requested_at')
                       and c['config_version'] == master['config_version'] and c['contract_digest'] == master['contract_digest'] for c in children)
        coverage = {p for c in children for p in c['scope']} == set(master['scope'])
        complete = bool(children) and self.current_binding(app, master) and not master.get('cancel_requested_at') and bindings and coverage and all(c['status'] == 'COMPLETED' and c.get('verification', {}).get('complete')
                        and c['verification']['status'] == 'PASS' for c in children)
        master.update(status='COMPLETED' if complete else 'CANCELLED' if master['status'] == 'CANCELLED' else 'NEEDS_REVIEW',
                      stop_reason=None if complete else 'Native children are partial, unverified, stale, or do not cover the master scope',
                      verification=dict(status='PASS' if complete else 'NEEDS_REVIEW', complete=complete,
                                        children=[dict(id=c['id'], status=c['status'], verification=c.get('verification', {}).get('status')) for c in children]),
                      checkpoint={**master['checkpoint'], 'step': 'children_synced', 'process_ended': True})
        if not complete:
            self.invalidate_completion(master)
        return self.save(master)

    def job_finished(self, app, job):
        if job.get('kind') != 'native' or not job.get('hierarchy_task_id'):
            return
        task = self.task(app, job['hierarchy_task_id'])
        if task.get('job_id') != job['id']:
            return
        if job['status'] != 'succeeded':
            task.update(status='INTERRUPTED' if job['status'] == 'interrupted' else 'BLOCKED',
                        stop_reason=job.get('error') or 'Owned native job ended without a completed stage',
                        checkpoint={**task['checkpoint'], 'owned_process_ended': True, 'process_ended': False})
            self.save(task)

    def recover(self):
        for task in self.store.items('hierarchy_tasks'):
            if task['status'] in {'QUEUED', 'RUNNING'}:
                task.update(status='INTERRUPTED', stop_reason='Backend restarted; native process/lease ownership requires fresh inspection',
                            checkpoint={**task['checkpoint'], 'process_ended': False})
                self.save(task)
