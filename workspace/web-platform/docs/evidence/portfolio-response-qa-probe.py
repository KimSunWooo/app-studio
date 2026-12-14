"""Independent App Studio response projection and SSE route checks using local fixtures."""

import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from starlette.requests import Request

from backend.job_response import observe_response
from backend.main import create_app
from backend.projects import register


async def check(control):
    application = create_app(control / 'data', testing=True)
    store = application.state.store
    root = control / 'source'
    root.mkdir()
    app = register(store, dict(name='Local QA fixture', path=str(root), kind='cli'))
    app_id = app['id']
    route_path = f'/api/apps/{app_id}'
    agent_reply = (
        '## 작업 결과\n'
        '기존 정책을 확인했습니다.\n'
        'Codex 이벤트: {"type":"thread.started","thread_id":"qa-canary"}\n'
        '실행 명령: git status --short\n'
        'Stack trace: java.lang.RuntimeException: fixture-failure\n'
        '파일은 /srv/private/fixture.txt입니다.'
    )
    job = dict(id='job-qa', app_id=app_id, kind='ai', status='running', agent='backend_developer',
               response_messages=[])
    update = dict(type='item.completed', item=dict(type='agent_message', id='qa-item', text=agent_reply))
    clean = lambda value: application.state.runner.clean(value, app_id)
    observe_response(job, update, clean)
    job['output'] = json.dumps(update)
    store.put('jobs', job)
    initial = store.event(app_id, 'job.running', {'internal': 'qa-running'}, job['id'])
    output = store.event(app_id, 'output', {'text': 'qa-command-output'}, job['id'])
    response = store.event(app_id, 'job.response', {}, job['id'])
    route = next(route for route in application.routes if route.path == '/api/apps/{app_id}/events')

    async def route_events(view, after, last_event_id, expected):
        headers = [(b'cookie', session_cookie.encode()), (b'last-event-id', str(last_event_id).encode())]
        request = Request(dict(type='http', headers=headers), receive=lambda: asyncio.sleep(30))
        stream = await route.endpoint(app_id=app_id, request=request, view=view, after=after)
        try:
            result = []
            for _ in range(expected):
                event = await asyncio.wait_for(anext(stream.body_iterator), timeout=2)
                event_id, body = event.strip().splitlines()
                value = json.loads(body.removeprefix('data: '))
                assert value['id'] == int(event_id.removeprefix('id: '))
                result.append(value)
            return result
        finally:
            await stream.body_iterator.aclose()

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application),
                                 base_url='http://testserver', headers={'origin': 'http://testserver'}) as client:
        assert (await client.get(route_path + '/logs')).status_code == 401
        assert (await client.get(route_path + '/events')).status_code == 401
        assert (await client.post('/api/auth/login', json={'token': application.state.auth.token})).status_code == 200
        session_cookie = '; '.join(f'{key}={value}' for key, value in client.cookies.items())
        summary = await route_events('summary', 0, 0, 2)
        assert [row['id'] for row in summary] == [initial['id'], response['id']]
        assert all(row['data'] == {} for row in summary)
        assert await route_events('summary', 0, output['id'], 1) == [summary[1]]
        assert await route_events('summary', output['id'], 0, 1) == [summary[1]]
        assert await route_events('raw', 0, initial['id'], 2) == [output, response]
        logs = await client.get(route_path + '/logs')
        assert output in logs.json()
        print('PASS authenticated logs, SSE payload shaping, Last-Event-ID and stored cursor continuity')

        detail = await client.get(route_path + '/jobs/' + job['id'])
        assert detail.status_code == 200
        assert 'qa-canary' in detail.json()['output']
        text = detail.json()['user_response']['messages'][0]['text']
        assert '기존 정책을 확인했습니다.' in text
        leak = False
        for label, marker in (
            ('embedded event JSON', '{"type":"thread.started"'),
            ('unrequested shell command', 'git status --short'),
            ('error details', 'java.lang.RuntimeException'),
            ('local absolute path', '/srv/private/fixture.txt'),
        ):
            visible = marker in text
            print(f'{"FAIL" if visible else "PASS"} default response omission: {label}')
            leak |= visible
    store.db.close()
    return int(leak)


if __name__ == '__main__':
    with TemporaryDirectory(prefix='portfolio-response-qa-') as directory:
        raise SystemExit(asyncio.run(check(Path(directory))))
