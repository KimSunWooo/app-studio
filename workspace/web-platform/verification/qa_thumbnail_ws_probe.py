"""Check thumbnail network policy against a second QA-owned loopback listener."""
import http.server
import json
import os
from pathlib import Path
import socketserver
import tempfile
import threading
import time

from fastapi.testclient import TestClient
from backend.main import create_app

PLATFORM = Path(__file__).resolve().parents[1]
os.environ.setdefault('PLAYWRIGHT_BROWSERS_PATH', str(PLATFORM / 'data/browsers'))
base = PLATFORM / 'docs/evidence'
connections = []


class Listener(socketserver.BaseRequestHandler):
    def handle(self):
        value = self.request.recv(8192)
        connections.append('upgrade: websocket' in value.decode(errors='replace').lower())
        self.request.sendall(b'HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')


with socketserver.TCPServer(('127.0.0.1', 0), Listener) as server:
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    ws_port = server.server_address[1]
    with tempfile.TemporaryDirectory(prefix='qa-thumbnail-', dir=base) as temporary:
        root = Path(temporary) / 'project'
        root.mkdir()
        (root / 'index.html').write_text('<!doctype html><h1>QA capture fixture</h1><script>new WebSocket("ws://127.0.0.1:' + str(ws_port) + '/qa-controlled-target")</script>')
        app = create_app(Path(temporary) / 'control', testing=True)
        with TestClient(app, headers={'origin': 'http://testserver'}) as client:
            assert client.post('/api/auth/login', json={'token': app.state.auth.token}).status_code == 200
            item = client.post('/api/apps', json={'name': 'WS route QA', 'path': str(root)}).json()
            prefix = f'/api/apps/{item["id"]}'
            result = client.patch(prefix, json={'settings': {'permissions': {'execute': True}, 'isolation': 'trusted', 'dev_command': ['/usr/bin/python3', '-m', 'http.server', '{port}', '--bind', '127.0.0.1']}, 'confirm_permissions': True})
            assert result.status_code == 200
            preview = client.post(prefix + '/preview/start')
            assert preview.status_code == 200
            for _ in range(20):
                if client.get(prefix + '/preview').json()['healthy']:
                    break
                time.sleep(.1)
            captured = client.post(prefix + '/thumbnail', json={'environment': 'development'})
            client.post(prefix + '/preview/stop')
            report = {'capture_http_status': captured.status_code, 'cross_port_websocket_connection_observed': any(connections), 'controlled_listener_handshakes': len(connections), 'scope': 'only disposable fixture and QA-owned loopback listener; no external host or credentials'}
            print(json.dumps(report, indent=2))
            (base / 'qa-thumbnail-ws-probe.json').write_text(json.dumps(report, indent=2))
    server.shutdown()
    thread.join(timeout=2)
