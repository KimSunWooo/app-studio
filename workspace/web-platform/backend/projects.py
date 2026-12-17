import hashlib
import json
import os
import re
import stat
import subprocess
import tomllib
from pathlib import Path

from fastapi import HTTPException

from .security import TreeVerificationError, bounded_tree, fail, parts, read_bytes, redact, sensitive
from .store import now, uid
from .git_boundary import GitBoundaryError, initialize_git, repository_identity, run_owned_git

PLATFORM = Path(__file__).resolve().parents[1]
STUDIO = PLATFORM.parents[1]
ROLE_DIR = STUDIO / '.codex' / 'agents'
PERMISSIONS = ('edit', 'execute', 'ai', 'terminal', 'git_write', 'deploy')


def command(argv, cwd, timeout=10):
    try:
        result = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL,
                                env={**os.environ, 'GIT_TERMINAL_PROMPT': '0', 'GIT_PAGER': 'cat'}, errors='replace')
        return result.returncode, redact((result.stdout + result.stderr)[-150000:])
    except (OSError, subprocess.TimeoutExpired) as error:
        return 124, str(type(error).__name__)


def git(root, *argv):
    try:
        code, output = initialize_git(root) if argv == ('init',) else run_owned_git(root,*argv)
        return code,redact(output)
    except GitBoundaryError as error:
        return 128,'Git access blocked: '+str(error)


def unavailable_git(reason):
    return dict(branch=None,status='',changed_files=[],log=[],remotes=[],diff='',conflicts=[],available=False,
                blocked=True,reason=reason,detail=reason,repository_identity=None)


def git_info(root):
    try:
        identity = repository_identity(root)
        def owned(*arguments):
            code, output = run_owned_git(root,*arguments,expected=identity)
            return code,redact(output)
        code, status = owned('status', '--short')
        if code:
            return unavailable_git('Owned Git status is unavailable or repository ownership changed')
        _, branch = owned('branch', '--show-current')
        _, history = owned('log', '-15', '--format=%H%x09%h%x09%s%x09%cI')
        _, remotes = owned('remote', '-v')
        flags = ('diff', '--no-ext-diff', '--no-textconv')
        paths = ('--', '.', ':!.env*', ':!*.key', ':!*.pem', ':!credentials.json', ':!auth.json')
        code, diff = owned(*flags, 'HEAD', *paths)
        if code:
            branch_ref = f'refs/heads/{branch.strip()}'
            if branch.strip() and not any('\t' in line for line in history.splitlines()) and owned('show-ref', '--verify', '--quiet', branch_ref)[0] == 1:
                staged_code, staged = owned(*flags, '--cached', *paths)
                unstaged_code, unstaged = owned(*flags, *paths)
                diff = (staged if staged_code == 0 else '') + (unstaged if unstaged_code == 0 else '')
            else:
                diff = ''
        lines = status.splitlines()
        changes = [line[3:] for line in lines if len(line) >= 4]
        return dict(branch=branch.strip() or None, status=status, changed_files=changes,
                    log=[dict(hash=p[0], short=p[1], message=p[2], time=p[3]) for line in history.splitlines() if len(p := line.split('\t', 3)) == 4],
                    remotes=remotes.splitlines(), diff=diff,
                    conflicts=[line[3:] for line in lines if line[:2] in {'UU', 'AA', 'DD', 'AU', 'UA', 'DU', 'UD'}], available=True,
                    blocked=False,reason=None,detail=None,repository_identity=identity)
    except GitBoundaryError as error:
        return unavailable_git(str(error))


def text(root, name):
    try:
        return read_bytes(root, name).decode('utf-8')
    except Exception:
        return None


def analyze(root, *, skip_paths=()):
    root = Path(root)
    def included(name):
        return not any(name == path or name.startswith(path + '/') for path in skip_paths)
    def observed_text(name):
        return text(root, name) if included(name) else None
    found = dict(stack=[], dev_command=[], build_command=[], test_command=[], port=None,
                 policies=[], roadmaps=[], agents=[], unknown=[], evidence=[])
    package = observed_text('package.json')
    if package:
        try:
            data = json.loads(package)
            deps = {**data.get('dependencies', {}), **data.get('devDependencies', {})}
            for name in ('next', 'react', 'vue', 'vite', 'typescript', 'express'):
                if name in deps:
                    found['stack'].append(name)
            for role, script in (('dev_command', 'dev'), ('build_command', 'build'), ('test_command', 'test')):
                if script in data.get('scripts', {}):
                    found[role] = ['npm', 'run', script]
            found['evidence'].append('package.json scripts/dependencies (discovered, not executed)')
        except (ValueError, AttributeError):
            found['unknown'].append('Invalid package.json')
    pyproject = observed_text('pyproject.toml')
    requirements = observed_text('requirements.txt')
    if pyproject or requirements:
        found['stack'].append('Python')
        if any('fastapi' in (item or '').lower() for item in (pyproject, requirements)):
            found['stack'].append('FastAPI')
        if (included('tests') and (root / 'tests').is_dir()) or (pyproject and '[tool.pytest' in pyproject):
            found['test_command'] = ['python3', '-m', 'pytest']
            found['evidence'].append('tests directory/pytest configuration (command suggested, not executed)')
    for marker, label in [('pom.xml', 'Java/Maven'), ('build.gradle', 'Java/Gradle'), ('Cargo.toml', 'Rust'), ('go.mod', 'Go'), ('Dockerfile', 'Docker')]:
        if included(marker) and (root / marker).is_file() and not (root / marker).is_symlink():
            found['stack'].append(label)
    maven = observed_text('pom.xml')
    gradle = observed_text('build.gradle') or observed_text('build.gradle.kts')
    if maven and ('spring-boot' in maven or 'springframework.boot' in maven):
        found['stack'].append('Spring Boot')
        found['dev_command'] = ['mvn', 'spring-boot:run', '-Dspring-boot.run.arguments=--server.address={host} --server.port={port}']
        found['build_command'] = ['mvn', '-DskipTests', 'package']
        found['test_command'] = ['mvn', 'test']
        found['evidence'].append('pom.xml Spring Boot marker; Maven commands suggested only, never executed during analysis')
    elif gradle and ('org.springframework.boot' in gradle or 'spring-boot' in gradle):
        found['stack'].append('Spring Boot')
        found['dev_command'] = ['gradle', 'bootRun', '--args=--server.address={host} --server.port={port}']
        found['build_command'] = ['gradle', 'build', '-x', 'test']
        found['test_command'] = ['gradle', 'test']
        found['evidence'].append('Gradle Spring Boot marker; commands suggested only, never executed during analysis')
    for name in ('AGENTS.md', 'README.md', 'STATE.md'):
        if observed_text(name) is not None:
            found['policies'].append(name)
    for name in ('ROADMAP.md', 'docs/ROADMAP.md', 'docs/roadmap.md'):
        if observed_text(name) is not None:
            found['roadmaps'].append(name)
    role_dir = root / '.codex' / 'agents'
    if role_dir.is_dir() and not role_dir.is_symlink() and not (root / '.codex').is_symlink():
        found['agents'] = [p.stem for p in role_dir.glob('*.toml') if not p.is_symlink() and included(p.relative_to(root).as_posix())]
    for key in ('dev_command', 'build_command', 'test_command', 'port'):
        if not found[key]:
            found['unknown'].append(key)
    found['git'] = git_info(root)
    return found


def defaults(analysis):
    return dict(dev_command=analysis['dev_command'], build_command=analysis['build_command'], test_command=analysis['test_command'],
                port=analysis['port'], preview_url=None, production_url=None,
                permissions={key: False for key in PERMISSIONS}, timeout_seconds=900,
                isolation='sandbox', allow_network=False, artifact_path='dist', max_processes=128,
                memory_limit_mb=2048, test_profiles={}, required_test_profiles=[], docker_build_command=[],
                agent_overrides={}, thumbnail_environment='development', approval_policy='inherit')


def upgrade_settings(item):
    item['settings'] = {**defaults(item.get('analysis', {'dev_command': [], 'build_command': [], 'test_command': [], 'port': None})), **item['settings']}
    return item


def canonical_root(value):
    raw = Path(str(value)).expanduser().absolute()
    if not raw.is_dir():
        fail('Project directory does not exist', 422)
    # Reject links at every root segment; canonical containment cannot protect a root switched later.
    for parent in [raw, *raw.parents]:
        if parent.is_symlink():
            fail('Project root may not contain symbolic links', 403)
    root = raw.resolve()
    forbidden = {Path('/'), Path.home(), STUDIO, PLATFORM, PLATFORM / 'data', Path('/tmp'), Path('/home'), Path('/usr'), Path('/var'), Path('/etc'), Path('/proc'), Path('/sys'), Path('/dev'), Path('/run'), Path('/root')}
    if root in forbidden or any(name in {'.ssh', '.aws', '.codex', '.gnupg'} for name in root.parts):
        fail('This system or control-plane directory cannot be registered', 403)
    return root


def register(store, value):
    root = canonical_root(value['path'])
    for existing in store.items('apps'):
        old = Path(existing['path'])
        if root == old or root in old.parents or old in root.parents:
            fail('Project roots must be distinct and may not overlap an existing registration', 409)
    analysis = analyze(root)
    item = dict(id=uid(), name=value['name'].strip(), path=str(root), description=value.get('description', ''),
                kind=value.get('kind', 'web'), stack=analysis['stack'], favorite=False, archived=False,
                development_status='unconfirmed', operations_status='unknown', branch=analysis['git']['branch'],
                updated_at=now(), created_at=now(), last_deployed_at=None, active_job=None, progress=None,
                thumbnail_url=None, settings=defaults(analysis), analysis=analysis)
    store.put('apps', item)
    store.audit(item['id'], 'register', {'source': 'local', 'path': str(root)})
    return item


def roadmap(root):
    documents, tasks = [], []
    for name in ('ROADMAP.md', 'docs/ROADMAP.md', 'docs/roadmap.md', 'STATE.md'):
        content = text(root, name)
        if content is not None:
            documents.append(dict(path=name, content=content))
            for line in content.splitlines():
                match = re.match(r'\s*[-*]\s+\[([ xX])\]\s+(.+)', line)
                if match:
                    tasks.append(dict(title=match[2], completed=match[1].lower() == 'x', source=name))
    progress = round(sum(t['completed'] for t in tasks) * 100 / len(tasks)) if tasks else None
    return documents, tasks, progress


def agents(project_root=None, overrides=None):
    result = {}
    dirs = [(ROLE_DIR, 'studio')]
    if project_root:
        local = Path(project_root) / '.codex' / 'agents'
        if not local.is_symlink() and not local.parent.is_symlink():
            dirs.append((local, 'project'))
    for directory, source in dirs:
        for file in sorted(directory.glob('*.toml'))[:256]:
            try:
                data = tomllib.loads(read_bytes(directory, file.name, 100000).decode('utf-8'))
                name = data.get('name', file.stem)
                if not isinstance(name, str) or not isinstance(data.get('developer_instructions', ''), str):
                    continue
                result[name] = dict(name=name, description=data.get('description', ''), instructions=data.get('developer_instructions', ''),
                                    model=data.get('model'), reasoning=data.get('model_reasoning_effort'), fallback=data.get('fallback_model'), source=source,
                                    config_path=str(file), declared_readonly=data.get('sandbox_mode') == 'read-only',
                                    standard_roles=data.get('standard_roles') if isinstance(data.get('standard_roles'), list) else [])
            except Exception:
                continue
    for role in result.values():
        role['declared_model'] = role['model']
        role['declared_reasoning'] = role['reasoning']
        role['declared_fallback'] = role['fallback']
        # Project-native policy is never overridden through Studio model settings.
        selected = (overrides or {}).get(role['name'], {})
        role['model'] = selected.get('model') or role['model']
        role['reasoning'] = selected.get('reasoning') or role['reasoning']
        role['fallback'] = selected.get('fallback_model') or role['fallback']
        role['model_source'] = 'project_override' if selected.get('model') else role['source'] if role['model'] else 'inherited'
    return list(result.values())


FINGERPRINT_VERSION = 'v2:'


def fingerprint_hasher():
    return hashlib.sha256(b'AppStudio framed file tree version 2\x00')


def fingerprint_entry(hasher, path, value):
    encoded = path.encode('utf-8')
    hasher.update(len(encoded).to_bytes(8, 'big'))
    hasher.update(encoded)
    hasher.update(len(value).to_bytes(8, 'big'))
    hasher.update(hashlib.sha256(value).digest())


def current_fingerprint(value):
    return isinstance(value, str) and value.startswith(FINGERPRINT_VERSION) and len(value) == len(FINGERPRINT_VERSION) + 64


def _ignored_temporary_directory(root):
    """Only an ignored, untracked project-root .tmp can be treated as generated data."""
    try:
        if not stat.S_ISDIR((Path(root) / '.tmp').lstat().st_mode):
            return ()
        identity = repository_identity(root)
        ignored, _ = run_owned_git(root, '-c', 'core.excludesFile=/dev/null', 'check-ignore', '--quiet', '--', '.tmp/', expected=identity)
        if ignored != 0:
            return ()
        code, indexed = run_owned_git(root, 'ls-files', '-z', '--', '.tmp/', expected=identity)
        if code or indexed:
            return ()
        code, committed = run_owned_git(root, 'ls-tree', '-r', '--name-only', '-z', 'HEAD', '--', '.tmp', expected=identity)
        if code == 0:
            return () if committed else ('.tmp',)
        code, ref = run_owned_git(root, 'symbolic-ref', '--quiet', 'HEAD', expected=identity)
        if code == 0 and ref.startswith('refs/heads/'):
            missing, _ = run_owned_git(root, 'show-ref', '--verify', '--quiet', ref.strip(), expected=identity)
            if missing == 1:
                return ('.tmp',)
        return ()
    except (OSError, GitBoundaryError):
        return ()


def _source_entries(root, skip_paths):
    try:
        yield from bounded_tree(root, skip_names={'coverage', '.pytest_cache'}, skip_paths=skip_paths,
                                skip_directories=_ignored_temporary_directory(root))
    except TreeVerificationError:
        raise
    except HTTPException as error:
        raise TreeVerificationError('tree_unavailable', error.detail, error.status_code) from error
    except (OSError, UnicodeError) as error:
        raise TreeVerificationError('tree_unavailable', 'Project source could not be read safely') from error


def _artifact_path(app):
    try:
        return '/'.join(parts(app['settings'].get('artifact_path', 'dist')))
    except HTTPException as error:
        raise TreeVerificationError('tree_unavailable', error.detail, error.status_code) from error


def source_fingerprint(app):
    """Return a complete bounded source digest, or None when unverifiable."""
    result = fingerprint_hasher()
    try:
        for path, value in _source_entries(app['path'], {_artifact_path(app)}):
            fingerprint_entry(result, path, value)
        return FINGERPRINT_VERSION + result.hexdigest()
    except Exception:
        return None


def artifact_fingerprint(app):
    from .security import bounded_tree
    relative = app['settings'].get('artifact_path', 'dist')
    try:
        values = bounded_tree(app['path'], relative, reject_private=True)
        result = fingerprint_hasher()
        for path, value in values:
            fingerprint_entry(result, path, value)
        return FINGERPRINT_VERSION + result.hexdigest()
    except Exception:
        return None


def file_snapshot(root, *, skip_paths=()):
    """Complete per-file evidence; incomplete=True must block verification."""
    try:
        hashes, texts = _snapshot_files(_source_entries(root, skip_paths))
        return hashes, texts, False
    except Exception:
        return {}, {}, True


def _snapshot_files(entries, hasher=None, artifact=None):
    hashes, texts = {}, {}
    text_size = 0
    for relative, value in entries:
        if hasher is not None and relative != artifact and not relative.startswith(artifact + '/'):
            fingerprint_entry(hasher, relative, value)
        hashes[relative] = hashlib.sha256(value).hexdigest()
        if len(value) <= 200000 and text_size + len(value) <= 4 * 1024 * 1024 and b'\x00' not in value:
            try:
                texts[relative] = value.decode('utf-8')
                text_size += len(value)
            except UnicodeDecodeError:
                pass
    return hashes, texts


def source_snapshot(app):
    """Create the job fingerprint and change baseline from one contained traversal."""
    hasher = fingerprint_hasher()
    hashes, texts = _snapshot_files(_source_entries(app['path'], ()), hasher, _artifact_path(app))
    return FINGERPRINT_VERSION + hasher.hexdigest(), hashes, texts
