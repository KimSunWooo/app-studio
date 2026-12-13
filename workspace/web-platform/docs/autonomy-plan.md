# 자동 인수·로드맵·자동 진행 계약

상태: 2026-12-13 승인된 Web 추가 기능의 구현용 설계. 대상 사용자는 기존 로컬 프로젝트를 Web에 등록해 이어 개발하는 단일 운영자다. 코드·문서·Git·테스트의 불일치와 다음 작업 선택 비용을 줄인다. 핵심 가치는 현행 근거에서 현재 상태와 실행 가능한 다음 작업을 만들고, 승인한 범위 안에서 검증까지 연결하는 것이다. 스택은 현재 Next.js/FastAPI/SQLite를 유지한다. 기존 Web 확장이므로 모바일 앱 기본 스택을 적용하지 않는다.

## 범위와 흐름

MVP 기능은 세 묶음이다: (1) 기존/신규 등록 프로젝트의 증분 인수 및 근거가 있는 표준 내부 문서, (2) Inspector→Architect→별도 Reviewer로 검증한 구조화 로드맵, (3) 명시 승인한 로드맵의 구현→실제 테스트→read-only review→제한 rework와 다음 작업 선택. 설정·상태·중단·복원 UI와 운영 문서는 이 흐름에 포함한다.

기존 등록 ID나 신규 등록 완료 → 정적 evidence와 baseline·8문서 갱신 → 변경 없으면 모델 0회 → ai 권한과 명시 analysis 옵션 확인 → Inspector → Architect → 별도 Reviewer → 스키마/경로/근거 검증 → 내부 문서·로드맵 버전 게시 → 사용자가 scope/limits 확인 후 자동 진행 승인 → 의존성이 충족된 task 선택 → 기존 Runner 구현 job → 설정된 실제 test jobs → 별도 review job → 결과·다음 선택 저장. 검사 중 source가 바뀌면 STALE로 끝내고 최신 baseline 재분석을 예약한다.

비범위: 원본 문서 자동 덮어쓰기, 새 실행 엔진·모델/추론 변경, 계정·결제·외부 연락, Git commit/push/remote write, 실제 EC2 접속/배포, 승인 게이트 자동 통과, 출처 없는 비용/운영지표. 원본 문서 export/write는 정확한 경로·내용·ETag를 제시한 별도 승인 없이는 불가하다. 내부 분석 산출물을 앱 원본 `STATE.md/project.json`에 쓰지 않는다. 수익화는 기존 로컬 기능 범위이며 이번에 요금제/유료 API/과금 수집을 추가하지 않는다.

## 분석 및 baseline

Trigger는 초기 등록, 기존 등록의 최초 접근/재개, 수동 갱신, Web 파일 저장, 외부 파일/Git 변경 감지, 기존 job/test/review 완료, 백엔드 재시작이다. 등록되어 있고 보관되지 않은 프로젝트를 주기적으로 제한된 fingerprint로 확인한다. API read가 모델 호출을 직접 수행하지 않는다. 프로젝트별 debounce 기본 2초, 모든 trigger reason을 합치고 실행 중에는 dirty generation 하나만 예약한다. job 완료 이벤트는 source가 같더라도 새로운 검증 증거가 있으면 analysis input 변경이다.

baseline은 `source_fingerprint(v2)`, 안전하게 확인된 `git_sha|null`, Git dirty/identity/availability, source document별 content hash/version, `execution_fingerprint`, 최신 test/review job ID·exit·검증 상태·fingerprint와 collector/schema version의 digest다. Git SHA만으로 no-op 판단하지 않는다. 동일 baseline 재요청은 `unchanged` event와 이전 산출물을 반환하며 모델 호출은 0회다. 원본이 없는 항목은 null/unknown과 사유를 보존한다. 입력이 너무 크거나 fingerprint가 불완전하면 BLOCKED다.

분석 상태는 `idle|debouncing|queued|running|current|stale|blocked|failed|interrupted`와 모델 단계의 `AWAITING_PERMISSION`을 구분한다. 모델 권한과 무관하게 bounded snapshot·실제 job facts·8문서의 확인된 사실/UNKNOWN은 갱신한다. 모델 미분석 산출물은 `deterministic/unreviewed`로 표시하고 모델 검증 완료로 게시하지 않는다. generation의 시작/게시 직전 baseline을 비교하고 달라지면 STALE다. 이전 current 문서도 역사로 남기되 “현재 검증됨”으로 표시하지 않는다. Inspector/Architect/Reviewer는 source 읽기 전용이며 출력은 기존 job stdout의 구조화 payload로 수집한다. Reviewer 별도 job·session과 근거 참조가 없으면 모델 검증된 버전 게시 불가. 알 수 없는 값, 충돌한 문서 주장, 실행되지 않은 테스트를 명시한다.

## 데이터와 내부 문서

현재 SQLite에 app_id FK로 추가하며 파일 기반 shadow DB를 만들지 않는다. 기존 app/jobs/events/approvals 행과 ID를 재사용한다. 아래는 논리 모델이며 실제 table/JSON 분리는 구현 계약에 맞춘다.

| 레코드 | 필수 데이터 |
| --- | --- |
| Analysis generation | id, app_id, generation, status, triggers, baseline, started/finished, inspector/architect/reviewer job IDs, unknowns, error, published_version |
| Artifact version | app_id, key, version, content, content_hash, generation_id, baseline, evidence refs, created_at; 과거 버전 불변 |
| Roadmap/task | plan version, id, goal, agent(기존 role), dependencies(task IDs), expected_paths(상대 allowlist), acceptance(검증 가능 배열), status, evidence, human_gate_required |
| Autonomy control/run | app_id, approved_plan_version, scope/task IDs·expected_paths, explicit approval/audit ID, status, limits, counters, active_job_id, checkpoint, stop_reason |
| Evidence ref | type, source path/line 또는 job ID·phase, observed_at, source/execution fingerprint, command/exit/result, limitations; 비밀 원문 제외 |

표준 artifact key는 `PROJECT_CONTEXT`, `ARCHITECTURE`, `CURRENT_STATE`, `ROADMAP`, `DEVELOPMENT_HISTORY`, `VERIFICATION`, `TECHNICAL_DEBT`, `NEXT_ACTION` 8개다. 각각 목표/제약, 실제 모듈·호출 관계, 구현/미구현/unknown, task DAG, job/변경 이력, 실검증 baseline/결과, 근거 있는 부채, 다음 선택/차단 사유를 포함한다. 문서의 완료 체크는 주장으로 저장하고 실 job 증거와 대조한다. 모든 항목에 evidence 또는 unknown 사유가 있어야 한다. 8개 문서·로드맵은 동일 generation에서 원자적으로 게시한다.

Task 상태는 제안·대기·실행·테스트·검수·rework·blocked·stopped에 더해 자동 `CHECKS_PASSED`, 인간 확인 `VERIFIED/DONE`, 정책 게이트 `AWAITING_APPROVAL`을 구분한다. 의존성 cycle/없는 ID/중복 ID/알 수 없는 role/빈 acceptance/루트 밖 expected_paths는 게시 전에 거부한다. 기존 사용자 변경은 보존하고 task 전후 snapshot으로 이번 변경만 기록한다. expected_paths 위반은 검사 통과를 차단하고 추가 자동 작업을 중지한다. 자동 rollback으로 사용자 변경을 지우지 않는다.

## 자동 진행 및 정지

기본은 정적 분석 허용, 모델 분석·autoprogress 꺼짐이다. ai 권한 또는 명시 analysis 옵션이 없으면 정적 인수는 갱신하고 모델 단계를 `AWAITING_PERMISSION`으로 표시한다. 시작 승인은 특정 plan version·goal·task scope·경로·한도에 묶는다. 모델이 문서를 읽고 권한을 늘릴 수 없다. 새 plan/scope/권한 확대는 재승인이 필요하다. 현재 legacy 단계·개별 human gate·Git/deploy 승인 경계를 그대로 강제한다. 원문 policy에 명시된 게이트는 `AWAITING_APPROVAL`에서 정지한다.

기본 한도는 기존 전역 동시 job 2개, 프로젝트 동시 1개, 기존 timeout 900초 이내, 자동 run 총 3600초·최대 12 jobs·task rework 최대 2회다. 더 작은 기존/사용자 한도를 우선한다. retry는 기존 동일 지시·역할 계보 최대 2회이며 rework와 별도 카운트해 무한 반복을 막는다. 오류 시 자동 fallback 모델 전환은 금지한다. 사용자는 시작 전 한도를 낮추거나 승인 범위 안에서 설정한다.

budget은 measured tokens와 설정된 token/job/runtime cap으로 제어한다. 실제 비용 출처가 없으면 통화 비용은 unknown이다. 알 수 없는 비용을 0원으로 처리하지 않는다. 요청한 monetary hard budget을 증명·강제할 수 없으면 시작을 BLOCKED하고 통제 가능한 한도를 안내한다. 토큰 정보가 없는 실행은 jobs/runtime 한도로만 운영 가능함을 승인 화면에 명시한다.

실제 테스트는 `configured_command()`의 필요한 profiles를 전부 실행한다. command 미설정/권한 부족/실패/증거 stale은 검사 통과 불가다. Reviewer exit 0만으로 승인하지 않는다. 실제 test exit 0과 구조화 read-only review PASS, acceptance evidence·현재 source/execution fingerprint를 검증해 `CHECKS_PASSED`를 기록한다. unknown·high findings는 중지한다. 인간 `verification_status=PASS` attestation은 생성하지 않는다. `CHECKS_PASSED` 뒤 정책상 human gate가 없는 의존 task만 자동 선택할 수 있다. 인간 `VERIFIED/DONE`과 기존 배포 gate는 기존 명시 attestation 경로를 통해서만 충족한다.

Stop 조건: 명시 pause/stop, scope/plan 변경, STALE, 예상 경로 위반, 필수 test/review 실패·불명, max retries/reworks/jobs/runtime/budget 도달, dependency 불충족, archived/권한 철회, human gate, 프로세스/메모리 제한. pause는 현재 job 뒤 다음 제출 금지, stop은 기존 cancel로 관리 job 정지 후 checkpoint 저장한다. 재시작 시 진행 job은 기존 Runner가 interrupted 처리하며 자동 run도 interrupted/paused로 복구한다. 기존 승인만으로 중단된 mutation을 중복 제출하지 않고 사용자 재개 때 baseline/plan을 재확인한다.

## 화면·API 연계

기존 Overview에 analysis status/시각/trigger, baseline(짧은 fingerprint·Git SHA·doc versions·test/review 기준), unknown·stale 이유, 다음 작업과 내부 문서 viewer를 추가한다. Roadmap에는 task goal/role/dependencies/paths/acceptance/status/evidence를 표시한다. Autonomy control에는 승인 scope·한도·실행 상태·카운터·현재 job·정지 사유·start/pause/stop/resume를 제공한다. Develop/Tests/Agents/Logs의 기존 job 링크와 역할 목록을 사용한다. 기존 앱은 재등록 없이 첫 분석 안내를 볼 수 있다.

추가 endpoint는 `/api/apps/{id}/autonomy` 아래 `GET/POST /analysis`, `GET /documents`, `GET /roadmap`, base `GET/PATCH`, `POST /start`, `POST /pause`, `POST /stop`이다. 재개는 `/start`에서 checkpoint와 최신 baseline·plan을 재검증한다. 분석 요청은 명시 model 분석 옵션을 포함하고 start는 confirmed·plan version·goal·scope·expected_paths·limits를 검증한다. 기존 `/analysis`, `/overview`, jobs shape는 호환 유지하고 overview에 autonomy/analysis_status/baseline을 추가한다. 세부 payload는 backend/frontend 구현 계약에서 동결한다. auth/Origin/claim/permission 검사는 기존 서버 경계를 재사용하며 UI 확인만으로 승인 처리하지 않는다.

브라우저 연결이 끊겨도 백엔드 작업과 저장된 event는 지속한다. 재연결 시 기존 SSE cursor/조회로 복원한다. 모델·네트워크·CLI 미사용 가능 상태는 BLOCKED와 재시도 경로를 표시한다. 키보드로 모든 control 접근 가능, focus 유지, 상태 변화 `aria-live`, 색 외 텍스트 상태, 좁은 화면에서 task detail 펼침 제공. 미확인 값을 빈칸·0%·PASS로 표현하지 않는다. 데이터는 로컬 최소한의 source refs/마스킹된 excerpt·fingerprint·job 결과만 저장하며 시크릿·전체 환경값을 새 산출물에 넣지 않는다.

## 환경·복원

launcher/Next proxy/backend 설정은 loopback 기본값과 기존 data 위치 호환을 유지하며 ports/data/project roots를 명시 설정할 수 있게 한다. 운영 문서에는 data dir·등록 root 매핑·코드/설정 버전·DB backup 시점을 checkpoint로 남긴다. SQLite 온라인 backup API 또는 모든 writer 정지 후 일관된 DB snapshot을 사용한다. WAL 동작 중 main DB 파일만 복사하지 않는다. restore 전 관리 프로세스 정지·기존 DB 보존·snapshot integrity 확인, restore 후 동일 app IDs/versions/중단 상태와 source fingerprint를 재확인한다. 토큰 등 로컬 비밀 백업은 별도 접근 제한하고 결과물/Git에 넣지 않는다.

EC2 문서는 설치·data/root 경로·loopback binding·승인된 tunnel·권한/백업/복원·소유 프로세스 정리·기동/헬스 확인 절차만 제공한다. 실제 원격 접속/배포 검증은 NOT TESTED로 남긴다. 관리하지 않은 PID·포트의 서비스를 종료하지 않는다.

## 테스트 가능한 인수 기준

| ID | 필수 관측 결과 |
| --- | --- |
| AC-01 / AUT-01 | 기존 등록 1개+신규 등록 1개의 원래 ID 유지, 원본 docs/Git 불변, 실제 파일·Git·docs·기존 test/review 근거와 unknown 표시. ai/analysis 미허용에서도 정적 8문서 갱신, 모델 호출 0회·AWAITING_PERMISSION. |
| AC-02 / AUT-04/05 | 실제 모델로 Inspector→Architect→별도 Reviewer가 기존 role·서로 다른 job/session으로 실행되고 요청/관측 모델 기록. 실패하면 BLOCKED. |
| AC-03 / AUT-07 | 8개 표준 내부 문서·structured tasks가 동일 generation으로 저장, evidence로 파일/job 추적 가능, 원본 docs write 0건. |
| AC-04 / AUT-08 | 첫 분석 뒤 동일 baseline으로 수동·poll·재시작 갱신 시 모델 호출 0회. 파일/Git/docs/verification 증거 변경은 debounce 후 1회 실행. |
| AC-05 / AUT-02/06 | 분석 중 파일 변경→STALE; 잘못된 fingerprint·Git 경계·경로 접근·중복 claim은 거부. 다른 프로젝트 데이터/작업 불변. |
| AC-06 / AUT-09/11 | 승인 전 구현 0회. 승인 후 실제 fixture 파일 수정→실제 configured test command exit/log→read-only reviewer→CHECKS_PASSED·다음 선택 기록. unknown/high finding이면 중지. human VERIFIED/DONE·PASS나 Git/deploy 승인 자동 생성 0건. explicit policy gate는 AWAITING_APPROVAL. |
| AC-07 / AUT-10 | 실제 실패 fixture로 rework 2회·retry 2회·jobs/runtime/token 한도 도달 시 중지. pause/stop 뒤 다음 job 없음. expected_paths 위반 시 차단·사용자 변경 보존. |
| AC-08 / AUT-07/13 | 실행 도중 백엔드 종료·재시작 후 DB/버전/이력 유지, job interrupted·run paused, 중복 모델/변경 job 없음. 별도 data/port로 기동하고 SQLite backup→restore 무결성·ID 확인. |
| AC-09 / AUT-12 | 실제 브라우저에서 기존 앱 Overview·roadmap·control·documents·unknown/STALE/blocked 표시, evidence 링크·키보드 control·모바일 폭 확인. |
| AC-10 / 전체 | 기존 회귀+추가 API/state machine+type/build+실 모델/실 command/browser 통합 결과를 PASS/FAIL/BLOCKED/NOT TESTED로 분리. 명령·cwd·exit·증거 경로 보존. Mock은 경계 단위검증이며 AC-02/06 완료 증거가 아님. |

다음 담당: UX가 위 정보 구조·상태를 구체화하고 구현자가 기존 계약에 맞는 endpoint/schema를 확정한다. 독립 QA는 구현을 수정하지 않고 위 기준을 검증한다. 이 문서 작성 시 구현/실행 검증은 NOT TESTED이며 PM이 최종 완료표와 STATE를 갱신한다.
