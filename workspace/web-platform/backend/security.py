"""Loopback operator authentication and contained, no-follow file operations."""
import hashlib
import os
import re
import secrets
import stat
import time
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

from fastapi import HTTPException

COOKIE = 'studio_session'
MAX_FILE = 2 * 1024 * 1024
PRIVATE = {'.git', '.ssh', '.aws', '.gnupg', '.codex', '.agents', 'node_modules', '.venv', '__pycache__', '.next', 'data'}
SECRET_NAMES = {'credentials.json', 'auth.json', 'admin-token', '.npmrc', '.pypirc', 'id_rsa', 'id_ed25519'}
CREDENTIAL_DIRS = {'.aws', '.azure', '.codex', '.config', '.gnupg', '.kube', '.secrets', '.ssh', 'data', 'secrets'}
CREDENTIAL_SUFFIXES = ('.pem', '.key', '.p12', '.pfx', '.keystore', '.jks', '.db', '.sqlite', '.sqlite3')
_ENV_FILE = re.compile(r'(?:^|\.)env(?:\.|$)')


class TreeVerificationError(HTTPException):
    def __init__(self, reason, detail, status_code=422, path=None):
        super().__init__(status_code, detail)
        self.reason = reason
        self.path = path


def fail(message, code=400):
    raise HTTPException(code, message)


def digest(value):
    return hashlib.sha256(value.encode() if isinstance(value, str) else value).hexdigest()


def credential_name(part):
    low = part.lower()
    return (low in CREDENTIAL_DIRS or low in SECRET_NAMES or low.startswith('.env')
            or bool(_ENV_FILE.search(low)) or low.endswith(CREDENTIAL_SUFFIXES))


def sensitive(part):
    return part in PRIVATE or credential_name(part)


def parts(relative, allow_empty=False):
    if not isinstance(relative, str) or '\x00' in relative or '\\' in relative:
        fail('Invalid file path')
    if not relative and allow_empty:
        return []
    p = PurePosixPath(relative)
    if p.is_absolute() or not relative or any(x in {'', '.', '..'} for x in relative.split('/')) or any(sensitive(x) for x in p.parts):
        fail('Path is outside the accessible project files', 403)
    return list(p.parts)


@contextmanager
def directory_fd(root, components=()):
    """Walk using openat+O_NOFOLLOW, including the root; avoids symlink TOCTOU."""
    fd = None
    try:
        absolute = Path(root).absolute()
        fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        for name in [*absolute.parts[1:], *components]:
            nxt = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = nxt
        yield fd
    except (OSError, ValueError):
        fail('File path unavailable or symbolic link rejected', 403)
    finally:
        if fd is not None:
            os.close(fd)


def read_bytes(root, relative, max_size=MAX_FILE):
    names = parts(relative)
    with directory_fd(root, names[:-1]) as parent:
        try:
            fd = os.open(names[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
            with os.fdopen(fd, 'rb') as handle:
                meta = os.fstat(handle.fileno())
                if meta.st_nlink != 1:
                    fail('Hard-linked files cannot cross the project boundary', 403)
                if not stat.S_ISREG(meta.st_mode) or meta.st_size > max_size:
                    fail('Only bounded regular text files are accessible', 413)
                content = handle.read(max_size + 1)
                if len(content) > max_size:
                    fail('File exceeds size limit', 413)
                after = os.fstat(handle.fileno())
                if (meta.st_dev, meta.st_ino, meta.st_size, meta.st_mtime_ns, meta.st_ctime_ns, meta.st_nlink) != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns, after.st_nlink):
                    fail('File changed while being read; verification is unavailable', 409)
                return content
        except FileNotFoundError:
            fail('File not found', 404)
        except OSError:
            fail('Symbolic links and special files are not accessible', 403)


def write_text(root, relative, content, expected):
    data = content.encode()
    if len(data) > MAX_FILE:
        fail('File exceeds size limit', 413)
    names = parts(relative)
    with directory_fd(root, names[:-1]) as parent:
        try:
            fd = os.open(names[-1], os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        except OSError:
            fail('Only existing regular files may be edited', 403)
        with os.fdopen(fd, 'r+b') as handle:
            meta = os.fstat(handle.fileno())
            if not stat.S_ISREG(meta.st_mode) or meta.st_nlink != 1 or meta.st_size > MAX_FILE:
                fail('Special, oversized or hard-linked files cannot be edited', 403)
            old = handle.read(MAX_FILE + 1)
            if digest(old) != expected:
                fail('File changed since it was opened. Reload and compare before saving.', 409)
            # Inode-preserving write keeps editors/watchers coherent; no symlink replacement.
            handle.seek(0)
            handle.write(data)
            handle.truncate()
            handle.flush()
            os.fsync(handle.fileno())
    return digest(data)


def list_files(root, relative=''):
    names = parts(relative, True)
    with directory_fd(root, names) as fd:
        result = []
        for name in sorted(os.listdir(fd))[:3000]:
            if sensitive(name):
                continue
            meta = os.stat(name, dir_fd=fd, follow_symlinks=False)
            if stat.S_ISLNK(meta.st_mode) or not (stat.S_ISDIR(meta.st_mode) or stat.S_ISREG(meta.st_mode)):
                continue
            result.append(dict(path='/'.join(names + [name]), name=name, type='directory' if stat.S_ISDIR(meta.st_mode) else 'file'))
        return result


def bounded_tree(root, relative='', skip_names=(), skip_paths=(), reject_private=False,
                 max_files=10000, max_total=100 * 1024 * 1024, max_file=20 * 1024 * 1024, *, skip_directories=()):
    """Yield contained regular file bytes or fail closed. Never open FIFO/devices.

    Traversal and every read use root-to-leaf openat O_NOFOLLOW rather than an
    os.walk path later reopened with weaker rules. Limits cover directories,
    entries, individual bytes, total bytes and traversal wall time.
    """
    base = parts(relative, allow_empty=True)
    pending = [base]
    files = total = directories = entries = 0
    deadline = time.monotonic() + 5
    while pending:
        components = pending.pop()
        directory = '/'.join(components) or None
        directories += 1
        if directories > 10000 or time.monotonic() > deadline:
            raise TreeVerificationError('tree_traversal_limit', 'Project tree exceeds verification traversal limits', path=directory)
        with directory_fd(root, components) as fd:
            children = []
            names = []
            with os.scandir(fd) as scanner:
                for entry in scanner:
                    entries += 1
                    if entries > 20000 or time.monotonic() > deadline:
                        raise TreeVerificationError('tree_traversal_limit', 'Project tree exceeds verification traversal limits', path=directory)
                    names.append(entry.name)
            for name in sorted(names):
                path = '/'.join([*components, name])
                if time.monotonic() > deadline:
                    raise TreeVerificationError('tree_traversal_limit', 'Project tree exceeds verification traversal limits', path=path)
                if sensitive(name):
                    if reject_private:
                        raise TreeVerificationError('tree_unsafe_file', 'Artifact contains a private file or directory', 403)
                    continue
                if name in skip_names:
                    continue
                meta = os.stat(name, dir_fd=fd, follow_symlinks=False)
                if path in skip_paths or (path in skip_directories and stat.S_ISDIR(meta.st_mode)):
                    continue
                if stat.S_ISDIR(meta.st_mode):
                    children.append([*components, name])
                elif stat.S_ISREG(meta.st_mode) and meta.st_nlink == 1:
                    files += 1
                    if files > max_files:
                        raise TreeVerificationError('tree_file_limit', 'Project tree exceeds the verification file count limit', path=path)
                    if meta.st_size > max_file:
                        raise TreeVerificationError('tree_size_limit', 'A project file exceeds the verification per-file byte limit', path=path)
                    if total + meta.st_size > max_total:
                        raise TreeVerificationError('tree_size_limit', 'Project tree exceeds the verification total byte limit', path=path)
                    try:
                        value = read_bytes(root, path, min(max_file, max_total - total))
                    except HTTPException as error:
                        reason = 'tree_size_limit' if error.status_code == 413 else 'tree_unavailable'
                        raise TreeVerificationError(reason, error.detail, error.status_code, path) from error
                    total += len(value)
                    if total > max_total:
                        raise TreeVerificationError('tree_size_limit', 'Project tree exceeds the verification total byte limit', path=path)
                    yield path, value
                else:
                    raise TreeVerificationError('tree_unsafe_file', 'Verification rejects symbolic links, hard links and special files', 403, path)
            pending.extend(sorted(children, reverse=True))


def redact(value, secrets_list=()):
    if isinstance(value, dict):
        return {key: ('[REDACTED]' if re.search(r'(^|_)(api_key|password|secret|access_token|refresh_token|authorization|cookie)($|_)', key, re.I)
                      else redact(item, secrets_list)) for key, item in value.items()}
    if isinstance(value, list):
        return [redact(item, secrets_list) for item in value]
    if not isinstance(value, str):
        return value
    for secret in secrets_list:
        if secret and len(secret) >= 6:
            value = value.replace(secret, '[REDACTED]')
    # Userinfo can be a username-only PAT, username:password, or SSH user. Never
    # expose any URL userinfo, including unknown/synthetic token formats.
    value = re.sub(r'(?i)((?:https?|ssh|git)://)[^\s/@]+@', r'\1[REDACTED]@', value)
    value = re.sub(r'(?i)(bearer\s+)[A-Za-z0-9._\-]+', r'\1[REDACTED]', value)
    value = re.sub(r'\b(?:sk-[A-Za-z0-9_-]{12,}|gh[pousr]_[A-Za-z0-9_]{12,}|github_pat_[A-Za-z0-9_]+)\b', '[REDACTED]', value)
    value = re.sub(r'(?i)((?:api[_-]?key|password|secret|access[_-]?token|refresh[_-]?token)\s*[=:]\s*)["\']?[^\s,"\'}]+', r'\1[REDACTED]', value)
    return value


class Auth:
    def __init__(self, store):
        self.store = store
        target = store.directory / 'admin-token'
        if not target.exists():
            with os.fdopen(os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w') as handle:
                handle.write(secrets.token_urlsafe(32))
        if target.is_symlink() or not stat.S_ISREG(target.stat().st_mode):
            raise RuntimeError('Invalid authentication file')
        os.chmod(target, 0o600)
        self.token = target.read_text().strip()
        self.failures = {}

    def login(self, token, peer):
        attempts = [x for x in self.failures.get(peer, []) if time.time() - x < 60]
        if len(attempts) >= 5:
            fail('Too many login attempts. Retry in one minute.', 429)
        if not secrets.compare_digest(str(token), self.token):
            self.failures[peer] = attempts + [time.time()]
            fail('Invalid local access token', 401)
        self.failures.pop(peer, None)
        session = secrets.token_urlsafe(40)
        self.store.execute('DELETE FROM sessions WHERE expires<?', (time.time(),))
        self.store.execute('INSERT INTO sessions VALUES(?,?)', (digest(session), time.time() + 43200))
        return session

    def valid(self, session):
        return bool(session and self.store.query('SELECT digest FROM sessions WHERE digest=? AND expires>?', (digest(session), time.time())))

    def logout(self, session):
        self.store.execute('DELETE FROM sessions WHERE digest=?', (digest(session or ''),))
