# HIER backend — IMPLEMENTED_PENDING_VERIFICATION

현재 변경은 코드·합성 fixture·향후 테스트 코드 작성까지만 수행했다. 모델 호출,
Portfolio CLI 실행(--help/import 포함), 위임 시험, 테스트/compile/typecheck/build,
서버 시작, benchmark, 최종 독립 QA는 **NOT TESTED / 실행 0**이다.
기존 AUTO 125 PASS는 이번 변경의 증거가 아니다. Portfolio와 기존 외부 환경은 수정하지 않았다.

## 구현 및 API

`backend/adapters.py`는 root를 매개변수로 받는 versioned registry와 Portfolio CLI v1
profile을 제공한다. 프로젝트 Python을 import하거나 실행하지 않고 bounded regular-file,
no-follow/hardlink 차단 reader로 policy/permissions/telemetry/AGENTS/native TOML을 읽는다.
프로젝트 파일은 데이터이며 권한 근거로 사용하지 않는다. 탐지·권장 모드·적용 모드·
지원 여부·NOT_TESTED/BLOCKED/UNSUPPORTED를 구분한다. 전문 TOML/plan·code·review·check
별칭은 wrapper workflow role과 구분하며, orchestrator는 실제 START.md prompt를 가리킨다.

`backend/hierarchy.py`는 SQLite hierarchy_state/hierarchy_tasks에 mode/config version,
contract hash, parent/child/job/native task identity, SHA/source snapshot, checkpoint,
evidence/usage/stop reason을 저장한다. 기본 등록은 STUDIO_MANAGED이다.
PROJECT_NATIVE는 Studio 분석/개발/테스트/검수/재작업의 중복 실행을 차단한다.
MANUAL은 사용자가 고른 단일 ai/review/test/build를 허용하고 자동 분석/orchestrate는 차단한다.
미해결 native 소유권은 모드와 무관하게 중복 실행을 차단한다.
native가 감지된 프로젝트는 STUDIO_MANAGED/MANUAL에서도 mutable ai/orchestrate를 제출하거나
실제 쓰기 phase를 시작하기 직전에 dirty/Git conflict, native lease metadata, trusted host
observer의 fresh external_sessions/native_leases/processes CLEAR를 다시 요구한다. UNKNOWN은
차단하며 기존 미커밋 파일을 정리하거나 덮어쓰지 않는다. readonly analysis/review와 native가
감지되지 않은 기존 Studio 프로젝트의 dirty-tree 동작은 유지한다.

표준 역할은 명시 승인 mapping > 프로젝트 역할 선언/실제 역할 ID > 기존 Studio 기본값
순서로 해석한다. native wrapper 모델/effort/fallback은 native policy를 그대로 사용한다.
Reviewer는 실제 read-only 실행 경로와 새 독립 session이 필요하다. 이름만 Reviewer인
writable native 역할은 승인할 수 없다.

계약 `docs/hierarchy-api.md`의 GET/PUT orchestration, POST inspect/plan/tasks,
GET tasks/detail, POST sync/cancel/resume를 main.py에 연결했다. 기존 Overview에 hierarchy,
Agents에 실제 role metadata를 추가했다. PM 소유 UsageLedger/Comparisons를 metrics/export와
comparison list/create/get/run/export에 연결한다. 인증/loopback/origin 정책은 기존 API와 같다.
PUT native mode는 현재 version과 정확 contract_digest 및 confirmed:true를 요구한다.

`reserve_master(app,goal,scope,base_binding)`는 실행 없는 Studio master envelope를 예약한다.
base_binding은 정확 base_sha/source_fingerprint이다. native child 제출은 같은 프로젝트,
scope subset, SHA/source/config version을 검증하고 양방향 parent/child를 저장한다.
일반 UI/API도 `POST /api/apps/{id}/orchestration/masters`로 이를 예약할 수 있다.
요청은 `{goal,expected_paths,base_binding:{base_sha,source_fingerprint},confirmed:true}`이다.
등록된 활성 프로젝트의 edit 권한을 요구하며 Studio metadata만 저장한다.

## 실행 경계 및 장애 대응

기본 feature gate는 꺼져 있다. HTTP 요청은 gate, authority, grant 또는 host observer를
만들 수 없다. 향후 trusted host 구성은 per-task execute/metadata_write grant, 정확 task ID,
contract_digest/config_version, `authority=native_cli_pinned`, 명시 trusted isolation과
프로젝트 ai/execute/edit/orchestration_opt_in을 모두 충족해야 한다. 현재 기본 서버에는
이 trusted 구성을 넣는 public API가 없다. Portfolio의 dirty 상태나 외부 Codex/lease
UNKNOWN이면 CONFLICT/BLOCKED로 닫는다. 감지나 confirmed:true는 실행 승인이 아니다.

실행 경로는 기존 Runner submit/queue/claim/timeout/output/process/resource limits를 재사용한다.
native argv를 ai=True로 보내 sandbox를 우회하지 않는다. 별도 native authority가 pinned adapter의
정확 init/resume/run argv만 허용하며 기존 execute(ai=False)를 사용한다. init/resume 뒤
자신의 정확 task JSON 한 파일만 metadata delta로 허용하고 나머지 source snapshot,
contract/SHA/metadata hash 및 fresh host process/lease 관측을 다시 검사한 후 current stage를 실행한다.
알 수 없는 dirty directory 요약은 허용하지 않으므로 일부 정상 프로젝트도 보수적으로 차단된다.
native CLI의 높은 난도 approve와 result/next/rework는 native operator 소유이며 Studio가 생성하지 않는다.

run exit0은 NEEDS_REVIEW이다. sync는 저장된 attempt/evidence hash·요청/SHA·실 source·prompt
binding·독립 session을 비교하고 STALE/CONFLICT/NEEDS_REVIEW를 기록한다. 원래 native
PM 결과가 없는데 PASS/COMPLETE를 만들지 않는다. native REVIEW는 sync-only이다.
외부 native PM이 이미 COMPLETED를 기록한 경우만 완료 동기화를 검토한다. 실제 workflow의
모든 stage PASS/result, 마지막 attempt와 result의 동일 바인딩, command/exit0/session,
현재 baseSHA·최종 developer/reviewer scoped source, 변경되지 않은 result/evidence hash,
실 role prompt·read-only Reviewer·서로 다른 session·complete stream이 모두 충족되어야
Studio task를 COMPLETED/verification PASS로 전이한다. 하나라도 부족하면 partial_reasons를
기록하고 NEEDS_REVIEW/CONFLICT로 유지한다. native result/next 자체는 실행하지 않는다.
master는 모든 child의 검증 완료·동일 binding·전체 scope coverage만 반영하며 job/usage를
추가하지 않는다. 재동기화에서 child 근거가 무효화되면 master도 NEEDS_REVIEW로 내린다.
cancel은 Studio가 가진 job/process만 중단한다. native cancel CLI는 UNSUPPORTED이다.
backend 재시작은 자동 재제출하지 않고 INTERRUPTED와 process ownership UNKNOWN을 저장한다.
resume은 fresh grant/관측과 종료된 이전 job을 요구하며 중복 실행을 막는다.

저장 telemetry의 허용된 metadata만 usage로 import한다. 원문 prompt/output/환경변수/키는
계측에 저장하지 않는다. source_identity는 project ID + native evidence path로 안정화하며,
evidence hash는 별도 무결성 필드다. token_semantics=codex_input_output_subsets_v1,
미보고 reasoning/model_calls/cost는 null이다. raw JSONL parser/EventStream은 추가하지 않았다.
현재 품질 판정과 사용량 관측은 분리한다. current stages와 native history의 rework.invalidated/
invalidated_stages에 저장된 실패·취소·재작업 attempt도 원본 evidence path/hash/metadata가
일치하면 과거 source의 현재 불일치와 무관하게 관측 토큰을 보존한다. 동일 evidence path는
중복 집계하지 않는다. 상충 복사본은 알려진 관측을 보존하면서 usage_complete=false로 표시한다.
attempt_kind는 initial/rework/UNKNOWN, implementation_attempt_kind는 primary/fallback이다.
근거 누락·잘못된 hash·기록 없는 취소 시도·읽기 한도 초과는 UNKNOWN execution row와
PARTIAL usage_coverage로 남겨 완전 총계를 차단한다. 알려진 부분합은 전체 사용량이 아니다.
원본 native record를 읽을 수 없으면 이전 관측을 보존하고 UNKNOWN coverage 행을 추가한다.
이 수집 범위는 저장된 제한 내 current/history 기록이며 기록되지 않은 실행은 UNKNOWN이다.
Studio ai_argv가 이미 선택한 requested_model/requested_reasoning/model_policy_source도
current phase에 기록한다. 모델·effort 선택 동작은 바꾸지 않으며 observed 값은 별개다.
금액·token hard cap은 기존 한계대로 미지원이며 새 유료 API/의존성/배포는 없다.

## 준비된 검증과 이번 정적 결과

`tests/test_hierarchy.py`와 `tests/fixtures/hierarchy/native-profile/**`는 원본 Portfolio를
참조하지 않는다. fixture CLI 함수는 실행하면 즉시 실패하도록 작성했다. fake executor spy가
init/run 의도와 synthetic metadata만 기록한다. 29개 테스트 함수(매개변수 사례 포함)에는 static detection/default,
digest confirmation, wrapper/alias/specialist, readonly Reviewer, native model 우선,
default gate, dirty/process/lease UNKNOWN, 계약 변경, 모드 중복 차단, MANUAL 단일 실행,
소유권/restart, cancel 미지원, symlink/hardlink, 임의 argv 차단, fake init→run,
evidence tampering, master/child scope, saved usage/source stale, 기존 기본 역할 회귀가 있다.
추가 회귀는 외부 native COMPLETED→child/master 완료 반영, REVIEW·result 누락·동일 session
미승격, 완료 후 result evidence tampering→상위 완료 취소를 준비했다. 실행하지 않았다.
native 감지 후 Studio/Manual 우회 쓰기 차단, 제출 이후 외부 session/lease 발생 재관측,
native 없는 기존 프로젝트 회귀도 코드로 추가했다. 실행하지 않았다.
계측 회귀는 실패한 historical rework/fallback의 stale source 토큰 보존, history 중복 제거,
누락·취소 UNKNOWN coverage, 상충 history 복사본의 부분합 보존을 추가했다. 실행하지 않았다.

정적 AST parse: PASS, exit 0 (표준 라이브러리 ast.parse로 소유 Python 8파일 텍스트만 파싱).
정적 source/diff 검토: 수행. 이는 import/compile 또는 실행 검증이 아니다.
테스트/CLI/서버/benchmark/독립 QA의 종료코드는 **미실행(null)** 이다.

다음 검증 세션에 명시 승인을 받은 뒤 검토할 명령(이번에는 실행하지 않음):

```sh
.venv/bin/python -m pytest -q tests/test_hierarchy.py tests/test_usage_ledger.py tests/test_comparisons.py
.venv/bin/python -m pytest -q tests
```

먼저 synthetic/fake-only 검증과 기존 기본 모드 회귀를 완료하고 독립 QA를 받아야 한다.
실제 native 실행은 별도 격리 fixture·fresh contract/source/grant/host observer 검증 후만 허용한다.
현재 기능은 IMPLEMENTED_PENDING_VERIFICATION이며 운영 배포 준비 완료를 주장하지 않는다.
