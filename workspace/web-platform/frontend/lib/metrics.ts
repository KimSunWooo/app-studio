import { ApiError } from './api';
import { Mode } from './hierarchy';

export const GROUPS = ['project', 'agent', 'task', 'parent_task', 'phase', 'attempt_kind', 'milestone', 'mode', 'day', 'week', 'month'] as const;
export type MetricFilters = { group_by: typeof GROUPS[number]; mode: Mode | ''; agent: string; since: string; until: string };
export type Coverage = { reported: number; expected: number };
export type MetricSummary = { input_tokens: number | null; cached_input_tokens: number | null; output_tokens: number | null; reasoning_tokens: number | null; total_tokens: number | null; model_calls: number | null; cli_invocations: number | null; sessions: number | null; duration_seconds: number | null; cost: number | null; currency: string | null; known_sums?: Record<string, number | null>; coverage?: Record<string, Coverage>; usage_complete?: boolean; duplicate_usage_records_removed?: number; issues?: unknown[]; review_attempts?: number | null; final_review_result?: string | null; first_review_pass_rate?: number | null; rework_tokens?: number | null };
export type MetricGroup = MetricSummary & { key: string | null; group_by: string };
export type MetricObservation = Record<string, unknown>;
export type Metrics = { schema_version: number; rows: MetricObservation[]; groups: MetricGroup[]; summary: MetricSummary; unknowns: unknown; verification_status: string };
export function metricQuery(filters: MetricFilters): URLSearchParams {
  const query = new URLSearchParams({ group_by: filters.group_by });
  for (const key of ['mode', 'agent', 'since', 'until'] as const) if (filters[key]) query.set(key, filters[key]);
  return query;
}
export function metricPath(appId: string, filters: MetricFilters, format?: 'json' | 'csv') {
  const query = metricQuery(filters);
  if (format) query.set('format', format);
  return `/api/apps/${encodeURIComponent(appId)}/metrics${format ? '/export' : ''}?${query.toString()}`;
}
export async function downloadExport(path: string, filename: string) {
  const response = await fetch(path, { credentials: 'include', cache: 'no-store' });
  if (!response.ok) {
    if (response.status === 401) window.dispatchEvent(new Event('studio:unauthorized'));
    let message = response.statusText;
    try { const body = await response.json(); message = typeof body.detail === 'string' ? body.detail : JSON.stringify(body); } catch { /* preserve HTTP status */ }
    throw new ApiError(response.status, message);
  }
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement('a'); link.href = url; link.download = filename; document.body.append(link); link.click(); link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
