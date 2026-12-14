'use client';

import Link from 'next/link';
import { useState } from 'react';
import { Application, date, text } from '@/lib/api';
import { hierarchyApi, HierarchyTask, HierarchyView, Mode, MODES, MODE_LABELS, orchestrationPath, readable, Role, STANDARD_ROLES, studioBlockReason } from '@/lib/hierarchy';
import { Badge, Empty, ErrorBox, JsonView, Loading, Success, useMutation, useResource } from './common';
import { PromptComposer, promptKeysHelp, usePromptSubmission } from './ai-composer';

export function useStudioGuard(appId: string, allowManualSingle = false) {
  const state = useResource<HierarchyView>(orchestrationPath(appId), 10000);
  return { ...state, reason: studioBlockReason(state.data, state.error, allowManualSingle) };
}

export function ExecutionGuard({ reason }: { reason: string | null }) {
  return reason ? <p className="notice" role="status">실행 차단 · {reason}</p> : null;
}

export function HierarchyJobReadout({ appId, taskId }: { appId: string; taskId: string }) {
  const state = useResource<HierarchyTask>(`${orchestrationPath(appId)}/tasks/${encodeURIComponent(taskId)}`);
  return <details className="hierarchy-panel"><summary>상위·하위 작업 / native 단계 확인</summary><ErrorBox error={state.error} retry={state.refresh} />{state.data ? <><p>원본 단계 종료와 완료 판정은 다릅니다. REVIEW 후 수기 result·명시 next는 원본 PM 책임이며 이 화면에서 기록할 수 없습니다.</p><JsonView value={state.data} /><Link href={`/apps/${appId}#task-${encodeURIComponent(taskId)}`}>소유권·checkpoint·관계 보기 →</Link></> : state.loading ? <Loading label="상위·하위 작업 조회 중…" /> : <p>관계 미확인</p>}</details>;
}

function Facts({ value }: { value: HierarchyView }) {
  return <><dl className="metadata"><dt>적용</dt><dd>{MODE_LABELS[value.config.mode]} · <code>{value.config.mode}</code> · v{value.config.version}</dd><dt>감지</dt><dd>{value.detection.detected === true ? '원본 조정 감지' : value.detection.detected === false ? '감지 안 됨' : '미확인'}</dd><dt>추천</dt><dd>{value.detection.recommended_mode ? MODE_LABELS[value.detection.recommended_mode] : '미확인'}</dd><dt>실행</dt><dd><Badge value={value.execution_availability} /> · <Badge value={value.verification_status} /></dd><dt>소유자</dt><dd>{value.ownership.length ? value.ownership.map(task => `${task.execution_owner} (${task.id})`).join(', ') : '활성 소유권 기록 없음 · 외부 작업 여부 미확인'}</dd><dt>Adapter</dt><dd>{text(value.config.adapter_id)}</dd><dt>적용 시각</dt><dd>{date(value.config.confirmed_at)}</dd></dl><p className="form-note">실행 기능 기본 꺼짐 · 이번 세션 실행 미검증. 원본 프로젝트는 읽기 전용으로 취급하며 미커밋 변경·외부 작업 여부가 미확인이면 실행할 수 없습니다.</p>{value.conflicts.length > 0 && <div className="notice danger"><div><strong>충돌 · 실행 차단</strong><JsonView value={value.conflicts} /></div></div>}{value.inspection && <details open><summary>원본 파일·외부 작업 관측</summary><dl className="metadata"><dt>미커밋 변경</dt><dd>{text(value.inspection.dirty)}</dd><dt>외부 작업</dt><dd>{text(value.inspection.external_sessions)}</dd></dl><JsonView value={value.inspection} /></details>}</>;
}

function Capabilities({ value }: { value: HierarchyView }) {
  const entries = Object.entries(value.capabilities);
  return <details><summary>기능 지원과 차단 이유</summary>{!entries.length ? <p>기능 지원 미확인 · 실행 차단</p> : <div className="data-table-scroll" role="region" aria-label="기능 지원 표" tabIndex={0}><table className="data-table"><caption>소스상 지원과 실행 검증은 다릅니다</caption><thead><tr><th scope="col">기능</th><th scope="col">소스 지원</th><th scope="col">현재 상태</th><th scope="col">이유</th></tr></thead><tbody>{entries.map(([name, cap]) => <tr key={name}><th scope="row">{name}</th><td>{cap.supported === true ? '지원' : cap.supported === false ? '미지원' : '미확인'}</td><td>{cap.status}</td><td>{cap.reason}</td></tr>)}</tbody></table></div>}</details>;
}

export function HierarchyOverview({ app }: { app: Application }) {
  const root = orchestrationPath(app.id);
  const state = useResource<HierarchyView>(root);
  const tasks = useResource<HierarchyTask[]>(`${root}/tasks`);
  const [inspection, setInspection] = useState<HierarchyView | null>(null);
  const [goal, setGoal] = useState(''); const [paths, setPaths] = useState(''); const [parent, setParent] = useState('');
  const [plan, setPlan] = useState<unknown>(null);
  const mutation = useMutation(() => { state.refresh(); tasks.refresh(); });
  const submission = usePromptSubmission(goal, setGoal);
  const value = inspection || state.data;
  const stale = Boolean(state.error || tasks.error);
  const canPlan = Boolean(value && !stale && readable(value.capabilities.plan) && !mutation.busy && !submission.submitting);
  function submitPlan(event: React.FormEvent) {
    event.preventDefault();
    if (!canPlan) return;
    return submission.submit(draft => mutation.run(async () => {
      setPlan(await hierarchyApi.plan(app.id, draft));
    }, '실행 없는 준비 계획을 조회했습니다.'));
  }
  async function action(task: HierarchyTask, kind: 'sync' | 'cancel' | 'resume') {
    await mutation.run(async () => { try { await hierarchyApi.action(app.id, task.id, kind); } finally { tasks.refresh(); state.refresh(); } }, '저장된 원본 상태를 갱신했습니다. 검증 완료를 뜻하지 않습니다.');
  }
  return <section className="panel hierarchy-panel" id="project-orchestration"><div className="panel-heading"><h3>프로젝트 조정</h3><Link href={`/apps/${app.id}/settings#orchestration-settings`}>모드 설정 →</Link></div><ErrorBox error={state.error || tasks.error || mutation.error} retry={() => { state.refresh(); tasks.refresh(); setInspection(null); }} /><Success message={mutation.success} />{stale && <p className="notice">오래된 관측 · 현재 실행은 차단됩니다.</p>}{!value ? state.loading ? <Loading label="조정 설정 조회 중…" /> : <p>조정 설정 미확인</p> : <><Facts value={value} /><div className="actions"><button className="button" disabled={mutation.busy || stale || !readable(value.capabilities.inspect)} onClick={() => mutation.run(async () => setInspection(await hierarchyApi.inspect(app.id)), '원본 메타데이터를 읽었습니다. CLI·모델 실행은 하지 않았습니다.')}>원본 확인</button><button className="button" onClick={() => { setInspection(null); state.refresh(); tasks.refresh(); }}>다시 조회</button></div><Capabilities value={value} /><details><summary>정책·근거·제약 확인</summary><JsonView value={value.detection} /></details><details><summary>상위·하위 작업과 실행 준비</summary>{tasks.loading && !tasks.data ? <Loading label="위임 작업 조회 중…" /> : tasks.data?.length ? tasks.data.map(task => <details className="hierarchy-task" id={`task-${task.id}`} key={task.id}><summary><code>{task.id}</code> · <Badge value={task.status} /></summary><p>{task.status === 'STALE' ? '기준 변경 · 재확인 필요. 과거 결과를 현재 검증으로 재사용하지 않습니다.' : ['REVIEW', 'NEEDS_REVIEW'].includes(task.status) ? '단계 실행 종료 · 원본 PM 확인 대기. 결과 기록과 다음 단계는 원본 운영자 확인이 필요합니다.' : text(task.stop_reason)}</p><dl className="metadata"><dt>관계</dt><dd>{task.parent_task_id === null ? '상위 없음' : task.parent_task_id == null ? '관계 미확인' : <TaskLink id={task.parent_task_id} tasks={tasks.data || []} />} → {task.id} → {task.child_task_id === null ? '하위 없음' : task.child_task_id == null ? '관계 미확인' : <TaskLink id={task.child_task_id} tasks={tasks.data || []} />}</dd><dt>소유자</dt><dd>{task.execution_owner}</dd><dt>기준 SHA / 소스</dt><dd><code>{text(task.base_sha)}</code> / <code>{text(task.source_fingerprint)}</code></dd><dt>최근 관측</dt><dd>{date(task.updated_at)}</dd></dl>{task.job_id && <p><Link href={`/apps/${app.id}/develop?job=${encodeURIComponent(task.job_id)}`}>실제 작업 {task.job_id} 보기 →</Link></p>}<JsonView value={{ mode: task.mode, scope: task.scope, contract_digest: task.contract_digest, config_version: task.config_version, native_task_id: task.native_task_id, checkpoint: task.checkpoint, evidence: task.evidence, verification: task.verification, conflicts: task.conflicts, stop_reason: task.stop_reason, native_status: task.native_status }} /><p id={`task-reason-${task.id}`} className="form-note">native 한 단계 실행은 REVIEW에서 멈춥니다. 원본 result/next 쓰기는 미지원입니다. 취소는 원본 CLI 미지원이며 Studio 소유 프로세스와 구분됩니다. 재개는 gate off · NOT TESTED입니다.</p><div className="actions"><button className="button" disabled={stale || mutation.busy || !readable(value.capabilities.status)} onClick={() => action(task, 'sync')}>상태 갱신</button><button className="button" disabled aria-describedby={`task-reason-${task.id}`}>원본 취소 미지원</button><button className="button" disabled aria-describedby={`task-reason-${task.id}`}>기준 확인 후 재개</button></div></details>) : tasks.data ? <Empty title="위임 기록 없음" description="실제 API에 저장된 상위·하위 작업이 없습니다." /> : <p>위임 기록 미확인</p>}
      <form className="form-grid" onSubmit={submitPlan}>
        <label>목표<PromptComposer required maxLength={16000} value={goal} canSubmit={canPlan}
          aria-describedby="hierarchy-prompt-keys" onChange={draft => { setGoal(draft); setPlan(null); }} /></label>
        <p id="hierarchy-prompt-keys" className="composer-keys">{promptKeysHelp}</p>
        <label>허용 상대 경로 (한 줄에 하나)<textarea rows={2} value={paths} onChange={event => setPaths(event.target.value)} /></label><label>상위 작업<select value={parent} onChange={event => setParent(event.target.value)}><option value="">상위 없음</option>{tasks.data?.map(task => <option key={task.id} value={task.id}>{task.id}</option>)}</select></label><p className="form-note">workflow·difficulty는 원본 정책 기본값을 사용합니다. 아래 계획은 실행 승인이 아닙니다. 허용 경로와 상위 작업은 후속 제출 범위입니다.</p><div className="actions"><button className="button" disabled={!canPlan || !goal.trim()}>계획 확인</button><button className="button" type="button" disabled aria-describedby="hierarchy-submit-reason" onClick={() => hierarchyApi.submit(app.id, { goal, expected_paths: paths.split('\n').map(p => p.trim()).filter(Boolean), ...(parent ? { parent_task_id: parent } : {}), confirmed: true })}>작업 제출</button></div><p id="hierarchy-submit-reason">실행 기능 꺼짐 · NOT TESTED · 실제 Portfolio 읽기 전용. 설정 저장이나 계획 조회로 실행 권한이 생기지 않습니다.</p></form>{plan !== null && <JsonView value={plan} />}</details></>}</section>;
}

function TaskLink({ id, tasks }: { id: string; tasks: HierarchyTask[] }) { return tasks.some(task => task.id === id) ? <a href={`#task-${id}`}>작업 {id}</a> : <code>{id} (관계 상세 미확인)</code>; }

function RoleTable({ roles, caption }: { roles: Role[]; caption: string }) {
  return <div className="data-table-scroll" role="region" aria-label={caption} tabIndex={0}><table className="data-table"><caption>{caption}</caption><thead><tr><th scope="col">실제 이름 / 책임</th><th scope="col">출처 / 경로</th><th scope="col">선언 모델 / 추론</th><th scope="col">호출 / readonly</th></tr></thead><tbody>{roles.map((role, i) => <tr key={`${role.source}-${role.name}-${i}`}><th scope="row">{role.name}<br />{role.standard_roles?.join(', ') || '표준 책임 연결 없음'}</th><td>{text(role.source)} / {text(role.invocation)}<br /><code>{text(role.config_path)}</code></td><td>{text(role.declared_model ?? role.model)} / {text(role.declared_reasoning ?? role.reasoning)}<br />모델 출처 {text(role.model_source)}<br />동적 effort 책임 {text(role.dynamic_effort_owner)}<br />실행 모델 미확인</td><td>{role.invokable === true ? '소스상 호출 가능' : role.invokable === false ? '호출 미지원' : '미확인'}<br />readonly 선언 {text(role.readonly)} / 실행 경로 {text(role.execution_readonly)}<br />{role.reason}</td></tr>)}</tbody></table></div>;
}

export function HierarchyRoles({ app }: { app: Application }) {
  const state = useResource<HierarchyView>(orchestrationPath(app.id));
  return <section className="panel hierarchy-panel"><div className="panel-heading"><h3>역할 연결과 원본 모델 정책</h3></div><ErrorBox error={state.error} retry={state.refresh} />{!state.data ? state.loading ? <Loading /> : <p>역할 연결 미확인</p> : <><dl className="metadata">{STANDARD_ROLES.map(role => <div key={role}><dt>{role}</dt><dd>{text(state.data?.role_mapping[role])}</dd></div>)}</dl><RoleTable roles={state.data.roles} caption="현재 적용 registry 역할 · 선언 모델은 실행 모델 관측과 다릅니다" /><details open><summary>프로젝트 원본 전문 역할 · 읽기 전용</summary><p>현재 적용 모드와 별개로 감지된 원본 역할입니다. 직접 실행·Studio 역할 선택 목록에 섞지 않습니다.</p>{state.data.native_roles?.length ? <RoleTable roles={state.data.native_roles} caption="원본 wrapper/TOML 역할 · 전문 모델 정책 출처" /> : <p>{state.data.native_roles ? '감지된 원본 역할 없음' : '원본 역할 미확인'}</p>}</details><p className="form-note">wrapper 정책 역할·TOML alias를 구분합니다. Orchestrator는 독립 호출 역할이 아닐 수 있습니다. 원본 정책의 모델·effort·Fallback을 Studio override로 덮어쓰지 않습니다. 선언 readonly와 OS 격리는 다릅니다.</p><details><summary>원본 선언 정책과 근거</summary><JsonView value={state.data.detection} /></details><Capabilities value={state.data} /></>}</section>;
}

type Draft = { mode: Mode; version: number; mapping: Record<string, string>; digest: string | null };
export function HierarchySettings({ app }: { app: Application }) {
  const state = useResource<HierarchyView>(orchestrationPath(app.id));
  const [draft, setDraft] = useState<Draft | null>(null); const [confirmed, setConfirmed] = useState(false);
  const mutation = useMutation(state.refresh);
  const value = state.data;
  const conflict = Boolean(draft && value && (draft.version !== value.config.version || draft.digest !== value.detection.contract_digest));
  const modeSwitch = Boolean(draft && value && draft.mode !== value.config.mode);
  function mode(next: Mode) { if (value) setDraft({ mode: next, version: value.config.version, mapping: next === value.config.mode ? { ...value.config.role_mapping } : {}, digest: value.detection.contract_digest }); setConfirmed(false); }
  return <section className="panel hierarchy-panel" id="orchestration-settings"><div className="panel-heading"><h3>실행 모드</h3><button className="button" onClick={state.refresh}>최신 설정 보기</button></div><ErrorBox error={state.error || mutation.error} retry={state.refresh} /><Success message={mutation.success} />{!value ? state.loading ? <Loading label="실행 모드 조회 중…" /> : <p>실행 모드 미확인</p> : <><Facts value={value} /><form className="form-grid" onSubmit={async event => { event.preventDefault(); if (!draft || !confirmed || conflict || state.error || mutation.busy) return; if (await mutation.run(() => hierarchyApi.save(app.id, { version: draft.version, mode: draft.mode, adapter_id: draft.mode === 'PROJECT_NATIVE' ? value.detection.adapter_id : null, role_mapping: draft.mapping, contract_digest: draft.digest, confirmed: true }), '실행 모드 설정을 저장했습니다. 실행 승인·검증 완료가 아니며 실행은 차단 상태일 수 있습니다.')) { setDraft(null); setConfirmed(false); } }}><label>요청 모드 (적용 전)<select value={draft?.mode || value.config.mode} onChange={event => mode(event.target.value as Mode)}>{MODES.map(item => <option key={item} value={item} disabled={item === 'PROJECT_NATIVE' && (!value.detection.detected || value.detection.adapter_id !== 'portfolio-cli-v1')}>{MODE_LABELS[item]} ({item})</option>)}</select></label>{!draft && <button className="button" type="button" onClick={() => mode(value.config.mode)}>역할 연결 편집</button>}<p>고정 adapter: {text(value.detection.adapter_id)} · entrypoint <code>scripts/orchestration/portfolio.py</code> · policy <code>scripts/orchestration/policy.json</code>. 임의 경로·argv 입력은 제공하지 않습니다.</p>{draft && <><p>변경 확인: {MODE_LABELS[value.config.mode]} → {MODE_LABELS[draft.mode]} · 기준 v{draft.version}</p><p className="mono">계약 digest {text(draft.digest)}</p>{modeSwitch ? <p>모드 전환은 서버 기본 매핑을 사용합니다. 저장 후 조회한 실제 registry에서만 세부 역할을 선택할 수 있습니다.</p> : STANDARD_ROLES.map(standard => <label key={standard}>{standard}<select value={draft.mapping[standard] || ''} onChange={event => { const name = event.target.value; setDraft(current => { if (!current) return current; const mapping = { ...current.mapping }; if (name) mapping[standard] = name; else delete mapping[standard]; return { ...current, mapping }; }); setConfirmed(false); }}><option value="">서버 기본 연결 · {text(value.role_mapping[standard])}</option>{value.roles.filter(role => role.invokable && (standard !== 'Reviewer' || role.readonly)).map((role, i) => <option key={`${role.source}-${role.name}-${i}`} value={role.name}>{role.name} · {role.source}</option>)}</select></label>)}{conflict && <p className="notice danger" role="alert">설정 버전·계약이 변경되었습니다. 요청 draft는 보존됩니다. 변경 취소 후 최신 기준을 확인하세요.</p>}<label className="checkbox-label"><input type="checkbox" checked={confirmed} onChange={event => setConfirmed(event.target.checked)} />모드·역할 연결과 계약을 확인했습니다. 실행·원본 수정 승인과 별개입니다.</label><div className="actions"><button className="button primary" disabled={!confirmed || conflict || Boolean(state.error) || mutation.busy}>모드 적용</button><button className="button" type="button" onClick={() => { setDraft(null); setConfirmed(false); }}>변경 취소</button></div></>}<p className="form-note">수동 선택 실행은 명시적으로 고른 단일 AI·검수·테스트·빌드를 허용합니다. 자동 조정·분석·진행은 차단합니다. 감지·추천은 자동 적용되지 않습니다. 기능 gate는 이 화면에서 변경할 수 없습니다.</p></form><Capabilities value={value} /></>}</section>;
}
