# 계층형 프로젝트 조정 재사용 판정

상태: **IMPLEMENTED_PENDING_VERIFICATION에 필요한 정적 설계 자료**. 이 문서는 구현 또는 실행 검증의 성공 증거가 아니다. 2026-12-13 승인 범위는 App Studio 구현·테스트 코드 작성·계획이며 실제 테스트, compile/typecheck/build, 모델 호출, 제품 위임 실행 시험, benchmark, 최종 독립 QA는 실행하지 않는다. Portfolio는 소스·정책 정적 읽기만 허용하며 `--help`도 실행하지 않는다.

## 조사 기준과 보존 경계

| 저장소 | 읽기 시 브랜치 / HEAD | 읽기 시 작업 트리 | 허용 범위 |
| --- | --- | --- | --- |
| App Studio | `main` / `a70414cef2d1723424ef79edceca6847a00dd334` | 최초 조사 clean. 이후 팀 구현의 dirty는 별도 변경이다. | `workspace/web-platform/` 안 할당 파일. 이 역할 소유는 본 문서와 `hierarchy-design.md`뿐이다. |
| Portfolio | `feat/autonomous-ax-m1` / `1b163d8e774c92cbd39a1bc7fba66efe8543c81b` | dirty. `.codex/config.toml`, AX 관련 Java·테스트·문서 수정, continuation 파일·자료 미추적 상태 | 관련 AGENTS·CLI·정책·권한·telemetry·역할·orchestration 문서 읽기만. 파일·상태·잠금·산출물 생성 및 모든 실행 금지. |

Portfolio SHA는 미커밋 상태 전체를 나타내지 않는다. AX continuation 작업과 외부 Codex가 진행 중일 수 있으므로 SHA가 같다는 이유로 유휴 상태나 쓰기 승인을 추정하지 않는다. 해당 AX 제품 구현 소스는 이번 통합을 위해 조사하지 않는다. 전역 설정, 기존 OmniRoute, 모델 정책, 역할 접두사 라우터, 두 저장소의 사용자 변경을 보존한다.

정적 근거: Studio `backend/{autonomy,runner,projects,store,execution,metrics}.py`, 기존 `docs/autonomy-{reuse,design,api}.md`; Portfolio `AGENTS.md`, `scripts/orchestration/{portfolio,telemetry,permissions}.py`, `policy.json`, `.codex/config.toml`, `.codex/agents/{plan,code,review,check,inspector,architect,developer,reviewer,publisher}.toml`, `docs/ai/orchestration/{ARCHITECTURE,ROUTING,MODEL_POLICY}.md`의 관련 절. 문서의 과거 PASS를 이번 변경의 실행 증거로 전용하지 않는다.

## REUSE / EXTEND / NEW / DEFER

| ID / 판정 | 기존 계약과 근거 | 통합 경계 |
| --- | --- | --- |
| H-01 REUSE | Studio `Autonomy`의 baseline·versioned 문서·roadmap·승인·checkpoint·debounce/no-op | 프로젝트 인수·반복 분석을 다시 구현하지 않는다. 상위 조정은 기존 프로젝트 상태와 산출물을 참조한다. |
| H-02 REUSE | `Runner.submit/schedule/run_job/claim`, durable jobs/events, SQLite Store | 새 모델 실행기·worker pool·전체 orchestration 엔진을 만들지 않는다. Studio 관리 실행은 기존 Runner만 사용한다. |
| H-03 EXTEND | `projects.agents()`의 실제 역할 읽기, 기존 `orchestration_opt_in` 중복 실행 차단 | 역할 존재와 executable adapter 지원을 분리한다. opt-in 하나가 native policy·파일 ownership·프로세스 충돌 검사를 대체하지 않는다. |
| H-04 EXTEND | `projects.source_fingerprint`, 안전한 Git identity/SHA/branch, Runner execution fingerprint | 위임 envelope에 dirty digest·policy/adapter digest·소유자·의존성을 추가한다. HEAD만으로 baseline 일치 판정 금지. |
| H-05 NEW | 기존 프로젝트 조정을 연결하는 얇은 hierarchy metadata/adapter | `PROJECT_NATIVE / STUDIO_MANAGED / MANUAL` 분류, DAG와 owner, 보고 요약·근거 pointer, 지원 CLI에 대응하는 guarded 단계 위임 코드를 추가. 하위 프로젝트의 전체 조정을 상위에서 중복 실행하지 않는다. |
| H-06 REUSE | Portfolio workflow `inspect/design/review/develop/bugfix/complex/publish/troubleshooting-post`, 최대 2세션·2재작업·1writer·파일 lock | native 프로젝트의 선택된 단계와 모델 정책을 그대로 참조한다. Studio 역할명으로 native 명령을 조립하지 않는다. |
| H-07 EXTEND | Portfolio task JSON의 stages/history/attempts, run별 근거와 `usage_report()` | bounded 정적 read-import로 Studio의 상태·근거 mirror를 생성한다. 원본 task JSON 갱신·PASS 기록은 native PM의 책임이다. |
| H-08 EXTEND | Studio `execution.aggregate_usage`의 reported-only usage, Portfolio `EventStream/aggregate` | provenance·관측 범위·부분합·중복 키·reasoning_tokens·native imports를 보강. GPU용 `metrics.py`를 provider token 추정기로 바꾸지 않는다. |
| H-09 REUSE | 기존 Overview/Settings/Agents/JobDetail와 오류·빈 상태·접근성 패턴 | mode·owner·다음 단계·차단 이유·usage coverage를 기존 panel에 노출한다. 역할 라우터/화면 디자인 재설계 금지. |
| H-10 EXTEND | Portfolio 실행은 task/run/artifact/lease를 repository 아래 쓴다 | 실제 CLI에 있는 init/run/resume/status 등에 대응하는 향후 guarded 실행 코드를 작성한다. supported_by_contract=true와 verified=false, 현재 execution_allowed=false를 분리한다. 이번 Portfolio는 read_only·dirty/외부 작업 CONFLICT로 실제 실행 금지다. |
| H-11 EXTEND / DEFER | Portfolio lease는 그 wrapper가 생성한 프로세스/파일 scope만 다룬다 | Studio의 외부 dirty/session/lease guard와 보수적 차단 코드는 구현한다. 임의 IDE/외부 Codex와 공유되는 atomic lease·범용 외부 세션 종료·강제 잠금 해제는 UNSUPPORTED. 미확인 시 실행 차단. |
| H-12 DEFER | 원본 CLI에는 cross-project DAG·machine capability export·four-arm 실험 제어가 없다 | Portfolio 변경 요구로 별도 분리한다. App Studio에서 해당 native 기능이 있다고 표기하거나 fake TOML을 생성하지 않는다. |

## 실제 역할·정책 매핑

| 책임 | Studio 기존 실제 역할 | Portfolio 정책 역할 / 네이티브 호출 이름 | 권한·의미 |
| --- | --- | --- | --- |
| 상위/프로젝트 조정 | 메인 PM와 기존 `Autonomy` | `orchestrator` / 없음 | Portfolio `policy.json`의 orchestrator는 `prompts/orchestration/START.md`를 읽는 wrapper/메인 개념이다. `.codex/agents/orchestrator.toml`이 있다는 뜻이 아니다. |
| 상세 Inspector | `qa_reviewer`라는 기존 workflow 매핑 | `inspector` / `inspector` | 분석 read-only. Studio 별칭을 Portfolio alias로 복사하지 않는다. |
| 빠른 점검 | 기존에 선택된 실제 registry 역할만 | `inspector`의 quick_check / `check` | Portfolio `check`는 Luna/low·최종 3줄 의미. 상세 inspector와 모델/목적이 다르다. |
| Architect | `product_planner` | `architect` / `plan` | 분석·설계. 네이티브 호환 TOML `plan` 존재; wrapper는 `architect.toml`을 읽는다. |
| Developer | task.agent의 `mobile_developer` 또는 `backend_developer` | `developer` / `code` | 승인 범위 구현. Portfolio `developer.toml`과 `code.toml`은 같은 전문 책임의 서로 다른 경로이며 CLI `--agent code` 지원을 뜻하지 않는다. |
| 독립 Reviewer | 별도 `qa_reviewer` job/session | `reviewer` / `review` | 작성자 세션 resume 금지. native custom agent는 부모 sandbox 상속이므로 TOML 지침만으로 OS read-only를 주장하지 않는다. |
| Publisher | 승인 작업에 적합한 기존 registry 역할 | `publisher` / `publisher` | Portfolio wrapper는 소스 read-only·run artifact 초안만. 게시/DB/배포 자동 권한 없음. |

Portfolio wrapper는 역할별 `policy.json` primary/fallback과 난이도 effort를 사용한다. quick_check의 Luna/low, 기존 plan/code/review/check 호환, 도메인 reviewer, `.codex/config.toml`, provider/기존 로그인, fallback의 명시 허용·최대 1회 제한을 보존한다. native alias 등록 여부와 실제 실행 모델 관측을 분리한다. 이번 조사에서 모델 지원/로그인을 실행 확인하지 않았다.

## 실제 CLI 지원과 현재 사용 제한

아래는 `portfolio.py`의 argparse/dispatch를 읽은 결과다. 나열한 명령은 실행하지 않았다. `SUPPORTED_STATIC`은 소스상 존재한다는 뜻이며 런타임 호환성 검증 결과가 아니다.

| 기능 | 소스상 지원 | 현재 통합 capability |
| --- | --- | --- |
| `route REQUEST`; `plan REQUEST --type WORKFLOW --difficulty ... --evidence ... --evidence-complete` | 분류/필요 단계와 모델 계획. route 자체 위임 없음 | 계획 읽기 모델만 재사용. 이번 세션 native 명령 실행 금지 |
| `doctor` | 정책/TOML 검사 | 소스 조사만. 실행 금지 |
| `task status [ID]` | task JSON 또는 목록 반환 | supported_by_contract=true. bounded 정적 JSON 읽기 import와 향후 guarded status 코드를 작성. 명령은 미실행 |
| `usage`/`stats --task --agent --model --since --until` | 집계/역할·관측 모델 그룹, UTC since 포함/until 미포함. `--agent`는 정책 역할이며 alias 아님 | 기존 telemetry를 정적 import 가능. 명령은 미실행 |
| `task init ID --request --workflow/--type --difficulty --evidence --evidence-complete --files --approval` | task 생성과 baseline 기록 | supported_by_contract=true, verified=false. future guarded submit 코드 필수. 현재 Portfolio 실행 금지 |
| `run ID [--execute] [--prompt-file] [--cwd] [--fallback]` | 기본은 계획 출력, 명시 execute만 모델 실행. 한 단계 실행 | supported_by_contract=true, verified=false. future guarded 한 단계 실행 코드 필수. 현재 Portfolio 실행 금지 |
| `task approve/result/next/rework/resume ID` | 상태 변경, result는 status/evidence/summary/command/exit-code/session. resume는 모델 자동 재실행이 아님 | supported_by_contract=true, verified=false. 명시 native PM 전이·resume만 지원, 현재 Portfolio 실행 금지 |
| `capabilities --json`, `--expected-sha`, `--dirty-digest`, `--owner`, `--lease`, `--idempotency-key`, `cancel`, `watch` | parser에 없음 | UNSUPPORTED. 존재하는 옵션처럼 호출 금지 |

`usage_report()`는 현재/재작업 history의 attempt evidence 경로로 task 내 중복을 제거하고 합계를 반환한다. 전역 cross-task 중복 제거·원시 row export 옵션은 없다. 그러므로 Studio는 aggregate를 leaf attempt와 더하지 않고, 원본 JSON에서 검증 가능한 bounded attempt identity만 import하거나 집계 전용 coverage로 표시해야 한다.

`permissions.py`는 read-only 역할의 소스 read, 고유 run artifact subtree 쓰기, developer의 root write와 보호 경로 read, 네트워크 false를 process-local로 설정한다. developer의 지정 `--files`는 OS 파일 allowlist가 아니라 실행 후 범위 검사다. 범위 위반 변경은 보존하고 BLOCKED이며 자동 rollback하지 않는다. `task result PASS`에는 실행 성공·세션·SHA·해시 확인 조건이 있지만 PM이 입력한 command/exit를 실행기가 재실행해 증명하는 것은 아니다.

native는 **한 단계 실행 후 REVIEW**까지만 제공한다. 전체 workflow의 자동 result/next·추가 QA/test는 지원하지 않는다. Studio가 native 결과 뒤 별도 test/Reviewer를 자동 중복 제출하거나 result PASS를 합성해서 다음 단계를 밀어서는 안 된다. 향후 지원 코드도 각 단계와 명시 PM 전이를 구분해야 한다.

adapter는 Portfolio 절대 경로 전용 조건문으로 만들지 않는다. 버전·schema·허용 contract hash·선언된 repository-bound entrypoint를 가진 플러그인 계약으로 detect/capabilities/inspect/plan/submit/status/cancel/resume/collect_artifacts/collect_usage를 구현한다. 지원 CLI에 있는 메서드를 모두 미지원으로 미루지 않는다. `cancel`은 native CLI에 없어 UNSUPPORTED이며 Studio가 소유한 Runner 프로세스 취소는 별도 capability다. 상세 guard는 `hierarchy-design.md`를 따른다.

## 미지원 목표와 향후 Portfolio 요구

다음은 별도 승인·Portfolio 소유 작업이 필요한 DEFER이며 이번 Studio 구현 성공 조건에 포함하지 않는다.

1. 버전 고정 capability export와 구조화 attempt export: 실행/조회/취소/재개 지원과 schema, observed model/effort, attempt identity·coverage를 명시한다.
2. 모든 실제 writer가 참여하는 공유 lease: repo identity·worktree·scope·owner·process identity·만료·종료 확인, baseline/dirty CAS, idempotency를 원자적으로 검사한다. 현재 wrapper lock만으로 외부 Codex 안전을 주장하지 않는다.
3. native CLI의 cancel/full-workflow 자동 실행과 공유 ownership 계약 확장. 현재 있는 init/run/resume/status의 future guarded adapter 코드는 이번 Studio 범위에서 작성하되 실제 실행·런타임 검증은 보류한다. 현재 없는 인자를 Studio가 가정하지 않는다.
4. cross-project DAG의 읽기 projection과 status revision export. 원본 파일을 Studio가 직접 고쳐 계약을 우회하지 않는다.

정적 읽기 명령 `cat`, `sed`, `rg`, `git branch --show-current`, `git rev-parse HEAD`, `git status --short`는 종료 0으로 자료를 확인했다. 테스트·compile/typecheck/build·모델·제품 위임 실행·benchmark·최종 독립 QA: **NOT TESTED** (사용자 금지). Portfolio native CLI 실행: **NOT TESTED** (소스만 읽음). 문서 작성 후 PM이 정확한 API와 구현 범위를 고정하고 미지원 capability를 실제 응답/UI에 반영해야 한다.
