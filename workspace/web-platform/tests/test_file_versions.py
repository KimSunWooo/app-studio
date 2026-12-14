import asyncio

import httpx

from backend.file_versions import MAX_PER_FILE
from backend.main import create_app


def test_editor_versions_restore_boundary_and_undo(tmp_path):
    async def check():
        root = tmp_path / 'one'
        other = tmp_path / 'two'
        root.mkdir()
        other.mkdir()
        for directory in (root, other):
            (directory / 'main.txt').write_text('first\n')
        (root / 'other.txt').write_text('another path\n')
        (root / '.env').write_text('private\n')
        app = create_app(tmp_path / 'state', testing=True)
        store = app.state.store
        try:
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url='http://testserver', headers={'Origin': 'http://testserver'},
            ) as client:
                assert (await client.post('/api/auth/login', json={'token': app.state.auth.token})).status_code == 200
                prefixes = []
                for directory in (root, other):
                    response = await client.post('/api/apps', json={'name': directory.name, 'path': str(directory)})
                    assert response.status_code == 201, response.text
                    prefixes.append('/api/apps/' + response.json()['id'])
                prefix, sibling = prefixes
                assert (await client.patch(prefix, json={
                    'settings': {'permissions': {'edit': True}}, 'confirm_permissions': True,
                })).status_code == 200
                query = {'path': 'main.txt'}
                initial = (await client.get(prefix + '/file', params=query)).json()
                saved = await client.put(prefix + '/file', json={**query, 'etag': initial['etag'], 'content': 'second\n'})
                assert saved.status_code == 200
                versions = (await client.get(prefix + '/file/versions', params=query)).json()
                assert len(versions) == 1 and versions[0]['etag'] == initial['etag'] and 'content' not in versions[0]
                version_id = versions[0]['id']
                url = f'/file/versions/{version_id}'
                assert (await client.get(prefix + url, params=query)).json()['content'] == 'first\n'
                assert (await client.get(sibling + url, params=query)).status_code == 404
                assert (await client.get(prefix + url, params={'path': 'other.txt'})).status_code == 404
                (root / 'linked.txt').symlink_to(other / 'main.txt')
                for blocked in ('../two/main.txt', '.env', 'linked.txt'):
                    assert (await client.get(prefix + '/file/versions', params={'path': blocked})).status_code == 403
                restore = {**query, 'etag': saved.json()['etag'], 'version_id': version_id, 'confirmed': True}
                assert (await client.post(prefix + '/file/restore', json={**restore, 'confirmed': False})).status_code == 422
                assert (await client.post(prefix + '/file/restore', json={**restore, 'etag': initial['etag']})).status_code == 409
                assert (root / 'main.txt').read_text() == 'second\n'
                restored = await client.post(prefix + '/file/restore', json=restore)
                assert restored.status_code == 200 and (root / 'main.txt').read_text() == 'first\n'
                undo = (await client.get(prefix + '/file/versions', params=query)).json()[0]
                assert (await client.get(prefix + f'/file/versions/{undo["id"]}', params=query)).json()['content'] == 'second\n'
                assert (await client.patch(prefix, json={
                    'settings': {'permissions': {'edit': False}}, 'confirm_permissions': True,
                })).status_code == 200
                assert (await client.post(prefix + '/file/restore', json={
                    **restore, 'etag': restored.json()['etag'], 'version_id': undo['id'],
                })).status_code == 403
                assert (other / 'main.txt').read_text() == 'first\n'
        finally:
            store.db.close()
    asyncio.run(check())


def test_preserve_skips_credential_contents_and_caps_history(tmp_path):
    from backend.file_versions import FileVersions
    from backend.security import digest, redact
    from backend.store import Store

    root = tmp_path / 'source'
    root.mkdir()
    store = Store(tmp_path / 'state')
    app = {'id': 'test-project', 'path': str(root)}
    store.put('apps', app)
    versions = FileVersions(store, lambda content, _: redact(content))
    path = 'message.txt'
    try:
        private = b'---\n-----BEGIN OPENSSH PRIVATE KEY-----\nfixture-only\n'
        (root / path).write_bytes(private)
        versions.preserve(app, path, digest(private), b'new text')
        assert versions.list(app, path) == []
        for i in range(MAX_PER_FILE + 3):
            old = f'plain text {i}\n'.encode()
            (root / path).write_bytes(old)
            versions.preserve(app, path, digest(old), b'next')
        snapshots = versions.list(app, path)
        assert len(snapshots) == MAX_PER_FILE
        assert snapshots[0]['etag'] == digest(f'plain text {MAX_PER_FILE + 2}\n')
        assert snapshots[-1]['etag'] == digest('plain text 3\n')
    finally:
        store.db.close()
