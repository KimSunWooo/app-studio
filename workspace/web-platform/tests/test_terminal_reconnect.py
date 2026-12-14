"""PTY integration checks with harmless commands in an owned temporary root."""
import re
import time

import pytest
from starlette.websockets import WebSocketDisconnect

from backend import terminal_sessions
from test_backend import configure, fixture  # noqa: F401


def shell_identity(ws):
    # Match expanded output, never the shell echo of our input.
    ws.send_json({'type': 'input', 'data': "printf '\\nPTY_ID=%s:%s\\n' \"$$\" \"$marker\"\r"})
    output = ''
    while (found := re.search(r'\nPTY_ID=(\d+):([^\r\n]*)\r?\n', output)) is None:
        output += ws.receive_text()
    return int(found[1]), found[2]


def await_terminal_end(runner, app_id):
    deadline = time.monotonic() + 5
    while app_id in runner.terminals and time.monotonic() < deadline:
        time.sleep(.02)
    assert app_id not in runner.terminals


def await_websocket_close(ws):
    # Bash may already have sent a prompt after the previous command output.
    # A malformed message must close the socket even if text was still in flight.
    with pytest.raises(WebSocketDisconnect):
        for _ in range(terminal_sessions.OUTPUT_CHUNKS + 2):
            ws.receive_text()


def test_actual_pty_reattach_keeps_shell_and_enforces_owner_and_project(fixture):
    client, application, item, _ = fixture
    runner = application.state.runner
    url = f'/api/apps/{item["id"]}/terminal'
    configure(client, item, permissions={'terminal': True, 'execute': True}, isolation='trusted')
    owner = client.cookies['studio_session']
    with client.websocket_connect(url) as ws:
        ws.send_json({'type': 'input', 'data': 'marker=local_fixture\r'})
        pid, value = shell_identity(ws)
        assert value == 'local_fixture'
        session = runner.terminals[item['id']]
        assert session.process.pid == pid
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(url):
                pytest.fail('Concurrent attachment must be rejected')
    assert session.process.returncode is None
    assert client.post('/api/auth/login', json={'token': application.state.auth.token}).status_code == 200
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(url + '?resume=true'):
            pytest.fail('A different authentication session must not attach')
    assert client.delete(url).status_code == 403
    owner_headers = {'Cookie': f'studio_session={owner}'}
    # Resume-only cannot create a terminal on another project.
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect('/api/apps/not-the-project/terminal?resume=true', headers=owner_headers):
            pytest.fail('Another project must not expose the original shell')
    with client.websocket_connect(url + '?resume=true', headers=owner_headers) as ws:
        assert shell_identity(ws) == (pid, value)
        ws.send_bytes(b'non-text terminal frame')
        await_websocket_close(ws)
    stopped = client.delete(url, headers=owner_headers)
    assert stopped.status_code == 200 and stopped.json() == {'terminated': True}
    assert session.process.returncode is not None
    assert item['id'] not in runner.terminals
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(url + '?resume=true', headers=owner_headers):
            pytest.fail('Resume-only must not replace an explicitly closed shell')
    events = application.state.store.events(item['id'])
    assert not any('local_fixture' in str(event['data']) for event in events)


def test_terminal_settings_revoke_and_disconnect_expire(fixture, monkeypatch):
    client, application, item, _ = fixture
    runner = application.state.runner
    monkeypatch.setattr(terminal_sessions, 'RECONNECT_GRACE_SECONDS', .15)
    url = f'/api/apps/{item["id"]}/terminal'
    configure(client, item, permissions={'terminal': True, 'execute': True}, isolation='trusted')
    with client.websocket_connect(url) as ws:
        shell_identity(ws)
        session = runner.terminals[item['id']]
        assert client.patch(f'/api/apps/{item["id"]}', json={'name': 'Unrelated edit'}).status_code == 409
        assert client.patch(f'/api/apps/{item["id"]}',
            json={'settings': {'permissions': {'terminal': False, 'git_write': True}}, 'confirm_permissions': True}).status_code == 409
        result = client.patch(f'/api/apps/{item["id"]}', json={'name': item['name'], 'settings': {'permissions': {'terminal': False}}})
        assert result.status_code == 200 and not result.json()['settings']['permissions']['terminal']
        await_websocket_close(ws)
    assert session.process.returncode is not None
    assert item['id'] not in runner.terminals
    configure(client, item, permissions={'terminal': True})
    with client.websocket_connect(url) as ws:
        shell_identity(ws)
        session = runner.terminals[item['id']]
    await_terminal_end(runner, item['id'])
    assert session.process.returncode is not None
    assert session.reason == 'reconnect_timeout'


def test_detached_terminal_ends_on_backend_shutdown(fixture):
    client, application, item, _ = fixture
    runner = application.state.runner
    configure(client, item, permissions={'terminal': True, 'execute': True}, isolation='trusted')
    with client.websocket_connect(f'/api/apps/{item["id"]}/terminal') as ws:
        shell_identity(ws)
        session = runner.terminals[item['id']]
    client.portal.call(runner.close)
    assert session.process.returncode is not None and session.reason == 'backend_shutdown'
    assert not runner.terminals
