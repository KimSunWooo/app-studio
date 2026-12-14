"""Versioned project CLI adapters. Detection reads data; it never imports project code."""
import hashlib
import json
import os
import re
import stat
import sys
import tomllib
from pathlib import Path, PurePosixPath

from .security import directory_fd, fail

MODES = {'PROJECT_NATIVE', 'STUDIO_MANAGED', 'MANUAL'}
STANDARDS = ('Orchestrator', 'Inspector', 'Architect', 'Developer', 'Reviewer', 'Publisher')
DEFAULT_MAPPING = dict(zip(STANDARDS, ('product_planner', 'qa_reviewer', 'product_planner', 'backend_developer', 'qa_reviewer', 'release_manager')))
NATIVE_MAPPING = {role: role.lower() for role in STANDARDS}


def sha(value):
    return hashlib.sha256(value).hexdigest()


def bounded_read(root, relative, limit=262144):
    """Internal allowlisted metadata reader, including .codex, without symlink traversal."""
    path = PurePosixPath(relative)
    if path.is_absolute() or not relative or any(p in {'', '.', '..'} for p in relative.split('/')) or '\\' in relative:
        raise ValueError('Invalid metadata path')
    with directory_fd(root, path.parts[:-1]) as fd:
        target = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        try:
            info = os.fstat(target)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > limit:
                raise ValueError('Metadata must be a bounded regular file')
            value = os.read(target, limit + 1)
            if len(value) > limit:
                raise ValueError('Metadata exceeded limit')
            after = os.fstat(target)
            if (info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns) != (after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns):
                raise ValueError('Metadata changed during observation')
            return value
        finally:
            os.close(target)


def names(root, relative, suffix=None):
    path = PurePosixPath(relative)
    if path.is_absolute() or any(p in {'', '.', '..'} for p in relative.split('/')):
        raise ValueError('Invalid metadata directory')
    with directory_fd(root) as parent:
        fd = os.dup(parent)
        try:
            for part in path.parts:
                child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                os.close(fd)
                fd = child
            found = os.listdir(fd)
            if len(found) > 512:
                raise ValueError('Metadata directory exceeded limit')
            return sorted(n for n in found if '/' not in n and (suffix is None or n.endswith(suffix)))
        except FileNotFoundError:
            return []
        finally:
            os.close(fd)


class AdapterRegistry:
    def __init__(self, adapters=None):
        self.adapters = {a.id: a for a in (adapters if adapters is not None else [PortfolioAdapter()])}

    def get(self, adapter_id):
        if adapter_id not in self.adapters:
            fail('Unknown orchestration adapter', 422)
        return self.adapters[adapter_id]

    def detect(self, root):
        for adapter in self.adapters.values():
            result = adapter.detect(root)
            if result['detected']:
                return result
        return dict(detected=False, recommended_mode='STUDIO_MANAGED', adapter_id=None, contract_digest=None,
                    evidence=[], declared_policy=None, limitations=['No supported native CLI contract detected'])


class PortfolioAdapter:
    id = 'portfolio-cli-v1'
    contract_version = 1
    cli = 'scripts/orchestration/portfolio.py'
    policy = 'scripts/orchestration/policy.json'
    task_dir = 'docs/ai/orchestration/tasks'
    lease_dir = 'tmp/orchestration-runs/active'

    def lock_paths(self, task, *, initialization=False):
        """Exact empty lock files created by the pinned Portfolio CLI."""
        task_id = task['native_task_id']
        self.check_id(task_id)
        directory = 'tmp/orchestration-runs/locks/'
        paths = {directory + 'task-' + task_id + '.lock'}
        if not initialization:
            paths.update(directory + name for name in ('slot-0.lock', 'slot-1.lock', 'admission.lock', 'workspace-developer.lock'))
            paths.update(directory + 'file-' + sha(os.fsencode(path)) + '.lock' for path in task['scope'])
        return paths
    workflows = {'inspect': ['inspector'], 'design': ['architect'], 'review': ['reviewer'],
                 'develop': ['developer', 'reviewer'], 'bugfix': ['inspector', 'developer', 'reviewer'],
                 'complex': ['inspector', 'architect', 'developer', 'reviewer'], 'publish': ['publisher'],
                 'troubleshooting-post': ['inspector', 'publisher']}
    pins = (cli, policy, 'scripts/orchestration/permissions.py', 'scripts/orchestration/telemetry.py', '.codex/config.toml', 'AGENTS.md')

    def detect(self, root):
        evidence = []
        try:
            sources = {p: sha(bounded_read(root, p)) for p in self.pins}
            policy = json.loads(bounded_read(root, self.policy))
            source = bounded_read(root, self.cli).decode('utf-8')
            if policy.get('version') != 1 or not all(marker in source for marker in ('def run_task(', 'def usage_report(', 'def verify_attempt(')):
                raise ValueError('Unsupported CLI profile')
            for role in policy.get('roles', {}).values():
                path = role.get('agent_file')
                if isinstance(path, str):
                    sources[path] = sha(bounded_read(root, path))
            for name in names(root, '.codex/agents', '.toml'):
                path = '.codex/agents/' + name
                sources[path] = sha(bounded_read(root, path))
            contract = sha(json.dumps({'profile': self.id, 'version': self.contract_version, 'sources': sources}, sort_keys=True).encode())
            evidence = [dict(path=p, sha256=d) for p, d in sorted(sources.items())]
            return dict(detected=True, recommended_mode='PROJECT_NATIVE', adapter_id=self.id, contract_digest=contract,
                        evidence=evidence, declared_policy={'version': policy['version'], 'max_parallel': policy.get('max_parallel'),
                        'max_rework': policy.get('max_rework'), 'provider': policy.get('provider')},
                        limitations=['Static profile match only; CLI compatibility and execution NOT_TESTED',
                                     'run executes one stage and stops at REVIEW; result/next remain native operator actions'])
        except Exception:
            return dict(detected=False, recommended_mode='STUDIO_MANAGED', adapter_id=None, contract_digest=None,
                        evidence=evidence, declared_policy=None, limitations=['Native profile missing, unsafe, or unsupported'])

    def capabilities(self, enabled=False):
        values = {}
        for op in ('detect', 'inspect', 'plan', 'status', 'collect_result', 'verification', 'usage'):
            values[op] = dict(supported=True, status='NOT_TESTED', reason='Static metadata implementation; execution not verified')
        for op in ('submit', 'resume'):
            values[op] = dict(supported=True, status='NOT_TESTED' if enabled else 'BLOCKED', reason='Requires trusted feature gate and fresh explicit native grant')
        values['cancel'] = dict(supported=False, status='UNSUPPORTED', reason='Native CLI has no cancel command; only Studio-owned job can be stopped')
        return values

    def roles(self, root):
        policy = json.loads(bounded_read(root, self.policy))
        result = []
        for standard, native in NATIVE_MAPPING.items():
            role = policy.get('roles', {}).get(native, {})
            model = role.get('primary', {})
            result.append(dict(id='native_wrapper:' + native, name=native, standard_roles=[standard], config_path=role.get('agent_file'), source='native_wrapper',
                               model=model.get('model'), reasoning=model.get('effort'), readonly=role.get('sandbox') == 'read-only',
                               invokable=native in policy.get('roles', {}), invocation='wrapper_stage', model_source='native_policy'))
        aliases = {v.get('native_agent') for v in policy.get('prefixes', {}).values() if isinstance(v, dict)}
        for name in names(root, '.codex/agents', '.toml'):
            data = tomllib.loads(bounded_read(root, '.codex/agents/' + name).decode())
            role_id = name[:-5]
            result.append(dict(id='project_toml:' + role_id, name=role_id, standard_roles=[], config_path='.codex/agents/' + name, source='project_toml',
                               model=data.get('model'), reasoning=data.get('model_reasoning_effort'), readonly=data.get('sandbox_mode') == 'read-only',
                               invokable=False, invocation='UNSUPPORTED', native_alias=role_id in aliases,
                               reason='TOML alias is not a wrapper workflow role'))
        return result

    def inspect(self, root):
        result = self.detect(root)
        leases, errors = [], []
        try:
            for name in names(root, self.lease_dir, '.json'):
                record = json.loads(bounded_read(root, self.lease_dir + '/' + name))
                leases.append({k: record.get(k) for k in ('run_id', 'task_id', 'phase', 'writing')})
        except Exception:
            errors.append('Native lease state unavailable; process ownership UNKNOWN')
        result.update(leases=leases, conflicts=errors, external_sessions='UNKNOWN', dirty='UNKNOWN')
        return result

    def plan(self, root, payload):
        if any(payload.get(k) is not None and not isinstance(payload[k], str) for k in ('workflow', 'difficulty')):
            fail('Native workflow/difficulty must be strings', 422)
        workflow = payload.get('workflow') or 'complex'
        difficulty = payload.get('difficulty') or 'AUTO'
        if workflow not in self.workflows or difficulty not in {'AUTO', 'LOW', 'MEDIUM', 'HIGH', 'CRITICAL'}:
            fail('Unsupported native workflow/difficulty', 422)
        return dict(workflow=workflow, difficulty=difficulty, stages=self.workflows[workflow],
                    execution_unit='current_stage_only', after_execution='REVIEW',
                    operator_owned=['approve', 'result', 'next', 'rework'], model_policy='native_inherited')

    def submit(self, task):
        """Command description only. The caller must hold a validated native authority."""
        self.check_id(task['native_task_id'])
        argv = [sys.executable, self.cli, 'task', 'init', task['native_task_id'], '--request', task['goal'],
                '--workflow', task['plan']['workflow'], '--difficulty', task['plan']['difficulty']]
        for path in task['scope']:
            argv += ['--files', path]
        return argv

    def status(self, root, task_id):
        self.check_id(task_id)
        record = json.loads(bounded_read(root, self.task_dir + '/' + task_id + '.json'))
        if not isinstance(record, dict) or record.get('id') != task_id:
            raise ValueError('Native task identity mismatch')
        return record

    def cancel(self, task):
        fail('Native cancel is UNSUPPORTED; stop the owned Studio job only', 409)

    def resume(self, task):
        self.check_id(task['native_task_id'])
        return [sys.executable, self.cli, 'task', 'resume', task['native_task_id']]

    def run(self, task):
        self.check_id(task['native_task_id'])
        return [sys.executable, self.cli, 'run', task['native_task_id'], '--execute', '--cwd', '.']

    @staticmethod
    def check_id(value):
        if not isinstance(value, str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,63}', value):
            fail('Invalid native task identity', 422)

    def verification(self, root, record, base_sha):
        """Validate saved attempt evidence, never manufacture native result PASS."""
        evidence, conflicts = [], []
        sessions = {}
        stages = record.get('stages', [])
        if not isinstance(stages, list) or len(stages) > 128:
            return dict(status='CONFLICT', evidence=[], conflicts=['Invalid native stages'])
        for stage in stages:
            if not isinstance(stage, dict):
                conflicts.append('Invalid stage'); continue
            attempts = stage.get('attempts', [])
            if not isinstance(attempts, list) or len(attempts) > 128:
                conflicts.append('Invalid attempt collection'); continue
            for attempt in attempts:
                try:
                    path = attempt['evidence']
                    expected_prefix = 'tmp/orchestration-runs/' + record['id'] + '/'
                    if not isinstance(path, str) or not path.startswith(expected_prefix) or not re.fullmatch(r'tmp/orchestration-runs/[a-z0-9-]+/[a-f0-9]{32}/(?:primary|fallback)\.json', path):
                        raise ValueError('Evidence path outside native run storage')
                    raw = bounded_read(root, path)
                    report = json.loads(raw)
                    if sha(raw) != attempt.get('evidence_sha256') or any(report.get(k) != attempt.get(k) for k in ('observed', 'input', 'exit_code', 'failure', 'telemetry')):
                        raise ValueError('Attempt evidence hash/binding mismatch')
                    if attempt.get('input', {}).get('git_sha') != base_sha:
                        raise ValueError('Attempt source SHA changed')
                    binding = attempt.get('input', {})
                    if not isinstance(binding.get('prompt_sha256'), str) or not re.fullmatch(r'[a-f0-9]{64}', binding['prompt_sha256']):
                        raise ValueError('Native prompt binding missing')
                    request_fields = {key: record[key] for key in ('id', 'workflow', 'base_sha', 'request', 'files')}
                    if 'execution_plan' in record:
                        request_fields['execution_plan'] = record['execution_plan']
                    if sha(json.dumps(request_fields, ensure_ascii=False, sort_keys=True).encode()) != binding.get('request_sha256'):
                        raise ValueError('Native request binding changed')
                    # Check the last attempt per role against current source only. Earlier stages
                    # may legitimately precede later implementation; they remain historical usage.
                    active_index = record.get('stage_index')
                    latest = attempt is attempts[-1] and type(active_index) is int and 0 <= active_index < len(stages) and stage is stages[active_index]
                    if latest and {entry.get('path') for entry in binding.get('sources_after', [])} != set(record['files']):
                        raise ValueError('Native source binding is incomplete')
                    for entry in (binding.get('sources_after', []) if latest else []) + binding.get('prompt_files', []):
                        relative = entry['path']
                        if relative.startswith(('.env', '.aws/', '.ssh/')) or not isinstance(entry.get('sha256'), str):
                            raise ValueError('Invalid native source binding')
                        if sha(bounded_read(root, relative, 2097152)) != entry['sha256']:
                            raise ValueError('Native source/evidence became stale')
                    observed = attempt.get('observed', {})
                    session = observed.get('session')
                    if not isinstance(session, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}', session):
                        raise ValueError('Native session missing')
                    if stage.get('role') == 'reviewer' and session in sessions.get('developer', set()):
                        raise ValueError('Reviewer reused implementation session')
                    sessions.setdefault(stage.get('role'), set()).add(session)
                    evidence.append(dict(path=path, sha256=sha(raw), session_id=session, role=stage.get('role')))
                except Exception:
                    conflicts.append('Unverifiable native attempt evidence')
        if sessions.get('reviewer', set()) & sessions.get('developer', set()):
            conflicts.append('Reviewer session is not independent')
        return dict(status='CONFLICT' if conflicts else 'NEEDS_REVIEW' if evidence else 'NOT_TESTED', evidence=evidence, conflicts=conflicts)

    def collect_result(self, root, task):
        record = self.status(root, task['native_task_id'])
        try:
            verification = self.verification(root, record, task.get('base_sha'))
            if (record.get('workflow') != task['plan']['workflow'] or record.get('request', '').strip() != task['goal'].strip()
                    or record.get('files') != task['scope'] or record.get('base_sha') != task['base_sha']):
                verification['conflicts'].append('Native task request/scope/base binding differs from the Studio handoff')
                verification['status'] = 'CONFLICT'
            completion = self.completion(root, record, task, verification)
            verification.update(completion)
            if completion['complete']:
                verification['status'] = 'PASS'
        except Exception:
            verification = dict(status='CONFLICT', evidence=[], conflicts=['Native current quality metadata is malformed'],
                                complete=False, partial_reasons=['Native quality cannot be verified; immutable usage is evaluated separately'])
        usage = self.usage(record, task, verification, root=root)
        return dict(native_status=record.get('status'), verification=verification, usage=usage,
                    usage_coverage=dict(status='OBSERVED_SAVED_ATTEMPTS' if usage and all(r['usage_complete'] for r in usage) else 'PARTIAL',
                                        attempts=len(usage), observed=sum(r['evidence_status'] == 'HASH_VERIFIED' for r in usage),
                                        unknown=sum(r['evidence_status'] == 'UNKNOWN' for r in usage), incomplete=sum(not r['usage_complete'] for r in usage),
                                        basis='Bounded saved current+invalidated attempts only; unrecorded executions UNKNOWN'))

    def completion(self, root, record, task, verification):
        """Recognize external native PM completion; never create result/next records."""
        partial = []
        if record.get('status') != 'COMPLETED':
            partial.append('Native PM has not recorded COMPLETED through its own result/next workflow')
        if verification['status'] == 'CONFLICT':
            partial.append('Attempt evidence/source binding is conflicting')
        stages = record.get('stages')
        expected = self.workflows.get(record.get('workflow'))
        if not isinstance(stages, list) or not stages or len(stages) > 128:
            return dict(complete=False, partial_reasons=partial + ['Native stage collection is incomplete'])
        roles = [s.get('role') for s in stages if isinstance(s, dict)]
        if roles != expected or record.get('stage_index') != len(stages) - 1 or 'running' in record:
            partial.append('Native workflow stages or final-stage checkpoint are incomplete')
        if 'reviewer' not in roles:
            partial.append('Required independent Reviewer stage is absent; native completion is partial for Studio quality')
        valid_evidence = {(e['path'], e['sha256']) for e in verification['evidence']}
        sessions = {}
        checked_results = []
        try:
            policy = json.loads(bounded_read(root, self.policy))
            current_sources = [{'path': path, 'sha256': sha(bounded_read(root, path, 2097152))} for path in task['scope']]
            for stage in stages:
                role = stage['role']
                result = stage.get('result')
                attempts = stage.get('attempts')
                if stage.get('status') != 'PASS' or not isinstance(result, dict) or result.get('status') != 'PASS' or not isinstance(attempts, list) or not attempts:
                    partial.append('Stage ' + str(role) + ' lacks native PM PASS and executed attempt binding')
                    continue
                attempt = result.get('attempt')
                if not isinstance(attempt, dict) or attempt != attempts[-1] or (attempt.get('evidence'), attempt.get('evidence_sha256')) not in valid_evidence:
                    partial.append('Stage ' + str(role) + ' result is not bound to its actual final attempt')
                    continue
                observed = attempt.get('observed') or {}
                session = observed.get('session')
                if (result.get('exit_code') != 0 or attempt.get('exit_code') != 0 or attempt.get('failure') is not None
                        or not isinstance(result.get('command'), str) or not result['command'].strip()
                        or result.get('git_sha') != task['base_sha'] or not session or result.get('session') != session
                        or stage.get('session') != session or attempt.get('telemetry', {}).get('stream_complete') is not True):
                    partial.append('Stage ' + str(role) + ' lacks command/exit/session/SHA/complete-stream evidence')
                    continue
                # Earlier inspection/planning is historical. Developer and final reviewer
                # must verify the actual current scoped source, matching native verify_pass.
                sources = attempt.get('input', {}).get('sources_after')
                if result.get('sources') != sources or (role in {'developer', 'reviewer'} and sources != current_sources):
                    partial.append('Stage ' + str(role) + ' result source binding is stale or incomplete')
                    continue
                evidence = result.get('evidence')
                if not isinstance(evidence, list) or not evidence or len(evidence) > 128:
                    partial.append('Stage ' + str(role) + ' lacks native PM verification evidence')
                    continue
                for entry in evidence:
                    if not isinstance(entry, dict) or sha(bounded_read(root, entry['path'], 2097152)) != entry.get('sha256'):
                        raise ValueError('Native PM result evidence changed')
                role_policy = policy.get('roles', {}).get(role, {})
                prompt_paths = {p.get('path') for p in attempt.get('input', {}).get('prompt_files', [])}
                if role_policy.get('agent_file') not in prompt_paths:
                    partial.append('Stage ' + str(role) + ' lacks its actual configured role prompt binding')
                    continue
                if role == 'reviewer' and role_policy.get('sandbox') != 'read-only':
                    partial.append('Reviewer has no actual read-only native execution policy')
                    continue
                sessions.setdefault(role, set()).add(session)
                checked_results.append(dict(role=role, session_id=session, evidence_hash=attempt['evidence_sha256']))
            if not sessions.get('reviewer') or sessions.get('reviewer', set()) & set().union(*(v for k, v in sessions.items() if k != 'reviewer')):
                partial.append('Reviewer session is missing or reused by another native stage')
        except Exception:
            partial.append('Native PM result/source/evidence metadata is unavailable or changed')
        complete = not partial and len(checked_results) == len(stages)
        return dict(complete=complete, partial_reasons=partial, checked_native_results=checked_results)

    def usage(self, record, task, verification, root=None):
        """Preserve immutable saved observations independently of current code quality.

        Current and rework-invalidated attempts share evidence-path identity. A
        failed/cancelled stream can report partial tokens; no failure becomes zero.
        """
        rows = {}
        token_fields = ('input_tokens', 'cached_input_tokens', 'output_tokens', 'reasoning_tokens', 'total_tokens')
        def count(value):
            return value if type(value) is int and value >= 0 else None
        def metadata(value, pattern):
            return value if isinstance(value, str) and re.fullmatch(pattern, value) else None
        def row_for(stage, attempt, location, historical):
            path = attempt.get('evidence') if isinstance(attempt, dict) else None
            identity_path = path if isinstance(path, str) and re.fullmatch(r'tmp/orchestration-runs/' + re.escape(task['native_task_id']) + r'/[a-f0-9]{32}/(?:primary|fallback)\.json', path) else None
            identity = task['app_id'] + ':' + (identity_path or task['native_task_id'] + ':unknown:' + location)
            report, issue = {}, None
            try:
                if root is None or identity_path is None:
                    raise ValueError('Unknown attempt location')
                raw = bounded_read(root, identity_path, 2097152)
                report = json.loads(raw)
                if not isinstance(report, dict) or sha(raw) != attempt.get('evidence_sha256') or any(report.get(k) != attempt.get(k) for k in ('at', 'requested', 'observed', 'input', 'exit_code', 'failure', 'telemetry')):
                    raise ValueError('Immutable attempt hash/binding mismatch')
            except Exception:
                report, issue = {}, 'NATIVE_ATTEMPT_EVIDENCE_UNKNOWN'
            telemetry = report.get('telemetry') if isinstance(report.get('telemetry'), dict) else {}
            observed = report.get('observed') if isinstance(report.get('observed'), dict) else {}
            requested = report.get('requested') if isinstance(report.get('requested'), dict) else {}
            tokens = telemetry.get('tokens') if isinstance(telemetry.get('tokens'), dict) else {}
            binding = report.get('input') if isinstance(report.get('input'), dict) else {}
            reworks = count(telemetry.get('rework'))
            if reworks is None:
                reworks = count(binding.get('rework'))
            result = stage.get('result') if isinstance(stage.get('result'), dict) else {}
            implementation_kind = 'fallback' if identity_path and identity_path.endswith('/fallback.json') else 'primary' if identity_path else None
            complete = issue is None and telemetry.get('stream_complete') is True and all(count(tokens.get(k)) is not None for k in ('input_tokens', 'output_tokens'))
            row = dict(source='native_attempt', project_id=task['app_id'], task_id=task['id'], parent_task_id=task.get('parent_task_id'),
                       child_task_id=task.get('child_task_id'), job_id=task.get('job_id'), mode=task['mode'],
                       agent=metadata(stage.get('role'), r'orchestrator|inspector|architect|developer|reviewer|publisher'),
                       phase=metadata(stage.get('role'), r'orchestrator|inspector|architect|developer|reviewer|publisher'), source_identity=identity,
                       attempt_id=identity, cli_invocation_id=identity if identity_path else None,
                       evidence=identity_path, evidence_hash=attempt.get('evidence_sha256') if issue is None else None,
                       evidence_status='UNKNOWN' if issue else 'HASH_VERIFIED', historical=historical,
                       session_id=metadata(observed.get('session'), r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}'),
                       observed_model=metadata(observed.get('model'), r'gpt-[A-Za-z0-9][A-Za-z0-9.-]{0,79}'),
                       requested_model=metadata(requested.get('model'), r'gpt-[A-Za-z0-9][A-Za-z0-9.-]{0,79}'),
                       observed_reasoning=metadata(observed.get('effort'), r'low|medium|high|xhigh'),
                       requested_reasoning=metadata(requested.get('effort'), r'low|medium|high|xhigh'),
                       created_at=report.get('at'), timestamp=report.get('at'),
                       duration_seconds=count(telemetry.get('duration_ms')) / 1000 if count(telemetry.get('duration_ms')) is not None else None,
                       attempt_kind='rework' if reworks is not None and reworks > 0 else 'initial' if reworks == 0 else 'UNKNOWN',
                       implementation_attempt_kind=implementation_kind, reworks=reworks,
                       billing='chatgpt_subscription' if telemetry.get('billing') == 'chatgpt_subscription' else None,
                       verification_status=verification['status'], quality_verification_status=verification['status'],
                       review_status=result.get('status') if stage.get('role') == 'reviewer' and verification.get('complete') and not historical else None,
                       status='UNKNOWN' if issue else 'FAILED' if report.get('exit_code') != 0 or report.get('failure') else 'OBSERVED',
                       failure_kind=metadata(report.get('failure'), r'auth|permission|scope|config|tool|application|protocol|other|rate_limit|timeout|network|unsupported_model'),
                       usage_complete=complete, stream_complete=telemetry.get('stream_complete') is True,
                       issues=[issue] if issue else [] if complete else ['NATIVE_ATTEMPT_STREAM_OR_USAGE_PARTIAL'],
                       accounting='execution', model_calls=None, sessions=None, cost=None, currency=None,
                       token_semantics='codex_input_output_subsets_v1')
            row.update({key: count(tokens.get(key)) for key in token_fields})
            previous = rows.get(identity)
            if previous is None:
                rows[identity] = row
            elif previous['evidence_status'] != row['evidence_status'] or previous['evidence_hash'] != row['evidence_hash'] or any(previous[k] != row[k] for k in token_fields):
                preserved = previous if previous['evidence_status'] == 'HASH_VERIFIED' else row
                preserved.update(usage_complete=False, issues=sorted(set(preserved['issues'] + ['NATIVE_ATTEMPT_METADATA_CONFLICT'])))
                rows[identity] = preserved

        stages = []
        current = record.get('stages')
        if isinstance(current, list):
            stages.extend((s, 'current:' + str(i), False) for i, s in enumerate(current[:128]))
        else:
            row_for({}, {}, 'invalid-current-stages', False)
        history = record.get('history')
        if not isinstance(history, list):
            row_for({}, {}, 'invalid-history', True)
            history = []
        for index, entry in enumerate(history[:512]):
            if not isinstance(entry, dict):
                row_for({}, {}, 'invalid-history:' + str(index), True)
                continue
            invalidated = entry.get('invalidated_stages', entry.get('invalidated') if entry.get('action') == 'rework' else None)
            if invalidated is not None:
                if not isinstance(invalidated, list):
                    row_for({}, {}, 'invalid-rework:' + str(index), True)
                else:
                    stages.extend((s, 'history:' + str(index) + ':' + str(i), True) for i, s in enumerate(invalidated[:128]))
                    if len(invalidated) > 128:
                        row_for({}, {}, 'truncated-rework:' + str(index), True)
        seen_attempts = 0
        for stage, location, historical in stages:
            if not isinstance(stage, dict):
                row_for({}, {}, location + ':invalid-stage', historical)
                continue
            attempts = stage.get('attempts')
            if not isinstance(attempts, list):
                if stage.get('status') not in {None, 'PENDING'}:
                    row_for(stage, {}, location + ':missing-attempts', historical)
                continue
            if not attempts and stage.get('status') not in {None, 'PENDING'}:
                row_for(stage, {}, location + ':empty-attempts', historical)
            for index, attempt in enumerate(attempts[:128]):
                seen_attempts += 1
                if seen_attempts > 4096:
                    row_for({}, {}, 'attempt-collection-truncated', True)
                    return list(rows.values())
                row_for(stage, attempt if isinstance(attempt, dict) else {}, location + ':' + str(index), historical)
            if len(attempts) > 128:
                row_for(stage, {}, location + ':truncated-attempts', historical)
        if (isinstance(current, list) and len(current) > 128) or len(history) > 512:
            row_for({}, {}, 'stage-history-collection-truncated', True)
        if not rows and record.get('status') not in {'PENDING', 'APPROVAL_WAIT'}:
            row_for({}, {}, 'unrecorded-attempt-coverage', False)
        return list(rows.values())
