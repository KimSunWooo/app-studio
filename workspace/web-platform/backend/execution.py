"""Validated project execution profiles and reported-only usage aggregation."""
from .security import fail

PROFILES = {'unit', 'integration', 'e2e', 'regression', 'static'}
TOKEN_FIELDS = ('input_tokens', 'output_tokens', 'cached_input_tokens')
OBSERVED_TOKEN_FIELDS = (*TOKEN_FIELDS, 'reasoning_tokens')


def valid_usage_report(value):
    if not isinstance(value, dict):
        return {}
    result = {key:value[key] for key in OBSERVED_TOKEN_FIELDS if isinstance(value.get(key), int) and not isinstance(value.get(key), bool) and value[key] >= 0}
    for container, target, name in (
        ('input_tokens_details', 'cached_input_tokens', 'cached_tokens'),
        ('output_tokens_details', 'reasoning_tokens', 'reasoning_tokens'),
    ):
        details = value.get(container)
        nested = details.get(name) if isinstance(details, dict) else None
        if target not in result and type(nested) is int and nested >= 0:
            result[target] = nested
    return result


def observe_usage_event(job, event):
    """Record allowlisted turn observations; never sum response/turn aliases twice.

    A completed Codex turn is not proof of the number of provider requests/retries.
    The native provider-call count therefore remains unknown unless reported.
    """
    if not isinstance(event, dict) or not job.get('phases'):
        return
    phase = job['phases'][-1]
    kind = event.get('type')
    if kind == 'thread.started' and isinstance(event.get('thread_id'), str):
        phase['session_id'] = event['thread_id']
    if kind == 'turn.started':
        phase['_turn_index'] = phase.get('_turn_index', 0) + 1
    for key, observed in (('model', 'observed_model'), ('reasoning_effort', 'observed_reasoning')):
        if isinstance(event.get(key), str):
            phase[observed] = event[key]
    if kind not in {'turn.completed', 'response.completed'}:
        return
    response = event.get('response') if isinstance(event.get('response'), dict) else {}
    raw = event.get('usage', response.get('usage'))
    if not isinstance(raw, dict):
        return
    family = 'turn' if kind == 'turn.completed' else 'response'
    previous = phase.get('_usage_event_family')
    if previous == 'turn' and family == 'response':
        phase['ignored_response_usage_aliases'] = phase.get('ignored_response_usage_aliases', 0) + 1
        return
    if previous == 'response' and family == 'turn':
        # Codex turn totals are authoritative when both stream formats appear.
        phase['usage_reports'] = []
        phase['usage_observations'] = []
        phase['_usage_event_ids'] = []
    phase['_usage_event_family'] = family
    explicit_id = event.get('turn_id') or event.get('response_id') or response.get('id') or event.get('id')
    index = phase.get('_turn_index')
    identity = str(explicit_id) if isinstance(explicit_id, (str, int)) else ('turn:' + str(index) if index else family + ':' + str(len(phase.get('usage_reports', [])) + 1))
    identities = phase.setdefault('_usage_event_ids', [])
    if identity in identities:
        phase['duplicate_usage_events'] = phase.get('duplicate_usage_events', 0) + 1
        return
    identities.append(identity)
    report = valid_usage_report(raw)
    phase.setdefault('usage_reports', []).append(report)
    phase.setdefault('usage_observations', []).append({
        'event_id': identity, 'event_type': kind, 'session_id': phase.get('session_id') or job.get('session_id'),
        'tokens': report, 'semantics': 'codex_input_output_subsets_v1',
        'identity_confidence': 'stream_id' if isinstance(explicit_id,(str,int)) else 'turn_index' if index else 'sequence_only',
        'usage_complete': all(key in report for key in ('input_tokens','output_tokens')) and bool(explicit_id is not None or index),
        'model_calls': event.get('model_calls') if type(event.get('model_calls')) is int and event['model_calls'] >= 0 else None,
        'reported_total_tokens': raw.get('total_tokens') if type(raw.get('total_tokens')) is int and raw['total_tokens'] >= 0 else None,
    })
    phase['usage'], _, _ = phase_usage(phase)
    aggregate_usage(job)


def phase_usage(phase):
    """Known sums and completeness are separate; another phase cannot fill gaps."""
    raw = phase.get('usage_reports', [])
    if not isinstance(raw, list):
        raw = []
    reports = [valid_usage_report(report) for report in raw]
    known = {key:sum(report[key] for report in reports if key in report) for key in OBSERVED_TOKEN_FIELDS if any(key in report for report in reports)}
    complete = (phase.get('status') not in {'interrupted', 'cancelled', 'failed', 'blocked'}
                and bool(reports)
                and all(all(key in report for key in ('input_tokens','output_tokens')) for report in reports))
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
        job['usage'] = {key:sum(known[key] for known,_,_ in observations if key in known) for key in OBSERVED_TOKEN_FIELDS if any(key in known for known,_,_ in observations)}
        job['usage_complete'] = all(complete for _,complete,_ in observations)
        job['usage_source'] = 'Codex reported phase completion events' if any(reported for _,_,reported in observations) else 'unavailable'
    else:
        job.setdefault('usage_complete', False)
        job.setdefault('usage_source', 'unavailable')
    return job
