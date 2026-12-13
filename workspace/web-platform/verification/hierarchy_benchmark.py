"""Future benchmark preparation/checkpoint driver; NOT RUN in this session.

No CLI option here enables model execution. `advance()` is called by a trusted
operator harness with already configured existing Runner/Hierarchy instances.
Default CLI prints a manifest. Explicit seed/prepare flags affect disposable data
only. It never copies an original project's Git history or executes native code.
"""
import argparse
import asyncio
import json
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import subprocess
import sys

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE))

NATIVE_FILES = ('scripts/orchestration/portfolio.py','scripts/orchestration/permissions.py',
                'scripts/orchestration/telemetry.py','scripts/orchestration/policy.json',
                'scripts/codex/run.sh','prompts/orchestration/START.md')


def read_plan(directory, experiment_id):
    db=sqlite3.connect((Path(directory)/'studio.sqlite3').resolve().as_uri()+'?mode=ro',uri=True)
    try:
        row=db.execute('SELECT data FROM comparison_experiments WHERE id=?',(experiment_id,)).fetchone()
        if not row:
            raise ValueError('Comparison plan not found')
        return json.loads(row[0])
    finally:
        db.close()


def contained_file(root, relative):
    """Native profile access has a narrow allowlist; never read auth/config tokens."""
    from backend.adapters import bounded_read
    return bounded_read(root,relative,limit=262144)


def write_new(path, content):
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    with os.fdopen(fd,'wb') as handle:
        handle.write(content.encode() if isinstance(content,str) else content)


def seed(directory, name, native_root=None, allow_git=False):
    if not allow_git:
        raise ValueError('Future seed requires --allow-fixture-git for isolated init/commit; never run in implementation session')
    if not name or len(name)>64 or any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789-_' for c in name):
        raise ValueError('Use a bounded fixture slug')
    parent=Path(directory).resolve()/'benchmark-sources'
    target=parent/name
    if target.exists() or any(p.is_symlink() for p in [parent,*parent.parents]):
        raise ValueError('A new private source directory is required')
    template=BASE/'verification/fixtures/hierarchy-comparison'
    copy_files(template,target,exclude_git=True)
    if native_root:
        source=Path(native_root).absolute()
        # This is a future read-only copy, not registration/execution of Portfolio.
        files=list(NATIVE_FILES)
        roles=source/'.codex/agents'
        if roles.is_symlink():
            raise ValueError('Symbolic native role directory rejected')
        files.extend('.codex/agents/'+p.name for p in sorted(roles.glob('*.toml')))
        for relative in files:
            write_new(target/relative,contained_file(source,relative))
        # Deliberately exclude original config/auth values and original AGENTS.
        # The native role/model matrix itself is copied byte-for-byte above.
        write_new(target/'.codex/config.toml','sandbox_mode = "workspace-write"\napproval_policy = "on-request"\n[sandbox_workspace_write]\nnetwork_access = false\n')
        # Native init creates one owned JSON here. Track the parent so Git reports
        # that exact file rather than an untracked-directory summary (fail closed).
        write_new(target/'docs/ai/orchestration/tasks/.gitkeep','')
    write_new(target/'AGENTS.md','# Isolated comparison policy\nChange currency.py only. Keep test_currency.py unchanged. Never alter credentials, Git history, original projects or deployment. Reviewer must use an independent read-only session.\n')
    git_env={key:value for key,value in os.environ.items() if key in {'PATH','LANG','LC_ALL','SYSTEMROOT'}}
    git_env.update(HOME=str(target),GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL=os.devnull,
                   GIT_AUTHOR_DATE='2026-01-01T00:00:00+00:00',GIT_COMMITTER_DATE='2026-01-01T00:00:00+00:00')
    prefix=['git','-c','core.hooksPath=/dev/null','-c','commit.gpgsign=false',
            '-c','user.name=Isolated benchmark','-c','user.email=benchmark@invalid.local']
    for argv in ([*prefix,'init','--template=','--initial-branch=benchmark'],
                 [*prefix,'add','--','.'],[*prefix,'commit','--no-verify','-m','Isolated benchmark snapshot']):
        subprocess.run(argv,cwd=target,env=git_env,check=True,stdin=subprocess.DEVNULL,timeout=30)
    return dict(source_path=str(target),status='FIXTURE_PREPARED_NOT_TESTED',
                next='Register this private source, save a comparison plan, then prepare its four independent copies.')


def copy_files(source, target, exclude_git=False):
    if target.exists():
        raise ValueError('Never overwrite a fixture or a checkpoint')
    target.mkdir(parents=True,mode=0o700)
    count=0; total=0
    for directory, dirs, files in os.walk(source,followlinks=False):
        dirs.sort(); files.sort()
        for name in [*dirs,*files]:
            item=Path(directory)/name
            meta=item.lstat()
            if stat.S_ISLNK(meta.st_mode) or not (stat.S_ISREG(meta.st_mode) or stat.S_ISDIR(meta.st_mode)):
                raise ValueError('Only ordinary files/directories may enter fixtures')
            if stat.S_ISREG(meta.st_mode) and meta.st_nlink!=1:
                raise ValueError('Hard-linked files rejected')
        if exclude_git and '.git' in dirs:
            dirs.remove('.git')
        for name in files:
            item=Path(directory)/name
            count+=1; total+=item.stat().st_size
            if count>4000 or total>64*1024*1024:
                raise ValueError('Fixture copy bounds exceeded; manually remove incomplete private copy')
            relative=item.relative_to(source)
            write_new(target/relative,item.read_bytes())


def prepare(directory, experiment_id, allow_copy=False):
    if not allow_copy:
        raise ValueError('Future fixture preparation requires --allow-fixture-copy')
    record=read_plan(directory,experiment_id)
    if record['status']!='PLANNED' or record.get('started_at'):
        raise ValueError('An unexecuted plan is required')
    private=Path(directory).resolve()
    db=sqlite3.connect((private/'studio.sqlite3').as_uri()+'?mode=ro',uri=True)
    try:
        row=db.execute('SELECT data FROM apps WHERE id=?',(record['snapshot']['app_id'],)).fetchone()
    finally:
        db.close()
    source=Path(json.loads(row[0])['path']).absolute() if row else None
    allowed=private/'benchmark-sources'
    if source is None or not source.is_relative_to(allowed) or any(p.is_symlink() for p in [source,*source.parents]):
        raise ValueError('Only a separately approved synthetic benchmark source is accepted; original projects are forbidden')
    if not (source/'.git').is_dir() or (source/'.git').is_symlink():
        raise ValueError('Source fixture must have an independent seeded Git repository')
    fixture_root=Path(record['fixture_root']).absolute()
    if not fixture_root.is_relative_to(private/'comparisons'/experiment_id) or any(p.is_symlink() for p in [fixture_root,*fixture_root.parents]):
        raise ValueError('Private fixture path required')
    manifest=dict(experiment_id=experiment_id,condition_digest=record['condition_digest'],snapshot=record['snapshot'],
                  status='PREPARED_NOT_TESTED',bindings={},grants_enabled=False)
    for arm in record['arms']:
        for run in arm['runs']:
            target=fixture_root/arm['id']/str(run['repetition'])
            copy_files(source,target)
            manifest['bindings'][f'{arm["id"]}:{run["repetition"]}']=dict(path=str(target),
                required_mode='PROJECT_NATIVE' if arm['id'] in {'B','D'} else 'STUDIO_MANAGED',
                app_id=None,condition_digest=record['condition_digest'],expected_paths=['currency.py'])
    write_new(fixture_root/'manifest.json',json.dumps(manifest,ensure_ascii=False,indent=2))
    return manifest


async def advance(service, experiment_id, max_checkpoints=12):
    """Trusted host integration: existing engines only, no ad hoc model subprocesses.

    Backend lifecycle and authentication must already be owned by the caller.
    Native NEEDS_REVIEW/BLOCKED stops here; native PM must supply real evidence.
    No automatic approve/result/next/rework, no infinite model/reviewer loop.
    """
    if type(max_checkpoints) is not int or not 1<=max_checkpoints<=36:
        raise ValueError('Bounded checkpoint count required')
    for _ in range(max_checkpoints):
        value=await service.run(experiment_id,{'confirmed':True})
        if value['status'] in {'NEEDS_REVIEW','STOPPED','COMPLETED','FAILED','FINISHED_WITH_FAILURES'}:
            return value
        active=[service.store.get('jobs',jid) for arm in value['arms'] for run in arm['runs'] for jid in run['job_ids']]
        if any(job and job['status'] in {'queued','running'} for job in active):
            return value  # Persisted queue/checkpoint; caller resumes after actual completion.
    return service.get(experiment_id)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir',required=True)
    commands=parser.add_subparsers(dest='command',required=True)
    show=commands.add_parser('manifest'); show.add_argument('experiment_id')
    build=commands.add_parser('seed'); build.add_argument('name'); build.add_argument('--native-source-root'); build.add_argument('--allow-fixture-git',action='store_true')
    prep=commands.add_parser('prepare'); prep.add_argument('experiment_id'); prep.add_argument('--allow-fixture-copy',action='store_true')
    args=parser.parse_args()
    if args.command=='seed':
        result=seed(args.data_dir,args.name,args.native_source_root,args.allow_fixture_git)
    elif args.command=='prepare':
        result=prepare(args.data_dir,args.experiment_id,args.allow_fixture_copy)
    else:
        result=read_plan(args.data_dir,args.experiment_id)
    print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
