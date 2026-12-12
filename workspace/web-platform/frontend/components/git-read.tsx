'use client';

import { useState } from 'react';
import { GitBranch, RefreshCw } from 'lucide-react';
import { Application, api, Data, date } from '@/lib/api';
import { Badge, Empty, ErrorBox, Loading, Success, useMutation, useResource } from './common';

function safeExternal(value: string | undefined) {
  try { const url = new URL(value || ''); return url.protocol === 'https:' && !url.username && !url.password ? url.href : null; }
  catch { return null; }
}

export function GitReadPanels({ app, repositoryAvailable }: { app: Application; repositoryAvailable: boolean }) {
  // Mount the querying component only after the parent has confirmed this root's
  // standalone repository boundary. No branch or remote read is attempted otherwise.
  if (!repositoryAvailable) return <section className="panel">
    <h3>Git 조회를 사용할 수 없습니다</h3>
    <p className="form-note">등록 경로의 독립 Git 저장소 범위를 먼저 확인해야 합니다. 브랜치와 PR 조회는 실행하지 않습니다.</p>
  </section>;
  return <AvailableGitReadPanels app={app} />;
}

function AvailableGitReadPanels({ app }: { app: Application }) {
  const branches = useResource<Data[]>(`/api/apps/${app.id}/git/branches`);
  const [pulls, setPulls] = useState<Data | null>(null);
  const mutation = useMutation();

  async function loadPulls() {
    if (branches.error) return;
    await mutation.run(async () => {
      const result = await api<Data>(`/api/apps/${app.id}/git/pulls`);
      setPulls(result);
      if (!result.available) throw new Error(result.error || '실제 GitHub PR 조회가 불가능합니다. 설치된 gh 인증과 프로젝트 원격 저장소를 확인하세요.');
    }, '실제 원격 저장소의 PR 조회 결과를 읽었습니다. 저장소 상태는 변경하지 않았습니다.');
  }

  return <div className="git-read-panels">
    <section className="panel">
      <div className="panel-heading"><h3><GitBranch size={16} />실제 브랜치</h3><button className="icon-button" aria-label="실제 브랜치 새로고침" onClick={branches.refresh}><RefreshCw size={14} /></button></div>
      <ErrorBox error={branches.error} retry={branches.refresh} permissionHint={false} title="Git 브랜치를 조회하지 못했습니다" />
      {branches.loading ? <Loading label="로컬과 원격 추적 브랜치 조회 중…" /> : branches.error ? <p className="form-note">조회 실패는 브랜치가 없다는 뜻이 아닙니다. 응답의 저장소 범위와 접근 제한을 확인하세요.</p> : branches.data?.length ? <div className="branch-list">{branches.data.map(branch => <div className="branch-row" key={`${branch.remote}-${branch.name}`}>
        <span><strong className="mono">{branch.name}</strong><small>{branch.upstream ? `upstream ${branch.upstream}` : 'upstream 미설정'} · {String(branch.commit || '').slice(0, 8)}</small></span>
        <Badge value={branch.current ? '현재 브랜치' : branch.remote ? '원격 추적' : '로컬'} />
      </div>)}</div> : <p className="muted">조회된 실제 브랜치가 없습니다.</p>}
      <p className="form-note">원격 추적 브랜치는 로컬 Git에 저장된 관측값입니다. 자동 fetch나 checkout을 실행하지 않습니다.</p>
    </section>
    <section className="panel">
      <div className="panel-heading"><h3>GitHub Pull requests</h3><button className="button small" disabled={mutation.busy || Boolean(branches.error)} onClick={loadPulls}>{mutation.busy ? '실제 조회 중…' : 'GitHub PR 실제 조회'}</button></div>
      {branches.error && <p className="form-note">Git 저장소 범위와 브랜치 조회가 확인될 때까지 원격 PR 조회를 중지합니다.</p>}
      <ErrorBox error={mutation.error} permissionHint={false} title="GitHub PR 조회를 완료하지 못했습니다" /><Success message={mutation.success} />
      {!pulls ? <p className="muted">아직 원격 PR을 조회하지 않았습니다. 버튼을 누르면 실제 프로젝트 원격 저장소와 gh 인증을 확인해 읽기 전용 조회합니다.</p> : pulls.available && pulls.items?.length ? <div className="pull-list">{pulls.items.map((pull: Data) => {
        const url = safeExternal(pull.url);
        return <div className="pull-row" key={pull.number}><div><strong>#{pull.number} {pull.title}</strong><small>{pull.headRefName} → {pull.baseRefName} · {date(pull.updatedAt)}</small></div><Badge value={pull.state || '미확인'} />{url && <a href={url} target="_blank" rel="noopener noreferrer">실제 PR 열기 ↗</a>}</div>;
      })}</div> : pulls.available ? <Empty title="조회된 Pull request가 없습니다" description="원격 저장소가 실제로 반환한 빈 결과입니다." /> : null}
      <p className="form-note">이 화면은 PR 조회만 지원합니다. PR 생성·병합은 구현되지 않았으며 외부 상태 변경을 실행하지 않습니다.</p>
    </section>
  </div>;
}
