'use client';

import { Data, date, duration, text } from '@/lib/api';
import { Badge, Empty } from './common';

function memory(value: unknown) {
  return typeof value === 'number' ? `${(value / 1024 / 1024).toFixed(1)} MiB` : '미확인';
}

function percent(value: unknown) {
  return typeof value === 'number' ? `${value.toFixed(1)}%` : '미확인';
}

export function AgentUsage({ usage }: { usage: Data | null }) {
  const agents: Data[] = Array.isArray(usage?.per_agent) ? usage.per_agent : [];
  return <section className="panel">
    <div className="panel-heading"><h3>에이전트별 실측 토큰</h3><span>CLI usage 이벤트 기준</span></div>
    {agents.length ? <div className="data-table-scroll"><table className="data-table"><thead><tr><th>에이전트</th><th>실행 수</th><th>입력</th><th>출력</th><th>캐시 입력</th><th>usage 관측 단계</th></tr></thead><tbody>
      {agents.map(agent => <tr key={agent.agent}><th>{agent.agent || '역할 미확인'}</th><td>{text(agent.runs)}</td><td>{text(agent.input_tokens)}</td><td>{text(agent.output_tokens)}</td><td>{text(agent.cached_input_tokens)}</td><td>{text(agent.reported_phases)} / {text(agent.total_phases)} <Badge value={agent.usage_complete ? '집계 완료' : '부분 관측'} /></td></tr>)}
    </tbody></table></div> : <Empty title="역할별 usage 관측 기록이 없습니다" description="실제 AI 단계가 토큰 이벤트를 제공하면 해당 역할에 집계됩니다. 미관측 토큰을 0으로 만들지 않습니다." />}
    <dl className="usage-ledger"><div><dt>명시적으로 실행한 재시도</dt><dd>{usage?.retry_runs == null ? '미확인' : `${usage.retry_runs}회`}</dd></div><div><dt>재시도 비율</dt><dd>{percent(typeof usage?.retry_rate === 'number' ? usage.retry_rate * 100 : null)}</dd></div></dl>
    <p className="form-note">재시도 비율의 분모는 저장된 전체 프로젝트 작업 수입니다. Fallback 선택 없이 모델을 자동 전환하지 않습니다.</p>
  </section>;
}

export function ProjectResources({ usage }: { usage: Data | null }) {
  const resources = usage?.resources;
  const current: Data[] = Array.isArray(resources?.current) ? resources.current : [];
  const history: Data[] = Array.isArray(resources?.history) ? resources.history : [];
  const gpu: Data[] | null = Array.isArray(usage?.gpus) ? usage.gpus : null;
  return <>
    <section className="panel">
      <div className="panel-heading"><h3>관리 프로세스의 실제 리소스</h3><span>프로젝트 ID로 분리한 OS 관측값</span></div>
      <div className="resource-summary"><span>관측된 최고 RSS <strong>{memory(resources?.peak_rss_bytes)}</strong></span><span>현재 관리 프로세스 <strong>{resources ? `${current.length}개` : '미확인'}</strong></span><span>기록된 샘플 <strong>{resources ? `${history.length}개` : '미확인'}</strong></span></div>
      {current.length ? <ResourceTable samples={current} /> : <p className="form-note">현재 관측된 관리 프로세스가 없습니다. 프로세스가 없다는 사실과 리소스 사용량 0은 구분합니다.</p>}
      <details><summary>프로젝트 리소스 관측 이력 ({history.length})</summary>{history.length ? <ResourceTable samples={history.slice(-100).reverse()} /> : <p className="muted">저장된 실제 리소스 샘플이 없습니다.</p>}</details>
      <p className="form-note">RSS·자식 수·누적 CPU 시간은 관리하는 프로세스와 하위 프로세스의 관측값입니다. CPU 비율은 시간 차이 샘플이 있어야 표시합니다. 기록은 백엔드 보존 한도 내에서만 유지합니다.</p>
    </section>
    <section className="panel">
      <div className="panel-heading"><h3>GPU / VRAM</h3><span>호스트 관측 · 프로젝트별 사용량으로 추정하지 않음</span></div>
      {gpu?.length ? <div className="data-table-scroll"><table className="data-table"><thead><tr><th>GPU</th><th>이름</th><th>사용 VRAM</th><th>전체 VRAM</th><th>사용률</th></tr></thead><tbody>{gpu.map(item => <tr key={item.index}><th>{text(item.index)}</th><td>{text(item.name)}</td><td>{item.memory_used_mb == null ? '미확인' : `${item.memory_used_mb} MB`}</td><td>{item.memory_total_mb == null ? '미확인' : `${item.memory_total_mb} MB`}</td><td>{percent(item.utilization_percent)}</td></tr>)}</tbody></table></div> : <div className="notice">GPU / VRAM 미확인 · {usage?.gpu_unavailable_reason || '사용 가능한 실제 GPU 샘플이 없습니다.'}</div>}
      <p className="form-note">마지막 사용량 관측 {date(usage?.timestamp)}. nvidia-smi 미설치·권한·드라이버 조건으로 조회할 수 없으면 미확인 상태를 유지합니다.</p>
    </section>
  </>;
}

function ResourceTable({ samples }: { samples: Data[] }) {
  return <div className="data-table-scroll"><table className="data-table resource-table"><thead><tr><th>관측 시각</th><th>환경 / 종류</th><th>PID</th><th>RSS</th><th>CPU</th><th>CPU 누적 시간</th><th>자식 수</th></tr></thead><tbody>
    {samples.map((sample, index) => <tr key={sample.id || `${sample.process_id}-${sample.created_at}-${index}`}><td>{date(sample.created_at)}</td><th>{text(sample.kind)}</th><td><code>{text(sample.process_id)}</code></td><td>{memory(sample.rss_bytes)}</td><td>{percent(sample.cpu_percent)}</td><td>{duration(sample.cpu_seconds)}</td><td>{text(sample.child_count)}</td></tr>)}
  </tbody></table></div>;
}
