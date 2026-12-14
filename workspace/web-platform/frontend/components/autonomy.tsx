'use client';

import { ExecutionGuard, useStudioGuard } from './hierarchy';
import Link from 'next/link';
import { useState } from 'react';
import { Application, api, ApiError, Data, date, Job, patch, post, text } from '@/lib/api';
import { Badge, Empty, ErrorBox, JsonView, Loading, Success, useMutation, useResource } from './common';
import { JobDetail } from './job-detail';

type Task = Data & { id: string; goal: string; agent: string; dependencies: string[]; expected_paths: string[]; acceptance: string[]; status: string; evidence: unknown[]; human_gate_required: boolean };
type Plan = Data & { version: number; tasks: Task[] };
type Artifact = Data & { key: string; version: number; content: string; analysis_id: string };
type AutonomyState = { settings: Data; run: Data | null; roadmap: Plan; analysis: Data; capabilities: Data };
const documentNames: Record<string, string> = { PROJECT_CONTEXT: '프로젝트 맥락', ARCHITECTURE: '구조', CURRENT_STATE: '현재 상태', ROADMAP: '로드맵', DEVELOPMENT_HISTORY: '개발 이력', VERIFICATION: '검증', TECHNICAL_DEBT: '기술 부채', NEXT_ACTION: '다음 작업' };
const statusNames: Record<string, string> = { idle: '아직 인수하지 않음', debouncing: '변경 모으는 중', queued: '대기', running: '실행 중', current: '현재 기준 반영', stale: '최신 변경 미반영', awaiting_permission: '모델 분석 권한 필요', blocked: '차단', failed: '실패', interrupted: '중단', proposed: '제안', pending: '대기', paused: '일시정지', pausing: '일시정지 요청됨', stopped: '중지', succeeded: '종료 성공', completed: '실행 종료', checks_passed: '자동 검사 통과', verified: '인간 확인 완료', done: '완료', awaiting_approval: '승인 대기', testing: '테스트 중', reviewing: '검수 중', rework: '재작업', cancelled: '취소' };
const list = (value: unknown): any[] => Array.isArray(value) ? value : [];
const lines = (value: string) => value.split('\n').map(v => v.trim()).filter(Boolean);
const runActive = (run: Data | null | undefined) => ['running', 'queued', 'pausing'].includes(run?.status);

function Status({ value }: { value: unknown }) {
  const code = typeof value === 'string' ? value : 'unknown';
  return <span className="autonomy-status"><Badge value={statusNames[code.toLowerCase()] || code} /><code>{code}</code></span>;
}

function Baseline({ value }: { value: Data | null | undefined }) {
  if (!value) return <p className="muted">분석 기준 미확인</p>;
  return <div className="autonomy-baseline"><dl className="metadata"><dt>소스 기준</dt><dd className="mono">{value.source_fingerprint ? String(value.source_fingerprint).slice(0, 12) : '미확인'}</dd><dt>Git 기준</dt><dd>{value.git_sha ? <code>{String(value.git_sha).slice(0, 8)}</code> : `미확인 · ${text(value.git_reason)}`}</dd><dt>브랜치</dt><dd>{text(value.branch)}</dd></dl><details><summary>전체 기준과 문서·실행 지문</summary><JsonView value={value} /></details></div>;
}

function Evidence({ items, appId, onJob }: { items: unknown; appId: string; onJob: (id: string) => void }) {
  const entries = list(items);
  const [expanded, setExpanded] = useState(false);
  if (!entries.length) return <p className="muted">실행 근거 미확인 · NOT TESTED</p>;
  return <><ul className="autonomy-evidence">{(expanded ? entries : entries.slice(0, 12)).map((item, index) => {
    const entry = item && typeof item === 'object' ? item as Data : { detail: item };
    const path = entry.path || entry.source_path;
    const safePath = typeof path === 'string' && !path.startsWith('/') && !path.split('/').some(p => !p || p === '..' || p.startsWith('.')) && !path.includes('\\') && !path.includes(':');
    const job = entry.job_id;
    return <li key={index}>{job && <button type="button" className="ghost" onClick={() => onJob(String(job))}>작업 {String(job).slice(0, 12)} 보기</button>}{safePath && <Link href={`/apps/${appId}/code?file=${encodeURIComponent(path)}`}>{path}{entry.line ? `:${entry.line}` : ''}</Link>}<span>{text(entry.result || entry.status || entry.type || entry.detail)}</span>{entry.command && <code>{text(entry.command)}</code>}{entry.exit_code != null && <span>exit {text(entry.exit_code)}</span>}{entry.observed_at && <time>{date(entry.observed_at)}</time>}<details><summary>근거 원문</summary><JsonView value={item} /></details></li>;
  })}</ul>{entries.length > 12 && <button type="button" className="button" onClick={() => setExpanded(value => !value)}>{expanded ? '근거 접기' : `전체 근거 ${entries.length}개 보기`}</button>}</>;
}

export function Autonomy({ app }: { app: Application }) {
  const guard = useStudioGuard(app.id);
  const root = `/api/apps/${app.id}/autonomy`;
  const state = useResource<AutonomyState>(root, 4000);
  const jobs = useResource<Job[]>(`/api/apps/${app.id}/jobs?view=history`, 4000);
  const [documentVersion, setDocumentVersion] = useState('');
  const versionKey = documentVersion || state.data?.analysis?.current?.published_version || state.data?.roadmap?.version || '';
  const documents = useResource<Artifact[]>(`${root}/documents${versionKey ? `?version=${encodeURIComponent(versionKey)}` : ''}`, 8000);
  const [mode, setMode] = useState('incremental');
  const [modelConfirmed, setModelConfirmed] = useState(false);
  const [selectedJob, setSelectedJob] = useState<string | null>(null);
  const [outcome, setOutcome] = useState('');
  const [uncertain, setUncertain] = useState(false);
  const mutation = useMutation(() => { state.refresh(); jobs.refresh(); documents.refresh(); });
  const data = state.data;
  const analysis = data?.analysis;
  const current = analysis?.current;
  const plan = data?.roadmap;
  const run = data?.run;
  const unavailable = Boolean(state.error || uncertain || !data);
  const analysisBusy = ['queued', 'running', 'debouncing'].includes(analysis?.status);
  async function act(action: () => Promise<unknown>, message: string) {
    return mutation.run(async () => {
      try { return await action(); }
      catch (error) { if (error instanceof TypeError || error instanceof ApiError && error.status >= 500) setUncertain(true); throw error; }
    }, message);
  }
  async function refresh() {
    await mutation.run(async () => { await api(root); setUncertain(false); state.refresh(); jobs.refresh(); documents.refresh(); }, '저장된 현재 상태를 다시 조회했습니다.');
  }
  async function analyze(useModels: boolean) {
    if (useModels && guard.reason) return;
    setOutcome('');
    await act(async () => {
      const value = await post<Data>(`${root}/analysis`, { mode, use_models: useModels });
      setOutcome(value.unchanged === true ? '변경 없음 · 모델 호출 0회' : '분석 요청을 저장했습니다. 아래 실제 상태와 작업 기록을 확인하세요.');
    }, useModels ? '읽기 전용 분석 요청이 반영되었습니다. 자동개발 승인은 부여하지 않습니다.' : '정적 정보 갱신 요청이 반영되었습니다.');
  }
  const unknowns = [...list(analysis?.unknowns), ...list(current?.unknowns)].map(text).filter((v, i, a) => a.indexOf(v) === i);
  const reasons = [...list(analysis?.pending_reasons), ...(analysis?.error ? [analysis.error] : [])];
  const modelIds = list(analysis?.model_jobs).map(j => typeof j === 'string' ? j : j.id).filter(Boolean);
  const modelJobs = list(jobs.data).filter(j => modelIds.includes(j.id));
  const phases = [{ name: 'Inspector', role: 'qa_reviewer' }, { name: 'Architect', role: 'product_planner' }, { name: 'Reviewer', role: 'qa_reviewer' }];
  const versions = [...new Set<number>([...list(analysis?.history), current].filter(Boolean).map(item => item.published_version).filter((v): v is number => typeof v === 'number'))].sort((a, b) => b - a);
  const artifacts = list(documents.data) as Artifact[];
  const completeDocuments = artifacts.length === 8 && Object.keys(documentNames).every(key => artifacts.some(doc => doc.key === key)) && new Set(artifacts.map(doc => `${doc.version}:${doc.analysis_id}`)).size === 1;
  const historical = Boolean(documentVersion && Number(documentVersion) !== current?.published_version);
  return <div className="autonomy-workspace"><ExecutionGuard reason={guard.reason} />
    <section className="panel" id="project-intake" aria-labelledby="intake-title">
      <div className="panel-heading"><h3 id="intake-title">프로젝트 인수</h3><button className="button" disabled={mutation.busy} onClick={refresh}>다시 조회</button></div>
      <ErrorBox error={state.error || mutation.error} retry={refresh} />
      {state.loading && !data ? <Loading label="인수 정보를 불러오는 중…" /> : data && <>
        <div className="autonomy-summary" aria-live="polite"><Status value={analysis?.status} /><span>마지막 관측 {date(analysis?.updated_at)}</span><span>현재 단계 {text(current?.phase)}</span><span>분석 계기 {list(current?.triggers).join(', ') || '미확인'}</span></div>
        <p>{current?.review_verdict === 'PASS' && plan?.status === 'reviewed' ? '모델 교차 검토 완료' : '정적 수집 · 모델 미검토'}</p>
        <p className="muted">등록된 프로젝트 ID를 그대로 분석합니다. 원본 파일과 별도로 내부 문서를 보관합니다.</p>
        <Baseline value={analysis?.baseline || current?.baseline} />
        {reasons.length > 0 && <div className="notice" role="status"><div><strong>갱신·차단 사유</strong><ul>{reasons.map((reason, i) => <li key={i}>{text(reason)}</li>)}</ul></div></div>}
        {unknowns.length > 0 && <details open><summary>미확인 항목 {unknowns.length}개</summary><ul>{unknowns.slice(0, 3).map((value, i) => <li key={i}>{value}</li>)}</ul>{unknowns.length > 3 && <details><summary>나머지 {unknowns.length - 3}개 보기</summary><ul>{unknowns.slice(3).map((value, i) => <li key={i}>{value}</li>)}</ul></details>}</details>}
        <div className="actions autonomy-actions"><label>분석 범위<select value={mode} onChange={e => setMode(e.target.value)} disabled={mutation.busy || analysisBusy}><option value="incremental">증분 갱신</option><option value="full">전체 근거 재확인</option></select></label><button className="button" disabled={unavailable || mutation.busy || analysisBusy || runActive(run)} onClick={() => analyze(false)}>정적 정보 갱신</button><button className="button" disabled={Boolean(guard.reason) || unavailable || mutation.busy || analysisBusy || runActive(run) || !app.settings?.permissions?.ai || !data.settings.use_models && !modelConfirmed} onClick={() => analyze(true)}>{data.settings.use_models ? '읽기 전용 모델 분석' : '모델 분석 활성화 및 실행'}</button></div>
        {!data.settings.use_models && <label className="checkbox-label"><input type="checkbox" checked={modelConfirmed} onChange={e => setModelConfirmed(e.target.checked)} disabled={!app.settings?.permissions?.ai} />읽기 전용 모델 분석을 활성화합니다. 이후 변경 시에도 분석하며, Settings에서 중지할 수 있습니다.</label>}<p className="form-note">전체 분석도 입력이 같으면 모델을 다시 호출하지 않습니다. 읽기 전용 분석 동의와 자동개발 시작 승인은 별개입니다.</p>
        {!app.settings?.permissions?.ai && <p className="form-note">모델 분석에는 AI 실행 권한이 필요합니다. <Link href={`/apps/${app.id}/settings`}>Settings에서 별도로 확인 →</Link></p>}
        <ErrorBox error={jobs.error} retry={jobs.refresh} /><div className="autonomy-phases">{phases.map(phase => {
          const job = modelJobs.find(j => (j.workflow_phase === phase.name || phase.name === 'Reviewer' && j.workflow_phase === 'Evidence Reviewer'));
          const jobPhase = list(job?.phases).at(-1);
          return <div className="autonomy-phase" key={phase.name}><strong>{phase.name}</strong><span>{phase.role}</span>{job ? <><Status value={job.status} /><button className="ghost" onClick={() => setSelectedJob(job.id)}>작업 {job.id.slice(0, 12)} 보기</button><small>요청 모델 {text(job.requested_model || jobPhase?.requested_model || '기존 CLI 설정 상속')} · 관측 모델 {text(job.observed_model || jobPhase?.observed_model)} · 설정 출처 {text(jobPhase?.model_source)} · 세션 {text(job.session_id)}</small></> : <span className="muted">{jobs.error || jobs.loading && modelIds.length ? '모델 작업 조회 중·실패 · 상태 미확인' : '미실행 · 이 단계의 실제 작업 기록 없음'}</span>}</div>;
        })}</div>
      </>}
      {uncertain && <div className="notice danger" role="alert">요청 결과를 확인하지 못했습니다. 중복 실행을 피하려면 ‘다시 조회’로 저장 상태를 확인하세요.</div>}
      {outcome && <p role="status">{outcome}</p>}<Success message={mutation.success} />
    </section>
    {data && <>
      <section className="panel" aria-labelledby="next-action-title"><div className="panel-heading"><h3 id="next-action-title">다음 작업</h3><Status value={plan?.status} /></div><p>{text(plan?.next_action)}</p>{run?.stop_reason && <div className="notice"><div><strong>정지 사유</strong><p>{text(run.stop_reason)}</p></div></div>}<div className="actions"><Link href={`/apps/${app.id}/tests`}>테스트·독립 검수 →</Link><Link href={`/apps/${app.id}/settings`}>권한·실행 설정 →</Link></div></section>
      <AutonomyControl app={app} data={data} disabled={unavailable || mutation.busy} runBlocked={Boolean(guard.reason)} act={act} />
      <StructuredRoadmap app={app} plan={data.roadmap} active={runActive(run)} disabled={unavailable || mutation.busy || analysisBusy} act={act} onJob={setSelectedJob} />
    </>}
    <section className="panel" id="internal-documents" aria-labelledby="internal-documents-title"><div className="panel-heading"><h3 id="internal-documents-title">내부 인수 문서</h3><label>문서 버전<select value={documentVersion} onChange={e => setDocumentVersion(e.target.value)}><option value="">최신 게시본</option>{versions.map(version => <option value={version} key={version}>v{version}</option>)}</select></label></div><p className="form-note">App Studio 내부 문서 · 원본 파일과 별도 보관</p><ErrorBox error={documents.error} retry={documents.refresh} />{documents.loading && !documents.data ? <Loading label="내부 문서 조회 중…" /> : !artifacts.length ? <Empty title="게시된 내부 문서가 없습니다" description="정적 정보를 갱신하면 확인된 사실과 미확인 항목을 정리합니다." /> : !completeDocuments ? <div className="notice danger" role="alert">동일 분석의 8개 문서를 확인하지 못했습니다. 부분 결과는 최신 게시본으로 표시하지 않습니다.</div> : <>
      <div className="autonomy-summary"><Badge value={`v${artifacts[0].version}`} /><span>{historical ? '과거 버전' : '최신 게시본'}</span><span>분석 {artifacts[0].analysis_id}</span><time>{date(artifacts[0].created_at)}</time></div>
      {(historical || artifacts.some(doc => doc.stale)) && <div className="notice">이 문서는 과거 기준입니다. 현재 소스와 검증이 일치하는지 확인하세요.</div>}
      <p>{artifacts.every(doc => doc.review_status === 'reviewed') ? '모델 교차 검토 완료' : '정적 수집 · 모델 미검토'}</p><Baseline value={artifacts[0].baseline} />
      {Object.entries(documentNames).map(([key, name]) => { const doc = artifacts.find(value => value.key === key)!; return <details className="autonomy-document" key={key}><summary>{name} <small>{key}</small></summary><pre className="document-content">{doc.content}</pre><Evidence items={doc.evidence} appId={app.id} onJob={setSelectedJob} /></details>; })}
    </>}</section>
    {selectedJob && <div id="autonomy-job"><button className="button" onClick={() => setSelectedJob(null)}>작업 상세 닫기</button><JobDetail app={app} jobId={selectedJob} /></div>}
  </div>;
}

type Act = (action: () => Promise<unknown>, message: string) => Promise<boolean>;
function StructuredRoadmap({ app, plan, active, disabled, act, onJob }: { app: Application; plan: Plan; active: boolean; disabled: boolean; act: Act; onJob: (id: string) => void }) {
  const roles = useResource<Data[]>(`/api/apps/${app.id}/agents`);
  const [draft, setDraft] = useState<Plan | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const conflict = Boolean(draft && draft.version !== plan.version);
  function update(index: number, key: string, value: unknown) { setDraft(current => current ? { ...current, tasks: current.tasks.map((task, i) => i === index ? { ...task, [key]: value } : task) } : null); setConfirmed(false); }
  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (!draft || !confirmed || conflict) return;
    if (await act(() => api(`/api/apps/${app.id}/autonomy/roadmap`, { method: 'PUT', body: JSON.stringify({ version: draft.version, tasks: draft.tasks.map(task => ({ ...task, dependencies: lines(task.dependencies.join('\n')), expected_paths: lines(task.expected_paths.join('\n')), acceptance: lines(task.acceptance.join('\n')) })), confirmed: true }) }), '새 로드맵 버전을 저장했습니다. 개발 시작 승인은 별도로 필요합니다.')) { setDraft(null); setConfirmed(false); }
  }
  return <section className="panel" id="autonomy-roadmap"><div className="panel-heading"><h3>개발 로드맵 · v{plan.version}</h3><button className="button" disabled={disabled || active || Boolean(draft)} onClick={() => { setDraft(structuredClone(plan)); setConfirmed(false); }}>작업 편집</button></div><p className="form-note">의존 작업 → 목표 작업 순서로 진행합니다. 자동 검사 통과와 인간 확인 완료는 별개입니다.</p>
    {!list(plan.tasks).length && !draft && <Empty title="현재 제안된 작업이 없습니다" description={text(plan.next_action)} />}
    {!draft ? list(plan.tasks).map((task: Task) => <details className="autonomy-task" key={task.id}><summary><span><code>{task.id}</code> {task.goal}</span><Status value={task.status} /></summary><dl className="metadata"><dt>역할</dt><dd>{task.agent}</dd><dt>선행 작업</dt><dd>{task.dependencies.length ? task.dependencies.join(' → ') : '선행 작업 없음'}</dd><dt>허용 경로</dt><dd>{task.expected_paths.map(path => <code className="autonomy-path" key={path}>{path}</code>)}</dd><dt>인간 승인</dt><dd>{task.human_gate_required ? '필수 · 기존 정책 게이트에서 정지' : '이 작업에 별도 인간 게이트 없음'}</dd></dl><strong>수용 기준</strong><ul>{task.acceptance.map(item => <li key={item}>{item}</li>)}</ul><strong>실제 근거</strong><Evidence items={task.evidence} appId={app.id} onJob={onJob} /></details>) : <form onSubmit={save} className="form-grid">
      <p>편집 기준 v{draft.version}. 저장하면 서버가 의존성·경로·역할을 검사하고 새 버전을 만듭니다. 완료 상태와 실행 근거는 편집으로 생성할 수 없습니다.</p>
      {conflict && <div className="notice danger" role="alert">계획 버전이 변경되었습니다. 현재 편집은 보존됩니다. 취소 후 최신 계획을 다시 여세요.</div>}
      <ErrorBox error={roles.error} retry={roles.refresh} />
      {draft.tasks.map((task, index) => <fieldset className="autonomy-task-editor" key={index}><legend>작업 {index + 1}</legend><div className="form-columns"><label>작업 ID<input required maxLength={80} pattern="[A-Za-z0-9_-]+" value={task.id} onChange={e => update(index, 'id', e.target.value)} /></label><label>실제 역할<select required value={task.agent} onChange={e => update(index, 'agent', e.target.value)}><option value="">역할 선택</option>{list(roles.data).map(role => <option key={role.name} value={role.name}>{role.name}</option>)}</select></label></div><label>목표<textarea required maxLength={4000} rows={2} value={task.goal} onChange={e => update(index, 'goal', e.target.value)} /></label><label>선행 작업 ID (한 줄에 하나)<textarea rows={2} value={task.dependencies.join('\n')} onChange={e => update(index, 'dependencies', e.target.value.split('\n'))} /></label><label>허용 상대 경로 (한 줄에 하나)<textarea required rows={3} value={task.expected_paths.join('\n')} onChange={e => update(index, 'expected_paths', e.target.value.split('\n'))} /></label><label>수용 기준 (한 줄에 하나)<textarea required rows={3} value={task.acceptance.join('\n')} onChange={e => update(index, 'acceptance', e.target.value.split('\n'))} /></label><label className="checkbox-label"><input type="checkbox" checked={task.human_gate_required} onChange={e => update(index, 'human_gate_required', e.target.checked)} />인간 승인 게이트 필수</label><button className="button" type="button" onClick={() => { setDraft(current => current ? { ...current, tasks: current.tasks.filter((_, i) => i !== index) } : null); setConfirmed(false); }}>이 작업 제거</button></fieldset>)}
      <button className="button" type="button" disabled={draft.tasks.length >= 100} onClick={() => { setDraft(current => current ? { ...current, tasks: [...current.tasks, { id: `task-${Date.now()}`, goal: '', agent: '', dependencies: [], expected_paths: [], acceptance: [], status: 'proposed', evidence: [], human_gate_required: true }] } : null); setConfirmed(false); }}>작업 추가</button>
      <label className="checkbox-label"><input type="checkbox" checked={confirmed} onChange={e => setConfirmed(e.target.checked)} />변경할 계획·의존성·경로·수용 기준을 확인했습니다.</label><div className="actions"><button className="button primary" disabled={!confirmed || disabled || conflict || active || Boolean(roles.error)}>새 계획 버전 저장</button><button className="button" type="button" onClick={() => { setDraft(null); setConfirmed(false); }}>편집 취소</button></div>
    </form>}
    {active && <p className="form-note">실행 중인 자동 진행을 일시정지하거나 중지한 뒤 계획을 편집할 수 있습니다.</p>}
  </section>;
}

function AutonomyControl({ app, data, disabled, runBlocked, act }: { app: Application; data: AutonomyState; disabled: boolean; runBlocked: boolean; act: Act }) {
  const { run, roadmap: plan, analysis, capabilities } = data;
  const [scope, setScope] = useState<Plan | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [confirmed, setConfirmed] = useState(false);
  const [resumeConfirmed, setResumeConfirmed] = useState(false);
  const [limits, setLimits] = useState({ max_jobs: '12', max_runtime_seconds: '3600', max_reworks: '2', max_tokens: '', max_cost: '' });
  const active = runActive(run);
  const resumable = ['paused', 'interrupted'].includes(run?.status);
  const stale = ['stale', 'debouncing', 'queued', 'running', 'failed', 'blocked', 'interrupted', 'idle'].includes(analysis.status);
  const permissions = Boolean(app.settings?.permissions?.ai && app.settings?.permissions?.execute);
  const conflict = Boolean(scope && scope.version !== plan.version);
  const selectedTasks = list(scope?.tasks).filter(task => selected.includes(task.id));
  const costBlocked = Boolean(limits.max_cost && !capabilities.monetary_accounting);
  const tokenBlocked = Boolean(limits.max_tokens && !capabilities.token_hard_limit);
  const startBlocked = disabled || runBlocked || active || resumable || !permissions || stale || conflict || costBlocked || tokenBlocked || !selected.length || !confirmed;
  function limit(key: keyof typeof limits, value: string) { setLimits(current => ({ ...current, [key]: value })); setConfirmed(false); }
  async function start(event: React.FormEvent) {
    event.preventDefault(); if (!scope || startBlocked) return;
    const bounds = Object.fromEntries(Object.entries(limits).map(([key, value]) => [key, value === '' ? null : Number(value)]));
    if (await act(() => post(`/api/apps/${app.id}/autonomy/start`, { confirmed: true, plan_version: scope.version, task_ids: selected, limits: bounds }), '승인한 범위의 자동 진행 요청을 저장했습니다. 실제 실행 상태를 확인하세요.')) { setScope(null); setConfirmed(false); }
  }
  return <section className="panel" id="autonomy-control"><div className="panel-heading"><h3>자동 진행</h3><Status value={run?.status || 'idle'} /></div>
    <p>백엔드에서 계속 실행됩니다. 중지는 이 화면에서 요청하세요.</p>
    {run ? <><dl className="metadata"><dt>승인 계획</dt><dd>v{run.approved_plan_version} · {list(run.task_ids).join(', ')}</dd><dt>현재 작업</dt><dd>{text(run.active_task_id)} · {text(run.phase)}</dd><dt>제출 작업</dt><dd>{text(run.jobs_submitted)} / {text(run.limits?.max_jobs)}</dd><dt>재작업</dt><dd>{text(run.reworks)} / {text(run.limits?.max_reworks)}</dd><dt>시간 상한</dt><dd>{text(run.limits?.max_runtime_seconds)}초 · 시작 {date(run.started_at)}</dd><dt>토큰 / 비용</dt><dd>{text(run.tokens)} / {run.cost == null ? '미확인 · 금액 계측 없음' : text(run.cost)}</dd><dt>관측 시각</dt><dd>{date(run.updated_at)}</dd></dl>{run.active_job_id && <p><Link href={`/apps/${app.id}/develop?job=${encodeURIComponent(run.active_job_id)}`}>현재 실제 작업 {run.active_job_id} 보기 →</Link></p>}{run.stop_reason && <div className="notice"><div><strong>정지 사유</strong><p>{text(run.stop_reason)}</p></div></div>}<details><summary>저장된 승인 범위·한도·재개 기준</summary><JsonView value={{ tasks: run.approved_tasks, task_ids: run.task_ids, limits: run.limits, checkpoint: run.checkpoint }} /></details></> : <p className="muted">자동 진행을 시작한 기록이 없습니다.</p>}
    <div className="actions autonomy-actions">{active && <><button className="button" disabled={disabled || run?.status === 'pausing'} onClick={() => act(() => post(`/api/apps/${app.id}/autonomy/pause`), '현재 작업 후 일시정지를 요청했습니다.')}>현재 작업 후 일시정지</button><button className="button danger-button" disabled={disabled} onClick={() => act(() => post(`/api/apps/${app.id}/autonomy/stop`), '관리 중인 작업의 중지를 요청했습니다. 실제 상태를 확인하세요.')}>지금 중지</button></>}{!active && !resumable && !scope && <button className="button" disabled={disabled || runBlocked || stale || !permissions || !plan.tasks.length} onClick={() => { setScope(structuredClone(plan)); setSelected([]); setConfirmed(false); }}>승인 범위 준비</button>}</div>
    {resumable && <div className="form-grid autonomy-resume"><button className="button danger-button" disabled={disabled} onClick={() => act(() => post(`/api/apps/${app.id}/autonomy/stop`), '저장된 자동 진행의 중지를 요청했습니다.')}>지금 중지</button><label className="checkbox-label"><input type="checkbox" checked={resumeConfirmed} onChange={e => setResumeConfirmed(e.target.checked)} />저장된 작업 범위·계획·재개 기준을 확인했습니다.</label><button className="button" disabled={disabled || runBlocked || !resumeConfirmed || !permissions} onClick={async () => { if (await act(() => post(`/api/apps/${app.id}/autonomy/resume`, { confirmed: true }), '최신 기준을 재확인하는 재개 요청을 저장했습니다.')) setResumeConfirmed(false); }}>기준 확인 후 재개</button></div>}
    {(!permissions || stale) && <p className="form-note">{!permissions ? 'AI·명령 실행 권한을 Settings에서 별도로 허용해야 합니다.' : '최신 분석 기준을 확인한 후 시작할 수 있습니다.'}</p>}
    {scope && <form className="form-grid autonomy-approval" onSubmit={start}><h4>실행 범위 확인 · 계획 v{scope.version}</h4><p>선택한 작업·허용 경로·수용 기준과 아래 한도에만 적용됩니다. Git 커밋·push·병합·배포는 포함하지 않습니다.</p>{conflict && <div className="notice danger" role="alert">계획 버전이 변경되었습니다. 선택은 보존됩니다. 닫은 후 최신 계획으로 범위를 다시 준비하세요.</div>}<fieldset><legend>진행할 작업 선택</legend>{scope.tasks.map(task => <label className="checkbox-label autonomy-select-task" key={task.id}><input type="checkbox" checked={selected.includes(task.id)} onChange={e => { setSelected(current => e.target.checked ? [...current, task.id] : current.filter(id => id !== task.id)); setConfirmed(false); }} /><span>{task.id} · {task.goal}<small>{task.agent} · 선행 {task.dependencies.join(', ') || '없음'} · {task.human_gate_required ? '인간 게이트 필수' : '개별 인간 게이트 없음'}</small></span></label>)}</fieldset>{selectedTasks.map(task => <div className="autonomy-scope" key={task.id}><strong>{task.id} · {task.goal}</strong><p>허용 경로: {task.expected_paths.join(', ')}</p><ul>{task.acceptance.map((check: string) => <li key={check}>{check}</li>)}</ul></div>)}
      <fieldset className="autonomy-limits"><legend>실행 한도</legend><label>작업 수 (최대 12)<input type="number" required min={1} max={12} value={limits.max_jobs} onChange={e => limit('max_jobs', e.target.value)} /></label><label>전체 실행 시간 (초, 최대 3600)<input type="number" required min={1} max={3600} value={limits.max_runtime_seconds} onChange={e => limit('max_runtime_seconds', e.target.value)} /></label><label>재작업 횟수 (0~2)<input type="number" required min={0} max={2} value={limits.max_reworks} onChange={e => limit('max_reworks', e.target.value)} /></label><label>토큰 상한 (선택)<input type="number" min={1} value={limits.max_tokens} onChange={e => limit('max_tokens', e.target.value)} /></label><label>금액 상한 (선택)<input type="number" min={0.01} step="any" value={limits.max_cost} onChange={e => limit('max_cost', e.target.value)} /></label></fieldset>
      <p className="form-note">작업 수·시간 한도를 적용합니다. 토큰·금액 계측이 없으면 미확인입니다. 필수 테스트와 별도 검수를 통과해도 인간 검증이나 출시 승인을 생성하지 않습니다.</p>{(costBlocked || tokenBlocked) && <div className="notice danger" role="alert">BLOCKED · 현재 CLI는 요청한 토큰·금액 상한을 강제할 수 없습니다. 해당 상한을 비우고 작업 수·시간 한도로 운영할 수 있습니다.</div>}<label className="checkbox-label"><input type="checkbox" checked={confirmed} onChange={e => setConfirmed(e.target.checked)} />이 계획 버전의 선택 작업·경로·한도를 확인했습니다.</label><div className="actions"><button className="button primary" disabled={startBlocked}>이 범위로 시작</button><button className="button" type="button" onClick={() => { setScope(null); setConfirmed(false); }}>범위 확인 닫기</button></div>
    </form>}
  </section>;
}

export function AutonomySettings({ app }: { app: Application }) {
  const guard = useStudioGuard(app.id);
  const root = `/api/apps/${app.id}/autonomy`;
  const state = useResource<AutonomyState>(root);
  const [draft, setDraft] = useState<Data | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const mutation = useMutation(state.refresh);
  const value = draft || state.data?.settings;
  const enabling = Boolean(value?.use_models && !state.data?.settings.use_models);
  function field(key: string, value: unknown) { setDraft(current => ({ ...(current || state.data?.settings), [key]: value })); setConfirmed(false); }
  return <section className="panel autonomy-workspace" id="autonomy-settings"><div className="panel-heading"><h3>인수 및 자동 진행</h3></div><p>변경 감지와 읽기 전용 분석 설정입니다. 저장은 자동개발 시작을 승인하지 않습니다.</p><ErrorBox error={state.error || mutation.error} retry={state.refresh} /><Success message={mutation.success} />{!value ? <Loading label="인수 설정 조회 중…" /> : <form className="form-grid" onSubmit={async event => { event.preventDefault(); if (!draft || mutation.busy || state.error || enabling && (!confirmed || guard.reason)) return; if (await mutation.run(() => patch(root, { settings: value, ...(enabling ? { confirmed: true } : {}) }), '인수 설정을 저장했습니다. 자동개발 시작 승인은 별도입니다.')) { setDraft(null); setConfirmed(false); } }}><label className="checkbox-label"><input type="checkbox" checked={Boolean(value.watch)} onChange={e => field('watch', e.target.checked)} />등록 프로젝트 변경 감지</label><label className="checkbox-label"><input type="checkbox" checked={Boolean(value.use_models)} disabled={Boolean(guard.reason) || !app.settings?.permissions?.ai && !value.use_models} onChange={e => field('use_models', e.target.checked)} />변경 시 읽기 전용 모델 분석 허용</label><p className="form-note">Inspector → Architect → 별도 Reviewer를 기존 역할·모델로 실행합니다. AI 실행 권한은 위 프로젝트 권한에서 별도로 설정해야 합니다.</p><div className="form-columns"><label>변경 확인 주기 (초)<input type="number" required min={5} max={3600} value={value.scan_interval_seconds} onChange={e => field('scan_interval_seconds', Number(e.target.value))} /></label><label>변경 수집 대기 (초)<input type="number" required min={0} max={60} value={value.debounce_seconds} onChange={e => field('debounce_seconds', Number(e.target.value))} /></label></div>{enabling && <label className="checkbox-label"><input type="checkbox" checked={confirmed} onChange={e => setConfirmed(e.target.checked)} />변경 감지 후 읽기 전용 모델 작업 실행을 허용합니다.</label>}<button className="button" disabled={!draft || mutation.busy || Boolean(state.error) || enabling && (!confirmed || Boolean(guard.reason))}>인수 설정 저장</button></form>}</section>;
}
