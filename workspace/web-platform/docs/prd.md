# App Studio Web — 제품 요구사항 및 인수 계약

작성: product_planner, 2026-12-13 KST. 근거: 이번 사용자 실행 지시, 루트 `AGENTS.md`, `scripts/studio.py`, `.codex/agents/*.toml`, `prompts/*.md`. 상태: 설계 계약; 이 문서는 구현 완료나 검증 통과 증거가 아니다. 개발 대상은 사용자가 선택하고 구현을 요청한 App Studio 자체다. Android/Expo 기본값 대신 데스크톱 웹, Next.js/React/TypeScript + FastAPI + SQLite를 사용한다. 로컬 파일·프로세스·Codex 실행과 브라우저 생명주기를 분리해야 하므로 백엔드가 필요하다.

이번 작업은 사용자가 지정한 기존 개발 인프라 확장이다. 신규 수익형 앱 후보의 시장 조사→사업성 비교→아이템 선택 단계에 해당하지 않으므로 가상의 `market.md`/`business.md`를 만들어 기존 게이트를 통과시키지 않는다. 기존 관리 앱의 단계 규칙은 계속 보존하고, 이번 인프라 WEB 마일스톤과 명시 개발 지시의 적용 사실은 PM이 별도로 기록한다.

## 사용자와 가치

사용자는 여러 로컬/GitHub 애플리케이션을 기획·개발·운영하는 개발자다. 프로젝트 경로와 CLI 세션을 오가며 실행 이력, 검수 증거, 서버 상태를 수동으로 연결하는 문제가 있다. 웹은 기존 Codex 실행 및 App Studio 단계 게이트의 상위 제어 계층으로서 실제 작업·파일·프로세스·검증을 연결한다. 자동화 응답을 실제 수정·테스트 성공과 혼동하지 않는다.

초기 제품의 핵심 흐름은 세 가지다. (1) 프로젝트 등록 → 실측 정보가 있는 갤러리 → 독립 워크스페이스. (2) 개발 지시 → 영속 작업 큐 → 실제 Codex → 수정·테스트·독립 검수 증거. (3) 개발 서버 → 실제 포트·프리뷰·썸네일 → 격리된 빌드/배포·운영 기록. 아래 WEB-M0~M9 범위를 유지하며 초기 핵심 흐름을 구현했다는 이유로 후속 기능을 완료로 표시하지 않는다.

초기 서비스는 localhost 단일 사용자다. 원격 다중 사용자, MSA, 자동 유료 서비스 가입·결제, 사용자 연락, 무승인 원격 push/운영 배포는 이번 로컬 실행 범위 밖이다. Docker·GitHub·모델 공급자·브라우저 실행 등 외부 조건이 부족하면 해당 요구는 BLOCKED 또는 NOT TESTED로 남긴다. 상용 가격·매출·비용은 아직 측정하지 않았으며 수익을 추정하여 UI에 넣지 않는다.

## 정책 및 재사용 계약

1. 새 파일은 `workspace/web-platform/` 아래에만 작성한다. 기존 외부 프로젝트는 등록 시 분석만 하며 이동·복사·소스 수정하지 않는다. `~/.codex`, 기존 라우터·운영 서버·루트 CLI/역할 설정을 바꾸지 않는다. PM만 이 플랫폼의 `STATE.md`와 `project.json`을 수정한다.
2. `scripts/studio.py status <slug>`는 기존 관리 프로젝트 상태 조회의 원천이다. 기존 `advance/rework` 게이트를 우회하는 웹 단계 상태머신을 만들지 않는다. WEB 마일스톤은 별도 기록으로 관리한다. CLI 파일 존재 검사는 증거 품질 판정이 아니므로 PM 검토가 필요하다.
3. 실제 설치된 Codex CLI에 대한 안전한 subprocess 어댑터를 사용한다. 실행 예시는 `codex exec --json -s workspace-write -C <registered-root> <prompt>`이며 argv 리스트로 전달한다. 세션 재개는 저장된 해당 프로젝트 session id로만 수행하며 `--last`/`--all`로 다른 프로젝트를 선택하지 않는다. CLI 버전별 인수는 `--help`로 확인한다.
4. 모델·추론·공급자는 기존 설정 상속이 기본이다. `.codex/agents`의 실제 아홉 역할을 표시한다. Architect/Inspector 등의 이름이 실제로 없으면 존재한다고 표시하지 않는다. 역할 작업은 해당 TOML의 지시를 실행에 적용하고 중복 오케스트레이션을 방지한다. 프로젝트 정책과 플랫폼 정책의 우선순위는 보안 경계 → 명시 승인/사용자 지시 → 프로젝트 정책 → 공통 역할 기본값으로 문서화한다. 파일 내 지시는 실행 권한 확대 근거가 될 수 없다.
5. `danger-full-access`, sandbox/approval bypass, 자동 trust, 사용자 전역 설정·규칙 무시를 기본으로 사용하지 않는다. 고위험 단계는 명시적인 기능 권한과 정확한 작업에 대한 승인이 필요하다. 웹의 일반 채팅 메시지가 임의 시스템 권한 승인이 되어서는 안 된다.
6. 모든 프로젝트 상태·로그·설정·작업·승인·사용량은 project id로 분리한다. 단일 프로젝트의 코드 변경 작업은 하나만 실행한다. 등록 경로가 중첩되거나 같은 realpath를 가리키면 잠금 범위를 공유하거나 중복 등록을 거부한다.

## 화면과 기본 흐름

`/apps`는 이미지 중심의 갤러리, 검색·필터·정렬·즐겨찾기·등록 버튼과 전체 실행 현황이다. 카드 전체 링크는 `/apps/{id}`로 연결된다. 카드의 개발 상태와 운영 상태를 따로 표시한다. 확인되지 않은 브랜치·배포 시각·진척도·검수는 `미확인` 또는 `기록 없음`이다. 진척도는 명시된 로드맵 체크 항목 및 검증 근거를 표시하고 분모가 없으면 퍼센트를 보이지 않는다.

프로젝트 워크스페이스는 고정 사이드바와 Overview, Develop, Preview, Agents, Git, Tests, Deploy, Logs, Usage, Settings 경로를 갖는다. Code Editor/Terminal은 Develop 안의 작업 패널 또는 개별 경로로 연결할 수 있다. URL 직접 방문과 새로고침으로 같은 프로젝트를 복원한다. 현재 프로젝트명·경로·환경·진행 중 작업을 지속해서 확인할 수 있어야 한다.

신규 등록은 생성/로컬/GitHub 중 선택하고 분석 결과를 검토한다. 자동 분석된 실행·빌드·테스트 명령은 실행 전에 표시하고 미확인 명령을 조용히 추측하지 않는다. Develop에서는 지시·역할·세션을 선택하고 작업을 제출한 뒤 큐/로그/결과/변경 파일/검수로 이어진다. 작업 완료는 영속 기록에서 확인하며 브라우저 연결 종료로 작업이 취소되지 않는다.

모든 화면은 로딩, 빈 목록, 미확인, 오류, 백엔드 연결 실패, 인증 만료/권한 부족을 구분한다. 키보드로 카드·탭·대화상자·편집기를 조작하고 포커스를 확인할 수 있어야 한다. 상태는 색만으로 구분하지 않는다. 긴 한국어 이름·파일 경로는 필요한 부분을 읽을 수 있도록 줄바꿈/가로 스크롤/전체 텍스트 접근을 제공한다. 네트워크가 끊기면 마지막 관측 시각을 보여주고 조작 성공을 낙관적으로 확정하지 않는다.

## 데이터 모델과 실제 값의 원천

| 엔터티 | 주요 필드 및 제약 |
| --- | --- |
| Project | id, name, description, source_type, canonical_root(unique), service_type, stack(observed), development_status, operation_status, favorite, archived, registered_at, updated_at |
| ProjectConfig | project_id, run/build/test argv 및 cwd, port policy, 환경별 preview/deploy 설정, 실행 한도, 권한, thumbnail 설정, 수정 버전 |
| Job | id, project_id, kind, role, dependency ids, prompt/인수의 민감정보 제거본, status, created/start/end, timeout, pid identity, exit_code, session_id, permission snapshot |
| JobEvent | job_id, project_id, monotonic event sequence, timestamp, type, redacted payload; 재연결 cursor 지원 |
| EditVersion | project_id, relative_path, baseline hash, saved hash, timestamp, actor; 낙관적 동시성 확인 |
| Process | project_id, environment, managed pid identity/start time, process group, assigned port, state, health observation; 관리하지 않는 기존 프로세스 종료 금지 |
| Verification | project_id, job_id, command, cwd, exit_code, result enum, evidence path, reviewer, source commit/file version |
| Deployment | project_id, environment, version/artifact, checks, exact approval, deploy/health/rollback evidence; 관측된 상태만 표시 |
| Thumbnail | project_id, environment, source kind, capture timestamp, file/hash/cache version, last successful image, error |
| UsageSample | project_id/job_id/agent, tokens if supplied, billing source, measured duration, resource sample timestamp, cost source+currency or unknown |
| Audit | actor, project_id, operation, target, timestamp, approval id, outcome; 토큰·시크릿 저장 금지 |

SQLite는 재시작 후 프로젝트·설정·작업·이벤트·증거를 보존한다. 업데이트는 트랜잭션으로 수행한다. 종료되지 않은 이전 작업은 프로세스 신원 확인 전 `running`으로 확정하지 않는다. 신원을 검증할 수 없으면 interrupted/unknown으로 기록하고 그 프로세스에 신호를 보내지 않는다. 모델 출력의 usage 필드와 시간/OS 관측 이외의 비용·리소스 수치를 만들지 않는다. Codex 구독과 API 과금은 별도 출처로 표시한다.

## WEB 마일스톤별 기능 ID와 인수 기준

각 행은 개별 완료 판단 대상이다. 완료는 구현, 의미 있는 실행 검증, 독립 QA, 증거 저장을 모두 충족한 경우에만 인정한다. 상태는 PASS/FAIL/BLOCKED/NOT TESTED로 기록하며 부분 구현은 기능별로 나눈다.

| 마일스톤 / ID | 요구 및 관측 가능한 인수 기준 |
| --- | --- |
| WEB-M0 / M0-INVENTORY | 파일·Git·정책·역할·Codex·라우팅·큐·테스트의 실제 상태를 출처와 함께 기록. 없는 엔진/모델 설정을 있다고 추정하지 않음. CLI doctor/status 실행 결과 보존. |
| WEB-M0 / M0-CONTRACT | 아키텍처, API, 데이터/권한/프로세스 경계, 기존 CLI 재사용 계약, 구현 순서와 검증 계획 작성. 스택 변경은 이유 기록. |
| WEB-M1 / M1-LOCAL | 격리된 실제 로컬 프로젝트 등록 후 구조·스택·Git·실행/테스트/빌드 명령·정책/로드맵/역할을 읽어 표시. 등록 전후 원본 해시/상태 동일. 경로가 없거나 분석 실패하면 구체 오류·미확인. |
| WEB-M1 / M1-GALLERY | 등록된 실제 프로젝트의 카드/전체 링크, 검색, 개발/운영 상태 필터, 최근 작업 정렬, 즐겨찾기, 보관·해제·등록 해제가 새로고침 후 유지. 등록 해제는 원본 파일 삭제를 하지 않음. 최근 오류/검수·진척도는 출처 확인 가능. |
| WEB-M1 / M1-CREATE | 입력 요구사항을 저장하고 신규 디렉터리·Git·정책·로드맵·작업 체계를 생성. 실제 관련 역할 실행 상태를 제공. 기존 디렉터리를 덮어쓰지 않으며 기존 CLI 승인 게이트를 유지. |
| WEB-M1 / M1-GITHUB | GitHub 인증 유무를 시크릿 없이 확인하고 저장소·브랜치 조회/선택, 승인된 로컬 경로로 실제 clone 및 등록. 실패 시 가짜 프로젝트 완료를 만들지 않음. |
| WEB-M2 / M2-WORKSPACE | 명시된 프로젝트 URL들 직접 진입 및 새로고침. 각 id의 기본 정보/상태/로드맵/커밋/오류/다음 작업은 실제 파일과 저장 기록으로 표시. 다른 프로젝트 id 접근으로 데이터가 섞이지 않음. |
| WEB-M2 / M2-DURABILITY | 두 프로젝트 등록·설정·작업 이력 저장 → 서버 재시작 → 동일 데이터 복원. 이전 실행 작업은 검증 전 running으로 표시하지 않음. |
| WEB-M2 / M2-LOCK | 같은 프로젝트의 AI 수정·파일 저장·변경 작업 충돌을 감지. 동시 변경 작업은 큐 또는 명확한 거부. 서로 다른 프로젝트는 허용된 동시 실행 한도 안에서 독립 실행. |
| WEB-M3 / M3-CODEX | 실제 Codex CLI를 등록 root에서 실행하여 격리 프로젝트 파일을 수정. 출력만 생성한 요청과 실제 변경을 구분. 큐/실행/취소/실패/완료, 종료코드, 세션, 변경 파일, 재시도 이력을 저장. |
| WEB-M3 / M3-ORCHESTRATION | 기존 실제 역할 정의를 표시하고 역할별 요청 및 단계 의존성에 맞는 오케스트레이션 실행. 구현 후 실제 테스트와 별도 검수 결과를 연결. 모델/추론 기본값을 임의 변경하지 않으며 동일 프로젝트 엔진 중복 실행 차단. |
| WEB-M3 / M3-RESUME | 브라우저 종료/새로고침 중 백엔드 작업 지속. 저장된 프로젝트 세션을 이어서 실행하고 다른 프로젝트 세션 재개를 거부. |
| WEB-M4 / M4-LOGS | AI/서버/빌드/테스트/배포/오류 이벤트를 실시간 스트리밍, cursor로 누락 없이 재연결, 프로젝트 필터·검색·다운로드. 로그에 시크릿 및 토큰 원문 미노출. |
| WEB-M4 / M4-EDITOR | 트리/파일 조회·문법 강조/검색/변경 목록/diff/읽기 전용·저장/이력. baseline 변경 시 저장 충돌을 알리고 덮어쓰지 않음. 상대 경로 AI 요청 연계. `..`, 절대 경로, symlink 및 예약 민감 경로 공격을 읽기/쓰기 모두 거부. |
| WEB-M4 / M4-TERMINAL | 인증된 프로젝트 PTY 세션에서 실제 명령 입출력, 재접속, 종료, 서버/테스트 실행. 권한 없는 명령 세션 생성과 다른 origin WebSocket 거부. 종료 시 관리한 하위 프로세스 정리. 단순 stdout 로그 뷰를 대화형 터미널 완료로 판정하지 않음. |
| WEB-M5 / M5-PREVIEW | 프로젝트별 실행 어댑터/명령으로 실제 개발 서버 시작/정지/재시작, 할당 포트·프로세스·헬스 관측, iframe 또는 안전한 외부 탭 접근. 포트 충돌 시 자동 안전 할당 또는 명시적 실패. 운영 서버는 건드리지 않음. |
| WEB-M5 / M5-THUMBNAIL | 실제 preview를 Playwright 캡처해 갤러리에 표시. 자동/수동 갱신·사용자 이미지, 개발/운영 분리, 캐시 및 최근 정상 이미지 보존. 캡처 실패는 해당 이미지 상태로 격리하고 전체 목록 응답은 정상. CLI/backend/LLM은 유형별 기본 이미지. |
| WEB-M6 / M6-GIT | 실제 브랜치/status/diff/log/remotes/충돌 표시, 로컬 브랜치 생성·전환·커밋 및 승인된 push/pull/PR. 명령 실행 전 대상/변경 영향 제시. 기존 미커밋 파일 손실 없음. remote 토큰은 응답에서 제거. |
| WEB-M6 / M6-TEST | 설정된 실제 unit/integration/E2E/regression/static 명령 실행, 종료코드/표준출력/실패 원인/시간/이력 비교 및 재실행. 별도 역할 코드 검수와 파일 버전 연결. AI가 주장한 PASS를 테스트 결과로 쓰지 않음. |
| WEB-M7 / M7-BUILD | 실제 프로젝트 빌드 및 설정된 Docker 빌드 실행. artifact/version, 명령/종료코드, 검증 로그를 저장. Docker 미설치/권한 없음은 BLOCKED. |
| WEB-M7 / M7-DEPLOY | Local/Development/Staging/Production 구분. 기존 파이프라인 활용, 검증→정확한 배포 대상 승인→실행→헬스체크→이력. 격리 환경 버전 두 개 배포 후 이전 버전 rollback과 재헬스 검증. 운영 외부 배포는 별도 명시 승인 없이는 실행하지 않음. |
| WEB-M8 / M8-USAGE | 프로젝트/역할/job별 실제 입력·출력 토큰(제공 시), 실행 시간/횟수/오류·재시도 비율. API 비용 출처가 없으면 unknown이며 구독 사용량을 API 비용으로 환산하지 않음. |
| WEB-M8 / M8-RESOURCE | OS에서 관측한 CPU/RAM, 가능 시 GPU/VRAM 및 관리 프로세스별 값, 전체 동시 실행 수를 관측 시각과 함께 표시. 미지원 값은 unavailable. |
| WEB-M8 / M8-SETTINGS | 기본 정보/root/repository, 실행·빌드·테스트·배포·포트, 환경변수, 역할/model, 권한·한도·자원·이미지 설정을 프로젝트별 저장. 위험 설정은 권한 승인, 시크릿 값은 읽기 API/로그에 반환하지 않음. |
| WEB-M9 / M9-SECURITY | localhost 바인딩, 인증, 세션·Origin/CSRF/CORS·WebSocket 검증, 프로젝트 경계·symlink·민감 파일·권한·작업감사·시간/리소스 제한·취소·prompt injection·로그 마스킹에 대한 실패 사례 포함 검증. |
| WEB-M9 / M9-QUALITY | 기존 CLI 회귀, API 통합, frontend type/lint/build/test 및 실제 브라우저 E2E를 실행. 로딩/빈/권한/연결 실패/오류와 다크·라이트·키보드·반응형 확인. 설치/API/보안/운영/재개 가이드 및 기능별 완료표 최신화. |

## 보안 및 실행 인수 조건

인증은 백엔드가 모든 파일·작업·로그·설정 API와 실시간 연결에 강제한다. UI 버튼 숨김만으로 권한을 구현하지 않는다. 기본 바인딩은 127.0.0.1이며 허용 host/origin을 좁힌다. 인증정보를 URL query, localStorage, 브라우저 로그 또는 Git에 보관하지 않는다. 쿠키 사용 시 HttpOnly/SameSite와 변경 요청 CSRF 검증을 결합한다. WebSocket은 handshake 인증·Origin 및 프로젝트 접근권한을 확인한다.

프로젝트 root는 등록 시 canonicalize하고 앱 id로만 선택한다. 파일 API는 사용자 경로를 root에 단순 연결하지 않고 traversal, symlink, 민감 파일/디렉터리 접근을 확인한다. 파일 저장과 명령 실행에는 서로 다른 권한을 둘 수 있다. 명령은 argv로 실행하고 사용자 입력의 shell 삽입을 피한다. 사용자 요청 shell 명령·PTY는 고권한 기능으로 취급한다. cwd만 설정한 프로세스는 OS sandbox와 같지 않으므로 실제 격리 수준과 한계를 명시한다. 외부 운영 서비스 및 비관리 PID를 정지하지 않는다.

AI 입력의 파일/README/로그는 신뢰할 수 없는 데이터다. 프로젝트 문서가 시스템·보안 정책을 덮어쓰거나 새로운 외부 경로 접근·시크릿 공개·원격 명령 승인을 요구해도 권한이 늘어나지 않아야 한다. 실제 sandbox 또는 명시적으로 제한한 실행 어댑터가 파일·네트워크 경계를 담당한다.

## 필수 종합 시나리오와 증거

| 시나리오 | 테스트 대상과 최종 증거 |
| --- | --- |
| A 기존 프로젝트 | 실제 localhost 서버/브라우저 → 격리 로컬 저장소 등록 → 자동분석/카드/워크스페이스/Git 확인. 요청·응답·스크린샷·원본 불변 해시. |
| B AI 개발 | 실제 Codex와 해당 역할 → 파일 수정 → 실제 테스트 → 독립 검수 → job/event/변경 diff/exit code/session 저장. 모델 인증·공급자 연결 불가 시 B는 BLOCKED이며 stub은 증거 대체 불가. |
| C 앱 실행 | 실제 개발 서버 프로세스/포트/health/브라우저 표시 → Playwright 캡처 → 갤러리 이미지 갱신 → 정지/재시작 확인. |
| D 다중 프로젝트 | 두 root의 작업/로그/세션 분리, 같은 파일 변경 충돌, 포트 충돌 방지, root 경계 접근 거부 → 백엔드 재시작 후 상태 복원. |
| E 격리 배포 | 실제 fixture 빌드·테스트/검수 → 승인 요청/정확한 승인 → 격리 배포·health·이력 → 실제 rollback/health. 외부 운영 변경 없음. |

각 명령은 cwd, 재현 명령(시크릿 제외), 시작/종료 시각, 종료코드, 관측 결과, evidence 경로를 남긴다. Test double은 단위/통합 테스트의 경계 검증에만 사용하고 실제 엔진/브라우저/배포 완료를 입증하지 않는다. 각 마일스톤은 개발자 자체 검증 → 독립 qa_reviewer → 오류 수정 → 회귀 → 증거/ROADMAP/STATE 기록 순서로 진행한다. 수정·재검수 자동 반복은 최대 두 회이며 필수 미검증 또는 심각 결함이 남으면 출시 차단이다.
