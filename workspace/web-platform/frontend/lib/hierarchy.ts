import { api, post } from './api';

export const MODES = ['PROJECT_NATIVE', 'STUDIO_MANAGED', 'MANUAL'] as const;
export type Mode = typeof MODES[number];
export const MODE_LABELS: Record<Mode, string> = { PROJECT_NATIVE: '원본 조정', STUDIO_MANAGED: 'Studio 관리', MANUAL: '수동 선택 실행' };
export const STANDARD_ROLES = ['Orchestrator', 'Inspector', 'Architect', 'Developer', 'Reviewer', 'Publisher'] as const;
export type Capability = { supported: boolean; status: string; reason: string };
export type Role = { name: string; standard_roles?: string[]; config_path?: string | null; source?: string; model_source?: string; model?: string | null; reasoning?: string | null; declared_model?: string | null; declared_reasoning?: string | null; readonly?: boolean; execution_readonly?: boolean; invokable?: boolean; invocation?: string; reason?: string; dynamic_effort_owner?: string; native_alias?: boolean };
export type HierarchyTask = { id: string; app_id: string; parent_task_id: string | null; child_task_id: string | null; mode: Mode; execution_owner: string; scope: string[]; status: string; native_task_id: string | null; job_id: string | null; base_sha: string | null; source_fingerprint: string | null; contract_digest: string | null; config_version: number; checkpoint: Record<string, unknown>; evidence: unknown[]; verification: unknown; usage: unknown[]; conflicts: unknown[]; stop_reason: string | null; created_at: string; updated_at: string; native_status?: string };
export type HierarchyView = {
  config: { version: number; mode: Mode; adapter_id: string | null; role_mapping: Record<string, string>; confirmed_at: string | null; contract_digest: string | null };
  detection: { detected: boolean | null; recommended_mode: Mode | null; adapter_id: string | null; contract_digest: string | null; evidence: unknown[]; declared_policy: unknown; limitations: string[] };
  roles: Role[]; native_roles: Role[]; role_mapping: Record<string, string>; capabilities: Record<string, Capability>; ownership: HierarchyTask[]; conflicts: unknown[]; verification_status: string; execution_availability?: string;
  inspection?: { dirty?: unknown; external_sessions?: unknown; conflicts?: unknown[]; leases?: unknown[] };
};
export const orchestrationPath = (id: string) => `/api/apps/${encodeURIComponent(id)}/orchestration`;
export function studioBlockReason(value: HierarchyView | null, error: Error | null, allowManualSingle = false): string | null {
  if (error || !value) return '실행 모드·소유권 미확인 · 최신 상태 조회가 필요합니다.';
  if (value.config.mode === 'PROJECT_NATIVE') return '원본 조정 적용 · 원본 handoff만 사용할 수 있습니다.';
  if (value.config.mode === 'MANUAL' && !allowManualSingle) return '수동 선택 실행 적용 · 명시적으로 고른 단일 AI·검수·테스트·빌드만 허용하며 자동 조정·분석·진행은 차단합니다.';
  if (value.ownership.length || value.conflicts.length) return '원본 작업 소유권·충돌이 남아 있어 중복 실행을 차단합니다.';
  return null;
}
export function readable(capability?: Capability) { return capability?.supported === true && !['BLOCKED', 'UNSUPPORTED'].includes(capability.status); }
export const hierarchyApi = {
  save: (id: string, payload: { version: number; mode: Mode; adapter_id: string | null; role_mapping: Record<string, string>; contract_digest: string | null; confirmed: true }) => api<HierarchyView>(orchestrationPath(id), { method: 'PUT', body: JSON.stringify(payload) }),
  inspect: (id: string) => post<HierarchyView>(`${orchestrationPath(id)}/inspect`),
  plan: (id: string, goal: string) => post(`${orchestrationPath(id)}/plan`, { goal }),
  submit: (id: string, payload: { goal: string; expected_paths: string[]; parent_task_id?: string; confirmed: true }) => post<HierarchyTask>(`${orchestrationPath(id)}/tasks`, payload),
  action: (id: string, taskId: string, action: 'sync' | 'cancel' | 'resume') => post<HierarchyTask>(`${orchestrationPath(id)}/tasks/${encodeURIComponent(taskId)}/${action}`)
};
