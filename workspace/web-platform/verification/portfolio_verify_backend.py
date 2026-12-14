"""Start Spring for the prepared, disposable Portfolio intake environment."""

import os
import socket
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parents[1]
INFRA = ROOT / 'data/portfolio-intake-infra'
JAR = ROOT / 'data/portfolio-intake-6fe9b3e/workspace/data/backend-build/libs/backend-api-0.0.1-SNAPSHOT.jar'
ALLOWED_ENV = {
    'SPRING_PROFILES_ACTIVE', 'SPRING_DATASOURCE_URL', 'SPRING_DATASOURCE_USERNAME',
    'SPRING_DATASOURCE_PASSWORD', 'SPRING_DATA_REDIS_HOST', 'SPRING_DATA_REDIS_PORT',
    'APP_CORS_ALLOWED_ORIGINS', 'APP_AX_ENABLED',
}


def main():
    env_file = INFRA / 'backend.env'
    if env_file.is_symlink() or env_file.stat().st_mode & 0o077:
        raise SystemExit('The verify environment file must be private.')
    entries = dict(line.split('=', 1) for line in env_file.read_text().splitlines()
                   if line and not line.startswith('#'))
    env = {key: entries[key] for key in ALLOWED_ENV if key in entries}
    jdbc = urlsplit(env['SPRING_DATASOURCE_URL'].removeprefix('jdbc:'))
    if ((jdbc.scheme, jdbc.hostname, jdbc.port, jdbc.path) != ('mysql', '127.0.0.1', 13307, '/portfolio_verify')
            or env.get('SPRING_PROFILES_ACTIVE') != 'verify' or env.get('APP_AX_ENABLED') != 'false'
            or env.get('SPRING_DATA_REDIS_HOST') != '127.0.0.1' or env.get('SPRING_DATA_REDIS_PORT') != '16380'):
        raise SystemExit('The verify environment must use the isolated local services.')
    if not JAR.is_file():
        raise SystemExit('Build the verify backend JAR first.')
    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind(('127.0.0.1', 18081))
    env.update(HOME=str(INFRA), LANG='C.UTF-8', SERVER_ADDRESS='127.0.0.1', SERVER_PORT='18081')
    os.chdir(INFRA)
    fd = os.open('spring-verify.log', os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
    try:
        os.dup2(fd, 1)
        os.dup2(fd, 2)
    finally:
        os.close(fd)
    os.execve('/usr/bin/java', ['java', '-Xmx768m', '-jar', str(JAR)], env)


if __name__ == '__main__':
    main()
