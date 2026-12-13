# HIER 계측·4방식 비교 — IMPLEMENTED_PENDING_VERIFICATION

작성일 2026-12-13. 이번 변경의 모델·벤치마크·테스트 실행 결과는 없다.
아래 산식과 fixture의 숫자는 코드 계약이며 실측 절감률이나 비용이 아니다.

## 기존 기능과 연결

| 판정 | 기존 구현 | 이번 연결 |
| --- | --- | --- |
| REUSE | `execution.py` 기존 3개 TOKEN_FIELDS와 `aggregate_usage/phase_usage` | 기존 `/usage` 소비자 계약 유지. reasoning은 별도 OBSERVED_TOKEN_FIELDS로 확장 |
| EXTEND | `runner.py` 기존 Codex JSON 이벤트 처리 | `observe_usage_event`를 호출해 phase별 session/turn 식별자와 실제 관측값 저장. 새 subprocess 없음 |
| REUSE | Portfolio `telemetry.py` EventStream과 attempt JSON, `usage_report` 원본 의미 | 외부 모듈 import·스크립트 실행 없이 Adapter의 검증된 attempt metadata만 읽음 |
| EXTEND | SQLite jobs/phases 및 hierarchy_tasks.usage | `usage_ledger.py` canonical row·중복 제거·부분합·UTC 집계·export |
| REUSE | `metrics.py` GPU/리소스 샘플과 기존 Usage UI | 리소스와 모델 토큰을 별도 표시, GPU 값에서 토큰/비용을 추정하지 않음 |
| NEW | `comparisons.py`, `verification/hierarchy_benchmark.py` | 조건 계획·격리 복사·bounded checkpoint 실행·품질 동등성 gate. 실행은 기본 꺼짐 |

호출: 기존 Runner 이벤트 → 기존 phase persistence → UsageLedger 읽기 집계.
Native Runner envelope → Adapter.collect_usage의 원본 attempt row → 같은 ledger.
부모/master는 상태 envelope이며 token observation이 아니다.

## 관측 계약

Canonical row는 project/parent_task/child_task/hierarchy_task/native_task/job/attempt/session,
mode/agent/phase/milestone/attempt_kind, requested/observed model·reasoning, timestamp,
input/cached_input/output/reasoning/total, provider model_calls, cli_invocation_id,
duration, rework, test/review/first-review 결과, cost/currency/billing/source_identity,
token_semantics/usage_complete/issues를 보존한다. 원본에 없는 필드는 null이다.

`model_calls`는 provider가 보고한 요청 횟수만 사용한다. CLI 실행 수·완료 turn 수·tool call
수를 모델 호출 수로 치환하지 않는다. 네이티브 텔레메트리에 호출 수가 없으면 UNKNOWN.
observed model·effort가 없으면 requested 값으로 채우지 않는다. CLI stream에 session이 없으면
세션 수도 UNKNOWN이다. 고유 CLI invocation은 별도 집계한다.

확인된 `codex_input_output_subsets_v1`에서 total = input + output.
cached_input은 input 일부, reasoning은 output 일부다. 네 값을 모두 더하지 않는다.
포함 관계·reported total이 모순되면 CONFLICT/total UNKNOWN으로 남긴다. 의미가 확인되지 않은
provider 값의 total도 UNKNOWN이다. 이 포함 관계는 원본 Portfolio telemetry 처리와
[공식 Responses usage 계약](https://developers.openai.com/api/reference/resources/responses/methods/create),
[공식 SDK ResponseUsage 구조](https://github.com/openai/openai-python/blob/main/src/openai/types/responses/response_usage.py)를 대조했다.
이는 현재 설치된 CLI/모델의 실제 동작 검증을 대신하지 않는다.

Codex 구독 비용은 API 비용으로 환산하지 않는다. 실제 provider_reported 비용·통화가 있고
구독 청구가 아닌 경우만 합산한다. 혼합 통화·미확인 비용은 UNKNOWN. 단가표/추정 환율 없음.

## 중복·누락·시간

- Native identity = 프로젝트 + 원본 evidence/attempt 경로. 같은 해시라도 다른 실제 실행은 별개다.
- 같은 session의 Studio mirror와 native leaf가 함께 있으면 검증된 native leaf만 사용한다.
- 같은 source identity의 값이 충돌하면 합산하지 않고 CONFLICT. 부모 envelope는 제외한다.
- Studio turn ID/turn index 재전송은 중복 제거하고, 같은 usage 숫자의 다른 turn은 보존한다.
  response/turn 이중 포맷에서는 turn을 authoritative로 사용한다. stream ID/index가 모두 없는
  sequence-only 이벤트는 관측 부분합만 제공하며 완전 집계라고 주장하지 않는다.
- 하나의 미완전 row가 있으면 total은 null. known_sums와 coverage reported/expected는 별도다.
  실제 보고된 0은 0이고 미보고는 null이다. 관측 기록이 없으면 계측 성공 0건으로 만들지 않는다.
- 일/주/月은 UTC, 주는 ISO week. since 포함/until 미포함. 날짜 필터에서 시각 미상 row 제외 수를 표시한다.
  미상 row가 기간 밖이라는 증거가 없으므로 해당 기간 총계는 UNKNOWN으로 낮추고 known_sums만 유지한다.
- phase/attempt duration은 고유 invocation마다 한 번만 더한다. 부모 wall time과 더하지 않는다.
  전체 업무 wall time은 experiment checkpoint 시각과 구분하며 CPU 사용 시간과도 다르다.
- 첫 검수 통과율은 실제 보고된 task별 boolean만 사용한다. 같은 task의 turn 반복으로 가중하지 않는다.
  증거가 없으면 rate UNKNOWN, 검수 CLI exit0을 검수 PASS로 취급하지 않는다.

Native current+history invalidated stages의 failed/cancelled/rework attempt도 원본 path/hash로
usage를 따로 검증한다. 과거 source가 현재와 다르다는 이유로 이미 발생한 usage를 삭제하지 않는다.
품질 verification_status와 usage evidence_status는 다르다. 원본 attempt가 누락/변조/절단된 경우
UNKNOWN observation과 usage_coverage를 남기며 마지막 성공 시도만 집계해 낮은 총량으로 만들지 않는다.
initial/rework와 primary/fallback은 별도 축이다. model_policy_source도 requested/observed와 구분한다.

집계: project/agent/task/parent_task/phase/attempt_kind/milestone/mode/day/week/month.
필터: project path API, agent, mode, UTC since/until. GET/export가 같은 필터를 사용한다.
CSV는 복합 필드를 JSON cell, null을 UNKNOWN으로 표시하고 수식 시작 문자를 escape한다.

## 비교 실행 계약과 미완료 경계

A 단일 Codex 구현 + 공통 필수 테스트·독립 검수, B 프로젝트 native workflow,
C 기존 Studio orchestrate, D Studio master metadata envelope → native workflow.
공통 품질 평가 비용도 각 arm에 포함하며 숨기지 않는다. D는 B에 없는 중복 Architect/Reviewer를
추가하지 않는다. master metadata가 모델을 호출하지 않으면 그 자체 토큰을 임의 생성하지 않는다.

동일 Git SHA·소스 지문·요구·인수 기준·필수 test argv·condition digest를 계획에 고정한다.
각 반복/arm은 별도 `.git` 디렉터리와 등록 프로젝트를 갖는다. linked worktree, 원본 프로젝트,
외부 경로, 기존 fixture 덮어쓰기, 클라이언트가 제출한 결과·권한 grant는 거부한다.
실험 최대 반복10, 시간3600초, job12. 작은 budget으로 끝까지 못 가면 중단하며 늘려 성공 처리하지 않는다.

`Comparisons.run`은 trusted host의 `benchmarks.enabled`와 fixture bindings가 있어야 동작한다.
한 요청에서 checkpoint 하나를 진행하고 기존 Runner/Hierarchy에만 제출한다. 이미 제출한 job을
다시 제출하지 않는다. HTTP confirmation은 trusted enable을 대신하지 않는다. 실행 UI는 비활성이다.
Native는 실제 지원하는 한 stage run→REVIEW에서 멈춘다. native PM의 result/next/approve를
대신 생성하지 않는다. 실제 완료·모든 근거를 읽기 sync한 경우에만 다음 비교 단계를 진행한다.

각 arm 결과는 dedicated fixture의 실제 canonical usage와 기존 엔진의 테스트/검수 근거를 사용한다.
품질 평가기는 trusted host callback이며 HTTP로 PASS/observed controls를 입력할 수 없다.
evidence 파일 해시, 현재 SHA·지문, condition digest, 실제 mandatory argv가 일치해야 한다.
model/effort는 callback 주장과 실제 ledger 관측도 대조한다. **품질 평가기의 검증용 host 연결과
현재 native 단계별 PM 전이·필수 테스트의 동등한 evidence 확보는 다음 세션 인수 작업**이다.
기본 evaluator=None이므로 증거 없는 결과는 NEEDS_REVIEW이며 완료율/절감률을 만들지 않는다.

모든 arm/반복이 실제 목표 완료·필수 테스트·독립 검수·unresolved defects 0을 충족하고
실제 model/effort/environment/context/cache 조건까지 같아야 token savings를 계산한다.
정책상 역할별 모델이 다르면 이를 덮어쓰지 않고 confounder로 남겨 비교를 유보한다.
컨텍스트/캐시가 통제되지 않으면 절감률 null. 실패한 저토큰 결과는 효율 개선이 아니다.

전체/성공 업무당 토큰·재작업 비중·단계별 사용량·검수 시도/첫 통과·결함·테스트 수·시간을
관측 가능한 범위에서 보존한다. 중복 모델 호출, context reuse의 인과 효과, orchestration 자체의
추가 토큰 overhead는 식별 가능한 실측 phase·실험이 없으면 UNKNOWN이며 D-B 전체 차이를
곧바로 overhead로 해석하지 않는다. 현재 성공률·성능 개선율·절감률 실측값은 없다.
