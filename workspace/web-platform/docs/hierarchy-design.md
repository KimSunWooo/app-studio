# Hierarchical Multi-Project Orchestration 계약

상태: **구현 handoff / 실행 검증 NOT TESTED**. 최종 작업 상태는 **IMPLEMENTED_PENDING_VERIFICATION**이다. 이번 범위에서 실제 테스트·compile/typecheck/build·모델 호출·제품 위임 실행 시험·benchmark·최종 독립 QA를 실행하지 않는다. 테스트와 실험 계획·코드 작성은 가능하다. Portfolio는 정적 읽기 전용이다. 세부 endpoint/필드·파일 소유권은 PM의 `hierarchy-api.md` 계약이 우선하며 아래는 구현이 보존할 의미·불변 조건이다. 재사용 근거와 실제 CLI 제한은 `hierarchy-reuse.md`를 따른다.

## 사용자·문제·핵심 범위

사용자는 여러 기존 프로젝트를 App Studio에서 인수·추적하는 운영 PM이다. 해결할 문제는 프로젝트마다 이미 있는 조정기를 무시한 이중 전체 분석·실행, 불분명한 파일 소유권과 외부 Codex 충돌, 다른 baseline의 증거를 섞은 완료 주장, 중복 계상된 토큰 비교다. 핵심 가치는 원본 정책과 모델을 보존하면서 필요한 하위 작업과 검증 가능한 근거만 연결하는 것이다.

MVP는 세 가지다. HIER-01 프로젝트별 실행 모드·실제 capability·차단 이유 관리, HIER-02 기존 실행기 위에 owner·DAG·baseline·증거 연결, HIER-03 provenance 있는 usage와 향후 A/B/C/D 비교 준비다. 신규 범용 agent 엔진, 역할 라우터·UI 디자인 재설계, 서버 제품 스택 전환, Portfolio 수정·명령 실행, 외부 세션 종료, 계정/결제/배포/Git 원격 변경은 비범위다. 기존 로컬 Web/SQLite/Runner를 유지한다. 모바일 앱 개발 규칙은 이 승인된 Web 인프라 변경에 새 Expo 앱을 만들라는 뜻으로 적용하지 않는다.

## 실행 구조·모드

```mermaid
flowchart TD
  PM[Studio PM: 목표·우선순위·공유 한도] --> P[프로젝트별 mode·owner·DAG·baseline]
  P --> N[PROJECT_NATIVE: 원본 프로젝트 조정 계약]
  P --> S[STUDIO_MANAGED: 기존 Autonomy + Runner]
  P --> M[MANUAL: 명시 단일작업·상태 추적]
  N --> R[상태·증거·usage의 읽기 projection]
  S --> R
  M --> R
  R --> PM
```

| 모드 | 선택 근거 | 실행 권한 |
| --- | --- | --- |
| PROJECT_NATIVE | 프로젝트가 조정 정책을 명시하고 그 계약을 해석할 adapter가 있음 | native가 지원하고 별도 승인·소유권·충돌 검사를 충족하는 단계만 전달. 지원 CLI의 guarded 실행 코드는 작성하되 Portfolio의 이번 실행은 read_only·CONFLICT로 차단 |
| STUDIO_MANAGED | native 조정 없음 또는 명시적으로 Studio 관리가 승인됨 | 기존 Autonomy/Runner/registry와 기존 승인·opt-in을 사용. native 정책이 발견되면 자동 fallback 금지 |
| MANUAL | 사용자가 역할·작업을 직접 선택 | 명시 단일 ai/review/test/build만 허용하고 자동 analysis/orchestrate/autonomy는 차단. 권한·native 감지 프로젝트의 writer 충돌 검사는 유지 |

native 디렉터리나 역할 TOML이 보인다는 사실만으로 실행 가능을 판정하지 않는다. 등록 결과에는 추천/요청/적용 mode, 실행 blocked 상태·사유, 근거 경로·해시, adapter/version, 기능별 capability가 있어야 한다. 지원·검증·현재 실행 가능 여부는 별개의 의미다(API의 capability supported/status/reason으로 표현). current Portfolio의 init/run/resume/status는 contract 지원·미검증이며 실행 불가다. 없는 native cancel/full-workflow-auto는 UNSUPPORTED다. 기존 등록의 STUDIO_MANAGED default는 자동 변경하지 않고 PROJECT_NATIVE 추천과 충돌 guard를 별도로 표시한다. 명시적으로 적용된 PROJECT_NATIVE는 read-import만 가능해도 보존하며 Studio 관리로 조용히 바꾸지 않는다.

adapter 메서드는 detect/capabilities/inspect/plan/submit/status/cancel/resume/collect_artifacts/collect_usage를 제공한다. Portfolio 전용 절대 경로를 고정하지 않고 versioned plugin/선언된 repository-bound entrypoint와 허용 contract hash에 결합한다. 지원된 init/run/status/resume 인자만 argv 목록으로 구성하며 shell 문자열·임의 script·가상 CLI 옵션을 허용하지 않는다. submit은 지원된 한 단계까지만 실행하고 REVIEW 후 멈춘다. native PM의 명시 result/next 없이 full workflow를 자동 진행하거나 Studio 자체 test/Reviewer를 덧붙이지 않는다. cancel은 native UNSUPPORTED와 owned Runner process 취소를 구분한다. collect 메서드는 source authority를 바꾸지 않는 bounded import다.

향후 실행 코드의 기본 gate는 `STUDIO_HIERARCHY_EXECUTION_ENABLED` off다. 이를 켜도 기존 project ai/execute/edit 권한, native opt-in, 명시된 scope, config/contract hash/source SHA/policy 바인딩, dirty/session/lease 충돌 확인, Runner claim과 baseline 재확인을 모두 충족해야 한다. 현재 Portfolio는 read_only이며 dirty/진행 중 외부 작업을 CONFLICT로 처리해 future write도 차단한다. 이번에는 gate를 켜거나 native 명령을 시험하지 않는다. native wrapper host process도 기존 Runner의 owned process 관리로 실행·중단·복구하도록 코드를 연결한다. wrapper에 새 permission authority를 자동 허용하거나 `ai=True`로 임의 argv sandbox를 우회하는 경로를 만들지 않는다.

Studio PM은 목표·프로젝트 우선순위·상위 의존성과 한도만 조정한다. Project Orchestrator는 그 프로젝트에서 필요한 단계 하나를 선택하고 정책에 맞는 역할만 사용한다. 단순 상태 조회·unchanged baseline·이미 유효한 분석에는 모델 0회다. 상위가 Inspector→Architect→Developer→Reviewer 전체를 실행한 후 native에게 같은 전체 workflow를 다시 시키지 않는다. 단계 결과는 요약·변경 파일·근거 pointer·남은 블로커만 위로 전달하며 전체 대화/전체 저장소 재전달을 기본값으로 삼지 않는다.

## ownership·DAG·baseline

구현 레코드는 최소한 프로젝트 ID/안전한 canonical repository identity, task ID와 parent, `owner`(Studio/native/manual), mode, dependencies, 허용 경로, 수용 기준, human gate, 승인 참조, 요청 revision, adapter/policy digest를 연결한다. task는 하나의 실행 소유자만 가진다. native task ID와 Studio job ID는 별도 namespace와 원본 참조를 가진다. 이름이 같은 프로젝트나 ID를 합치지 않는다.

1. 같은 프로젝트의 writer는 하나이며 같은 canonical repo/worktree의 다른 등록 ID도 충돌 대상으로 본다. ancestor/shared Git 경계와 기존 Runner claim을 우회하지 않는다. 하위 역할의 재귀 위임은 금지한다.
2. DAG는 자기 참조·없는 task·cycle·다른 프로젝트의 무권한 참조를 거절한다. dependencies의 필요한 근거가 동일한 현재 baseline에서 유효할 때만 다음 작업을 선택한다. 소유 파일이 겹치는 병렬 작업은 직렬화 또는 차단한다.
3. baseline은 HEAD SHA·branch·repository/worktree identity·source/dirty fingerprint·execution config fingerprint·policy/adapter digest·evidence revision을 포함한다. Git 불가/제한 순회/dirty 미확인은 UNKNOWN이며 빈 정상 baseline으로 취급하지 않는다.
4. submit 직전과 단계 전환 직전에 baseline을 다시 대조한다. 변경이 있으면 STALE/차단하며 기존 근거를 보존한다. 실행 전 baseline과 실제 종료 baseline을 모두 보관한다. 승인된 구현 자체의 변경은 해당 실행의 결과 baseline으로만 승계하고, 예상 밖 외부 변경은 자동 흡수하지 않는다.
5. 승인은 scope·task IDs·plan revision·paths·limits·baseline에 결합한다. 기존 승인된 범위를 반복 확인하는 새 인간 게이트를 만들지 않는다. scope/policy가 넓어지면 이전 승인을 확대 적용하지 않는다.

외부 Codex 충돌 확인은 fail-closed다. native active lease·외부 작업 신고·확인 불가능한 process identity·dirty baseline 불일치 중 하나라도 있으면 새 실행을 제출하지 않는다. PID 이름 검색 결과가 비었다는 이유로 유휴를 보장하지 않는다. 모든 writer가 참여하는 atomic lease가 없으면 안전한 전체 자동 진행은 UNSUPPORTED이며, 단계 실행 코드도 확인 불가능한 ownership에 대해 BLOCKED다. 외부 프로세스를 죽이거나 lock 파일을 지우거나 변경을 rollback하지 않는다. 이미 존재하는 읽기 상태와 근거 열람은 유지한다.

## 독립 검수·상태·증거 동기화

STUDIO_MANAGED는 기존 개발 job과 test job, 별도 read-only Reviewer job/session을 재사용한다. PROJECT_NATIVE는 native의 정책·실제 단계 증거를 가져오며 동일 test/Reviewer를 Studio가 자동 재실행하지 않는다. Reviewer는 작성자 세션 resume나 같은 session_id를 사용하지 않고 소스·정책·수용 기준·실제 테스트 command/exit·기준 hash를 대조한다. 네이티브 TOML 지침만으로 OS read-only를 보장하지 않는다. 해당 권한 capability와 실제 실행 근거가 필요하다. 검수 실패의 최대 2재작업과 이후 BLOCKED를 유지하며 모델 fallback으로 품질 FAIL을 지우지 않는다.

소스 원본의 authority를 유지한다. Studio 관리 프로젝트는 기존 Store/Autonomy가 원본이고 native 프로젝트는 native PM/task JSON이 원본이다. Studio 내부 문서/상태는 원본 경로·hash·revision·observed_at이 있는 projection이다. Portfolio 원본 task/CURRENT_STATE/AGENTS/설정을 Studio가 갱신하지 않는다. 상위 STATE/project 파일도 PM만 수정한다.

동기화는 bounded/no-follow/허용 경로 읽기 → schema·크기·ID·secret 마스킹 검증 → 원본 baseline/revision 재확인 → 동일 generation 원자 게시 순서다. 부분 실패면 마지막 유효 generation을 보존하고 STALE/UNKNOWN 및 실패 이유를 표시한다. 원본 file/test/history를 무제한 수집하거나 비밀·대화·인증 디렉터리를 읽지 않는다. 원본 근거가 제거/변경되면 이전 PASS의 유효성을 보류하며 기록 자체는 삭제하지 않는다. 중복 poll/동일 hash는 새 분석·실행·usage 증가를 만들지 않는다.

| 관측/검증 상태 | 의미 |
| --- | --- |
| NOT TESTED / native NOT_TESTED | 실행 증거 없음. 이번 변경의 모든 실행 검증은 여기에 해당 |
| BLOCKED | 권한·capability·충돌·필수 근거 부족. 성공으로 대체 불가 |
| FAIL | 실제 검증이 기준을 충족하지 못함. execution error와 quality failure를 따로 기록 |
| PASS | 해당 baseline의 실제 독립 검증 증거가 있는 개별 검사 결과만 |
| CHECKS_PASSED | 기존 자동 검사 상태. 인간 승인·출시·DONE과 별개 |
| IMPLEMENTED_PENDING_VERIFICATION | 이번 최종 변경 상태. 코드/문서 작성 뒤 실제 검증 대기 |

native의 COMPLETED/PASS와 Studio의 reviewed/completed를 무조건 1:1 변환하지 않는다. 원본 값, normalized status, 매핑 이유·근거 범위를 함께 둔다. CLI exit 0, PM의 수기 command, 모델 자기보고만으로 PASS를 만들지 않는다. Studio 실행 의도는 idempotency key로 연결하되 native CLI에 없는 인자로 전달하지 않는다. 응답 유실 후 외부 동작을 상태 조회 없이 재시도하지 않는다. 현재 Portfolio 실행은 전역 off/read_only/CONFLICT guard로 차단된다.

## 토큰 계측 계약

usage는 모델 호출의 leaf attempt 원본을 중심으로 저장하고 상위 project/run/arm은 참조 집계한다. 최소 provenance는 source kind(Studio JSONL/native evidence/manual fixture), app/task/job/run/phase/attempt/turn/session identity, 원본 evidence 상대 경로·hash, 관측 시각, 요청 역할·모델·effort와 관측 역할·모델·effort, parser/schema version, completeness/unknown reason이다. 기록된 토큰 외에 계정 청구량·컨텍스트 추정량을 사실처럼 만들지 않는다.

- `input_tokens`, `output_tokens`, `cached_input_tokens`, `reasoning_tokens`는 각각 nullable 비음수 정수다. bool/음수/잘못된 타입은 거절한다. 확인된 Codex 의미에서 cached는 input의 subset, reasoning은 output의 subset이다. `input + output` 총량에 cached/reasoning을 다시 더하지 않는다. 의미 불명확한 source는 total도 UNKNOWN이며, 보고된 subset이 parent보다 큰 경우 invalid observation으로 보존·차단 사유를 표시한다.
- 값 부재는 UNKNOWN/null이며 0으로 채우지 않는다. 관측된 값의 부분합과 field별 observed_attempts/expected_attempts·coverage를 분리한다. 한 phase의 완전한 report가 다른 phase/arm의 누락을 메우지 않는다. 금액/가격 근거가 없으면 비용은 UNKNOWN이다.
- canonical dedup key는 원본 실행 namespace + immutable attempt identity + event/turn identity다. 원본에 안정된 event ID가 없으면 검증한 evidence hash와 명시적 sequence/turn ordinal을 사용한다. 같은 identity의 다른 값/hash는 충돌로 표시하고 마지막 값으로 덮어 합산하지 않는다.
- JSONL `turn.completed` leaf를 합산한 phase summary, job summary, native aggregate, 상위 run totals를 동시에 더하지 않는다. 이미 leaf가 수집됐으면 summary는 교차 확인 전용이다. 안정된 leaf identity가 없는 집계는 aggregate-only source로 표시하고 leaf 완전 집계와 합치지 않는다.
- primary 오류 뒤 fallback, 재작업, 실패·취소 attempt의 관측 usage도 포함한다. 상태가 성공인 마지막 attempt만 남기지 않는다. 모델 미관측은 requested_model로 대체하지 않는다. 중단된 이벤트·누락 turn·원시 로그 제한으로 coverage가 불명확하면 incomplete다.
- Portfolio `usage`는 evidence 기반 task 내 dedup과 field별 관측 attempt 수를 제공하지만 row export/전역 중복 방지는 없다. 정적 importer는 task/history의 bounded attempt를 원본 pointer로 연결하고 중복 근거를 통합한다. 집계만 있으면 그 한계를 표시한다. 원시 agent 본문·환경변수·키를 usage 저장에 포함하지 않는다.

UI는 기존 Agents/JobDetail/Overview에 측정 총량·부분합·coverage·UNKNOWN 사유·원본 근거 링크를 표시한다. measured token savings와 예상 절감률을 혼동하지 않는다. 계측 자체는 토큰/금액 hard cap이 아니다. 상한을 실제로 강제할 수 없는 capability로는 강제 가능하다고 표시하지 않는다.

## 4-arm 비교 계획 (실행 금지)

아래 arm은 사용자가 고정한 정의다. 후속 benchmark의 세부 harness는 PM 최종 계약을 따른다. 현재 기록의 arm 상태는 모두 NOT TESTED이며 절감률/성능 수치는 없다.

| Arm | 처리 구조 | 검토하려는 차이 |
| --- | --- | --- |
| A | 단일 세션이 지정 task 수행 | hierarchy/전문 위임 없는 대조군 |
| B | 프로젝트 자체 orchestration | 프로젝트 정책·재사용 근거의 효과 |
| C | Studio managed: 기존 Studio 조정기로 역할 직접 위임 | 중앙 역할 분리의 비용·품질 |
| D | Studio PM → 프로젝트 조정 계약 → 필요한 기존 역할 | 상위 우선순위/상태 연결과 선택적 위임의 효과 |

네 조건은 같은 source snapshot(HEAD+dirty digest), 동일 task·범위·수용 기준·허용 근거·사전 컨텍스트, 같은 모델/effort 정책과 예산·timeout·재작업 한도, 같은 도구/환경·quality gate로 비교한다. 역할 분리 자체가 treatment인 경우에도 역할별 모델 정책을 고정해 모델 변경과 hierarchy 효과를 분리한다. 동일 snapshot의 별도 격리 사본을 사용하고 arm 간 소스·대화·캐시 산출물을 공유하지 않는다. 원본 Portfolio나 운영 작업 트리에서 실행하지 않는다. 현재 Portfolio의 read_only/CONFLICT와 이번 실행 금지 때문에 B/D native 실행은 BLOCKED이며, 승인된 격리 fixture와 future guard grant가 준비되기 전 실험 불가다.

모델 동등 통제를 위해 기존 정책을 덮어쓰지는 않는다. C는 기존 Studio 모델, B/D는 native 정책을 보존하며 실제 모델/effort 차이를 controls/differences에 기록한다. 같은 정책으로 통제할 수 없는 조건은 confounder가 있는 비교로 남기고 hierarchy 자체의 절감률을 발표하지 않는다. A의 실제 모델/effort도 같은 기준으로 기록한다.

실행 순서는 반복별 A/B/C/D cyclic rotation을 계획에 기록하며 동일 반복 횟수를 사용한다. 실제 cache token을 기록하고 warm/cold cache를 통제하지 못하면 비교를 유보한다. provider 캐시·부하·계정 한도를 통제하지 못하면 교란으로 명시한다. 첫 장애 뒤 조건을 바꾸고 유리한 성공만 남기지 않는다. 실패·중단·fallback·재작업·상위 조정·요약 생성 토큰까지 포함한다.

공통 quality gate는 기능별 인수 기준, 필수 회귀·권한·동시성·오류·데이터 정합성 검증, 금지 파일 변경 0, 독립 read-only Reviewer와 동일 baseline이다. 필수 미검증·심각 결함·범위 위반은 품질 비동등이다. 품질을 충족한 동등한 결과끼리만 input/output/total tokens, cached/reasoning subset, tool calls, elapsed, failures/reworks/fallbacks와 coverage를 비교한다. 누락 usage가 있는 arm의 완전 절감률은 UNKNOWN으로 둔다. baseline token 0/미관측이면 비율 계산을 하지 않는다. 비용/성능 우월성·인과 효과는 관측된 실험 범위를 넘겨 주장하지 않는다.

## 기존 화면 흐름·오류·데이터 최소화

기존 프로젝트 등록/Overview에서 감지 mode와 정책 근거 확인 → owner/DAG/다음 작업·차단 이유 보기 → 기존 승인 scope 안 실행 가능한 단계만 시작 → 기존 JobDetail에서 실제 결과와 usage 근거 확인 순서다. PROJECT_NATIVE의 미지원 기능은 UNSUPPORTED, 지원되지만 off/read_only/CONFLICT인 동작은 해당 BLOCKED 이유를 보여준다. 지원되지 않거나 차단된 기능에 가짜 실행 job/session/PASS를 생성하지 않는다.

화면은 기존 Overview, Settings의 관리 mode/capabilities, roadmap task 펼침, Agents/JobDetail usage로 한정한다. 서버/네트워크 오류 때 마지막 성공 snapshot과 시각을 보존하며 stale로 표시한다. GET/poll/새로고침/재시작은 모델을 호출하지 않는다. 오프라인 POST를 자동 재시도하지 않는다. keyboard focus·label·aria 상태와 기존 모바일 레이아웃을 유지하고 상태를 색만으로 구분하지 않는다. 내부 wrapper 명령/JSON은 진단 펼침에만 보인다. 경로·실행 주체·미지원 이유는 사용자의 실행 결정을 돕는 범위로 표시한다.

SQLite에는 안전한 상대 경로와 식별자·hash·요약·관측값만 저장한다. 원본 전체 대화·repository 복사·인증/키·환경변수 수집을 추가하지 않는다. 기존 secret masking·bounded tree·파일 경계를 재사용한다. 수익화·신규 유료 API·요금 추정·계정 등록은 범위 밖이며 현재 인증/provider/모델 설정을 변경하지 않는다.

## 구현 handoff와 테스트 가능한 인수 기준

| ID | 구현 책임·접점 | 작성할 검증 / 기대 결과 | 현재 결과 |
| --- | --- | --- | --- |
| HIER-01 | backend: project detection·mode/capability projection·guarded adapter 메서드 | native 발견 시 PROJECT_NATIVE 보존; 실제 CLI 지원은 supported_by_contract=true/verified=false, 없는 cancel/full-workflow는 UNSUPPORTED; off/read_only/CONFLICT에서 job 0·native 변경 0; MANUAL/Studio 모드가 명시 정책을 우회하지 않음 | NOT TESTED |
| HIER-02 | backend: 기존 Autonomy/Runner 위 owner/DAG/baseline metadata | cycle/없는 dependency/겹친 owner 거절; SHA 동일 dirty 변경도 STALE; 중복 등록 동일 repo 충돌; 외부 lease UNKNOWN이면 제출 0 | NOT TESTED |
| HIER-03 | backend: read-import·immutable evidence와 status sync | 원본 hash 변경·schema 오류·경로 탈출·부분 import에서 마지막 generation 보존; poll/no-op/restart가 신규 모델 제출 0; Portfolio task JSON 쓰기 0 | NOT TESTED |
| HIER-04 | backend: 기존 execution usage 확장·native importer | 같은 event/summary 재수입 합계 불변; fallback/rework 실패 포함; UNKNOWN 유지; cached/reasoning 재가산 없음; inconsistent identity/subset 거절 | NOT TESTED |
| HIER-05 | backend/frontend: API·기존 UI | mode·owner·capability·차단 이유·baseline·coverage 표시; native UNSUPPORTED에 자동 Studio fallback 없음; 기존 경로·접근성·오류 상태 유지 | NOT TESTED |
| HIER-06 | PM: 비교 계획/후속 harness 계약 | A/B/C/D 동일 snapshot·policy·quality gate, 모든 arm NOT TESTED로 생성; model/test/benchmark subprocess 호출 없이 계획만 저장 | NOT TESTED |
| HIER-07 | PM/후속 QA | 독립 Reviewer는 writer와 별도 session+read-only; 실제 명령/exit/hash 없는 PASS 거절; 이번 최종 상태 IMPLEMENTED_PENDING_VERIFICATION | NOT TESTED |

PM은 최종 endpoint/payload/소유 파일을 통합하고 backend/frontend에 동일 계약을 전달한다. 구현자는 기존 모듈을 확장하고 테스트 코드를 작성하되 이번에는 실행하지 않는다. Portfolio 수정이 필요한 항목은 DEFER 목록으로 보고한다. 정적 소스·문서 대조와 읽기 명령만 수행했으며 테스트 명령/exit code는 **미실행 / 해당 없음**이다. 후속 실행 승인이 주어진 뒤에만 단계별 검증과 최종 독립 QA를 수행하고 실제 결과로 상태를 갱신한다.
