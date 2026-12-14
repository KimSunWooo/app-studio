"""Short-lived, RAM-only PTY sessions owned by the authenticated local operator."""
import asyncio
import codecs
import fcntl
import json
import os
import pty
import struct
import termios
import time

from fastapi import WebSocketDisconnect

from .security import fail

RECONNECT_GRACE_SECONDS = 15
AUTH_CHECK_SECONDS = .25
OUTPUT_CHUNK_BYTES = 4096
OUTPUT_CHUNKS = 16


def revokes_terminal(app, payload):
    """Allow a running terminal to lose permissions through the Settings form."""
    settings = payload.get('settings', {})
    if not isinstance(settings, dict):
        return False
    permissions = settings.get('permissions', {})
    current = app['settings']['permissions']
    if not isinstance(permissions, dict) or any(
        key not in current or type(value) is not bool or (value and not current[key])
        for key, value in permissions.items()
    ):
        return False
    if any(key != 'permissions' and app['settings'].get(key) != value for key, value in settings.items()):
        return False
    if any(key not in {'settings', 'confirm_permissions', 'archived'} and
           (key == 'environment' or key not in app or app[key] != value) for key, value in payload.items()):
        return False
    if 'archived' in payload and payload['archived'] is not True:
        return False
    return payload.get('archived') is True or any(permissions.get(key) is False for key in ('terminal', 'execute'))


class TerminalSession:
    def __init__(self, runner, app, owner, process, master):
        self.runner = runner
        self.app_id = app['id']
        self.owner = owner
        self.process = process
        self.master = master
        self.deadline = time.monotonic() + app['settings']['timeout_seconds']
        self.detach_deadline = time.monotonic() + RECONNECT_GRACE_SECONDS
        self.attached_once = False
        self.attachment = None
        self.stop = asyncio.Event()
        self.reason = 'process_exit'
        self.decoder = codecs.getincrementaldecoder('utf-8')('replace')
        self.monitor = asyncio.create_task(runner.watch_resources(process, app, kind='terminal'))
        self.lifetime = asyncio.create_task(self._lifetime())

    @classmethod
    async def open(cls, runner, app, owner):
        app_id = app['id']
        with runner.claim(app_id):
            if runner.closing:
                fail('Backend is stopping', 409)
            argv = runner.sandbox(app, ['/bin/bash', '--noprofile', '--norc', '-i'],
                                  network=app['settings'].get('allow_network', False))
            master, slave = pty.openpty()
            process = None
            try:
                os.set_blocking(master, False)
                process = await asyncio.create_subprocess_exec(*argv, cwd=app['path'],
                    env={**runner.environment(app_id), 'TERM': 'xterm-256color'},
                    stdin=slave, stdout=slave, stderr=slave, start_new_session=True)
                session = cls(runner, app, owner, process, master)
                runner.terminals[app_id] = session
                runner.store.audit(app_id, 'terminal.open', {'pid': process.pid, 'isolation': app['settings']['isolation']})
                return session
            except BaseException:
                if process:
                    await runner.kill(process)
                os.close(master)
                raise
            finally:
                os.close(slave)

    def authorized(self):
        store = self.runner.store
        app = store.get('apps', self.app_id)
        permissions = app['settings']['permissions'] if app else {}
        return bool(app and not app['archived'] and permissions.get('execute') and permissions.get('terminal')
                    and store.query('SELECT 1 FROM sessions WHERE digest=? AND expires>?', (self.owner, time.time())))

    def attach(self, owner):
        now = time.monotonic()
        if owner != self.owner or not self.authorized():
            fail('Terminal belongs to another authentication session', 403)
        if self.stop.is_set() or self.process.returncode is not None or now >= self.deadline:
            fail('Terminal session has ended', 409)
        if self.attachment is not None:
            fail('Terminal is already attached', 409)
        if self.detach_deadline is not None and now >= self.detach_deadline:
            fail('Terminal reconnect window elapsed', 409)
        self.attachment = asyncio.Queue(maxsize=OUTPUT_CHUNKS)
        if self.attached_once:
            self.attachment.put_nowait('\r\n[기존 터미널 재연결 · 연결이 끊긴 동안의 출력은 보관하지 않습니다]\r\n')
            self.runner.store.audit(self.app_id, 'terminal.reattach', {})
        self.attached_once = True
        self.detach_deadline = None
        return self.attachment

    def detach(self, attachment):
        if self.attachment is attachment:
            self.attachment = None
            self.detach_deadline = time.monotonic() + RECONNECT_GRACE_SECONDS

    def request_close(self, reason):
        if not self.stop.is_set():
            self.reason = reason
            self.stop.set()

    async def close(self, reason):
        self.request_close(reason)
        await asyncio.shield(self.lifetime)

    def _read_output(self):
        try:
            chunk = os.read(self.master, OUTPUT_CHUNK_BYTES)
        except BlockingIOError:
            return
        except OSError:
            chunk = b''
        if not chunk:
            asyncio.get_running_loop().remove_reader(self.master)
            self.request_close('process_exit')
            return
        value = self.decoder.decode(chunk)
        if self.attachment is None or not value:
            return
        if self.attachment.full():
            self.request_close('output_backpressure')
            return
        self.attachment.put_nowait(self.runner.clean(value, self.app_id))

    async def _lifetime(self):
        loop = asyncio.get_running_loop()
        loop.add_reader(self.master, self._read_output)
        try:
            while not self.stop.is_set():
                now = time.monotonic()
                if self.process.returncode is not None:
                    self.request_close('process_exit')
                elif self.monitor.done():
                    self.request_close('resource_limit')
                elif not self.authorized():
                    self.request_close('permission_revoked')
                elif now >= self.deadline:
                    self.request_close('session_timeout')
                elif self.detach_deadline is not None and now >= self.detach_deadline:
                    self.request_close('reconnect_timeout')
                else:
                    until = min(self.deadline, self.detach_deadline or self.deadline)
                    try:
                        await asyncio.wait_for(self.stop.wait(), min(AUTH_CHECK_SECONDS, until - now))
                    except TimeoutError:
                        pass
        finally:
            self.stop.set()
            self.monitor.cancel()
            await asyncio.gather(self.monitor, return_exceptions=True)
            loop.remove_reader(self.master)
            try:
                await self.runner.kill(self.process)
            finally:
                os.close(self.master)
                self.runner.terminals.pop(self.app_id, None)
                self.runner.store.audit(self.app_id, 'terminal.close', {'reason': self.reason})

    async def _receive(self, websocket):
        while not self.stop.is_set():
            frame = await websocket.receive()
            if frame['type'] == 'websocket.disconnect':
                return
            payload = frame.get('text')
            if not isinstance(payload, str) or len(payload) > 128 * 1024:
                return
            message = json.loads(payload)
            if self.stop.is_set():
                return
            if not self.authorized():
                self.request_close('permission_revoked')
                return
            if not isinstance(message, dict):
                return
            kind = message.get('type')
            if kind == 'close':
                self.request_close('operator_close')
                return
            if kind == 'resize':
                cols, rows = message.get('cols'), message.get('rows')
                if type(cols) is int and type(rows) is int and 1 <= cols <= 500 and 1 <= rows <= 200:
                    fcntl.ioctl(self.master, termios.TIOCSWINSZ, struct.pack('HHHH', rows, cols, 0, 0))
            if kind == 'input' and isinstance(message.get('data'), str) and len(message['data']) <= 16384:
                data = message['data'].encode()
                deadline = time.monotonic() + .5
                while data and not self.stop.is_set():
                    try:
                        data = data[os.write(self.master, data):]
                    except BlockingIOError:
                        if time.monotonic() >= deadline:
                            self.request_close('input_backpressure')
                            return
                        await asyncio.sleep(.02)

    async def serve(self, websocket, owner):
        output = self.attach(owner)
        tasks = []
        try:
            await websocket.accept()

            async def send():
                while not self.stop.is_set():
                    await websocket.send_text(await output.get())

            tasks = [asyncio.create_task(coro) for coro in (send(), self._receive(websocket), self.stop.wait())]
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                task.result()
        except (WebSocketDisconnect, OSError, RuntimeError, ValueError):
            pass
        finally:
            self.detach(output)
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            try:
                await websocket.close()
            except (WebSocketDisconnect, OSError, RuntimeError):
                pass
