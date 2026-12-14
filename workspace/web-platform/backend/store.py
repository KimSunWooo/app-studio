"""Small transactional persistence layer. No mutable state lives in browser sessions."""
import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path


HISTORY_FIELDS = (
    'id', 'app_id', 'kind', 'agent', 'prompt', 'status', 'created_at', 'started_at', 'finished_at',
    'exit_code', 'duration_seconds', 'session_id', 'profile', 'autonomy_run_id', 'workflow_phase',
    'hierarchy_task_id', 'usage', 'usage_complete', 'usage_source', 'verification_status',
    'source_fingerprint', 'requested_model', 'observed_model',
)
HISTORY_PHASE_FIELDS = (
    'name', 'kind', 'agent', 'role', 'profile', 'status', 'started_at', 'finished_at', 'exit_code',
    'duration_seconds', 'usage', 'usage_source', 'requested_model', 'model_source', 'observed_model',
)


def _json_fields(column, fields):
    values = []
    for key in fields:
        extract = f"json_extract({column}, '$.{key}')"
        if key == 'usage_complete':
            extract = f"CASE json_type({column}, '$.{key}') WHEN 'true' THEN json('true') WHEN 'false' THEN json('false') END"
        values.append(f"'{key}', {extract}")
    return ', '.join(values)


def now():
    return datetime.now(timezone.utc).isoformat()


def uid():
    return str(uuid.uuid4())


class Store:
    def __init__(self, directory):
        self.directory = Path(directory).resolve()
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(self.directory, 0o700)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(self.directory / 'studio.sqlite3', check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('''
        PRAGMA journal_mode=WAL;
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS apps(id TEXT PRIMARY KEY, root TEXT UNIQUE NOT NULL, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, app_id TEXT NOT NULL REFERENCES apps(id) ON DELETE CASCADE, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY AUTOINCREMENT, app_id TEXT NOT NULL, job_id TEXT, type TEXT NOT NULL, data TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS audits(id TEXT PRIMARY KEY, app_id TEXT, operation TEXT NOT NULL, data TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS approvals(id TEXT PRIMARY KEY, app_id TEXT NOT NULL REFERENCES apps(id) ON DELETE CASCADE, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS deployments(id TEXT PRIMARY KEY, app_id TEXT NOT NULL REFERENCES apps(id) ON DELETE CASCADE, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS edits(id INTEGER PRIMARY KEY AUTOINCREMENT, app_id TEXT NOT NULL, path TEXT NOT NULL, etag TEXT NOT NULL, created_at TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS file_versions(id INTEGER PRIMARY KEY AUTOINCREMENT, app_id TEXT NOT NULL REFERENCES apps(id) ON DELETE CASCADE, path TEXT NOT NULL, etag TEXT NOT NULL, content BLOB NOT NULL, created_at TEXT NOT NULL);
        CREATE INDEX IF NOT EXISTS file_versions_by_path ON file_versions(app_id,path,id);
        CREATE TABLE IF NOT EXISTS sessions(digest TEXT PRIMARY KEY, expires REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS environments(app_id TEXT PRIMARY KEY REFERENCES apps(id) ON DELETE CASCADE, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS autonomy(app_id TEXT PRIMARY KEY REFERENCES apps(id) ON DELETE CASCADE, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS hierarchy_state(app_id TEXT PRIMARY KEY REFERENCES apps(id) ON DELETE CASCADE, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS hierarchy_tasks(id TEXT PRIMARY KEY, app_id TEXT NOT NULL REFERENCES apps(id) ON DELETE CASCADE, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS autonomy_runs(id TEXT PRIMARY KEY, app_id TEXT NOT NULL REFERENCES apps(id) ON DELETE CASCADE, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS autonomy_plans(app_id TEXT NOT NULL REFERENCES apps(id) ON DELETE CASCADE, version INTEGER NOT NULL, data TEXT NOT NULL, PRIMARY KEY(app_id,version));
        CREATE TABLE IF NOT EXISTS autonomy_documents(app_id TEXT NOT NULL REFERENCES apps(id) ON DELETE CASCADE, version INTEGER NOT NULL, key TEXT NOT NULL, data TEXT NOT NULL, PRIMARY KEY(app_id,version,key));
        CREATE TABLE IF NOT EXISTS resources(id INTEGER PRIMARY KEY AUTOINCREMENT, app_id TEXT NOT NULL, kind TEXT NOT NULL, process_id INTEGER NOT NULL, job_id TEXT, rss_bytes INTEGER NOT NULL, child_count INTEGER NOT NULL, cpu_seconds REAL NOT NULL, cpu_percent REAL, created_at TEXT NOT NULL);
        ''')
        self.db.commit()
        os.chmod(self.directory / 'studio.sqlite3', 0o600)

    def query(self, sql, args=()):
        with self.lock:
            return [dict(row) for row in self.db.execute(sql, args).fetchall()]

    def execute(self, sql, args=()):
        with self.lock, self.db:
            return self.db.execute(sql, args).lastrowid

    def items(self, table, app_id=None):
        assert table in {'apps', 'jobs', 'approvals', 'deployments', 'hierarchy_tasks'}
        rows = self.query(f'SELECT data FROM {table}' + (' WHERE app_id=?' if app_id else ''), (app_id,) if app_id else ())
        return [json.loads(row['data']) for row in rows]

    def job_history(self, app_id):
        """Project the list fields inside SQLite; do not ship or parse historic output tails."""
        jobs = _json_fields('jobs.data', HISTORY_FIELDS)
        phases = _json_fields('phase.value', HISTORY_PHASE_FIELDS)
        rows = self.query(f'''
            SELECT json_object({jobs}, 'phases', (
                SELECT json_group_array(json_object({phases}))
                FROM json_each(jobs.data, '$.phases') AS phase
                WHERE phase.type='object'
            )) AS data
            FROM jobs WHERE app_id=?
            ORDER BY json_extract(jobs.data, '$.created_at') DESC, id DESC
        ''', (app_id,))
        return [json.loads(row['data']) for row in rows]

    def get(self, table, item_id):
        assert table in {'apps', 'jobs', 'approvals', 'deployments', 'hierarchy_tasks'}
        rows = self.query(f'SELECT data FROM {table} WHERE id=?', (item_id,))
        return json.loads(rows[0]['data']) if rows else None

    def put(self, table, value):
        assert table in {'apps', 'jobs', 'approvals', 'deployments', 'hierarchy_tasks'}
        with self.lock, self.db:
            if table == 'apps':
                self.db.execute('INSERT INTO apps VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data',
                                (value['id'], value['path'], json.dumps(value)))
            else:
                self.db.execute(f'INSERT INTO {table} VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET data=excluded.data',
                                (value['id'], value['app_id'], json.dumps(value)))
        return value

    def event(self, app_id, kind, data, job_id=None):
        created = now()
        number = self.execute('INSERT INTO events(app_id,job_id,type,data,created_at) VALUES(?,?,?,?,?)',
                              (app_id, job_id, kind, json.dumps(data), created))
        return dict(id=number, app_id=app_id, job_id=job_id, type=kind, data=data, created_at=created)

    def events(self, app_id, after=0, limit=500):
        rows = self.query('SELECT * FROM events WHERE app_id=? AND id>? ORDER BY id LIMIT ?', (app_id, after, limit))
        return [{**row, 'data': json.loads(row['data'])} for row in rows]

    def job_events(self, app_id, job_id, *, after=0, through=None, newest=False, limit=500, search=''):
        clauses = ['app_id=?', 'job_id=?', 'id>?']
        args = [app_id, job_id, after]
        if through is not None:
            clauses.append('id<=?')
            args.append(through)
        if search:
            clauses.append("instr(lower(data || ' ' || type || ' ' || created_at || ' ' || app_id || ' ' || job_id), ?) > 0")
            args.append(json.dumps(search.lower())[1:-1])
        order = 'DESC' if newest else 'ASC'
        rows = self.query(f"SELECT * FROM events WHERE {' AND '.join(clauses)} ORDER BY id {order} LIMIT ?",
                          (*args, limit))
        if newest:
            rows.reverse()
        return [{**row, 'data': json.loads(row['data'])} for row in rows]

    def response_journal(self, app_id, job_id):
        """Read a bounded suffix of saved phase and output events for one detail view."""
        remaining = 4 * 1024 * 1024
        selected = []
        with self.lock:
            rows = self.db.execute('''
                SELECT type, CAST(data AS BLOB) FROM events
                WHERE app_id=? AND job_id=? AND type IN ('phase.start', 'phase.finish', 'output')
                ORDER BY id DESC LIMIT 20000
            ''', (app_id, job_id))
            try:
                for kind, data in rows:
                    remaining -= len(data)
                    if remaining < 0:
                        break
                    selected.append((kind, data))
            finally:
                rows.close()
        journal = []
        for kind, data in reversed(selected):
            try:
                journal.append((kind, json.loads(data)))
            except (ValueError, UnicodeError, RecursionError):
                journal.append(('gap', None))
        return journal

    def audit(self, app_id, operation, data):
        self.execute('INSERT INTO audits VALUES(?,?,?,?,?)', (uid(), app_id, operation, json.dumps(data), now()))

    def resource(self, sample):
        with self.lock, self.db:
            self.db.execute('INSERT INTO resources(app_id,kind,process_id,job_id,rss_bytes,child_count,cpu_seconds,cpu_percent,created_at) VALUES(?,?,?,?,?,?,?,?,?)',
                            tuple(sample[key] for key in ('app_id','kind','process_id','job_id','rss_bytes','child_count','cpu_seconds','cpu_percent','created_at')))
            self.db.execute('DELETE FROM resources WHERE app_id=? AND id NOT IN (SELECT id FROM resources WHERE app_id=? ORDER BY id DESC LIMIT 360)', (sample['app_id'], sample['app_id']))
