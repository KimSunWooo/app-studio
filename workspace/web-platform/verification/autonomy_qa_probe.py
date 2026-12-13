"""Independent safe fixture checks; AI executor is doubled, never a live-model claim.

Run from the project root with:
PYTHONPATH=tests .venv/bin/python -m pytest -q verification/autonomy_qa_probe.py
"""
import time

from test_backend import fixture, configure
from test_autonomy import double_ai, plan_and_start, prepare, wait
from backend.projects import analyze


def test_qa_edit_permission_is_required_before_automatic_implementation(fixture, monkeypatch):
    client, app, item, root, prefix, approval = plan_and_start(fixture)
    configure(client, item, permissions={'edit': False})
    before = root.joinpath('main.py').read_bytes()
    permissions = client.get(prefix).json()['settings']['permissions']
    assert permissions['ai'] and permissions['execute'] and not permissions['edit']
    double_ai(app, monkeypatch)
    response = client.post(prefix + '/autonomy/start', json=approval)
    if response.status_code == 200 and response.json()['status'] == 'running':
        state = wait(client, prefix, lambda s: bool(s['run']['jobs_submitted']))
        # Observe the fixture state without needing a real model or external data.
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline and root.joinpath('main.py').read_text() != 'value = 2\n':
            time.sleep(.04)
        client.post(prefix + '/autonomy/stop')
        observed = {
            'response_status': response.status_code,
            'run_status': state['run']['status'],
            'jobs_submitted': state['run']['jobs_submitted'],
            'edit_permission': permissions['edit'],
            'fixture_source': root.joinpath('main.py').read_text(),
        }
    else:
        observed = {'response_status': response.status_code, 'detail': response.json()}
    assert response.status_code == 403, observed
    assert root.joinpath('main.py').read_bytes() == before
    assert client.get(prefix + '/jobs').json() == []


def test_qa_generated_artifact_documents_do_not_invalidate_source_analysis(fixture):
    client, app, item, root, prefix = prepare(fixture)
    current = app.state.store.get('apps', item['id'])
    before, _, _ = app.state.autonomy.baseline(current)
    root.joinpath('dist').mkdir()
    root.joinpath('dist/report.md').write_text('Generated build report only.\n')
    after, _, _ = app.state.autonomy.baseline(current)
    assert before['source_fingerprint'] == after['source_fingerprint']
    response = client.post(prefix + '/autonomy/analysis', json={'mode': 'full'})
    assert response.status_code == 200, response.text
    assert response.json()['unchanged'] is True, {
        'source_unchanged': True,
        'doc_digest_changed': before['doc_fingerprint'] != after['doc_fingerprint'],
        'baseline_changed': before['digest'] != after['digest'],
        'unchanged': response.json()['unchanged'],
    }


def test_qa_resume_rechecks_revoked_orchestration_consent(fixture, monkeypatch):
    client, app, item, root, prefix, approval = plan_and_start(fixture)
    role_directory = root / '.codex' / 'agents'
    role_directory.mkdir(parents=True)
    role_directory.joinpath('backend_developer.toml').write_text('instructions = "Safe fixture role"\n')
    current = app.state.store.get('apps', item['id'])
    current['analysis'] = analyze(root)
    assert current['analysis']['agents'] == ['backend_developer']
    app.state.store.put('apps', current)
    configure(client, item, orchestration_opt_in=True)
    # Hold the scheduler at a no-mutation checkpoint; test only consent handling.
    async def no_advance(*args):
        return None
    monkeypatch.setattr(app.state.autonomy, 'advance', no_advance)
    response = client.post(prefix + '/autonomy/start', json=approval)
    assert response.status_code == 200, response.text
    paused = client.post(prefix + '/autonomy/pause')
    assert paused.status_code == 200 and paused.json()['status'] == 'paused', paused.text
    configure(client, item, orchestration_opt_in=False)
    response = client.post(prefix + '/autonomy/resume', json={'confirmed': True})
    client.post(prefix + '/autonomy/stop')
    assert response.status_code in (403, 409), {
        'response_status': response.status_code,
        'resumed_status': response.json().get('status'),
        'orchestration_opt_in': False,
        'owned_agents': current['analysis']['agents'],
    }


def inspect_live():
    """Read the PM-owned isolated service, without changing its projects or jobs."""
    import json
    from pathlib import Path
    import httpx
    from playwright.sync_api import sync_playwright

    project = Path(__file__).resolve().parents[1]
    origin = 'http://127.0.0.1:13000'
    ids = json.loads((project / 'docs/evidence/autonomy-live-results.json').read_text())['app_ids']
    with httpx.Client(base_url=origin, headers={'Origin': origin}, timeout=20) as client:
        login = client.post('/api/auth/login', json={'token': (project / 'data/autonomy-verification/admin-token').read_text().strip()})
        assert login.status_code == 200
        runtime = client.get('/api/runtime')
        assert runtime.status_code == 200 and runtime.json()['backend_port'] == 18765
        report = {'runtime': runtime.json(), 'projects': []}
        for app_id in ids:
            state = client.get(f'/api/apps/{app_id}/autonomy').json()
            docs = client.get(f'/api/apps/{app_id}/autonomy/documents').json()
            jobs = client.get(f'/api/apps/{app_id}/jobs').json()
            assert len(docs) == 8 and len({(d['version'], d['analysis_id']) for d in docs}) == 1
            report['projects'].append({
                'app_id': app_id,
                'analysis_status': state['analysis']['status'],
                'documents': len(docs),
                'generation': docs[0]['analysis_id'],
                'document_version': docs[0]['version'],
                'run_status': (state.get('run') or {}).get('status'),
                'task_statuses': [t['status'] for t in state['roadmap']['tasks']],
                'jobs': [{k: j.get(k) for k in ('id', 'kind', 'agent', 'workflow_phase', 'status', 'session_id', 'observed_model', 'exit_code', 'verification_status')} for j in jobs],
            })
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            context = browser.new_context(viewport={'width': 1440, 'height': 1000})
            context.add_cookies([{'name': c.name, 'value': c.value, 'url': origin, 'httpOnly': True, 'sameSite': 'Strict'} for c in client.cookies.jar])
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(origin + f'/apps/{ids[0]}', wait_until='networkidle')
            page.get_by_role('heading', name='프로젝트 인수', exact=True).wait_for()
            assert page.get_by_role('heading', name='내부 인수 문서', exact=True).count() == 1
            assert page.locator('.autonomy-document').count() == 8
            first_document = page.locator('.autonomy-document summary').first
            first_document.focus()
            first_document.press('Enter')
            assert page.locator('.autonomy-document').first.get_attribute('open') is not None
            assert page.locator('.autonomy-document').first.locator('.document-content').is_visible()
            focused = page.evaluate('document.activeElement.tagName')
            page.set_viewport_size({'width': 390, 'height': 844})
            page.emulate_media(color_scheme='dark')
            page.wait_for_timeout(300)
            overflow = page.evaluate('document.documentElement.scrollWidth > window.innerWidth + 2')
            assert not overflow, '390px horizontal overflow'
            context.set_offline(True)
            page.get_by_role('button', name='다시 조회', exact=True).first.click()
            page.wait_for_timeout(300)
            assert 'Failed to fetch' in page.locator('body').inner_text() or page.get_by_role('alert').count() > 0
            context.set_offline(False)
            page.get_by_role('button', name='다시 조회', exact=True).first.click()
            page.wait_for_timeout(600)
            assert not errors, errors
            report['browser'] = {'desktop': [1440, 1000], 'mobile_dark': [390, 844], 'overflow': overflow, 'keyboard_document_toggle': True, 'focused_tag': focused, 'offline_error_visible': True, 'page_errors': errors}
            browser.close()
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    inspect_live()
