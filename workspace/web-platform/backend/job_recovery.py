"""Derive work-queue recovery without rewriting the original execution status."""
from datetime import datetime

from .projects import current_fingerprint


_DEVELOPMENT_KINDS = {'ai', 'orchestrate'}
_DISQUALIFIED_VERIFICATION = {'FAIL', 'REVERIFY_REQUIRED', 'CONFLICT'}


def _finish_time(job):
    value = job.get('finished_at')
    if not isinstance(value, str):
        return None
    try:
        timestamp = datetime.fromisoformat(value)
    except ValueError:
        return None
    return timestamp if timestamp.tzinfo is not None else None


def _successful_development(job):
    fingerprint = job.get('source_fingerprint')
    readonly = job['kind'] == 'ai' and any(isinstance(phase, dict) and phase.get('readonly') is True
                                         for phase in job.get('phases') or ())
    return (job['kind'] in _DEVELOPMENT_KINDS and job['status'] == 'succeeded'
            and type(job.get('exit_code')) is int and job['exit_code'] == 0
            and not readonly
            and job.get('verification_status') not in _DISQUALIFIED_VERIFICATION
            and (not fingerprint or current_fingerprint(fingerprint)))


def recovery_between(original, candidate, workspace, source):
    if (original['id'] == candidate['id'] or original['app_id'] != candidate['app_id']
            or original.get('workspace_root') != workspace or candidate.get('workspace_root') != workspace
            or original['kind'] not in _DEVELOPMENT_KINDS or original['status'] != 'failed'
            or not _successful_development(candidate)):
        return None
    if source == 'retry' and (not original.get('git_identity') or original['git_identity'] != candidate.get('git_identity')):
        return None
    original_finish, candidate_finish = _finish_time(original), _finish_time(candidate)
    if original_finish is None or candidate_finish is None or candidate_finish <= original_finish:
        return None
    return {'job_id': candidate['id'], 'finished_at': candidate['finished_at'], 'source': source}


def _retry_group(job, by_id, workspace):
    if job.get('workspace_root') != workspace:
        return None
    seen = {job['id']}
    parent = job
    while parent_id := parent.get('retry_of'):
        parent = by_id.get(parent_id)
        if (not parent or parent_id in seen or parent.get('workspace_root') != workspace
                or any(parent.get(field) != job.get(field) for field in ('kind', 'agent', 'prompt', 'profile'))
                or (parent.get('attachments') or []) != (job.get('attachments') or [])):
            return None
        seen.add(parent_id)
    return parent['id']


def annotate_job_history(jobs, workspace):
    by_id = {job['id']: job for job in jobs}
    latest_successes = {}
    for job in jobs:
        if not job.get('retry_of') or not _successful_development(job):
            continue
        timestamp = _finish_time(job)
        group = _retry_group(job, by_id, workspace)
        identity = job.get('git_identity')
        if group is not None and identity and timestamp is not None:
            key = group, identity
            prior = latest_successes.get(key)
            if prior is None or timestamp > prior[0]:
                latest_successes[key] = timestamp, job
    for job in jobs:
        if job['status'] != 'failed':
            continue
        linked = by_id.get(job.get('recovered_by'))
        if linked and (recovery := recovery_between(job, linked, workspace, 'linked')):
            job['recovery'] = recovery
            continue
        success = latest_successes.get((_retry_group(job, by_id, workspace), job.get('git_identity')))
        if success and (recovery := recovery_between(job, success[1], workspace, 'retry')):
            job['recovery'] = recovery
    for job in jobs:
        for field in ('workspace_root', 'git_identity', 'retry_of', 'recovered_by'):
            job.pop(field, None)
    return jobs
