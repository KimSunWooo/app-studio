"""Summarize saved A/B/C/D pilot observations without inferring efficiency."""

from pathlib import Path
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.comparisons import compare
from verification.hierarchy_native_check import DEVELOP_GOAL

ARTIFACTS = {
    'A': 'hierarchy-benchmark-arm-a.json',
    'B': 'hierarchy-isolation-develop.json',
    'C': 'hierarchy-benchmark-arm-c.json',
    'D': 'hierarchy-benchmark-arm-d.json',
}


def main():
    arms = []
    evidence = ROOT / 'docs/evidence'
    for arm, name in ARTIFACTS.items():
        path = evidence / name
        if not path.is_file():
            arms.append(dict(id=arm, status='NOT_TESTED', runs=[dict(result=None)]))
            continue
        content = path.read_bytes()
        observation = json.loads(content)
        ledger = observation.get('metrics', {})
        summary = ledger.get('summary', {})
        native_tests = {step['step']:step['exit_code'] for step in observation.get('native_operator_observations', [])}
        native_verified = (observation['status']=='PASS_NATIVE_DEVELOP'
            and observation.get('task',{}).get('verification',{}).get('complete') is True
            and all(native_tests.get(role+'_operator_tests')==0 for role in ('developer','reviewer')))
        passed = native_verified or (observation.get('quality') == 'PASS_FIXTURE' and observation['status'].startswith('PASS'))
        controls = [dict(role=row.get('agent'), requested_model=row.get('requested_model'),
                         observed_model=row.get('observed_model'), requested_reasoning=row.get('requested_reasoning'),
                         observed_reasoning=row.get('observed_reasoning')) for row in ledger.get('rows', [])
                    if row.get('accounting') != 'envelope']
        arms.append(dict(id=arm, status=observation['status'], base_sha=observation['base_sha'],
            source_fingerprint=observation['source_fingerprint_before'], master_status=observation.get('master_status'),
            evidence=name, evidence_sha256=hashlib.sha256(content).hexdigest(),
            failure=observation.get('error'), model_policy_observations=controls,
            runs=[dict(result=dict(completion='PASS' if passed else 'UNKNOWN', tests='PASS' if passed else 'UNKNOWN',
                       review='PASS' if passed else 'UNKNOWN', independent_review=True if passed else None,
                       evidence_valid=True if passed else None, unresolved_defects=0 if passed else None,
                       observed_controls=None, **{key:summary.get(key) for key in
                       ('input_tokens','cached_input_tokens','output_tokens','reasoning_tokens','total_tokens',
                        'usage_complete','model_calls','cli_invocations','sessions','duration_seconds','cost')}))]))
    baselines = {(arm.get('base_sha'),arm.get('source_fingerprint')) for arm in arms}
    identical = len(baselines)==1 and all(next(iter(baselines)))
    controls = dict(model=None,reasoning=None,environment='isolated local namespaces',
                    context_fingerprint=None,cache_policy=None)
    summary = dict(arms=arms, same_starting_snapshot=identical, repetitions=1,
        requirement_sha256=hashlib.sha256(DEVELOP_GOAL.encode()).hexdigest(),
        measurement_scope='Direct isolated verifier with the existing runners and native PM gates',
        comparison_api_benchmark_executed=False,
        confounders=['Model and reasoning policy retained per role. Observed model and effort may be missing.',
                     'Cache observations differ; provider cache and initial effective context were not controlled.',
                     'A includes one implementation session and independent quality confirmation. C also includes design.',
                     'B and D use the same native execution contract. D additionally persists and reconciles a master envelope.'],
        comparison=compare(arms,controls))
    (evidence/'hierarchy-pilot-report.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'same_starting_snapshot':identical,
        'arms':{arm['id']:arm['status'] for arm in arms},
        'token_savings_vs_A':summary['comparison']['token_savings_vs_A']},ensure_ascii=False))


if __name__ == '__main__':
    main()
