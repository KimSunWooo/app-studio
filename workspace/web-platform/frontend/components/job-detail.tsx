'use client';

import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { Square } from 'lucide-react';
import { active, Application, Job, post, text, date } from '@/lib/api';
import { Badge, Empty, ErrorBox, JsonView, Loading, Success, VerificationNotice, useMutation, useResource } from './common';
import { RetryJob, JobPhases } from './job-extras';
import { HierarchyJobReadout } from './hierarchy';
import { JobResponseSummary, publicRequestError, ResponseModes, useResponseMode } from './job-response';

function ReviewAttestation({ appId, job, onChanged, raw }: { appId: string; job: Job; onChanged: () => void; raw: boolean }) {
  const mutation = useMutation(onChanged);
  const [verdict, setVerdict] = useState('PASS');
  const [evidence, setEvidence] = useState('');
  if (!['review', 'orchestrate'].includes(job.kind)) return null;
  if (job.verification_status === 'REVERIFY_REQUIRED' || job.verification_invalid_reason) {
    return <div className="review-attestation">
      <div className="panel-heading"><h3>독립 검수 결과 확인</h3><Badge value="REVERIFY_REQUIRED" /></div>
      <p className="form-note">이전 검수 결과에는 새 확인을 추가할 수 없습니다. 현재 프로젝트에서 읽기 전용 검수를 다시 실행하세요.</p>
      <Link className="button" href={`/apps/${appId}/tests`}>독립 검수 다시 실행</Link>
    </div>;
  }
  if (job.status !== 'succeeded') return null;
  return <details className="review-attestation">
    <summary>운영자 검수 확인 및 기록</summary>
    <p className="form-note">검수 보고서와 실제 근거를 확인한 뒤 판정을 기록하세요.</p>
    <form onSubmit={event => {
      event.preventDefault();
      void mutation.run(() => post(`/api/apps/${appId}/jobs/${job.id}/verification`, { confirmed: true, status: verdict, evidence }),
        '근거와 함께 운영자 검수 확인이 기록되었습니다.');
    }} className="form-grid">
      <label>확인한 검수 판정<select value={verdict} onChange={e => setVerdict(e.target.value)}>
        <option value="PASS">통과</option><option value="FAIL">실패</option>
      </select></label>
      <label>실제 검증 근거<textarea rows={3} minLength={10} value={evidence} onChange={e => setEvidence(e.target.value)}
        placeholder="검수 보고서, 관측 결과 또는 증거 파일을 기록하세요." required /></label>
      <button className="button" disabled={mutation.busy || evidence.trim().length < 10}>검수 근거 확인 및 기록</button>
    </form>
    {mutation.error && <p className="notice danger" role="alert">{raw ? mutation.error.message : publicRequestError(mutation.error)}</p>}
    <Success message={mutation.success} />
    {raw && job.verification_evidence && <JsonView value={job.verification_evidence} />}
  </details>;
}

export function JobDetail({ app, jobId, onChanged, eventVersion }: {
  app: Application; jobId: string | null; onChanged?: () => void; eventVersion?: number;
}) {
  const { data: job, error, loading, refresh } = useResource<Job>(jobId ? `/api/apps/${app.id}/jobs/${jobId}` : null, 1800);
  const { mode, setMode } = useResponseMode(app.id);
  const mutation = useMutation(handleChanged);
  const output = useRef<HTMLPreElement>(null);
  const lastRefresh = useRef<number>(0);
  const refreshTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [follow, setFollow] = useState(true);

  function handleChanged() {
    refresh();
    onChanged?.();
  }

  useEffect(() => {
    if (!jobId || !eventVersion || refreshTimer.current) return;
    const wait = Math.max(0, 350 - (Date.now() - lastRefresh.current));
    refreshTimer.current = setTimeout(() => {
      refreshTimer.current = null;
      lastRefresh.current = Date.now();
      refresh();
    }, wait);
  }, [jobId, eventVersion, refresh]);
  useEffect(() => () => {
    if (refreshTimer.current) clearTimeout(refreshTimer.current);
    refreshTimer.current = null;
  }, [jobId]);
  useEffect(() => {
    if (mode === 'raw' && follow && output.current) output.current.scrollTop = output.current.scrollHeight;
  }, [job?.output, mode, follow]);

  if (!jobId) return <section className="panel"><Empty title="실행 결과를 기다리고 있습니다"
    description="작업이 시작되면 에이전트 응답과 진행 상황을 확인할 수 있습니다." /></section>;

  const messageError = error || mutation.error;
  const advanced = mode !== 'summary';
  const raw = mode === 'raw';
  const files = Array.isArray(job?.changed_files) ? job.changed_files.filter((path: unknown): path is string => typeof path === 'string') : [];
  return <section className="panel job-detail">
    <div className="panel-heading"><h3>작업 응답</h3><div className="actions">
      {job && <Badge value={job.status} />}
      {job && active(job) && <button className="button small danger-button" disabled={mutation.busy}
        onClick={() => void mutation.run(() => post(`/api/apps/${app.id}/jobs/${jobId}/cancel`), '취소 요청이 반영되었습니다.')}>
        <Square size={13} />중지
      </button>}
    </div></div>
    <ResponseModes mode={mode} onChange={setMode} />
    {messageError && (raw ? <ErrorBox error={messageError} retry={refresh} /> :
      <div className="notice danger" role="alert">
        <span>{publicRequestError(messageError, error ? 'load' : 'action')}</span>
        <button className="button small" onClick={refresh}>다시 조회</button>
        <button className="button small" onClick={() => setMode('raw')}>상세 오류 보기</button>
      </div>)}
    <Success message={mutation.success} />
    {loading && !job ? <Loading label="작업 결과 조회 중…" /> : job && <>
      {(job.verification_status === 'REVERIFY_REQUIRED' || job.verification_invalid_reason) && <VerificationNotice appId={app.id} job />}
      {!raw && <JobResponseSummary job={job} />}
      {!!job.attachments?.length && <div className="job-attachment-picker">
        <h4>참고 파일</h4>
        <ul className="job-attachment-list" aria-label="작업 참고 파일">
          {job.attachments.map((file, index) => <li key={`${file.name}-${index}`}>
            <span title={file.name}>{file.name}</span>
          </li>)}
        </ul>
      </div>}
      <nav className="response-links" aria-label="작업 근거 바로가기">
        <Link href={`/apps/${app.id}/code`}>코드 보기</Link>
        <Link href={`/apps/${app.id}/git`}>변경사항 보기</Link>
        <Link href={`/apps/${app.id}/logs?job=${encodeURIComponent(job.id)}`}>로그 메뉴에서 보기</Link>
        {!raw && <button type="button" className="button small" onClick={() => setMode('raw')}>상세 실행 로그 보기</button>}
      </nav>
      {advanced && <div className="response-development-details">
        <div className="detail-foot"><h4>변경 파일</h4>
          {files.length ? <ul className="response-file-list">{files.map(path => <li key={path}>
            <Link href={`/apps/${app.id}/code?file=${encodeURIComponent(path)}`}>{path}</Link>
          </li>)}</ul> : <p className="muted">확인된 변경 파일이 없습니다.</p>}
        </div>
        <JobPhases job={job} />
        {job.hierarchy_task_id && <HierarchyJobReadout appId={app.id} taskId={String(job.hierarchy_task_id)} />}
        <RetryJob key={job.id} app={app} job={job} onRetried={handleChanged} />
      </div>}
      {raw && <div className="response-raw">
        <div className="panel-heading"><h4>원본 실행 로그</h4><label className="checkbox-label">
          <input type="checkbox" checked={follow} onChange={e => setFollow(e.target.checked)} />출력 따라가기
        </label></div>
        <div className="job-facts"><span>시작 <b>{date(job.started_at)}</b></span>
          <span>종료코드 <b>{job.exit_code ?? '미확인'}</b></span><span>세션 <code>{job.session_id || '기록 없음'}</code></span>
        </div>
        <pre ref={output} className="console-output" aria-label="원본 실행 출력" tabIndex={0} onScroll={e => {
          const el = e.currentTarget;
          if (el.scrollHeight - el.scrollTop - el.clientHeight > 70) setFollow(false);
        }}>{job.output || job.error || (active(job) ? '실행 출력을 기다리고 있습니다…' : '출력 기록이 없습니다.')}</pre>
        {job.error && <div className="notice danger">{text(job.error)}</div>}
        <a href={`/api/apps/${app.id}/logs/download?job_id=${encodeURIComponent(job.id)}`} download>이 작업의 원본 이벤트 다운로드</a>
        {job.usage && <details><summary>실측 사용량 증거</summary><JsonView value={job.usage} /></details>}
      </div>}
      <ReviewAttestation key={job.id} appId={app.id} job={job} onChanged={handleChanged} raw={raw} />
    </>}
  </section>;
}
