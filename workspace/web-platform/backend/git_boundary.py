"""One explicit, bounded ownership policy for every backend Git observation/action.

Supported: standalone worktree with its own non-linked .git directory. Linked or
shared/separate Git directories are deliberately unsupported, never inferred safe.
"""
import fcntl
import hashlib
import functools
import json
import os
import re
import signal
import stat
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path

from .security import directory_fd, read_bytes

POLICY = {
    'core.fsmonitor':'false', 'core.hooksPath':'/dev/null', 'core.attributesFile':'/dev/null',
    'core.pager':'cat', 'diff.external':'', 'credential.helper':'',
    'commit.gpgsign':'false', 'tag.gpgsign':'false', 'merge.gpgsign':'false',
    'maintenance.auto':'false', 'gc.auto':'0', 'protocol.allow':'never',
    'protocol.https.allow':'always', 'protocol.file.allow':'never', 'protocol.ext.allow':'never',
    'submodule.recurse':'false', 'fetch.recurseSubmodules':'false',
}


class GitBoundaryError(RuntimeError):
    pass


def safe_git_env(root=None, base=None):
    """Discard every caller Git redirect/config/credential-command variable."""
    source = os.environ if base is None else base
    env = {key:value for key,value in source.items() if not key.upper().startswith('GIT_') and key not in {'SSH_ASKPASS','SSH_ASKPASS_REQUIRE'}}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL='/dev/null', GIT_TERMINAL_PROMPT='0',
               GIT_PAGER='cat', GIT_ATTR_NOSYSTEM='1', GIT_OPTIONAL_LOCKS='0')
    if root is not None:
        env['GIT_CEILING_DIRECTORIES'] = str(Path(root).absolute().parent)
        env['GIT_DISCOVERY_ACROSS_FILESYSTEM'] = '0'
    env['GIT_CONFIG_COUNT'] = str(len(POLICY))
    for index,(key,value) in enumerate(POLICY.items()):
        env[f'GIT_CONFIG_KEY_{index}'] = key
        env[f'GIT_CONFIG_VALUE_{index}'] = value
    return env


def _invoke(argv, env, cwd=None, pass_fds=(), timeout=5, max_output=1024*1024):
    """No shell, no unmanaged descendants after timeout/output failure."""
    import selectors
    process = subprocess.Popen(argv, cwd=cwd, env=env, pass_fds=pass_fds, stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
    output = bytearray()
    selector = selectors.DefaultSelector()
    selector.register(process.stdout, selectors.EVENT_READ)
    deadline = time.monotonic()+timeout
    try:
        while selector.get_map():
            if time.monotonic()>deadline:
                raise GitBoundaryError('Git operation exceeded its verification time limit')
            for key,_ in selector.select(min(.1,max(0,deadline-time.monotonic()))):
                chunk=os.read(key.fd,16384)
                if not chunk:
                    selector.unregister(key.fileobj)
                    break
                output.extend(chunk)
                if len(output)>max_output:
                    raise GitBoundaryError('Git operation exceeded its bounded output limit')
        return process.wait(timeout=max(.1,deadline-time.monotonic())),output.decode(errors='replace')
    finally:
        selector.close()
        if process.poll() is None:
            try:
                os.killpg(process.pid,signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
        process.stdout.close()


def _regular_bytes(parent_fd,name,maximum=256*1024,optional=False):
    try:
        fd=os.open(name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=parent_fd)
    except FileNotFoundError:
        if optional:
            return b''
        raise GitBoundaryError('Required owned Git metadata is missing')
    except OSError:
        raise GitBoundaryError('Git metadata symbolic links are unsupported')
    with os.fdopen(fd,'rb') as handle:
        before=os.fstat(handle.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_nlink!=1 or before.st_size>maximum:
            raise GitBoundaryError('Git metadata is not a bounded independently owned regular file')
        value=handle.read(maximum+1)
        after=os.fstat(handle.fileno())
        if len(value)>maximum or (before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)!=(after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns):
            raise GitBoundaryError('Git metadata changed during ownership verification')
        return value


@functools.lru_cache(maxsize=128)
def _canonical_configuration(value):
    """Parse a bounded immutable snapshot using Git's own grammar, not INI rules.

    --file selects only this byte snapshot; --no-includes forbids transitive file
    reads. The config builtin lists data and never launches configured helpers.
    Git canonicalizes dotted/quoted/case syntax and decodes escape sequences.
    """
    if not isinstance(value,bytes) or len(value)>256*1024:
        raise GitBoundaryError('Git configuration snapshot exceeds verification limits')
    fd=None
    try:
        fd=os.memfd_create('studio-git-config',os.MFD_CLOEXEC|os.MFD_ALLOW_SEALING)
        offset=0
        while offset<len(value):
            offset+=os.write(fd,value[offset:])
        os.lseek(fd,0,os.SEEK_SET)
        fcntl.fcntl(fd,fcntl.F_ADD_SEALS,fcntl.F_SEAL_WRITE|fcntl.F_SEAL_GROW|fcntl.F_SEAL_SHRINK|fcntl.F_SEAL_SEAL)
        env=safe_git_env(base={key:item for key,item in os.environ.items() if key in {'PATH','HOME','USER','LANG','LC_ALL'}})
        code,output=_invoke(['git','--git-dir=/dev/null','config','--no-includes','--file',f'/proc/self/fd/{fd}','--null','--list'],env,
                            cwd='/',pass_fds=(fd,),timeout=3,max_output=1024*1024)
        if code:
            raise GitBoundaryError('Git native parser rejected the configuration snapshot')
        entries=[]
        for record in output.split('\x00'):
            if not record:
                continue
            key,separator,item=record.partition('\n')
            if not key or '.' not in key:
                raise GitBoundaryError('Git native parser returned an unsupported configuration key')
            entries.append((key,item if separator else None))
        return tuple(entries)
    except GitBoundaryError:
        raise
    except Exception:
        raise GitBoundaryError('Git native configuration verification is unavailable')
    finally:
        if fd is not None:
            os.close(fd)


def _configuration(value,root=None):
    entries=_canonical_configuration(value)
    identity={}
    core={}
    for key,item in entries:
        lowered=key.lower()
        family=lowered.split('.',1)[0]
        variable=lowered.rsplit('.',1)[-1]
        if root is not None:
            if family in {'include','includeif','filter'}:
                raise GitBoundaryError('Git includes or external filter helpers are unsupported by the local Git adapter')
            if family in {'diff','merge'} and variable in {'command','textconv','driver'}:
                raise GitBoundaryError('External Git diff/merge helpers are unsupported by the local Git adapter')
        if lowered in {'core.worktree','core.bare'}:
            core[lowered]=item
        if lowered in {'user.name','user.email'} and isinstance(item,str) and 0<len(item)<=200 and '\n' not in item and '\r' not in item:
            identity[lowered.split('.',1)[1]]=item
    if root is not None:
        if 'core.worktree' in core:
            if not core['core.worktree']:
                raise GitBoundaryError('Git worktree configuration cannot be verified')
            configured=Path(core['core.worktree'])
            target=configured if configured.is_absolute() else Path(root)/'.git'/configured
            if target.resolve()!=Path(root):
                raise GitBoundaryError('Git worktree configuration does not belong to this registered project')
        if 'core.bare' in core and (core['core.bare'] is None or str(core['core.bare']).lower() not in {'false','no','off','0',''}):
            raise GitBoundaryError('Bare or unverifiable repositories are unsupported for project workspaces')
    return identity


def _global_identity():
    """Read only direct benign identity; never evaluate global includes/helpers."""
    identity={}
    for relative in ('.config/git/config','.gitconfig'):
        try:
            identity.update(_configuration(read_bytes(Path.home(),relative,256*1024)))
        except Exception:
            pass
    return identity


def _inspect_tree(gitfd):
    pending=[()]
    count=0
    deadline=time.monotonic()+3
    while pending:
        names=pending.pop()
        fd=os.dup(gitfd)
        try:
            for part in names:
                nxt=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
                os.close(fd)
                fd=nxt
            with os.scandir(fd) as entries:
                for entry in entries:
                    count+=1
                    if count>50000 or time.monotonic()>deadline:
                        raise GitBoundaryError('Git metadata exceeds ownership verification bounds')
                    meta=os.stat(entry.name,dir_fd=fd,follow_symlinks=False)
                    if stat.S_ISDIR(meta.st_mode):
                        if names==() and entry.name=='worktrees':
                            raise GitBoundaryError('Shared repositories with linked worktrees are unsupported')
                        pending.append((*names,entry.name))
                    elif not stat.S_ISREG(meta.st_mode) or meta.st_nlink!=1:
                        raise GitBoundaryError('Linked, shared or special Git metadata is unsupported')
                    elif names==() and entry.name=='commondir':
                        raise GitBoundaryError('Separate/shared Git common directories are unsupported')
                    elif names==('objects','info') and entry.name in {'alternates','http-alternates'}:
                        if _regular_bytes(fd,entry.name).strip():
                            raise GitBoundaryError('External Git object stores are unsupported')
        finally:
            os.close(fd)


@contextmanager
def owned_repository(root,expected=None):
    root=Path(root).absolute()
    gitfd=None
    try:
        with directory_fd(root) as rootfd:
            try:
                meta=os.stat('.git',dir_fd=rootfd,follow_symlinks=False)
            except FileNotFoundError:
                raise GitBoundaryError('This project has no independent Git worktree; ancestor discovery is blocked')
            if not stat.S_ISDIR(meta.st_mode):
                raise GitBoundaryError('Linked worktrees, Git pointers and separate Git directories are unsupported')
            gitfd=os.open('.git',os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=rootfd)
            actual=os.fstat(gitfd)
            if (actual.st_dev,actual.st_ino)!=(meta.st_dev,meta.st_ino):
                raise GitBoundaryError('Git directory identity changed during verification')
            _inspect_tree(gitfd)
            configuration=_regular_bytes(gitfd,'config')
            local_user=_configuration(configuration,root)
            worktree_config=_regular_bytes(gitfd,'config.worktree',optional=True)
            if worktree_config:
                local_user.update(_configuration(worktree_config,root))
            head=_regular_bytes(gitfd,'HEAD',maximum=4096)
            env=safe_git_env(root, {key:value for key,value in os.environ.items() if key in {'PATH','HOME','USER','LANG','LC_ALL'}})
            argv=['git',f'--git-dir=/proc/self/fd/{gitfd}',f'--work-tree=/proc/self/fd/{rootfd}']
            for key,value in {**_global_identity(),**local_user}.items():
                argv+=['-c',f'user.{key}={value}']
            fds=(rootfd,gitfd)
            code,output=_invoke([*argv,'rev-parse','--show-toplevel','--absolute-git-dir','--path-format=absolute','--git-common-dir','--is-inside-work-tree','--is-bare-repository'],env,cwd=f'/proc/self/fd/{rootfd}',pass_fds=fds)
            values=output.splitlines()
            if code or len(values)!=5 or [os.path.realpath(value) for value in values[:3]]!=[str(root),str(root/'.git'),str(root/'.git')] or values[3:]!=['true','false']:
                raise GitBoundaryError('Git worktree, Git directory or common-directory ownership could not be verified')
            code,revision=_invoke([*argv,'rev-parse','--verify','HEAD'],env,pass_fds=fds)
            revision=revision.strip() if code==0 else 'unborn'
            rootstat=os.fstat(rootfd)
            token='git1:'+hashlib.sha256(json.dumps([str(root),rootstat.st_dev,rootstat.st_ino,actual.st_dev,actual.st_ino,
                        hashlib.sha256(configuration+worktree_config).hexdigest(),head.decode(errors='replace'),revision],ensure_ascii=False).encode()).hexdigest()
            if expected is not None and expected!=token:
                raise GitBoundaryError('Git repository identity changed since approval; request a new exact approval')
            current=os.stat('.git',dir_fd=rootfd,follow_symlinks=False)
            if not stat.S_ISDIR(current.st_mode) or (current.st_dev,current.st_ino)!=(actual.st_dev,actual.st_ino):
                raise GitBoundaryError('Git directory was replaced during ownership verification')
            yield {'token':token,'argv':argv,'env':env,'pass_fds':fds,'cwd':f'/proc/self/fd/{rootfd}'}
    except GitBoundaryError:
        raise
    except Exception:
        raise GitBoundaryError('Registered Git ownership is unavailable or changed; access is blocked')
    finally:
        if gitfd is not None:
            os.close(gitfd)


def repository_identity(root):
    with owned_repository(root) as repository:
        return repository['token']


def run_owned_git(root,*arguments,expected=None,timeout=10):
    with owned_repository(root,expected=expected) as repository:
        return _invoke([*repository['argv'],*arguments],repository['env'],cwd=repository['cwd'],pass_fds=repository['pass_fds'],timeout=timeout)


def initialize_git(root):
    with directory_fd(root) as fd:
        try:
            os.stat('.git',dir_fd=fd,follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise GitBoundaryError('Git initialization refuses an existing metadata path')
        return _invoke(['git','init','--template='],safe_git_env(root),cwd=f'/proc/self/fd/{fd}',pass_fds=(fd,))
