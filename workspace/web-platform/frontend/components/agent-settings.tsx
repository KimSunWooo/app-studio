'use client';

import { useEffect, useState } from 'react';
import { RotateCcw, Save } from 'lucide-react';
import { Application, Data, patch } from '@/lib/api';
import { Empty, ErrorBox, Loading, Modal, Success, useMutation, useResource } from './common';
import { ExecutionGuard } from './hierarchy';
import { HierarchyView, orchestrationPath } from '@/lib/hierarchy';

type Override = { model?: string | null; reasoning?: string | null; fallback_model?: string | null };
type Overrides = Record<string, Override>;
const REASONING = ['minimal', 'low', 'medium', 'high', 'xhigh'];

function normalize(draft: Overrides): Overrides {
  return Object.fromEntries(Object.entries(draft).map(([role, value]) => [role,
    Object.fromEntries(Object.entries(value).filter(([, setting]) => typeof setting === 'string' && setting.trim()).map(([key, setting]) => [key, setting!.trim()]))
  ]).filter(([, setting]) => Object.keys(setting).length));
}

export function ProjectAgentSettings({ app }: { app: Application }) {
  const orchestration = useResource<HierarchyView>(orchestrationPath(app.id));
  const guard = { reason: orchestration.error || !orchestration.data ? '모드 미확인 · 최신 설정 조회가 필요합니다.' : orchestration.data.config.mode === 'PROJECT_NATIVE' ? '원본 정책 사용 · Studio 모델 override는 원본 모델·effort에 적용되지 않아 편집을 잠급니다.' : null };
  const current = useResource<Application>(`/api/apps/${app.id}`);
  const agents = useResource<Data[]>(`/api/apps/${app.id}/agents`);
  const [baseline, setBaseline] = useState<Overrides>(app.settings.agent_overrides || {});
  const [draft, setDraft] = useState<Overrides>(app.settings.agent_overrides || {});
  const [initialized, setInitialized] = useState(false);
  const [pending, setPending] = useState<Overrides | null>(null);
  const mutation = useMutation(() => { current.refresh(); agents.refresh(); });

  useEffect(() => {
    if (!initialized && current.data) {
      const value = current.data.settings.agent_overrides || {};
      setBaseline(value); setDraft(value); setInitialized(true);
    }
  }, [current.data, initialized]);

  const effective = agents.data || [];
  const next = normalize(draft);
  const changed = JSON.stringify(normalize(baseline)) !== JSON.stringify(next);
  const changedRoles = effective.filter(role => JSON.stringify(baseline[role.name] || {}) !== JSON.stringify(next[role.name] || {}));
  function field(role: string, key: keyof Override, value: string) {
    setDraft(previous => ({ ...previous, [role]: { ...previous[role], [key]: value } }));
  }

  async function save() {
    if (!pending || guard.reason) return;
    const accepted = pending;
    const saved = await mutation.run(() => patch(`/api/apps/${app.id}`, {
      settings: { agent_overrides: accepted }, confirm_permissions: true
    }), '이 프로젝트의 명시적 모델 설정이 저장되었습니다. 전역 TOML과 라우터는 변경하지 않았습니다.');
    if (saved) { setBaseline(accepted); setDraft(accepted); setPending(null); }
  }

  return <section className="panel agent-settings" id="agent-settings">
    <div className="panel-heading"><div><h3>프로젝트 에이전트 모델 설정</h3><p className="form-note">이 프로젝트에만 적용되는 명시적 override입니다. 빈 값은 역할 선언·기존 CLI 설정을 상속합니다.</p></div></div>
    <ErrorBox error={agents.error || current.error || orchestration.error || mutation.error} retry={() => { current.refresh(); agents.refresh(); orchestration.refresh(); }} />
    <Success message={mutation.success} /><ExecutionGuard reason={guard.reason} />
    {agents.loading ? <Loading label="실제 역할 설정 조회 중…" /> : !effective.length ? <Empty title="설정할 역할이 없습니다" description="실제 프로젝트와 App Studio 역할 정의가 확인되어야 합니다." /> : <form onSubmit={event => { event.preventDefault(); if (!guard.reason) setPending(next); }}>
      <fieldset className="hierarchy-override" disabled={Boolean(guard.reason)}><legend className="sr-only">Studio 모델 override</legend><div className="agent-override-list">{effective.map(role => <div className="agent-override-row" key={role.name}>
        <div className="override-role"><strong>{role.name}</strong><span>출처 {role.model_source || role.source || '상속'}</span><button type="button" className="button small" onClick={() => setDraft(previous => { const value = { ...previous }; delete value[role.name]; return value; })}><RotateCcw size={12} />상속으로 되돌리기</button></div>
        <div className="override-fields">
          <label>Model<input aria-label={`${role.name} 모델`} value={draft[role.name]?.model || ''} onChange={event => field(role.name, 'model', event.target.value)} placeholder={role.declared_model || '기존 CLI 모델 상속'} autoComplete="off" maxLength={200} /></label>
          <label>Reasoning<select aria-label={`${role.name} 추론 설정`} value={draft[role.name]?.reasoning || ''} onChange={event => field(role.name, 'reasoning', event.target.value)}><option value="">역할 선언 / CLI 상속</option>{REASONING.map(value => <option key={value} value={value}>{value}</option>)}</select></label>
          <label>Fallback<input aria-label={`${role.name} Fallback 모델`} value={draft[role.name]?.fallback_model || ''} onChange={event => field(role.name, 'fallback_model', event.target.value)} placeholder={role.declared_fallback || '미설정 · 자동 전환 안 함'} autoComplete="off" maxLength={200} /></label>
        </div>
        <p className="form-note">현재 유효 설정: {role.model || 'CLI 모델 상속'} / {role.reasoning || '추론 상속'} / Fallback {role.fallback || '미설정'}</p>
      </div>)}</div>
      <div className="settings-save"><p>Fallback은 실패 후 운영자가 직접 선택할 때만 사용합니다. 모델을 자동으로 낮추지 않습니다.</p><button className="button primary" disabled={!changed || mutation.busy || Boolean(guard.reason)}><Save size={14} />변경 내용 확인</button></div></fieldset>
    </form>}
    {pending && <Modal title="프로젝트 모델 설정 변경 확인" description={`${app.name}에 한정된 변경입니다. 기존 전역 설정은 수정하지 않습니다.`} onClose={() => { if (!mutation.busy) setPending(null); }}>
      <div className="override-confirm-table"><table><thead><tr><th>역할</th><th>현재 유효 설정</th><th>저장 후 설정</th></tr></thead><tbody>{changedRoles.map(role => {
        const value = pending[role.name] || {};
        return <tr key={role.name}><th>{role.name}</th><td>{role.model || 'CLI 상속'}<br />추론 {role.reasoning || '상속'}<br />Fallback {role.fallback || '미설정'}</td><td>{value.model || role.declared_model || 'CLI 상속'}<br />추론 {value.reasoning || role.declared_reasoning || '상속'}<br />Fallback {value.fallback_model || role.declared_fallback || '미설정'}</td></tr>;
      })}</tbody></table></div>
      <div className="notice">선택한 모델 이름의 실제 공급자 접근 가능 여부는 실행으로 검증해야 합니다. 값 저장만으로 모델 연결이나 비용을 검증한 것으로 표시하지 않습니다.</div>
      <ErrorBox error={mutation.error} />
      <div className="modal-foot"><button className="button" disabled={mutation.busy} onClick={() => setPending(null)}>취소</button><button className="button primary" disabled={mutation.busy || Boolean(guard.reason)} onClick={save}>프로젝트 설정 변경 승인 및 저장</button></div>
    </Modal>}
  </section>;
}
