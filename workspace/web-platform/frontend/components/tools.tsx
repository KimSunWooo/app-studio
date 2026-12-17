'use client';
import Link from 'next/link';
import { useEffect, useState } from 'react';
import { ArrowUpRight, Camera, Check, ExternalLink, GitBranch, Play, RefreshCw, Rocket, RotateCcw, Square, Upload } from 'lucide-react';
import { Application, api, Data, date, Job, post, text } from '@/lib/api';
import { Badge, Empty, ErrorBox, JsonView, Loading, SectionHead, Success, useMutation, useResource } from './common';
import { JobDetail } from './jobs';
import { GitReadPanels } from './git-read';
import { usesSensitiveOnly } from './approval-settings';

function safeUrl(value: any) { try { const url = new URL(String(value)); return ['http:', 'https:'].includes(url.protocol) ? url.toString() : null; } catch { return null; } }

export function Preview({ app }: { app: Application }) {
  const state = useResource<Data>(`/api/apps/${app.id}/preview`, 4000);
  const [environment, setEnvironment] = useState('development'); const [version, setVersion] = useState(0);
  
  const mutation = useMutation(() => { state.refresh(); setVersion(Date.now()); });
  const preview = state.data; const url = safeUrl(environment === 'production' ? app.settings?.production_url : preview?.url || app.settings?.preview_url);
  const running = ['running', 'healthy'].includes(preview?.status);
  async function upload(file: File | undefined) { if (!file) return; await mutation.run(async () => { if (!['image/png', 'image/jpeg', 'image/webp'].includes(file.type)) throw new Error('PNG, JPEG 또는 WebP 이미지만 등록할 수 있습니다.'); await api(`/api/apps/${app.id}/thumbnail/upload?environment=${environment}`, { method: 'POST', body: file, headers: { 'Content-Type': file.type } }); }, `${environment} 환경의 대표 이미지가 저장되었습니다.`); }
  return <><SectionHead eyebrow="APPLICATION RUNTIME" title="Preview" description="프로젝트의 실제 서버와 할당된 포트를 확인합니다."><select aria-label="프리뷰 환경" value={environment} onChange={e => setEnvironment(e.target.value)}><option value="development">Development</option><option value="production">Production</option></select>{url && <a className="button" href={url} target="_blank" rel="noopener noreferrer">새 탭에서 열기<ExternalLink size={14} /></a>}</SectionHead><section className="panel runtime-controls"><div className="runtime-info"><Badge value={environment === 'production' ? url ? 'configured' : 'unknown' : preview?.status} /><span>Port <b className="mono">{environment === 'development' ? preview?.port ?? '미할당' : '외부 환경'}</b></span><span>PID <b className="mono">{environment === 'development' ? preview?.pid ?? '없음' : '관리하지 않음'}</b></span><span>Health <b>{environment === 'development' ? preview?.healthy === true ? '정상' : preview?.healthy === false ? '응답 실패' : '미확인' : '별도 운영 환경'}</b></span></div><div className="actions">{environment === 'development' && <><button className="button" disabled={mutation.busy || !running} onClick={() => mutation.run(() => post(`/api/apps/${app.id}/preview/stop`), '개발 서버 중지 요청이 반영되었습니다.')}><Square size={14} />중지</button><button className="button" disabled={mutation.busy || !running} onClick={() => mutation.run(() => post(`/api/apps/${app.id}/preview/restart`), '개발 서버 재시작 요청이 반영되었습니다.')}><RefreshCw size={14} />재시작</button><button className="button primary" disabled={mutation.busy || running || !app.settings?.dev_command?.length} onClick={() => mutation.run(() => post(`/api/apps/${app.id}/preview/start`), '개발 서버 시작 요청이 반영되었습니다.')}><Play size={14} />서버 시작</button></>}<button className="button" disabled={mutation.busy || !url} onClick={() => mutation.run(async () => { await post(`/api/apps/${app.id}/thumbnail`, { environment }); }, '실제 화면이 대표 이미지로 캡처되었습니다.')}><Camera size={14} />화면 캡처</button></div></section><ErrorBox error={state.error || mutation.error} retry={state.refresh} /><Success message={mutation.success} />{environment === 'production' && <div className="notice">저장된 운영 URL을 조회합니다. App Studio가 운영 서비스를 시작·종료하지 않습니다. 운영 원격 화면 캡처는 미구현입니다. 사용자 지정 운영 이미지는 별도로 등록할 수 있습니다.</div>}{!app.settings?.dev_command?.length && environment === 'development' && <div className="notice">개발 서버 명령이 미설정입니다. <Link href={`/apps/${app.id}/settings`}>Settings에서 실행 argv와 포트를 설정하세요 →</Link></div>}<section className="preview-browser"><div className="browser-bar"><div className="browser-dots"><i /><i /><i /></div><code>{url || '개발 서버를 시작하면 실제 URL이 표시됩니다.'}</code><span>{environment.toUpperCase()}</span></div>{url && (environment === 'production' || running) ? <><iframe key={url} src={url} title={`${app.name} ${environment} 실제 미리보기`} sandbox="allow-scripts allow-forms allow-same-origin allow-popups" referrerPolicy="same-origin" /><div className="iframe-help">화면이 표시되지 않으면 해당 앱의 iframe 정책을 확인하거나 <a href={url} target="_blank" rel="noopener noreferrer">새 탭에서 실제 화면 열기 ↗</a></div></> : <Empty title="실행 중인 개발 서버가 없습니다" description="실제 개발 서버를 시작하면 이곳에서 애플리케이션을 확인할 수 있습니다." />}</section><div className="preview-bottom"><section className="panel"><div className="panel-heading"><h3>대표 썸네일</h3><label className="button small upload-button"><Upload size={14} />이미지 등록<input aria-label="대표 이미지 등록" type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={e => { upload(e.target.files?.[0]); e.target.value = ''; }} disabled={mutation.busy} /></label></div><img className="thumbnail-preview" src={`/api/apps/${app.id}/thumbnail?environment=${environment}&v=${version}`} alt={`${app.name} 저장된 대표 이미지`} /><p className="form-note">선택한 환경의 실제 캡처와 사용자 이미지를 캐시합니다. 캡처 실패 시 해당 환경의 최근 정상 이미지를 유지합니다. 갤러리 환경은 Settings에서 별도로 선택합니다.</p></section><section className="panel"><div className="panel-heading"><h3>개발 서버 로그</h3></div><pre className="console-output small-console">{preview?.output || '아직 개발 서버 출력이 없습니다.'}</pre></section></div></>;
}

export function Git({ app }: { app: Application }) {
  const state = useResource<Data>(`/api/apps/${app.id}/git`, 7000);
  const [action, setAction] = useState('commit');
  const [branch, setBranch] = useState('');
  const [message, setMessage] = useState('');
  const [approval, setApproval] = useState<Data | null>(null);
  const [target, setTarget] = useState<Data | null>(null);
  const [result, setResult] = useState<Data | null>(null);
  const mutation = useMutation(state.refresh);
  const data = state.data;
  const owned = data?.available === true && !data.blocked && !state.error;
  const unavailable = data?.available === false || data?.blocked === true;
  const boundaryReason = typeof data?.reason === 'string' ? data.reason : typeof data?.detail === 'string' ? data.detail : '등록 경로의 Git 저장소 범위를 확인할 수 없습니다.';
  const needsApproval = !usesSensitiveOnly(app) || action === 'pull' || action === 'push';

  useEffect(() => {
    if (!owned) { setApproval(null); setTarget(null); }
  }, [owned]);

  async function runGit(payload: Data, approvalId?: string) {
    const outcome = await post<Data>(`/api/apps/${app.id}/git`, { ...payload, ...(approvalId ? { approval_id: approvalId } : {}) });
    setResult(outcome); state.refresh();
    if (outcome.status !== 'succeeded' || outcome.exit_code !== 0) {
      throw new Error(`Git ${outcome.action || payload.action} 실패 (exit ${outcome.exit_code ?? '미확인'}). ${outcome.output || '출력을 확인하세요.'}`);
    }
  }

  async function request(event: React.FormEvent) {
    event.preventDefault();
    if (!owned) return;
    const payload = { action, branch: branch.trim(), message: message.trim() };
    if (!needsApproval) {
      await mutation.run(() => runGit(payload), '로컬 Git 작업을 완료했습니다.');
      return;
    }
    await mutation.run(async () => {
      const value = await post(`/api/apps/${app.id}/approvals`, {
        action: `git:${action}`,
        reason: `${action} ${branch || message || '현재 브랜치'}`,
        parameters: ['branch', 'checkout'].includes(action) ? { branch: branch.trim() } : action === 'commit' ? { message: message.trim() } : {}
      });
      setTarget(payload); setApproval(value);
    }, 'Git 작업 승인 요청이 생성되었습니다. 대상과 변경 영향을 확인하세요.');
  }

  async function execute() {
    if (!owned || !approval || !target) return;
    await mutation.run(async () => {
      await post(`/api/apps/${app.id}/approvals/${approval.id}/approve`, { confirmed: true });
      setApproval(null); setTarget(null);
      await runGit(target, approval.id);
    }, '승인된 Git 작업이 완료되었습니다.');
  }

  return <>
    <SectionHead eyebrow="SOURCE CONTROL" title="Git" description="등록 경로의 독립 저장소 범위를 확인한 뒤 Git 이력과 작업을 제공합니다.">
      <button className="button" onClick={state.refresh}><RefreshCw size={14} />새로고침</button>
    </SectionHead>
    <ErrorBox error={state.error || mutation.error} retry={state.refresh} permissionHint={false} title="Git 요청을 완료하지 못했습니다" />
    {owned && <Success message={mutation.success} />}
    {state.loading && !data ? <Loading label="등록 경로의 Git 저장소 범위 확인 중…" /> : !owned ? <section className="panel">
      <div className="panel-heading"><h3>독립 Git 저장소를 확인할 수 없습니다</h3><Badge value={unavailable ? 'blocked' : 'unknown'} /></div>
      <div className="notice" role="status"><div>
        <strong>등록 경로의 Git 범위를 보호하고 있습니다.</strong>
        <p>상위 저장소나 공유 Git 메타데이터는 프로젝트 권한을 켜도 사용할 수 없습니다. 등록한 디렉터리와 독립 저장소의 범위가 일치하는지 확인하세요.</p>
        <p>Git 조회와 변경 작업은 중지되며 프로젝트 파일 조회는 계속 사용할 수 있습니다.</p>
      </div></div>
      {unavailable && <div className="notice danger"><div><strong>백엔드 확인 결과</strong><p>{boundaryReason}</p></div></div>}
      {!unavailable && <p className="form-note">Git 상태를 확인하지 못했습니다. 조회 실패를 변경사항이 없는 정상 저장소로 표시하지 않습니다.</p>}
      <div className="actions"><button className="button" disabled>Git 작업 사용 불가</button><Link className="button" href={`/apps/${app.id}/code`}>프로젝트 파일 조회<ArrowUpRight size={14} /></Link></div>
    </section> : <>
      <div className="git-summary"><GitBranch size={19} /><strong className="mono">{data?.branch || '브랜치 미확인'}</strong><Badge value={Array.isArray(data?.changed_files) ? `${data.changed_files.length} changed files` : 'unknown'} /><span className="muted">독립 저장소의 실제 Git 관측값</span></div>
      {data?.conflicts?.length > 0 && <div className="notice danger"><strong>병합 충돌이 있습니다.</strong><JsonView value={data?.conflicts} /></div>}
      <div className="git-layout">
        <section className="panel"><div className="panel-heading"><h3>변경 파일 / Status</h3></div><JsonView value={data?.status || '변경사항 없음'} /><div className="panel-heading divider-top"><h3>Remotes</h3></div><JsonView value={data?.remotes?.length ? data.remotes : '원격 저장소 없음'} /></section>
        <section className="panel"><div className="panel-heading"><h3>Diff</h3><span>작업 트리 및 index</span></div><pre className="git-diff">{data?.diff || '현재 비교 가능한 변경사항이 없습니다.'}</pre></section>
      </div>
      <section className="panel"><div className="panel-heading"><h3>Commit history</h3></div><JsonView value={data?.log?.length ? data.log : '커밋 기록 없음'} /></section>
      <GitReadPanels app={app} repositoryAvailable={owned} />
      <section className="panel">
        <div className="panel-heading"><h3>Git 작업</h3><Badge value={app.settings?.permissions?.git_write ? '권한 허용' : '권한 필요'} /></div>
        <form onSubmit={request} className="git-action-form">
          <label>작업<select value={action} disabled={!owned} onChange={event => { setAction(event.target.value); setApproval(null); }}><option value="commit">커밋</option><option value="branch">브랜치 생성</option><option value="checkout">브랜치 전환</option><option value="pull">Pull</option><option value="push">Push</option></select></label>
          {['branch', 'checkout'].includes(action) && <label>브랜치명<input value={branch} onChange={event => setBranch(event.target.value)} required placeholder="feature/my-change" /></label>}
          {action === 'commit' && <label>커밋 메시지<input value={message} onChange={event => setMessage(event.target.value)} required placeholder="Describe this change" /></label>}
          <button className="button" disabled={!owned || mutation.busy || !app.settings?.permissions?.git_write}>{needsApproval ? '승인 요청' : 'Git 작업 실행'}</button>
        </form>
        <p className="form-note">프로젝트 권한은 Git 저장소 범위를 확장하지 않습니다. 커밋은 이미 stage된 변경만 사용합니다(터미널 또는 기존 Git 도구에서 stage하세요). 강제 push, reset, clean은 제공하지 않습니다. PR 생성·병합은 미지원이며 실제 목록 조회만 제공합니다.</p>
        {approval && target && <div className="approval-box"><div><strong>승인 대기 · {approval.action}</strong><p>{text(target)}</p><small>프로젝트: {app.name} · {app.path}. 이 승인은 한 번만 사용할 수 있습니다.</small></div><button className="button primary" onClick={execute} disabled={!owned || mutation.busy}><Check size={15} />승인 및 실행</button><button className="button" onClick={() => { setApproval(null); setTarget(null); }} disabled={mutation.busy}>닫기</button></div>}
      </section>
    </>}
    {result && <section className="panel"><div className="panel-heading"><h3>최근 Git 실행 결과</h3><Badge value={result.status} /></div><div className="job-facts"><span>작업 <b>{result.action}</b></span><span>종료코드 <b>{result.exit_code ?? '미확인'}</b></span></div><pre className="console-output small-console">{result.output || '명령 출력이 없습니다.'}</pre></section>}
  </>;
}

export function Deploy({ app }: { app: Application }) {
  const state = useResource<Data[]>(`/api/apps/${app.id}/deployments`, 5000);
  const approvals = useResource<Data[]>(`/api/apps/${app.id}/approvals`, 5000);
  const [environment, setEnvironment] = useState('local'); const [buildProfile, setBuildProfile] = useState(''); const [jobId, setJobId] = useState<string | null>(null);
  const [approval, setApproval] = useState<Data | null>(null); const [rollback, setRollback] = useState<Data | null>(null);
  const mutation = useMutation(() => { state.refresh(); approvals.refresh(); });
  const needsApproval = !usesSensitiveOnly(app);
  async function build() { await mutation.run(async () => { const job = await post<Job>(`/api/apps/${app.id}/jobs`, { kind: 'build', ...(buildProfile ? { profile: buildProfile } : {}) }); setJobId(job.id); }, '실제 빌드 요청이 등록되었습니다.'); }
  async function applyLocal(target?: Data | null, approvalId?: string) {
    const path = target ? `/api/apps/${app.id}/deployments/${target.id}/rollback` : `/api/apps/${app.id}/deployments`;
    const outcome = await post<Data>(path, { environment: 'local', ...(approvalId ? { approval_id: approvalId } : {}) });
    state.refresh(); approvals.refresh();
    if (outcome.status === 'failed' || outcome.healthy !== true) {
      throw new Error(`로컬 ${target ? '롤백' : '배포'} 실패. ${outcome.error || '배포 프로세스의 헬스체크가 정상 응답하지 않았습니다.'}`);
    }
  }
  async function request(target?: Data) {
    if (!needsApproval) {
      await mutation.run(() => applyLocal(target), '격리된 로컬 배포 작업을 완료했습니다.');
      return;
    }
    await mutation.run(async () => {
      const item = await post(`/api/apps/${app.id}/approvals`, { action: target ? 'rollback:local' : 'deploy:local',
        reason: target ? `로컬 버전 ${target.version} 복원` : `${app.name} 로컬 정적 배포`, parameters: target ? { deployment_id: target.id } : {} });
      setApproval(item); setRollback(target || null);
    }, '격리된 로컬 환경에 대한 승인 요청이 생성되었습니다.');
  }
  async function execute() {
    if (!approval) return;
    await mutation.run(async () => {
      await post(`/api/apps/${app.id}/approvals/${approval.id}/approve`, { confirmed: true });
      setApproval(null); setRollback(null);
      await applyLocal(rollback, approval.id);
    }, '승인된 로컬 배포 작업을 완료했습니다.');
  }
  return <><SectionHead eyebrow="DELIVERY" title="Deploy" description="검증을 통과한 정적 산출물을 격리된 로컬 환경에 배포합니다."><label className="build-profile-label">빌드 프로필<select aria-label="빌드 프로필" value={buildProfile} onChange={event => setBuildProfile(event.target.value)}><option value="">일반 빌드</option><option value="docker">Docker 이미지 빌드</option></select></label><button className="button" disabled={mutation.busy || !(buildProfile === 'docker' ? app.settings?.docker_build_command?.length : app.settings?.build_command?.length)} onClick={build}><Play size={14} />빌드 실행</button></SectionHead><div className="segmented environment-tabs">{['local', 'development', 'staging', 'production'].map(env => <button key={env} className={environment === env ? 'active' : ''} onClick={() => setEnvironment(env)}>{env.charAt(0).toUpperCase() + env.slice(1)}</button>)}</div><ErrorBox error={state.error || mutation.error || approvals.error} /><Success message={mutation.success} />{environment !== 'local' ? <section className="panel"><Badge value="blocked" /><Empty title={`${environment} 배포 어댑터는 아직 지원하지 않습니다`} description="현재는 App Studio가 관리하는 격리된 로컬 정적 artifact 배포만 실행합니다. 기존 운영 서비스에는 변경을 가하지 않습니다." /></section> : <><section className="panel deploy-target"><div><div className="eyebrow">ISOLATED LOCAL ADAPTER</div><h3>{app.name} / Local</h3><p>설정된 artifact 디렉터리: <code>{app.settings?.artifact_path || 'dist'}</code></p><span className="muted">개발 프리뷰와 독립된 관리 프로세스와 포트로 실행합니다. 성공한 빌드·필수 테스트 프로필·독립 검수 증거를 확인합니다.</span></div><button className="button primary" onClick={() => request()} disabled={mutation.busy || !app.settings?.permissions?.deploy}><Rocket size={15} />{needsApproval ? '로컬 배포 승인 요청' : '로컬 배포 실행'}</button></section>{approval && <div className="approval-box"><div><strong>승인 대기 · {approval.action}</strong><p>{rollback ? `버전 ${rollback.version}으로 복원` : `${app.name}의 현재 artifact를 로컬 격리 환경에 배포`}</p><small>외부 운영 환경 변경 없음 · 프로젝트와 작업에 한정된 단일 사용 승인</small></div><button className="button primary" disabled={mutation.busy} onClick={execute}><Check size={15} />승인 및 {rollback ? '롤백' : '배포'}</button><button className="button" disabled={mutation.busy} onClick={() => setApproval(null)}>닫기</button></div>}<section className="panel"><div className="panel-heading"><h3>배포 이력</h3><span className="muted">실제 버전 · 헬스 관측</span></div>{!state.data?.length ? <Empty title="배포 이력이 없습니다" description="빌드와 검증을 마친 뒤 로컬 배포를 실행하세요." /> : <div className="deployment-list">{state.data.map(item => <div className="deployment-row" key={item.id}><div><strong className="mono">{item.version}</strong><small>{date(item.created_at)} · {item.environment}</small>{item.error && <span className="danger-text">{text(item.error)}</span>}</div><Badge value={item.status} /><div className="deployment-runtime"><Badge value={item.runtime_status || 'unknown'} prefix="현재 런타임" /><span>현재 Health {item.healthy === true ? '정상' : item.healthy === false ? '응답 실패' : '미확인'}</span><small>관측 {date(item.health_checked_at)} · PID {item.pid ?? '미확인'}</small><small>마지막 기록된 Health {item.last_known_healthy === true ? '정상' : item.last_known_healthy === false ? '실패' : '미확인'}</small></div>{safeUrl(item.url) && <a href={safeUrl(item.url)!} target="_blank" rel="noopener noreferrer" className="button small">배포 화면<ExternalLink size={13} /></a>}<button className="button small" disabled={mutation.busy || item.runtime_status !== 'running' || !app.settings?.permissions?.deploy} onClick={() => mutation.run(async () => { const result = await post<Data>(`/api/apps/${app.id}/deployments/${item.id}/stop`); if (result.runtime_status !== 'stopped') throw new Error('배포 런타임이 여전히 실행 중입니다. 실제 상태를 다시 조회하세요.'); }, '이 로컬 배포가 관리하는 런타임 중지 요청이 반영되었습니다.')}><Square size={13} />배포 런타임 중지</button><button className="button small" onClick={() => request(item)} disabled={mutation.busy || !app.settings?.permissions?.deploy}><RotateCcw size={13} />이 버전으로 롤백</button></div>)}</div>}</section><section className="panel"><div className="panel-heading"><h3>승인 기록</h3></div>{approvals.data?.length ? <div className="approval-history">{approvals.data.map(record => <div className="approval-history-row" key={record.id}><div><strong>{record.action}</strong><small>{date(record.created_at)} · {record.reason}</small>{(record.status === 'invalidated' || record.verification_invalid_reason) && <p>이전 승인은 사용할 수 없습니다. 검증을 갱신한 뒤 새 승인을 요청하세요.</p>}</div><Badge value={record.status} /></div>)}</div> : <p className="muted">기록된 승인 요청이 없습니다.</p>}</section></>}{jobId && <JobDetail app={app} jobId={jobId} />}<div className="notice">Docker 이미지 빌드는 승인된 프로젝트의 빌드 argv로 설정할 수 있습니다. Docker 런타임·원격 배포·PR 자동화의 실제 검증은 별도이며, 미지원 환경을 완료로 표시하지 않습니다.</div></>;
}
