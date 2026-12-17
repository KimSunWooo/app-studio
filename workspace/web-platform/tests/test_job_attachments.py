import base64
import io
import json
import shutil
import sys
from pathlib import Path
from textwrap import dedent

import pytest
from PIL import Image, PngImagePlugin

from test_backend import configure, fixture, wait_job


def attachment(name, value):
    return {'name': name, 'content_base64': base64.b64encode(value).decode('ascii')}


def attachment_image():
    output = io.BytesIO()
    info = PngImagePlugin.PngInfo()
    info.add_text('private-metadata', 'fixture-image-metadata')
    Image.new('RGB', (12, 8), 'navy').save(output, format='PNG', pnginfo=info)
    return output.getvalue()


def attachment_pdf(text='fixture PDF reference', pages=1):
    text = text.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)')
    stream = f'BT /F1 12 Tf 20 720 Td ({text}) Tj ET'.encode('ascii')
    kids = ' '.join(f'{index} 0 R' for index in range(5, 5 + pages))
    objects = [b'<< /Type /Catalog /Pages 2 0 R >>',
               f'<< /Type /Pages /Kids [{kids}] /Count {pages} >>'.encode(),
               b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
               b'<< /Length ' + str(len(stream)).encode() + b' >>\nstream\n' + stream + b'\nendstream']
    objects.extend([b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] '
                    b'/Resources << /Font << /F1 3 0 R >> >> /Contents 4 0 R >>'] * pages)
    output = bytearray(b'%PDF-1.4\n')
    offsets = []
    for index, item in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f'{index} 0 obj\n'.encode() + item + b'\nendobj\n')
    xref = len(output)
    output.extend(f'xref\n0 {len(objects) + 1}\n0000000000 65535 f \n'.encode())
    for offset in offsets:
        output.extend(f'{offset:010} 00000 n \n'.encode())
    output.extend(f'trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n'.encode())
    return bytes(output)


@pytest.fixture
def codex_receipts(monkeypatch, tmp_path):
    receipts = tmp_path / 'cli-receipts.jsonl'
    executable = tmp_path / 'fixture-codex'
    executable.write_text(f'#!{sys.executable}\n' + dedent('''\
        import json
        from pathlib import Path
        import os
        import sys

        args = sys.argv[1:]
        if 'mcp' in args and 'list' in args:
            print('[]')
            raise SystemExit(0)
        prompt = sys.stdin.read()
        image_files = []
        for offset, item in enumerate(args):
            if item == '--image':
                image_files.append(args[offset + 1])
            elif item.startswith('--image='):
                image_files.append(item.partition('=')[2])
        with Path(RECEIPT_PATH).open('a') as receipts:
            receipts.write(json.dumps({'prompt': prompt, 'cwd': str(Path.cwd()), 'args': args,
                'image_files': image_files,
                'working_images': all(Path(path).read_bytes().startswith(b'\\x89PNG')
                    and b'fixture-image-metadata' not in Path(path).read_bytes() for path in image_files)}) + '\\n')
        print(json.dumps({'type': 'thread.started', 'thread_id': f'fixture-attach-{os.getpid()}'}))
        print(json.dumps({'type': 'item.completed', 'item': {'type': 'agent_message', 'id': 'reply',
                                                           'text': '참고 자료를 확인했습니다.'}}))
        if 'retry-fixture-request' in prompt and 'resume' not in args:
            raise SystemExit(1)
        ''').replace('RECEIPT_PATH', repr(str(receipts))))
    executable.chmod(0o700)
    original = shutil.which
    monkeypatch.setattr(shutil, 'which', lambda name: str(executable) if name == 'codex' else original(name))
    return receipts


def test_managed_agents_read_uploads_without_writing_project_or_exposing_bytes(fixture, codex_receipts):
    client, _, app, root = fixture
    prefix = f'/api/apps/{app["id"]}'
    configure(client, app, permissions={'ai': True, 'edit': True, 'execute': True}, isolation='trusted',
              test_command=[sys.executable, '-c', 'pass'])
    text = ('첨부 근거 첫 줄\n첨부 근거 둘째 줄\nAPI_KEY=fixture-token-to-redact\n'
            'KIS_PAPER_APP_KEY="fixture-broker-key"\nKIS_APPKEY=fixture-other-key')
    files = [attachment('인수 기준.md', text.encode()), attachment('오류 화면.png', attachment_image())]
    queued = client.post(prefix + '/jobs', json={'kind': 'orchestrate', 'prompt': '첨부 자료를 확인해 주세요.', 'attachments': files})
    assert queued.status_code == 202, queued.text
    job = wait_job(client, app['id'], queued.json()['id'])
    assert job['status'] == 'succeeded'
    assert job['prompt'] == '첨부 자료를 확인해 주세요.'
    assert [item['name'] for item in job['attachments']] == ['인수 기준.md', '오류 화면.png']
    assert all(item.keys() == {'name', 'media_type', 'size_bytes'} for item in job['attachments'])
    calls = [json.loads(line) for line in codex_receipts.read_text().splitlines()]
    assert len(calls) == 3
    for call, role in zip(calls, ('product_planner', 'backend_developer', 'qa_reviewer'), strict=True):
        assert f'Role: {role}' in call['prompt']
        assert all(value in call['prompt'] for value in ('첨부 근거 첫 줄', '첨부 근거 둘째 줄', '[REDACTED]'))
        assert not any(secret in call['prompt'] for secret in ('fixture-token-to-redact', 'fixture-broker-key', 'fixture-other-key'))
        assert call['cwd'] == str(root)
        assert call['working_images'] and len(call['image_files']) == 1
        saved_path = Path(call['image_files'][0])
        assert not saved_path.is_relative_to(root) and not saved_path.exists()
    for value in (files[0]['content_base64'], files[1]['content_base64'], '첨부 근거 첫 줄', 'fixture-token-to-redact'):
        assert value not in queued.text
        assert value not in client.get(f'{prefix}/jobs/{job["id"]}').text
    assert job['changed_files'] == []


def test_retry_reuses_reference_files_in_the_same_project(fixture, codex_receipts, tmp_path):
    client, _, app, _ = fixture
    prefix = f'/api/apps/{app["id"]}'
    configure(client, app, permissions={'ai': True, 'edit': True}, isolation='trusted')
    references = [attachment('statement.txt', b'fixture reference for retry'),
                  attachment('view.png', attachment_image())]
    initial = client.post(prefix + '/jobs', json={'kind': 'ai', 'agent': 'backend_developer',
                                                'prompt': 'retry-fixture-request', 'attachments': references})
    assert initial.status_code == 202, initial.text
    failed = wait_job(client, app['id'], initial.json()['id'])
    assert failed['status'] == 'failed'
    other = tmp_path / 'other-project'
    other.mkdir()
    registered = client.post('/api/apps', json={'name': 'Other fixture', 'path': str(other)})
    assert registered.status_code == 201, registered.text
    other_prefix = f'/api/apps/{registered.json()["id"]}'
    assert client.post(other_prefix + '/jobs', json={'retry_of': failed['id']}).status_code == 404
    replacement = client.post(prefix + '/jobs', json={'retry_of': failed['id'],
                                                     'attachments': [attachment('replacement.txt', b'not authorized')]})
    assert replacement.status_code in (409, 422)
    retry = client.post(prefix + '/jobs', json={'retry_of': failed['id']})
    assert retry.status_code == 202, retry.text
    job = wait_job(client, app['id'], retry.json()['id'])
    assert job['status'] == 'succeeded' and job['attachments'] == failed['attachments']
    initial_call, retry_call = [json.loads(line) for line in codex_receipts.read_text().splitlines()]
    for call in (initial_call, retry_call):
        assert 'fixture reference for retry' in call['prompt']
        assert call['working_images'] and len(call['image_files']) == 1
    assert 'resume' in retry_call['args'] and failed['session_id'] in retry_call['args']


@pytest.mark.parametrize('files', [
    [{'name': 'notes.txt', 'content_base64': 'RAW_PRIVATE_FIXTURE_DATA!:not-base64'}],
    [attachment('../secrets.txt', b'RAW_PRIVATE_FIXTURE_DATA')],
    [attachment('.env', b'RAW_PRIVATE_FIXTURE_DATA')],
    [attachment('paper.env.txt', b'RAW_PRIVATE_FIXTURE_DATA')],
    [attachment('fake.png', b'RAW_PRIVATE_FIXTURE_DATA')],
    [attachment('data.txt', b'RAW_PRIVATE_FIXTURE_DATA\x00\xff')],
    [{'name': ['wrong-shape'], 'content_base64': 'RAW_PRIVATE_FIXTURE_DATA'}],
    [attachment(f'{n}.txt', b'RAW_PRIVATE_FIXTURE_DATA') for n in range(6)],
    [attachment('large.txt', b'a' * (128 * 1024 + 1))],
])
def test_attachment_validation_does_not_echo_data_or_create_jobs(fixture, files):
    client, _, app, _ = fixture
    prefix = f'/api/apps/{app["id"]}'
    configure(client, app, permissions={'ai': True, 'edit': True}, isolation='trusted')
    response = client.post(prefix + '/jobs', json={'kind': 'ai', 'prompt': '자료 확인', 'attachments': files})
    assert response.status_code in (400, 413, 415, 422), response.text
    assert 'RAW_PRIVATE_FIXTURE_DATA' not in response.text
    assert client.get(prefix + '/jobs?view=history').json() == []


def test_attachment_json_broker_credentials_are_masked_before_persistence(fixture, codex_receipts):
    client, service, app, _ = fixture
    configure(client, app, permissions={'ai': True}, isolation='trusted')
    files = [attachment('표본.json', b'{"broker":{"appkey":"private-broker-id","appsecret":"private-broker-secret"},"name":"fixture"}')]
    queued = client.post(f'/api/apps/{app["id"]}/jobs', json={'kind': 'ai', 'prompt': '자료 확인', 'attachments': files})
    assert queued.status_code == 202
    job = wait_job(client, app['id'], queued.json()['id'])
    assert job['status'] == 'succeeded'
    stored = service.state.store.job_attachments(app['id'], job['id'])[0]['content']
    assert json.loads(stored) == {'broker': {'appkey': '[REDACTED]', 'appsecret': '[REDACTED]'}, 'name': 'fixture'}


def test_attachment_stdin_stall_respects_wall_clock_limit(fixture, monkeypatch, tmp_path):
    client, service, app, _ = fixture
    configure(client, app, permissions={'ai': True}, isolation='trusted', timeout_seconds=1)
    executable = tmp_path / 'codex-waits-without-reading'
    executable.write_text(f'#!{sys.executable}\nimport sys,time\nif "mcp" in sys.argv:\n print("[]")\n sys.exit(0)\ntime.sleep(60)\n')
    executable.chmod(0o700)
    original = shutil.which
    monkeypatch.setattr(shutil, 'which', lambda name: str(executable) if name == 'codex' else original(name))
    queued = client.post(f'/api/apps/{app["id"]}/jobs', json={
        'kind': 'ai', 'prompt': '자료 확인', 'attachments': [attachment('large.txt', b'\t' * (128 * 1024))],
    })
    assert queued.status_code == 202
    job = wait_job(client, app['id'], queued.json()['id'], timeout=5)
    assert job['status'] == 'failed' and job['exit_code'] == 124
    assert job['id'] not in service.state.runner.processes


def test_pdf_reference_text_reaches_agents_and_is_reused_when_resumed(fixture, codex_receipts):
    client, service, app, root = fixture
    prefix = f'/api/apps/{app["id"]}'
    configure(client, app, permissions={'ai': True}, isolation='trusted')
    pdf = attachment_pdf('fixture PDF reference API_KEY=fixture-pdf-secret')
    file = attachment('인수 문서.PDF', pdf)
    queued = client.post(prefix + '/jobs', json={'kind': 'ai', 'agent': 'backend_developer',
                                               'prompt': 'retry-fixture-request', 'attachments': [file]})
    assert queued.status_code == 202, queued.text
    failed = wait_job(client, app['id'], queued.json()['id'])
    assert failed['status'] == 'failed'
    assert failed['attachments'] == [{'name': '인수 문서.PDF', 'media_type': 'application/pdf', 'size_bytes': len(pdf)}]
    raw_reference = service.state.store.job_attachments(app['id'], failed['id'])[0]['content']
    assert b'fixture PDF reference' in raw_reference and b'fixture-pdf-secret' not in raw_reference
    assert not raw_reference.startswith(b'%PDF')
    assert file['content_base64'] not in queued.text
    assert 'fixture PDF reference' not in client.get(f'{prefix}/jobs/{failed["id"]}').text

    retried = client.post(prefix + '/jobs', json={'retry_of': failed['id']})
    assert retried.status_code == 202, retried.text
    job = wait_job(client, app['id'], retried.json()['id'])
    assert job['status'] == 'succeeded' and job['changed_files'] == []
    initial_call, retry_call = [json.loads(line) for line in codex_receipts.read_text().splitlines()]
    assert 'resume' in retry_call['args']
    for call in (initial_call, retry_call):
        assert call['cwd'] == str(root) and call['image_files'] == []
        assert 'fixture PDF reference API_KEY=[REDACTED]' in call['prompt']
        assert '인수 문서.PDF' in call['prompt']
        assert 'fixture-pdf-secret' not in call['prompt']


def test_scanned_pdf_becomes_a_bounded_temporary_image_for_codex(fixture, codex_receipts):
    client, _, app, root = fixture
    configure(client, app, permissions={'ai': True}, isolation='trusted')
    scan = io.BytesIO()
    Image.new('RGB', (200, 150), 'navy').save(scan, format='PDF')
    queued = client.post(f'/api/apps/{app["id"]}/jobs', json={'kind': 'ai', 'prompt': '스캔 문서를 확인하세요.',
                                                          'attachments': [attachment('스캔.pdf', scan.getvalue())]})
    assert queued.status_code == 202, queued.text
    job = wait_job(client, app['id'], queued.json()['id'])
    assert job['status'] == 'succeeded' and job['changed_files'] == []
    [call] = [json.loads(line) for line in codex_receipts.read_text().splitlines()]
    [image_file] = call['image_files']
    assert call['working_images'] and '스캔.pdf' in call['prompt']
    assert not Path(image_file).is_relative_to(root) and not Path(image_file).exists()


@pytest.mark.parametrize(('data', 'status'), [(b'%PDF-1.4\nmalformed PDF fixture\n%%EOF', 415),
                                           (attachment_pdf(pages=21), 413)])
def test_invalid_or_oversized_pdf_does_not_create_a_job(fixture, data, status):
    client, _, app, _ = fixture
    configure(client, app, permissions={'ai': True}, isolation='trusted')
    prefix = f'/api/apps/{app["id"]}'
    response = client.post(prefix + '/jobs', json={'kind': 'ai', 'prompt': '자료 확인',
                                                  'attachments': [attachment('오류.pdf', data)]})
    assert response.status_code == status, response.text
    assert 'malformed PDF fixture' not in response.text
    assert client.get(prefix + '/jobs?view=history').json() == []
