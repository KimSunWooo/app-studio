'use client';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { useState } from 'react';
import { ArrowLeft, ArrowUpRight, Bot, Box, Code, FileText, FlaskConical, GitBranch, LayoutDashboard, Menu, Play, Rocket, Settings, Terminal, Timer, X } from 'lucide-react';
import { Application, Data, date, text } from '@/lib/api';
import { Badge, Empty, ErrorBox, GlobalHeader, JsonView, Loading, Metric, SectionHead, VerificationNotice, useResource } from './common';
import { Develop, Logs, Tests, Usage, Agents } from './jobs';
import { Preview, Git, Deploy } from './tools';
import { CodeEditor, ProjectTerminal } from './editor';
import { ProjectSettings } from './settings';

const sections = [
  { id: '', name: 'Overview', icon: LayoutDashboard, group: 'PROJECT' },
  { id: 'develop', name: 'Develop', icon: Bot, group: 'WORKSPACE' },
  { id: 'code', name: 'Code editor', icon: Code },
  { id: 'terminal', name: 'Terminal', icon: Terminal },
  { id: 'preview', name: 'Preview', icon: Play },
  { id: 'agents', name: 'Agents', icon: Box },
  { id: 'git', name: 'Git', icon: GitBranch, group: 'DELIVERY' },
  { id: 'tests', name: 'Tests & review', icon: FlaskConical },
  { id: 'deploy', name: 'Deploy', icon: Rocket },
  { id: 'logs', name: 'Logs', icon: FileText, group: 'OBSERVABILITY' },
  { id: 'usage', name: 'Usage', icon: Timer },
  { id: 'settings', name: 'Settings', icon: Settings }
];

export function Workspace() {
  const params = useParams<{ id: string; section?: string[] }>();
  const id = params.id; const section = params.section?.[0] || '';
  const appState = useResource<Application>(`/api/apps/${id}`, 7000);
  const [menu, setMenu] = useState(false);
  const app = appState.data;
  const title = sections.find(s => s.id === section)?.name || '페이지 없음';
  return <><GlobalHeader workspace /><div className="workspace-shell"><aside className={`sidebar ${menu ? 'open' : ''}`}><Link href="/apps" className="back-link"><ArrowLeft size={15} />모든 애플리케이션</Link><div className="sidebar-project"><span className="project-avatar"><Box size={22} /></span><div><strong>{app?.name || '프로젝트'}</strong><small title={app?.path}>{app?.kind || 'LOCAL PROJECT'}</small></div><button className="icon-button mobile-only" aria-label="메뉴 닫기" onClick={() => setMenu(false)}><X size={18} /></button></div><nav aria-label="프로젝트 메뉴">{sections.map(item => <div key={item.id}>{item.group && <div className="nav-group">{item.group}</div>}<Link href={`/apps/${id}${item.id ? `/${item.id}` : ''}`} className={section === item.id ? 'active' : ''} aria-current={section === item.id ? 'page' : undefined} onClick={() => setMenu(false)}><item.icon size={17} strokeWidth={1.6} />{item.name}{item.id === 'develop' && app?.active_job && <span className="nav-dot" />}</Link></div>)}</nav><div className="sidebar-bottom"><span className="connection-dot" /><div><strong>Local workspace</strong><small>프로젝트별 독립 실행</small></div></div></aside><div className="workspace-main"><div className="workspace-breadcrumb"><button className="icon-button mobile-only" onClick={() => setMenu(!menu)} aria-label="프로젝트 메뉴 열기"><Menu size={20} /></button><Link href="/apps">Applications</Link><span>/</span><strong>{app?.name || '불러오는 중'}</strong><span>/</span><span>{title}</span><div className="breadcrumb-right"><GitBranch size={14} /><span>{app?.branch || '브랜치 미확인'}</span></div></div><main className="workspace-content"><ErrorBox error={appState.error} retry={appState.refresh} />{!app && appState.loading ? <Loading /> : app ? <><div className="project-context"><span title={app.path} className="mono">{app.path}</span><div><Badge value={app.development_status} prefix="개발" /><Badge value={app.operations_status} prefix="운영" /></div></div>{app.verification_notice && <VerificationNotice appId={app.id} />}{section === '' || section === 'overview' ? <Overview app={app} /> : section === 'develop' ? <Develop app={app} /> : section === 'code' ? <CodeEditor app={app} /> : section === 'terminal' ? <ProjectTerminal app={app} /> : section === 'preview' ? <Preview app={app} /> : section === 'agents' ? <Agents app={app} /> : section === 'git' ? <Git app={app} /> : section === 'tests' ? <Tests app={app} /> : section === 'deploy' ? <Deploy app={app} /> : section === 'logs' ? <Logs app={app} /> : section === 'usage' ? <Usage app={app} /> : section === 'settings' ? <ProjectSettings app={app} onSaved={appState.refresh} /> : <Empty title="페이지를 찾을 수 없습니다" description="프로젝트 메뉴에서 작업 화면을 선택하세요." />}</> : null}</main></div></div></>;
}

function Overview({ app }: { app: Application }) {
  const { data, loading, error, refresh } = useResource<Data>(`/api/apps/${app.id}/overview`, 10000);
  if (loading && !data) return <Loading />;
  const roadmap = data?.roadmap;
  const percent = typeof data?.progress === 'number' ? data.progress : typeof app.progress === 'number' ? app.progress : null;
  const recent = Array.isArray(data?.recent_jobs) ? data.recent_jobs : [];
  const commits = Array.isArray(data?.git?.log) ? data.git.log : [];
  return <><SectionHead eyebrow="PROJECT OVERVIEW" title={app.name} description={app.description || '프로젝트의 현재 상태와 다음 작업을 확인하세요.'}><Link className="button primary" href={`/apps/${app.id}/develop`}>개발 작업 시작<ArrowUpRight size={16} /></Link></SectionHead><ErrorBox error={error} retry={refresh} /><div className="overview-grid"><div className="overview-primary"><section className="panel"><div className="panel-heading"><h3>개발 로드맵</h3>{percent != null && <Badge value={`${percent.toFixed(0)}%`} />}</div>{percent != null && <progress value={percent} max="100" />}{roadmap && (Array.isArray(roadmap) ? roadmap.length > 0 : true) ? <Roadmap tasks={roadmap} /> : <Empty title="로드맵 근거가 없습니다" description="프로젝트 ROADMAP 또는 작업 체크리스트가 확인되면 실제 완료 상태를 표시합니다." />}</section><section className="panel"><div className="panel-heading"><h3>최근 작업</h3><Link href={`/apps/${app.id}/develop`}>모든 작업 →</Link></div>{recent.length ? <div className="rows">{recent.slice(0, 6).map((job: Data) => <Link href={`/apps/${app.id}/develop`} key={job.id} className="data-row"><span><strong>{job.kind}</strong><small>{job.prompt || job.agent || '프로젝트 작업'}</small></span><Badge value={job.status} /><time>{date(job.finished_at || job.created_at)}</time></Link>)}</div> : <Empty title="기록된 작업이 없습니다" description="실제 실행한 AI·테스트·빌드 작업이 여기에 보존됩니다." />}</section><section className="panel"><div className="panel-heading"><h3>최근 Git 커밋</h3><Link href={`/apps/${app.id}/git`}>Git 열기 →</Link></div>{commits.length ? <div className="rows">{commits.slice(0, 5).map((commit: any, index: number) => <div className="data-row" key={index}>{typeof commit === 'string' ? <span className="mono">{commit}</span> : <><code>{String(commit.hash || commit.sha || '').slice(0, 8)}</code><span>{commit.message || commit.subject}</span><small>{date(commit.time || commit.date)}</small></>}</div>)}</div> : <JsonView value={data?.git?.log || '커밋 기록 없음'} />}</section></div><aside className="overview-aside"><section className="panel"><div className="panel-heading"><h3>프로젝트 정보</h3></div><dl className="metadata"><dt>프로젝트 유형</dt><dd>{app.kind || '미확인'}</dd><dt>기술 스택</dt><dd>{app.stack?.join(' · ') || '미확인'}</dd><dt>현재 브랜치</dt><dd className="mono">{app.branch || '미확인'}</dd><dt>최근 작업</dt><dd>{date(app.updated_at)}</dd><dt>최근 배포</dt><dd>{date(app.last_deployed_at)}</dd><dt>현재 실행</dt><dd>{app.active_job ? <Badge value="running" /> : '없음'}</dd></dl></section><section className="panel"><div className="panel-heading"><h3>다음 작업</h3></div>{data?.next_tasks?.length ? <Roadmap tasks={data.next_tasks} /> : <p className="muted">문서에서 확인된 다음 작업이 없습니다.</p>}</section><section className="panel"><div className="panel-heading"><h3>정책 및 상태 문서</h3></div><ProjectDocuments documents={data?.documents} /></section><Link className="workspace-tip" href={`/apps/${app.id}/settings`}><Settings size={18} /><div><strong>실행 환경을 준비하세요</strong><p>명령과 권한을 확인한 후 실제 개발 작업을 실행할 수 있습니다.</p></div><ArrowUpRight size={17} /></Link></aside></div></>;
}

function Roadmap({ tasks }: { tasks: any }) {
  if (!Array.isArray(tasks)) return <JsonView value={tasks} />;
  return <div className="roadmap-list">{tasks.map((task: Data, index: number) => <div className={`roadmap-item ${task.completed ? 'complete' : ''}`} key={`${task.source}-${index}`}><span className="roadmap-check" aria-label={task.completed ? '완료' : '미완료'}>{task.completed ? '✓' : ''}</span><div><strong>{task.title || text(task)}</strong><small>{task.source || '로드맵 근거 미확인'}</small></div><Badge value={task.completed ? '완료' : '미완료'} /></div>)}</div>;
}

function ProjectDocuments({ documents }: { documents: any }) {
  if (!Array.isArray(documents)) return <JsonView value={documents || '기록 없음'} />;
  return documents.length ? <div>{documents.map((document: Data, index: number) => <details key={index}><summary className="document-title"><FileText size={13} />{document.path}</summary><pre className="document-content">{document.content}</pre></details>)}</div> : <p className="muted">기록된 상태 문서가 없습니다.</p>;
}
