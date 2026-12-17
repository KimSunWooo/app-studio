'use client';
import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';
import { Archive, Check, Plus, Save, Shield, Trash2, X } from 'lucide-react';
import { Application, api, Data, patch } from '@/lib/api';
import { MAX_ENV_FILE_BYTES, parseEnvironmentFile } from '@/lib/environment-file';
import { ErrorBox, JsonView, SectionHead, Success, useMutation, useResource } from './common';
import { ProjectAgentSettings } from './agent-settings';
import { approvalModeLabels, ProjectApprovalMode } from './approval-settings';
import { AutonomySettings } from './autonomy';
import { HierarchySettings } from './hierarchy';
import { TestProfileFields, parseArgv, parseProfiles, profileCommands } from './test-profiles';

const permissionNames: Record<string, { name: string; description: string }> = {
  edit: { name: '파일 편집', description: '프로젝트 내부의 기존 일반 파일 저장' },
  execute: { name: '명령 실행', description: '설정한 테스트·빌드·개발 서버 명령 실행' },
  ai: { name: 'AI 작업 실행', description: '기존 Codex를 통한 프로젝트 분석과 변경' },
  terminal: { name: '웹 터미널', description: '실제 대화형 셸 · 높은 실행 권한' },
  git_write: { name: 'Git 변경 작업', description: '브랜치·커밋·원격 작업' },
  deploy: { name: '로컬 배포', description: '검증 후 격리된 정적 산출물 배포' }
};

export function ProjectSettings({ app, onSaved }: { app: Application; onSaved: () => void }) {
  const router = useRouter(); const mutation = useMutation(onSaved);
  const [name, setName] = useState(app.name); const [description, setDescription] = useState(app.description || '');
  const [development, setDevelopment] = useState(app.development_status || 'unknown'); const [operations, setOperations] = useState(app.operations_status || 'unknown');
  const [settings, setSettings] = useState<Data>({ ...app.settings, permissions: { ...app.settings.permissions } });
  const [devCommand, setDevCommand] = useState(JSON.stringify(app.settings.dev_command || []));
  const [buildCommand, setBuildCommand] = useState(JSON.stringify(app.settings.build_command || []));
  const [testCommand, setTestCommand] = useState(JSON.stringify(app.settings.test_command || []));
  const [profiles, setProfiles] = useState(profileCommands(app.settings));
  const [requiredProfiles, setRequiredProfiles] = useState<string[]>(app.settings.required_test_profiles || []);
  const [dockerCommand, setDockerCommand] = useState(JSON.stringify(app.settings.docker_build_command || []));
  const [port, setPort] = useState(app.settings.port == null ? '' : String(app.settings.port));
  const [replaceEnv, setReplaceEnv] = useState(false); const [environment, setEnvironment] = useState([{ key: '', value: '' }]);
  const [importingEnv, setImportingEnv] = useState(false);
  const [envFileError, setEnvFileError] = useState('');
  const [importedCount, setImportedCount] = useState<number | null>(null);
  const analysis = useResource<Data>(`/api/apps/${app.id}/analysis`);
  const projectPolicy = (settings.approval_policy || 'inherit') as ProjectApprovalMode;
  const globalPolicy = app.approval_policy?.global === 'sensitive_only' ? 'sensitive_only' : 'operation_approval';
  const effectivePolicy = projectPolicy === 'inherit' ? globalPolicy : projectPolicy;
  function field(key: string, value: any) { setSettings(current => ({ ...current, [key]: value })); }
  async function importEnvironment(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.currentTarget.files?.[0];
    event.currentTarget.value = '';
    if (!file || importingEnv || mutation.busy) return;
    setEnvFileError('');
    if (file.size > MAX_ENV_FILE_BYTES) {
      setEnvFileError('환경변수 파일은 1MiB 이하로 첨부하세요.');
      return;
    }
    setImportingEnv(true);
    try {
      let source: string;
      try {
        source = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer());
      } catch {
        throw new Error('파일을 읽지 못했습니다. UTF-8 텍스트 파일을 첨부하세요.');
      }
      const entries = parseEnvironmentFile(source);
      setEnvironment(entries);
      setReplaceEnv(true);
      setImportedCount(entries.length);
    } catch (error) {
      setEnvFileError(error instanceof Error ? error.message : '환경변수 파일을 불러오지 못했습니다.');
    } finally {
      setImportingEnv(false);
    }
  }
  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (importingEnv) return;
    await mutation.run(async () => {
      function argv(value: string) { const parsed = JSON.parse(value); if (!Array.isArray(parsed) || parsed.some(item => typeof item !== 'string')) throw new Error('명령은 문자열 인수의 JSON 배열이어야 합니다. 예: ["npm", "test"]'); return parsed; }
      const { agent_overrides: _agentOverrides, ...executionSettings } = settings;
      const next: Data = { ...executionSettings, test_profiles: parseProfiles(profiles, requiredProfiles), required_test_profiles: requiredProfiles, docker_build_command: parseArgv(dockerCommand), dev_command: argv(devCommand), build_command: argv(buildCommand), test_command: argv(testCommand), port: port.trim() ? Number(port) : null, preview_url: settings.preview_url?.trim() || null, production_url: settings.production_url?.trim() || null };
      const widened = Object.keys(next.permissions).some(key => next.permissions[key] && !app.settings.permissions?.[key]
        && (effectivePolicy === 'operation_approval' || key === 'terminal'))
        || (next.isolation === 'trusted' && app.settings.isolation !== 'trusted') || (next.allow_network && !app.settings.allow_network);
      if (widened && !window.confirm('실행 또는 접근 권한을 확대합니다. 설정한 프로젝트와 권한을 확인하고 저장할까요?')) throw new Error('권한 변경을 취소했습니다. 설정을 저장하지 않았습니다.');
      const payload: Data = { name, description, development_status: development, operations_status: operations, settings: next, confirm_permissions: widened };
      if (replaceEnv) { if (!window.confirm('기존 환경변수 전체를 입력한 값으로 교체합니다. 기존 비밀 값은 조회할 수 없습니다. 교체할까요?')) throw new Error('환경변수 교체를 취소했습니다. 설정을 저장하지 않았습니다.'); payload.environment = Object.fromEntries(environment.filter(e => e.key.trim()).map(e => [e.key.trim(), e.value])); payload.confirm_permissions = true; }
      await patch(`/api/apps/${app.id}`, payload); setEnvironment([{ key: '', value: '' }]); setReplaceEnv(false);
      setImportedCount(null); setEnvFileError('');
    }, '프로젝트 설정이 저장되었습니다.');
  }
  async function archive() { await mutation.run(() => patch(`/api/apps/${app.id}`, { archived: !app.archived }), app.archived ? '보관이 해제되었습니다.' : '프로젝트를 보관했습니다.'); }
  async function unregister() { if (!window.confirm(`${app.name}의 App Studio 등록을 해제할까요?\n원본 프로젝트 디렉터리와 소스 파일은 삭제하지 않습니다.`)) return; await mutation.run(async () => { await api(`/api/apps/${app.id}`, { method: 'DELETE' }); router.push('/apps'); }, '등록이 해제되었습니다.'); }
  return <><SectionHead eyebrow="PROJECT CONFIGURATION" title="Settings" description="명령, 실행 권한과 환경을 프로젝트별로 관리합니다." /><ErrorBox error={mutation.error} /><Success message={mutation.success} /><form onSubmit={submit} className="settings-form"><section className="panel settings-section"><div className="settings-heading"><h3>프로젝트 기본 정보</h3><p>등록된 소스 디렉터리와 프로젝트 메타데이터입니다.</p></div><div className="form-grid"><label>애플리케이션명<input value={name} onChange={e => setName(e.target.value)} required maxLength={120} /></label><label>프로젝트 설명<textarea value={description} onChange={e => setDescription(e.target.value)} rows={3} /></label><label>프로젝트 경로<input readOnly value={app.path} className="mono" /><small>외부 소스를 이동하지 않습니다. 경로 변경은 새 등록으로 처리합니다.</small></label><div className="form-columns"><label>개발 상태<input value={development} onChange={e => setDevelopment(e.target.value)} placeholder="개발 중" /></label><label>운영 상태<input value={operations} onChange={e => setOperations(e.target.value)} placeholder="운영 중 / 미배포" /></label></div></div></section><section className="panel settings-section"><div className="settings-heading"><h3>실행 명령</h3><p>명령은 셸 문자열이 아닌 JSON argv 배열입니다. <code>{'{port}'}</code>는 할당 포트로 치환됩니다.</p></div><div className="form-grid"><label>개발 서버 명령<input className="mono" name="dev_command" value={devCommand} onChange={e => setDevCommand(e.target.value)} placeholder={'["npm","run","dev","--","--port","{port}"]'} /><small>빈 배열 []은 실행 명령 미설정입니다.</small></label><label>빌드 명령<input className="mono" name="build_command" value={buildCommand} onChange={e => setBuildCommand(e.target.value)} placeholder={'["npm","run","build"]'} /></label><label>테스트 명령<input className="mono" name="test_command" value={testCommand} onChange={e => setTestCommand(e.target.value)} placeholder={'["python3","-m","pytest"]'} /></label><div className="form-columns"><label>선호 포트<input name="port" type="number" min={1024} max={65535} value={port} onChange={e => setPort(e.target.value)} placeholder="자동 할당" /></label><label>배포 artifact 경로<input className="mono" value={settings.artifact_path || 'dist'} onChange={e => field('artifact_path', e.target.value)} required placeholder="dist" /></label></div><label>개발 프리뷰 URL (선택)<input type="url" value={settings.preview_url || ''} onChange={e => field('preview_url', e.target.value)} placeholder="http://127.0.0.1:…" /></label><label>운영 URL (선택)<input type="url" value={settings.production_url || ''} onChange={e => field('production_url', e.target.value)} placeholder="https://…" /></label></div></section><section className="panel settings-section"><div className="settings-heading"><h3>종류별 테스트와 Docker 빌드</h3><p>기본 명령과 분리한 실제 프로필입니다. 필수 프로필 성공 증거를 배포 조건에 포함합니다.</p></div><TestProfileFields commands={profiles} onCommands={setProfiles} required={requiredProfiles} onRequired={setRequiredProfiles} docker={dockerCommand} onDocker={setDockerCommand} /></section><section className="panel settings-section"><div className="settings-heading"><h3><Shield size={17} />권한 및 격리</h3><p>프로젝트에서 켠 권한과 승인 정책이 실행에 함께 적용됩니다.</p></div><div className="form-grid">
      <label>프로젝트 승인 정책<select value={projectPolicy} onChange={event => field('approval_policy', event.target.value)}>
        <option value="inherit">App Studio 기본 정책 사용</option>
        <option value="sensitive_only">{approvalModeLabels.sensitive_only}</option>
        <option value="operation_approval">{approvalModeLabels.operation_approval}</option>
      </select><small>적용 정책 · {approvalModeLabels[effectivePolicy]}</small></label>
      <div className="permission-list">{Object.entries(permissionNames).map(([key, info]) => <label key={key} className="permission-option"><div><strong>{info.name}</strong><small>{info.description}</small></div><input type="checkbox" name={`permission_${key}`} checked={Boolean(settings.permissions?.[key])} onChange={e => setSettings(current => ({ ...current, permissions: { ...current.permissions, [key]: e.target.checked } }))} /></label>)}</div><label>프로세스 격리 정책<select value={settings.isolation || 'sandbox'} onChange={e => field('isolation', e.target.value)}><option value="sandbox">Sandbox · bubblewrap 프로젝트 쓰기 범위 제한</option><option value="trusted">Trusted · 신뢰한 로컬 실행 (OS 파일 격리 없음)</option></select></label>{settings.isolation === 'trusted' && <div className="notice danger">Trusted 실행은 호스트 운영자 권한을 갖습니다. 작업 디렉터리와 프로세스 그룹만으로 파일시스템을 격리하지 못합니다. 신뢰한 프로젝트에서만 선택하세요.</div>}<label className="checkbox-label"><input type="checkbox" checked={Boolean(settings.allow_network)} onChange={e => field('allow_network', e.target.checked)} />명령 네트워크 접근 허용</label><label className="checkbox-label"><input type="checkbox" checked={Boolean(settings.orchestration_opt_in)} onChange={e => field('orchestration_opt_in', e.target.checked)} />프로젝트 자체 에이전트 정책이 있어도 App Studio 오케스트레이션 사용</label><div className="form-columns"><label>작업 제한 시간 (초)<input type="number" min={1} max={86400} value={settings.timeout_seconds ?? 900} onChange={e => field('timeout_seconds', Number(e.target.value))} /></label><label>메모리 제한 (MB)<input type="number" min={64} max={65536} value={settings.memory_limit_mb ?? 2048} onChange={e => field('memory_limit_mb', Number(e.target.value))} /></label></div><label>최대 하위 프로세스 수<input type="number" min={1} max={512} value={settings.max_processes ?? 128} onChange={e => field('max_processes', Number(e.target.value))} /></label></div></section><section className="panel settings-section"><div className="settings-heading"><h3>대표 썸네일 환경</h3><p>개발·운영 이미지를 구분해 저장합니다. 원격 운영 캡처는 미구현이며 사용자 이미지는 Preview에서 환경별로 등록할 수 있습니다.</p></div><label>갤러리 대표 이미지 환경<select name="thumbnail_environment" value={settings.thumbnail_environment || 'development'} onChange={event => field('thumbnail_environment', event.target.value)}><option value="development">Development · 개발 캡처 / 이미지</option><option value="production">Production · 운영 사용자 이미지</option></select></label></section><section className="panel settings-section">
      <div className="settings-heading">
        <h3>환경변수</h3>
        <p>저장된 비밀 값은 화면에서 다시 조회할 수 없습니다.</p>
        <small>현재 키: {app.environment_keys?.join(', ') || '없음'}</small>
      </div>
      <div className="form-grid">
        <label>환경변수 파일 첨부
          <input type="file" accept=".env,.local,.txt,text/plain" onChange={importEnvironment}
            disabled={importingEnv || mutation.busy} aria-describedby="environment-file-help" />
        </label>
        <p id="environment-file-help" className="form-note">
          .env 또는 .txt 파일의 변수명=값 목록을 불러옵니다. UTF-8, 최대 1MiB입니다.
        </p>
        {importingEnv && <p role="status">환경변수를 불러오는 중입니다.</p>}
        {envFileError && <p className="notice danger" role="alert">{envFileError}</p>}
        {replaceEnv && importedCount !== null && <p role="status">{importedCount}개 변수를 불러왔습니다. 프로젝트 설정을 저장하면 반영됩니다.</p>}
        <label className="checkbox-label">
          <input type="checkbox" checked={replaceEnv} onChange={e => setReplaceEnv(e.target.checked)} disabled={importingEnv} />
          기존 환경변수 전체 교체
        </label>
        {replaceEnv && <>
          <div className="notice">저장하면 아래 목록으로 기존 환경변수 전체를 교체합니다. 보존할 키와 값도 목록에 포함하세요. 빈 목록을 저장하면 모든 프로젝트 환경변수가 제거됩니다.</div>
          {environment.map((entry, index) => <div className="environment-row" key={index}>
            <label>변수명<input value={entry.key}
              onChange={e => setEnvironment(current => current.map((value, i) => i === index ? { ...value, key: e.target.value } : value))}
              autoComplete="off" placeholder="APP_API_KEY" pattern="[A-Z][A-Z0-9_]*" /></label>
            <label>비밀 값<input type="password" value={entry.value.includes('\n') ? '********' : entry.value}
              onChange={e => setEnvironment(current => current.map((value, i) => i === index ? { ...value, value: e.target.value } : value))}
              readOnly={entry.value.includes('\n')} autoComplete="new-password" />
              {entry.value.includes('\n') && <small>여러 줄 값은 파일을 다시 첨부해 수정하세요.</small>}</label>
            <button className="icon-button" type="button" aria-label="환경변수 삭제"
              onClick={() => setEnvironment(current => current.filter((_, i) => i !== index))}><X size={16} /></button>
          </div>)}
          <button className="button" type="button" onClick={() => setEnvironment(current => [...current, { key: '', value: '' }])}>
            <Plus size={15} />환경변수 추가
          </button>
        </>}
      </div>
    </section><section className="panel settings-section"><div className="settings-heading"><h3>에이전트 및 모델</h3><p>기존 Codex·역할 TOML·라우터 설정을 상속합니다. 전역 모델·추론 설정은 변경하지 않으며 프로젝트별 명시 override는 아래에서 관리합니다.</p></div><div><p>프로젝트별 모델 변경은 별도 전후 비교와 승인 절차를 사용합니다. Fallback은 운영자의 명시적 재시도에서만 실행합니다.</p><details><summary>프로젝트 자동 분석 근거</summary><ErrorBox error={analysis.error} /><JsonView value={analysis.data} /></details></div></section><div className="settings-save"><p>실제 저장이 성공한 뒤 설정과 권한이 반영됩니다.</p><button className="button primary" disabled={mutation.busy || importingEnv}><Save size={15} />{mutation.busy ? '저장 중…' : '프로젝트 설정 저장'}</button></div></form><HierarchySettings app={app} /><AutonomySettings app={app} /><ProjectAgentSettings app={app} /><section className="panel danger-zone"><div><h3>프로젝트 등록 관리</h3><p>보관 또는 등록 해제는 원본 프로젝트 소스를 삭제하지 않습니다.</p></div><div className="actions"><button className="button" disabled={mutation.busy} onClick={archive}><Archive size={15} />{app.archived ? '보관 해제' : '프로젝트 보관'}</button><button className="button danger-button" disabled={mutation.busy} onClick={unregister}><Trash2 size={15} />등록 해제</button></div></section></>;
}
