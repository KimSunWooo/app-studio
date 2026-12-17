'use client';

import { useState } from 'react';
import { date, Job, post } from '@/lib/api';
import { useMutation } from './common';
import { publicRequestError } from './job-response';

const eligibleKinds = new Set(['ai', 'orchestrate']);
const invalidVerification = new Set(['FAIL', 'REVERIFY_REQUIRED', 'CONFLICT']);

export function JobRecovery({ appId, job, history, readOnly, onChanged, onSelect }: {
  appId: string; job: Job; history: Job[]; readOnly: boolean;
  onChanged: () => void; onSelect: (jobId: string) => void;
}) {
  const [selectedId, setSelectedId] = useState('');
  const [confirmed, setConfirmed] = useState(false);
  const mutation = useMutation(onChanged);
  if (job.status !== 'failed' || !eligibleKinds.has(job.kind)) return null;
  if (job.recovery) {
    const { job_id: completedId, finished_at: finished } = job.recovery;
    return <section className="panel" aria-label="작업 복구 상태">
      <div className="panel-heading"><h3>복구됨</h3><span>{date(finished)}</span></div>
      <button type="button" className="button small" onClick={() => onSelect(completedId)}>완료한 작업 보기</button>
    </section>;
  }
  if (readOnly) return null;

  const failedAt = Date.parse(job.finished_at || '');
  const candidates = history.filter(item => item.status === 'succeeded' && item.exit_code === 0 && eligibleKinds.has(item.kind)
    && !(item.kind === 'ai' && item.phases?.some((phase: { readonly?: boolean }) => phase.readonly === true))
    && !invalidVerification.has(item.verification_status) && Date.parse(item.finished_at || '') > failedAt);
  if (!candidates.length) return null;
  const validSelection = candidates.some(item => item.id === selectedId);

  return <section className="panel" aria-label="완료 작업 연결">
    <div className="panel-heading"><h3>완료 작업 연결</h3></div>
    <form className="form-grid" onSubmit={event => {
      event.preventDefault();
      if (!validSelection || !confirmed || mutation.busy) return;
      void mutation.run(() => post(`/api/apps/${appId}/jobs/${encodeURIComponent(job.id)}/recovery`, {
        recovered_by: selectedId, confirmed: true,
      }));
    }}>
      <label>후속 완료 작업<select value={validSelection ? selectedId : ''} disabled={mutation.busy} onChange={event => {
        setSelectedId(event.target.value);
        setConfirmed(false);
      }}>
        <option value="">완료 작업을 선택하세요.</option>
        {candidates.map(item => <option value={item.id} key={item.id}>
          {date(item.finished_at)} · {String(item.prompt || '프로젝트 작업').replace(/\s+/g, ' ').slice(0, 90)}
        </option>)}
      </select></label>
      <label className="checkbox-label">
        <input type="checkbox" checked={confirmed && validSelection} disabled={!validSelection || mutation.busy}
          onChange={event => setConfirmed(event.target.checked)} />같은 작업이 이 실행으로 완료된 것을 확인했습니다.
      </label>
      <div className="actions"><button className="button small" disabled={!validSelection || !confirmed || mutation.busy}>연결 저장</button></div>
    </form>
    {mutation.error && <p className="notice danger" role="alert">{publicRequestError(mutation.error)}</p>}
  </section>;
}
