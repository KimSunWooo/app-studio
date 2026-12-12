# WEB-M0 현황 조사

조사: product_planner, 2026-12-13 KST. 대상: `/home/sw/DevSpace/app-studio`. 읽기 조사이며 외부 프로젝트·전역 Codex 설정·라우터·운영 환경을 변경하지 않았다. 이 문서는 기존 상태의 관측으로, 새 웹 구현의 완료 증거는 아니다.

## 실제 코드와 Git

| 항목 | 관측/근거 | 판정 |
| --- | --- | --- |
| 저장소 | `git status --short`는 `.codex/`, `.gitignore`, `AGENTS.md`, `README.md`, `prompts/`, `scripts/`, `setup-routing.sh`, `templates/`, `workspace/` 모두 untracked. `git branch --show-current`는 master. PM 조사에서 commit이 아직 없음 확인. 기존 미커밋 파일 전부 보존 필요. | PASS(관측) |
| CLI | `scripts/studio.py`는 init/status/advance/rework/doctor. project.json과 STATE.md 및 docs 증거 파일을 사용하고 단계 순서·승인 플래그를 검사한다. 서버·큐·자동 AI 실행을 포함하지 않음. | PASS(정적 확인) |
| 상태 | 기존 `workspace/first-app/project.json`은 research, STATE는 조사 미시작. WEB 작업용 `workspace/web-platform`은 PM이 init 실행 후 research 상태. 다른 프로젝트 데이터와 혼합하지 않음. | PASS |
| 웹/DB/큐 | 조사 시점 Next.js/FastAPI/SQLite 서비스, 영속 실행 큐, 세션 매니저, 웹 터미널·프리뷰·배포 코드는 없음. | NOT TESTED(미구현) |
| ROADMAP/테스트 | 조사 시점 별도 ROADMAP/구현 테스트 스위트 없음. `templates/qa.md` 등은 양식이지 실행 증거가 아님. | NOT TESTED(미구현) |

## 정책과 역할

루트 `AGENTS.md` 및 `prompts/BUILD.md`는 PM 상태 소유권, 승인, 역할별 구현, 독립 QA, 최대 두 차례 수정/재검수, 운영/외부 배포·push 금지를 규정한다. `prompts/START.md`는 새 수익형 앱 조사 절차이며 이번 App Studio 웹 플랫폼 선택/개발 요청을 미승인 앱 조사로 되돌릴 근거는 아니다. 사용자 요청이 기본 Android/Expo보다 우선한다. 승인 사실 및 기존 CLI 단계 처리는 PM이 기록한다.

이번 작업은 지정된 기존 인프라 확장이며 신규 수익형 앱 시장 조사나 사업성 비교 결과를 요구하지 않는다. 연구/사업 증거를 꾸며 stage CLI를 통과시키지 않고 WEB 마일스톤을 별도로 기록한다. 관리 대상 앱의 기존 단계/승인 게이트는 그대로 보존한다.

`.codex/agents/`에는 market_research, business_analyst, product_planner, ux_designer, mobile_developer, backend_developer, qa_reviewer, release_manager, growth_analyst 아홉 TOML이 있다. 모두 name/description/developer_instructions만 선언하고 model, reasoning, fallback을 지정하지 않아 기존 Codex 환경을 상속한다. 실제 Architect/Inspector/Publisher라는 별도 역할은 확인되지 않았다. 웹이 새로운 기본 모델을 정하거나 허구의 역할 런타임을 표시해서는 안 된다.

## Codex 및 라우팅

`codex --version`: `codex-cli 0.177.3`. `codex exec --help`에서 `--json`, `-C/--cd`, `-s/--sandbox`(read-only/workspace-write/danger-full-access), resume/review, profile/model 인수가 확인된다. 현재 help에는 `--full-auto`가 없으므로 오래된 예시를 복사하지 않는다. 실제 엔진을 연결할 때 argv와 허용 인수, JSONL 이벤트를 이 버전에 맞춰 검증한다.

`codex exec resume --help`는 특정 SESSION_ID/PROMPT, `--json` 등을 제공한다. 하위 resume help에는 `-C`, `-s`가 없으므로 parent exec 인수 위치를 실제 검증해야 한다. `--last`나 `--all`은 프로젝트 혼동 위험이 있어 프로젝트별 저장 session id를 사용한다.

`setup-routing.sh`에는 OmniRoute/omniroute, codex, model/router 관련 문자열이 있다. 비밀정보 노출 방지를 위해 이 조사에서는 스크립트 원문과 값은 출력하지 않았고 실행하지 않았다. 이 파일 존재만으로 라우터가 동작하거나 특정 모델에 연결되었다고 판단할 수 없다. `~/.codex`나 기존 라우터를 수정하지 않고 Codex가 현재 설정을 상속하도록 연결한다. 라우팅 live 상태·공급자 인증·실제 모델 응답·fallback: **NOT TESTED**.

## 실행한 검증

| 명령 | 종료코드 | 관측/판정 |
| --- | --- | --- |
| `git status --short && git branch --show-current` | 0 | master와 전체 초기 untracked 상태 관측, PASS |
| `codex --version && codex exec --help && python3 scripts/studio.py doctor && python3 scripts/studio.py status first-app` | 0 | codex 0.177.3, exec 인수 확인. TOML PASS: 9 agents. codex/git/node/npm 경로 확인. first-app research. PASS |
| `cat workspace/web-platform/project.json workspace/web-platform/STATE.md && codex exec resume --help` | 0 | WEB 프로젝트 init 상태 및 resume 인수 확인, PASS |

Codex는 help 실행 중 PATH aliases 생성 불가(Read-only file system) 경고를 냈으나 명령은 0으로 종료했다. 전역 경로 쓰기를 시도하여 경고를 없애지 않았다. doctor 출력 자체도 runtime agent invocation, web access, router, app build가 NOT TESTED라고 명시한다. 도구 설치/역할 TOML 파싱과 실제 AI 실행은 별개다.

## 재사용 및 추가 구현 경계

재사용: 기존 단계 CLI/문서 구조/역할 지시/설정 상속/Codex exec 및 resume/review. 추가: 브라우저 UI, 인증 API, SQLite registry 및 영속 jobs/events/audit, 프로젝트 파일 경계와 편집 충돌, 안전 실행 어댑터, 프로세스/포트 관리, 실제 프리뷰·캡처, Git/테스트/배포/usage 계층. 기존에 큐나 데몬이 없으므로 추가 실행 관리가 필요하지만 Codex 자체를 다시 구현하거나 모델 라우터를 새로 만들지 않는다.

다음: UX가 `prd.md`를 기반으로 구현 가능한 화면/상태를 확정하고, PM이 아키텍처/API/보안 계약 및 단계 기록을 검토한 뒤 개발자에게 독립 파일 소유권을 배정한다. 실제 모델 인증/네트워크/브라우저/Docker/GitHub 조건은 실행 시 검증하며, 불가하면 기능별 BLOCKED로 기록한다.
