'use client';

import { useState } from 'react';
import { Application, patch } from '@/lib/api';
import { ErrorBox, Loading, Modal, Success, useMutation, useResource } from './common';

export type ApprovalMode = 'sensitive_only' | 'operation_approval';
export type ProjectApprovalMode = ApprovalMode | 'inherit';

export const approvalModeLabels: Record<ApprovalMode, string> = {
  sensitive_only: '민감한 작업만 승인',
  operation_approval: '기존 작업별 승인',
};

export function usesSensitiveOnly(app: Application) {
  return app.approval_policy?.effective === 'sensitive_only';
}

export function StudioApprovalPolicy({ onClose, onSaved }: { onClose: () => void; onSaved: () => void }) {
  const policy = useResource<{ mode: ApprovalMode }>('/api/system/approval-policy');
  const [draft, setDraft] = useState<ApprovalMode | null>(null);
  const mutation = useMutation(() => { policy.refresh(); onSaved(); });
  const mode = draft ?? policy.data?.mode;

  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (!mode || !policy.data || mode === policy.data.mode) return;
    await mutation.run(() => patch('/api/system/approval-policy', { mode }), 'App Studio 기본 승인 정책을 저장했습니다.');
  }

  return <Modal title="App Studio 승인 정책" description="프로젝트가 상속할 기본 정책을 설정합니다." onClose={onClose}>
    <ErrorBox error={policy.error || mutation.error} retry={policy.refresh} />
    <Success message={mutation.success} />
    {policy.loading && !policy.data ? <Loading label="기본 승인 정책을 불러오는 중…" /> : policy.data &&
      <form onSubmit={save} className="form-grid">
        <label>기본 승인 정책<select value={mode} onChange={event => setDraft(event.target.value as ApprovalMode)}>
          <option value="sensitive_only">{approvalModeLabels.sensitive_only}</option>
          <option value="operation_approval">{approvalModeLabels.operation_approval}</option>
        </select></label>
        <p className="form-note">저장된 환경변수 사용, 원격 Git 작업과 보안 권한 확대에는 별도 확인이 필요합니다. 프로젝트가 자체 정책을 선택하면 그 설정이 우선합니다.</p>
        <button className="button primary" disabled={mutation.busy || mode === policy.data.mode}>기본 정책 저장</button>
      </form>}
  </Modal>;
}
