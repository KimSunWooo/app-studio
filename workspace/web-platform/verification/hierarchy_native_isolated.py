"""Run the existing Native verifier inside a disposable PID/mount namespace."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--data-dir', type=Path, required=True)
    parser.add_argument('--fixture', type=Path, required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--execute', action='store_true')
    parser.add_argument('--workflow', choices=['inspect','develop'], default='inspect')
    parser.add_argument('--arm', choices=['A','B','C','D'])
    args = parser.parse_args()
    directory = args.data_dir.absolute()
    fixture = args.fixture.absolute()
    destination = ROOT / 'docs/evidence' / args.output
    if (not directory.is_relative_to(ROOT / 'data') or directory == ROOT / 'data'
            or not fixture.is_relative_to(directory / 'benchmark-sources')
            or any(path.is_symlink() for path in (fixture, *fixture.parents))
            or directory.resolve() != directory
            or fixture.resolve() != fixture
            or (directory / 'studio.sqlite3').exists()
            or Path(args.output).name != args.output or not args.output.endswith('.json')
            or destination.exists() or destination.is_symlink()):
        parser.error('Use a fresh owned fixture under the platform data directory and a JSON evidence name')

    codex = shutil.which('codex')
    bwrap = shutil.which('bwrap')
    auth = Path.home() / '.codex/auth.json'
    if not codex or not bwrap or not auth.is_file() or auth.is_symlink():
        parser.error('Installed Codex, bubblewrap and local ChatGPT authentication are required')
    node = Path(codex).parent.parent
    codex_bin = node / 'bin'
    home = '/tmp/studio-home'
    evidence = directory / 'evidence'
    evidence.mkdir(mode=0o700)
    command = [bwrap, '--die-with-parent', '--new-session', '--unshare-pid', '--unshare-ipc', '--unshare-uts',
               '--clearenv', '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp',
               '--ro-bind', '/usr', '/usr', '--symlink', 'usr/bin', '/bin',
               '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/lib64', '/lib64',
               '--dir', home, '--dir', home + '/.codex',
               '--ro-bind', str(auth), home + '/.codex/auth.json']
    readonly = [node, ROOT / '.venv', ROOT / 'backend', ROOT / 'verification',
                ROOT.parents[1] / '.codex/agents', Path('/etc/ssl/certs')]
    readonly.extend(Path('/etc') / name for name in ('passwd', 'group', 'nsswitch.conf', 'hosts', 'resolv.conf', 'ld.so.cache'))
    for path in readonly:
        command += ['--ro-bind', str(path.resolve()), str(path)]
    command += ['--bind', str(directory), str(directory),
                '--bind', str(evidence), str(ROOT / 'docs/evidence'),
                '--setenv', 'PATH', f'{codex_bin}:/usr/local/bin:/usr/bin:/bin',
                '--setenv', 'HOME', home, '--setenv', 'USER', 'sw',
                '--setenv', 'LANG', 'C.UTF-8', '--setenv', 'PYTHONDONTWRITEBYTECODE', '1',
                '--chdir', str(ROOT), '--', str(ROOT / '.venv/bin/python'),
                str(ROOT / 'verification/hierarchy_native_check.py'),
                '--data-dir', str(directory), '--fixture', str(fixture), '--output', args.output, '--workflow', args.workflow]
    if args.execute:
        command.append('--execute')
    if args.arm:
        command += ['--arm', args.arm]
    result = subprocess.run(command, check=False, timeout=520 if args.arm in {'A','C'} else 360 if args.workflow=='develop' else 180)
    artifact = evidence / args.output
    if artifact.is_file():
        with destination.open('xb') as output:
            output.write(artifact.read_bytes())
    return result.returncode


if __name__ == '__main__':
    sys.exit(main())
