'use client';

import { useEffect, useId, useState } from 'react';
import { ApiError, Job, JobResponseMessage } from '@/lib/api';
import { ResponseMarkdown } from './response-markdown';

export type ResponseMode = 'summary' | 'detailed' | 'raw';

const ROLE_LABELS: Record<string, string> = {
  inspector: '분석 담당', backend_developer: '백엔드 개발자', frontend_developer: '프런트엔드 개발자',
  mobile_developer: '모바일 개발자', developer: '개발 담당', architect: '설계 담당', planner: '기획 담당',
  reviewer: '독립 검수자', qa_reviewer: '독립 검수자', publisher: '게시 담당',
};
const PHASE_LABELS: Record<string, string> = {
  ai: 'AI 작업', design: '설계', develop: '구현', implement: '구현', test: '테스트', build: '빌드',
  analysis: '분석', review: '독립 검수', native_init: '프로젝트 작업 등록', native_run: '프로젝트 단계 실행',
  native_resume: '프로젝트 작업 재개', orchestrate: '작업 조정', native: '프로젝트 자체 오케스트레이션',
};
const TEST_LABELS: Record<string, string> = {
  PASS: '통과', FAIL: '실패', NOT_TESTED: '실행 근거 없음', RUNNING: '진행 중', INTERRUPTED: '중단',
  REVERIFY_REQUIRED: '재검증 필요',
};
const REVIEW_LABELS: Record<string, string> = {
  PASS: '통과 확인', FAIL: '실패', NOT_TESTED: '확인된 검수 없음', RUNNING: '진행 중',
  NEEDS_REVIEW: '근거 확인 필요', NEEDS_REVIEW_APPROVAL: '검수 승인 필요',
  REVERIFY_REQUIRED: '재검수 필요', CONFLICT: '검수 근거 충돌', INTERRUPTED: '중단', BLOCKED: '차단', UNKNOWN: '미확인',
};
const APPROVAL_WAIT = { result: '저장된 작업이 승인을 기다리고 있습니다.', next: '승인 조건과 검수 근거를 확인하세요.' };
const STATUS_TEXT: Record<string, { result: string; next: string }> = {
  queued: { result: '작업이 대기열에 등록되었습니다.', next: '실행이 시작되면 응답이 표시됩니다.' },
  running: { result: '작업을 실행하고 있습니다.', next: '진행 상황과 검증 결과를 확인하세요.' },
  succeeded: { result: '실행이 종료되었습니다.', next: '실제 테스트와 검수 근거를 확인하세요.' },
  failed: { result: '작업 실행에 실패했습니다.', next: '상세 로그를 확인하고 원인을 해결한 뒤 다시 시도하세요.' },
  blocked: { result: '실행에 필요한 조건을 충족하지 못했습니다.', next: '프로젝트 권한과 작업 소유권을 확인하세요.' },
  cancelled: { result: '작업이 취소되었습니다.', next: '진행 중 변경사항을 확인한 뒤 다음 작업을 선택하세요.' },
  interrupted: { result: '작업이 중단되었습니다.', next: '저장된 상태와 변경사항을 먼저 확인하세요.' },
  approval_wait: APPROVAL_WAIT,
  awaiting_approval: APPROVAL_WAIT,
  APPROVAL_WAIT,
};

const MODE_LABELS: Record<ResponseMode, string> = {
  summary: '자연어 요약', detailed: '상세 개발', raw: '원본 로그',
};

function isResponseMode(value: unknown): value is ResponseMode {
  return value === 'summary' || value === 'detailed' || value === 'raw';
}

export function useResponseMode(appId: string) {
  const key = `studio:response-mode:${appId}`;
  const [preference, setPreference] = useState({ key: '', mode: 'summary' as ResponseMode });
  useEffect(() => {
    let saved: string | null = null;
    try { saved = window.localStorage.getItem(key); } catch { /* Session-level choice still works. */ }
    setPreference({ key, mode: isResponseMode(saved) ? saved : 'summary' });
  }, [key]);
  function setMode(mode: ResponseMode) {
    setPreference({ key, mode });
    try { window.localStorage.setItem(key, mode); } catch { /* Browser storage may be disabled. */ }
  }
  return { mode: preference.key === key ? preference.mode : 'summary' as ResponseMode, setMode };
}

export function ResponseModes({ mode, onChange }: { mode: ResponseMode; onChange: (mode: ResponseMode) => void }) {
  const group = useId();
  return <fieldset className="response-modes">
    <legend>응답 표시 방식</legend>
    {(Object.keys(MODE_LABELS) as ResponseMode[]).map(value => <label key={value} className={value === mode ? 'selected' : ''}>
      <input type="radio" name={group} checked={value === mode} onChange={() => onChange(value)} />
      {MODE_LABELS[value]}
    </label>)}
  </fieldset>;
}

function label(value: unknown, labels: Record<string, string>, fallback: string) {
  return typeof value === 'string' && Object.hasOwn(labels, value) ? labels[value] : fallback;
}

export function agentLabel(value: unknown, fallback = '에이전트 미확인') {
  return label(value, ROLE_LABELS, typeof value === 'string' && /^[\p{L}\p{N}_ -]{1,64}$/u.test(value) ? value : fallback);
}

export function publicRequestError(error: Error, action: 'load' | 'action' = 'action') {
  if (error instanceof ApiError) {
    if (error.status === 401) return '로그인 상태를 확인하지 못했습니다. 다시 로그인한 뒤 조회하세요.';
    if (error.status === 403) return '프로젝트 권한이 필요합니다. 설정에서 해당 권한을 확인하세요.';
    if (error.status === 404) return '저장된 작업을 찾을 수 없습니다. 작업 목록에서 다른 항목을 선택하세요.';
    if (error.status === 409) return '현재 작업 상태 또는 다른 실행과 충돌했습니다. 최신 상태와 실행 소유권을 확인하세요.';
    if (error.status === 422 || error.status === 400) return '요청의 설정을 확인해야 합니다. 작업 조건이나 근거를 다시 확인하세요.';
  }
  if (error instanceof TypeError) return 'App Studio에 연결할 수 없습니다. 서버 연결을 확인한 뒤 다시 시도하세요.';
  return action === 'load' ? '작업 결과를 불러올 수 없습니다. 다시 조회하거나 상세 오류를 확인하세요.'
    : '요청을 처리하지 못했습니다. 작업 상태를 확인하고 필요하면 상세 오류를 열어보세요.';
}

function publicMessages(messages: JobResponseMessage[] | undefined) {
  const seen = new Set<string>();
  return (Array.isArray(messages) ? messages : []).filter(message => {
    if (typeof message?.text !== 'string' || !message.text.trim()) return false;
    const key = `${message.agent || ''}/${message.phase || ''}/${message.text.trim()}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

export function JobResponseSummary({ job }: { job: Job }) {
  const response = job.user_response;
  const messages = publicMessages(response?.messages);
  const state = Object.hasOwn(STATUS_TEXT, job.status) ? STATUS_TEXT[job.status]
    : { result: '작업 상태를 확인할 수 없습니다.', next: '상세 기록을 확인하세요.' };
  const agents = Array.isArray(response?.agents) ? response.agents.map(value => agentLabel(value)).filter(Boolean) : [];
  const phase = response?.phase || label(job.phases?.at(-1)?.name || job.kind, PHASE_LABELS, '단계 미확인');
  const testStatus = label(response?.test_status, TEST_LABELS, '실행 근거 없음');
  const reviewStatus = label(response?.review_status || job.verification_status, REVIEW_LABELS, '확인된 검수 없음');
  const historicalReview = label(job.historical_verification_status, REVIEW_LABELS, '');
  const changeCount = Number.isSafeInteger(response?.changed_count) ? response?.changed_count
    : Array.isArray(job.changed_files) ? job.changed_files.length : null;
  return <div className="job-response">
    <dl className="response-facts">
      <div><dt>담당 에이전트</dt><dd>{agents.length ? [...new Set(agents)].join(', ') : agentLabel(job.agent, '설정된 작업')}</dd></div>
      <div><dt>현재 단계</dt><dd>{phase}</dd></div>
      <div><dt>변경 파일</dt><dd>{changeCount == null ? '미확인' : `${changeCount}개`}</dd></div>
      <div><dt>테스트</dt><dd>{testStatus}</dd></div>
      <div><dt>독립 검수</dt><dd>{reviewStatus}</dd></div>
      {historicalReview && historicalReview !== reviewStatus && <div><dt>기록 당시 검수</dt><dd>{historicalReview}</dd></div>}
      <div><dt>승인</dt><dd>{response?.needs_approval ? '확인 필요' : response ? '대기 중인 승인 없음' : '미확인'}</dd></div>
    </dl>
    <p className="response-status" role="status">{state.result}</p>
    {response?.error_summary && <p className="notice danger" role="alert">{response.error_summary}</p>}
    <div className="response-thread" aria-label="에이전트 응답" aria-live="polite" aria-relevant="additions text">
      {!messages.length && <p className="muted">{job.status === 'queued' || job.status === 'running'
        ? '에이전트의 응답을 기다리는 중입니다.' : '저장된 기록에서 표시할 에이전트 응답을 확인하지 못했습니다.'}</p>}
      {messages.map((message, index) => <article className="response-message" key={index}>
        <div className="response-message-header"><strong>{agentLabel(message.agent, '에이전트')}</strong>
          {message.phase && <small>{message.phase}</small>}</div>
        <ResponseMarkdown source={message.text} />
      </article>)}
    </div>
    <div className="response-next"><strong>다음 작업</strong><p>{response?.next_action || state.next}</p></div>
  </div>;
}
