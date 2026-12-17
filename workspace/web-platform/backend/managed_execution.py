"""Local execution boundaries for App Studio's managed jobs."""

import json
import os
import re
import stat
import subprocess
from pathlib import Path

from .security import CREDENTIAL_DIRS, CREDENTIAL_SUFFIXES, SECRET_NAMES, credential_name, fail


def credential_mounts(root):
    """Hide existing conventional credential paths from a managed subprocess."""
    args = []
    for base, directories, files in os.walk(root, followlinks=False):
        for name in (*directories, *files):
            if not credential_name(name):
                continue
            path = Path(base) / name
            try:
                mode = path.lstat().st_mode
            except FileNotFoundError:
                continue
            if stat.S_ISDIR(mode):
                args.extend(('--tmpfs', str(path)))
            elif stat.S_ISREG(mode):
                args.extend(('--ro-bind', '/dev/null', str(path)))
            else:
                fail('A credential path is a symbolic link or special file; managed execution is blocked', 422)
        directories[:] = [name for name in directories if name != '.git' and not credential_name(name)]
    return args


def installed_node_root(node):
    if not node:
        return None
    root = Path(node).resolve().parent.parent
    installed = Path.home() / '.nvm' / 'versions' / 'node'
    return root if root.parent == installed and root.is_dir() else None


def _toml_value(value):
    if isinstance(value, dict):
        return '{' + ','.join(f'{json.dumps(key)}={_toml_value(item)}' for key, item in value.items()) + '}'
    return json.dumps(value, ensure_ascii=False)


def codex_policy_options(readonly, node_root=None):
    profile = 'studio-protected-read' if readonly else 'studio-protected-write'
    workspace = {'.': 'read' if readonly else 'write'}
    for name in sorted(CREDENTIAL_DIRS | SECRET_NAMES | {'.env*', '*.env', '*.env.*',
                                                          *(f'*{suffix}' for suffix in CREDENTIAL_SUFFIXES)}):
        workspace[f'**/{name}'] = 'deny'
    filesystem = {':root': 'deny', ':minimal': 'read', ':slash_tmp': 'deny', ':tmpdir': 'write',
                  ':workspace_roots': workspace}
    if node_root:
        filesystem[str(node_root)] = 'read'
    config = {
        'default_permissions': profile,
        f'permissions.{profile}.extends': ':read-only' if readonly else ':workspace',
        f'permissions.{profile}.filesystem': filesystem,
        f'permissions.{profile}.network.enabled': False,
        'approval_policy': 'never',
        'web_search': 'disabled',
        'features.apps': False,
        'features.plugins': False,
        'features.remote_plugin': False,
        'shell_environment_policy': {'inherit': 'core', 'ignore_default_excludes': False,
                                     'filters': {key: 'include' for key in ('PATH', 'HOME', 'USER', 'LOGNAME', 'SHELL', 'LANG',
                                         'LC_*', 'TERM', 'TMPDIR', 'TMP', 'TEMP', 'GIT_DIR', 'GIT_WORK_TREE', 'GIT_OPTIONAL_LOCKS')}},
    }
    return [arg for key, value in config.items() for arg in ('-c', f'{key}={_toml_value(value)}')]


def codex_connector_denials(executable, project, environment):
    """Resolve the CLI's effective configuration, then disable every listed MCP server."""
    try:
        result = subprocess.run([executable, '-c', 'features.plugins=false', '-c', 'features.apps=false',
                                 'mcp', 'list', '--json'], cwd=project, env=environment,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=6, check=True)
        servers = json.loads(result.stdout)
        if not isinstance(servers, list) or len(servers) > 100:
            raise ValueError()
        names = {item['name'] for item in servers}
        if not all(isinstance(name, str) and re.fullmatch(r'[A-Za-z0-9_-]{1,128}', name) for name in names):
            raise ValueError()
    except (OSError, subprocess.SubprocessError, ValueError, TypeError, KeyError):
        fail('Could not verify the configured external Codex connectors; managed execution is blocked', 422)
    return [arg for name in sorted(names) for arg in ('-c', f'mcp_servers.{name}.enabled=false')]
