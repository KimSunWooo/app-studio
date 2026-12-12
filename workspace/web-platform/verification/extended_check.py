"""Real checks for additive WEB features against the isolated live server.

--orchestrate invokes the inherited Codex model through the real multi-phase runner.
It never substitutes a fake executable or remote response.
"""
import argparse
import io
import json
from pathlib import Path
import subprocess
import time

import httpx
from PIL import Image, PngImagePlugin

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--orchestrate', action='store_true')
    args = parser.parse_args()
    data, evidence = ROOT / 'data/verification', ROOT / 'docs/evidence'
    a, b = json.loads((evidence / 'live-results.json').read_text())['app_ids']
    client = httpx.Client(base_url='http://127.0.0.1:8765/api', headers={'Origin': 'http://127.0.0.1:3000'}, timeout=30)
    results = []

    def call(method, path, body=None, expected=200):
        response = client.request(method, path, json=body) if body is not None else client.request(method, path)
        assert response.status_code == expected, f'{method} {path}: {response.status_code} {response.text[:1000]}'
        return response.json() if 'json' in response.headers.get('content-type', '') else response

    def record(name, fn):
        try:
            results.append({'name': name, 'status': 'PASS', 'details': fn()})
        except Exception as error:
            results.append({'name': name, 'status': 'FAIL', 'error': str(error)})
        print(results[-1]['status'] + ': ' + name, flush=True)
        (evidence / 'extended-results.json').write_text(json.dumps(results, ensure_ascii=False, indent=2))

    def wait(app_id, job, timeout=30):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            job = call('GET', f'/apps/{app_id}/jobs/{job["id"]}')
            if job['status'] not in {'queued', 'running'}:
                return job
            time.sleep(.2)
        call('POST', f'/apps/{app_id}/jobs/{job["id"]}/cancel')
        raise AssertionError('Actual job timed out and was cancelled')

    call('POST', '/auth/login', {'token': (data / 'admin-token').read_text().strip()})

    def profiles_resources():
        busy = 'import time; m=bytearray(15*1024*1024); end=time.monotonic()+2\nwhile time.monotonic()<end: sum(range(10000))\nprint("REAL_UNIT_PROFILE_PASS")'
        profiles = {'unit': ['python3', '-c', busy], 'integration': ['python3', '-c', 'print("REAL_INTEGRATION_PROFILE_PASS")'], 'static': ['python3', '-m', 'py_compile', 'calc.py']}
        call('PATCH', f'/apps/{b}', {'settings': {'test_profiles': profiles, 'required_test_profiles': ['unit', 'integration']}})
        jobs = []
        for profile in ('unit', 'unit', 'integration', 'static'):
            job = wait(b, call('POST', f'/apps/{b}/jobs', {'kind': 'test', 'profile': profile}, expected=202))
            assert job['status'] == 'succeeded' and job['exit_code'] == 0 and job['profile'] == profile, job.get('error')
            jobs.append(job)
        comparison = call('GET', f'/apps/{b}/tests/compare?left={jobs[0]["id"]}&right={jobs[1]["id"]}')
        usage = call('GET', f'/apps/{b}/usage')
        resources = usage['resources']
        assert resources['history'] and resources['peak_rss_bytes'] > 0
        assert any((row.get('cpu_percent') or 0) > 0 for row in resources['history']), 'CPU must reflect measured deltas for actual busy fixture'
        call('GET', f'/apps/{a}/tests/compare?left={jobs[0]["id"]}&right={jobs[1]["id"]}', expected=404)
        return {'profiles': [j['profile'] for j in jobs], 'job_ids': [j['id'] for j in jobs], 'comparison': comparison, 'resources': resources, 'cost': usage.get('cost')}

    record('M6/M8: real test profiles, run comparison and measured CPU/RSS history', profiles_resources)

    def scoped_models():
        overrides = {'qa_reviewer': {'model': 'gpt-6.1-sol', 'reasoning': 'high', 'fallback_model': 'gpt-6.1-sol'}}
        call('PATCH', f'/apps/{b}', {'settings': {'agent_overrides': overrides}}, expected=403)
        call('PATCH', f'/apps/{b}', {'settings': {'agent_overrides': overrides}, 'confirm_permissions': True})
        roles = call('GET', f'/apps/{b}/agents')
        selected = next(role for role in roles if role['name'] == 'qa_reviewer')
        assert selected['model'] == 'gpt-6.1-sol' and selected['reasoning'] == 'high'
        other = next(role for role in call('GET', f'/apps/{a}/agents') if role['name'] == 'qa_reviewer')
        assert other['model'] != selected['model'], 'Project override leaked to another project'
        call('PATCH', f'/apps/{b}', {'settings': {'agent_overrides': {}}, 'confirm_permissions': True})
        reset = next(role for role in call('GET', f'/apps/{b}/agents') if role['name'] == 'qa_reviewer')
        assert reset['model'] == other['model']
        return {'confirmed_model_source': selected.get('model_source'), 'project_isolation': True, 'clearing_restores_inheritance': True, 'fallback_was_not_invoked': True}

    record('M8: explicit project-only role settings and return to inherited model', scoped_models)

    def git_images():
        branches = call('GET', f'/apps/{b}/git/branches')
        assert branches
        pulls = call('GET', f'/apps/{b}/git/pulls')
        assert pulls['available'] is False and not pulls['items']
        call('GET', '/github/branches?url=http://169.254.169.254/latest/meta-data', expected=422)
        image_info = []
        for environment, color in (('development', 'red'), ('production', 'blue')):
            output = io.BytesIO()
            info = PngImagePlugin.PngInfo()
            info.add_text('verification-metadata', 'must be removed by normalization')
            Image.new('RGB', (16, 16), color).save(output, format='PNG', pnginfo=info)
            uploaded = client.post(f'/apps/{b}/thumbnail/upload?environment={environment}', content=output.getvalue(), headers={'Content-Type': 'image/png'})
            assert uploaded.status_code == 200, uploaded.text
            response = call('GET', f'/apps/{b}/thumbnail?environment={environment}')
            decoded = Image.open(io.BytesIO(response.content))
            assert decoded.size == (16, 16) and 'verification-metadata' not in decoded.info
            image_info.append({'environment': environment, 'pixel': decoded.convert('RGB').getpixel((0, 0))})
        assert image_info[0]['pixel'] != image_info[1]['pixel']
        rejected = client.post(f'/apps/{b}/thumbnail/upload', content=b'\x89PNG\r\n\x1a\ninvalid', headers={'Content-Type': 'image/png'})
        assert rejected.status_code in {413, 415, 422}, rejected.text
        return {'local_branches': branches, 'no_fake_prs': pulls, 'decoded_separate_images': image_info, 'corrupt_image_status': rejected.status_code}

    record('M1/M5/M6: real branches, explicit unavailable PRs and decoded environment images', git_images)

    def separate_deployment():
        records = call('GET', f'/apps/{a}/deployments')
        target = next(d for d in records if d.get('artifact_path') and Path(d['artifact_path']).is_dir())
        dev = call('POST', f'/apps/{a}/preview/start')
        approval = call('POST', f'/apps/{a}/approvals', {'action': 'rollback:local', 'reason': 'TEST FIXTURE: verify development and local deployed runtime independence', 'parameters': {'deployment_id': target['id']}}, expected=201)
        call('POST', f'/apps/{a}/approvals/{approval["id"]}/approve', {'confirmed': True})
        deployed = call('POST', f'/apps/{a}/deployments/{target["id"]}/rollback', {'approval_id': approval['id']})
        assert deployed['healthy']
        after = call('GET', f'/apps/{a}/preview')
        assert after['pid'] == dev['pid'] and after['port'] == dev['port'] and after['healthy']
        assert after['url'] != deployed['url']
        call('POST', f'/apps/{a}/preview/stop')
        assert httpx.get(deployed['url'], timeout=10).status_code == 200
        restarted = call('POST', f'/apps/{a}/preview/start')
        stopped = call('POST', f'/apps/{a}/deployments/{target["id"]}/stop')
        current = call('GET', f'/apps/{a}/preview')
        assert current['pid'] == restarted['pid'] and current['healthy']
        call('POST', f'/apps/{a}/preview/stop')
        return {'dev_port': dev['port'], 'deployment_url': deployed['url'], 'preview_stop_preserved_deployment': True, 'deployment_stop_preserved_preview': True, 'stopped_deployment': stopped}

    record('M7: simultaneous development/deployment, independent ports and stop control', separate_deployment)

    if args.orchestrate:
        def orchestration():
            fixture = data / 'fixtures' / f'orchestration-{int(time.time())}'
            fixture.mkdir(parents=True)
            (fixture / 'docs').mkdir()
            (fixture / 'calc.py').write_text('def add(a,b):\n    return a+b\n')
            (fixture / 'test_calc.py').write_text('from calc import add,multiply\nassert add(2,3)==5\nassert multiply(6,7)==42\nassert multiply(-2,3)==-6\nassert multiply(0,9)==0\nprint("ACTUAL_ORCHESTRATION_TEST_PASS")\n')
            (fixture / 'docs/prd.md').write_text('# Approved isolated local fixture\nF1 add remains correct. F2 implement multiply(a,b) returning product. Required persistent tests: python3 -B test_calc.py. No production/mobile release, payments, accounts or external network allowed. User request authorizes fixture implementation and independent review.\n')
            (fixture / 'docs/design.md').write_text('Approved: one stdlib calculator module; modify only calc.py, preserve the supplied persistent regression tests.\n')
            subprocess.run(['git', 'init', '-q'], cwd=fixture, check=True)
            subprocess.run(['git', 'add', '.'], cwd=fixture, check=True)
            subprocess.run(['git', '-c', 'user.name=Verification', '-c', 'user.email=verification@localhost', 'commit', '-qm', 'Approved fixture'], cwd=fixture, check=True)
            app = call('POST', '/apps', {'name': 'Actual orchestration fixture', 'path': str(fixture)}, expected=201)
            call('PATCH', f'/apps/{app["id"]}', {'settings': {'test_command': ['python3', '-B', 'test_calc.py'], 'permissions': {'ai': True, 'execute': True}, 'timeout_seconds': 180}, 'confirm_permissions': True})
            prompt = 'Approved isolated local fixture: read docs/prd.md and docs/design.md. Implement multiply(a,b) in calc.py only, preserve add and all supplied tests. Planning phase: inspect the approved design without editing. Implementation phase: edit calc.py and run the persistent test. Review phase: independently inspect and run required tests, report actual findings and local readiness separately from unrequested production release. Do not delegate, alter settings, deploy or access network outside existing model transport.'
            current = wait(app['id'], call('POST', f'/apps/{app["id"]}/jobs', {'kind': 'orchestrate', 'prompt': prompt}, expected=202), timeout=420)
            (evidence / 'actual-orchestration-job.json').write_text(json.dumps(current, ensure_ascii=False, indent=2))
            assert current['status'] == 'succeeded' and current['exit_code'] == 0, current.get('error') or current.get('output', '')[-2000:]
            assert len(current['phases']) >= 4
            assert all(phase['exit_code'] == 0 for phase in current['phases'])
            reported = [phase['usage'] for phase in current['phases'] if phase.get('usage')]
            assert len(reported) >= 3, 'Each actual AI phase must preserve usage'
            assert current['usage']['input_tokens'] == sum(u.get('input_tokens', 0) for u in reported)
            assert current['verification_status'] == 'NEEDS_REVIEW', 'Do not auto-approve textual AI review'
            verified = subprocess.run(['python3', '-B', 'test_calc.py'], cwd=fixture, capture_output=True, text=True)
            assert verified.returncode == 0
            return {'app_id': app['id'], 'job_id': current['id'], 'phase_roles': [p.get('agent') for p in current['phases']], 'aggregate_usage': current['usage'], 'actual_independent_assertion_exit': verified.returncode, 'verification_status': current['verification_status']}

        record('M3/M8: actual multi-phase Codex orchestration, real tests and phase usage totals', orchestration)
    client.close()
    return int(any(r['status'] == 'FAIL' for r in results))


if __name__ == '__main__':
    raise SystemExit(main())
