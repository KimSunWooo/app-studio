"""Persisted approval modes and classification of local operator actions."""

SENSITIVE_ONLY = 'sensitive_only'
OPERATION_APPROVAL = 'operation_approval'
INHERIT = 'inherit'
APPROVAL_MODES = frozenset({SENSITIVE_ONLY, OPERATION_APPROVAL})
PROJECT_APPROVAL_MODES = APPROVAL_MODES | {INHERIT}
LOCAL_ACTIONS = frozenset({'git:branch', 'git:checkout', 'git:commit', 'deploy:local', 'rollback:local'})
ENVIRONMENT_APPROVAL = 'job:environment'


def effective_approval_policy(store, app=None):
    global_mode = store.global_approval_policy()
    project_mode = (app or {}).get('settings', {}).get('approval_policy', INHERIT)
    return project_mode if project_mode in APPROVAL_MODES else global_mode


def policy_for(store, app):
    global_mode = store.global_approval_policy()
    project_mode = app['settings'].get('approval_policy', INHERIT)
    return {'global': global_mode, 'project': project_mode,
            'effective': project_mode if project_mode in APPROVAL_MODES else global_mode}


def needs_operation_approval(store, app, action):
    return action not in LOCAL_ACTIONS or effective_approval_policy(store, app) == OPERATION_APPROVAL
