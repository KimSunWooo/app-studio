"""Local authenticated control plane. Run with one uvicorn worker on 127.0.0.1."""
import asyncio
import base64
import difflib
import fcntl
import functools
import hashlib
import io
import json
import os
import re
import shutil
import signal
import stat
import sys
import warnings
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import httpx
import psutil
from fastapi import FastAPI, HTTPException, Request, Response, WebSocket
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from .projects import PERMISSIONS, PLATFORM, STUDIO, FINGERPRINT_VERSION, agents, analyze, artifact_fingerprint, current_fingerprint, fingerprint_entry, fingerprint_hasher, git, git_info, register, roadmap, source_fingerprint, unavailable_git, upgrade_settings
from .git_boundary import GitBoundaryError, repository_identity, run_owned_git, safe_git_env
from .execution import PROFILES, TOKEN_FIELDS, configured_command, phase_usage, valid_usage_report
from .approval_policy import (ENVIRONMENT_APPROVAL, OPERATION_APPROVAL, PROJECT_APPROVAL_MODES,
                              effective_approval_policy, needs_operation_approval, policy_for)
from .metrics import gpu_sample
from .images import normalize_image
from .runner import Runner, TERMINAL, available_port
from .terminal_sessions import TerminalSession, revokes_terminal
from .autonomy import Autonomy
from .job_response import response_view, summary_event
from .job_attachments import AttachmentInput, MAX_ATTACHMENTS, prepare_attachments, validate_attachment_job
from .job_recovery import recovery_between
from .hierarchy import Hierarchy
from .usage_ledger import UsageLedger
from .comparisons import Comparisons
from .file_versions import FileVersions
from .security import Auth, COOKIE, MAX_FILE, bounded_tree, digest, directory_fd, fail, list_files, parts, read_bytes, redact, sensitive, write_text
from .store import Store, now, uid


class Input(BaseModel):
    model_config = ConfigDict(extra='forbid')


class Login(Input):
    token: str = Field(max_length=256)


class Registration(Input):
    name: str = Field(min_length=1, max_length=120)
    path: str = Field(min_length=1, max_length=4096)
    description: str = Field(default='', max_length=4000)
    kind: str = Field(default='web', pattern='^(web|cli|backend|llm|mobile|service)$')


class NewProject(Input):
    name: str = Field(min_length=1, max_length=120)
    slug: str = Field(pattern='^[a-z0-9][a-z0-9-]{0,62}$')
    description: str = Field(default='', max_length=4000)
    requirements: str = Field(default='', max_length=20000)
    stack: list[str] | str = Field(default_factory=list)
    platform: str = Field(default='web', max_length=100)


class GithubProject(Input):
    name: str = Field(min_length=1, max_length=120)
    url: str = Field(max_length=500)
    branch: str | None = Field(default=None, max_length=200)


class JobInput(Input):
    kind: str | None = Field(default=None, pattern='^(ai|orchestrate|test|build|review)$')
    prompt: str | None = Field(default=None, max_length=40000)
    agent: str | None = None
    session_id: str | None = None
    command: list[str] | None = None
    approval_id: str | None = Field(default=None, max_length=100)
    profile: str | None = Field(default=None, max_length=32)
    retry_of: str | None = Field(default=None, max_length=100)
    use_fallback: bool = False
    attachments: list[AttachmentInput] = Field(default_factory=list, max_length=MAX_ATTACHMENTS)
    environment_keys: list[str] | None = Field(default=None, min_length=1, max_length=100)


class GlobalApprovalPolicy(Input):
    mode: Literal['sensitive_only', 'operation_approval']


class EditInput(Input):
    path: str = Field(max_length=4096)
    content: str = Field(max_length=MAX_FILE)
    etag: str = Field(max_length=128)


class RestoreFileInput(Input):
    path: str = Field(max_length=4096)
    version_id: int = Field(gt=0, strict=True)
    etag: str = Field(max_length=128)
    confirmed: StrictBool


class JobRecoveryInput(Input):
    recovered_by: str = Field(min_length=1, max_length=100)
    confirmed: StrictBool


def create_app(data_dir=None, testing=False):
    store = Store(data_dir or os.environ.get('STUDIO_DATA_DIR', PLATFORM / 'data'))
    auth = Auth(store)
    runner = Runner(store, auth)
    file_versions = FileVersions(store, runner.clean)
    port = os.environ.get('STUDIO_BACKEND_PORT', '8765')
    frontend = os.environ.get('STUDIO_FRONTEND_ORIGIN', 'http://127.0.0.1:3000')
    parsed_origin = urlsplit(frontend)
    if parsed_origin.scheme != 'http' or parsed_origin.hostname not in {'127.0.0.1','localhost','::1'} or parsed_origin.username or parsed_origin.password or parsed_origin.path not in {'','/'} or parsed_origin.query or parsed_origin.fragment:
        raise ValueError('STUDIO_FRONTEND_ORIGIN must be a loopback HTTP origin')
    try:
        frontend_port = parsed_origin.port or 80
        if not 1 <= frontend_port <= 65535:
            raise ValueError()
    except ValueError:
        raise ValueError('STUDIO_FRONTEND_ORIGIN must have a valid numeric port')
    frontend = frontend.rstrip('/')
    try:
        if not 1024 <= int(port) <= 65535:
            raise ValueError()
    except ValueError:
        raise ValueError('STUDIO_BACKEND_PORT must be 1024..65535')
    autonomy = Autonomy(store, runner)
    runner.autonomy = autonomy
    hierarchy = Hierarchy(store, runner)
    runner.hierarchy = hierarchy
    usage_ledger = UsageLedger(store)
    comparisons = Comparisons(store, runner, hierarchy)
    allowed_origins = {frontend, f'http://127.0.0.1:{frontend_port}', f'http://localhost:{frontend_port}', f'http://[::1]:{frontend_port}', f'http://127.0.0.1:{port}', f'http://localhost:{port}'}
    allowed_hosts = {'127.0.0.1', 'localhost', '[::1]'}
    if testing:
        allowed_hosts.add('testserver')
        allowed_origins.add('http://testserver')

    @asynccontextmanager
    async def lifespan(application):
        # One backend owns process lifecycle. Reject a second worker against the same database.
        lease = (store.directory / 'backend.lock').open('a')
        try:
            fcntl.flock(lease.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            lease.close()
            raise RuntimeError('Another App Studio backend already owns this data directory')
        await runner.start()
        try:
            yield
        finally:
            await runner.close()
            fcntl.flock(lease.fileno(), fcntl.LOCK_UN)
            lease.close()
            store.db.close()

    app = FastAPI(title='App Studio local control plane', version='0.1.0', lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.store, app.state.auth, app.state.runner = store, auth, runner
    app.state.autonomy = autonomy
    app.state.hierarchy = hierarchy
    app.state.usage_ledger, app.state.comparisons = usage_ledger, comparisons

    def host_allowed(host):
        if host.startswith('['):
            name = host.split(']')[0] + ']'
        else:
            name = host.split(':')[0]
        return name in allowed_hosts

    @app.middleware('http')
    async def guard(request, call_next):
        if not host_allowed(request.headers.get('host', '')):
            return JSONResponse({'detail': 'Only loopback Host headers are accepted'}, 403)
        origin = request.headers.get('origin')
        if origin and origin not in allowed_origins:
            return JSONResponse({'detail': 'Origin is not allowed'}, 403)
        if request.method in {'POST', 'PUT', 'PATCH', 'DELETE'} and origin not in allowed_origins:
            return JSONResponse({'detail': 'A trusted Origin header is required for state changes'}, 403)
        if request.url.path not in {'/health', '/api/auth/login'} and not auth.valid(request.cookies.get(COOKIE)):
            return JSONResponse({'detail': 'Local authentication required'}, 401)
        content_length = request.headers.get('content-length')
        if content_length and (not content_length.isdigit() or int(content_length) > 5 * 1024 * 1024):
            return JSONResponse({'detail': 'Request exceeds size limit'}, 413)
        original_receive = request._receive
        received = 0
        async def limited_receive():
            nonlocal received
            message = await original_receive()
            received += len(message.get('body', b''))
            if received > 5 * 1024 * 1024:
                raise HTTPException(413, 'Request exceeds size limit')
            return message
        request._receive = limited_receive
        try:
            response = await call_next(request)
        except HTTPException as error:
            return JSONResponse({'detail': error.detail}, error.status_code)
        except Exception:
            return JSONResponse({'detail': 'Internal operation failed; inspect the local backend console without exposing credentials'}, 500)
        response.headers.update({'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'same-origin', 'Cache-Control': 'no-store',
                                 'Content-Security-Policy': "default-src 'none'; frame-ancestors 'none'"})
        return response

    def get_app(app_id):
        item = store.get('apps', app_id)
        if not item:
            fail('Project not found', 404)
        root = Path(item['path'])
        if not root.is_dir() or any(p.is_symlink() for p in [root, *root.parents]):
            fail('Registered project root is unavailable or has become a symbolic link', 409)
        return upgrade_settings(item)

    def require(app_item, permission):
        if app_item['archived'] or not app_item['settings']['permissions'].get(permission):
            fail(f'Project {permission} permission is disabled', 403)

    def project_mutation(function):
        @functools.wraps(function)
        async def guarded(*args, **kwargs):
            app_id = kwargs.get('app_id')
            if app_id is None:
                fail('Project mutation requires a project id', 422)
            with runner.claim(app_id):
                return await function(*args, **kwargs)
        return guarded

    def idle(app_id):
        if runner.busy(app_id):
            fail('Project has an active or queued code-changing task. Wait or cancel it first.', 409)

    def get_job(app_id, job_id):
        get_app(app_id)
        job = store.get('jobs', job_id)
        if not job or job['app_id'] != app_id:
            fail('Job not found for this project', 404)
        return job

    def git_identity(item):
        try:
            return repository_identity(item['path'])
        except GitBoundaryError as error:
            fail('Git access blocked: '+str(error),422)

    reverify_notice = 'Fingerprint algorithm upgraded to v2. Historical execution is preserved; rerun tests/build/independent review and request a new approval before relying on this evidence.'

    def job_view(job, *, with_response=False, with_journal=False):
        value = dict(job)
        owner=store.get('apps',value['app_id'])
        try:
            current_identity=repository_identity(owner['path']) if owner else None
        except GitBoundaryError:
            current_identity=None
        if not value.get('git_identity') or value.get('git_identity')!=current_identity:
            value['observed_dirty_files']=[]
            value['changes_before']=[]
            value['observed_git_diff']=''
            if not current_fingerprint(value.get('source_fingerprint')):
                value['changed_files']=[]
                value['diff']=''
            value['git_observation_notice']='Historical Git observations have no current verified project ownership and are hidden; raw history is preserved locally.'
        fingerprint = value.get('source_fingerprint')
        if fingerprint and not current_fingerprint(fingerprint):
            value['verification_invalid_reason'] = reverify_notice
            value['historical_verification_status'] = value.get('verification_status')
            value['verification_status'] = 'REVERIFY_REQUIRED'
        if with_response:
            task_id = value.get('hierarchy_task_id')
            task = store.get('hierarchy_tasks', task_id) if task_id and value.get('kind') == 'native' else None
            if task and (task.get('app_id') != value['app_id'] or
                         (task.get('job_id') != value['id'] and value.get('execution_owner') != 'project_native')):
                task = None
            journal = ()
            if (with_journal and 'response_messages' not in value and value.get('kind') in ('ai', 'review', 'orchestrate')
                    and not (value.get('kind') == 'review' and value.get('autonomy_run_id'))):
                journal = store.response_journal(value['app_id'], value['id'])
            value['user_response'] = response_view(value, lambda field: runner.clean(field, value['app_id']),
                                                  task, owner['path'] if owner else None, journal)
        # Persistence-only identity/dedup fields are not part of the response.
        value.pop('response_messages', None)
        value.pop('_response_problem', None)
        value.pop('recovered_by', None)
        value.pop('sensitive_environment', None)
        return value

    async def bounded_read_command(argv, cwd=None, timeout=12):
        process = await asyncio.create_subprocess_exec(*argv, cwd=cwd, env=safe_git_env(cwd,runner.environment()),
                                                       stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                                                       stderr=asyncio.subprocess.STDOUT, start_new_session=True)
        async def read():
            output = bytearray()
            while chunk := await process.stdout.read(16384):
                output.extend(chunk)
                if len(output) > 1024 * 1024:
                    fail('Read integration output exceeded 1 MiB', 422)
            return await process.wait(), output.decode(errors='replace')
        try:
            return await asyncio.wait_for(read(), timeout)
        except asyncio.TimeoutError:
            fail('Read integration timed out; no remote result was confirmed', 422)
        finally:
            await runner.kill(process)

    def github_url(url):
        if not isinstance(url, str) or not re.fullmatch(r'https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?/?', url):
            fail('Use a credential-free HTTPS GitHub repository URL', 422)
        return url

    def decorated(item):
        item = upgrade_settings(dict(item))
        history = sorted(store.items('jobs', item['id']), key=lambda j: j['created_at'], reverse=True)
        active = next((j for j in history if j['status'] in {'queued', 'running'}), None)
        item['active_job'] = active['id'] if active else None
        recent_failure = next((j for j in history if j['status'] in {'failed', 'blocked'}), None)
        item['recent_error'] = recent_failure.get('error') or f'{recent_failure["kind"]} exited {recent_failure.get("exit_code")}' if recent_failure else None
        review = next((j for j in history if j['kind'] in {'review', 'orchestrate'}), None)
        item['review_status'] = (job_view(review).get('verification_status') or review['status']) if review else None
        if review and job_view(review).get('verification_invalid_reason'):
            item['verification_notice'] = reverify_notice
        _, _, item['progress'] = roadmap(item['path'])
        owned_git=git_info(item['path'])
        item['branch'] = owned_git['branch']
        item['analysis']={**item.get('analysis',{}),'git':owned_git}
        if not owned_git['available']:
            item['git_notice']=owned_git['reason']
        item['autonomy'] = autonomy.summary(item['id'])
        item['thumbnail_url'] = f'/api/apps/{item["id"]}/thumbnail?environment={item["settings"]["thumbnail_environment"]}'
        item['environment_keys'] = list(json.loads(rows[0]['data'])) if (rows := store.query('SELECT data FROM environments WHERE app_id=?', (item['id'],))) else []
        item['approval_policy'] = policy_for(store, item)
        return runner.clean(item, item['id'])

    @app.get('/health')
    async def health():
        return {'status': 'ok'}

    @app.post('/api/auth/login')
    async def login(payload: Login, request: Request, response: Response):
        session = auth.login(payload.token, request.client.host if request.client else 'local')
        response.set_cookie(COOKIE, session, httponly=True, samesite='strict', max_age=43200, path='/')
        store.audit(None, 'auth.login', {'actor': 'local-operator'})
        return {'authenticated': True}

    @app.get('/api/auth/session')
    async def session():
        return {'authenticated': True}

    @app.post('/api/auth/logout')
    async def logout(request: Request, response: Response):
        auth.logout(request.cookies.get(COOKIE))
        response.delete_cookie(COOKIE, path='/')
        return {'authenticated': False}

    @app.get('/api/openapi.json')
    async def openapi():
        return app.openapi()

    @app.get('/api/runtime')
    async def runtime():
        return dict(backend_port=int(port), frontend_origin=frontend)

    @app.get('/api/system')
    async def system():
        memory = psutil.virtual_memory()
        gpus, gpu_reason = await gpu_sample()
        return dict(cpu_percent=psutil.cpu_percent(), memory_percent=memory.percent, memory_used=memory.used,
                    memory_total=memory.total, gpu=gpus, gpus=gpus, gpu_unavailable_reason=gpu_reason,
                    active_jobs=sum(j['status'] == 'running' for j in store.items('jobs')),
                    timestamp=now(), isolation='single local operator; sandboxed commands by default')

    @app.get('/api/system/approval-policy')
    async def global_approval_policy():
        return {'mode': store.global_approval_policy()}

    @app.patch('/api/system/approval-policy')
    async def update_global_approval_policy(payload: GlobalApprovalPolicy):
        if payload.mode != store.global_approval_policy():
            if any(runner.busy(item['id']) for item in store.items('apps')):
                fail('Wait for active or queued work to finish before changing the global approval policy', 409)
            store.set_global_approval_policy(payload.mode)
        return {'mode': store.global_approval_policy()}

    @app.get('/api/agents')
    async def agent_list():
        return agents()

    @app.get('/api/apps/{app_id}/metrics')
    async def hierarchy_metrics(app_id: str, group_by: str = 'project', since: str = None, until: str = None, mode: str = None, agent: str = None):
        get_app(app_id)
        return runner.clean(usage_ledger.collect(app_id=app_id, group_by=group_by, since=since, until=until, mode=mode, agent=agent), app_id)

    @app.get('/api/metrics')
    async def global_hierarchy_metrics(group_by: str = 'project', since: str = None, until: str = None, mode: str = None, agent: str = None):
        return runner.clean(usage_ledger.collect(group_by=group_by, since=since, until=until, mode=mode, agent=agent))

    @app.get('/api/apps/{app_id}/metrics/export')
    async def hierarchy_metrics_export(app_id: str, format: str = 'json', group_by: str = 'project', since: str = None, until: str = None, mode: str = None, agent: str = None):
        get_app(app_id)
        value = usage_ledger.export(app_id=app_id, format=format, group_by=group_by, since=since, until=until, mode=mode, agent=agent)
        return Response(value, media_type='text/csv' if format == 'csv' else 'application/json')

    @app.get('/api/metrics/export')
    async def global_hierarchy_metrics_export(format: str = 'json', group_by: str = 'project', since: str = None, until: str = None, mode: str = None, agent: str = None):
        value = usage_ledger.export(format=format, group_by=group_by, since=since, until=until, mode=mode, agent=agent)
        return Response(value, media_type='text/csv' if format == 'csv' else 'application/json')

    @app.get('/api/comparisons')
    async def comparison_list():
        return comparisons.list()

    @app.post('/api/comparisons')
    async def comparison_create(payload: dict):
        return comparisons.create(payload)

    @app.get('/api/comparisons/{comparison_id}')
    async def comparison_get(comparison_id: str):
        return comparisons.get(comparison_id)

    @app.post('/api/comparisons/{comparison_id}/run')
    async def comparison_run(comparison_id: str, payload: dict):
        return await comparisons.run(comparison_id, payload)

    @app.get('/api/comparisons/{comparison_id}/export')
    async def comparison_export(comparison_id: str, format: str = 'json'):
        return Response(comparisons.export(comparison_id, format=format), media_type='text/csv' if format == 'csv' else 'application/json')

    @app.get('/api/apps')
    async def apps():
        return [decorated(item) for item in sorted(store.items('apps'), key=lambda x: x['updated_at'], reverse=True)]

    @app.post('/api/apps', status_code=201)
    async def register_project(payload: Registration):
        item = register(store, payload.model_dump())
        await autonomy.request(item, {'mode':'incremental'}, trigger='registered')
        return decorated(item)

    @app.post('/api/apps/new', status_code=201)
    async def new_project(payload: NewProject):
        directory = store.directory / 'projects' / payload.slug
        directory.parent.mkdir(exist_ok=True)
        if directory.exists() or directory.is_symlink():
            fail('Project directory already exists; nothing was overwritten', 409)
        directory.mkdir()
        (directory / 'docs').mkdir()
        (directory / 'README.md').write_text(f'# {payload.name}\n\n{payload.description}\n')
        (directory / 'docs' / 'requirements.md').write_text(payload.requirements + f'\n\nPlatform: {payload.platform}\nRequested stack: {payload.stack}\n')
        (directory / 'AGENTS.md').write_text('# Project policy\nWork only inside this project. Never change global credentials/router, push, deploy or delete without explicit approval.\nPlanning and design require review before implementation. Report actual tests and unverified work.\n')
        (directory / 'ROADMAP.md').write_text('# Development roadmap\n- [ ] Requirements analysis\n- [ ] Architecture and design approval\n- [ ] Implementation\n- [ ] Automated tests\n- [ ] Independent QA\n- [ ] Release approval\n')
        code, output = git(directory, 'init')
        if code:
            fail('Git initialization failed; created draft is preserved for inspection', 422)
        item = register(store, dict(name=payload.name, path=str(directory), description=payload.description, kind='web'))
        store.audit(item['id'], 'project.new', {'slug': payload.slug, 'git_exit_code': code})
        runner.event(item['id'], 'project.created', {'status': 'draft', 'next': 'Run planning agent and review architecture; no implementation was auto-approved'})
        await autonomy.request(item, {'mode':'incremental'}, trigger='registered')
        return decorated(item)

    @app.get('/api/github/status')
    async def github_status():
        executable = shutil.which('gh')
        if not executable:
            return {'available': False, 'authenticated': False, 'detail': 'GitHub CLI is not installed'}
        process = await asyncio.create_subprocess_exec(executable, 'auth', 'status', stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
        try:
            code = await asyncio.wait_for(process.wait(), 8)
        except asyncio.TimeoutError:
            await runner.kill(process)
            return {'available': True, 'authenticated': False, 'detail': 'GitHub authentication check timed out'}
        return {'available': True, 'authenticated': code == 0, 'detail': 'Authenticated' if code == 0 else 'Not authenticated or network unavailable'}

    @app.get('/api/github/branches')
    async def github_branches(url: str):
        url = github_url(url)
        code, output = await bounded_read_command(['git','-c','core.hooksPath=/dev/null','-c','protocol.file.allow=never','ls-remote','--heads','--',url])
        if code:
            fail('GitHub branches could not be read (network/authentication/repository); no fake branches were supplied', 422)
        result = []
        for line in output.splitlines():
            values = line.split('\t', 1)
            if len(values) == 2 and values[1].startswith('refs/heads/'):
                result.append({'name':values[1][11:], 'commit':values[0], 'remote':True, 'current':False, 'upstream':None})
            if len(result) >= 1000:
                break
        return runner.clean(result)

    @app.post('/api/apps/github', status_code=201)
    async def github_register(payload: GithubProject):
        if not re.fullmatch(r'https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:\.git)?/?', payload.url):
            fail('Only credential-free https://github.com/owner/repository URLs are accepted', 422)
        if payload.branch and (payload.branch.startswith('-') or not re.fullmatch(r'[A-Za-z0-9_./-]{1,200}', payload.branch) or '..' in payload.branch):
            fail('Invalid branch', 422)
        target = store.directory / 'projects' / f'github-{uid()}'
        target.parent.mkdir(exist_ok=True)
        argv = ['git', '-c', 'core.hooksPath=/dev/null', '-c', 'protocol.file.allow=never', 'clone', '--no-recurse-submodules']
        if payload.branch:
            argv += ['--branch', payload.branch]
        argv += ['--', payload.url, str(target)]
        process = await asyncio.create_subprocess_exec(*argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
                                                       env={**runner.environment(), 'GIT_TERMINAL_PROMPT': '0'}, start_new_session=True)
        try:
            await asyncio.wait_for(process.communicate(), 120)
        except asyncio.TimeoutError:
            await runner.kill(process)
            fail('GitHub clone timed out. Partial directory is preserved; inspect before retrying.', 422)
        if process.returncode:
            fail('GitHub clone failed (authentication/network/repository). No registration was created.', 422)
        item = register(store, dict(name=payload.name, path=str(target), kind='web'))
        store.audit(item['id'], 'github.clone', {'url': payload.url, 'exit_code': process.returncode})
        await autonomy.request(item, {'mode':'incremental'}, trigger='registered')
        return decorated(item)

    @app.get('/api/apps/{app_id}')
    async def application(app_id: str):
        return decorated(get_app(app_id))

    @app.patch('/api/apps/{app_id}')
    async def update(app_id: str, payload: dict):
        session = runner.terminals.get(app_id)
        if session is not None and revokes_terminal(get_app(app_id), payload):
            return await update_project(app_id, payload, closing_terminal=session)
        with runner.claim(app_id):
            return await update_project(app_id, payload)

    async def update_project(app_id, payload, closing_terminal=None):
        item = get_app(app_id)
        allowed = {'name', 'description', 'favorite', 'archived', 'development_status', 'operations_status',
                   'settings', 'confirm_permissions', 'confirm_environment', 'environment'}
        if set(payload) - allowed:
            fail('Unknown or immutable project field', 422)
        for key in ('name', 'description', 'development_status', 'operations_status'):
            if key in payload:
                if not isinstance(payload[key], str) or len(payload[key]) > (4000 if key == 'description' else 120) or (key == 'name' and not payload[key].strip()):
                    fail('Invalid project text field', 422)
                item[key] = payload[key]
        for key in ('favorite', 'archived'):
            if key in payload:
                if not isinstance(payload[key], bool):
                    fail('Expected a boolean setting', 422)
                item[key] = payload[key]
        if 'settings' in payload:
            settings = payload['settings']
            if not isinstance(settings, dict) or set(settings) - set(item['settings']) - {'orchestration_opt_in'}:
                fail('Unknown execution setting', 422)
            merged = {**item['settings'], **settings}
            for key in ('dev_command', 'build_command', 'test_command', 'docker_build_command'):
                argv = merged[key]
                if not isinstance(argv, list) or len(argv) > 100 or any(not isinstance(a, str) or '\x00' in a or len(a) > 10000 for a in argv):
                    fail('Commands must be argv arrays, never shell strings', 422)
            profiles = merged['test_profiles']
            if not isinstance(profiles, dict) or set(profiles) - PROFILES:
                fail('Unknown test profile; use unit/integration/e2e/regression/static', 422)
            for argv in profiles.values():
                if not isinstance(argv, list) or len(argv) > 100 or any(not isinstance(a, str) or '\x00' in a or len(a) > 10000 for a in argv):
                    fail('Test profiles must be argv arrays', 422)
            required = merged['required_test_profiles']
            if not isinstance(required, list) or any(not isinstance(name, str) or name not in PROFILES or not profiles.get(name) for name in required) or len(required) != len(set(required)):
                fail('Required test profiles must be unique configured nonempty profiles', 422)
            overrides = merged['agent_overrides']
            known_roles = {role['name'] for role in agents(item['path'])}
            if not isinstance(overrides, dict) or set(overrides) - known_roles:
                fail('Overrides may target only real known project roles', 422)
            for override in overrides.values():
                if not isinstance(override, dict) or set(override) - {'model','reasoning','fallback_model'}:
                    fail('Unknown agent override field', 422)
                for key in ('model', 'fallback_model'):
                    value = override.get(key)
                    if value is not None and (not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._:/+-]{0,199}', value)):
                        fail('Model names must be bounded argv-safe identifiers', 422)
                if override.get('reasoning') is not None and override['reasoning'] not in {'minimal','low','medium','high','xhigh'}:
                    fail('Unsupported reasoning setting', 422)
            if overrides != item['settings'].get('agent_overrides', {}) and payload.get('confirm_permissions') is not True:
                fail('Explicit confirmation is required for project model/reasoning/fallback changes', 403)
            if merged['thumbnail_environment'] not in {'development','production'}:
                fail('Unknown gallery thumbnail environment', 422)
            perms = {**item['settings']['permissions'], **settings.get('permissions', {})}
            if set(perms) != set(PERMISSIONS) or any(not isinstance(v, bool) for v in perms.values()):
                fail('Unknown or invalid project permission', 422)
            if not isinstance(merged['approval_policy'], str) or merged['approval_policy'] not in PROJECT_APPROVAL_MODES:
                fail('Unsupported project approval policy', 422)
            mode = effective_approval_policy(store, {'settings': merged})
            newly_granted = {key for key, value in perms.items() if value and not item['settings']['permissions'].get(key)}
            increase = bool(newly_granted) if mode == OPERATION_APPROVAL else bool(newly_granted & {'terminal'})
            if merged['isolation'] not in {'sandbox', 'trusted'}:
                fail('isolation must be sandbox or trusted', 422)
            increase |= merged['isolation'] == 'trusted' and item['settings']['isolation'] != 'trusted'
            increase |= merged.get('allow_network') is True and not item['settings'].get('allow_network')
            if increase and payload.get('confirm_permissions') is not True:
                fail('Explicit confirm_permissions:true is required to grant execution/network/trusted-host permissions', 403)
            merged['permissions'] = perms
            for key, low, high in [('timeout_seconds', 1, 86400), ('memory_limit_mb', 64, 65536), ('max_processes', 1, 512)]:
                if not isinstance(merged[key], int) or isinstance(merged[key], bool) or not low <= merged[key] <= high:
                    fail(f'Invalid {key}', 422)
            if merged['port'] is not None and (not isinstance(merged['port'], int) or isinstance(merged['port'], bool) or not 1024 <= merged['port'] <= 65535):
                fail('Port must be 1024..65535 or null', 422)
            if not isinstance(merged.get('allow_network'), bool) or not isinstance(merged.get('orchestration_opt_in', False), bool):
                fail('Network/orchestration options must be booleans', 422)
            parts(merged['artifact_path'])
            for key in ('preview_url', 'production_url'):
                if merged[key] is not None and (not isinstance(merged[key], str) or len(merged[key]) > 2000 or urlsplit(merged[key]).scheme not in {'http', 'https'} or urlsplit(merged[key]).username or urlsplit(merged[key]).password):
                    fail('Preview/production URL must be credential-free HTTP(S)', 422)
            item['settings'] = merged
        if 'environment' in payload:
            if payload.get('confirm_environment') is not True and payload.get('confirm_permissions') is not True:
                fail('Explicit confirmation is required to replace stored project environment variables', 403)
            values = payload['environment']
            forbidden = {'PATH', 'HOME', 'USER', 'PYTHONPATH', 'PYTHONHOME', 'LD_PRELOAD', 'LD_LIBRARY_PATH', 'BASH_ENV', 'ENV', 'NODE_OPTIONS'}
            if not isinstance(values, dict) or len(values) > 100 or any(not re.fullmatch(r'[A-Z][A-Z0-9_]{0,100}', k) or k in forbidden or k.startswith('GIT_') or not isinstance(v, str) or len(v) > 20000 for k, v in values.items()):
                fail('Invalid write-only environment settings', 422)
            store.execute('INSERT INTO environments VALUES(?,?) ON CONFLICT(app_id) DO UPDATE SET data=excluded.data', (app_id, json.dumps(values)))
        item['updated_at'] = now()
        store.put('apps', item)
        store.audit(app_id, 'settings.update', {'fields': list(payload), 'permissions_confirmed': payload.get('confirm_permissions') is True})
        if closing_terminal is not None:
            await closing_terminal.close('permission_revoked')
        return decorated(item)

    @app.delete('/api/apps/{app_id}')
    @project_mutation
    async def unregister(app_id: str):
        item = get_app(app_id)
        if (await runner.preview(item))['status'] == 'running':
            fail('Stop the managed preview before unregistering', 409)
        if any(record['app_id'] == app_id and record['process'].returncode is None for record in runner.deployments.values()):
            fail('Stop managed deployments before unregistering', 409)
        store.execute('DELETE FROM apps WHERE id=?', (app_id,))
        store.audit(app_id, 'unregister', {'source_preserved': True})
        return {'unregistered': True, 'source_preserved': True}

    @app.get('/api/apps/{app_id}/analysis')
    async def analysis(app_id: str):
        item = get_app(app_id)
        return runner.clean(analyze(item['path']), app_id)

    @app.get('/api/apps/{app_id}/agents')
    async def project_agents(app_id: str):
        item = get_app(app_id)
        return hierarchy.roles(item)

    @app.get('/api/apps/{app_id}/orchestration')
    async def orchestration_view(app_id: str):
        return runner.clean(hierarchy.view(get_app(app_id)), app_id)

    @app.put('/api/apps/{app_id}/orchestration')
    async def orchestration_configure(app_id: str, payload: dict):
        return runner.clean(hierarchy.configure(get_app(app_id), payload), app_id)

    @app.post('/api/apps/{app_id}/orchestration/inspect')
    async def orchestration_inspect(app_id: str):
        return hierarchy.inspect(get_app(app_id))

    @app.post('/api/apps/{app_id}/orchestration/plan')
    async def orchestration_plan(app_id: str, payload: dict):
        return runner.clean(hierarchy.plan(get_app(app_id), payload), app_id)

    @app.get('/api/apps/{app_id}/orchestration/tasks')
    async def orchestration_tasks(app_id: str):
        get_app(app_id)
        return runner.clean(hierarchy.tasks(app_id), app_id)

    @app.post('/api/apps/{app_id}/orchestration/masters')
    async def orchestration_reserve_master(app_id: str, payload: dict):
        item = get_app(app_id)
        if payload.get('confirmed') is not True or set(payload) - {'goal', 'expected_paths', 'base_binding', 'confirmed'}:
            fail('Master reservation requires explicit confirmation and supported metadata fields', 422)
        if item['archived'] or not item['settings']['permissions'].get('edit'):
            fail('Active project with explicit edit permission is required for master metadata reservation', 403)
        return runner.clean(hierarchy.reserve_master(item, payload.get('goal'), payload.get('expected_paths'), payload.get('base_binding')), app_id)

    @app.post('/api/apps/{app_id}/orchestration/tasks')
    async def orchestration_submit(app_id: str, payload: dict):
        return runner.clean(hierarchy.submit(get_app(app_id), payload), app_id)

    @app.get('/api/apps/{app_id}/orchestration/tasks/{task_id}')
    async def orchestration_task(app_id: str, task_id: str):
        return runner.clean(hierarchy.task(get_app(app_id), task_id), app_id)

    @app.post('/api/apps/{app_id}/orchestration/tasks/{task_id}/{action}')
    async def orchestration_action(app_id: str, task_id: str, action: str):
        return runner.clean(await hierarchy.action(get_app(app_id), task_id, action), app_id)

    @app.get('/api/apps/{app_id}/overview')
    async def overview(app_id: str):
        item = get_app(app_id)
        docs, tasks, progress = roadmap(item['path'])
        legacy = None
        # Reuse the actual legacy CLI when the root is one of its managed workspaces.
        root = Path(item['path'])
        if root.parent == STUDIO / 'workspace' and (root / 'project.json').is_file():
            from .projects import command
            code, output = command([sys.executable, str(STUDIO / 'scripts' / 'studio.py'), 'status', root.name], STUDIO)
            legacy = {'command': f'python3 scripts/studio.py status {root.name}', 'exit_code': code, 'output': output}
        return runner.clean(dict(app=decorated(item), git=git_info(item['path']), roadmap=tasks, progress=progress,
                                 recent_jobs=[job_view(job) for job in sorted(store.items('jobs', app_id), key=lambda x: x['created_at'], reverse=True)[:8]],
                                 next_tasks=[t for t in tasks if not t['completed']], documents=docs, legacy_status=legacy, autonomy=autonomy.view(app_id), hierarchy=hierarchy.view(item)), app_id)

    @app.get('/api/apps/{app_id}/autonomy')
    async def autonomy_state(app_id: str):
        get_app(app_id)
        return autonomy.view(app_id)

    @app.patch('/api/apps/{app_id}/autonomy')
    @project_mutation
    async def autonomy_settings(app_id: str, payload: dict):
        return autonomy.settings(get_app(app_id), payload)

    @app.get('/api/apps/{app_id}/autonomy/analysis')
    async def autonomy_analysis(app_id: str):
        get_app(app_id)
        return autonomy.load(app_id)['analysis']

    @app.post('/api/apps/{app_id}/autonomy/analysis')
    async def autonomy_analyze(app_id: str, payload: dict):
        return await autonomy.request(get_app(app_id), payload)

    @app.get('/api/apps/{app_id}/autonomy/documents')
    async def autonomy_documents(app_id: str, version: int | None = None):
        get_app(app_id)
        return autonomy.documents(app_id, version)

    @app.get('/api/apps/{app_id}/autonomy/roadmap')
    async def autonomy_roadmap(app_id: str):
        get_app(app_id)
        return autonomy.load(app_id)['roadmap']

    @app.put('/api/apps/{app_id}/autonomy/roadmap')
    @project_mutation
    async def autonomy_edit_roadmap(app_id: str, payload: dict):
        return await autonomy.edit_plan(get_app(app_id), payload)

    @app.post('/api/apps/{app_id}/autonomy/start')
    @project_mutation
    async def autonomy_start(app_id: str, payload: dict):
        return autonomy.start(get_app(app_id), payload)

    @app.post('/api/apps/{app_id}/autonomy/pause')
    async def autonomy_pause(app_id: str):
        return await autonomy.control(get_app(app_id), 'pause', {})

    @app.post('/api/apps/{app_id}/autonomy/stop')
    async def autonomy_stop(app_id: str):
        return await autonomy.control(get_app(app_id), 'stop', {})

    @app.post('/api/apps/{app_id}/autonomy/resume')
    async def autonomy_resume(app_id: str, payload: dict):
        return await autonomy.control(get_app(app_id), 'resume', payload)

    @app.get('/api/apps/{app_id}/files')
    async def files(app_id: str, path: str = ''):
        return list_files(get_app(app_id)['path'], path)

    @app.get('/api/apps/{app_id}/file')
    async def read_file(app_id: str, path: str):
        item = get_app(app_id)
        value = read_bytes(item['path'], path)
        try:
            content = value.decode('utf-8')
        except UnicodeDecodeError:
            fail('Binary files are read-only and cannot be opened in the text editor', 415)
        if '\x00' in content:
            fail('Binary files cannot be opened in the text editor', 415)
        return {'path': path, 'content': content, 'etag': digest(value), 'readonly': not item['settings']['permissions']['edit'] or item['archived'] or runner.busy(app_id)}

    @app.put('/api/apps/{app_id}/file')
    @project_mutation
    async def save_file(app_id: str, payload: EditInput):
        item = get_app(app_id)
        require(item, 'edit')
        return apply_editor_write(item, payload.path, payload.content, payload.etag)

    def apply_editor_write(item, path, content, expected, restored_version=None):
        app_id = item['id']
        data = content.encode('utf-8')
        if len(data) > MAX_FILE:
            fail('File exceeds size limit', 413)
        file_versions.preserve(item, path, expected, data, required=restored_version is not None)
        etag = write_text(item['path'], path, content, expected)
        store.execute('INSERT INTO edits(app_id,path,etag,created_at) VALUES(?,?,?,?)', (app_id, path, etag, now()))
        detail = {'path': path, 'etag': etag}
        if restored_version is not None:
            detail['version_id'] = restored_version
        store.audit(app_id, 'file.restore' if restored_version is not None else 'file.save', detail)
        runner.event(app_id, 'file.restored' if restored_version is not None else 'file.saved', detail)
        return {'path': path, 'content': content, 'etag': etag, 'readonly': False}

    @app.get('/api/apps/{app_id}/file/history')
    async def file_history(app_id: str, path: str):
        get_app(app_id)
        parts(path)
        return store.query('SELECT path,etag,created_at FROM edits WHERE app_id=? AND path=? ORDER BY id DESC LIMIT 100', (app_id, path))

    @app.get('/api/apps/{app_id}/file/versions')
    async def file_version_list(app_id: str, path: str):
        return file_versions.list(get_app(app_id), path)

    @app.get('/api/apps/{app_id}/file/versions/{version_id}')
    async def file_version_detail(app_id: str, version_id: int, path: str):
        return file_versions.get(get_app(app_id), path, version_id)

    @app.post('/api/apps/{app_id}/file/restore')
    @project_mutation
    async def restore_file(app_id: str, payload: RestoreFileInput):
        item = get_app(app_id)
        require(item, 'edit')
        if not payload.confirmed:
            fail('Confirm the selected version before replacing the current file', 422)
        version = file_versions.get(item, payload.path, payload.version_id)
        return apply_editor_write(item, payload.path, version['content'], payload.etag, restored_version=payload.version_id)

    @app.get('/api/apps/{app_id}/search')
    async def search(app_id: str, q: str = ''):
        item = get_app(app_id)
        if len(q) < 2 or len(q) > 200:
            fail('Search must contain 2..200 characters', 422)
        result, todo, count = [], [''], 0
        while todo and count < 1000 and len(result) < 100:
            directory = todo.pop()
            for entry in list_files(item['path'], directory):
                if entry['type'] == 'directory':
                    todo.append(entry['path'])
                else:
                    count += 1
                    try:
                        content = read_bytes(item['path'], entry['path'], 200000).decode('utf-8')
                        for number, line in enumerate(content.splitlines(), 1):
                            if q.lower() in line.lower():
                                result.append(dict(path=entry['path'], line=number, text=runner.clean(line[:500], app_id)))
                                if len(result) >= 100:
                                    break
                    except (HTTPException, UnicodeDecodeError):
                        pass
        return result[:100]

    @app.get('/api/apps/{app_id}/git')
    async def git_status(app_id: str):
        return runner.clean(git_info(get_app(app_id)['path']), app_id)

    @app.get('/api/apps/{app_id}/git/branches')
    async def git_branches(app_id: str):
        item = get_app(app_id)
        identity=git_identity(item)
        code, output = await asyncio.to_thread(run_owned_git,item['path'],'for-each-ref','--format=%(refname:short)%09%(objectname:short)%09%(upstream:short)%09%(HEAD)','refs/heads','refs/remotes',expected=identity)
        if code:
            fail('Git branches are unavailable for this project', 422)
        result = []
        for line in output.splitlines()[:1000]:
            values = line.split('\t')
            if len(values) == 4:
                name, commit, upstream, current = values
                # for-each-ref gives short names; resolve namespace without guessing from slashes.
                result.append(dict(name=name, commit=commit, upstream=upstream or None, current=current.strip() == '*', remote=False))
        _, remote_output = await asyncio.to_thread(run_owned_git,item['path'],'for-each-ref','--format=%(refname:short)','refs/remotes',expected=identity)
        remote_names = set(remote_output.splitlines())
        for entry in result:
            entry['remote'] = entry['name'] in remote_names
        return runner.clean(result, app_id)

    @app.get('/api/apps/{app_id}/git/pulls')
    async def pull_requests(app_id: str):
        item = get_app(app_id)
        try:
            identity=repository_identity(item['path'])
        except GitBoundaryError as error:
            return {'available':False,'items':[],'error':'Git access blocked: '+str(error)}
        if not shutil.which('gh'):
            return {'available':False, 'items':[], 'error':'GitHub CLI is not installed'}
        code, remote = await asyncio.to_thread(run_owned_git,item['path'],'remote','get-url','origin',expected=identity)
        if code:
            return {'available':False,'items':[],'error':'Project has no origin remote'}
        value = remote.strip()
        ssh_match = re.fullmatch(r'git@github\.com:([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)', value)
        if ssh_match:
            value = 'https://github.com/' + ssh_match[1]
        try:
            github_url(value)
        except HTTPException:
            return {'available':False,'items':[],'error':'Origin must be a credential-free GitHub repository'}
        code, output = await bounded_read_command(['gh','pr','list','--repo',value,'--limit','30','--json','number,title,state,url,headRefName,baseRefName,updatedAt'])
        if code:
            return {'available':False,'items':[],'error':'PR read failed: GitHub authentication/network/repository unavailable'}
        try:
            rows = json.loads(output)
            if not isinstance(rows, list):
                raise ValueError()
            keys = {'number','title','state','url','headRefName','baseRefName','updatedAt'}
            items = [{key:entry.get(key) for key in keys} for entry in rows[:30] if isinstance(entry,dict)]
            return {'available':True,'items':runner.clean(items,app_id),'error':None}
        except ValueError:
            return {'available':False,'items':[],'error':'GitHub CLI returned an unsupported JSON response'}

    async def verified_source(item):
        fingerprint = await asyncio.to_thread(source_fingerprint, item)
        if not fingerprint:
            fail('BLOCKED: source contains links/special files or exceeds verification bounds', 422)
        return fingerprint

    def environment_approval_parameters(item, profile, keys):
        require(item, 'execute')
        if item['settings']['isolation'] != 'sandbox':
            fail('Stored credentials can be used only by an isolated Sandbox test', 403)
        profile = 'default' if profile is None else profile
        if not isinstance(profile, str) or profile not in PROFILES | {'default'}:
            fail('The credential approval must name a configured test profile', 422)
        if not configured_command(item['settings'], 'test', profile):
            fail('Configure the selected test command before requesting credentials', 422)
        if (not isinstance(keys, list) or not 1 <= len(keys) <= 100
                or any(not isinstance(key, str) or not re.fullmatch(r'[A-Z][A-Z0-9_]{0,100}', key) for key in keys)
                or len(set(keys)) != len(keys)):
            fail('Select one or more distinct stored environment variable names', 422)
        rows = store.query('SELECT data FROM environments WHERE app_id=?', (item['id'],))
        if not rows or not set(keys) <= json.loads(rows[0]['data']).keys():
            fail('One or more selected environment variables are unavailable', 409)
        return {'profile': profile, 'keys': sorted(keys)}

    def verify_environment_approval(item, row):
        try:
            expires = datetime.fromisoformat(row['expires_at'])
        except (KeyError, ValueError, TypeError):
            fail('Request a fresh credential-use approval', 409)
        if expires.tzinfo is None or expires <= datetime.now(timezone.utc):
            fail('Credential-use approval expired; request a new approval', 409)
        parameters = row['parameters']
        environment_approval_parameters(item, parameters.get('profile'), parameters.get('keys'))
        if (row.get('target_path') != item['path'] or row.get('execution_fingerprint') != runner.execution_fingerprint(item)
                or row.get('git_identity') != git_identity(item)):
            fail('Project test configuration, Git identity, or stored environment changed; request a new approval', 409)

    def public_approval(row):
        return {key: value for key, value in row.items() if key != 'execution_fingerprint'}

    async def approval(app_id, approval_id, action, parameters=None, *, consume=True):
        row = store.get('approvals', approval_id or '')
        if not row or row['app_id'] != app_id or row['action'] != action or row['status'] != 'approved':
            fail(f'An unused approval for {action} on this project is required', 403)
        if not current_fingerprint(row.get('source_fingerprint')):
            fail(reverify_notice, 409)
        item = get_app(app_id)
        if action.startswith('git:'):
            if not row.get('git_identity'):
                fail('This Git approval predates repository ownership binding; request a new approval',409)
            if row['git_identity']!=git_identity(item):
                fail('Git repository identity changed since approval; request a new exact approval',409)
        if row.get('parameters', {}) != (parameters or {}):
            fail('Approval arguments do not match the exact requested operation', 403)
        if action == ENVIRONMENT_APPROVAL:
            verify_environment_approval(item, row)
        if row.get('source_fingerprint') != await verified_source(item) or row.get('git_branch') != git_info(item['path'])['branch']:
            fail('Project source/branch changed since approval; request a new approval', 409)
        # Refresh after verification while still owning the project claim. A stale
        # pre-await dictionary is never enough authority to consume an approval.
        fresh = store.get('approvals', approval_id or '')
        if fresh != row:
            fail('Approval was consumed or changed during verification', 409)
        if action == ENVIRONMENT_APPROVAL:
            verify_environment_approval(get_app(app_id), fresh)
        if not consume:
            return fresh
        row = fresh
        row['status'] = 'consumed'
        row['consumed_at'] = now()
        store.put('approvals', row)
        return row

    async def approve_operation(item, approval_id, action, parameters=None):
        if approval_id or needs_operation_approval(store, item, action):
            await approval(item['id'], approval_id, action, parameters)

    @app.post('/api/apps/{app_id}/git')
    @project_mutation
    async def git_action(app_id: str, payload: dict):
        item = get_app(app_id)
        require(item, 'git_write')
        identity=git_identity(item)
        action = payload.get('action')
        if action not in {'branch', 'checkout', 'commit', 'pull', 'push'}:
            fail('Unsupported Git operation; force/reset/clean/merge are intentionally unavailable', 422)
        branch = payload.get('branch', '')
        if action in {'branch', 'checkout'}:
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_./-]{0,199}', branch) or '..' in branch or '@{' in branch or branch.endswith('/'):
                fail('Invalid branch name', 422)
            if runner.clean(branch, app_id) != branch:
                fail('Remove recognized credentials from the Git branch name', 422)
            if action == 'checkout' and git_info(item['path'])['changed_files']:
                fail('Commit or preserve existing changes before switching branches', 409)
            argv = ['branch', '--', branch] if action == 'branch' else ['switch', '--', branch]
        elif action == 'commit':
            message = payload.get('message', '').strip()
            if not message or len(message) > 4000:
                fail('A commit message is required', 422)
            if runner.clean(message, app_id) != message:
                fail('Remove recognized credentials from the Git commit message', 422)
            # No implicit git add: operator chooses stage using their existing tools/terminal.
            argv = ['commit', '-m', message]
        elif action == 'pull':
            if git_info(item['path'])['changed_files']:
                fail('Pull requires a clean working tree', 409)
            argv = ['pull', '--ff-only']
        else:
            argv = ['push']
        parameters = {'branch': branch} if action in {'branch', 'checkout'} else {'message': payload['message'].strip()} if action == 'commit' else {}
        await approve_operation(item, payload.get('approval_id'), f'git:{action}', parameters)
        if action in {'branch', 'checkout', 'commit'}:
            # Local operations must stay local even for a partial clone.
            argv = ['-c', 'protocol.allow=never', '-c', 'protocol.https.allow=never', *argv]
        try:
            code, output = await asyncio.to_thread(run_owned_git,item['path'],*argv,expected=identity,timeout=60)
        except GitBoundaryError as error:
            fail('Git access blocked: '+str(error),409)
        store.audit(app_id, f'git.{action}', {'exit_code': code, 'approval_id': payload.get('approval_id')})
        runner.event(app_id, 'git.result', {'action': action, 'exit_code': code, 'output': output})
        return {'action': action, 'exit_code': code, 'output': runner.clean(output, app_id), 'status': 'succeeded' if code == 0 else 'failed'}

    @app.get('/api/apps/{app_id}/jobs')
    async def jobs(app_id: str, view: str = 'full'):
        get_app(app_id)
        if view == 'history':
            return store.job_history(app_id)
        return [job_view(job, with_response=True) for job in sorted(store.items('jobs', app_id), key=lambda x: x['created_at'], reverse=True)]

    @app.get('/api/apps/{app_id}/tests/compare')
    async def compare_tests(app_id: str, left: str, right: str):
        records = [get_job(app_id, key) for key in (left, right)]
        if any(record['kind'] != 'test' for record in records):
            fail('Comparison requires two test jobs in this project', 422)
        keys = ('id','profile','status','exit_code','duration_seconds','command','output','created_at')
        a, b = [{key: record.get(key) for key in keys} for record in records]
        delta = b['duration_seconds'] - a['duration_seconds'] if a['duration_seconds'] is not None and b['duration_seconds'] is not None else None
        diff = ''.join(difflib.unified_diff((a['output'] or '').splitlines(keepends=True), (b['output'] or '').splitlines(keepends=True), fromfile=left, tofile=right))[-200000:]
        return {'left': a, 'right': b, 'changed': {key:a[key] != b[key] for key in ('status','exit_code','command','output')}, 'duration_delta_seconds': delta, 'output_diff': diff}

    @app.post('/api/apps/{app_id}/jobs', status_code=202)
    async def create_job(app_id: str, payload: JobInput):
        item = get_app(app_id)
        job_input = payload.model_dump(exclude={'attachments', 'environment_keys', 'approval_id'})
        if payload.approval_id is not None or payload.environment_keys is not None:
            if (payload.kind != 'test' or payload.agent is not None or payload.prompt is not None
                    or payload.attachments or payload.command is not None or payload.retry_of is not None
                    or payload.session_id is not None or payload.use_fallback):
                fail('Credential approvals apply only to a standalone configured test', 422)
            if not payload.approval_id or not payload.environment_keys:
                fail('A credential-use approval and exact environment key selection are required', 403)
            with runner.claim(app_id):
                item = get_app(app_id)
                parameters = environment_approval_parameters(item, payload.profile, payload.environment_keys)
                grant = await approval(app_id, payload.approval_id, ENVIRONMENT_APPROVAL, parameters, consume=False)
                scope = {key: grant[key] for key in ('execution_fingerprint', 'source_fingerprint', 'git_identity', 'expires_at')}
                scope['keys'] = parameters['keys']
                job = runner.submit(item, job_input, sensitive_environment=scope, environment_approval=grant)
                return {key: value for key, value in job.items() if key != 'sensitive_environment'}
        attachments = []
        if payload.attachments:
            validate_attachment_job(payload.kind, payload.retry_of)
            runner.require_job_permission(item, payload.kind)
            secrets = runner.secret_values(app_id)
            attachments = await asyncio.to_thread(prepare_attachments, payload.attachments, lambda value: redact(value, secrets))
            item = get_app(app_id)
        return runner.submit(item, job_input, attachments=attachments)

    @app.exception_handler(RequestValidationError)
    async def validate_request(request: Request, error: RequestValidationError):
        if request.scope.get('endpoint') is create_job:
            return JSONResponse({'detail': '작업 요청 또는 첨부 파일의 형식과 한도를 확인하세요.'}, 422)
        return await request_validation_exception_handler(request, error)

    @app.get('/api/apps/{app_id}/jobs/{job_id}')
    async def job(app_id: str, job_id: str):
        return job_view(get_job(app_id, job_id), with_response=True, with_journal=True)

    @app.post('/api/apps/{app_id}/jobs/{job_id}/cancel')
    async def cancel(app_id: str, job_id: str):
        return await runner.cancel(get_job(app_id, job_id))

    @app.post('/api/apps/{app_id}/jobs/{job_id}/recovery')
    async def link_job_recovery(app_id: str, job_id: str, payload: JobRecoveryInput):
        item = get_app(app_id)
        require(item, 'ai')
        if not payload.confirmed:
            fail('두 작업이 같은 업무인지 확인한 뒤 복구를 연결하세요.', 422)
        original = get_job(app_id, job_id)
        candidate = get_job(app_id, payload.recovered_by)
        result = recovery_between(original, candidate, item['path'], 'linked')
        if result is None:
            fail('같은 프로젝트의 실패 작업과 그 이후 정상 완료된 개발 작업만 연결할 수 있습니다.', 422)
        store.link_job_recovery(app_id, job_id, candidate['id'])
        return result

    @app.post('/api/apps/{app_id}/jobs/{job_id}/verification')
    @project_mutation
    async def verify(app_id: str, job_id: str, payload: dict):
        item = get_app(app_id)
        require(item, 'ai')
        record = get_job(app_id, job_id)
        if record['kind'] == 'analysis':
            fail('Project intake analysis is not code QA and cannot be attested',422)
        if (record['kind'] not in {'review', 'orchestrate'} and record.get('agent') != 'qa_reviewer') or record['status'] != 'succeeded':
            fail('Only a completed independent review can be attested', 422)
        if payload.get('confirmed') is not True or payload.get('status') not in {'PASS', 'FAIL'} or not isinstance(payload.get('evidence'), str) or len(payload['evidence'].strip()) < 10:
            fail('Explicit human review status and evidence are required', 422)
        if not current_fingerprint(record.get('source_fingerprint')):
            fail(reverify_notice, 409)
        fingerprint = await verified_source(item)
        if record.get('source_fingerprint') != fingerprint:
            fail('Source changed since independent review; run a new review', 409)
        review_start = record.get('review_source_fingerprint_start', record.get('source_fingerprint_start') if record['kind'] == 'review' else None)
        review_end = record.get('review_source_fingerprint', record.get('source_fingerprint') if record['kind'] == 'review' else None)
        if not review_start or review_start != review_end or review_end != fingerprint:
            fail('Source changed during review; run a new independent review', 409)
        record.update(verification_status=payload['status'], verification_evidence=runner.clean(payload['evidence'], app_id), verified_at=now(), verifier='local-operator-attestation')
        store.put('jobs', record)
        store.audit(app_id, 'review.attest', {'job_id': job_id, 'status': payload['status']})
        return record

    @app.get('/api/apps/{app_id}/events')
    async def events(app_id: str, request: Request, after: int = 0, view: str = 'raw'):
        get_app(app_id)
        if view not in {'raw', 'summary'}:
            fail('Unsupported event view', 422)
        cursor = max(after, 0)
        header_cursor = request.headers.get('last-event-id', '')
        if header_cursor.isdigit():
            cursor = max(cursor, int(header_cursor))
        async def stream():
            nonlocal cursor
            while not await request.is_disconnected():
                if not auth.valid(request.cookies.get(COOKIE)):
                    break
                rows = store.events(app_id, cursor)
                sent = False
                for row in rows:
                    cursor = row['id']
                    event = summary_event(row) if view == 'summary' else row
                    if event is not None:
                        yield f'id: {cursor}\ndata: {json.dumps(event)}\n\n'
                        sent = True
                if not sent:
                    yield ': heartbeat\n\n'
                await asyncio.sleep(.5)
        return StreamingResponse(stream(), media_type='text/event-stream', headers={'X-Accel-Buffering': 'no'})

    @app.get('/api/apps/{app_id}/logs/download')
    async def logs_download(app_id: str, job_id: str | None = None):
        get_app(app_id)
        headers = {'Content-Disposition': 'attachment; filename="studio-logs.jsonl"'}
        if job_id is not None:
            get_job(app_id, job_id)
            latest = store.job_events(app_id, job_id, newest=True, limit=1)
            through = latest[0]['id'] if latest else 0

            async def stream_job_logs():
                cursor = 0
                while cursor < through:
                    rows = store.job_events(app_id, job_id, after=cursor, through=through, limit=100)
                    if not rows:
                        break
                    cursor = rows[-1]['id']
                    yield ''.join(json.dumps(row) + '\n' for row in rows)

            return StreamingResponse(stream_job_logs(), media_type='text/plain', headers=headers)
        rows = store.events(app_id, 0, 10000)
        return Response('\n'.join(json.dumps(row) for row in rows), media_type='text/plain', headers=headers)

    @app.get('/api/apps/{app_id}/logs')
    async def logs(app_id: str, q: str = '', job_id: str | None = None):
        get_app(app_id)
        if len(q) > 200:
            fail('Query too long', 422)
        if job_id is not None:
            get_job(app_id, job_id)
            return store.job_events(app_id, job_id, newest=True, search=q)
        return [row for row in store.events(app_id, 0, 5000) if q.lower() in json.dumps(row).lower()][-500:]

    @app.get('/api/apps/{app_id}/usage')
    async def usage(app_id: str):
        get_app(app_id)
        records = store.items('jobs', app_id)
        completed = [j for j in records if j['status'] in TERMINAL]
        tokens = [valid_usage_report(j['usage']) for j in records if j.get('usage')]
        ledger = {}
        for record in records:
            phases = [phase for phase in record.get('phases', []) if phase.get('ai')]
            if not phases and record.get('usage'):
                phases = [{'agent':record.get('agent'), 'usage':record['usage'], 'usage_reports':[record['usage']]}]
            for phase in phases:
                name = phase.get('agent') or 'inherited'
                entry = ledger.setdefault(name, {'agent':name, 'runs':set(), 'total_phases':0, 'reported_phases':0, 'complete_phases':0, 'input_tokens':None,'output_tokens':None,'cached_input_tokens':None})
                entry['runs'].add(record['id'])
                entry['total_phases'] += 1
                known, complete, reported = phase_usage(phase)
                if reported:
                    entry['reported_phases'] += 1
                if complete:
                    entry['complete_phases'] += 1
                for key in TOKEN_FIELDS:
                    if key in known:
                        entry[key] = (entry[key] or 0) + known[key]
        per_agent = []
        for entry in ledger.values():
            entry['runs'] = len(entry['runs'])
            entry['usage_complete'] = entry['complete_phases'] == entry['total_phases'] and entry['total_phases'] > 0
            per_agent.append(entry)
        history = store.query('SELECT * FROM resources WHERE app_id=? ORDER BY id DESC LIMIT 180', (app_id,))
        live = {record['process'].pid for record in [*runner.previews.values(), *runner.deployments.values()] if record['app_id'] == app_id and record['process'].returncode is None}
        if (terminal_session := runner.terminals.get(app_id)) is not None and terminal_session.process.returncode is None:
            live.add(terminal_session.process.pid)
        live.update(proc.pid for key, proc in runner.processes.items() if proc.returncode is None and (job := store.get('jobs', key)) and job['app_id'] == app_id)
        current = {}
        for sample in history:
            if sample['process_id'] in live:
                current.setdefault(sample['process_id'], sample)
        resources = dict(current=list(current.values()), history=list(reversed(history)), peak_rss_bytes=max((sample['rss_bytes'] for sample in history), default=None))
        gpus, gpu_reason = await gpu_sample()
        return dict(runs=len(records), completed=len(completed), failed=sum(j['status'] in {'failed', 'blocked'} for j in completed),
                    failure_rate=sum(j['status'] in {'failed', 'blocked'} for j in completed) / len(completed) if completed else None,
                    duration_seconds=round(sum(j.get('duration_seconds', 0) for j in records), 3),
                    input_tokens=sum(t.get('input_tokens', 0) for t in tokens) if any('input_tokens' in t for t in tokens) else None,
                    output_tokens=sum(t.get('output_tokens', 0) for t in tokens) if any('output_tokens' in t for t in tokens) else None,
                    cached_input_tokens=sum(t.get('cached_input_tokens', 0) for t in tokens) if any('cached_input_tokens' in t for t in tokens) else None,
                    cost=None, cost_source='unavailable; subscription usage is not API billing',
                    retry_runs=sum(bool(j.get('retry_of')) for j in records), retry_rate=sum(bool(j.get('retry_of')) for j in records)/len(records) if records else None,
                    per_agent=per_agent, resources=resources, gpus=gpus, gpu_unavailable_reason=gpu_reason,
                    usage_complete=all(j.get('usage_complete', False) for j in records if j['kind'] in {'ai','review','orchestrate','analysis'}) if any(j['kind'] in {'ai','review','orchestrate'} for j in records) else False,
                    jobs=[dict(id=j['id'], agent=j.get('agent'), status=j['status'], usage=j.get('usage'), duration_seconds=j.get('duration_seconds')) for j in records], timestamp=now())

    @app.get('/api/apps/{app_id}/preview')
    async def preview_status(app_id: str):
        return await runner.preview(get_app(app_id))

    @app.post('/api/apps/{app_id}/preview/{action}')
    @project_mutation
    async def preview_action(app_id: str, action: str):
        item = get_app(app_id)
        if action not in {'start', 'stop', 'restart'}:
            fail('Unknown preview action', 422)
        if action in {'stop', 'restart'}:
            await runner.stop_preview(item)
        if action in {'start', 'restart'}:
            result = await runner.start_preview(item)
            # Best effort auto capture never changes server success; failures are persisted separately.
            runner.background_task(auto_thumbnail(app_id))
            return result
        return await runner.preview(item)

    async def capture(app_id, environment='development'):
        item = get_app(app_id)
        if environment != 'development':
            fail('Production capture requires a separate trusted URL adapter and is not yet supported', 422)
        preview = await runner.preview(item)
        if preview['status'] != 'running' or not preview['healthy']:
            fail('A healthy managed local preview is required', 409)
        directory = store.directory / 'thumbnails' / app_id
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / 'development.png'
        temporary = directory / 'capture.tmp.png'
        try:
            from playwright.async_api import async_playwright
            async with async_playwright() as playwright:
                browser = await playwright.chromium.launch(headless=True)
                context = await browser.new_context(viewport={'width': 1440, 'height': 900}, service_workers='block')
                # HTTP routes do not intercept WebSocket handshakes. Captures do
                # not need live sockets/HMR; block all before any page is created.
                async def block_websocket(socket):
                    await socket.close(code=1008, reason='Network connections are disabled during thumbnail capture')
                await context.route_web_socket('**/*', block_websocket)
                async def route_handler(route):
                    parsed = urlsplit(route.request.url)
                    if parsed.scheme in {'data', 'blob'} or (parsed.scheme == 'http' and parsed.hostname == '127.0.0.1' and parsed.port == preview['port']):
                        await route.continue_()
                    else:
                        await route.abort()
                await context.route('**/*', route_handler)
                page = await context.new_page()
                await page.goto(preview['url'], wait_until='domcontentloaded', timeout=15000)
                await page.screenshot(path=str(temporary))
                await browser.close()
            temporary.replace(target)
        except Exception as error:
            runner.event(app_id, 'thumbnail.failed', {'detail': type(error).__name__, 'last_good_preserved': target.exists()})
            fail('Thumbnail capture failed; last successful image is preserved. Check Playwright browser installation/sandbox.', 422)
        item = get_app(app_id)
        item['thumbnail_updated_at'] = now()
        store.put('apps', item)
        runner.event(app_id, 'thumbnail.captured', {'environment': environment})
        return {'thumbnail_url': f'/api/apps/{app_id}/thumbnail?v={digest(target.read_bytes())[:16]}', 'captured_at': now(), 'environment': environment}

    async def auto_thumbnail(app_id):
        for attempt in range(10):
            await asyncio.sleep(.5)
            try:
                item = get_app(app_id)
                if (await runner.preview(item))['healthy']:
                    await capture(app_id)
                    return
            except Exception:
                return

    @app.post('/api/apps/{app_id}/thumbnail')
    @project_mutation
    async def thumbnail_capture(app_id: str, payload: dict = {}):
        return await capture(app_id, payload.get('environment', 'development'))

    @app.post('/api/apps/{app_id}/thumbnail/upload')
    @project_mutation
    async def thumbnail_upload(app_id: str, request: Request, environment: str = 'development'):
        get_app(app_id)
        if environment not in {'development','production'}:
            fail('Unknown thumbnail environment', 422)
        if request.headers.get('content-type', '').split(';')[0] not in {'image/png', 'image/jpeg', 'image/webp'}:
            fail('Only PNG, JPEG and WebP images are supported', 415)
        value = await request.body()
        normalized, width, height = await asyncio.to_thread(normalize_image, value)
        target = store.directory / 'thumbnails' / app_id
        target.mkdir(parents=True, exist_ok=True)
        temporary = target / f'custom-{environment}.tmp.png'
        temporary.write_bytes(normalized)
        temporary.replace(target / f'custom-{environment}.png')
        store.audit(app_id, 'thumbnail.upload', {'bytes': len(normalized), 'environment':environment, 'width':width, 'height':height})
        return {'thumbnail_url': f'/api/apps/{app_id}/thumbnail?environment={environment}&v={digest(normalized)[:16]}', 'environment':environment,'width':width,'height':height}

    @app.get('/api/apps/{app_id}/thumbnail')
    async def thumbnail(app_id: str, environment: str | None = None):
        item = get_app(app_id)
        environment = environment or item['settings']['thumbnail_environment']
        if environment not in {'development','production'}:
            fail('Unknown thumbnail environment', 422)
        directory = store.directory / 'thumbnails' / app_id
        targets = [directory / f'custom-{environment}.png', directory / f'{environment}.png']
        if environment == 'development':
            targets = [targets[0], *directory.glob('custom.*'), targets[1]]
        for target in targets:
            if target.is_file():
                return FileResponse(target, headers={'Cache-Control': 'private, max-age=60', 'ETag': digest(target.read_bytes())})
        labels = {'web': 'WEB APPLICATION', 'cli': 'COMMAND LINE', 'backend': 'API SERVICE', 'llm': 'LOCAL MODEL', 'mobile': 'MOBILE APP', 'service': 'SERVICE'}
        label = labels.get(item['kind'], 'APPLICATION')
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="720" height="450" viewBox="0 0 720 450"><rect width="720" height="450" fill="#171c23"/><rect x="64" y="64" width="592" height="320" rx="10" fill="#202832" stroke="#35404b"/><circle cx="90" cy="88" r="4" fill="#85cdb0"/><path d="M64 110h592" stroke="#35404b"/><text x="100" y="215" fill="#85cdb0" font-family="monospace" font-size="40">{">_" if item["kind"] != "web" else "[ ]"}</text><text x="100" y="275" fill="#b2beca" font-family="monospace" font-size="18">{label}</text><text x="100" y="310" fill="#6d7c8c" font-family="monospace" font-size="13">Preview not captured</text></svg>'
        return Response(svg, media_type='image/svg+xml', headers={'Cache-Control': 'private, max-age=60'})

    @app.get('/api/apps/{app_id}/approvals')
    async def approvals(app_id: str):
        item = get_app(app_id)
        values = sorted(store.items('approvals', app_id), key=lambda x: x['created_at'], reverse=True)
        for value in values:
            if not current_fingerprint(value.get('source_fingerprint')):
                value['historical_status'] = value['status']
                value['status'] = 'invalidated'
                value['verification_invalid_reason'] = reverify_notice
            elif value['action'].startswith('git:') and not value.get('git_identity'):
                value['historical_status']=value['status']
                value['status']='invalidated'
                value['verification_invalid_reason']='Git approval predates repository ownership binding; request a new approval'
            elif value['action'] == ENVIRONMENT_APPROVAL and value['status'] in {'pending', 'approved'}:
                try:
                    verify_environment_approval(item, value)
                except HTTPException as error:
                    value['historical_status'] = value['status']
                    value['status'] = 'invalidated'
                    value['verification_invalid_reason'] = error.detail
        return [public_approval(value) for value in values]

    @app.post('/api/apps/{app_id}/approvals', status_code=201)
    @project_mutation
    async def request_approval(app_id: str, payload: dict):
        item = get_app(app_id)
        action = payload.get('action')
        if not isinstance(action, str) or action not in {'git:branch', 'git:checkout', 'git:commit', 'git:pull', 'git:push', 'deploy:local', 'rollback:local', ENVIRONMENT_APPROVAL}:
            fail('Unsupported approval action', 422)
        reason = payload.get('reason', '')
        if not isinstance(reason, str) or not 1 <= len(reason) <= 4000:
            fail('A reason describing the exact target/action is required', 422)
        parameters = payload.get('parameters', {})
        if action == ENVIRONMENT_APPROVAL:
            if not isinstance(parameters, dict) or set(parameters) != {'profile', 'keys'} or not isinstance(parameters['profile'], str):
                fail('Credential approval must specify the exact test profile and selected environment variable names', 422)
            parameters = environment_approval_parameters(item, parameters['profile'], parameters['keys'])
        else:
            expected = {'git:branch': {'branch'}, 'git:checkout': {'branch'}, 'git:commit': {'message'},
                        'rollback:local': {'deployment_id'}}.get(action, set())
            if not isinstance(parameters, dict) or set(parameters) != expected or any(not isinstance(v, str) or not 1 <= len(v) <= 4000 for v in parameters.values()):
                fail(f'Approval parameters must bind the exact operation fields: {sorted(expected)}', 422)
            if action.startswith('git:') and runner.clean(parameters, app_id) != parameters:
                fail('Remove recognized credentials from Git request arguments', 422)
        record = dict(id=uid(), app_id=app_id, action=action, reason=runner.clean(reason, app_id), status='pending', created_at=now(),
                      target_path=item['path'], source_fingerprint=await verified_source(item), git_branch=git_info(item['path'])['branch'], parameters=parameters)
        if action.startswith('git:'):
            record['git_identity']=git_identity(item)
        if action == ENVIRONMENT_APPROVAL:
            record.update(expires_at=(datetime.now(timezone.utc) + timedelta(minutes=30)).isoformat(),
                          execution_fingerprint=runner.execution_fingerprint(item), git_identity=git_identity(item))
        store.put('approvals', record)
        store.audit(app_id, 'approval.request', {'id': record['id'], 'action': action})
        return public_approval(record)

    @app.post('/api/apps/{app_id}/approvals/{approval_id}/approve')
    @project_mutation
    async def approve(app_id: str, approval_id: str, payload: dict):
        item = get_app(app_id)
        record = store.get('approvals', approval_id)
        if not record or record['app_id'] != app_id:
            fail('Approval not found for this project', 404)
        if record['status'] != 'pending' or payload.get('confirmed') is not True:
            fail('Pending approval and explicit confirmed:true are required', 409)
        if not current_fingerprint(record.get('source_fingerprint')):
            fail(reverify_notice, 409)
        if record['action'].startswith('git:') and (not record.get('git_identity') or record['git_identity']!=git_identity(item)):
            fail('Git repository identity is missing or changed; request a new exact approval',409)
        if record['action'] == ENVIRONMENT_APPROVAL:
            verify_environment_approval(item, record)
        if record['source_fingerprint'] != await verified_source(item):
            fail('Source changed since this approval was requested', 409)
        record.update(status='approved', approved_at=now())
        store.put('approvals', record)
        store.audit(app_id, 'approval.grant', {'id': approval_id, 'action': record['action']})
        return public_approval(record)

    @app.get('/api/apps/{app_id}/deployments')
    async def deployments(app_id: str):
        item = get_app(app_id)
        records = sorted(store.items('deployments', app_id), key=lambda x: x['created_at'], reverse=True)
        for record in records:
            current = await runner.deployment_status(item, record['id'])
            record.update(last_known_healthy=record.get('last_known_healthy', record.get('healthy', False)),
                          healthy=current['healthy'], runtime_status=current['runtime_status'], pid=current['pid'], health_checked_at=current['health_checked_at'])
            if current['url']:
                record['url'] = current['url']
        return records

    @app.post('/api/apps/{app_id}/deployments/{deployment_id}/stop')
    @project_mutation
    async def stop_deployment(app_id: str, deployment_id: str):
        item = get_app(app_id)
        require(item, 'deploy')
        record = store.get('deployments', deployment_id)
        if not record or record['app_id'] != app_id:
            fail('Deployment not found for this project', 404)
        current = await runner.stop_deployment(item, deployment_id)
        record.update(status='stopped', last_known_healthy=record.get('healthy', False), healthy=False, pid=None,
                      runtime_status='stopped', health_checked_at=current['health_checked_at'])
        store.put('deployments', record)
        return record

    async def deployment_checks(item):
        records = store.items('jobs', item['id'])
        fingerprint = await verified_source(item)
        if not fingerprint:
            fail('Cannot bound source fingerprint; deployment verification is BLOCKED', 422)
        selected = {}
        for kind in (('build', 'review') if item['settings'].get('required_test_profiles') else ('test', 'build', 'review')):
            matches = []
            for job in records:
                if (job['status'] != 'succeeded' or job.get('sensitive_environment')
                        or job.get('source_fingerprint') != fingerprint or job.get('execution_fingerprint') != runner.execution_fingerprint(item)):
                    continue
                if kind == 'review':
                    if job['kind'] != 'analysis' and (job['kind'] in {'review', 'orchestrate'} or job.get('agent') == 'qa_reviewer') and job.get('review_source_fingerprint_start', job.get('source_fingerprint_start') if job['kind'] == 'review' else None) == fingerprint and job.get('review_source_fingerprint', job.get('source_fingerprint') if job['kind'] == 'review' else None) == fingerprint:
                        matches.append(job)
                elif kind == 'test' and job['kind'] == 'orchestrate':
                    if any(p.get('name') == 'test' and p.get('profile') in {None,'default'} and p.get('status') == 'succeeded' and p.get('exit_code') == 0 and p.get('source_fingerprint_start') == fingerprint and p.get('source_fingerprint') == fingerprint for p in job.get('phases', [])):
                        matches.append(job)
                elif job['kind'] == kind and job.get('source_fingerprint_start') == fingerprint and job.get('profile') in {None, 'default'}:
                    matches.append(job)
            if not matches:
                if any(not current_fingerprint(job.get('source_fingerprint')) for job in records if job['kind'] == kind and job.get('source_fingerprint')):
                    fail(reverify_notice, 409)
                fail(f'A successful {kind} job for this exact source is required before deployment', 409)
            record = max(matches, key=lambda j: j['created_at'])
            if kind == 'review' and record.get('verification_status') != 'PASS':
                fail('Independent review findings must be explicitly attested PASS by the operator', 409)
            selected[kind] = record['id']
        for profile in item['settings'].get('required_test_profiles', []):
            matches = []
            for job in records:
                if (job['status'] != 'succeeded' or job.get('sensitive_environment')
                        or job.get('source_fingerprint') != fingerprint or job.get('execution_fingerprint') != runner.execution_fingerprint(item)):
                    continue
                standalone = job['kind'] == 'test' and job.get('profile') == profile and job.get('source_fingerprint_start') == fingerprint
                orchestrated = job['kind'] == 'orchestrate' and any(phase.get('name') == 'test' and phase.get('profile') == profile
                              and phase.get('status') == 'succeeded' and phase.get('exit_code') == 0
                              and phase.get('source_fingerprint_start') == fingerprint and phase.get('source_fingerprint') == fingerprint
                              for phase in job.get('phases', []))
                if standalone or orchestrated:
                    matches.append(job)
            if not matches:
                fail(f'Required test profile {profile} has not passed for this exact source/configuration', 409)
            selected['test:' + profile] = max(matches, key=lambda j:j['created_at'])['id']
        build = store.get('jobs', selected['build'])
        if not build.get('artifact_fingerprint') or build['artifact_fingerprint'] != await asyncio.to_thread(artifact_fingerprint, item):
            fail('Build artifact changed or is unavailable; rebuild before deployment', 409)
        return selected

    def safe_artifact_entries(item, root, relative=''):
        rows = store.query('SELECT data FROM environments WHERE app_id=?', (item['id'],))
        environment = json.loads(rows[0]['data']) if rows else {}
        project_credentials = [value for key, value in environment.items() if
                               re.search(r'KEY|TOKEN|PASSWORD|PASSWD|SECRET|CREDENTIAL|PRIVATE|DATABASE_URL|DB_URL|DSN', key)]
        known = tuple(value.encode(errors='replace') for value in [*runner.secret_values(), *project_credentials]
                      if isinstance(value, str) and len(value) >= 6)
        for path, value in bounded_tree(root, relative, reject_private=True):
            if any(secret in value for secret in known):
                fail('A local deployment artifact contains a configured credential. Remove it and rebuild.', 403)
            yield path, value

    def copy_artifact(item, target):
        relative = item['settings']['artifact_path']
        target.mkdir()
        has_index = False
        result = fingerprint_hasher()
        for path, value in safe_artifact_entries(item, item['path'], relative):
            fingerprint_entry(result, path, value)
            local = Path(path).relative_to(relative)
            has_index |= str(local) == 'index.html'
            destination = target / local
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(value)
        if not has_index:
            fail('Local deployment adapter requires a static artifact with index.html', 422)
        return FINGERPRINT_VERSION + result.hexdigest()

    def verify_rollback_artifact(item, target):
        has_index = False
        for path, _ in safe_artifact_entries(item, target):
            has_index |= path == 'index.html'
        if not has_index:
            fail('Local rollback snapshot does not contain a static index.html', 422)

    @app.post('/api/apps/{app_id}/deployments', status_code=201)
    @project_mutation
    async def deploy(app_id: str, payload: dict):
        item = get_app(app_id)
        require(item, 'deploy')
        require(item, 'execute')
        if payload.get('environment') != 'local':
            fail('Only the isolated local static-artifact adapter is implemented. Remote/production deployment is BLOCKED.', 422)
        checks = await deployment_checks(item)
        await approve_operation(item, payload.get('approval_id'), 'deploy:local')
        record = dict(id=uid(), app_id=app_id, environment='local', version=uid()[:8], status='deploying', created_at=now(),
                      source_job_id=checks['build'], verification_jobs=checks, previous_id=None, url=None, healthy=False, error=None)
        target = store.directory / 'deployments' / app_id / record['version']
        record['artifact_path'] = str(target)
        store.put('deployments', record)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            copied = await asyncio.to_thread(copy_artifact, item, target)
            if copied != store.get('jobs', checks['build']).get('artifact_fingerprint'):
                fail('Artifact changed while copying; deployment is BLOCKED', 409)
            previous = [d for d in store.items('deployments', app_id) if d['status'] == 'active']
            if previous:
                record['previous_id'] = max(previous, key=lambda d: d['created_at'])['id']
            current = await runner.start_preview(item, argv=['/usr/bin/python3', '-m', 'http.server', '{port}', '--bind', '127.0.0.1'], cwd=target, deployment_id=record['id'])
            for _ in range(20):
                if current['healthy']:
                    break
                await asyncio.sleep(.1)
                current = await runner.deployment_status(item, record['id'])
            record.update(url=current['url'], healthy=current['healthy'], last_known_healthy=current['healthy'], pid=current['pid'], runtime_status=current['runtime_status'], health_checked_at=current['health_checked_at'], status='active' if current['healthy'] else 'failed')
            for old in previous if current['healthy'] else []:
                await runner.stop_deployment(item, old['id'])
                old['status'] = 'superseded'
                old['last_known_healthy'] = old.get('healthy', False)
                old['healthy'] = False
                store.put('deployments', old)
            item.update(last_deployed_at=now(), operations_status='local' if current['healthy'] else 'error')
            store.put('apps', item)
        except Exception as error:
            record.update(status='failed', error=runner.clean(getattr(error, 'detail', str(error)), app_id))
        finally:
            store.put('deployments', record)
            store.audit(app_id, 'deploy.local', {'deployment_id': record['id'], 'status': record['status'], 'approval_id': payload.get('approval_id')})
            runner.event(app_id, 'deployment.result', record)
        return record

    @app.post('/api/apps/{app_id}/deployments/{deployment_id}/rollback')
    @project_mutation
    async def rollback(app_id: str, deployment_id: str, payload: dict):
        item = get_app(app_id)
        require(item, 'deploy')
        require(item, 'execute')
        record = store.get('deployments', deployment_id)
        if not record or record['app_id'] != app_id or record['status'] not in {'active', 'superseded', 'interrupted', 'stopped'}:
            fail('No successful deployment snapshot found for this project', 404)
        target = Path(record['artifact_path'])
        expected_parent = store.directory / 'deployments' / app_id
        if target.parent != expected_parent or not target.is_dir() or target.is_symlink():
            fail('Deployment snapshot is unavailable', 409)
        await asyncio.to_thread(verify_rollback_artifact, item, target)
        await approve_operation(item, payload.get('approval_id'), 'rollback:local', {'deployment_id': deployment_id})
        await runner.stop_deployment(item, record['id'])
        current = await runner.start_preview(item, argv=['/usr/bin/python3', '-m', 'http.server', '{port}', '--bind', '127.0.0.1'], cwd=target, deployment_id=record['id'])
        for _ in range(20):
            if current['healthy']:
                break
            await asyncio.sleep(.1)
            current = await runner.deployment_status(item, record['id'])
        if current['healthy']:
            for old in store.items('deployments', app_id):
                if old['id'] != record['id'] and old['status'] == 'active':
                    await runner.stop_deployment(item, old['id'])
                    old['status'] = 'superseded'
                    old['last_known_healthy'] = old.get('healthy', False)
                    old['healthy'] = False
                    store.put('deployments', old)
        record.update(url=current['url'], healthy=current['healthy'], last_known_healthy=current['healthy'], runtime_status=current['runtime_status'], pid=current['pid'], health_checked_at=current['health_checked_at'], status='active' if current['healthy'] else 'failed', rollback_at=now())
        store.put('deployments', record)
        store.audit(app_id, 'rollback.local', {'deployment_id': record['id'], 'healthy': current['healthy']})
        runner.event(app_id, 'deployment.rollback', record)
        return record

    @app.get('/api/apps/{app_id}/audit')
    async def audit_log(app_id: str):
        get_app(app_id)
        return store.query('SELECT operation,data,created_at FROM audits WHERE app_id=? ORDER BY created_at DESC LIMIT 200', (app_id,))

    @app.websocket('/api/apps/{app_id}/terminal')
    async def terminal(websocket: WebSocket, app_id: str):
        cookie = websocket.cookies.get(COOKIE)
        if not host_allowed(websocket.headers.get('host', '')) or websocket.headers.get('origin') not in allowed_origins or not auth.valid(cookie):
            await websocket.close(code=4403)
            return
        try:
            item = get_app(app_id)
            require(item, 'terminal')
            require(item, 'execute')
            owner = digest(cookie)
            session = runner.terminals.get(app_id)
            if session is None:
                if websocket.query_params.get('resume') == 'true':
                    fail('Terminal reconnect window elapsed', 409)
                session = await TerminalSession.open(runner, item, owner)
            await session.serve(websocket, owner)
        except HTTPException as error:
            await websocket.close(code=4409 if error.status_code == 409 else 4403)
        except OSError:
            await websocket.close(code=1011)

    @app.delete('/api/apps/{app_id}/terminal')
    async def stop_terminal(request: Request, app_id: str):
        session = runner.terminals.get(app_id)
        if session is None:
            return {'terminated': False}
        if session.owner != digest(request.cookies.get(COOKIE)):
            fail('Terminal belongs to another authentication session', 403)
        await session.close('operator_close')
        return {'terminated': True}

    return app


app = create_app()
