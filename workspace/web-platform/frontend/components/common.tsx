'use client';
import { useCallback, useEffect, useRef, useState } from 'react';
import Link from 'next/link';
import { Box, Sun, Moon, LogOut, RefreshCw, X, AlertTriangle, ArrowUpRight } from 'lucide-react';
import { api, ApiError, bytes, Data, date, post, text } from '@/lib/api';

export function useResource<T>(path: string | null, interval = 0) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [loading, setLoading] = useState(true);
  const [version, setVersion] = useState(0);
  const lastPath = useRef(path);
  const pathChanged = lastPath.current !== path;
  const refresh = useCallback(() => setVersion(v => v + 1), []);
  useEffect(() => {
    let live = true;
    if (lastPath.current !== path) { lastPath.current = path; setData(null); setError(null); setLoading(true); }
    if (!path) { setLoading(false); return; }
    const load = async () => {
      try { const value = await api<T>(path); if (live) { setData(value); setError(null); } }
      catch (e) { if (live) setError(e instanceof Error ? e : new Error(String(e))); }
      finally { if (live) setLoading(false); }
    };
    load();
    const timer = interval ? setInterval(load, interval) : undefined;
    return () => { live = false; clearInterval(timer); };
  }, [path, interval, version]);
  return { data: pathChanged ? null : data, error: pathChanged ? null : error, loading: loading || pathChanged, refresh };
}

export function useMutation(onSuccess?: () => void) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const [success, setSuccess] = useState('');
  async function run(action: () => Promise<unknown>, message = '작업이 서버에 반영되었습니다.') {
    if (busy) return false;
    setBusy(true); setError(null); setSuccess('');
    try { await action(); setSuccess(message); onSuccess?.(); return true; }
    catch (e) { setError(e instanceof Error ? e : new Error(String(e))); return false; }
    finally { setBusy(false); }
  }
  return { busy, error, success, run, clear: () => { setError(null); setSuccess(''); } };
}

export function ErrorBox({ error, retry, permissionHint = true, title }: { error: Error | null; retry?: () => void; permissionHint?: boolean; title?: string }) {
  if (!error) return null;
  const denied = error instanceof ApiError && error.status === 403;
  const conflict = error instanceof ApiError && error.status === 409;
  return <div className="notice danger" role="alert"><AlertTriangle size={18} /><div><strong>{title || (denied ? permissionHint ? '권한이 필요합니다' : '요청이 거부되었습니다' : conflict ? '변경 충돌이 감지되었습니다' : error instanceof TypeError ? '백엔드 연결 실패' : '작업을 완료하지 못했습니다')}</strong><p>{error.message}</p>{denied && permissionHint && <p>Settings에서 프로젝트 권한을 확인하세요.</p>}</div>{retry && <button className="ghost" onClick={retry}>다시 조회</button>}</div>;
}
export function Success({ message }: { message: string }) { return message ? <div className="notice success" role="status">{message}</div> : null; }
export function Loading({ label = '실제 프로젝트 정보를 불러오는 중…' }: { label?: string }) { return <div className="loading" role="status" aria-busy="true"><RefreshCw className="spin" size={18} />{label}</div>; }
export function Empty({ title, description, children }: { title: string; description: string; children?: React.ReactNode }) { return <div className="empty"><Box size={28} strokeWidth={1.3} /><h3>{title}</h3><p>{description}</p>{children}</div>; }
export function Badge({ value, prefix }: { value: any; prefix?: string }) {
  const labels: Record<string, string> = { queued: '대기', running: '실행 중', succeeded: '종료 성공', failed: '실패', cancelled: '취소', interrupted: '중단', blocked: '차단', unknown: '미확인', idle: '대기', stopped: '중지', development: '개발 중', not_deployed: '배포 기록 없음', REVERIFY_REQUIRED: '검증 갱신 필요', invalidated: '승인 무효' };
  const key = String(value);
  const label = value == null ? '미확인' : ['approval_wait', 'awaiting_approval'].includes(key.toLowerCase())
    ? '승인 대기' : labels[key] || key;
  const kind = ['succeeded', 'running', 'healthy', 'PASS', 'deployed'].includes(value) ? 'good' : ['failed', 'blocked', 'FAIL', 'error'].includes(value) ? 'bad' : '';
  return <span className={`badge ${kind}`}>{prefix && <span className="muted">{prefix} </span>}<i />{label}</span>;
}

export function VerificationNotice({ appId, job = false }: { appId: string; job?: boolean }) {
  return <div className="notice verification-update" role="status">
    <AlertTriangle size={18} />
    <div>
      <strong>{job ? '이 실행의 검증 갱신이 필요합니다' : '프로젝트 검증 갱신이 필요합니다'}</strong>
      <p>{job ? '이전 실행 결과와 사용량 기록은 그대로 보존됩니다. 이 기록을 새 배포의 검증 근거로 사용하려면 테스트·빌드·읽기 전용 검수를 다시 실행하고 새 승인을 요청하세요.' : '안전 검증 기준이 갱신되었습니다. 이전 실행 기록은 보존되며, 새 배포 전에는 테스트·빌드·읽기 전용 검수와 승인을 갱신해야 합니다.'}</p>
      <Link href={`/apps/${appId}/tests`}>테스트 및 검수 다시 실행 →</Link>
      {' · '}
      <Link href={`/apps/${appId}/deploy`}>빌드 및 새 배포 승인 →</Link>
    </div>
  </div>;
}
export function JsonView({ value }: { value: any }) { return <pre className="json-view">{text(value)}</pre>; }
export function SectionHead({ eyebrow, title, description, children }: { eyebrow?: string; title: string; description?: string; children?: React.ReactNode }) { return <div className="section-head"><div>{eyebrow && <div className="eyebrow">{eyebrow}</div>}<h2>{title}</h2>{description && <p>{description}</p>}</div><div className="actions">{children}</div></div>; }
export function Metric({ label, value, note }: { label: string; value: any; note?: string }) { return <div className="metric"><span>{label}</span><strong>{text(value)}</strong>{note && <small>{note}</small>}</div>; }

export function ThemeToggle() {
  const [dark, setDark] = useState(false);
  useEffect(() => { const selected = localStorage.getItem('studio-theme') === 'dark'; setDark(selected); document.documentElement.dataset.theme = selected ? 'dark' : 'light'; }, []);
  function toggle() { const next = !dark; setDark(next); localStorage.setItem('studio-theme', next ? 'dark' : 'light'); document.documentElement.dataset.theme = next ? 'dark' : 'light'; }
  return <button className="icon-button" onClick={toggle} aria-label={dark ? '라이트 모드' : '다크 모드'} title={dark ? '라이트 모드' : '다크 모드'}>{dark ? <Sun size={18} /> : <Moon size={18} />}</button>;
}

export function GlobalHeader({ workspace = false }: { workspace?: boolean }) {
  const { data } = useResource<Data>('/api/system', 10000);
  async function logout() { await post('/api/auth/logout'); window.dispatchEvent(new Event('studio:unauthorized')); }
  return <header className="global-header"><Link href="/apps" className="brand" aria-label="App Studio 애플리케이션 목록"><span className="brand-mark"><Box size={21} strokeWidth={1.7} /></span><strong>App Studio</strong><span className="brand-local">LOCAL</span></Link><nav className="global-nav"><Link href="/apps" className={!workspace ? 'selected' : ''}>Applications</Link><span className="header-divider" /><span className="subtle">개발에서 운영까지, 하나의 작업 공간</span></nav><div className="header-tools"><span className="live-count"><i />{data ? `${data.active_jobs ?? 0}개 작업 실행 중` : '연결 확인 중'}</span><ThemeToggle /><button className="icon-button" onClick={logout} aria-label="로그아웃" title="로그아웃"><LogOut size={17} /></button></div></header>;
}

export function SystemStrip() {
  const { data, error } = useResource<Data>('/api/system', 10000);
  return <div className="system-strip"><span><i className={`connection-dot ${error ? 'bad' : ''}`} />{error ? `백엔드 연결 끊김${data?.timestamp ? ` · 마지막 관측 ${date(data.timestamp)}` : ''}` : data ? '로컬 워크스페이스 연결됨' : '연결 확인 중'}</span><div>{data && <><span>CPU {typeof data.cpu_percent === 'number' ? `${data.cpu_percent.toFixed(0)}%` : '미확인'}</span><span>RAM {bytes(data.memory_used)} / {bytes(data.memory_total)}</span></>}<span className="mono">127.0.0.1</span></div></div>;
}

export function AuthGate({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<'loading' | 'ready' | 'login' | 'error'>('loading');
  const [token, setToken] = useState('');
  const [error, setError] = useState<Error | null>(null);
  const [busy, setBusy] = useState(false);
  const check = useCallback(async () => {
    setState('loading');
    try { await api('/api/auth/session'); setState('ready'); }
    catch (e) { if (e instanceof ApiError && e.status === 401) setState('login'); else { setError(e as Error); setState('error'); } }
  }, []);
  useEffect(() => { check(); const unauthorized = () => { setToken(''); setState('login'); }; window.addEventListener('studio:unauthorized', unauthorized); return () => window.removeEventListener('studio:unauthorized', unauthorized); }, [check]);
  async function login(event: React.FormEvent) {
    event.preventDefault(); setBusy(true); setError(null);
    try { await post('/api/auth/login', { token }); setToken(''); setState('ready'); }
    catch (e) { setError(e as Error); } finally { setBusy(false); }
  }
  if (state === 'ready') return <>{children}</>;
  return <main className="auth-page"><div className="auth-brand"><Box size={28} /><strong>App Studio</strong><span>LOCAL DEVELOPMENT PLATFORM</span></div><div className="auth-card">{state === 'loading' ? <Loading label="로컬 세션 확인 중…" /> : state === 'error' ? <><h1>백엔드에 연결할 수 없습니다</h1><p>웹 서버와 백엔드가 실행 중인지 확인한 뒤 다시 연결하세요.</p><ErrorBox error={error} retry={check} /></> : <><div className="eyebrow">YOUR LOCAL WORKSPACE</div><h1>작업 공간에 연결하세요.</h1><p>로컬 파일과 실행 환경을 보호하기 위해 운영자 인증이 필요합니다.</p><form onSubmit={login}><label>로컬 운영자 토큰<input autoFocus type="password" autoComplete="current-password" name="token" value={token} onChange={e => setToken(e.target.value)} required placeholder="admin-token 파일의 값을 입력하세요" /></label><ErrorBox error={error} /><button className="button primary full" disabled={busy}>{busy ? '확인 중…' : 'App Studio 시작'}<ArrowUpRight size={17} /></button></form><div className="auth-help"><strong>토큰 위치</strong><code>workspace/web-platform/data/admin-token</code><p>백엔드 첫 실행 시 생성됩니다. 토큰은 브라우저에 저장하지 않습니다.</p></div></>}</div><footer className="auth-footer"><span className="connection-dot" /> localhost 전용 · 프로젝트별 독립 실행</footer></main>;
}

export function Modal({ title, description, onClose, children }: { title: string; description?: string; onClose: () => void; children: React.ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null;
    const node = ref.current;
    const focusables = () => Array.from(node?.querySelectorAll<HTMLElement>('button:not([disabled]), input, textarea, select, a[href]') || []);
    focusables()[0]?.focus();
    function handle(e: KeyboardEvent) { if (e.key === 'Escape') onClose(); if (e.key === 'Tab') { const items = focusables(); const first = items[0]; const last = items[items.length - 1]; if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last?.focus(); } else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first?.focus(); } } }
    document.addEventListener('keydown', handle);
    const overflow = document.body.style.overflow; document.body.style.overflow = 'hidden';
    return () => { document.removeEventListener('keydown', handle); document.body.style.overflow = overflow; previous?.focus(); };
  }, [onClose]);
  return <div className="modal-backdrop" onMouseDown={e => { if (e.target === e.currentTarget) onClose(); }}><div className="modal" role="dialog" aria-modal="true" aria-labelledby="modal-title" ref={ref}><div className="modal-head"><div><h2 id="modal-title">{title}</h2>{description && <p>{description}</p>}</div><button className="icon-button" aria-label="대화상자 닫기" onClick={onClose}><X size={20} /></button></div>{children}</div></div>;
}
