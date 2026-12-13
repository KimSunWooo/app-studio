# HIER additive contract — IMPLEMENTED_PENDING_VERIFICATION

이번 세션은 구현·테스트 코드·계획만 작성한다. API 서버/CLI/native 실행기/모델/
benchmark/테스트/빌드/typecheck/최종독립QA를 실행하지 않는다. 모든 새 실행 경로는
기본 비활성이고 실제 Portfolio는 읽기 전용이다. 아래 응답은 계약이며 실응답 아님.

## Ownership

- Backend agent: backend/adapters.py, backend/hierarchy.py, backend/main.py,
  runner.py/autonomy.py/projects.py/store.py와 tests/test_hierarchy.py·fixture.
- PM: backend/usage_ledger.py, backend/comparisons.py,
  tests/test_usage_ledger.py/test_comparisons.py, verification/hierarchy_benchmark.py,
  계측/검증/최종 보고·STATE/project/ROADMAP. metrics.py/execution.py 수정이 필요하면
  PM과 소유권을 조율하며 같은 파일을 동시에 수정하지 않는다.
- Frontend agent: frontend/**(기존 사용자 변경 보존), docs/hierarchy-frontend.md.
  기존 Overview/Agents/Settings/Usage에 작은 패널로 확장한다.

## Project hierarchy

- `GET /api/apps/{id}/orchestration` → `{config,detection,roles,role_mapping,
  capabilities,ownership,conflicts,verification_status}`.
  `config`: `{version,mode,adapter_id,role_mapping,confirmed_at,contract_digest}`.
  mode = PROJECT_NATIVE | STUDIO_MANAGED | MANUAL. 기존 등록은 STUDIO_MANAGED 유지.
  `detection`: `{detected,recommended_mode,adapter_id,contract_digest,evidence,
  declared_policy,limitations}`. 감지가 적용/검증 성공을 뜻하지 않는다.
  `capabilities`: 각 operation의 supported/status/reason. CLI 미지원은 UNSUPPORTED,
  작성됐으나 미검증은 NOT_TESTED, gate로 실행 불가는 BLOCKED로 구분한다.
  `roles`: 실제 name/standard_roles/config_path/source/model/reasoning/readonly/
  invokable 정보. 별칭과 wrapper 역할·TOML 역할을 구분한다.
- `PUT /api/apps/{id}/orchestration` `{version,mode,adapter_id?,role_mapping,confirmed:true}`
  → 같은 view. 존재하는 역할·Reviewer 실 readonly 경로·모드·정확 계약 digest를 검증하고
  새 버전 저장. 이 변경이 외부 프로젝트 실행이나 native 문서 변경을 승인하지 않는다.
- `POST .../orchestration/inspect` `{}` → 같은 view와 안전한 문서/lease/Git 관측.
  모델/프로젝트 스크립트 호출 없이 bounded no-follow 파일 읽기만 사용한다.
- `POST .../orchestration/plan` `{goal,workflow?,difficulty?}` → `{mode,owner,
  adapter_id,scope,capabilities,plan,status,limitations}`. 실제 native CLI에서 지원하는
  단계를 초과해 계획하지 않는다. 현재는 선언 계약 기반 준비 결과이며 실행 검증 아님.
- `GET .../orchestration/tasks` → task 배열. task: `{id,parent_task_id,child_task_id,
  app_id,mode,execution_owner,scope,status,native_task_id,job_id,base_sha,
  source_fingerprint,contract_digest,config_version,checkpoint,evidence,verification,
  usage,conflicts,stop_reason,created_at,updated_at}`.
- `POST .../orchestration/tasks` `{goal,expected_paths,workflow?,difficulty?,
  parent_task_id?,confirmed:true}` → task. 필수권한·feature gate·계약/소스 바인딩·
  외부 세션/dirty/lease 충돌 검사 후 기존 Runner에만 제출한다. 현재 gate 기본 off.
- `GET .../orchestration/tasks/{taskId}` → task.
- `POST .../orchestration/tasks/{taskId}/{action}` (`sync|cancel|resume`) → task.
  sync는 native 기록·실 source/SHA/evidence를 대조한다. 명령 exit0은 COMPLETE가 아니다.
  cancel은 Studio가 소유한 process/job만 취소. native cancel CLI가 있다고 가정하지 않는다.
  resume는 native 실제 지원 명령과 checkpoint/프로세스 종료 확인 범위만 허용한다.

Native는 한 stage의 run→REVIEW가 실제 지원 계약이다. PM result/next를 자동으로
조작하지 않는다. 원래 실행기가 관리하는 단계의 Studio 설계/검수/재작업은 중복 금지.
기존 autonomy/일반 jobs도 모드/역할 해석 및 활성 native 소유권을 확인해야 한다.
프로젝트 자체 전문 역할과 모델을 글로벌 Studio override로 덮어쓰지 않는다.

실행 enable은 후속 검증 세션의 명시적인 trusted operator feature 설정에서만 한다.
API config의 confirmed나 native 감지는 IMPLEMENTED_PENDING_VERIFICATION을 VERIFIED로
변경하지 않는다. Studio sandbox를 우회하려고 임의 argv를 ai=True로 실행하지 않는다.
현재 Portfolio의 dirty 상태·외부 작업은 CONFLICT로 기록하고 쓰기를 차단한다.

## Metrics and comparisons

- `GET /api/metrics` 및 `GET /api/apps/{id}/metrics` query:
  `group_by=project|agent|task|parent_task|phase|attempt_kind|milestone|mode|day|week|month`,
  `since`, `until`, `mode`, `agent`. → `{schema_version,rows,groups,summary,unknowns,verification_status}`.
- 같은 path의 `/export?format=json|csv` → 실제 저장/수집된 allowlist metadata만.
- `GET /api/comparisons` → 비교 실험 배열.
- `POST /api/comparisons` `{name,snapshot:{app_id,base_sha,source_fingerprint},
  requirement,acceptance,required_tests,controls,fixture_root?}` → 비교 계획.
  plan만 저장하며 실행/clone/model/API 호출 없음. fixture_root는 이 실험의 private
  `<data>/comparisons/<id>` 하위만 허용하며 생략 시 그 경로를 예약한다.
- `GET /api/comparisons/{id}` → `{id,status,snapshot,requirement,acceptance,
  required_tests,controls,arms,results,comparison,unknowns}`.
- `POST /api/comparisons/{id}/run` `{confirmed:true}` → future guarded runner.
  기본 차단; 같은 스냅샷의 네 개 독립 fixture와 동일 품질 조건을 먼저 확인한다.
- `GET /api/comparisons/{id}/export?format=json|csv` → 관측 자료와 준비된 조건을
  구분한다. 미실행 결과는 UNKNOWN/NOT_TESTED, 절감률 null이다.

A = 단일 Codex, B = 프로젝트 자체, C = Studio 관리형, D = 계층형.
실제 벤치마크의 실행은 다음 세션까지 금지한다.

`backend/usage_ledger.py` public integration:

```
UsageLedger(store).collect(app_id=None, group_by='project', since=None, until=None, mode=None, agent=None)
UsageLedger(store).export(app_id=None, format='json', **filters)
```

기존 jobs/phases usage와 hierarchy native attempts를 canonical observation으로 정규화한다.
parent wrapper와 native child의 동일 session/attempt/evidence 실행을 한 번만 집계한다.
필드: project/parent/child/task/job/run/agent/phase/milestone/mode/attempt_kind,
requested+observed model/reasoning, input/cached_input/output/reasoning/total tokens,
model_calls/sessions/duration/reworks/review_attempts/first_review_pass/test+review outcome,
cost/currency/billing/source identity/completeness. 미관측은 null(UNKNOWN)이다.
total=input+output, cached는 input의 부분집합·reasoning은 output의 부분집합인
확인된 Codex 계약에만 포함 관계를 적용한다. 의미 불명확하면 total도 UNKNOWN.
상위 duration과 child duration, provider 비용과 API 추정/구독을 섞지 않는다.

`backend/comparisons.py` integration:

```
Comparisons(store, runner, hierarchy).list()
.create(payload) / .get(id) / .run(id, payload) / .export(id, format='json')
```

모든 실 arm은 기존 runner/hierarchy를 사용하며 네 번째 실행기를 만들지 않는다.
STUDIO_MANAGED baseline에는 기존 역할 모델을, native B/D에는 native 정책을 보존한다.
조건 통제가 불가능하면 difference/confounder로 기록하고 절감률을 발표하지 않는다.
