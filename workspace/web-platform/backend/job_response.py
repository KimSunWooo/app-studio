"""Reading projection for job replies. Source events and verification stay authoritative."""

import hashlib
import json
import re
from datetime import datetime

from fastapi import HTTPException

from .adapters import bounded_read


MAX_MESSAGES = 30
MAX_MESSAGE_CHARS = 6000
MAX_LINE = 500
USER_RESPONSE_POLICY = (
    'Human-facing updates and final replies should be in natural Korean. Give the purpose, '
    'material progress, outcome, actual test/review evidence and what remains or needs approval. '
    'Keep command output, full code/diffs, stack traces, JSON events, private paths and session IDs '
    'in the execution evidence. Explain conflicts and failures plainly and never mark missing checks '
    'as successful. This presentation guidance does not change scope, permissions or verification.'
)

PHASES = {
    'ai': '개발', 'design': '설계', 'implement': '구현', 'test': '테스트', 'build': '빌드',
    'analysis': '분석', 'review': '독립 검수', 'native': '프로젝트 에이전트',
    'native_init': '작업 준비', 'native_resume': '작업 재개', 'native_run': '프로젝트 에이전트 실행',
    'inspector': '분석', 'architect': '설계', 'developer': '구현', 'reviewer': '독립 검수',
    'publisher': '게시 준비', 'orchestrator': '작업 조정', 'plan': '설계', 'code': '구현', 'check': '점검',
}
SUMMARY_EVENTS = {
    'job.queued', 'job.running', 'job.finished', 'job.interrupted',
    'phase.start', 'phase.finish', 'job.response',
}
APPROVAL_WAIT = {'APPROVAL_WAIT', 'awaiting_approval', 'approval_wait', 'NEEDS_REVIEW_APPROVAL'}
_CODEX_PROBLEMS = (
    (re.compile(r'rate[ _-]?limit|too many requests|(?:^|\W)429(?:\W|$)|quota', re.I),
     '모델 제공자가 호출을 제한했습니다. 사용 한도를 확인하고 다시 실행할 시점을 정하세요.'),
    (re.compile(r'authentication|unauthori[sz]ed|invalid[ _-]?api[ _-]?key|(?:^|\W)401(?:\W|$)', re.I),
     '모델 제공자 인증을 확인할 수 없습니다. 실행 환경의 로그인 또는 자격 증명 상태를 확인하세요.'),
    (re.compile(r'context[ _-]?(?:window|length)|token limit', re.I),
     '현재 요청이 모델의 문맥 한도를 넘었습니다. 분석 대상과 요청 범위를 줄이세요.'),
    (re.compile(r'timed?\s*out|timeout|deadline exceeded', re.I),
     '모델 응답 대기 시간이 초과됐습니다. 작업 범위를 확인한 뒤 다시 실행하세요.'),
    (re.compile(r'connection (?:refused|reset)|network error|stream (?:disconnected|closed)|failed to connect', re.I),
     '모델과의 연결이 중단됐습니다. 네트워크와 모델 서비스 상태를 확인하세요.'),
)
_MARKDOWN_PREFIX = re.compile(r'^(?:[ \t]*(?:[-*+>]|#{1,6}|\d+[.)])[ \t]+)*')
_FENCE = re.compile(r'^[ \t]*(`{3,}|~{3,})')
_ANSI = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]")
_INVISIBLE = re.compile(r'[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069\ud800-\udfff]')
_ABS_PATH = re.compile(r'''(?<![\w:/\\])(?:[A-Za-z]:[\\/]|~[/\\]|\\\\|/(?!/))[^\s`*<>()\[\]{}|'"“”‘’]+''')
_REL_PATH = re.compile(r'(?<![\w:/\\])(?:[\w.-]+[/\\])+[\w.-]+\.[A-Za-z0-9]+(?::\d+(?::\d+)?)?(?![A-Za-z0-9_])')
_ID = re.compile(r'\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b|\b(?:thread|session|turn|item)_[A-Za-z0-9_-]+', re.I)
_INTERNAL_LABEL = re.compile(r'^(?:thread[._ -]?(?:id|started)|session[._ -]?id|'
                             r'turn[._ -]?(?:id|started|completed)|item[._ -]?(?:started|completed|updated)|'
                             r'command_execution|aggregated_output|stream_error|APP_STUDIO_REVIEW)\b', re.I)
_REVIEW_DECISION = re.compile(r'APP_STUDIO_REVIEW: (CONTINUE|REWORK|BLOCKED)')
_DIAGNOSTIC = re.compile(
    r'(?<!\w)(?:Codex(?: CLI)?\s*(?:이벤트|events?)|JSONL?\s*(?:원문|이벤트|events?)|'
    r'(?:실행|터미널|셸)\s*명령(?:어)?|(?:명령|터미널)\s*(?:실행\s*)?(?:결과|출력)|파일\s*검색\s*결과|'
    r'(?:shell |terminal |executed )?command(?: output)?|stack\s*trace|스택\s*트레이스|'
    r'(?:오류|에러)\s*코드|error code|(?:thread|session|turn|item)[._ -]?id|'
    r'(?:스레드|세션)\s*(?:ID|식별자)|command_execution|aggregated_output|stream_error|APP_STUDIO_REVIEW)'
    r'[*_`]*\s*[:：=]', re.I,
)
_JSON_START = re.compile(r'\{\s*"|\[\s*(?:\{|"|$)')
_JSON_DELIMITER = re.compile(r'"(?:[^"\\]|\\.)*"|[{}\[\]]')
_QUOTED = re.compile(r'''`+([^`]+)`+|“([^”]+)”|‘([^’]+)’|"([^"]+)"|'([^']+)' ''', re.X)
_DECORATION = ' \t`*_~#-+>|“”‘’"\''
_CODE_LINE = re.compile(r'^(?:(?:\$ |PS> |>>> |❯ |% )|'
                        r'(?:sudo |env )?(?:rg|grep|git|npm|npx|pnpm|yarn|python3?|node|bash|sh|'
                        r'curl|docker|gradle|\.\/\S+|pytest|find|cat|sed|ls)\s+[A-Za-z0-9_.~/\-\'"\$]|'
                        r'(?:from \S+ import |import \S+|export (?:default |const |type )|'
                        r'\b(?:def|class|function|const|let|return)\s+\S+|'
                        r'\+\+\+ |--- [ab]/|@@ |diff --git|index [0-9a-f]+\.\.|'
                        r'Traceback \(most recent call last\):|File "[^"]+", line \d+|at [\w.$]+\(|'
                        r'[\w.]+(?:Error|Exception):|Caused by:|[\w./-]+:\d+:))', re.I)


def _quote_text(match):
    value = match[match.lastindex].strip()
    if _CODE_LINE.match(value) or _DIAGNOSTIC.match(value) or _INTERNAL_LABEL.match(value):
        return '[상세 로그]'
    return match[0]


def public_text(text):
    """Extract bounded prose from a typed message, suppressing recognisable log forms."""
    if not isinstance(text, str):
        return ''
    text = _INVISIBLE.sub('', _ANSI.sub('', text.replace('\r\n', '\n').replace('\r', '\n')))
    if text.lstrip().startswith(('{', '[')):
        try:
            if isinstance(json.loads(text), (dict, list)):
                return ''
        except (ValueError, RecursionError):
            if re.match(r'\s*(?:\{\s*(?:"|$)|\[\s*(?:\{|"))', text):
                return ''
    lines = []
    fence = None
    structured_depth = 0
    for line in text[:MAX_MESSAGE_CHARS * 2].splitlines():
        item = _MARKDOWN_PREFIX.sub('', line).lstrip()
        delimiter = _FENCE.match(item)
        if delimiter and not fence:
            fence = delimiter.group(1)
            continue
        if fence:
            if delimiter and delimiter.group(1).startswith(fence) and not item[delimiter.end():].strip():
                fence = None
            continue
        json_start = _JSON_START.search(line)
        if structured_depth or json_start or item.lstrip(_DECORATION).startswith('{'):
            # Conservative display-only omission. Raw malformed or partial JSON remains in Logs.
            end = json_start.start() if json_start and not structured_depth else 0
            for token in _JSON_DELIMITER.findall(line[end:]):
                structured_depth += (token in ('{', '[')) - (token in ('}', ']'))
            structured_depth = max(0, structured_depth)
            if not end:
                continue
            line = line[:end].rstrip()
        if (line.startswith(('    ', '\t')) and not line.lstrip().startswith(('-', '*', '+', '|'))
                or len(line) > MAX_LINE or _CODE_LINE.match(item.lstrip(_DECORATION))
                or _INTERNAL_LABEL.match(item.lstrip(_DECORATION))):
            continue
        diagnostic = _DIAGNOSTIC.search(line)
        if diagnostic:
            line = line[:diagnostic.start()].rstrip(_DECORATION)
            if not line:
                continue
        elif json_start and not line.strip(_DECORATION):
            continue
        line = _QUOTED.sub(_quote_text, line)
        line = _ABS_PATH.sub('[내부 경로]', line)
        line = _REL_PATH.sub('[프로젝트 파일]', line)
        line = _ID.sub('[내부 식별자]', line)
        lines.append(line)
    clean = re.sub(r'\n{3,}', '\n\n', '\n'.join(lines)).strip()
    return clean[:MAX_MESSAGE_CHARS].rstrip()


def machine_response(job):
    return job.get('kind') == 'analysis' or bool(job.get('autonomy_run_id') and job.get('kind') == 'review')


def user_item(event):
    """Codex item snapshots only. Tool result/string fields never become chat text."""
    if not isinstance(event, dict) or event.get('type') not in ('item.updated', 'item.completed'):
        return None
    item = event.get('item')
    if not isinstance(item, dict) or item.get('type') != 'agent_message':
        return None
    if not isinstance(item.get('text'), str):
        return None
    return item


def observe_problem(job, event):
    """Retain only a Korean explanation for recognised top-level Codex errors."""
    if event.get('type') == 'turn.completed':
        job.pop('_response_problem', None)
        return
    if event.get('type') not in ('error', 'turn.failed'):
        return
    nested = event.get('error')
    fields = [event.get('message')]
    if isinstance(nested, dict):
        fields += [nested.get('message'), nested.get('code')]
    detail = ' '.join(field[:2048] for field in fields if isinstance(field, str))
    for pattern, explanation in _CODEX_PROBLEMS:
        if pattern.search(detail):
            job['_response_problem'] = explanation
            return


def _observe_review_decision(phase, text):
    phase.pop('review_decision', None)
    lines = text.rstrip().splitlines()
    markers = [line for line in lines if line.lstrip(_DECORATION).startswith('APP_STUDIO_REVIEW')]
    if not markers:
        return
    marker_seen = phase.get('_review_marker_seen')
    phase['_review_marker_seen'] = True
    if marker_seen or len(markers) != 1 or not (match := _REVIEW_DECISION.fullmatch(lines[-1])):
        return
    fence = None
    for line in lines[:-1]:
        item = _MARKDOWN_PREFIX.sub('', line)
        delimiter = _FENCE.match(item)
        if delimiter and not fence:
            fence = delimiter.group(1)
        elif delimiter and delimiter.group(1).startswith(fence) and not item[delimiter.end():].strip():
            fence = None
    if not fence and public_text('\n'.join(lines[:-1])):
        phase['review_decision'] = match.group(1)


def observe_response(job, event, clean):
    """Store the latest safe update per item; duplicates never append another bubble."""
    if machine_response(job):
        return False
    item = user_item(event)
    if item is None:
        return False
    rows = job.setdefault('response_messages', [])
    phase = (job.get('phases') or [{}])[-1]
    text = public_text(clean(item['text']))
    item_id = item.get('id')
    if not isinstance(item_id, str) or not item_id or len(item_id) > 128:
        if event['type'] != 'item.completed' or not text:
            return False
        item_id = hashlib.sha256(text.encode()).hexdigest()
    key = f"{len(job.get('phases') or [])}:{phase.get('_turn_index', 0)}:{item_id}"
    current = next((row for row in rows if row['key'] == key), None)
    completed = event['type'] == 'item.completed'
    if (completed and not (current and current['completed']) and job.get('kind') == 'orchestrate'
            and phase.get('name') == 'review' and type(phase.get('attempt')) is int):
        _observe_review_decision(phase, item['text'])
    if not text:
        if not completed or (current and current['completed']):
            return False
        # Remember the completion so a later replay can't reopen a filtered reply.
        if current:
            current.update(text='', completed=True)
        else:
            rows.append(dict(key=key, text='', completed=True))
            del rows[:-MAX_MESSAGES]
        return current is not None
    if current:
        if current['completed'] or (current['text'] == text and not completed):
            return False
        current.update(text=text, completed=completed)
    else:
        rows.append(dict(key=key, text=text, completed=completed,
                         agent=phase.get('agent') or job.get('agent'),
                         phase=phase.get('name') or job.get('kind')))
        del rows[:-MAX_MESSAGES]
    return True


def _phase_label(name):
    return PHASES.get(name) if isinstance(name, str) else None


def _assistant_name(value):
    # The eight role aliases and project-defined names are display labels, not paths.
    return value if isinstance(value, str) and re.fullmatch(r'[\w.-]{1,64}', value) else None


def _test_status(job, phases):
    attempt = job.get('rework_attempt')
    test_phases = [phase for phase in phases if phase.get('name') == 'test'
                   and (attempt is None or phase.get('attempt') == attempt)]
    statuses = {phase.get('status') for phase in test_phases}
    expected = job.get('required_test_count') or len(test_phases)
    if (test_phases and len(test_phases) == expected
            and all(phase.get('status') == 'succeeded' and phase.get('exit_code') == 0 for phase in test_phases)):
        if attempt is not None and 'source_fingerprint' in job:
            final_source = job['source_fingerprint']
            if not final_source or any(phase.get('source_fingerprint_start') != final_source
                                       or phase.get('source_fingerprint') != final_source for phase in test_phases):
                return 'REVERIFY_REQUIRED'
        return 'PASS'
    if 'failed' in statuses:
        return 'FAIL'
    if statuses & {'interrupted', 'cancelled', 'blocked'}:
        return 'INTERRUPTED'
    if 'running' in statuses:
        return 'RUNNING'
    # Standalone test records created before phase tracking.
    if not test_phases and job.get('kind') == 'test':
        if job.get('status') == 'succeeded' and job.get('exit_code') == 0:
            return 'PASS'
        if job.get('status') == 'failed' and type(job.get('exit_code')) is int and job['exit_code'] != 0:
            return 'FAIL'
    return 'NOT_TESTED'


def _problem(job, task=None):
    status = job.get('status')
    detail = str(job.get('error') or '') + ' ' + str((task or {}).get('stop_reason') or '')
    lowered = detail.lower()
    if status == 'cancelled' or (task or {}).get('cancel_requested_at'):
        return '작업을 취소했습니다. 저장된 변경과 근거를 확인한 뒤 계속할 범위를 결정하세요.'
    if status == 'interrupted':
        return '실행이 중단됐습니다. 저장된 변경과 근거를 확인한 뒤 새 작업 또는 재개 여부를 결정하세요.'
    if status not in {'failed', 'blocked'} and (task or {}).get('status') not in {'BLOCKED','STALE','CONFLICT'}:
        return None
    source_error = job.get('source_error') or {}
    if source_error:
        reason = {
            'tree_file_limit': '소스 파일 수가 검증 한도를 넘었습니다. 상세 로그에서 대상 경로를 확인하고 생성 파일을 정리하세요.',
            'tree_size_limit': '소스 파일 크기나 전체 용량이 검증 한도를 넘었습니다. 상세 로그에서 파일을 확인하고 캐시·빌드 산출물을 분리하세요.',
            'tree_traversal_limit': '프로젝트 트리를 검증 한도 안에서 읽지 못했습니다. 상세 로그에서 경로와 파일 수를 확인하세요.',
            'tree_unsafe_file': '소스에 링크 또는 특수 파일이 있습니다. 상세 로그에서 해당 경로를 확인하세요.',
        }.get(source_error.get('reason'), '등록한 소스 경로를 읽지 못했습니다. 경로와 읽기 권한을 확인하세요.')
        when = ('명령 실행 후 변경사항을 확인하는 단계에서 멈췄습니다.' if source_error.get('checkpoint') == 'after'
                else '명령을 시작하기 전에 소스 검증에서 멈췄습니다.')
        return f'{when} {reason}'
    if 'source tree is unverifiable' in lowered or 'source tree became unverifiable' in lowered:
        return '작업 전후의 소스 검증을 마치지 못했습니다. 프로젝트의 대형 생성 파일과 링크를 확인하세요.'
    if 'git ownership policy' in lowered:
        return '등록 경로의 독립 Git 저장소를 확인할 수 없습니다. Git 화면에서 저장소 경계와 상태를 확인하세요.'
    if 'registered workspace path changed' in lowered:
        return '작업을 등록한 뒤 프로젝트 경로가 바뀌었습니다. 현재 워크스페이스에서 새 작업을 등록하세요.'
    if 'no test command' in lowered or 'configured test command/profile' in lowered:
        return '실행할 테스트 명령이 설정되지 않았습니다. 설정에서 테스트 명령을 저장한 뒤 다시 실행하세요.'
    if 'permission is disabled' in lowered or 'requires explicit execute permission' in lowered:
        return '프로젝트 설정에서 필요한 AI 또는 명령 실행 권한을 승인한 뒤 다시 실행하세요.'
    if 'installed codex cli was not found' in lowered:
        return 'App Studio 서버에서 Codex CLI를 찾지 못했습니다. 서버의 실행 환경에서 Codex 설치 경로를 확인하세요.'
    if 'fresh independent review session' in lowered:
        return '구현과 분리된 독립 검수 세션을 확인하지 못해 자동 보완을 멈췄습니다. 검수 실행 기록을 확인하세요.'
    if 'execution configuration changed' in lowered:
        return '작업 도중 실행 설정이나 프로젝트 정책이 바뀌었습니다. 현재 설정과 저장된 결과를 확인하세요.'
    if 'automatic rework requires explicit edit permission' in lowered:
        return '자동 보완에 필요한 프로젝트 편집 권한을 확인하지 못했습니다. 설정과 검수 결과를 확인하세요.'
    if 'credential-use approval' in lowered or 'credentials selected for this test' in lowered:
        return '민감정보 사용 승인 범위가 바뀌거나 만료되어 테스트를 멈췄습니다. 현재 설정에서 필요한 항목만 다시 승인하세요.'
    if any(key in lowered for key in ('scope', 'conflict', 'ownership', 'stale', 'fingerprint', 'source tree')):
        return '작업 소유권 또는 소스 범위를 확인할 수 없어 검증을 멈췄습니다. 현재 변경과 승인 범위를 대조하세요.'
    if any(key in lowered for key in ('permission', 'consent', 'approval', 'grant')):
        return '실행에 필요한 권한이나 승인을 확인할 수 없습니다. 프로젝트의 승인 상태를 확인하세요.'
    if any(key in lowered for key in ('timeout', 'time limit', 'timed out')):
        return '시간 한도 안에 실행을 마치지 못했습니다. 저장된 결과를 확인하고 작업 범위를 줄이세요.'
    if any(key in lowered for key in ('not found', 'unavailable', 'could not start', 'sandbox')):
        return '현재 실행 환경에서 필요한 구성 요소를 시작할 수 없습니다. 실행 환경과 상세 로그를 확인하세요.'
    recovery = {
        'limit': '자동 보완 한도에 도달했습니다. 마지막 테스트와 독립 검수 결과를 확인하세요.',
        'review_blocked': '독립 검수에서 추가 확인이 필요한 조건을 발견해 자동 진행을 멈췄습니다. 검수 응답을 확인하세요.',
        'review_undetermined': '현재 근거로는 자동으로 보완할 범위를 확인하지 못했습니다. 독립 검수 응답과 상세 로그를 확인하세요.',
    }.get(job.get('recovery_stop'))
    if recovery:
        return recovery
    phases = [phase for phase in job.get('phases', [])
              if phase.get('attempt', job.get('rework_attempt')) == job.get('rework_attempt')]
    if job.get('kind') == 'test' or any(p.get('name') == 'test' and p.get('status') == 'failed' for p in phases):
        return '테스트가 통과하지 못했습니다. 상세 개발 모드 또는 원본 로그에서 실패한 검사를 확인하세요.'
    if status == 'failed' and job.get('_response_problem'):
        return job['_response_problem']
    failed_ai = next((phase for phase in reversed(phases) if phase.get('ai') and phase.get('status') == 'failed'
                      and type(phase.get('exit_code')) is int and phase['exit_code'] != 0), None)
    if failed_ai:
        stage = _phase_label(failed_ai.get('name')) or '현재'
        changes = ' 실행 중 남은 변경사항은 Git 화면에서 확인하세요.' if job.get('changed_files') else ''
        return f'{stage} 단계의 에이전트가 오류로 종료됐습니다. 해당 단계의 상세 로그에서 실행 결과를 확인하세요.{changes}'
    return '실행을 완료하지 못했습니다. 영향 범위와 원인 확인에 필요한 근거를 상세 로그에서 확인하세요.'


def _native_attempts(task, output):
    """Match this job's recorded, pinned CLI result to the saved attempt bytes."""
    if not isinstance(output, str):
        return
    decoder = json.JSONDecoder()
    roles = {(row.get('evidence'), row.get('evidence_hash')): row.get('agent')
             for row in task.get('usage', []) if isinstance(row, dict) and row.get('evidence_status') == 'HASH_VERIFIED'}
    output = output[-200000:]
    for start in re.finditer(r'(?m)^\{', output):
        try:
            envelope, _ = decoder.raw_decode(output, start.start())
        except (ValueError, RecursionError):
            continue
        if envelope.get('id') != task['native_task_id'] or not isinstance(envelope.get('attempts'), list):
            continue
        for attempt in envelope['attempts'][-MAX_MESSAGES:]:
            if not isinstance(attempt, dict) or not isinstance(attempt.get('observed'), dict):
                continue
            path, digest = attempt.get('evidence'), attempt.get('evidence_sha256')
            if isinstance(path, str) and isinstance(digest, str):
                yield dict(path=path, sha256=digest, session_id=attempt['observed'].get('session'),
                           role=roles.get((path, digest)), attempt=attempt)


def _native_run_has_time(job, report):
    try:
        run = next(phase for phase in job.get('phases', []) if phase.get('name') == 'native_run')
        recorded = datetime.fromisoformat(report['at'])
        started = datetime.fromisoformat(run['started_at']).replace(microsecond=0)
        finished = datetime.fromisoformat(run.get('finished_at') or job.get('finished_at')).replace(microsecond=0)
        return started <= recorded <= finished
    except (KeyError, StopIteration, TypeError, ValueError):
        return False


def _native_messages(task, root, clean, job):
    if not root or not task or task.get('adapter_id') != 'portfolio-cli-v1':
        return []
    if task.get('status') in {'CONFLICT', 'STALE'}:
        return []
    task_id = task.get('native_task_id')
    if not isinstance(task_id, str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,63}', task_id):
        return []
    if (task.get('verification') or {}).get('status') == 'CONFLICT':
        return []
    known_job = job.get('id') in (task.get('job_id'), task.get('previous_job_id'))
    evidence_rows = list(_native_attempts(task, job.get('output'))) if job.get('execution_owner') == 'project_native' else []
    saved = (task.get('verification') or {}).get('evidence', [])[-MAX_MESSAGES:]
    saved_by_path = {row['path']: row for row in saved if isinstance(row, dict) and isinstance(row.get('path'), str)}
    if evidence_rows:
        for row in evidence_rows:
            bound = saved_by_path.get(row['path'], {})
            if row['sha256'] == bound.get('sha256') and row['session_id'] == bound.get('session_id'):
                row['role'] = bound.get('role') or row['role']
    elif known_job:
        evidence_rows = list(saved_by_path.values())
    messages = []
    for evidence in evidence_rows[-MAX_MESSAGES:]:
        path = evidence.get('path')
        if not isinstance(path, str) or not re.fullmatch(
            fr'tmp/orchestration-runs/{re.escape(task_id)}/[a-f0-9]{{32}}/(?:primary|fallback)\.json', path
        ):
            continue
        try:
            raw = bounded_read(root, path)
            if hashlib.sha256(raw).hexdigest() != evidence.get('sha256'):
                continue
            report = json.loads(raw)
            if (not isinstance(report, dict) or not isinstance(report.get('observed'), dict)
                    or not evidence.get('session_id')
                    or report['observed'].get('session') != evidence['session_id']
                    or not isinstance(report.get('telemetry'), dict) or report['telemetry'].get('stream_complete') is not True):
                continue
            attempt = evidence.get('attempt')
            if attempt and any(report.get(key) != attempt.get(key) for key in ('observed', 'input', 'exit_code', 'failure', 'telemetry')):
                continue
            if not attempt and job.get('id') is not None and not _native_run_has_time(job, report):
                continue
            text = public_text(clean(report['output'])) if isinstance(report.get('output'), str) else ''
        except (HTTPException, OSError, ValueError, RecursionError):
            continue
        if text:
            role = evidence.get('role')
            messages.append(dict(text=text, agent=_assistant_name(role), phase=_phase_label(role)))
    return messages


def _codex_records(output):
    """Read an individual JSON record, an array of records, or JSONL with diagnostics."""
    try:
        records = json.loads(output)
    except (ValueError, RecursionError):
        decoder = json.JSONDecoder()
        end = 0
        for match in re.finditer(r'(?m)^[ \t]*(\{)', output):
            if match.start(1) < end:
                continue
            try:
                record, end = decoder.raw_decode(output, match.start(1))
            except (ValueError, RecursionError):
                continue
            yield record
    else:
        if isinstance(records, dict):
            yield records
        elif isinstance(records, list):
            yield from (record for record in records if isinstance(record, dict))


def _replay_legacy(job, clean, journal):
    """Use only the saved Codex stream and independent phase boundaries for legacy display."""
    kind = job.get('kind')
    replay = dict(kind=kind, agent=job.get('agent'), phases=[], response_messages=[])
    if kind not in {'ai', 'review', 'orchestrate'} or machine_response(job):
        return replay
    phase = None
    chunks = []

    def consume():
        if not chunks or phase is None:
            return
        replay['phases'].append(phase)
        replay.pop('_response_problem', None)
        for event in _codex_records(''.join(chunks)):
            if event.get('type') in ('thread.started', 'turn.started'):
                phase['_turn_index'] = phase.get('_turn_index', 0) + 1
            observe_problem(replay, event)
            observe_response(replay, event, clean)
        chunks.clear()

    for event, data in journal:
        if event in ('phase.start', 'phase.finish', 'gap'):
            consume()
            phase = None
            if event == 'phase.start' and isinstance(data, dict) and data.get('ai') is not False:
                name = data.get('name')
                if name in ('ai', 'design', 'implement', 'review'):
                    phase = dict(name=name, agent=data.get('agent') or data.get('role'))
        elif event == 'output' and isinstance(data, dict) and phase is not None:
            value = data.get('text')
            if isinstance(value, str) and not data.get('truncated'):
                chunks.append(value)
    consume()

    output = job.get('output')
    if not replay['phases'] and kind in {'ai', 'review'} and isinstance(output, str):
        saved_phase = (job.get('phases') or [{}])[0]
        phase = dict(name=kind, agent=saved_phase.get('agent') or saved_phase.get('role'))
        chunks.append(output[-200000:])
        consume()
    return replay


def response_view(job, clean, task=None, root=None, journal=()):
    phases = job.get('phases') or []
    current_phase = phases[-1] if phases else {}
    phase_label = _phase_label(current_phase.get('name') or job.get('kind'))
    if job.get('rework_attempt', 0) in (1, 2) and phase_label:
        phase_label = f'{phase_label} · 자동 보완 {job["rework_attempt"]}회차'
    names = [phase.get('agent') or phase.get('role') for phase in phases] + [job.get('agent')]
    problem_job = job
    if job.get('kind') == 'native':
        messages = _native_messages(task, root, clean, job)
        names += [row['agent'] for row in messages]
        if task and task.get('job_id') and task['job_id'] != job.get('id'):
            task = None
    else:
        saved = job.get('response_messages')
        if not isinstance(saved, list):
            replay = _replay_legacy(job, clean, journal)
            saved = replay['response_messages']
            names += [phase.get('agent') for phase in replay['phases']]
            if replay.get('_response_problem'):
                problem_job = {**job, '_response_problem': replay['_response_problem']}
        messages = [
            dict(text=text, agent=_assistant_name(row.get('agent')), phase=_phase_label(row.get('phase')))
            for row in saved[-MAX_MESSAGES:] if isinstance(row, dict) and (text := public_text(row.get('text')))
        ]
    distinct = {(row['text'], row['agent'], row['phase']): row for row in messages}
    verification = job.get('verification_status')
    if job.get('kind') == 'orchestrate' and not job.get('verified_at'):
        if current_phase.get('name') == 'review' and current_phase.get('status') == 'running':
            verification = 'RUNNING'
        elif verification == 'FAIL' and not any(phase.get('name') == 'review' for phase in phases):
            verification = 'NOT_TESTED'
    if task and verification != 'REVERIFY_REQUIRED':
        verification = (task.get('verification') or {}).get('status') or verification
        if task.get('status') in {'STALE','CONFLICT','BLOCKED','CANCELLED'} or task.get('cancel_requested_at'):
            verification = 'REVERIFY_REQUIRED'
    review_status = verification if verification in {
        'PASS','FAIL','NEEDS_REVIEW','NEEDS_REVIEW_APPROVAL','REVERIFY_REQUIRED','NOT_TESTED','CONFLICT','RUNNING'
    } else 'NOT_TESTED'
    task_status = (task or {}).get('status')
    needs_approval = (review_status in {'NEEDS_REVIEW','REVERIFY_REQUIRED','CONFLICT'}
                      or any(state in APPROVAL_WAIT for state in (job.get('status'), verification, task_status))
                      or task_status in {'NEEDS_REVIEW','REVIEW','BLOCKED'})
    problem = _problem(problem_job, task)
    if problem:
        next_action = '원인을 확인하고 현재 승인과 작업 범위에서 다시 실행할 수 있는지 판단하세요.'
    elif needs_approval:
        next_action = '검수 근거와 승인 상태를 확인하세요.'
    elif job.get('status') in {'queued','running'}:
        if job.get('kind') == 'orchestrate' and job.get('rework_attempt', 0):
            next_action = '검수 결과에 따라 보완 중입니다. 변경 후 테스트와 독립 검수를 다시 실행합니다.'
        else:
            next_action = '진행 중인 결과가 도착하면 여기에 표시됩니다.'
    else:
        next_action = '변경사항과 확인된 검증 결과를 검토하세요.'
    return dict(
        status=job.get('status'),
        phase=phase_label,
        agents=list(dict.fromkeys(value for name in names if (value := _assistant_name(name)) is not None)),
        messages=list(distinct.values())[-MAX_MESSAGES:],
        changed_count=len(job.get('changed_files') or []),
        test_status=_test_status(job, phases),
        review_status=review_status,
        error_summary=problem,
        next_action=next_action,
        needs_approval=needs_approval,
    )


def summary_event(row):
    if row['type'] not in SUMMARY_EVENTS or not row.get('job_id'):
        return None
    return {**row, 'data': {}}
