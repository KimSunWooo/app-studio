# 계층형 조정 UX handoff

작성: ux_designer · 2026-12-13. 상태: **IMPLEMENTED_PENDING_VERIFICATION**에 필요한 설계 산출물. UI 구현 완료의 증거가 아니다. 실행·화면 검증: **NOT TESTED**. 이번 세션에 브라우저 렌더링, 서버, 테스트, 빌드, typecheck, 실제 모델·native 위임, benchmark 및 최종 독립 QA를 수행하지 않았다.

기준은 `hierarchy-api.md`(endpoint/응답 우선), `hierarchy-design.md`, `hierarchy-reuse.md`, 기존 `design.md` 및 실제 프런트엔드 소스다. `docs/reuse.md`는 없으므로 역할별 최신 재사용 문서를 참조했다. 본 작업의 유일한 수정 대상은 이 문서다. STATE/project·Portfolio·기존 사용자 변경은 PM/각 소유자의 책임이며 수정하지 않는다. 구현 승인을 다시 요청하는 절차는 추가하지 않는다. 제품 사용 시 기존 실행 권한·정확한 scope 확인은 유지한다.

## 시각 방향과 선택

| 방향 | 기존 화면에 더할 표현 | 근거·한계 |
| --- | --- | --- |
| A. 근거 목록 — 선정 | 기존 warm-white/charcoal/mint 패널 안에 정의 목록, 작은 상태 배지, 접을 수 있는 근거·capability 표. 연결은 parent/child 텍스트 링크로 표시 | 실제 근거와 차단 이유를 먼저 읽을 수 있다. 기존 Overview/Agents/Settings/Usage와 컴포넌트가 같아 변경 범위가 작다. 복잡한 DAG 탐색은 제한적이다. |
| B. 연결 지도 | 같은 프레임 안에서 프로젝트·agent를 노드와 선으로 표시하고 우측 inspector 제공 | 많은 관계를 빠르게 훑지만 390px에서 관계/차단 이유가 가려지고 키보드 탐색이 복잡하다. 현재 API는 관계 배열이지 그래프 좌표 계약이 아니다. |

A를 사용한다. 새 앱·새 대시보드·새 내비게이션·전면 시각 재설계·별도 HTML/mock은 만들지 않는다. 기존 panel/notice/metadata/data-table-scroll/Loading/Empty/ErrorBox/Success/Modal 패턴을 확장한다. 외부 앱 이미지·아이콘·폰트·자산은 복제하지 않는다. 이 문서의 배치도는 구현 위치를 설명하는 텍스트이며 실응답 예시를 생성하지 않는다.

## 화면별 배치

| 화면 / 기존 소스 | 추가 위치와 읽는 순서 |
| --- | --- |
| Overview · `components/workspace.tsx` | 제목/오류 다음, 기존 `Autonomy` 바로 앞에 작은 **프로젝트 조정** 패널. ① 적용 모드·실행 차단 ② 감지/추천·owner ③ 최신 task/다음 단계 ④ 설정·관계·근거 펼치기. 기존 로드맵/최근 Git은 보존한다. |
| Settings · `components/settings.tsx` | 기존 프로젝트 권한 근처에 독립 **실행 모드** 폼. 기존 큰 Settings form 안에 form 중첩 금지. 아래 역할 매핑 요약 → capability → 기존 인수/자동 진행 설정. 저장 버튼·오류도 이 패널에만 적용한다. |
| Agents · `components/jobs.tsx`, `agent-settings.tsx` | 실제 역할 카드 위에 **역할 연결** 패널. 표준 책임→실제 역할→출처→선언 모델/추론→실행 지원 순. 기존 카드 상세 및 이력 유지. native 적용 시 Studio override 편집과 직접 역할 제출은 적용 정책/ownership에 따라 잠그고 이유를 표시한다. |
| Develop / JobDetail · `components/jobs.tsx`, `job-detail.tsx` | 지시 폼 위에 적용 모드·owner·차단 사유 한 줄. 기존 일반 AI/orchestrate/review 제출도 guard를 공유한다. task가 job_id를 제공할 때만 실제 결과로 연결한다. JobDetail 상단 facts 뒤 **상위·하위 작업**, 아래 phase evidence 뒤 **native 단계 확인**. |
| Usage · `components/jobs.tsx`, `resource-usage.tsx` | 기존 제목 다음에 **집계 조건**, 이어 **계층형 사용량** 표, 접이식 **A/B/C/D 비교**. 기존 실측 토큰·AgentUsage·ProjectResources·호스트 CPU/RAM·GPU 구역 유지. 서로 다른 출처의 수치를 합쳐 기존 값으로 교체하지 않는다. |

Overview 읽기 구조:

```text
프로젝트 조정                 [미검증] [실행 차단]
적용    Studio 관리          소유자   API 관측값 / 미확인
감지    원본 조정 있음       추천     원본 조정
사유    실행 기능 꺼짐 · 읽기 전용 · 충돌 (실응답 사유만)
최근 작업 / 현재 단계 / 다음 조치 / 마지막 관측
[설정 보기] [상태 갱신] [관계·근거 ▸]
```

현재 Portfolio 표시의 필수 문구는 **읽기 전용**, **미커밋 변경 있음**, **외부 작업 충돌**, **실행 차단**, **NOT TESTED · 실행 미검증**이다. source 근거가 없으면 외부 세션 수나 실행 여부를 지어내지 않고 `외부 작업 여부 미확인`으로 차단한다. 재관측 없이 clean/실행 가능으로 바꾸지 않는다. 현재 상태는 삭제·stash·reset·강제 잠금 해제로 해결하지 않는다.

## 모드 선택·확인 폼

UI 상태는 아래 다섯 축을 유지한다. `detected`는 mode enum이 아니다.

| 표시 라벨 | 데이터 / 동작 |
| --- | --- |
| 감지 | `detection.detected`, adapter_id, evidence. 참=`원본 조정 감지`, 거짓=`감지 안 됨`, null/실패=`미확인`. 감지 실패를 false로 치환하지 않는다. |
| 추천 | `detection.recommended_mode`. 추천만 표시하고 자동 선택·저장하지 않는다. |
| 요청 | 사용자 로컬 draft. `적용 전` 문구와 함께 표시. 이 API 계약에는 별도 영속 requested_mode가 없으므로 저장 성공 후 임의 서버 이력을 만들지 않는다. |
| 적용 | `config.mode`와 version/adapter_id/contract_digest/confirmed_at. 최초 저장된 프로젝트의 STUDIO_MANAGED를 유지하며 추천이 이를 덮어쓰지 않는다. |
| 차단 | capabilities/ownership/conflicts/verification_status 및 서버의 실제 reason. 적용 모드와 별도 표시한다. PROJECT_NATIVE 적용 + 차단 상태도 유효하다. |

모드 라벨은 `원본 조정(PROJECT_NATIVE)`, `Studio 관리(STUDIO_MANAGED)`, `수동 실행(MANUAL)`이다. Settings 데스크톱 폼은 상단 현재 적용/추천 두 열 → 전체 폭 mode select → adapter 읽기 값 → 역할 연결 표 → 변경 전후 확인 → 저장 순서다. select에는 간결한 세 옵션만 넣고 설명은 아래 항상 노출한다. Manual은 명시 단일 ai/review/test/build와 상태 추적을 제공하고 자동 분석/조정은 차단한다. 권한·충돌·외부 작업 경계는 유지한다.

1. `GET .../orchestration`으로 현재 version/contract/정책/role 목록을 읽는다. `원본 확인`은 `POST .../inspect {}`를 사용하며 모델·native CLI를 실행하지 않는 읽기 관측임을 설명한다.
2. mode와 실제 존재하는 역할을 선택한다. 목표/이름을 입력해 없는 역할을 만드는 자유입력은 없다. 역할 누락·Reviewer readonly 경로 미충족은 저장 오류/차단 사유로 표시한다. 역할 목록 재조회가 실패하면 이전 목록을 현재 목록으로 인정하지 않는다.
3. 같은 패널 안 확인 영역에 적용→요청 mode, adapter, config version, digest, 변경 역할, 적용 제외 사항을 표시한다. 체크 문구는 `모드·역할 연결을 확인했습니다.` 저장 문구는 `모드 적용`이다. 모델/경로/모드/계약이 바뀌면 체크를 해제한다.
4. `PUT .../orchestration {version,mode,adapter_id,role_mapping,confirmed:true}` 사용. digest는 표시·서버 검증 대상이며 계약에 없는 임의 요청 필드는 만들지 않는다. 성공 응답을 받은 후만 적용 값을 갱신하고 `실행 모드 설정을 저장했습니다. 실행은 차단 상태일 수 있습니다.`를 표시한다.
5. 버전/계약 충돌 응답이면 draft를 보존하고 `설정이 바뀌었습니다. 최신 기준을 확인하세요.` + `최신 설정 보기`. 자동 재전송/자동 mode fallback 금지. 서버가 반환한 validation detail을 필드와 연결한다.

모드 저장은 프로젝트 실행·native 문서 수정·글로벌 모델 override 허용이 아니다. feature gate를 이 폼의 체크박스로 켜지 않는다. 후속 trusted operator 설정과 검증은 별도 운영 범위다. current Portfolio는 적용 설정 저장 여부와 무관하게 읽기 전용·dirty/충돌 가드를 유지한다.

## 실제 역할·모델 출처

`roles[].name/standard_roles/config_path/source/model/reasoning/readonly/invokable`와 `role_mapping`을 그대로 사용한다. 아래 책임 라벨은 UI 분류이지 새 agent 별칭 등록이 아니다. `standardOrch`도 서버가 제공하는 표준 책임 key로 취급하며 임의 TOML 이름으로 실행하지 않는다.

| 책임 라벨 | native 정책 책임 / 실제 경로 구분 | UI 규칙 |
| --- | --- | --- |
| 조정 · standardOrch | orchestrator는 메인/wrapper 책임. 실제 orchestrator TOML 존재를 추정하지 않음 | 실행 역할 없음이면 `조정기(wrapper)`와 `직접 호출 불가`. 목록에 없는 역할을 생성하지 않는다. |
| 조사 · Inspector | inspector / inspector, 빠른 점검 check는 별도 책임·정책 | inspector와 check를 묶어 같은 모델인 것처럼 표시하지 않는다. |
| 설계 · Architect | architect 정책 역할·wrapper 설정 / 호환 alias plan | 둘의 경로/이름을 별도 표기하고 허용 adapter만 호출한다. |
| 구현 · Developer | developer / 호환 alias code | 지정 경로의 구현 책임. code 이름을 native CLI 인자로 임의 전달하지 않는다. |
| 검수 · Reviewer | reviewer / 호환 alias review | 작성자와 별도 job/session 여부 및 readonly 근거를 표시. 지침상 read-only와 OS 격리를 동일시하지 않는다. |
| 발행 · Publisher | publisher / publisher | 초안 책임만. 배포·게시·DB 변경 승인으로 확대하지 않는다. |

Studio 역할은 기존 registry의 실제 `product_planner`, `mobile_developer`, `backend_developer`, `qa_reviewer` 등 응답값으로만 연결한다. 같은 `qa_reviewer`가 조사/검수 책임을 가질 수 있으므로 책임 label만 보고 실행 이력을 합치지 않는다. 각 행은 **정책 책임 / 실제 이름 / wrapper·alias 유형 / 설정 경로 / 선언 모델·추론 / 모델 출처 / 호출 가능 / readonly 근거**를 제공한다. 출처가 없는 필드는 `미확인`, 모델 미지정이 확인된 경우만 `상속`이다.

native policy 요약에는 declared_policy, 관련 evidence 경로·digest, fallback 제한과 limitations를 접어 제공한다. 선언 모델과 usage의 observed model은 별도 항목이다. 관측이 없으면 `실행 모델 미확인`. native 모드의 전역/Studio override 입력은 읽기 전용이며 `원본 프로젝트 정책 사용`을 인접 표시한다. 저장된 Studio override가 있어도 native에 적용됐다고 표시하지 않는다. 기존 fallback 명시 재시도 정책을 유지한다.

## 작업 관계·소유권·단계 gate

Overview의 접이식 관계 목록은 `parent_task_id → 현재 task.id → child_task_id`를 텍스트 링크로 표시한다. 상세에는 app_id, mode, execution_owner, scope, native_task_id, job_id, base_sha, source_fingerprint, contract_digest, config_version, checkpoint, evidence, verification, conflicts, stop_reason, created_at/updated_at을 읽을 수 있다. parent/child가 없으면 `상위 없음`/`하위 없음`; 정보 누락/null은 `관계 미확인`이다. API에 없는 dependencies/여러 자식·노드 깊이를 추측하지 않는다. 다른 프로젝트 관계를 찾을 수 없으면 원본 ID만 남기고 끊어진 링크를 만들지 않는다.

scope는 허용 상대 경로·프로젝트 단위로 표시한다. 소유자 미확인, 외부 session/lease 충돌, 같은 경로 writer 충돌은 실행 차단이다. native owner인 작업에 Studio Inspector→Architect→Developer→Reviewer 전체를 중복 시작하지 않는다. 기존 Autonomy 시작/재개와 Agents/Develop/Tests의 실행 진입점도 mode·owner guard를 통과해야 한다. 단순 링크로 Develop에 도착한 것을 실행 권한 통과로 취급하지 않는다.

실행 준비는 `목표` textarea → `허용 경로` 줄별 입력 → 서버 지원 workflow/difficulty만 select → 선택한 상위 task → 현재 mode/owner/contract/권한/차단 요약 순서다. `계획 확인`은 `/plan`의 실제 반환 계획만 보여준다. `작업 제출`은 `/tasks {goal,expected_paths,workflow?,difficulty?,parent_task_id?,confirmed:true}` 계약을 사용한다. 계획 저장/조회 성공을 작업 실행으로 알리지 않는다. 현재 gate off로 제출은 disabled이며 이유를 폼에 계속 노출한다. future 제출 확인에는 목표·경로·상위 작업·적용 version/기준·한계의 마지막 확인만 사용한다.

| 상태 | 표시 / 다음 조치 |
| --- | --- |
| 대기/실행 중 | 실제 API status와 관측 시각. 추정 진행률·임의 완료시각 없음. |
| REVIEW | `단계 실행 종료 · 원본 PM 확인 대기`. phase 결과·세션·명령/exit·evidence·SHA/해시 읽기. exit0만으로 COMPLETE/PASS 금지. |
| COMPLETE 등 종료 | 서버 원문 status와 verification을 각각 표시. 검증 미수행이면 NOT TESTED를 그대로 유지한다. |
| CONFLICT | `충돌 · 실행 차단` + 실제 owner/scope/source 이유. 상태 갱신·근거 확인만 제공. 외부 작업 강제 종료/해제 없음. |
| STALE | `기준 변경 · 재확인 필요`. 이전 결과는 이력으로 보존, 현재 PASS·절감률에 재사용 금지. 최신 source/config/contract 비교 후 다시 확인. |
| interrupted / 복구 | `중단됨` + checkpoint·종료 확인 여부. resume capability와 서버 guard가 허용할 때만 `기준 확인 후 재개`; 현재는 off/미검증으로 잠금. |
| BLOCKED | 원인별 reason 목록과 가능한 읽기 조치. 권한·기능 gate·불명확한 lease를 하나의 일반 오류로 숨기지 않는다. |

native 한 stage의 `run → REVIEW → 원본 PM의 수기 result/명시 next` 경계를 표시한다. 본 API에는 native result/next 쓰기 endpoint가 없다. 따라서 UI에서 결과를 입력해 원본에 PASS를 쓰거나 다음 단계를 자동 제출하는 버튼을 만들지 않는다. **원본 결과 확인** 영역은 `결과 미기록 / 기록된 판정·작성자·근거 / 다음 단계 미확인`의 읽기 표현이며, 근거가 응답에 있을 때만 노출한다. API가 제공하지 않는 native 필드는 상세 evidence/limitations로 확인하도록 안내한다. `상태 갱신(sync)` 후 기록된 수기 결과를 다시 읽는다. 기존 Studio job의 운영자 검수 attestation 폼을 native task PASS 쓰기에 재사용하지 않는다.

`취소`는 Studio 소유 Runner process/job 취소와 native CLI cancel을 구분한다. native cancel=UNSUPPORTED이면 해당 버튼은 `원본 취소 미지원`으로 잠그고 owned Runner 취소가 별도 지원되는 경우만 그 범위를 명시한다. 브라우저 요청 취소·페이지 이탈을 프로세스 종료로 알리지 않는다. 실패한 submit/cancel/resume mutation은 상태를 먼저 조회하며 자동 재전송하지 않는다.

## Capability와 잠금 표현

각 기능 행: **기능 / 소스상 지원 / 검증 / 현재 실행 / 이유**. `supported=true`만으로 활성화하지 않는다.

| 원문 상태 | 짧은 라벨 | 버튼 처리 |
| --- | --- | --- |
| UNSUPPORTED | 미지원 | disabled + 구체적인 기능 부재 사유 |
| NOT_TESTED | 미검증 | 확인 배지 유지. 실행 작업은 현 gate로 disabled |
| BLOCKED | 차단 | disabled + 실제 gate/권한/충돌 사유 |
| null/응답 없음 | 미확인 | 실행 차단. 0·지원됨으로 치환 금지 |

feature gate는 **기본 꺼짐**이다. 문구는 `실행 기능 꺼짐 · 검증 전`이고 `이번 세션 실행 미검증`을 함께 제공한다. 읽기 inspect/sync도 서버 capability와 실제 안전한 import 범위가 허용할 때만 활성화한다. CLI 계약 지원 init/run/resume/status는 `소스상 지원 · NOT TESTED · 현재 차단`; native cancel/full workflow auto는 `UNSUPPORTED`. 단순 red badge 하나로 기능 부재와 미검증을 합치지 않는다. 항상 인접한 텍스트 reason을 두어 disabled 버튼의 hover tooltip에 의존하지 않는다.

## Usage 필터·관측·내보내기

기존 Usage 상단 작은 폼은 데스크톱에서 ① 프로젝트 / 역할 / 모드 ② 시작·종료 날짜 / 일·주·월 / 묶기 순서, 390px에서 한 열이다. 명시 `조회` 버튼으로 같은 조건을 API에 전송하고 현재 적용 조건을 표 위 한 줄로 표시한다. 날짜/시간은 사용자에게 UTC 경계를 함께 설명하고 서버 계약의 since/until 경계에 맞춘다. 시간대를 바꿔 같은 자료가 다른 기간으로 조용히 이동하지 않게 한다.

| 필터 | 계약 사용 / 한계 |
| --- | --- |
| 프로젝트 | 현재 프로젝트는 `/api/apps/{id}/metrics`, 전체는 `/api/metrics`. 다른 프로젝트 선택은 기존 등록 목록 ID 사용. 프로젝트 선택 UI가 없으면 현재 프로젝트 고정 표시; 미구현 검색/새 프로젝트 endpoint를 만들지 않는다. |
| 역할 | PM 추가 계약의 query `agent`로 서버 필터. 실제 관측/registry 역할 이름만 선택하고 별칭을 만들어 보내지 않는다. group_by=agent와 독립된 필터이며 조회·summary·JSON/CSV export에 같은 값을 전송한다. |
| 모드 | query `mode`; 전체 또는 실제 enum만. comparison arm A/B/C/D와 프로젝트 mode를 같은 select로 합치지 않는다. |
| 기간 | `since`, `until`; `일/주/월`은 group_by=day/week/month의 빠른 선택이다. 임의 최근 며칠 값을 실제 관측 범위처럼 표시하지 않는다. |
| 묶기 | project/agent/task/parent_task/phase/attempt_kind/milestone/mode/day/week/month 중 하나. 단일 group_by 계약이므로 일·주·월과 다른 grouping을 동시에 요청하는 다중 집계를 가정하지 않는다. 한쪽 선택 시 다른 컨트롤에 현재 기준 설명. |

표 기본 열은 그룹/모드/호출·세션/입력·출력·전체 토큰/시간/검증/관측 범위다. 행 상세에는 parent/child/task/job/run, 요청·실관측 모델/추론, cached input, reasoning output, 재작업/검수 시도/첫 검수/필수 테스트·검수 결과, 비용/currency/billing/source identity/completeness를 제공한다. 응답 필드만 사용한다. `total`이 없으면 frontend에서 무조건 input+output을 합성하지 않는다. cached는 input 일부·reasoning은 output 일부인 확인된 계약만 설명하고 부분합을 다시 더하지 않는다. parent wrapper와 native child의 중복 제거는 ledger 책임이며 UI는 source/coverage를 보여준다. duration 상위·하위 합산과 호스트 리소스 합산 금지.

`UNKNOWN/null → 미확인`, 실제 관측 `0 → 0`, 결과 배열 `[] → 기록 없음`, 일부 row 결측은 `부분 관측`. summary/unknowns/verification_status를 표 앞 짧은 notice로 제공한다. 금액 출처가 없으면 `비용 미확인`; 구독과 API 추정을 한 금액으로 합치지 않는다. 관측 비율의 분모가 없으면 퍼센트도 미확인이다.

`JSON 내보내기`, `CSV 내보내기`는 해당 metrics 실제 `/export?format=json|csv` endpoint와 적용된 서버 query(mode/since/until/group_by/agent)를 사용한다. 프로젝트는 per-app path, 전체는 global path로 조회·export 범위를 일치시킨다. 브라우저 sample blob/고정 fixture/mock 다운로드 금지. 응답 실패는 다운로드 실패를 알리고 이전 성공 링크를 새 자료처럼 재사용하지 않는다. 토큰/secret·원문 전체 prompt는 표시·export 대상에 추가하지 않는다.

## A/B/C/D 비교

Usage의 접이식 **실행 방식 비교** 안에 계획 목록/선택 → 조건 요약 → arm 표 → unknowns/confounders → 실제 export를 배치한다. 다른 실행기를 만드는 UI가 아니다. A=`단일 Codex`, B=`프로젝트 자체`, C=`Studio 관리형`, D=`계층형` 고정. B/D 원본 정책과 C 기존 Studio 정책의 차이를 조건표에 드러낸다.

계획 생성 폼은 `이름` → 같은 snapshot(app_id/base_sha/source_fingerprint) 읽기·확인 → `요구사항`/`수용 기준`/`필수 테스트` → `통제 조건` → `격리 경로(fixture_root)` 순서다. 경로는 제품이 허용하는 격리 범위만 서버 검증한다. `비교 계획 저장`은 POST `/api/comparisons`이며 실제 실행·clone·모델 호출을 뜻하지 않는다. 계약의 controls 구조를 임의 JSON schema로 새로 정하지 말고 FE는 API 최종 타입을 사용한다. 생성 UI의 세부 항목 지원이 없으면 읽기 조건만 제공한다.

arm 표 열은 방식 / 상태 / 품질 조건 / 테스트·검수 / 토큰 / 시간 / 비용 / 관측 한계. 미실행은 **NOT TESTED**, 관측값은 **미확인**, 절감률은 null로 유지한다. API comparison의 유효 판정이 없거나 source snapshot/요구사항/필수 테스트·독립 검수/통제 조건이 다르면 **조건 다름 · 절감률 비교 불가**를 표시하고 절감률 셀·그래프·추천 승자를 만들지 않는다. 일부 arm의 실패·차단·UNKNOWN을 0원/0토큰으로 두고 평균·절감률을 계산하지 않는다. 품질 기준이 같아도 frontend에서 임의 절감 공식을 추가하지 않고 실제 comparison 결과만 사용한다.

`비교 실행`은 현재 disabled + `실행 기능 꺼짐 · benchmark 미실행`. `/run {confirmed:true}`를 페이지 진입/계획 저장 후 자동 호출하지 않는다. 비교 JSON/CSV는 `/api/comparisons/{id}/export` 실API만 사용한다. 준비된 조건과 관측 결과를 구분하는 상태를 export 설명에도 표시한다.

## 시각 토큰·다크모드·한국어·접근성

기존 `globals.css`의 `--canvas/--surface/--raised/--text/--muted/--border/--border-strong/--accent/--success/--danger/--danger-bg`를 재사용한다. 최신 실제 CSS가 `design.md`의 과거 수치와 다르면 실제 토큰을 우선하며 이번 문서 때문에 전역 팔레트를 교체하지 않는다. **다크모드 필요**: 기존 테마 토큰으로 같은 정보 계층을 유지한다. 표/폼에 흰색 배경을 하드코딩하지 않는다.

추가 패널의 목표는 본문 14px/1.6, 보조 설명 12px/1.5, 제목 16px/1.4 600, 경로·SHA/수치 ui-monospace 12–13px다. 외부 폰트 추가 없음. 간격 4/8/12/16/24px, 기본 내부 padding 16–24px, 경계 1px·radius 6–10px를 따른다. 기존 작은 모바일 font 규칙이 새 패널에 적용되어 판독성이 낮아지지 않도록 해당 패널만 명시한다. 이 문서에서 대비를 실제 측정했다고 주장하지 않는다.

390px: 기존 좌우 16px 작업 면, 패널 내부 16px, 폼 한 열, 버튼 줄바꿈/전체 폭, badge wrap. 긴 ID/경로는 `min-width:0; overflow-wrap:anywhere`. 관계 목록은 들여쓰기 12px 이내이며 3단계 이상은 펼치기로 깊이를 제한한다. 표는 패널 내부 수평 스크롤과 accessible name/안내 제공; 페이지 가로 스크롤 금지. 핵심 상태·차단 이유·다음 조치는 표 바깥에서도 읽을 수 있다. 고정 바닥 버튼이 오류를 가리지 않게 한다.

짧은 라벨: `실행 모드`, `감지`, `추천`, `요청`, `적용`, `소유자`, `미검증`, `실행 차단`, `기준 변경`, `원본 확인`, `상태 갱신`, `근거 보기`, `모드 적용`. 버튼 4–10자 정도를 목표로 고정 폭을 두지 않는다. `원본 프로젝트 조정 정책을 확인하지 못했습니다` 등 긴 한국어 오류는 두 줄 이상 허용하고 생략하지 않는다. 실제 이름·원문 enum은 상세에서 복사 가능하게 제공하며 과도한 영문 ALL CAPS를 기본 label로 사용하지 않는다.

AA 대비 목표(본문 4.5:1), 상태 색+원문 코드/짧은 한국어+아이콘을 사용한다. 입력은 visible label/설명/field error 연결. enabled 버튼 최소 40px, 모바일 터치 44px 목표, 2px 포커스와 offset 유지. disabled 이유는 인접한 텍스트와 aria-describedby로 연결하고 tooltip에만 넣지 않는다. 관계는 의미 있는 링크 텍스트/목록, 표는 caption/th scope 사용. 저장/오류/상태 전이만 aria-live=polite; polling 숫자·전체 로그를 계속 읽지 않는다. 실행 확인 modal을 사용하면 기존 Modal의 focus trap·Esc·돌아올 포커스를 유지한다. 200% 확대·키보드만 사용·reduced motion 대응은 후속 검증 대상으로 남긴다.

## 정상·빈·오류·로딩 계약

| 조건 | 화면과 조치 |
| --- | --- |
| 정상 응답 | 관측 시각·출처·적용 config·task status·verification을 각각 표시. 저장 성공과 실행 가능/PASS를 합치지 않는다. |
| 최초 로딩 | 패널 제목과 `조정 설정 조회 중…`/`사용량 조회 중…`, aria-busy. 값에 0이나 Studio 관리 성공 배지를 먼저 넣지 않는다. |
| 재조회 중 | 직전 값 유지 + `갱신 중`·마지막 관측. 기준을 확인할 때까지 실행 mutation 잠금; 단순 자동 저장 없음. |
| 빈 task/usage/비교 | `위임 기록 없음`/`관측 기록 없음`/`비교 계획 없음`. 실제 API 빈 배열에만 사용. 새 프로젝트/실행 유도 샘플 arm 수치 없음. |
| null / 결측 | `미확인`. field별 unknown reason이 있으면 표시. 빈 배열·관측0과 구분한다. |
| 401/403 | 기존 인증 흐름 또는 `권한 부족`+설정 링크. 폼 draft 보존 범위는 인증 정책 준수. 권한이 있다고 낙관 표시하지 않는다. |
| API 실패/연결 끊김 | 기존 ErrorBox + 읽기 `다시 조회`. 이전 값에 `오래된 관측` 및 마지막 시각. 실행 금지. mutation 자동 재시도 없음. |
| 저장/submit 충돌 | 정확한 사유·현재 기준·draft 보존·최신 조회. dirty를 자동 정리하지 않는다. |
| export 오류 | 다운로드 실패 표시. 로컬 예시 JSON/CSV로 대체하지 않는다. |

## PM 인계와 다음 단계

근거: 기존 Overview는 Autonomy/최근 작업/정책 문서, Agents는 실 TOML·모델 출처/상세 폼, Settings는 권한·override·Autonomy 설정, Usage는 실측 ledger/agent/resource 표를 이미 제공한다. 이 구조에 작은 패널을 넣으면 mode/ownership을 모든 실행 진입점에서 확인할 수 있다. 비교와 native 단계는 새 전체 실행 흐름 대신 읽기 projection과 기존 Runner 결과에 연결한다.

계약 한계: requested_mode는 로컬 draft이며 영속 필드가 없다. native 수기 result/next 쓰기 API가 없다. 다중 group_by가 없다. API의 task 관계는 명시 parent/child ID 범위다. agent 서버 query·export 필터는 PM의 추가 계약으로 이번 구현에 포함한다. FE는 없는 endpoint·필드·역할·실행 지원을 합성하지 않는다. UI를 좁게 구현하고 계약 확장이 필요할 때 PM에게 전달한다.

정적 열람 명령: `cat`, `head`, `sed`, `rg`, `git status --short`. 상태 문서/실제 소스/API 계약 열람 완료. 이 문서 작성 자체는 실행 검증이 아니다. 테스트/브라우저/접근성/390px·다크 렌더링/실API export/native REVIEW 복구/실모델/benchmark/최종 독립 QA 명령: **실행 안 함**, 종료코드 **N/A**, 결과 **NOT TESTED**(이번 세션 금지). 과거 AUTO PASS 기록은 새 HIER 변경의 증거로 사용하지 않는다.

다음: FE 담당이 `hierarchy-api.md` 최종 계약과 이 문서대로 기존 화면만 확장하고 `hierarchy-frontend.md`에 구현/미구현·정적 대조 한계를 기록한다. 후속 허용 세션에서 실제 API·390/light/dark·긴 한국어·키보드·200%·권한/STALE/충돌·export·복구를 검증한다. 실행 gate는 현재 off를 보존한다. PM 최종 상태는 **IMPLEMENTED_PENDING_VERIFICATION**이며 출시/실행 검증 PASS가 아니다.
