'use client';
import { ExecutionGuard, useStudioGuard } from './hierarchy';

import { useState } from 'react';
import Link from 'next/link';
import { RotateCcw } from 'lucide-react';
import { active, Application, Data, date, duration, Job, post, text } from '@/lib/api';
import { Badge, ErrorBox, Success, useMutation, useResource } from './common';

export function RetryJob({ app, job, onRetried }: { app: Application; job: Job; onRetried: () => void }) {
  const guard = useStudioGuard(app.id, ['ai', 'review', 'test', 'build'].includes(job.kind));
  const agents = useResource<Data[]>(`/api/apps/${app.id}/agents`);
  const [fallback, setFallback] = useState(false);
  const [created, setCreated] = useState<Job | null>(null);
  const mutation = useMutation(onRetried);
  const role = agents.data?.find(agent => agent.name === job.agent);
  const fallbackRoles = job.kind === 'orchestrate' ? ['product_planner', 'backend_developer', 'qa_reviewer'] : [job.agent || (job.kind === 'review' ? 'qa_reviewer' : '')];
  const fallbacks = fallbackRoles.map(name => ({ name, model: agents.data?.find(agent => agent.name === name)?.fallback }));
  const canUseFallback = ['ai', 'review', 'orchestrate'].includes(job.kind) && fallbacks.every(value => value.model);
  const canRetry = ['failed', 'blocked', 'interrupted', 'cancelled'].includes(job.status);
  if (!canRetry) return null;
  if (job.kind === 'native') return <p className="form-note">원본 단계는 일반 작업으로 재시도할 수 없습니다. 프로젝트 조정에서 checkpoint·소유권을 확인하세요. 재개는 gate off · NOT TESTED입니다.</p>;

  async function retry() {
    if (guard.reason) return;
    await mutation.run(async () => {
      const result = await post<Job>(`/api/apps/${app.id}/jobs`, {
        kind: job.kind, retry_of: job.id, use_fallback: fallback,
        ...(job.agent ? { agent: job.agent } : {}), prompt: job.prompt || '',
        ...(job.profile ? { profile: job.profile } : {})
      });
      setCreated(result);
    }, '명시적으로 선택한 새 재시도 작업이 등록되었습니다. 이전 작업 기록은 유지됩니다.');
  }

  return <div className="retry-panel"><ExecutionGuard reason={guard.reason} />
    <div className="panel-heading"><h3>실패 작업 재시도</h3><span>자동 재시도 없음 · 최대 2회</span></div>
    <p>원본의 역할·지시·종류를 유지합니다. 모델을 바꾸려면 아래 Fallback을 직접 선택하세요.</p>
    <div className="retry-options">
      <label className="checkbox-label"><input type="checkbox" checked={fallback} disabled={!canUseFallback} onChange={event => setFallback(event.target.checked)} />
        설정된 Fallback 모델 사용 {canUseFallback ? <code>{fallbacks.map(value => `${value.name}: ${value.model}`).join(' · ')}</code> : '(모든 선택 역할에 Fallback 설정 필요)'}
      </label>
      <button className="button" disabled={Boolean(guard.reason) || mutation.busy || Boolean(created) || (fallback && !canUseFallback)} onClick={retry}><RotateCcw size={14} />{fallback ? 'Fallback으로 명시 재시도' : '같은 설정으로 재시도'}</button>
    </div>
    <p className="form-note">선택 모델: {fallback ? fallbacks.map(value => `${value.name}: ${value.model || '미설정'}`).join(' · ') : job.requested_model || role?.model || '역할 선언 / 기존 CLI 설정 상속'}. 실제 관측 모델: {job.observed_model || '미확인'}. 검수 역할은 재시도에서도 읽기 전용입니다.</p>
    <ErrorBox error={mutation.error || agents.error} /><Success message={mutation.success} />
    {created && <Link className="retry-created" href={`/apps/${app.id}/develop`}>새 작업 <code>{created.id}</code> · <Badge value={created.status} /> · Develop에서 결과 확인 →</Link>}
  </div>;
}

export function JobPhases({ job }: { job: Job }) {
  const phases = Array.isArray(job.phases) ? job.phases : [];
  return <div className="job-phase-evidence">
    <div className="panel-heading"><h3>실행 단계와 관측 사용량</h3><span>{job.usage_complete === true ? '제공된 사용량 집계 완료' : '일부 또는 미제공 사용량'}</span></div>
    <div className="job-facts"><span>요청 모델 <b>{job.requested_model || (phases.length === 1 ? phases[0].requested_model || 'CLI 상속' : phases.length > 1 ? '단계별 설정' : '미확인')}</b></span><span>최근 관측 모델 <b>{job.observed_model || '미확인'}</b></span>{job.retry_of && <span>이전 시도 <code>{job.retry_of}</code></span>}</div>
    {phases.length ? <div className="phase-list">{phases.map((phase: Data, index: number) => <div key={`${phase.name}-${index}`} className="phase-row">
      <div><span className="phase-number">{index + 1}</span><strong>{phase.name || phase.kind || `단계 ${index + 1}`}</strong><small>{phase.role || phase.agent || 'configured command'}</small><Badge value={(phase.status === 'running' && !active(job) ? job.status === 'cancelled' ? 'cancelled' : 'interrupted' : phase.status) || (phase.exit_code === 0 ? 'succeeded' : phase.exit_code != null ? 'failed' : active(job) ? 'running' : 'unknown')} /></div>
      <dl><dt>종료코드</dt><dd>{phase.exit_code ?? '미확인'}</dd><dt>소요 시간</dt><dd>{duration(phase.duration_seconds ?? (phase.started_at && phase.finished_at ? (new Date(phase.finished_at).getTime() - new Date(phase.started_at).getTime()) / 1000 : null))}</dd><dt>입력 토큰</dt><dd>{text(phase.usage?.input_tokens)}</dd><dt>출력 토큰</dt><dd>{text(phase.usage?.output_tokens)}</dd></dl>
      <small className="muted">프로필 {phase.profile || '기본'} · 요청 모델 {phase.requested_model || '상속'} · 모델 출처 {phase.model_source || '미확인'} · 관측 모델 {phase.observed_model || '미확인'}</small><br />
      <small className="muted">관측 {date(phase.finished_at || phase.started_at)} · 출처 {phase.usage_source || (phase.usage ? 'CLI usage event' : '미제공')}</small>
    </div>)}</div> : <p className="form-note">아직 관측된 실행 단계가 없습니다.</p>}
    <p className="form-note">여러 AI 단계의 토큰을 각각 보존합니다. usage 이벤트가 없는 단계의 토큰·비용을 0으로 추정하지 않습니다.</p>
  </div>;
}

export function AgentRuns({ app, role, jobs, onChanged }: { app: Application; role: string; jobs: Job[]; onChanged: () => void }) {
  const [selected, setSelected] = useState<string | null>(null);
  const history = jobs.filter(job => job.agent === role || job.phases?.some((phase: Data) => phase.role === role || phase.agent === role));
  const job = history.find(item => item.id === selected) || history[0];
  return <div className="role-history">
    <div className="panel-heading"><h3>이 역할의 실제 실행 이력</h3><span>{history.length}개 기록</span></div>
    {history.length ? <>
      <div className="rows">{history.slice(0, 8).map(item => <button className="data-row clickable" key={item.id} onClick={() => setSelected(item.id)}>
        <span><strong>{item.prompt || item.kind}</strong><small>{date(item.created_at)}</small></span>
        <Badge value={item.status} /><span>{duration(item.duration_seconds)}</span>
      </button>)}</div>
      {job && <><Link className="button small" href={`/apps/${app.id}/develop?job=${encodeURIComponent(job.id)}`}>작업 응답 보기</Link>
        <JobPhases job={job} /><RetryJob key={job.id} app={app} job={job} onRetried={onChanged} /></>}
    </> : <p className="muted">이 역할로 실행한 실제 기록이 없습니다.</p>}
  </div>;
}
