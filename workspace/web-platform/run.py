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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--production', action='store_true', help='Use an existing Next production build')
    parser.add_argument('--backend-only', action='store_true')
    parser.add_argument('--data-dir', type=Path, default=ROOT / 'data')
    parser.add_argument('--check', action='store_true', help='Check local prerequisites without starting processes')
    args = parser.parse_args()
    python = ROOT / '.venv/bin/python'
    frontend = ROOT / 'frontend'
    missing = []
    if not python.exists():
        missing.append('Python environment missing: follow README.md installation steps')
    if not args.backend_only and not (frontend / 'node_modules/next/package.json').is_file():
        missing.append('Frontend dependencies missing: cd frontend && npm ci --ignore-scripts')
    if args.production and not (frontend / '.next/BUILD_ID').is_file():
        missing.append('Production frontend build missing: cd frontend && npm run build')
    ports = (8765,) if args.backend_only else (8765, 3000)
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
            [str(python), '-m', 'uvicorn', 'backend.main:app', '--host', '127.0.0.1', '--port', '8765'],
            cwd=ROOT, env=env, start_new_session=True))
        if not args.backend_only:
            children.append(subprocess.Popen(
                ['npm', 'run', 'start' if args.production else 'dev'],
                cwd=frontend, env=env, start_new_session=True))
        print('App Studio: http://127.0.0.1:3000/apps', flush=True)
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
