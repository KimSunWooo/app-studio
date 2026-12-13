"""Owned backend lifetime for interrupted/resumable localhost verification."""
from contextlib import contextmanager
from pathlib import Path
import socket
import subprocess
import sys
import time

import httpx
import psutil

ROOT=Path(__file__).resolve().parents[1]


@contextmanager
def isolated_backend(directory,backend_port,frontend_port,label):
    directory=Path(directory).resolve()
    assert directory.is_relative_to(ROOT/'data') and directory!=ROOT/'data'
    with socket.socket() as port:
        port.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        port.bind(('127.0.0.1',backend_port))  # Never stop an existing server.
    log=(ROOT/'docs/evidence'/('hierarchy-server-'+label+'.log')).open('a')
    process=subprocess.Popen([sys.executable,str(ROOT/'run.py'),'--backend-only','--backend-port',str(backend_port),
        '--frontend-port',str(frontend_port),'--data-dir',str(directory)],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
    try:
        with httpx.Client(trust_env=False,timeout=1) as client:
            deadline=time.monotonic()+20
            while time.monotonic()<deadline:
                if process.poll() is not None:
                    raise RuntimeError('Owned validation backend exited during startup')
                try:
                    if client.get(f'http://127.0.0.1:{backend_port}/health').status_code==200:
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(.1)
            else:
                raise RuntimeError('Owned validation backend health timeout')
        yield process
    finally:
        if process.poll() is None:
            try:
                children=psutil.Process(process.pid).children(recursive=True)
            except psutil.Error:
                children=[]
            process.terminate()  # Existing run.py stops its own groups gracefully.
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                for child in reversed(children):
                    try:
                        child.terminate()
                    except psutil.Error:
                        pass
                _,alive=psutil.wait_procs(children,timeout=2)
                for child in alive:
                    try:
                        child.kill()
                    except psutil.Error:
                        pass
                process.kill(); process.wait(timeout=5)
        log.close()
