"""Bounded local copies of file contents displaced by the web editor."""
import re

from .security import MAX_FILE, digest, fail, read_bytes
from .store import now

MAX_PER_FILE = 10
MAX_PER_PROJECT = 128
MAX_PROJECT_BYTES = 16 * 1024 * 1024
PRIVATE_KEY = re.compile(r'-----BEGIN [A-Z0-9 ]*PRIVATE KEY(?: BLOCK)?-----')


class FileVersions:
    def __init__(self, store, clean):
        self.store = store
        self.clean = clean

    def _eligible_text(self, app_id, data):
        try:
            content = data.decode('utf-8')
        except UnicodeDecodeError:
            return None
        if '\x00' in content or PRIVATE_KEY.search(content) or self.clean(content, app_id) != content:
            return None
        return content

    def preserve(self, app, path, expected, replacement, *, required=False):
        previous = read_bytes(app['path'], path)
        if digest(previous) != expected:
            fail('File changed since it was opened. Reload and compare before saving.', 409)
        if previous == replacement:
            return
        app_id = app['id']
        if self._eligible_text(app_id, previous) is None:
            if required:
                fail('The current file cannot be safely preserved for undo. Restore was not applied.', 422)
            return
        # Commit the old contents first. An interrupted write still leaves a
        # recoverable snapshot, and a storage failure cannot erase the file.
        with self.store.lock, self.store.db:
            db = self.store.db
            db.execute('INSERT INTO file_versions(app_id,path,etag,content,created_at) VALUES(?,?,?,?,?)',
                       (app_id, path, expected, previous, now()))
            db.execute('''DELETE FROM file_versions WHERE id IN (
                SELECT id FROM file_versions WHERE app_id=? AND path=? ORDER BY id DESC LIMIT -1 OFFSET ?
            )''', (app_id, path, MAX_PER_FILE))
            db.execute('''DELETE FROM file_versions WHERE id IN (
                SELECT id FROM (
                    SELECT id, row_number() OVER (ORDER BY id DESC) AS number,
                           sum(length(content)) OVER (ORDER BY id DESC) AS total
                    FROM file_versions WHERE app_id=?
                ) WHERE number>? OR total>?
            )''', (app_id, MAX_PER_PROJECT, MAX_PROJECT_BYTES))

    def list(self, app, path):
        read_bytes(app['path'], path)
        return self.store.query('''SELECT id,path,etag,length(content) AS size_bytes,created_at
                                   FROM file_versions WHERE app_id=? AND path=? ORDER BY id DESC''',
                                (app['id'], path))

    def get(self, app, path, version_id):
        read_bytes(app['path'], path)
        if not 0 < version_id < 2 ** 63:
            fail('File version is unavailable or has expired', 404)
        rows = self.store.query('''SELECT id,path,etag,content,created_at
                                  FROM file_versions WHERE app_id=? AND path=? AND id=?''',
                                (app['id'], path, version_id))
        if not rows:
            fail('File version is unavailable or has expired', 404)
        row = rows[0]
        data = row['content']
        if not isinstance(data, bytes) or len(data) > MAX_FILE or digest(data) != row['etag']:
            fail('File version could not be verified', 409)
        content = self._eligible_text(app['id'], data)
        if content is None:
            fail('File version cannot be exposed safely', 403)
        return {**row, 'content': content}
