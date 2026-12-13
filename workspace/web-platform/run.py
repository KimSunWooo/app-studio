#!/usr/bin/env python3
"""Run the local web control plane without changing host or router configuration."""
import argparse
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent


def local_port(value):
    number = int(value)
    if not 1024 <= number <= 65535:
        raise argparse.ArgumentTypeError('Use a port between 1024 and 65535')
    return number


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--production', action='store_true', help='Use an existing Next production build')
    parser.add_argument('--backend-only', action='store_true')
    parser.add_argument('--data-dir', type=Path, default=Path(os.environ.get('STUDIO_DATA_DIR', ROOT / 'data')))
    parser.add_argument('--backend-port', type=local_port, default=os.environ.get('STUDIO_BACKEND_PORT', '8765'))
    parser.add_argument('--frontend-port', type=local_port, default=os.environ.get('STUDIO_FRONTEND_PORT', '3000'))
    parser.add_argument('--check', action='store_true', help='Check local prerequisites without starting processes')
    args = parser.parse_args()
    if not args.backend_only and args.backend_port == args.frontend_port:
        parser.error('Backend and frontend ports must differ')
    python = ROOT / '.venv/bin/python'
    frontend = ROOT / 'frontend'
    missing = []
    if not python.exists():
        missing.append('Python environment missing: follow README.md installation steps')
    if not args.backend_only and not (frontend / 'node_modules/next/package.json').is_file():
        missing.append('Frontend dependencies missing: cd frontend && npm ci --ignore-scripts')
    if args.production and not (frontend / '.next/BUILD_ID').is_file():
        missing.append('Production frontend build missing: cd frontend && npm run build')
    ports = (args.backend_port,) if args.backend_only else (args.backend_port, args.frontend_port)
    for port in ports:
        try:
            with socket.socket() as sock:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind(('127.0.0.1', port))
        except PermissionError:
            missing.append(f'Port {port} check BLOCKED by sandbox permissions; run on the local host')
        except OSError:
            missing.append(f'Port {port} unavailable; existing service was left untouched')
    if missing:
        for message in missing:
            print(message, file=sys.stderr)
        return 1
    if args.check:
        print('PASS: local prerequisites and loopback ports available')
        return 0
    env = dict(os.environ)
    env['STUDIO_DATA_DIR'] = str(args.data_dir.resolve())
    env['APP_STUDIO_DATA_DIR'] = env['STUDIO_DATA_DIR']
    env['STUDIO_BACKEND_PORT'] = str(args.backend_port)
    env['STUDIO_FRONTEND_PORT'] = str(args.frontend_port)
    env['STUDIO_FRONTEND_ORIGIN'] = f'http://127.0.0.1:{args.frontend_port}'
    env['STUDIO_API_BASE'] = f'http://127.0.0.1:{args.backend_port}'
    env['NEXT_TELEMETRY_DISABLED'] = '1'
    env.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(ROOT / 'data/browsers'))
    children = []
    stopping = False

    def shutdown(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)
    try:
        children.append(subprocess.Popen(
            [str(python), '-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1', '--port', str(args.backend_port)],
            cwd=ROOT, env=env, start_new_session=True))
        if not args.backend_only:
            children.append(subprocess.Popen(
                ['node', 'node_modules/next/dist/bin/next', 'start' if args.production else 'dev',
                 *([] if args.production else ['--webpack']), '-H', '127.0.0.1', '-p', str(args.frontend_port)],
                cwd=frontend, env=env, start_new_session=True))
        print(f'App Studio: http://127.0.0.1:{args.frontend_port}/apps' if not args.backend_only
              else f'App Studio API: http://127.0.0.1:{args.backend_port}', flush=True)
        print(f'Login secret file (local operator only): {args.data_dir.resolve() / "admin-token"}', flush=True)
        print('Ctrl+C stops only this launcher’s managed servers.', flush=True)
        while not stopping and all(child.poll() is None for child in children):
            time.sleep(0.25)
        codes = [child.returncode for child in children if child.returncode is not None]
        return next((code for code in codes if code), 0)
    finally:
        for child in reversed(children):
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGTERM)
        for child in reversed(children):
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()


if __name__ == '__main__':
    sys.exit(main())
