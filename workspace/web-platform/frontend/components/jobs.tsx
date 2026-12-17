'use client';
import { useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { ArrowDownToLine, ArrowUpRight, Bot, Play, RefreshCw } from 'lucide-react';
import { active, Application, Data, date, duration, Job, post, text } from '@/lib/api';
import { Badge, Empty, ErrorBox, JsonView, Loading, Metric, SectionHead, Success, useMutation, useResource } from './common';
import { ProjectTests } from './test-profiles';
import { JobDetail } from './job-detail';
import { agentLabel, publicRequestError } from './job-response';
import { AgentRuns } from './job-extras';
import { AgentUsage, ProjectResources } from './resource-usage';
import { ExecutionGuard, HierarchyRoles, useStudioGuard } from './hierarchy';
import { HierarchyUsage } from './hierarchy-usage';
import { PromptComposer, promptKeysHelp, usePromptSubmission } from './ai-composer';
import { JobAttachmentPicker, useJobAttachments } from './job-attachments';
import { JobRecovery } from './job-recovery';

function useEvents(appId: string, onEvent: (value: Data) => void, view?: 'summary') {
  const [connected, setConnected] = useState(false);
  const callback = useRef(onEvent);
  callback.current = onEvent;
  useEffect(() => {
    const key = `studio-cursor-${view || 'raw'}-${appId}`;
    let after = '0';
    try { after = sessionStorage.getItem(key) || '0'; } catch { /* Reconnect from available server history. */ }
    const query = new URLSearchParams({ after });
    if (view) query.set('view', view);
    const source = new EventSource(`/api/apps/${appId}/events?${query}`, { withCredentials: true });
    source.onopen = () => setConnected(true);
    source.onerror = () => setConnected(false);
    const receive = (event: MessageEvent) => {
      try {
        const value = JSON.parse(event.data);
        if (!value || typeof value !== 'object') return;
        if (value.id) {
          try { sessionStorage.setItem(key, String(value.id)); } catch { /* Server maintains its live cursor. */ }
        }
        callback.current(value);
      } catch { /* Ignore invalid envelopes and heartbeats. */ }
    };
    source.onmessage = receive;
    ['event', 'log', 'job', 'output', 'status', 'job.updated', 'job.output', 'job.response']
      .forEach(type => source.addEventListener(type, receive as EventListener));
    return () => { source.close(); setConnected(false); };
  }, [appId, view]);
  return connected;
}

export function Develop({ app }: { app: Application }) {
  const jobsState = useResource<Job[]>(`/api/apps/${app.id}/jobs?view=history`, 2500);
  const agents = useResource<Data[]>(`/api/apps/${app.id}/agents`);
  const [prompt, setPrompt] = useState('');
  const [agent, setAgent] = useState('backend_developer');
  const [selectedKind, setKind] = useState<string | null>(null);
  const [session, setSession] = useState('');
  const [selected, setSelected] = useState<string | null>(null);
  const [visibleJobs, setVisibleJobs] = useState(50);
  const [eventVersion, setEventVersion] = useState(0);
  const guard = useStudioGuard(app.id, selectedKind !== 'orchestrate');
  const kind = selectedKind ?? (guard.data?.config.mode === 'MANUAL' ? 'ai' : 'orchestrate');
  const mutation = useMutation(jobsState.refresh);
  const submission = usePromptSubmission(prompt, setPrompt);
  const attachments = useJobAttachments(app.id);
  const jobs = jobsState.data || [];
  const currentJob = selected || jobs[0]?.id || null;
  const currentRecord = jobs.find(job => job.id === currentJob);
  const connected = useEvents(app.id, event => {
    if (event.type === 'job.queued' || event.type === 'job.finished' || event.type === 'job.running') jobsState.refresh();
    if (event.job_id === currentJob && (event.type === 'job.response' || event.type === 'job.finished'
        || event.type === 'phase.start' || event.type === 'phase.finish')) setEventVersion(previous => previous + 1);
  }, 'summary');

  useEffect(() => {
    const query = new URLSearchParams(window.location.search);
    const job = query.get('job');
    const file = query.get('file');
    if (job) setSelected(job);
    if (file) setPrompt(`프로젝트 파일 ${file}을 분석하고 다음 요청을 수행하세요:\n`);
  }, []);

  const reviewer = guard.data?.role_mapping?.Reviewer || 'qa_reviewer';
  const sessions = kind === 'ai' && agent !== reviewer ? [...new Map(jobs.filter(job => job.kind === 'ai' && job.agent === agent
    && job.session_id && !active(job)).reverse().map(job => [String(job.session_id), job])).values()].reverse() : [];
  const selectedSession = sessions.some(job => job.session_id === session) ? session : '';
  const automatic = kind === 'orchestrate';
  const selectedRole = kind === 'review' ? reviewer : agent;
  const validRole = automatic || Boolean(agents.data?.some(role => role.name === selectedRole));
  const testConfigured = Boolean(app.settings?.test_command?.length || app.settings?.required_test_profiles?.length);
  const needsTestSettings = automatic && (!app.settings?.permissions?.execute || !testConfigured);
  const canSubmit = !mutation.busy && !submission.submitting && !attachments.checking && !guard.reason && validRole
    && Boolean(app.settings?.permissions?.ai) && !needsTestSettings;
  function selectJob(jobId: string) {
    setSelected(jobId);
    const url = new URL(window.location.href);
    url.searchParams.set('job', jobId);
    window.history.replaceState(null, '', url);
  }
  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!canSubmit) return;
    await submission.submit(async draft => {
      const accepted = await mutation.run(async () => {
        const job = await post<Job>(`/api/apps/${app.id}/jobs`, {
          kind, prompt: draft, ...(!automatic ? { agent: selectedRole } : {}),
          ...(selectedSession ? { session_id: selectedSession } : {}),
          ...(await attachments.payload()),
        });
        selectJob(job.id);
      }, '개발 요청이 백엔드 작업 큐에 등록되었습니다.');
      if (accepted) attachments.clear();
      return accepted;
    });
  }
  const error = mutation.error || agents.error;
  return <>
    <SectionHead eyebrow="AI DEVELOPMENT" title="Develop" description="개발을 요청하고 에이전트 응답과 검증 결과를 확인하세요.">
      <Link className="button" href={`/apps/${app.id}/code`}>코드 편집기<ArrowUpRight size={15} /></Link>
      <Link className="button" href={`/apps/${app.id}/terminal`}>터미널<ArrowUpRight size={15} /></Link>
    </SectionHead>
    <ExecutionGuard reason={guard.reason} />
    <div className="develop-layout"><div>
      <section className="panel instruction-panel">
        <div className="panel-heading"><h3><Bot size={17} />개발 지시</h3>
          <span className={`stream-state ${connected ? 'connected' : ''}`}><i />
            {connected ? '이벤트 스트림 연결됨' : '스트림 재연결 중 · 상태 조회 유지'}
          </span>
        </div>
        <form onSubmit={submit}>
          <label className="sr-only" htmlFor="development-prompt">개발 요청</label>
          <PromptComposer id="development-prompt" name="prompt" className="prompt-input" value={prompt}
            onChange={setPrompt} required canSubmit={canSubmit} aria-describedby="development-keys"
            placeholder="새 기능을 구현하거나, 오류를 분석하거나, 이어서 할 작업을 설명하세요." />
          <p id="development-keys" className="composer-keys">{promptKeysHelp}</p>
          <JobAttachmentPicker draft={attachments} disabled={mutation.busy || submission.submitting} />
          <div className="instruction-controls">
            <label>작업 방식<select value={kind} onChange={e => { setKind(e.target.value); setSession(''); }}>
              <option value="orchestrate">자동 역할 배분</option><option value="ai">선택한 에이전트</option>
              <option value="review">독립 코드 검수</option>
            </select></label>
            {kind === 'ai' && <label>에이전트<select value={agent} onChange={e => { setAgent(e.target.value); setSession(''); }}>
              {agents.data?.map(a => <option key={a.name} value={a.name}>{agentLabel(a.name)}</option>)
                || <option value="">실제 역할 조회 중</option>}
            </select></label>}
            {kind === 'ai' && <label>대화 세션<select value={selectedSession} disabled={!sessions.length} onChange={e => setSession(e.target.value)}>
              <option value="">새 세션</option>{sessions.map(job => <option key={job.session_id} value={job.session_id}>
                {date(job.created_at)} · {agentLabel(job.agent, '에이전트')} 이어서
              </option>)}
            </select></label>}
            <button className="button primary" disabled={!canSubmit || !prompt.trim()}>
              <Play size={15} />{submission.submitting ? '요청 중…' : '작업 실행'}
            </button>
          </div>
        </form>
        {automatic && <p className="form-note">요청 한 건을 기획, 개발, 테스트, 독립 검수 순서로 진행합니다.</p>}
        <p className="form-note">모델·추론·라우팅은 기존 설정을 상속합니다. 브라우저를 닫아도 작업과 기록은 백엔드에 유지됩니다.</p>
        {error && <div className="notice danger" role="alert">{publicRequestError(error)}
          <details><summary>상세 오류 보기</summary><pre className="json-view">{error.message}</pre></details>
        </div>}
        <Success message={mutation.success} />
        {!app.settings?.permissions?.ai && <div className="notice">AI 실행 권한이 비활성 상태입니다. <Link href={`/apps/${app.id}/settings`}>Settings에서 권한을 확인하세요 →</Link></div>}
        {needsTestSettings && <div className="notice">자동 역할 배분에는 명령 실행 권한과 테스트 명령이 필요합니다. <Link href={`/apps/${app.id}/settings`}>설정 확인 →</Link></div>}
      </section>
      <JobDetail app={app} jobId={currentJob} onChanged={jobsState.refresh} eventVersion={eventVersion} />
      {currentRecord && <JobRecovery key={currentRecord.id} appId={app.id} job={currentRecord}
        history={jobs} readOnly={Boolean(app.archived) || !app.settings?.permissions?.ai}
        onChanged={jobsState.refresh} onSelect={selectJob} />}
    </div><aside className="panel job-queue">
      <div className="panel-heading"><h3>작업 큐 <span className="count">{jobs.length}</span></h3>
        <button className="icon-button" aria-label="작업 목록 새로고침" onClick={jobsState.refresh}><RefreshCw size={15} /></button>
      </div>
      {jobsState.error && <div className="notice danger" role="alert">{publicRequestError(jobsState.error, 'load')}</div>}
      {jobsState.loading && !jobsState.data ? <Loading label="작업 조회 중…" /> : !jobs.length
        ? <Empty title="아직 작업이 없습니다" description="개발 지시를 입력해 첫 작업을 시작하세요." />
        : <div className="job-list">{jobs.slice(0, visibleJobs).map(job => <button className={`job-item ${job.id === currentJob ? 'selected' : ''}`}
          key={job.id} aria-pressed={job.id === currentJob} onClick={() => selectJob(job.id)}>
          <div>{job.recovery ? <>
            <span className="badge good"><i />성공</span>
            <small title="후속 완료 기록과 연결된 작업">복구됨</small>
          </> : <Badge value={job.status} />}<time>{date(job.created_at)}</time></div>
          <strong>{job.prompt || '프로젝트 작업'}</strong><small>{agentLabel(job.agent, '설정된 작업')}</small>
        </button>)}{visibleJobs < jobs.length && <button className="button" type="button" onClick={() => setVisibleJobs(count => count + 50)}>이전 작업 더 보기</button>}</div>}
    </aside></div>
  </>;
}

export { JobDetail } from './job-detail';

export function Tests({ app }: { app: Application }) {
  return <ProjectTests app={app} />;
}

export function Agents({ app }: { app: Application }) {
  const guard = useStudioGuard(app.id, true);
  const agentsState = useResource<Data[]>(`/api/apps/${app.id}/agents`);
  const jobsState = useResource<Job[]>(`/api/apps/${app.id}/jobs?view=history`, 10000);
  const [selected, setSelected] = useState<Data | null>(null); const [prompt, setPrompt] = useState('');
  const mutation = useMutation(jobsState.refresh);
  const submission = usePromptSubmission(prompt, setPrompt);
  const attachments = useJobAttachments(app.id);
  const canSubmit = !!selected && !guard.reason && !mutation.busy && !submission.submitting && !attachments.checking;
  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!selected || !canSubmit) return;
    await submission.submit(async draft => {
      const accepted = await mutation.run(async () => post(`/api/apps/${app.id}/jobs`, {
        kind: selected.name === 'qa_reviewer' ? 'review' : 'ai', agent: selected.name, prompt: draft,
        ...(await attachments.payload()),
      }), '역할별 작업이 백엔드 큐에 등록되었습니다.');
      if (accepted) attachments.clear();
      return accepted;
    });
  }
  return <><SectionHead eyebrow="ORCHESTRATION" title="Agents" description="현재 저장소에 정의된 실제 에이전트 역할과 상속 설정입니다."><Link className="button primary" href={`/apps/${app.id}/develop`}>오케스트레이션 실행<ArrowUpRight size={15} /></Link></SectionHead><HierarchyRoles app={app} /><ExecutionGuard reason={guard.reason} /><div className="notice">역할 TOML과 기존 모델 라우팅을 그대로 읽습니다. 미지정 모델·추론·Fallback은 ‘상속’으로 표시하며, 전역 설정은 유지하며 프로젝트별 명시 override는 Settings에서 변경할 수 있습니다. Fallback은 자동으로 사용하지 않습니다.</div><ErrorBox error={agentsState.error} retry={agentsState.refresh} />{agentsState.loading ? <Loading /> : <div className="agent-grid">{agentsState.data?.map(agent => { const history = (jobsState.data || []).filter(j => j.agent === agent.name || j.phases?.some((phase: Data) => phase.role === agent.name || phase.agent === agent.name)); const current = history.find(j => active(j) && (j.kind === 'orchestrate' ? (j.phases?.at(-1)?.role || j.phases?.at(-1)?.agent) === agent.name && j.phases?.at(-1)?.exit_code == null : j.agent === agent.name)); return <button className={`agent-card ${selected?.name === agent.name ? 'selected' : ''}`} key={agent.name} onClick={() => setSelected(agent)}><div className="agent-heading"><span className="agent-icon"><Bot size={20} /></span>{current ? <Badge value="running" /> : <span className="muted">{history.length}회 실행</span>}</div><h3>{agent.name}</h3><p>{agent.description}</p><dl><dt>Model source</dt><dd>{agent.model_source || agent.source || 'inherited'}</dd><dt>Model</dt><dd>{agent.model || '기존 설정 상속'}</dd><dt>Reasoning</dt><dd>{agent.reasoning || '상속'}</dd><dt>Fallback</dt><dd>{agent.fallback || '미설정 · 자동 전환 없음'}</dd></dl><span className="agent-action">역할 상세 및 작업 요청<ArrowUpRight size={14} /></span></button>; })}</div>}{selected && <section className="panel"><SectionHead title={selected.name} description={selected.description}><Link className="button" href={`/apps/${app.id}/settings#agent-settings`}>프로젝트 모델 설정<ArrowUpRight size={14} /></Link></SectionHead><div className="notice">유효 모델 {selected.model || 'CLI 상속'} · 추론 {selected.reasoning || '상속'} · 설정 출처 {selected.model_source || selected.source || 'inherited'} · Fallback {selected.fallback || '미설정'} (명시 재시도 전용)</div><AgentRuns key={selected.name} app={app} role={selected.name} jobs={jobsState.data || []} onChanged={jobsState.refresh} /><details><summary>역할 지시 원문 · {text(selected.source)}</summary><JsonView value={selected.instructions} /></details><form onSubmit={submit} className="form-grid"><label>이 에이전트에 요청할 작업<PromptComposer value={prompt} onChange={setPrompt} required canSubmit={canSubmit}
  aria-describedby="agent-prompt-keys" placeholder="역할에 맞는 구체적인 작업을 입력하세요." /></label>
  <p id="agent-prompt-keys" className="composer-keys">{promptKeysHelp}</p>
  <JobAttachmentPicker draft={attachments} disabled={mutation.busy || submission.submitting} />
  {mutation.error && <div className="notice danger" role="alert">{publicRequestError(mutation.error)}
    <details><summary>상세 오류 보기</summary><pre className="json-view">{mutation.error.message}</pre></details>
  </div>}<Success message={mutation.success} /><div className="actions"><button className="button primary" disabled={!canSubmit || !prompt.trim()}><Play size={14} />{submission.submitting ? '요청 중…' : '작업 요청'}</button><Link href={`/apps/${app.id}/develop`}>실행 이력 보기 →</Link></div></form></section>}</>;
}

export function Logs({ app }: { app: Application }) {
  const [query, setQuery] = useState(''); const [kind, setKind] = useState('all'); const [follow, setFollow] = useState(true);
  const [jobId, setJobId] = useState('');
  useEffect(() => {
    const job = new URLSearchParams(window.location.search).get('job') || '';
    setJobId(job);
    setQuery(job);
  }, [app.id]);
  const jobFilter = jobId ? `&job_id=${encodeURIComponent(jobId)}` : '';
  const state = useResource<Data[]>(`/api/apps/${app.id}/logs?q=${encodeURIComponent(query)}${jobFilter}`, 4000);
  const connected = useEvents(app.id, event => { if (!jobId || event.job_id === jobId) state.refresh(); });
  const output = useRef<HTMLDivElement>(null);
  const entries = (state.data || []).filter(event => kind === 'all' || event.type === kind);
  useEffect(() => { if (follow && output.current) output.current.scrollTop = output.current.scrollHeight; }, [state.data, follow]);
  const types = [...new Set((state.data || []).map(e => e.type).filter(Boolean))];
  return <>
    <SectionHead eyebrow="OBSERVABILITY" title="Logs" description={jobId ? '선택한 작업의 원본 로그입니다.' : '프로젝트 실행 이벤트를 영속 기록과 실시간 스트림으로 확인하세요.'}>
      {jobId && <button className="button" type="button" onClick={() => {
        setJobId('');
        setQuery('');
        const url = new URL(window.location.href);
        url.searchParams.delete('job');
        window.history.replaceState(null, '', url);
      }}>프로젝트 전체 로그</button>}
      <a className="button" href={`/api/apps/${app.id}/logs/download${jobId ? `?job_id=${encodeURIComponent(jobId)}` : ''}`} download><ArrowDownToLine size={15} />로그 다운로드</a>
    </SectionHead>
    <section className="panel"><div className="log-controls"><label>로그 검색<input value={query} onChange={e => setQuery(e.target.value)} placeholder="메시지·작업 ID 검색" /></label><label>이벤트 유형<select value={kind} onChange={e => setKind(e.target.value)}><option value="all">전체</option>{types.map(t => <option key={t} value={t}>{t}</option>)}</select></label><label className="checkbox-label"><input type="checkbox" checked={follow} onChange={e => setFollow(e.target.checked)} />실시간 따라가기</label><span className={`stream-state ${connected ? 'connected' : ''}`}><i />{connected ? '연결됨' : '재연결 중'}</span></div><ErrorBox error={state.error} retry={state.refresh} /><div className="event-console" ref={output} tabIndex={0} onScroll={e => { const element = e.currentTarget; if (element.scrollHeight - element.scrollTop - element.clientHeight > 80) setFollow(false); }}>{!entries.length ? <p className="muted">{state.loading ? '로그 조회 중…' : '조건에 맞는 실제 로그가 없습니다.'}</p> : entries.map((event, index) => <div className="event-line" key={event.id || index}><time>{date(event.created_at)}</time><span className="event-type">{event.type}</span><code>{String(event.job_id || '').slice(0, 7)}</code><pre>{typeof event.data === 'string' ? event.data : text(event.data)}</pre></div>)}</div>
      {jobId && <p className="form-note">최근 로그 최대 500개가 표시됩니다. 이 작업의 전체 원본은 다운로드에서 확인할 수 있습니다.</p>}
      <p className="form-note">시크릿은 백엔드에서 마스킹됩니다. 연결이 끊겨도 백엔드 작업은 유지되며, 스트림은 마지막 이벤트 이후부터 재연결합니다.</p>
    </section>
  </>;
}

export function Usage({ app }: { app: Application }) {
  const state = useResource<Data>(`/api/apps/${app.id}/usage`, 10000);
  const system = useResource<Data>('/api/system', 10000);
  const jobsState = useResource<Job[]>(`/api/apps/${app.id}/jobs?view=history`, 10000);
  const jobs = jobsState.data || []; const completed = jobs.filter(j => !active(j));
  const runtime = jobs.reduce((sum, job) => { const start = job.started_at ? new Date(job.started_at).getTime() : 0; const end = job.finished_at ? new Date(job.finished_at).getTime() : 0; return sum + (start && end ? Math.max(0, (end - start) / 1000) : 0); }, 0);
  return <><SectionHead eyebrow="MEASURED USAGE" title="Usage" description="관측 가능한 실행량과 리소스만 표시합니다. 비용과 구독 한도를 추정하지 않습니다." /><HierarchyUsage app={app} /><ErrorBox error={state.error || system.error} retry={() => { state.refresh(); system.refresh(); }} /><section className="panel"><div className="panel-heading"><h3>작업 실행 기록</h3><span className="muted">프로젝트별 실제 저장 기록</span></div><div className="metrics-row"><Metric label="실행 횟수" value={jobsState.data ? `${jobs.length}회` : null} /><Metric label="동시 실행" value={jobsState.data ? `${jobs.filter(active).length}개` : null} /><Metric label="완료 작업 누적 시간" value={jobsState.data ? duration(runtime) : null} /><Metric label="실패 / 종료 작업" value={jobsState.data ? `${jobs.filter(j => ['failed', 'blocked'].includes(j.status)).length} / ${completed.length}` : null} /></div></section><div className="overview-grid"><section className="panel"><div className="panel-heading"><h3>토큰 및 에이전트 사용량</h3></div>{state.loading && !state.data ? <Loading /> : <TokenLedger usage={state.data} />}<div className="notice">토큰 수는 CLI가 제공한 실제 이벤트에 한해 집계됩니다. Codex 구독 사용량과 별도 API 과금은 서로 다른 항목입니다. API 비용 출처가 없으면 미확인입니다.</div></section><section className="panel"><div className="panel-heading"><h3>시스템 리소스</h3></div><SystemResources system={system.data} /><p className="form-note">CPU·RAM은 호스트 관측값입니다. 프로젝트별 관측은 아래 관리 프로세스 표와 구분합니다.</p></section></div><AgentUsage usage={state.data} /><ProjectResources usage={state.data} /></>;
}

function TokenLedger({ usage }: { usage: Data | null }) {
  if (!usage) return <p className="muted">사용량 관측값이 없습니다.</p>;
  const rows = [
    ['입력 토큰', usage.input_tokens], ['출력 토큰', usage.output_tokens],
    ['캐시 입력 토큰', usage.cached_input_tokens], ['API 사용 비용', usage.cost],
    ['오류 비율', typeof usage.failure_rate === 'number' ? `${(usage.failure_rate * 100).toFixed(1)}%` : null],
    ['재시도 비율', typeof usage.retry_rate === 'number' ? `${(usage.retry_rate * 100).toFixed(1)}%` : null]
  ];
  return <><dl className="usage-ledger">{rows.map(([label, value]) => <div key={String(label)}><dt>{label}</dt><dd>{typeof value === 'number' ? value.toLocaleString('ko-KR') : text(value)}</dd></div>)}</dl><p className="form-note">관측 {date(usage.timestamp)} · 비용 출처: {usage.cost_source || '미확인'}</p>{usage.jobs?.length > 0 && <details><summary>에이전트·작업별 실제 사용 기록</summary><div className="usage-jobs">{usage.jobs.map((job: Data) => <div key={job.id}><div><code>{String(job.id).slice(0, 8)}</code><strong>{job.agent || 'configured command'}</strong><Badge value={job.status} /></div><span>입력 {text(job.usage?.input_tokens)} · 출력 {text(job.usage?.output_tokens)} · {duration(job.duration_seconds)}</span></div>)}</div></details>}</>;
}

function SystemResources({ system }: { system: Data | null }) {
  if (!system) return <p className="muted">시스템 관측값이 없습니다.</p>;
  return <><dl className="usage-ledger"><div><dt>호스트 CPU</dt><dd>{typeof system.cpu_percent === 'number' ? `${system.cpu_percent.toFixed(1)}%` : '미확인'}</dd></div><div><dt>호스트 RAM</dt><dd>{typeof system.memory_percent === 'number' ? `${system.memory_percent.toFixed(1)}%` : '미확인'}</dd></div><div><dt>동시 실행 작업</dt><dd>{text(system.active_jobs)}</dd></div><div><dt>GPU / VRAM</dt><dd>{Array.isArray(system.gpus) ? `${system.gpus.length}개 실제 GPU 장치 · 아래 관측표 참조` : '미확인'}</dd></div></dl><p className="form-note">관측 {date(system.timestamp)}</p></>;
}
