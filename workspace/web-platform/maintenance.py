#!/usr/bin/env python3
"""Private SQLite online backup and exclusively locked offline restore.

Archives contain control-plane records, not project source, images, admin-token,
Codex credentials or running processes. Restore retains the destination token and
invalidates archived browser sessions. Only trusted operator-created archives apply.
"""
import argparse
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import fcntl
import os
from pathlib import Path
import sqlite3
import stat
import tempfile
import time

ROOT = Path(__file__).resolve().parent


def checked_path(path, *, exists=True):
    path = Path(os.path.abspath(path))
    for parent in [*reversed(path.parents), path]:
        try:
            info = parent.lstat()
        except FileNotFoundError:
            if parent == path and not exists:
                continue
            raise ValueError('Path parent does not exist') from None
        if stat.S_ISLNK(info.st_mode):
            raise ValueError('Symlink paths are not supported by maintenance')
        if parent != path and not stat.S_ISDIR(info.st_mode):
            raise ValueError('Path parent is not a directory')
    return path


def private_directory(path):
    path = checked_path(path, exists=False)
    path.mkdir(mode=0o700, exist_ok=True)
    info = path.stat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
        raise ValueError('Data directory must be an owned directory')
    if stat.S_IMODE(info.st_mode) & 0o077:
        raise ValueError('Use a private data directory (mode 0700)')
    return path


def database_path(path):
    path = checked_path(path)
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1:
        raise ValueError('Database must be an owned regular file without hard links')
    return path


def validate(db):
    db.execute('PRAGMA trusted_schema=OFF')
    if db.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
        raise ValueError('SQLite integrity check failed')
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not {'apps', 'jobs', 'sessions', 'events', 'approvals'}.issubset(tables):
        raise ValueError('Not an App Studio database')
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='trigger' LIMIT 1").fetchone():
        raise ValueError('Unexpected database triggers')
    if db.execute('PRAGMA foreign_key_check').fetchone():
        raise ValueError('SQLite foreign-key check failed')


def snapshot(source, destination):
    """SQLite backup includes committed WAL records while source stays available."""
    source = database_path(source)
    destination = checked_path(destination, exists=False)
    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    os.close(fd)
    try:
        deadline = time.monotonic() + 60
        def progress(*_):
            if time.monotonic() > deadline:
                raise TimeoutError('SQLite snapshot exceeded 60 seconds')
        with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True, timeout=5)) as incoming:
            with closing(sqlite3.connect(destination, timeout=5)) as outgoing:
                incoming.backup(outgoing, pages=256, sleep=.05, progress=progress)
                outgoing.execute('PRAGMA journal_mode=DELETE')
                validate(outgoing)
        with destination.open('rb') as stream:
            os.fsync(stream.fileno())
        return destination
    except Exception:
        destination.unlink(missing_ok=True)
        raise


def backup(data_dir, output_dir=None):
    directory = private_directory(data_dir)
    archive = private_directory(output_dir or directory / 'backups')
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    return snapshot(directory / 'studio.sqlite3', archive / f'studio-{stamp}.sqlite3')


@contextmanager
def offline_lease(directory):
    fd = os.open(directory / 'backend.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1:
            raise ValueError('Invalid backend lease file')
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError('Stop the App Studio backend before restoring') from None
        yield
    finally:
        os.close(fd)


def restore(data_dir, archive, *, confirmed=False):
    if not confirmed:
        raise ValueError('Offline restore requires --confirm-restore')
    directory = private_directory(data_dir)
    archive = database_path(archive)
    target = directory / 'studio.sqlite3'
    if target.exists() and archive.samefile(target):
        raise ValueError('Archive and destination must differ')
    with offline_lease(directory):
        previous = None
        if target.exists():
            database_path(target)
            previous = backup(directory)
            with closing(sqlite3.connect(target, timeout=5)) as existing:
                if existing.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()[0] != 0:
                    raise ValueError('Database is still in use')
        # Do not transplant an old WAL onto the new database or delete unknown files.
        for suffix in ('-wal', '-shm'):
            if Path(str(target) + suffix).exists():
                raise ValueError('Database sidecars remain; close all database connections first')
        fd, name = tempfile.mkstemp(prefix='.restore-', dir=directory)
        os.close(fd)
        temporary = Path(name)
        temporary.unlink()
        try:
            snapshot(archive, temporary)
            with closing(sqlite3.connect(temporary)) as db:
                db.execute('DELETE FROM sessions')
                db.commit()
                validate(db)
            with temporary.open('rb') as stream:
                os.fsync(stream.fileno())
            os.replace(temporary, target)
            fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        finally:
            temporary.unlink(missing_ok=True)
    return previous


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, default=Path(os.environ.get('STUDIO_DATA_DIR', ROOT / 'data')))
    actions = parser.add_subparsers(dest='operation', required=True)
    action = actions.add_parser('backup')
    action.add_argument('--output-dir', type=Path)
    action = actions.add_parser('restore')
    action.add_argument('archive', type=Path)
    action.add_argument('--confirm-restore', action='store_true')
    args = parser.parse_args()
    try:
        if args.operation == 'backup':
            print(f'PASS: private SQLite backup: {backup(args.data_dir, args.output_dir)}')
        else:
            previous = restore(args.data_dir, args.archive, confirmed=args.confirm_restore)
            print(f'PASS: restored; browser sessions invalidated; previous snapshot: {previous}')
        return 0
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(f'FAIL: {exc}')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
