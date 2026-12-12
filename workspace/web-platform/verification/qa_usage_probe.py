"""Synthetic usage-state boundary check; no model invocation or billed request."""
import json
from pathlib import Path
import tempfile

from fastapi.testclient import TestClient
from backend.execution import aggregate_usage
from backend.main import create_app
from backend.store import now, uid

base = Path(__file__).resolve().parents[1] / 'docs/evidence'
with tempfile.TemporaryDirectory(prefix='qa-usage-', dir=base) as temporary:
    root = Path(temporary) / 'project'
    root.mkdir()
    app = create_app(Path(temporary) / 'control', testing=True)
    with TestClient(app, headers={'origin': 'http://testserver'}) as client:
        assert client.post('/api/auth/login', json={'token': app.state.auth.token}).status_code == 200
        item = client.post('/api/apps', json={'name': 'Usage state boundary', 'path': str(root)}).json()
        jobs = []
        for reported in ({}, {'input_tokens': 10, 'output_tokens': 3}):
            job = dict(id=uid(), app_id=item['id'], kind='ai', agent='backend_developer', status='succeeded', created_at=now(),
                       duration_seconds=0, phases=[{'ai': True, 'agent': 'backend_developer', 'usage': reported, 'usage_reports': [reported]}])
            aggregate_usage(job)
            app.state.store.put('jobs', job)
            jobs.append(job)
        result = client.get(f'/api/apps/{item["id"]}/usage')
        assert result.status_code == 200
        usage = result.json()
        role = next(row for row in usage['per_agent'] if row['agent'] == 'backend_developer')
        report = {'source_job_completeness': [job['usage_complete'] for job in jobs], 'project_usage_complete': usage['usage_complete'], 'per_agent_usage_complete': role['usage_complete'], 'reported_phases': role['reported_phases'], 'total_phases': role['total_phases'], 'observed_input_total': role['input_tokens'], 'scope': 'synthetic persisted usage boundary only; no real model execution or billing'}
        print(json.dumps(report, indent=2))
        (base / 'qa-usage-probe.json').write_text(json.dumps(report, indent=2))
