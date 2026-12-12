"""Validated project execution profiles and reported-only usage aggregation."""
from .security import fail

PROFILES = {'unit', 'integration', 'e2e', 'regression', 'static'}
TOKEN_FIELDS = ('input_tokens', 'output_tokens', 'cached_input_tokens')


def valid_usage_report(value):
    if not isinstance(value, dict):
        return {}
    return {key:value[key] for key in TOKEN_FIELDS if isinstance(value.get(key), int) and not isinstance(value.get(key), bool) and value[key] >= 0}


def phase_usage(phase):
    """Known sums and completeness are separate; another phase cannot fill gaps."""
    raw = phase.get('usage_reports', [])
    if not isinstance(raw, list):
        raw = []
    reports = [valid_usage_report(report) for report in raw]
    known = {key:sum(report[key] for report in reports if key in report) for key in TOKEN_FIELDS if any(key in report for report in reports)}
    complete = bool(reports) and all(all(key in report for key in ('input_tokens','output_tokens')) for report in reports)
    return known, complete, any(bool(report) for report in reports)


def configured_command(settings, kind, profile=None):
    if kind == 'test':
        if profile is None or profile == 'default':
            return settings.get('test_command', [])
        if profile not in PROFILES or not settings.get('test_profiles', {}).get(profile):
            fail('Requested test profile is not configured', 422)
        return settings['test_profiles'][profile]
    if kind == 'build':
        if profile is None or profile == 'default':
            return settings.get('build_command', [])
        if profile == 'docker' and settings.get('docker_build_command'):
            return settings['docker_build_command']
        fail('Requested build profile is not configured', 422)
    if profile is not None:
        fail('Only test/build jobs accept execution profiles', 422)
    return []


def aggregate_usage(job):
    phases = [p for p in job.get('phases', []) if p.get('ai')]
    if phases:
        observations = [phase_usage(phase) for phase in phases]
        for phase, (known, complete, reported) in zip(phases, observations):
            phase['usage'] = known
            phase['usage_complete'] = complete
        job['usage'] = {key:sum(known[key] for known,_,_ in observations if key in known) for key in TOKEN_FIELDS if any(key in known for known,_,_ in observations)}
        job['usage_complete'] = all(complete for _,complete,_ in observations)
        job['usage_source'] = 'Codex reported phase completion events' if any(reported for _,_,reported in observations) else 'unavailable'
    else:
        job.setdefault('usage_complete', False)
        job.setdefault('usage_source', 'unavailable')
    return job
