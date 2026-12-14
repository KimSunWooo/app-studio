'use client';
import dynamic from 'next/dynamic';
import Link from 'next/link';
import { useEffect, useRef, useState } from 'react';
import { ArrowUpRight, ChevronDown, ChevronRight, File, Folder, Play, RefreshCw, Save, Search, Square, Terminal } from 'lucide-react';
import { Application, api, Data, date, text } from '@/lib/api';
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
    if (mutation.busy) return;
    if (!force && dirty && !window.confirm('저장하지 않은 편집 내용이 있습니다. 다른 파일을 열까요?')) return;
    setOpening(true); setFileError(null); mutation.clear();
    try { const result = await api<Data>(`/api/apps/${app.id}/file?path=${encodeURIComponent(path)}`); setFile(result); setContent(result.content); setTab('code'); }
    catch (e) { setFileError(e as Error); } finally { setOpening(false); }
  }
  async function save() { if (!file) return; await mutation.run(async () => { const result = await api<Data>(`/api/apps/${app.id}/file`, { method: 'PUT', body: JSON.stringify({ path: file.path, content, etag: file.etag }) }); setFile(result); setContent(result.content); }, '파일이 저장되었습니다.'); }
  async function restore(version: FileVersion) {
    if (!file || readonly || dirty || opening || mutation.busy) return false;
    return mutation.run(async () => {
      const result = await api<Data>(`/api/apps/${app.id}/file/restore`, {
        method: 'POST', body: JSON.stringify({ path: file.path, etag: file.etag, version_id: version.id, confirmed: true }),
      });
      setFile(result); setContent(result.content);
    }, '선택한 버전을 복원했습니다.');
  }
  useEffect(() => { const before = (e: BeforeUnloadEvent) => { if (dirty) { e.preventDefault(); } }; window.addEventListener('beforeunload', before); return () => window.removeEventListener('beforeunload', before); }, [dirty]);
  useEffect(() => { const path = new URLSearchParams(window.location.search).get('file'); if (path) void open(path, true); }, [app.id]);
  return <><SectionHead eyebrow="PROJECT FILES" title="Code editor" description="등록한 프로젝트 내부의 파일을 읽고, 충돌을 확인하며 편집합니다."><Link href={`/apps/${app.id}/git`} className="button">Git 변경사항<ArrowUpRight size={15} /></Link></SectionHead><ErrorBox error={fileError || mutation.error} /><Success message={mutation.success} />{app.active_job && <div className="notice">현재 AI 또는 변경 작업이 실행 중입니다. 파일 저장은 작업 잠금이 해제된 후 가능합니다.</div>}<div className="code-workbench"><aside className="file-explorer"><div className="explorer-heading">EXPLORER <span>{app.name}</span></div><label className="file-search"><Search size={15} /><input value={query} onChange={e => setQuery(e.target.value)} placeholder="프로젝트 코드 검색" aria-label="코드 검색" /></label>{query ? <><ErrorBox error={search.error} />{search.loading ? <Loading label="코드 검색 중…" /> : search.data?.length ? search.data.map((hit, index) => <button className="search-hit" key={`${hit.path}-${hit.line}-${index}`} onClick={() => open(hit.path)}><strong>{hit.path}:{hit.line}</strong><span>{hit.text}</span></button>) : <p className="muted padded">검색 결과가 없습니다.</p>}</> : <FileTree appId={app.id} path="" selected={file?.path} onOpen={open} />}</aside><section className="file-editor"><div className="editor-toolbar"><div className="editor-tabs"><button className={tab === 'code' ? 'active' : ''} onClick={() => setTab('code')}>파일{dirty ? ' ●' : ''}</button><button className={tab === 'diff' ? 'active' : ''} onClick={() => setTab('diff')}>Git Diff</button></div><div className="actions">{file && <><span className="badge">{readonly ? '읽기 전용' : '편집 가능'}</span><button className="icon-button" aria-label="파일 다시 불러오기" onClick={() => open(file.path)}><RefreshCw size={15} /></button><button className="button small primary" onClick={save} disabled={readonly || !dirty || mutation.busy}><Save size={14} />저장</button></>}</div></div>{tab === 'diff' ? <div className="editor-diff"><ErrorBox error={git.error} /><pre>{git.data?.diff || 'Git 변경사항이 없습니다.'}</pre></div> : opening ? <Loading label="파일 조회 중…" /> : file ? <><div className="file-path"><code>{file.path}</code><Link href={`/apps/${app.id}/develop?file=${encodeURIComponent(file.path)}`}>이 파일로 AI 작업 요청<ArrowUpRight size={13} /></Link></div><div className="monaco-container">{plain ? <textarea className="plain-editor" aria-label="파일 내용" spellCheck={false} value={content} onChange={e => setContent(e.target.value)} readOnly={readonly || mutation.busy} /> : <LocalMonaco value={content} language={language} readOnly={readonly || mutation.busy} onChange={setContent} />}</div><div className="editor-status"><span>{language} · UTF-8 · {content.split('\n').length} lines</span><button onClick={() => setPlain(!plain)}>{plain ? 'Monaco 편집기 사용' : '텍스트 편집기로 전환'}</button><span>{dirty ? '저장하지 않은 변경사항' : '서버 파일과 동일'}</span></div><FileVersionPanel key={file.path} appId={app.id} path={file.path} etag={file.etag} disabled={readonly || Boolean(dirty) || mutation.busy || opening} onRestore={restore} /></> : <Empty title="파일을 선택하세요" description="왼쪽 디렉터리에서 파일을 열거나 프로젝트 전체 코드를 검색하세요." />}</section></div><p className="form-note">심볼릭 링크와 비밀 파일은 접근할 수 없습니다. 저장 시 ETag로 외부 변경을 확인하며, 충돌 시 현재 편집 내용을 유지합니다. 웹 편집기의 이전 버전은 파일 아래에서, Git 기록은 Git 화면에서 확인할 수 있습니다.</p></>;
}

type FileVersion = { id: number; path: string; etag: string; created_at: string; size_bytes: number };

function FileVersionPanel({ appId, path, etag, disabled, onRestore }: {
  appId: string; path: string; etag: string; disabled: boolean; onRestore: (version: FileVersion) => Promise<boolean>;
}) {
  const [expanded, setExpanded] = useState(false);
  const [selection, setSelection] = useState<{ id: number; etag: string } | null>(null);
  const summary = useRef<HTMLElement>(null);
  const params = `path=${encodeURIComponent(path)}`;
  const versions = useResource<FileVersion[]>(expanded ? `/api/apps/${appId}/file/versions?${params}` : null);
  const selected = selection?.etag === etag ? versions.data?.find(v => v.id === selection.id) : undefined;
  const preview = useResource<{ id: number; content: string }>(expanded && selected ? `/api/apps/${appId}/file/versions/${selected.id}?${params}` : null);
  const refreshVersions = versions.refresh;
  useEffect(() => { refreshVersions(); }, [etag, refreshVersions]);
  async function confirmRestore() {
    if (!selected || preview.data?.id !== selected.id || disabled) return;
    if (!window.confirm(`${path}\n${date(selected.created_at)} 버전으로 현재 파일을 바꿀까요? 현재 내용은 파일 버전에 보관됩니다.`)) return;
    if (await onRestore(selected)) {
      setSelection(null);
      refreshVersions();
      summary.current?.focus();
    }
  }
  return <details onToggle={event => setExpanded(event.currentTarget.open)}>
    <summary ref={summary}>파일 버전 복원</summary>
    <div className="padded">
      <p className="muted">웹 편집기에서 저장하기 직전의 내용을 보관합니다. 파일별 최대 10개이며, 프로젝트 한도를 넘으면 오래된 버전부터 정리합니다.</p>
      <ErrorBox error={versions.error} retry={refreshVersions} />
      {versions.loading && <Loading label="파일 버전을 조회하는 중…" />}
      {versions.data && !versions.data.length && <p>보관된 버전이 없습니다.</p>}
      <ul>
        {versions.data?.map(version => <li key={version.id}>
          <button type="button" className="button small" aria-pressed={selected?.id === version.id}
            onClick={() => setSelection({ id: version.id, etag })}>
            버전 {version.id} · {date(version.created_at)} · {version.size_bytes} B
          </button>
        </li>)}
      </ul>
      {selected && <section aria-label="선택한 파일 버전">
        <ErrorBox error={preview.error} retry={preview.refresh} />
        {preview.loading && <Loading label="선택한 버전을 불러오는 중…" />}
        {preview.data?.id === selected.id && <>
          <label>버전 {selected.id} 내용
            <textarea aria-label={`버전 ${selected.id} 내용`} readOnly value={preview.data.content} rows={8} style={{ width: '100%' }} />
          </label>
          <button type="button" className="button small" onClick={confirmRestore} disabled={disabled || Boolean(preview.error) || Boolean(versions.error)}>선택한 버전 복원</button>
          {disabled && <p>파일을 수정할 권한과 저장된 편집 상태가 있어야 복원할 수 있습니다.</p>}
        </>}
      </section>}
    </div>
  </details>;
}

function FileTree({ appId, path, selected, onOpen }: { appId: string; path: string; selected?: string; onOpen: (path: string) => void }) {
  const state = useResource<Data[]>(`/api/apps/${appId}/files?path=${encodeURIComponent(path)}`);
  const [expanded, setExpanded] = useState<string[]>([]);
  return <div className="file-tree"><ErrorBox error={state.error} />{state.loading ? <span className="muted padded">불러오는 중…</span> : state.data?.map(node => { const directory = node.type === 'directory'; const open = expanded.includes(node.path); return <div key={node.path}><button className={`tree-node ${node.path === selected ? 'selected' : ''}`} onClick={() => directory ? setExpanded(current => current.includes(node.path) ? current.filter(p => p !== node.path) : [...current, node.path]) : onOpen(node.path)} aria-expanded={directory ? open : undefined}>{directory ? open ? <ChevronDown size={13} /> : <ChevronRight size={13} /> : <span className="tree-indent" />}{directory ? <Folder size={14} /> : <File size={14} />}<span>{node.name}</span></button>{directory && open && <div className="tree-children"><FileTree appId={appId} path={node.path} selected={selected} onOpen={onOpen} /></div>}</div>; })}</div>;
}

export function ProjectTerminal({ app }: { app: Application }) {
  const container = useRef<HTMLDivElement>(null);
  const socket = useRef<WebSocket | null>(null);
  const [connection, setConnection] = useState<{ resume: boolean } | null>(null);
  const [connecting, setConnecting] = useState(false);
  const [connected, setConnected] = useState(false);
  const [canResume, setCanResume] = useState(false);
  const [stopping, setStopping] = useState(false);
  const [message, setMessage] = useState('연결 대기');
  const [error, setError] = useState<Error | null>(null);
  const permitted = !app.archived && app.settings?.permissions?.terminal && app.settings?.permissions?.execute;

  useEffect(() => {
    if (!connection || !container.current) return;
    let disposed = false;
    let opened = false;
    let terminal: import('@xterm/xterm').Terminal | undefined;
    let observer: ResizeObserver | undefined;
    let ws: WebSocket | undefined;

    (async () => {
      const [{ Terminal: XTerm }, { FitAddon }, runtime] = await Promise.all([
        import('@xterm/xterm'), import('@xterm/addon-fit'), api<{ backend_port: number }>('/api/runtime'),
      ]);
      if (disposed || !container.current) return;
      if (!Number.isInteger(runtime.backend_port) || runtime.backend_port < 1 || runtime.backend_port > 65535) {
        throw new Error('백엔드 터미널 포트를 확인할 수 없습니다.');
      }
      const fit = new FitAddon();
      terminal = new XTerm({ cursorBlink: true, fontSize: 13, fontFamily: 'ui-monospace, SFMono-Regular, Consolas, monospace', theme: { background: '#131a16', foreground: '#dce6df', cursor: '#bcebd3' }, scrollback: 3000 });
      terminal.loadAddon(fit);
      terminal.open(container.current);
      const protocol = window.location.protocol === 'https:' ? 'wss' : 'ws';
      const resume = connection.resume ? '?resume=true' : '';
      const url = `${protocol}://${window.location.hostname}:${runtime.backend_port}/api/apps/${encodeURIComponent(app.id)}/terminal${resume}`;
      const channel = new WebSocket(url);
      ws = channel;
      socket.current = channel;
      const resize = () => {
        fit.fit();
        if (terminal && channel.readyState === WebSocket.OPEN) {
          channel.send(JSON.stringify({ type: 'resize', cols: terminal.cols, rows: terminal.rows }));
        }
      };
      channel.onopen = () => {
        if (disposed) return;
        opened = true;
        setConnecting(false);
        setConnected(true);
        setCanResume(false);
        setMessage('프로젝트 터미널 연결됨');
        resize();
        terminal?.focus();
      };
      channel.onmessage = event => {
        if (!disposed && typeof event.data === 'string') terminal?.write(event.data);
      };
      channel.onerror = () => {
        if (!disposed && !opened) setError(new Error(connection.resume
          ? '이전 세션에 다시 연결할 수 없습니다. 다른 화면에 연결되어 있거나 재접속 시간이 지났을 수 있습니다.'
          : '터미널에 연결할 수 없습니다. 인증, 프로젝트 실행 권한, 격리 설정을 확인하세요.'));
      };
      channel.onclose = event => {
        if (disposed) return;
        const interrupted = opened && event.code !== 1000;
        setConnected(false);
        setConnecting(false);
        setCanResume(interrupted);
        setMessage(interrupted ? '연결 끊김 · 15초 이내 재접속' : '세션 종료');
      };
      terminal.onData(data => {
        if (channel.readyState === WebSocket.OPEN) channel.send(JSON.stringify({ type: 'input', data }));
      });
      observer = new ResizeObserver(resize);
      observer.observe(container.current);
    })().catch((problem: Error) => {
      if (!disposed) {
        setError(problem);
        setConnecting(false);
        setMessage('연결 실패');
      }
    });

    return () => {
      disposed = true;
      observer?.disconnect();
      ws?.close();
      if (socket.current === ws) socket.current = null;
      terminal?.dispose();
    };
  }, [app.id, connection]);

  function connect(resume: boolean) {
    setError(null);
    setConnecting(true);
    setMessage(resume ? '기존 터미널에 재접속 중…' : '터미널에 연결 중…');
    setConnection({ resume });
  }

  async function terminate() {
    setStopping(true);
    setError(null);
    try {
      await api(`/api/apps/${app.id}/terminal`, { method: 'DELETE' });
      socket.current?.close();
      setConnecting(false);
      setConnected(false);
      setCanResume(false);
      setMessage('세션 종료');
    } catch (problem) {
      setError(problem as Error);
    } finally {
      setStopping(false);
    }
  }

  return <>
    <SectionHead eyebrow="PROJECT EXECUTION" title="Terminal" description="프로젝트 루트에서 대화형 터미널을 실행합니다.">
      <button className="button" onClick={terminate} disabled={stopping || (!connected && !canResume)}><Square size={14} />세션 종료</button>
      {canResume && <button className="button" onClick={() => connect(true)} disabled={!permitted || connecting || stopping}>기존 세션 재접속</button>}
      <button className="button primary" onClick={() => connect(false)} disabled={!permitted || connected || connecting || stopping}>
        <Play size={14} />{connecting ? '연결 중…' : '터미널 연결'}
      </button>
    </SectionHead>
    <div className="notice"><Terminal size={18} /><div>
      <strong>명령 실행에는 터미널 및 실행 권한이 필요합니다.</strong>
      <p>격리 정책 {app.settings?.isolation === 'trusted' ? '신뢰한 로컬 실행 · OS 파일 격리 없음' : '프로젝트 쓰기 범위 제한 · bubblewrap'}. 연결이 끊기면 같은 로그인에서 15초 안에 재접속할 수 있습니다. 세션 종료를 누르면 셸을 즉시 정리합니다.</p>
      {!permitted && <Link href={`/apps/${app.id}/settings`}>Settings에서 실행 권한 확인 →</Link>}
    </div></div>
    <ErrorBox error={error} />
    <section className="terminal-panel">
      <div className="terminal-heading"><span className="mono">{app.path}</span><span role="status" className={`stream-state ${connected ? 'connected' : ''}`}><i />{message}</span></div>
      <div className="terminal-container" ref={container}>{!connection && <div className="terminal-placeholder"><Terminal size={30} /><p>프로젝트 터미널에 연결할 준비가 되었습니다.</p></div>}</div>
    </section>
  </>;
}
