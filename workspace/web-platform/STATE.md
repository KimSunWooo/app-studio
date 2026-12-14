# 기존 작업 응답 소급 적용 — PASS_LOCAL_SCOPED

- 저장된 과거 Codex JSON/JSONL과 단계 이벤트를 조회 시 복원한다. Native는 해당 실행의 검증 근거를 대조하며 기존 작업 상태·테스트·검수·사용량과 원본 로그를 보존한다. 스키마 변경·재실행·모델 호출 0.
- Develop 및 공통 작업 상세에 적용했다. 목록은 원문을 제외하고 작업을 펼쳐볼 수 있으며, 로그 화면에서 작업별 원본을 조회·다운로드한다. 변경은 `backend/job_response.py`, `main.py`, `store.py`, 공통 프런트 작업 화면, 테스트 및 검증 문서다.
- 전체 회귀 252건, 독립 회귀 81건, 생산 빌드·TypeScript PASS. 실제 DB 복사본의 기존 작업 7건, AI 응답 3건, Chromium, 재시작 및 원본 행 불변을 확인했다. 합성 이력을 더한 1,003건 목록도 검증했다.
- 사용자 지시에 따라 로컬 production 서버를 새 빌드로 재시작했다. 동일 SQLite에서 앱·작업 7건·이벤트 행의 해시가 일치했고, Chromium에서 과거 AI 응답과 원본 로그를 확인했다. Portfolio 백엔드 프로세스는 그대로 유지했다. 결과·한계·재현은 [기존 작업 이력 보고서](docs/job-history.md)를 참조한다.
- 사용자 지시로 App Studio 소스와 검증 자료의 GitHub `main` 게시를 승인받았다. 로컬 DB·자격 증명·생성된 Next 타입 파일·격리 Portfolio 복사본은 게시 범위에서 제외한다. 검증 자료에서 로컬 절대경로와 내부 작업 ID를 제거했으며 원본은 로컬에 보존한다.

## 이전 기록 · Portfolio 격리 인수와 App Studio 입력 개선 — PARTIALLY_VERIFIED

- 2026-12-14 기준 App Studio `40d7bf0`, 원본 Portfolio `6fe9b3e`. 작업 시작 전에 있던 App Studio `frontend/next-env.d.ts` 변경을 보존했다. 원본 Portfolio 소스 및 기존 운영 서비스는 읽기 대상으로 유지했다.
- 원본의 422는 생성물과 용량 경계에서 재현했다. 독립 Git 복사본을 등록하여 지문 및 8종 문서 생성 PASS. MySQL·Redis·Spring·Next를 루프백 개발 환경으로 분리했고 갤러리, 파일·Git·Native 감지, iframe, 실제 상품 API를 확인했다. App Studio 기본 Gradle Runner는 파일 한도로 BLOCKED, 별도 격리 Gradle 테스트 5건 및 JAR PASS.
- 사용자 `+승인`의 작업 범위는 `/shop` 검색어와 카테고리 복원, 지정 Portfolio 파일 두 개다. Native Inspector 완료, Developer 파일 변경 관측. TypeScript·Node 6개·Chromium 1개·diff 확인 PASS. 별도 Native `review` 워크플로가 같은 소스 해시 및 증거를 확인해 PASS했다.
- 원래 Native 개발 실행은 120초 제한으로 종료됐고 `BLOCKED`에서 결과 기록이 거부됐다. App Studio 상위·하위 작업 상태는 `NEEDS_REVIEW`로 동기화했다. 활성 작업 0, 격리 Native 쓰기 권한 회수. 다음 작업은 근거 보존을 전제로 해당 Native 재개 계약 검토다.
- 사용자 응답과 실행 로그 분리, 세 표시 모드, 공통 AI 입력 구현. 실제 Codex 읽기 검수와 Chromium에서 Enter 단일 제출, 한국어 응답, 로그, 토큰 사용량 PASS. 독립 백엔드 247건, 프런트 빌드·타입 및 브라우저 PASS. 한글 조합은 Chromium 이벤트로 검증했다. 실기기 IME, 실제 모델 세션 재개, 채팅의 코드 전문 인라인 표시를 완료 처리하지 않았다.
- 실제 백엔드 재시작에서 합성 작업 중단 및 응답·원본·표시 모드 복원 PASS. 활성 SSE 연결을 유지한 첫 검증은 종료 대기에서 차단돼 성공 검증에서 연결을 먼저 닫았다. 기존 로컬 App Studio 빌드와 새 작업 트리의 격리 빌드는 별도다.
- 변경 파일은 백엔드 `job_response.py`, `main.py`, `runner.py`, 프런트 공통 composer·응답·작업 화면, 테스트와 검증 문서다. 재개 시 `project.json`, `ROADMAP.md` 및 `docs/portfolio-real-use.md`를 먼저 읽는다. Git 커밋·푸시·병합 및 운영 배포 미실행.

## 이전 기록 · HIER 로컬 후속 작업 — LOCAL_FOLLOWUP_VERIFIED

후속 사용자 요청에 따라 로컬 검증 스냅샷의 커밋·푸시를 승인받았다. 실제 Portfolio를 기본 로컬 등록부에 읽기 전용으로 등록했다. 파일·Git·역할 조회 PASS. 자동 인수는 소스 스냅샷 HTTP 422, AI 쓰기는 작업 트리 충돌 HTTP 409로 차단됐다. 실행 권한과 감시는 OFF, 활성 작업 0이다. 다음은 생성물 범위와 멀티모듈 실행 프로필을 구성해 기존 작업과 격리하는 것이다. 자세한 검수 결과는 docs/portfolio-local-readiness.md에 있다.

사용자 승인 1~4번 진행. 5번 원격 운영·출시는 ROADMAP의 추후 과제다. 기준 HEAD `09eedd8`이며 기존 `frontend/next-env.d.ts` 변경을 보존했다.

- 격리된 PID·마운트와 소유권 검사로 기존 차단 해소. 정확한 빈 Native 잠금 파일 예외 및 경계 회귀 추가.
- 읽기 전용 Inspector 25,007토큰 및 NEEDS_REVIEW, 실제 Developer→테스트→별도 Reviewer→Native result/next→Studio COMPLETED 확인.
- 동일 스냅샷의 A/B/C/D가 각 1회 과제 인수 기준을 통과. 토큰 수 147,130 / 112,435 / 199,256 / 112,117. 모델·캐시 통제 미충족으로 절감률·비용 미확인. 비교 웹 API 자동 실행은 미검증.
- 터미널 15초 재접속 및 소유 셸 종료, 버전 보호 사본/ETag 복원, Runner 중단 단계·사용량 보존. Chromium 파일 복원과 터미널 재접속 통과. 종속 작업 두 사례 개발 검증 PASS.
- 독립 QA는 터미널 테스트의 출력과 종료 프레임 수신 순서 가정을 발견했다. 테스트 보완 후 독립 전체 236 PASS, exit 0, 86.24초. 수정된 PTY 독립 3 PASS. 제품 결함은 관측되지 않았다.
- 정리: 격리 모델 실행 DB 모두 active jobs 0, 실행권한 회수, 관측되는 소유 프로세스 없음. 원본 Portfolio는 읽기 대상으로만 사용했다.
- 담당: backend 개발자는 Runner/PTY, frontend 담당은 파일 복원 및 브라우저, 독립 QA는 회귀·계약 검토, PM은 Native 격리/실측/최종 상태.
- 근거와 재개 지점은 docs/hierarchy-local-followup.md. 장시간 실모델 지속 운용·실기기/전체 접근성·고아 프로세스 자동 회수는 미검증.

## 이전 검증 기록

# HIER 검증 종료 — PARTIALLY_VERIFIED_NATIVE_BLOCKED

사용자 “계층형 오케스트레이션 검증 진행” 및 “재개” 승인으로 후속 검증을 수행했다.
기준 Git main 96575279ded22821e3a72bcc458ddb1c101f1a07, 시작 clean.
후속 사용자 “깃허브 커밋 및 푸시” 지시로 이번 수정·검증 스냅샷의 게시를 명시 승인받았다.
독립226 PASS 소스와 동일함을 재확인했으며 Native 차단 상태를 유지한다.
최종 보고 docs/hierarchy-validation-report.md. 결과별 실제 UTC 시간/명령/exit/source hash는 evidence 참조.

- 완료: 개발 target100/full218 PASS exit0, 독립 동일probe8/full226 PASS exit0(70.04초).
  원래62/187PASS 및 QA5PASS3FAIL/초기fixtureERROR 이력도 보존했다.
- 수정1/최대2회: QA01 oldgeneration완료승격 High, QA02 cancel부활 High,
  QA03 mode=[]TypeError Medium 해소. backend/hierarchy.py·adapters.py와회귀2파일만제품수정.
  hierarchy.py 5d0a1cf74ed8a3ae9929b8abb0d4918eb79bd557c2d8762c13eccb3033700bdd;
  adapters.py 62c4adb7799851fc79693421f55dd3e5e4a034c4b002dd142e56b381807db7ac.
- FE typecheck/build PASS(제품소스수정0), 실제PROJECT_NATIVE/MANUAL각11checksPASS,
  pageerror0·non-auth mutation0·1440/390lightdark/filter/export/offline복구. 실제디바이스/전체a11y미검증.
- 실제API: 등록·인수·세모드/role·auth/Origin/프로젝트경계·master-child/gateoff/cancel,
  MANUALtest process exit0·로그분리, JSON/CSV·4arm plan, restart보존/no-replay PASS.
  수정후HTTP mode[]422/cancelledsync불변·실OpenAPI저장PASS.
- 비교fixture: 같은SHA/소스/oracle의A/B/C/D4개독립.git/등록app·모드분리·파일격리PASS.
  baseline은NotImplementedError예상실패이며모델benchmark성공이아니다.
- Native: 원본Portfolio읽기복사본doctorPASS, actualone-stage(최대1run/120초/no fallback)준비.
  실제freshobserver가동일사용자3process cwd불명UNKNOWN→409로job제출전BLOCKED.
  모델/nativejob0, source동일, 안전검사완화없음. 실제모델호환성·독립Reviewer·전체workflow/4arm은미검증.
  data/hierarchy-native-validation의task c790b4ac-20c8-44c4-9244-5b133d0d971f와관측기록보존.
- 계측: 검증불가토큰/비용/호출수/절감률/성능개선값은UNKNOWN/null. 개발서브agent사용량도미계측.
- 정리PASS: data/hierarchy-validation(7apps/1종료testjob), data/hierarchy-native-validation(1app/jobs0),
  activejobs0·모든실행권한회수/watch·modelsOFF·DB/fixture/evidence보존·19765/14000반환,
  관측가능fixtureprocess0. 소유helperbackend모두종료. 원본Portfolio/운영/EC2/원격변경없음.
- 담당: backend_developer hierarchy_fix_round1 수정/자체검증, qa_reviewer hierarchy_qa_resume 독립재검수,
  mobile_developer hierarchy_ui_resume FE/브라우저, PM runtime·harness·실API·fixture/Native관측·최종상태.
  QA는구현수정없음. 기존분석/설계재작성없음. 검증세션에서는commit/push수행없음;
  후속사용자게시승인에따라수정과증거만기존origin/main에반영한다.
- 블로커: 실제Native권한·프로세스소유권을증명할격리UID/컨테이너/host관측·공유lease준비필요.
  이름만으로unknownprocess를CLEAR로취급하지말것. 원본Portfolio의다른작업/운영은건드리지말것.
- 정확한재개: 본STATE/project/최종QA·validationreport·동결hash확인→Native차단task/권한/evidence검토→
  실제소유권증명가능한격리방안확정후current-stage1회와실status/usage/독립검수검증.
  기존통과226/브라우저는새소스·조건변경없으면이유없이반복하지말것.
  4arm실측은동등품질/실측controls가준비된뒤별도진행하며완료·절감률을임의생성하지말것.

## 이전 구현/게시 기록

# HIER — IMPLEMENTED_PENDING_VERIFICATION

후속 사용자 지시 **“깃허브 커밋 및 푸시”**에 따라 현재 구현 스냅샷의 commit/push를
명시 승인받았다. 기존 구현 세션의 Git 변경 금지에 대한 후속 승인이다. 아래 실행 검증
제한과 NOT TESTED 상태는 유지한다. 현재 main/origin main 기준 a70414c에서 이 범위만 게시한다.
GitHub 반영 결과는 해당 커밋과 원격 SHA 대조로 확인하며, 배포·실행 검증 승인으로 확대하지 않는다.

사용자 [자동] 계층형 오케스트레이션/계측·4arm 비교 요청을 수행한다. 이번에는
코드·테스트/fixture·검증계획·문서까지만 작성한다. 모델·네이티브위임·테스트·빌드·
타입검사·벤치마크·최종 독립검수·외부서버·Git mutation은 실행하지 않는다.
최종은 IMPLEMENTED_PENDING_VERIFICATION. 이전 AUTO 125PASS는 새 변경의 결과가 아니다.

- AppStudio 기준: main a70414cef2d1723424ef79edceca6847a00dd334, 시작git clean.
- Portfolio 기준: feat/autonomous-ax-m1, 1b163d8e774c92cbd39a1bc7fba66efe8543c81b.
  .codex/config 및 AX continuation 등 다수사용자변경. 읽기전용, 실제등록/위임/소스수정 없음.
- Portfolio 자체CLI: scripts/orchestration/portfolio.py와policy/permissions/telemetry, nativeTOML,
  scripts/codex/run.sh·docs/ai관련절 정적읽기. CLI명령(--help포함)/import실행금지.
  run은현재stage만실행하고REVIEW후명시적결과/next필요. cancel CLI없음. 모델/effort는native우선.
- 담당: product_planner /root/hierarchy_plan 분류·설계, ux_designer /root/hierarchy_ux UX계약,
  backend_developer /root/hierarchy_backend adapter/hierarchy/기존Runner·autonomy·store·API/fixture,
  mobile_developer /root/hierarchy_frontend 기존WebUI/guard/후속browser코드,
  PM 계측·비교실행기·테스트코드·통합문서·상태. 같은파일동시수정없음.
  내부기획/구현분담은개발작업이며 제품agent위임시험은하지않음. 최종검수role호출없음.
- A/B/C/D고정: A단일Codex, B프로젝트자체, CStudio관리형, D계층형. 비용/절감/성공값생성금지.
- 작성: versioned Portfolio형adapter/실제role mapping/3modes/master-child소유권·source pin·
  evidence sync·외부Codex/dirty/lease writer차단·재시작interrupted, 기존화면과API 연결.
  native모델/effort유지, CLI없는cancel/전체autoresult-next 미지원. basicgate off.
- 작성: execution telemetry+canonical ledger(UNKNOWN/부분합/중복제거/UTC/export/마스킹),
  A/B/C/D plan·cyclic반복순서·privatefixture·trusted기존Runner checkpoint coordinator.
  실제host grants/observer/evaluator와nativePM·mandatory test증거 인수는후속작업.
- 변경파일: backend/{adapters,hierarchy,usage_ledger,comparisons}.py신규,
  backend/{main,runner,autonomy,projects,store,execution}.py확장, frontend기존9+신규5,
  tests3/합성fixture·verificationbenchmark/acceptancefixture·docs9/ROADMAP/본상태/project.
- 마지막허용정적확인: Python AST/JSON sourceparse와gitdiff whitespace만. 상세명령/exit/hash는
  docs/evidence/hierarchy-static.json. 프로젝트import·compile·실행검증대체아님.
- 이번변경테스트/통합/typecheck/build/browser/native/제품모델/benchmark/최종독립QA:
  NOT TESTED. 모델비용/토큰절감/성능값없음. 이전AUTO PASS를새변경에상속하지않음.
- 실제Portfolio/전역설정/인증/운영/원격서버/Gitcommit·push·merge수행없음.
  이작업검증용서버/프로세스는시작하지않았음. 기존다른세션프로세스는건드리지않음.
- 블로커/제한: 사용자요청상검증직전중단. actualPortfolio dirty·외부세션불명확, 공유atomiclease없음,
  nativecancel/fullworkflow미지원. exactscope/hostqualityevaluator·실제모델호환성미검증.
- 정확한재개: docs/hierarchy-report.md와hierarchy-verification.md→현재diff/변경policy digest만확인→
  허용된후속검증세션에서새unit/기존회귀→FEtypecheck/build→격리API/UI→독립검수.
  실제모델/native/benchmark는격리fixture·예산·신선grant가승인된범위에서만진행.
  기존분석/설계를처음부터반복하지않는다. 후속사용자승인으로검증대기스냅샷을커밋/푸시하며,
  기능검증완료또는운영출시가능판정으로취급하지않는다.

## 이전 AUTO 완료 기록(새 HIER 검증으로 상속 금지)

# App Studio AUTO — 로컬 핵심 범위 구현·검증 완료

현재: **PASS / 검토·커밋 가능한 상태**. 실제 Git stage/commit/push와 운영 배포는
하지 않았다. 전체 WEB 잔여 기능이나 원격 운영 출시까지 완료한 것은 아니다.

## 완료한 작업

- 기존 CLI·9개 역할·모델 상속·Runner/queue/claim·SQLite·Git/파일 경계를 재사용했다.
- 프로젝트 인수, 8문서 버전/근거, source/Git/document/test 지문, debounce/no-op/STALE,
  구조화 로드맵·명시 승인·한도·실개발/테스트/별도검수·상태 갱신을 구현했다.
- 기존 Overview/Settings/gallery/terminal/JobDetail을 확장했다. runtime API proxy,
  포트·DB 분리, 실제 SQLite online backup/offline restore, 재시작 복구를 추가했다.
- QA01 편집 권한, QA02 artifact 정확 subtree, QA03 동의 재확인은 마지막 자동2회 안에서
  수정·검증했다. 이후 QA04 실제 모델 역할 불일치를 보고하고 미적용안을 준비했다.
  사용자의 추가 “재개” 뒤 registry 전달 한 건/재검증1회로 범위를 알리고 적용했다.
  실제 변경은 5개 물리행과 4개 회귀 사례다. 새 역할/모델/별칭 치환/검증 완화 없음.

## 최종 검증

- 개발자 target48 PASS/39.66s, full125 PASS/64.16s, exit0.
  독립 QA full125 PASS/64.17s, exit0. 기존 CLI/maintenance/Git/concurrency 포함.
- 실제 분석 f7b2a274: Inspector/Architect/Reviewer 각각 exit0·별도 session,
  reviewed 8문서 v8 게시. 실제 incremental/full 및 산출물-only에서 extra model jobs0.
- 실제 SUB-001: ai/test/review 총3jobs·재작업0·실test exit0·별도 검수와 source/config 일치,
  문서/테스트 hash 보존. task checks_passed, review NEEDS_REVIEW; 인간 PASS/출시 승인 아님.
- 실제 UI: 8문서/Enter, 1440light·390dark·overflow없음·pageerror0, B 로드맵 폼 저장,
  offline 오류 PASS. 첫 selector timeout은 harness만 수정했고 이전 실패 이력도 보존했다.
- 개발 완료 뒤 실제 watcher 정적 v6 갱신·완료 근거/run 보존·추가 model0 PASS.
  이후 최종 모델 검토 v8 게시 완료. 기존 v6/history/run도 보존됐다.
- 실제 online backup·live restore 차단·별도 offline restore·8문서/상태/세션 무효화 PASS.
- 실제 graceful 재시작에서 running 수동 test child 정리·interrupted·문서/이력 보존 PASS.
  추가로 인간 게이트가 있는 실제 active 자동 run(첫 제출 전, jobs0)에서 소유 backend를
  강제 중단하고 재기동해 interrupted/checkpoint/source/8docs 보존·재제출0 PASS.
  실제 active AI-child crash나 전원 장애를 검증했다고 주장하지 않는다.
- 프런트엔드는 이전 typecheck/build PASS 후 구현 변경 없음. 같은 production을 실제 검증.
  사용자 next-env의 dev routes/root-params 두 import를 그대로 보존했다.

## 소유 및 정리

- Git main 기준618f969. 기존 사용자 D root Makefile / M frontend/next-env.d.ts 보존.
  외부 프로젝트·모델/라우터 전역·포트폴리오·EC2·운영 서비스 변경 없음.
- backend_developer 구현/48·125 자체검증, qa_reviewer 독립125·실증 대조 완료.
  PM은 runtime/maintenance/verification drivers/보고/STATE/project/ROADMAP 소유.
- 최종 동결 SHA: autonomy.py 250ca55beb6b762e9578f60466efb6561024c30f76822dce1a28b3f2cfe08e52;
  projects.py 9cbf7174c238af3d6ccd9177a0902334bf4345b3d16a994f2dab74bc50daeb4e;
  test_autonomy.py fe2ae50995763034305ded4497e3eba85c819890d5b4d37bb93b46bec0994cb6.
- 소유 최종 launcher50352 exit0 정상 종료. 18765/13000 포트 해제, backend lease 반환,
  DB active jobs0, fixture watch/use_models false. QA/개발자 소유 실행 세션도 없음.
  controlled crash의 이전 launcher42930 exit247은 의도한 SIGKILL 결과다.
- 테스트 데이터/토큰/DB/.venv/node_modules/.next는 Git 후보에서 제외한다.
  사용자 기존 rootMakefile/next-env 변경을 자동 stage하지 않는다.

## 보고·증거·다음 단계

- docs/autonomy-report.md: 재사용/신규/부분/미지원·실행 명령·검증 결과·다음 범위.
- docs/autonomy-qa.md, autonomy-backend.md: 독립/개발자 원문 명령·exit·snapshot 구분.
- docs/evidence/autonomy-resume-results.json: 단계별 PASS와 이전 BLOCKED/selector 실패 이력.
- autonomy-final-observed.json, autonomy-backup-results.json, autonomy-restart-results.json,
  autonomy-checkpoint-crash-results.json, autonomy-cleanup-results.json, autonomy-candidate-check.json.
- API docs/openapi.json 갱신, 실행/백업 docs/autonomy-runtime.md, EC2는 docs/ec2-plan.md 문서만.
- 다음 세션: 이 상태/project/ROADMAP/최종 보고와 git status부터 읽는다. 이미 완료한
  분석·설계·실모델·회귀를 이유 없이 반복하지 않는다. 새 범위 선정 또는 명시적인
  Git 지시가 오면 후보 allowlist/staged diff 검토 후 진행한다.
- 모델 없는 실제 서버만 열려면 python3 run.py --production --backend-port 18765
  --frontend-port 13000 --data-dir data/autonomy-verification 를 사용한다(한 줄 명령).
  이는 테스트 DB다. 기본 실행은 README와 같은 별도 data/를 사용한다.
- autonomy_resume_check.py prepare는 fixture baseline을 다시 쓰므로 재개 시 반복하지 않는다.
  사용자 후속 수정 계획은 실제 로드맵/권한/소스 기준을 새로 확인해 승인한다.

## 남은 범위

현재 AUTO 차단 결함 없음. CPU/디스크 hard quota·강제 token/cost cap, 원격 다중 사용자,
실제 EC2, 전체 접근성/실기기/모든 control-UI 경로/장시간 부하, active AI-child crash/
전원 장애는 미지원 또는 미검증으로 보존한다. 기존 WEB 잔여는 docs/FINAL-REPORT.md.
금액은 UNKNOWN, 측정된 토큰만 사용한다. DB 백업은 프로젝트 환경변수를 포함할 수
있으므로 민감 데이터로 취급한다. 전체 출시 승인은 별도다.
