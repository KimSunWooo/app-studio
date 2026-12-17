'use client';

import { useState } from 'react';
import Link from 'next/link';
import { ChevronRight, GitCompareArrows, Play, Save } from 'lucide-react';
import { Application, api, Data, date, duration, Job, patch, post, text } from '@/lib/api';
import { Badge, Empty, ErrorBox, JsonView, Loading, SectionHead, Success, useMutation, useResource } from './common';
import { JobDetail } from './job-detail';
import { ExecutionGuard, useStudioGuard } from './hierarchy';

export const TEST_PROFILES = [
  { key: 'unit', name: '단위 테스트' },
  { key: 'integration', name: '통합 테스트' },
  { key: 'e2e', name: 'E2E 테스트' },
  { key: 'regression', name: '회귀 테스트' },
  { key: 'static', name: '정적 분석' }
];

export function profileName(profile?: string | null) {
  return TEST_PROFILES.find(item => item.key === profile)?.name || (profile === 'docker' ? 'Docker build' : profile || '기본 명령');
}

export function profileCommands(settings: Data): Record<string, string> {
  return Object.fromEntries(TEST_PROFILES.map(({ key }) => [key, JSON.stringify(settings.test_profiles?.[key] || [])]));
}

export function parseArgv(value: string): string[] {
  let parsed: unknown;
  try { parsed = JSON.parse(value); }
  catch { throw new Error('명령은 문자열 JSON 배열이어야 합니다. 예: ["python3", "-m", "pytest"]'); }
  if (!Array.isArray(parsed) || parsed.some(item => typeof item !== 'string')) {
    throw new Error('각 명령 인수는 문자열이어야 합니다. 빈 배열 []은 미설정입니다.');
  }
  return parsed;
}

export function parseProfiles(commands: Record<string, string>, required: string[]) {
  const profiles = Object.fromEntries(TEST_PROFILES.map(({ key }) => [key, parseArgv(commands[key] || '[]')]));
  if (required.some(key => !profiles[key]?.length)) {
    throw new Error('배포 필수 프로필에는 실제 실행 명령을 설정해야 합니다.');
  }
  return profiles;
}

export function TestProfileFields({ commands, onCommands, required, onRequired, docker, onDocker }: {
  commands: Record<string, string>;
  onCommands: (value: Record<string, string>) => void;
  required: string[];
  onRequired: (value: string[]) => void;
  docker: string;
  onDocker: (value: string) => void;
}) {
  return <div className="profile-fields">
    {TEST_PROFILES.map(({ key, name }) => <div className="profile-field" key={key}>
      <label>{name} argv
        <input className="mono" name={`test_profile_${key}`} value={commands[key] || '[]'}
          onChange={event => onCommands({ ...commands, [key]: event.target.value })}
          placeholder={'["python3", "-m", "pytest"]'} />
      </label>
      <label className="checkbox-label">
        <input type="checkbox" name={`required_profile_${key}`} checked={required.includes(key)}
          onChange={event => onRequired(event.target.checked ? [...required, key] : required.filter(value => value !== key))} />
        {name} 배포 전 필수
      </label>
    </div>)}
    <label>Docker 빌드 argv
      <input className="mono" name="docker_build_command" value={docker} onChange={event => onDocker(event.target.value)}
        placeholder={'["docker", "build", "-t", "my-app:local", "."]'} />
      <small>일반 빌드와 별도 프로필입니다. 실제 Docker 실행 성공 전에는 NOT TESTED이며, 입력만으로 이미지를 빌드하지 않습니다.</small>
    </label>
  </div>;
}

export function ProjectTests({ app }: { app: Application }) {
  const guard = useStudioGuard(app.id, true);
  const current = useResource<Application>(`/api/apps/${app.id}`, 7000);
  const jobsState = useResource<Job[]>(`/api/apps/${app.id}/jobs?view=history`, 2500);
  const [selected, setSelected] = useState<string | null>(null);
  const [profile, setProfile] = useState('');
  const [left, setLeft] = useState('');
  const [right, setRight] = useState('');
  const [comparison, setComparison] = useState<Data | null>(null);
  const [showSettings, setShowSettings] = useState(false);
  const [showSensitive, setShowSensitive] = useState(false);
  const [pickedKeys, setPickedKeys] = useState<string[]>([]);
  const [sensitiveApproval, setSensitiveApproval] = useState<{ id: string; profile: string; keys: string[] } | null>(null);
  const mutation = useMutation(jobsState.refresh);
  const appData = current.data || app;
  const jobs = (jobsState.data || []).filter(job => ['test', 'review', 'build'].includes(job.kind));
  const testJobs = jobs.filter(job => job.kind === 'test');
  const command = profile ? appData.settings.test_profiles?.[profile] : appData.settings.test_command;
  const environmentKeys = (Array.isArray(appData.environment_keys) ? appData.environment_keys : [])
    .filter((key: unknown): key is string => typeof key === 'string').sort() as string[];
  const chosenKeys = environmentKeys.filter(key => pickedKeys.includes(key));
  const credentialSandbox = (appData.settings.isolation || 'sandbox') === 'sandbox';
  const canRunSensitive = credentialSandbox && !appData.archived && Boolean(appData.settings.permissions?.execute) && Boolean(command?.length)
    && !guard.reason && !mutation.busy && chosenKeys.length > 0;

  async function execute(kind: string) {
    if (guard.reason) return;
    await mutation.run(async () => {
      const job = await post<Job>(`/api/apps/${app.id}/jobs`, {
        kind,
        ...(kind === 'test' && profile ? { profile } : {}),
        ...(kind === 'review' ? {
          agent: 'qa_reviewer',
          prompt: '현재 변경사항을 독립적으로 검수하고 재현 가능한 결함과 검증 근거를 보고하세요. 구현 파일은 수정하지 마세요.'
        } : {})
      });
      setSelected(job.id);
    }, `${kind === 'test' ? profileName(profile) : '독립 검수'} 요청이 등록되었습니다.`);
  }

  async function compare() {
    await mutation.run(async () => {
      const result = await api<Data>(`/api/apps/${app.id}/tests/compare?left=${encodeURIComponent(left)}&right=${encodeURIComponent(right)}`);
      setComparison(result);
    }, '같은 프로젝트의 두 실제 테스트 실행 기록을 비교했습니다.');
  }

  async function requestSensitiveApproval() {
    if (!canRunSensitive) return;
    const parameters = { profile: profile || 'default', keys: chosenKeys };
    await mutation.run(async () => {
      const approval = await post<{ id: string }>(`/api/apps/${app.id}/approvals`, {
        action: 'job:environment', reason: `${profileName(profile)}에 선택한 환경변수를 한 번 사용`, parameters,
      });
      setSensitiveApproval({ id: approval.id, ...parameters });
    }, '민감정보 사용 승인 요청을 만들었습니다.');
  }

  async function executeSensitive() {
    if (!canRunSensitive || !sensitiveApproval || sensitiveApproval.profile !== (profile || 'default')
        || sensitiveApproval.keys.join(',') !== chosenKeys.join(',')) return;
    await mutation.run(async () => {
      await post(`/api/apps/${app.id}/approvals/${sensitiveApproval.id}/approve`, { confirmed: true });
      setSensitiveApproval(null);
      const job = await post<Job>(`/api/apps/${app.id}/jobs`, { kind: 'test',
        profile: sensitiveApproval.profile, environment_keys: sensitiveApproval.keys, approval_id: sensitiveApproval.id });
      setSelected(job.id);
      setShowSensitive(false);
      setPickedKeys([]);
    }, '승인한 환경변수를 사용하는 테스트가 등록되었습니다.');
  }

  return <>
    <SectionHead eyebrow="VERIFICATION" title="Tests & review" description="테스트 종류별 실제 명령과 두 실행의 관측 결과를 비교합니다.">
      <button className="button" onClick={() => setShowSettings(!showSettings)}>{showSettings ? '프로필 설정 닫기' : '테스트 프로필 설정'}</button>
    </SectionHead>
    <ExecutionGuard reason={guard.reason} />
    <section className="panel">
      <div className="test-commands">
        <div className="test-profile-select">
          <label>실행할 테스트 프로필
            <select name="test_profile" value={profile} disabled={mutation.busy} onChange={event => { setProfile(event.target.value); setSensitiveApproval(null); }}>
              <option value="">기본 테스트 명령</option>
              {TEST_PROFILES.map(item => <option key={item.key} value={item.key}>{item.name}{appData.settings.test_profiles?.[item.key]?.length ? '' : ' · 미설정'}</option>)}
            </select>
          </label>
          <code>{command?.length ? command.join(' ') : '미설정 · 프로필 설정 또는 Settings에서 실제 argv를 등록하세요'}</code>
        </div>
        <div className="actions">
          <button className="button" onClick={() => execute('review')} disabled={mutation.busy || Boolean(guard.reason)}>독립 AI 검수</button>
          <button className="button primary" onClick={() => execute('test')} disabled={mutation.busy || !command?.length || Boolean(guard.reason)}><Play size={14} />테스트 실행</button>
          {environmentKeys.length > 0 && <button className="button" aria-expanded={showSensitive} disabled={mutation.busy}
            onClick={() => { setShowSensitive(!showSensitive); setSensitiveApproval(null); }}>민감정보 사용 테스트</button>}
        </div>
      </div>
      {showSensitive && <div className="form-grid">
        <fieldset disabled={mutation.busy}>
          <legend>테스트에 사용할 환경변수</legend>
          <div className="permission-list">{environmentKeys.map(key => <label className="checkbox-label" key={key}>
            <input type="checkbox" checked={pickedKeys.includes(key)} onChange={event => {
              const checked = event.target.checked;
              setPickedKeys(previous => checked ? [...previous, key] : previous.filter(value => value !== key));
              setSensitiveApproval(null);
            }} />{key}
          </label>)}</div>
        </fieldset>
        <p className="form-note">선택한 변수는 승인한 오프라인 테스트 1회에만 전달됩니다. 프로젝트는 읽기 전용이며, 결과에는 실행 상태와 종료 코드만 기록됩니다.</p>
        {!credentialSandbox && <p className="form-note">민감정보 테스트는 프로젝트 Settings에서 Sandbox 격리를 선택한 경우에 사용할 수 있습니다.</p>}
        <div className="actions">{sensitiveApproval
          ? <button type="button" className="button primary" disabled={!canRunSensitive} onClick={executeSensitive}>승인 후 테스트 실행</button>
          : <button type="button" className="button" disabled={!canRunSensitive} onClick={requestSensitiveApproval}>민감정보 사용 승인 요청</button>}</div>
      </div>}
      <ErrorBox error={mutation.error || jobsState.error || current.error} />
      <Success message={mutation.success} />
      <p className="form-note">배포 필수 프로필: {appData.settings.required_test_profiles?.length ? appData.settings.required_test_profiles.map(profileName).join(' · ') : '별도 필수 프로필 없음'}. 같은 소스와 실행 설정에서 성공한 증거만 배포 검사에 사용합니다.</p>
    </section>
    {showSettings && <ProfileSettings app={appData} onSaved={current.refresh} />}
    <div className="test-layout">
      <section className="panel">
        <div className="panel-heading"><h3>검증 이력</h3><span>종료코드 · 프로필</span></div>
        {!jobs.length ? <Empty title="검증 기록이 없습니다" description="실제 테스트 명령 또는 독립 검수를 실행하세요." /> : <div className="rows">
          {jobs.map(job => <button key={job.id} className="data-row clickable" onClick={() => setSelected(job.id)}>
            <span><strong>{job.kind}</strong><small>{profileName(job.profile)}</small></span>
            <Badge value={job.status} /><span>exit {job.exit_code ?? '—'}</span><time>{date(job.created_at)}</time><ChevronRight size={15} />
          </button>)}
        </div>}
      </section>
      <JobDetail app={appData} jobId={selected || jobs[0]?.id || null} onChanged={jobsState.refresh} />
    </div>
    <section className="panel">
      <div className="panel-heading"><h3><GitCompareArrows size={17} />두 테스트 실행 비교</h3><span>실제 결과만 비교 · 테스트 개수 추정 없음</span></div>
      <div className="comparison-selectors">
        <label>이전 실행<select aria-label="비교할 이전 테스트" value={left} onChange={event => { setLeft(event.target.value); setComparison(null); }}>
          <option value="">실행 선택</option>{testJobs.map(job => <option key={job.id} value={job.id}>{profileName(job.profile)} · {job.id.slice(0, 8)} · {date(job.created_at)}</option>)}
        </select></label>
        <label>다음 실행<select aria-label="비교할 다음 테스트" value={right} onChange={event => { setRight(event.target.value); setComparison(null); }}>
          <option value="">실행 선택</option>{testJobs.map(job => <option key={job.id} value={job.id}>{profileName(job.profile)} · {job.id.slice(0, 8)} · {date(job.created_at)}</option>)}
        </select></label>
        <button className="button" disabled={mutation.busy || !left || !right || left === right} onClick={compare}>실행 기록 비교</button>
      </div>
      {comparison ? <div className="comparison-result">
        <div className="comparison-columns">{['left', 'right'].map(side => {
          const job = comparison[side];
          return <div key={side}><h4>{side === 'left' ? '이전 실행' : '다음 실행'} · <code>{String(job.id).slice(0, 8)}</code></h4>
            <dl className="usage-ledger"><div><dt>프로필</dt><dd>{profileName(job.profile)}</dd></div><div><dt>상태</dt><dd><Badge value={job.status} /></dd></div><div><dt>종료코드</dt><dd>{job.exit_code ?? '미확인'}</dd></div><div><dt>소요 시간</dt><dd>{duration(job.duration_seconds)}</dd></div></dl>
            <code className="compare-command">{Array.isArray(job.command) ? job.command.join(' ') : text(job.command)}</code>
          </div>;
        })}</div>
        <p className="form-note">시간 차이 (다음 − 이전): {duration(comparison.duration_delta_seconds)} · 상태 {comparison.changed?.status ? '변경' : '동일'} · 명령 {comparison.changed?.command ? '변경' : '동일'} · 출력 {comparison.changed?.output ? '변경' : '동일'}</p>
        <pre className="git-diff comparison-diff">{comparison.output_diff || '두 실행의 저장된 출력이 동일합니다.'}</pre>
      </div> : <p className="form-note">테스트 실행 두 개를 선택해 명령, 상태, 종료코드, 시간과 출력 diff를 조회하세요.</p>}
    </section>
  </>;
}

function ProfileSettings({ app, onSaved }: { app: Application; onSaved: () => void }) {
  const [commands, setCommands] = useState(profileCommands(app.settings));
  const [required, setRequired] = useState<string[]>(app.settings.required_test_profiles || []);
  const [docker, setDocker] = useState(JSON.stringify(app.settings.docker_build_command || []));
  const mutation = useMutation(onSaved);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    await mutation.run(() => patch(`/api/apps/${app.id}`, { settings: {
      test_profiles: parseProfiles(commands, required),
      required_test_profiles: required,
      docker_build_command: parseArgv(docker)
    } }), '테스트 프로필과 배포 필수 검증 조건이 저장되었습니다.');
  }

  return <section className="panel">
    <SectionHead title="프로젝트 테스트 프로필" description="자동 발견한 명령과 별도로 종류별 argv를 저장합니다. 명령은 저장만으로 실행되지 않습니다." />
    <form className="form-grid" onSubmit={save}>
      <TestProfileFields commands={commands} onCommands={setCommands} required={required} onRequired={setRequired} docker={docker} onDocker={setDocker} />
      <ErrorBox error={mutation.error} /><Success message={mutation.success} />
      <div className="actions"><button className="button primary" disabled={mutation.busy}><Save size={14} />프로필 저장</button><Link href={`/apps/${app.id}/settings`}>전체 프로젝트 설정 →</Link></div>
    </form>
  </section>;
}
