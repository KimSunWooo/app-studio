# HIER 최종 구현 기록

후속 검증 결과: **PARTIALLY_VERIFIED_NATIVE_BLOCKED**.
[검증 보고서](hierarchy-validation-report.md)에서 3건 수정·독립226 PASS·실제API/UI와
Native 실행 차단을 구분한다. 아래는9657527 구현 종료 당시의 미검증 기록이다.

**IMPLEMENTED_PENDING_VERIFICATION — 2026-12-13. 검증 직전에 중단.**

사용자 이번 범위는 소스 분석·설계·구현·테스트 코드·후속 계획까지다. 새 테스트·모델/native
위임 시험·benchmark·빌드/typecheck·서버/browser·최종 독립 구현 검수는 실행하지 않았다.
Git commit/push/merge, 실제 Portfolio 수정, 외부 설치·배포도 하지 않았다.
개발용 기획/UX/구현 역할 위임과 제품의 모델 실행 시험은 구분한다. 개발 세션 전체의 모델 호출수/
토큰/비용은 이 앱에서 계측하지 않았으므로 0이라고 주장하지 않는다.

## 분석·재사용

App Studio 시작 기준 main `a70414cef2d1723424ef79edceca6847a00dd334`, clean.
Portfolio는 feat/autonomous-ax-m1 `1b163d8e774c92cbd39a1bc7fba66efe8543c81b`, dirty.
종료 전 읽기에서도 같은 HEAD이며 continuation/response 관련 미커밋·미추적 작업이 존재했다.
다른 세션의 변경이 있을 수 있어 Portfolio 작업 트리가 그대로라고 단정하지 않는다.
이 작업의 도구·개발 담당은 Portfolio에 읽기 명령만 사용했다. CLI `--help`조차 실행하지 않았다.

9개 Studio 역할/기존 모델 설정, Autonomy 인수·8문서·DAG·checkpoint, Runner/queue/claim/
subprocess lifecycle·resource limits, SQLite, Git/파일 경계, 기존 UI/메트릭을 재사용했다.
Portfolio의 6개 policy 역할·plan/code/review/check alias·전문 reviewer·접두사·난이도별 모델/
effort·permissions·lease·attempt telemetry를 읽어 계약을 확정했다.
Native `run --execute`는 현재 한 stage 후 REVIEW이며 전체 workflow 자동 성공이 아니다.
실제 CLI에 cancel은 없고 result/next/approve는 native PM의 독립적인 책임이다.

상세 REUSE/EXTEND/NEW/DEFER와 소스 호출 근거는 [hierarchy-reuse.md](hierarchy-reuse.md),
최종 구조/정책은 [hierarchy-design.md](hierarchy-design.md), 실제 API 계약은
[hierarchy-api.md](hierarchy-api.md)에 있다. 설계의 일반 의도보다 실제 기능/차단 경계는 본 보고와
backend/frontend 문서를 우선 확인한다. 기존 AUTO PASS는 과거 기준으로만 보존했다.

## 작성된 구현

구조: Studio 목표/기존 Registry → versioned AdapterRegistry → PROJECT_NATIVE 또는 기존
STUDIO_MANAGED Runner → 실제 실행 기록/검증 근거/usage 읽기 → Studio task/master projection.
MANUAL은 직접 고른 단일 ai/review/test/build를 허용하고 자동 분석/조정을 차단한다.

| 구분 | 파일·연결 | 구현 상태 |
| --- | --- | --- |
| NEW adapter | backend/adapters.py | root 절대경로 하드코딩 없이 CLI profile 탐지, capability/inspect/plan/submit/status/resume/result/verification/usage 계약. 제한 없는 argv 입력 없음 |
| NEW hierarchy | backend/hierarchy.py | 모드·mapping CAS, master/child envelope, 소유권·checkpoint, source/SHA/정책 pin, gate와 collision/recovery, 실제 증거 기반 sync |
| EXTEND execution | backend/runner.py, autonomy.py, projects.py | 기존 process owner/취소/한도 재사용, 모드별 역할, native/Studio 쓰기 충돌 차단, 기존 자동 인수 경로 재사용 |
| EXTEND persistence/API | backend/store.py, main.py | hierarchy_state/hierarchy_tasks·비교 계획 SQLite, 기존 loopback/auth middleware하의 추가 API |
| EXTEND metrics | backend/execution.py + NEW usage_ledger.py | canonical 관측, reasoning/세션/출처, 누락·부분합·중복 제거·UTC 집계·JSON/CSV·비밀 masking |
| NEW comparison | backend/comparisons.py | A/B/C/D 동등조건 계획, 반복별 cyclic order, trusted fixture/예산/시간 제한·checkpoint coordinator, 품질/실측 gate, export |
| NEW future fixture runner | verification/hierarchy_benchmark.py, verification/fixtures/hierarchy-comparison | synthetic seed·독립 Git 복사·manifest·기존 engine의 bounded advance. 명시 허용 없이 실행 못함 |
| EXTEND web | frontend 기존 Overview/Agents/Settings/Usage, Develop/Tests/Retry/Autonomy controls | 모드·소유자·표준/실제 역할·원본 역할 분리·미확인/오류·gate·usage filter/export·4arm 계획과 결과 표시 |
| NEW test code | tests/test_hierarchy.py, test_usage_ledger.py, test_comparisons.py, tests/fixtures/hierarchy; frontend/verification/hierarchy_ui.py | 합성·오프라인 case와 향후 실제 API/browser driver만 작성, 미실행 |

Frontend 실제 변경: app/globals.css; components/{agent-settings,autonomy,job-detail,job-extras,
jobs,settings,test-profiles,workspace}.tsx; 신규 components/{hierarchy,hierarchy-usage}.tsx,
lib/{hierarchy,metrics}.ts, verification/hierarchy_ui.py.
개발/설계 문서 9종(hierarchy-reuse/design/ux/api/backend/frontend/metrics/verification/report),
ROADMAP, STATE, project.json도 갱신했다. 정확 목록·정적 snapshot은 `docs/evidence/hierarchy-static.json`.

## 안전·중복·모델 정책

Native 권한은 API confirmed로 켜지지 않는다. 기본 trusted feature는 off다. 운영자가 exact task ID/
config version/contract digest에 pin한 execute+metadata-write grant, native authority와 명시된
trusted isolation, ai/execute/edit·opt-in, clean/owned Git, fresh host process/lease 관측이 필요하다.
Studio `ai=True`를 임의 native argv의 sandbox 우회로 사용하지 않는다.

같은 단계의 실행 owner는 하나다. native 전체 범위를 넘긴 후 Studio가 Architect/Developer/
Reviewer/재작업 루프를 또 실행하지 않는다. Studio/MANUAL writer도 native 감지 프로젝트에서는
dirty/lease/외부 세션 UNKNOWN을 backend에서 차단한다. 읽기 전용 분석/검수와 일반 기존 프로젝트는
자기 정책을 유지한다. 원본 미커밋 변경을 덮어쓰거나 rollback하지 않는다.

명시 승인 mapping → 프로젝트 정책 → Studio 기본 역할 순서다. 존재하지 않는 agent나 alias를
임의 호출하지 않는다. native Orchestrator는 wrapper/START.md이며 가짜 TOML을 만들지 않는다.
Reviewer의 새 세션·실제 readonly 실행과 source/attempt hash를 역할 이름과 별도로 검사한다.
원본 policy가 model/effort/fallback을 선택하며 Studio 설정으로 덮어쓰지 않는다.

CLI exit0/REVIEW만으로 완료되지 않는다. 실제 native PM COMPLETED+workflow stages/PASS/result/
세션 독립성/current scoped source/정책/기준 SHA/evidence hash가 모두 맞을 때만 상위에 반영한다.
근거 무효화는 CONFLICT/STALE/NEEDS_REVIEW와 master demotion으로 남긴다. 필수 기능은 별도
runtime 검증 전까지 미검증이며 원본 PM의 수기 command가 테스트를 실제 실행했다는 증명은 아니다.

## 부분 구현·미지원·위험

- Native 한 단계 실행·resume 코드는 작성했으나 모든 실제 호환성은 NOT TESTED다.
  native result/next/approve의 자동 조작·전체 workflow 자동 replay는 제공하지 않는다.
- Native cancel CLI는 UNSUPPORTED. Studio가 소유한 job/process만 취소한다.
  외부 native child/lease 종료를 확인하지 못하면 취소 완료로 표시하지 않는다.
- 외부 Codex와 공유하는 원자적 lease 계약은 아직 없다. 신뢰할 host observer가 없으면
  UNKNOWN/BLOCKED이며 실제 Portfolio의 dirty 상태에서 자동 개발은 차단 대상이다.
- 비교 코드는 실행 checkpoint/plan/export까지 연결됐다. 실제 trusted host wiring·품질 evaluator의
  evidence 수집·native PM 단계와 동일 mandatory tests 증거 확보는 후속 인수 작업이다.
  기본 evaluator=None에서는 NEEDS_REVIEW이며 4arm 종단 완료를 주장하지 않는다.
- source scope는 exact 파일만 허용한다. 대규모/링크/범위 초과는 BLOCKED다. source SHA가 같아도
  dirty fingerprint·역할/정책/실행 설정이 다르면 이전 승인을 재사용하지 않는다.
- 실 토큰·호출수·비용·절감률·비교 성능·모델 지원/로그인·브라우저 rendering은 미측정/미검증.
  계측은 token/cost hard quota가 아니다. CPU/디스크 전용 hard quota·멀티유저/원격 운영도 미완이다.
- 일반 프로젝트 간 전역 dependency DAG/lease 프로토콜은 새로 구현하지 않았다. 기존 프로젝트별
  DAG·global worker cap·독립 root/DB records와 master-child binding을 재사용했다.
- Portfolio 자체 변경이 필요하면 별도 후속 작업이다: 구조화 capability/export, 공유 lease,
  안전한 native cancel/full-workflow contract. 이번에는 파일을 수정하지 않았다.

## 검증 기록과 다음 지점

허용된 정적 소스 읽기/AST parse/JSON parse/diff whitespace 확인만 수행했다. 종료코드와
실제 소스 hash inventory는 `docs/evidence/hierarchy-static.json`에 기록한다. AST 구문 파싱은
프로젝트 import/compile/typecheck 또는 테스트가 아니며 동작/보안 PASS를 증명하지 않는다.
프레임워크 테스트·통합·프런트엔드·실제 native·모델·benchmark·최종 독립 QA는 **NOT TESTED**.

다음 세션은 [hierarchy-verification.md](hierarchy-verification.md)의 명령과 인수 기준에서 시작한다.
먼저 새 오프라인 테스트·기존 전체 회귀·typecheck/build, 격리 API/UI, 독립 검수 순서로 검증한다.
원본 Portfolio 분석/설계를 처음부터 반복하지 않는다. 변경된 policy digest만 증분 확인한다.
EC2 조건은 기존 [ec2-plan.md](ec2-plan.md)를 재사용한다. 기존 포트폴리오 운영과 분리된
포트·DB·서비스 계정·비밀·백업/복구·인증 경계가 필요하며 실제 접속/설치/배포는 하지 않았다.

구현 종료 시점에는 검증 대기 변경이며 commit/push/merge를 실행하지 않았다.
이후 사용자의 **“깃허브 커밋 및 푸시”** 지시로 이 미검증 스냅샷의 commit/push만 별도 승인받았다.
테스트·최종 독립 검수·배포는 승인에 포함하지 않으며 IMPLEMENTED_PENDING_VERIFICATION을 유지한다.
