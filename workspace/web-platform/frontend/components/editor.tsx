'use client';
import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import { ArrowUpRight, ChevronDown, ChevronRight, File, Folder, Play, RefreshCw, Save, Search, Square, Terminal } from 'lucide-react';
import { Application, api, Data, text } from '@/lib/api';
import { Badge, Empty, ErrorBox, JsonView, Loading, SectionHead, Success, useMutation, useResource } from './common';
import '@xterm/xterm/css/xterm.css';
const LocalMonaco = dynamic(() => import('./monaco'), { ssr: false });

export function CodeEditor({ app }: { app: Application }) {
  const [file, setFile] = useState<Data | null>(null); const [content, setContent] = useState('');
  const [fileError, setFileError] = useState<Error | null>(null); const [opening, setOpening] = useState(false);
  const [query, setQuery] = useState(''); const [plain, setPlain] = useState(false); const [tab, setTab] = useState('code');
  const search = useResource<Data[]>(query.trim() ? `/api/apps/${app.id}/search?q=${encodeURIComponent(query)}` : null);
  const git = useResource<Data>(tab === 'diff' ? `/api/apps/${app.id}/git` : null);
  const mutation = useMutation();
  const dirty = file && content !== file.content; const readonly = !app.settings?.permissions?.edit || Boolean(file?.readonly) || Boolean(app.active_job);
  const language = file ? ({ ts: 'typescript', tsx: 'typescript', js: 'javascript', jsx: 'javascript', py: 'python', json: 'json', md: 'markdown', html: 'html', css: 'css', yml: 'yaml', yaml: 'yaml', sh: 'shell', toml: 'ini', sql: 'sql', java: 'java', rs: 'rust', go: 'go' } as Record<string, string>)[String(file.path).split('.').pop() || ''] || 'plaintext' : 'plaintext';
  async function open(path: string, force = false) {
    if (!force && dirty && !window.confirm('저장하지 않은 편집 내용이 있습니다. 다른 파일을 열까요?')) return;
    setOpening(true); setFileError(null); mutation.clear();
    try { const result = await api<Data>(`/api/apps/${app.id}/file?path=${encodeURIComponent(path)}`); setFile(result); setContent(result.content); setTab('code'); }
    catch (e) { setFileError(e as Error); } finally { setOpening(false); }
  }
  async function save() { if (!file) return; await mutation.run(async () => { const result = await api<Data>(`/api/apps/${app.id}/file`, { method: 'PUT', body: JSON.stringify({ path: file.path, content, etag: file.etag }) }); setFile(result); setContent(result.content); }, '파일이 저장되었습니다.'); }
  useEffect(() => { const before = (e: BeforeUnloadEvent) => { if (dirty) { e.preventDefault(); } }; window.addEventListener('beforeunload', before); return () => window.removeEventListener('beforeunload', before); }, [dirty]);
  useEffect(() => { const path = new URLSearchParams(window.location.search).get('file'); if (path) void open(path, true); }, [app.id]);
  return <><SectionHead eyebrow="PROJECT FILES" title="Code editor" description="등록한 프로젝트 내부의 파일을 읽고, 충돌을 확인하며 편집합니다."><Link href={`/apps/${app.id}/git`} className="button">Git 변경사항<ArrowUpRight size={15} /></Link></SectionHead><ErrorBox error={fileError || mutation.error} /><Success message={mutation.success} />{app.active_job && <div className="notice">현재 AI 또는 변경 작업이 실행 중입니다. 파일 저장은 작업 잠금이 해제된 후 가능합니다.</div>}<div className="code-workbench"><aside className="file-explorer"><div className="explorer-heading">EXPLORER <span>{app.name}</span></div><label className="file-search"><Search size={15} /><input value={query} onChange={e => setQuery(e.target.value)} placeholder="프로젝트 코드 검색" aria-label="코드 검색" /></label>{query ? <><ErrorBox error={search.error} />{search.loading ? <Loading label="코드 검색 중…" /> : search.data?.length ? search.data.map((hit, index) => <button className="search-hit" key={`${hit.path}-${hit.line}-${index}`} onClick={() => open(hit.path)}><strong>{hit.path}:{hit.line}</strong><span>{hit.text}</span></button>) : <p className="muted padded">검색 결과가 없습니다.</p>}</> : <FileTree appId={app.id} path="" selected={file?.path} onOpen={open} />}</aside><section className="file-editor"><div className="editor-toolbar"><div className="editor-tabs"><button className={tab === 'code' ? 'active' : ''} onClick={() => setTab('code')}>파일{dirty ? ' ●' : ''}</button><button className={tab === 'diff' ? 'active' : ''} onClick={() => setTab('diff')}>Git Diff</button></div><div className="actions">{file && <><span className="badge">{readonly ? '읽기 전용' : '편집 가능'}</span><button className="icon-button" aria-label="파일 다시 불러오기" onClick={() => open(file.path)}><RefreshCw size={15} /></button><button className="button small primary" onClick={save} disabled={readonly || !dirty || mutation.busy}><Save size={14} />저장</button></>}</div></div>{tab === 'diff' ? <div className="editor-diff"><ErrorBox error={git.error} /><pre>{git.data?.diff || 'Git 변경사항이 없습니다.'}</pre></div> : opening ? <Loading label="파일 조회 중…" /> : file ? <><div className="file-path"><code>{file.path}</code><Link href={`/apps/${app.id}/develop?file=${encodeURIComponent(file.path)}`}>이 파일로 AI 작업 요청<ArrowUpRight size={13} /></Link></div><div className="monaco-container">{plain ? <textarea className="plain-editor" aria-label="파일 내용" spellCheck={false} value={content} onChange={e => setContent(e.target.value)} readOnly={readonly} /> : <LocalMonaco value={content} language={language} readOnly={readonly} onChange={setContent} />}</div><div className="editor-status"><span>{language} · UTF-8 · {content.split('\n').length} lines</span><button onClick={() => setPlain(!plain)}>{plain ? 'Monaco 편집기 사용' : '텍스트 편집기로 전환'}</button><span>{dirty ? '저장하지 않은 변경사항' : '서버 파일과 동일'}</span></div></> : <Empty title="파일을 선택하세요" description="왼쪽 디렉터리에서 파일을 열거나 프로젝트 전체 코드를 검색하세요." />}</section></div><p className="form-note">심볼릭 링크와 비밀 파일은 접근할 수 없습니다. 저장 시 ETag로 외부 변경을 확인하며, 충돌 시 현재 편집 내용을 유지합니다. 변경 이력은 Git 화면에서 확인하세요.</p></>;
}

function FileTree({ appId, path, selected, onOpen }: { appId: string; path: string; selected?: string; onOpen: (path: string) => void }) {
  const state = useResource<Data[]>(`/api/apps/${appId}/files?path=${encodeURIComponent(path)}`);
  const [expanded, setExpanded] = useState<string[]>([]);
  return <div className="file-tree"><ErrorBox error={state.error} />{state.loading ? <span className="muted padded">불러오는 중…</span> : state.data?.map(node => { const directory = node.type === 'directory'; const open = expanded.includes(node.path); return <div key={node.path}><button className={`tree-node ${node.path === selected ? 'selected' : ''}`} onClick={() => directory ? setExpanded(current => current.includes(node.path) ? current.filter(p => p !== node.path) : [...current, node.path]) : onOpen(node.path)} aria-expanded={directory ? open : undefined}>{directory ? open ? <ChevronDown size={13} /> : <ChevronRight size={13} /> : <span className="tree-indent" />}{directory ? <Folder size={14} /> : <File size={14} />}<span>{node.name}</span></button>{directory && open && <div className="tree-children"><FileTree appId={appId} path={node.path} selected={selected} onOpen={onOpen} /></div>}</div>; })}</div>;
}

export function ProjectTerminal({ app }: { app: Application }) {
  const container = useRef<HTMLDivElement>(null); const socket = useRef<WebSocket | null>(null);
  const [request, setRequest] = useState(0); const [connecting, setConnecting] = useState(false); const [connected, setConnected] = useState(false);
  const [message, setMessage] = useState('연결 대기'); const [error, setError] = useState<Error | null>(null);
  useEffect(() => {
    if (!request || !container.current) return;
    let disposed = false; let terminal: import('@xterm/xterm').Terminal | undefined; let fit: import('@xterm/addon-fit').FitAddon | undefined; let observer: ResizeObserver | undefined;
    setConnecting(true); setError(null); setMessage('인증 및 PTY 연결 중…');
    (async () => {
      const [{ Terminal: XTerm }, { FitAddon }, runtime] = await Promise.all([import('@xterm/xterm'), import('@xterm/addon-fit'), api<{ backend_port: number; frontend_origin: string }>('/api/runtime')]);
      if (!Number.isInteger(runtime.backend_port) || runtime.backend_port < 1 || runtime.backend_port > 65535) throw new Error('백엔드 터미널 포트를 확인할 수 없습니다.');
      if (disposed || !container.current) return;
      terminal = new XTerm({ cursorBlink: true, fontSize: 13, fontFamily: 'ui-monospace, SFMono-Regular, Consolas, monospace', theme: { background: '#131a16', foreground: '#dce6df', cursor: '#bcebd3' }, scrollback: 3000 }); fit = new FitAddon(); terminal.loadAddon(fit); terminal.open(container.current); fit.fit();
      const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws';
      const ws = new WebSocket(`${protocol}://${window.location.hostname}:${runtime.backend_port}/api/apps/${app.id}/terminal`); socket.current = ws;
      ws.onopen = () => { setConnecting(false); setConnected(true); setMessage('실제 프로젝트 PTY 연결됨'); fit?.fit(); ws.send(JSON.stringify({ type: 'resize', cols: terminal?.cols || 100, rows: terminal?.rows || 28 })); terminal?.focus(); };
      ws.onmessage = event => terminal?.write(typeof event.data === 'string' ? event.data : '');
      ws.onerror = () => { setError(new Error('터미널 연결이 거부되었거나 백엔드에 연결할 수 없습니다. 인증, Origin, 실행 권한 및 격리 환경을 확인하세요.')); setConnecting(false); };
      ws.onclose = event => { if (!disposed) { setConnected(false); setConnecting(false); setMessage(`터미널 종료 (code ${event.code})`); terminal?.writeln(`\r\n[PTY 연결 종료: ${event.code}]`); } };
      terminal.onData(data => { if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'input', data })); });
      observer = new ResizeObserver(() => { fit?.fit(); if (ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify({ type: 'resize', cols: terminal?.cols || 100, rows: terminal?.rows || 28 })); }); observer.observe(container.current);
    })().catch(e => { setError(e as Error); setConnecting(false); });
    return () => { disposed = true; observer?.disconnect(); socket.current?.close(); terminal?.dispose(); fit?.dispose(); setConnected(false); };
  }, [app.id, request]);
  return <><SectionHead eyebrow="PROJECT EXECUTION" title="Terminal" description="프로젝트 루트에서 실제 대화형 터미널을 실행합니다."><button className="button" onClick={() => { socket.current?.close(); setMessage('운영자가 연결을 종료했습니다.'); }} disabled={!connected}><Square size={14} />세션 종료</button><button className="button primary" onClick={() => setRequest(v => v + 1)} disabled={connected || connecting || !app.settings?.permissions?.terminal}><Play size={14} />{connecting ? '연결 중…' : '터미널 연결'}</button></SectionHead><div className="notice"><Terminal size={18} /><div><strong>명령 실행은 높은 권한의 기능입니다.</strong><p>격리 정책: {app.settings?.isolation === 'trusted' ? '신뢰한 로컬 실행 · OS 파일 격리 없음' : '프로젝트 쓰기 범위 제한 · bubblewrap'}. 연결을 종료하면 이 터미널이 관리하는 프로세스가 정리됩니다. 재접속하면 새 PTY를 생성합니다.</p>{!app.settings?.permissions?.terminal && <Link href={`/apps/${app.id}/settings`}>Settings에서 터미널 권한을 확인하세요 →</Link>}</div></div><ErrorBox error={error} /><section className="terminal-panel"><div className="terminal-heading"><span className="mono">{app.path}</span><span className={`stream-state ${connected ? 'connected' : ''}`}><i />{message}</span></div><div className="terminal-container" ref={container}>{!request && <div className="terminal-placeholder"><Terminal size={30} /><p>프로젝트 터미널에 연결할 준비가 되었습니다.</p><span>연결 버튼을 누르면 인증된 실제 세션을 시작합니다.</span></div>}</div></section></>;
}
