export type Data = Record<string, any>;
export type Application = Data & { id: string; name: string; path: string; description: string; stack: string[]; settings: Data };
export type JobResponseMessage = { text: string; agent: string | null; phase: string | null };
export type JobResponse = {
  status: string;
  phase: string | null;
  agents: string[];
  messages: JobResponseMessage[];
  changed_count: number;
  test_status: string;
  review_status: string;
  error_summary: string | null;
  next_action: string;
  needs_approval: boolean;
};
export type Job = Data & {
  id: string; kind: string; status: string; created_at: string; output?: string; user_response?: JobResponse;
  attachments?: { name: string; media_type: string; size_bytes: number }[];
  recovery?: { job_id: string; finished_at: string; source: 'retry' | 'linked' } | null;
};
export class ApiError extends Error { constructor(public status: number, message: string) { super(message); } }
export async function api<T = Data>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, { ...options, credentials: 'include', cache: 'no-store', headers: { ...(options?.body instanceof Blob ? {} : { 'Content-Type': 'application/json' }), ...options?.headers } });
  if (response.status === 401 && !path.includes('/auth/')) window.dispatchEvent(new Event('studio:unauthorized'));
  if (!response.ok) {
    let detail = response.statusText;
    try { const body = await response.json(); detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail || body); } catch { /* non-json gateway failure */ }
    throw new ApiError(response.status, detail);
  }
  return response.status === 204 ? ({} as T) : response.json();
}
export function post<T = Data>(path: string, body: Data = {}) { return api<T>(path, { method: 'POST', body: JSON.stringify(body) }); }
export function patch<T = Data>(path: string, body: Data) { return api<T>(path, { method: 'PATCH', body: JSON.stringify(body) }); }
export function text(value: any): string { return value == null || value === '' ? '미확인' : typeof value === 'string' ? value : typeof value === 'object' ? JSON.stringify(value, null, 2) : String(value); }
export function date(value: any): string { if (!value) return '기록 없음'; const d = new Date(value); return Number.isNaN(d.getTime()) ? String(value) : d.toLocaleString('ko-KR', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }); }
export function duration(value: any) { return typeof value === 'number' && Number.isFinite(value) ? `${value.toFixed(1)}초` : '미확인'; }
export function bytes(value: any) { return typeof value === 'number' ? `${(value / 1024 ** 3).toFixed(1)} GB` : '미확인'; }
export function active(job: Job) { return ['queued', 'running'].includes(job.status); }
