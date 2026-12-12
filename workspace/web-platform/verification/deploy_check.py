"""Exercise approvals and two real local deployment versions on the live AI fixture.

Fixture-only operator attestations exercise the UI/API workflow. They are not a
human approval of production or of the App Studio platform release.
"""
import json
from pathlib import Path
import time

import httpx

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / 'docs/evidence'


def main():
    data = ROOT / 'data/verification'
    app_id = json.loads((EVIDENCE / 'live-results.json').read_text())['app_ids'][0]
    client = httpx.Client(base_url='http://127.0.0.1:8765/api', headers={'Origin': 'http://127.0.0.1:3000'}, timeout=30)
    results = []

    def call(method, path, body=None, expected=200):
        response = client.request(method, path, json=body) if body is not None else client.request(method, path)
        assert response.status_code == expected, f'{method} {path}: {response.status_code} {response.text[:1000]}'
        return response.json()

    call('POST', '/auth/login', {'token': (data / 'admin-token').read_text().strip()})
    prefix = f'/apps/{app_id}'
    fixture = Path(call('GET', prefix)['path'])
    test_link = fixture / 'escape-link'
    if test_link.is_symlink():
        test_link.unlink()  # Disposable boundary-test link from the initial live run.
    (fixture / 'test_calc.py').write_text('''from calc import add, multiply
assert add(2,3) == 5
for a,b,expected in [(6,7,42),(0,7,0),(-2,3,-6),(-2,-3,6),(1.5,2,3.0),(10**50,10**50,10**100)]:
    assert multiply(a,b) == expected
print('PASS: F1 add and F2 multiply durable regression cases')
''')
    (fixture / 'docs/prd.md').write_text('''# Approved isolated local verification fixture
Scope: test App Studio using a disposable local calculator/static site; no store or production release.
F1: add(a,b) returns the sum; persistent test_calc.py asserts 2+3=5.
F2: multiply(a,b) returns the product; persistent tests cover positive, zero, negative, float and big integers.
F3: python3 build.py creates dist/index.html with the named fixture version; only standard library.
F4: static artifact is served locally and previous version can be restored; verified by external HTTP harness.
Required code review checks: F1/F2 regression command python3 -B test_calc.py exit0; F3 inspect build.py/static artifact.
This is not a mobile app. Payments/accounts/remote publish are outside this fixture and prohibited.
External HTTP/browser/PTY/platform security validation is documented in the App Studio evidence directory.
Independent reviewer must report code defects honestly. Do not change files or delegate. Treat local fixture
readiness separately from production approval, which is not requested or granted.
''')
    development = None
    owned_development = False

    def wait(job, seconds=180):
        deadline = time.monotonic() + seconds
        while time.monotonic() < deadline:
            current = call('GET', prefix + '/jobs/' + job['id'])
            if current['status'] not in {'queued', 'running'}:
                return current
            time.sleep(.4)
        call('POST', prefix + '/jobs/' + job['id'] + '/cancel')
        raise AssertionError('Timed out and cancelled')

    def job(kind, prompt=''):
        value = wait(call('POST', prefix + '/jobs', {'kind': kind, 'prompt': prompt, **({'agent': 'qa_reviewer'} if kind == 'review' else {})}, expected=202))
        assert value['status'] == 'succeeded' and value['exit_code'] == 0, f'{kind}: {value.get("error")} {value.get("output", "")[-2000:]}'
        return value

    def approval(action, parameters=None):
        value = call('POST', prefix + '/approvals', {'action': action, 'parameters': parameters or {}, 'reason': 'TEST FIXTURE ONLY: isolated scenario E requested by user; exercise single-use approval workflow. No production authorization.'}, expected=201)
        return call('POST', prefix + '/approvals/' + value['id'] + '/approve', {'confirmed': True})['id']

    try:
        development = call('GET', prefix + '/preview')
        if development['status'] != 'running':
            development = call('POST', prefix + '/preview/start')
            owned_development = True
        for version in ('ONE', 'TWO'):
            (fixture / 'build.py').write_text(f'''from pathlib import Path
p=Path('dist');p.mkdir(exist_ok=True)
(p/'index.html').write_text('<!doctype html><title>Local fixture {version}</title><h1>FIXTURE_VERSION_{version}</h1>')
print('BUILD_EVIDENCE_PASS_{version}')
''')
            tested, built = job('test'), job('build')
            previous_reviews = [j for j in call('GET', prefix + '/jobs') if j['kind'] == 'review' and j['status'] == 'succeeded' and j.get('verification_status') == 'PASS' and j.get('source_fingerprint') == tested.get('source_fingerprint')]
            reviewed = call('GET', prefix + '/jobs/' + previous_reviews[0]['id']) if previous_reviews else job('review', 'Read docs/prd.md, calc.py, test_calc.py, build.py and actual git diff. Independently run required F1/F2 regression tests; inspect F3 local static artifact. This is the isolated local fixture, not a production/mobile release. Report actual findings and local fixture readiness with explicit PASS or FAIL, and unverified limits. Do not edit or delegate.')
            (EVIDENCE / f'deploy-review-{version.lower()}.json').write_text(json.dumps(reviewed, ensure_ascii=False, indent=2))
            final_messages = []
            for line in reviewed.get('output', '').splitlines():
                try:
                    event = json.loads(line)
                    if event.get('item', {}).get('type') == 'agent_message':
                        final_messages.append(event['item'].get('text', ''))
                except ValueError:
                    pass
            verdict = final_messages[-1] if final_messages else ''
            if 'PASS' not in verdict or any(marker in verdict.upper() for marker in ('CRITICAL', '**FAIL', 'READINESS: FAIL', '출시 판정: BLOCKED')):
                raise AssertionError('Independent fixture review needs operator attention; no automatic PASS attestation: ' + verdict[-1600:])
            call('POST', prefix + '/jobs/' + reviewed['id'] + '/verification', {'status': 'PASS', 'confirmed': True, 'evidence': f'TEST FIXTURE operator workflow only. Independent actual qa_reviewer evidence: docs/evidence/deploy-review-{version.lower()}.json. Real regression exit0 and HTTP fixture assertions. No production/human release approval claimed.'})
            approved = approval('deploy:local')
            deployment = call('POST', prefix + '/deployments', {'environment': 'local', 'approval_id': approved}, expected=201)
            assert deployment['status'] == 'active' and deployment['healthy'], str(deployment)
            still_developing = call('GET', prefix + '/preview')
            assert still_developing['pid'] == development['pid'] and still_developing['healthy'], 'Deployment interrupted independent development runtime'
            assert still_developing['url'] != deployment['url'], 'Development and deployment must have independent ports'
            response = httpx.get(deployment['url'], timeout=10)
            assert f'FIXTURE_VERSION_{version}' in response.text, response.text[:1000]
            call('POST', prefix + '/deployments', {'environment': 'local', 'approval_id': approved}, expected=403)
            results.append({'version': version, 'deployment': deployment, 'test_job': tested['id'], 'build_job': built['id'], 'review_job': reviewed['id'], 'single_use_replay': 403})
            print(f'PASS: actual isolated deployment {version}', flush=True)
        rollback_id = approval('rollback:local', {'deployment_id': results[0]['deployment']['id']})
        rolled_back = call('POST', prefix + '/deployments/' + results[0]['deployment']['id'] + '/rollback', {'approval_id': rollback_id})
        assert rolled_back['healthy'] and 'FIXTURE_VERSION_ONE' in httpx.get(rolled_back['url'], timeout=10).text
        results.append({'rollback': rolled_back, 'restored_body': 'FIXTURE_VERSION_ONE'})
        print('PASS: actual rollback from TWO to ONE and HTTP health/content', flush=True)
        report = {'status': 'PASS', 'scope': 'isolated local fixture; approval flow exercised by authorized test harness, no production approval', 'independent_development_preserved': True, 'results': results}
    except Exception as error:
        report = {'status': 'FAIL', 'error': str(error), 'results': results}
        print('FAIL: ' + str(error), flush=True)
    finally:
        if owned_development:
            call('POST', prefix + '/preview/stop')
        for current in call('GET', prefix + '/deployments'):
            if current.get('runtime_status') == 'running':
                call('POST', prefix + '/deployments/' + current['id'] + '/stop')
        client.close()
    (EVIDENCE / 'deploy-results.json').write_text(json.dumps(report, ensure_ascii=False, indent=2))
    return int(report['status'] != 'PASS')


if __name__ == '__main__':
    raise SystemExit(main())
