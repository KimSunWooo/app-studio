# AUTO 독립 QA

검수일: 2026-12-13. 최초 독립 세션 `/root/autonomy_qa`; 최종 재검수 담당 fresh `qa_reviewer` 세션 `/root/autonomy_qa_final`.
범위: `docs/autonomy-plan.md` AC-01..10 및 `autonomy-reuse.md` AUT-01..14.
구현 수정 없음. 이 문서와 `verification/autonomy_qa_probe.py`만 소유한다.
과거 QA의 provider 오류·70개 회귀 결과를 이번 결과로 상속하지 않는다.

현재 상태: **PASS — 승인된 로컬 AUTO 검증 범위**. 외부 출시 승인이나 전체 Web 제품 완료 판정이 아니다.
QA-AUTO-01·02·03과 사용자 별도 추가 승인된 QA-AUTO-04는 수정 후 독립 검수 PASS다.
최신 전체125 회귀·실3단계/8문서·실autodev·브라우저·재시작/복구 증거를 대조했다.
실제 AI-child 강제 종료, 전원 장애와 아래 범위 밖 미실행 검증은 NOT TESTED로 남긴다.
이전 FAIL/BLOCKED 이력은 삭제하지 않았다.
아래 Q-01..12와 중단 직전 관측은 과거 기록이며, 최신 결과는 최종 재검수 절을 따른다.
단위 테스트의 AI executor double은 실제 모델 호출 증거가 아니다.
외부 배포·EC2·Git remote 변경·계정/결제 실행은 수행하지 않는다.

## 독립 실행 기록

명시하지 않은 cwd는 `/home/sw/DevSpace/app-studio/workspace/web-platform`이다.
도구 실행 원문은 이번 QA 세션의 chunk ID로 식별하며, 별도 원문 로그 파일이
없는 항목은 아래에 실제 출력과 종료코드를 보존한다.

| ID | 명령 / 관측 | exit | 판정 / 증거 |
| --- | --- | --- | --- |
| Q-01 | `.venv/bin/python -m pytest -q tests/test_maintenance.py` → `7 passed in 0.25s` | 0 | PASS, chunk `d0d125`; WAL online snapshot, private mode, offline lease, session invalidation, invalid archive, symlink, invalid ports |
| Q-02 | frontend cwd `npm run typecheck` → `tsc --noEmit` | 0 | PASS, chunk `a88568` |
| Q-03 | frontend cwd `npm run build` via Python subprocess(timeout=180), `next-env.d.ts` bytes saved in memory and restored in finally; restored-byte equality asserted | 0 | PASS, chunks `d81ba4`, `35514d`; Next 16.5.1 production build, dynamic `/api/[...path]` |
| Q-04 | `timeout 35s env PYTHONPATH=tests .venv/bin/python -m pytest -q verification/autonomy_qa_probe.py -o faulthandler_timeout=20` in sandbox | 124 | BLOCKED, chunks `135a24`, `a7584e`; 20s stack shows TestClient.__enter__/AnyIO portal blocked, bounded termination at 35s; application assertion not reached |
| Q-05 | Q-04 same command with formal host permission; concurrent developer helper now granted edit=True, so probe prerequisite `not permissions['edit']` failed before start | 1 | FAIL of obsolete probe setup, chunk `70af5d`; **not** evidence of an actual permission bypass |
| Q-06 | Probe now explicitly revokes edit; `timeout 40s env PYTHONPATH=tests .venv/bin/python -m pytest -q verification/autonomy_qa_probe.py -o faulthandler_timeout=25` with formal host permission → `1 passed in 0.75s` | 0 | PASS, chunk `861257`; ai/execute=True and edit=False → start403, jobs=[], main.py unchanged |
| Q-07 | `.venv/bin/python -m pytest -q tests verification/autonomy_qa_probe.py -o faulthandler_timeout=40` with formal host permission → `104 passed in 48.40s` | 0 | PASS, chunk `60feb1`; before final second rework, includes 1 independent probe; AI doubles are boundary tests |
| Q-08 | package scripts / installed project config inspection | 0 | PASS for inspection; dedicated lint and frontend unit commands are absent, so lint/frontend-unit NOT TESTED (not fabricated PASS) |
| Q-09 | `env PYTHONPATH=tests .venv/bin/python -m pytest -q verification/autonomy_qa_probe.py -o faulthandler_timeout=25` with formal host permission → `2 failed, 1 passed in 1.81s` | 1 | FAIL, chunk `4748a9`; QA-AUTO-02/03 reproduced on safe fixtures, no actual AI call |
| Q-10 | `env PYTHONPATH=tests PLAYWRIGHT_BROWSERS_PATH=data/browsers .venv/bin/python verification/autonomy_qa_probe.py` | 1 | Probe setup FAIL, chunk `ffea29`; backend module import failed before login or browser launch, no project change |
| Q-11 | `env PYTHONPATH=.:tests PLAYWRIGHT_BROWSERS_PATH=data/browsers .venv/bin/python verification/autonomy_qa_probe.py` with formal host permission | 0 | PASS for read-only live inspection/browser, chunk `b9cdaa`; observed details below, not a full workflow completion verdict |
| Q-12 | On user pause, `ps -u sw -o pid,ppid,stat,args` | 0 | PASS for sandbox-visible process inspection, chunk `fff586`; only sandbox wrapper/ps visible. Host-wide process cleanup cannot be inferred from this namespace |

Q-03 reproducible preservation wrapper:

```python
from pathlib import Path
import subprocess
p = Path('next-env.d.ts')
original = p.read_bytes()
try:
    result = subprocess.run(['npm', 'run', 'build'], timeout=180)
finally:
    p.write_bytes(original)
assert p.read_bytes() == original
raise SystemExit(result.returncode)
```

## Finding 및 재검수

**QA-AUTO-01 / HIGH / 수정 후 PASS:** 새 자율 진행의 편집 권한 게이트 누락.
최초 읽기 검토 당시 `backend/autonomy.py:start`, `control(resume)`, `advance`는
ai/execute만 검사했다. `Runner.submit(kind=ai)`는 ai 권한을 검사하고
`ai_argv()`는 implementation에 workspace-write를 선택하므로 새 자동화의
ai/execute/edit 명시 권한 계약과 맞지 않았다. PM에 근거를 전달했으며
개발자가 해당 세 경로에 edit 게이트를 추가했다. 최종 소스 위치는
`backend/autonomy.py:330`, `:367`, `:510`; 일반 수동 AI 정책은 이번 수정 범위 밖이다.

재현/기대: 기존 safe fixture를 인수하고 ai/execute=True, edit=False로 설정한 뒤
명시 승인 start 요청. 기대 403·작업 미제출·파일 불변. 실제 수정 후 Q-06에서
세 조건 모두 관측했다. 수정 전 host 실행은 개발자의 helper 변경과 겹쳤으므로
**수정 전 실제 우회 재현은 NOT TESTED**, 정적 경로 결함만 확인했다.
QA는 구현을 수정하지 않았다. PM이 이번 묶음을 재작업 1/2로 관리한다.

**QA-AUTO-02 / MEDIUM / 수정 후 PASS (최초 FAIL 기록):** 빌드 산출물 문서만 바뀌어도 no-op 깨짐.
`backend/autonomy.py:156` 부근 baseline의 document hashes가 `file_snapshot()` 전체
결과를 사용해 configured artifact_path 제외 규칙과 불일치한다.
재현: Q-09의 `test_qa_generated_artifact_documents_do_not_invalidate_source_analysis`.
기존 fixture 분석 후 기본 artifact_path인 `dist/report.md`만 생성했다.
실제 source_fingerprint는 동일하지만 doc_fingerprint와 baseline digest는 달라지고
full analysis 응답은 `unchanged=False`. 기대는 unchanged=True·모델 추가 호출0이다.
모델 자체는 실행하지 않았으므로 실제 추가 모델 호출을 관측했다고 주장하지 않는다.
반복 build가 모델 재분석/비용과 계획 stale를 유발할 경로를 정적으로 확인했다.

**QA-AUTO-03 / HIGH / 수정 후 PASS (최초 FAIL 기록):** 일시정지 후 자체 orchestration 동의를 철회해도 재개됨.
`backend/autonomy.py:367` resume와 `:510` advance가 ai/execute/edit는 재확인하지만
자체 agents가 존재하는 프로젝트의 orchestration_opt_in은 재확인하지 않는다.
재현: Q-09의 `test_qa_resume_rechecks_revoked_orchestration_consent`.
격리 fixture에 `.codex/agents/backend_developer.toml`을 만들고 실제 analyze 결과의
agents를 저장했다. opt_in=True로 승인 start, 작업 없는 안전 checkpoint에서 pause,
opt_in=False로 철회한 다음 confirmed resume. 기대403/409·추가 작업0;
실제200/running. scheduler advance만 no-op로 hold하여 외부 실행 없이 상태 검증했다.
실제 모델이 철회 후 실행됐다는 주장은 하지 않는다. start에서만 동의를 확인하는
현재 경로로는 재개 이후 다음 implementation 제출을 차단하지 못한다.

PM에게 QA-AUTO-02/03을 최종 재작업 2/2 묶음으로 전달했다. 아래 최종 재검수 Q-13에서 세 기존 독립 probe와 확장 회귀가 PASS했다.

## 중단 직전 실제 API·브라우저 관측

Q-11은 PM 소유 격리 서버 18765/13000을 읽기만 했다. 로그인 세션 생성 외
프로젝트·로드맵·작업 변경은 하지 않았다. 두 fixture ID 각각 동일 generation의
8문서를 조회했고 B는 awaiting_permission/jobs0이었다. A의 실제 Inspector
`b26c1337-679b-4af4-b686-0da77f6ea05d`, Architect
`61556f3c-7182-47fe-a1c2-8fa4857bfbbb`, Reviewer
`af70bb71-5ed7-4c36-a9cf-14caf3d57aa3`는 모두 succeeded/exit0이고 서로 다른
observed session ID였다. 그러나 당시 A의 analysis.status는 **blocked**였다.
따라서 3개 프로세스 성공을 reviewed 문서 게시 성공으로 판정하지 않았다.
top-level observed_model은 null이었고 phases 메타데이터의 모델 대조는 중단으로
NOT TESTED다. 모델이 무엇이었다고 추정하지 않는다.

A 자동 개발에서는 implementation/test/review 일부 succeeded를 실제 API에서
조회했으며 read-only review의 verification_status는 NEEDS_REVIEW였다.
마지막 관측 당시 rework 이후 run=running/task=testing이었고 사용자 중단이
이후 도착했다. **최종 CHECKS_PASSED·human 완료·출시 성공은 미관측**이다.
PM evidence `docs/evidence/autonomy-live-results.json`은 진행 중 산출물이며
독립 검수 원문 Q-11과 구분한다. PM 전달 기준 driver72570은 exit130,
launcher72885는 exit0으로 검증 소유 서버를 종료했다. 이것은 PM의 정리 보고다.

독립 브라우저는 실제 cookie/runtime proxy를 통해 Overview를 열고 8문서를
확인했다. native SUMMARY에 focus하고 Enter로 문서를 펼쳐 내용 표시를 확인했다.
1440×1000 및 390×844 dark에서 수평 overflow=False, pageerror=[]였으며
offline 상태에서 조회 오류가 보이고 online 복귀 후 재조회할 수 있었다.
모든 브라우저는 Q-11 정상 종료 시 browser.close()로 닫혔다.
작업 편집/저장·start/pause/stop/resume UI 실제 실행, full keyboard traversal,
스크린리더/대비/device 검증은 NOT TESTED다.

## PRD 기능별 최신 판정

Q-13의 모든 회귀 경계는 최신 registry 수정 후 Q-20에서도 재실행 PASS했다. 실서비스 관측은 각 Q 실행 시점으로 한정한다.

| 기능 / AC | 독립 근거 | 판정 / 남은 한계 |
| --- | --- | --- |
| AUT-01 / AC-01 | Q-13 deterministic intake/no source writes·no-model/no-op 회귀 PASS; Q-14 기존 fixture 2개 각각 8문서·B jobs0/awaiting_permission | PASS(격리 API/fixture); 등록 최초 흐름 실증은 기존 PM evidence이며 독립 재등록하지 않음 |
| AUT-02,03,06 / AC-05 | Q-13 source-change STALE, incomplete/symlink source 차단, Git boundary/claim/concurrency/project isolation 회귀 | PASS(안전 fixture·실 Git/명령 경계), 새 인터넷 공개 배포 보안 감사 아님 |
| AUT-04,05 / AC-02 | Q-18 추가 승인 후 실제 Inspector·Architect·Reviewer exit0/readonly/별도3session·동일source/config·구조화PASS | **PASS(실 3단계)**; 이전 Q-15 invalid-role BLOCKED 이력 보존. 특정 모델명은 관측 불가/상속으로 표시 |
| AUT-07 / AC-03 | Q-13 8문서 원자 게시·immutable history·원본 불변; Q-14 양쪽 각각 같은 generation/version의 8문서 | PASS; Q-18에서 generation f7b2a274의 v8 reviewed 문서8개도 독립 확인 |
| AUT-08 / AC-04 | Q-13 artifact-only full no-op·source docs invalidate·debounce coalesce PASS; Q-14 API read는 모델 제출 안 함 | PASS(회귀). 추가 승인 후 PM 실incremental/full/artifact-only no-op·모델추가0 PASS; 원래 HTTP body는 미보존, 독립 분석POST는 하지 않음 |
| AUT-09,11 / AC-06 | Q-17 실제 수동 승인 유효 역할 계획 run completed/3 jobs·실 test exit0·별도 readonly review session·acceptance PASS·unknowns[]·현재 source/config 일치·checks_passed | **PASS(해당 실제 fixture/task)**. human NEEDS_REVIEW 유지; Q-17 수동 승인 plan과 Q-18 실제 모델 계획 게시는 별도 근거 |
| AUT-10 / AC-07 | Q-13 jobs/runtime/max-rework2·path violation 보존·pause/stop·human gate·cost/token cap 차단 PASS; QA03 현재 동의 재확인 PASS | PASS(경계 회귀), 모든 실패 한도의 실모델 통합 NOT TESTED; active 철회는 DB injection이며 실제 UI 철회 증거 아님 |
| AUT-07,13 / AC-08 | Q-20 recovery/maintenance 회귀 PASS; PM 실online backup/offline restore·수동test graceful restart·gated active-run crash/recovery PASS; Q-21 최종 state/hash/checkpoint/history 독립 대조 | **PASS(실행한 복구 범위)**. 실제 AI-child 강제 종료·전원 장애 NOT TESTED |
| AUT-12 / AC-09 | Q-14 실제 1440/390 dark·Summary Enter·8문서·blocked/unknown·offline visible error·pageerror0 | PASS(관측한 읽기 흐름). PM 실 task 계획 폼 저장/jobs추가0 PASS와 독립 읽기 흐름을 구분. start/pause/stop/resume API 회귀 PASS, control 전체 실UI·screenreader/대비/device NOT TESTED |
| AUT-13 / AC-08 | Q-14 실제 production 13000 proxy→18765 authenticated runtime/8문서; Q-13 auth/Origin/runtime regression | PASS(읽기 API/cookie/proxy). PTY/SSE는 과거 PM 증거, 이번 독립 재실행 안 함 |
| AUT-14 | EC2 문서에 별도 환경·승인·비용·미실행 표시 | PASS(문서 범위); 실제 EC2 접속/배포 NOT TESTED, 로컬 인수 범위 밖 |
| 전체 / AC-10 | Q-20 최신125 tests exit0; Q-02/03 기존 frontend type/build PASS(이후 FE 구현변경0); Q-14/18/21 실browser/model/recovery 대조 PASS | **PASS(승인된 로컬 추가 기능 범위)**. lint/frontend-unit은 실행 script 부재 NOT TESTED; 외부 출시/전체 Web 제품 인수 판정 아님 |

## 오류·접근성·보안·개인정보 범위

- 오류/오프라인: Q-14 browser offline/read error 표시와 online 재조회 PASS. 프록시 502 및 mutation 결과 불명 시 재제출 방지 경로는 정적 확인; 진행 중 mutation의 실제 연결 중단·복원은 NOT TESTED.
- 권한/인증/프로젝트 경계: 신규 edit 게이트와 동의 재확인 Q-13 PASS. auth/Origin/Host·교차 프로젝트·비밀/경로·Git 회귀도 Q-13에 포함됐다. 실제 인터넷 공개 환경은 NOT TESTED.
- 개인정보: source refs와 sanitized job/DB 저장 경로, 민감 파일 제외를 읽기 검토했다. 실제 비밀 sentinel 회귀는 Q-13의 격리 fixture 결과로 한정한다. 전체 환경값/인증 토큰을 이 문서에 수집하지 않았다.
- 접근성: label/status/native controls 정적 확인 및 Q-14 실제 Summary Enter·390px 검증 PASS. 스크린리더·실 device·전체 control 키보드 순회·완전한 WCAG/색 대비 감사는 NOT TESTED.
- 결제 sandbox: 이번 기능에 과금/새 결제 통합 없음. 실행 NOT TESTED(적용 범위 밖). 미계측 cost/tokens는 unknown이며 hard cap 요청을 차단한다.
- CPU/disk hard quota, power-loss 복구, 장시간 부하, 인터넷 공개/원격 PTY, 실제 EC2는 NOT TESTED. capabilities/documented limitation과 제품 완료를 구분한다.

## 최종 재검수 — 재개 후 동결 소스

이번 QA는 구현·fixture source·STATE/project·frontend를 수정하지 않았다. 기존 독립
세 probe도 그대로 사용했다. 다른 역할/PM 결과는 독립 실행과 명시적으로 구분한다.
실 모델/자동 개발/analysis POST를 새로 제출하지 않고 기존 실제 작업을 읽었다.

소스 확인 `sha256sum backend/autonomy.py backend/projects.py` exit0, chunk `81383b`; 인계 freeze 값과 동일:

```text
00138e0b12d98b67428b34a5520821cbffc9c6dfd88c0657078a713337498d3b  backend/autonomy.py
9cbf7174c238af3d6ccd9177a0902334bf4345b3d16a994f2dab74bc50daeb4e  backend/projects.py
```

| ID | 명령 / 관측 | exit | 판정 / 증거 |
| --- | --- | --- | --- |
| Q-13 | `timeout 180s env PYTHONPATH=.:tests .venv/bin/python -m pytest -q tests verification/test_legacy_cli.py verification/autonomy_qa_probe.py -o faulthandler_timeout=60` with formal host permission | 0 | **PASS `121 passed, 1 warning in 60.51s`**, chunks `a78a2b`, `e08cdd`, `1a4558`; backend/API/unit/integration/concurrency/Git boundary/autonomy/maintenance/legacy CLI + 기존 독립3 probes 포함 |
| Q-14 | `timeout 90s env PYTHONPATH=.:tests PLAYWRIGHT_BROWSERS_PATH=data/browsers .venv/bin/python verification/autonomy_qa_probe.py` with formal host permission | 0 | **PASS(읽기 실제 API/browser)**, chunks `e8ff03`, `d3959d`; runtime18765/13000, 양 fixture 각각8 docs/단일 generation, Summary Enter,1440×1000 및390×844 dark overflowFalse, offline error visible, page_errors=[] |
| Q-15 | Python/httpx 로그인 후 `GET /api/apps/{id}/agents`, 기존 Architect `GET /api/apps/{id}/jobs/1e552876-64b5-4157-ae82-07b1daf01354`; `backend.autonomy.structured(job)`로 실제 마지막 assistant JSON을 파싱하여 task roles 대조 | 0 | 관측 **PASS / 제품 AC-02 FAIL**, chunk `ef55fe`; 실허용role9개중 qa_engineer/code_reviewer 없음, 실제 tasks에 존재, prompt의 정확한 role registry 없음 |
| Q-16 | `backend/autonomy.py`, `backend/projects.py`, `backend/runner.py`, 새 boundary tests 읽기 | 0 | PASS(검토), chunks `a27c17`, `494bf1`, `b2e614`; 아래 기준 유지 확인 |
| Q-17 | Python/httpx로 기존 `GET /api/apps/{id}/autonomy` 및 run.jobs 각각 `GET .../jobs/{jobid}`를 조회하고 실 command/exit·session·fingerprint·structured review를 assert | 0 | **PASS(실 자동 개발)**, chunk `fc9697`; run `d526219c-6059-4eac-ae4b-26f395f64959` completed, jobs3/reworks0, ai→test→review all exit0, 실 test `python3 -B test_calc.py`, 별도 readonly review/NEEDS_REVIEW, task checks_passed |

Q-13의 warning은 기존 Starlette/httpx deprecation 1건이며 테스트 실패가 아니다.
명령은 프로젝트 `.venv`와 설치된 의존성만 사용했다. unit AI executor doubles는
실 모델 증거가 아니다. 실제 subprocess test exit/log 검증은 이 경계 범위의 근거다.

QA02 확장 테스트는 `dist`, `build/out`, `generated.md`, 정확한 `README.md` 파일
설정을 검증한다. 제외 경로와 닮은 prefix 및 `src/` 아래 같은 basename은 source로
남고 root ROADMAP 등도 보존된다. artifact-only baseline/full no-op·jobs0,
실제 root/source 문서 변경은 invalidate, 문서 evidence/module list와 hashes 일치가
Q-13에 포함됐다. 따라서 이전 독립 no-op finding은 수정 후 PASS다.

QA03은 새로 생긴 프로젝트 role을 cached analysis 갱신 전에도 발견한다.
start/resume/advance와 실제 submit 직전 현재 ai/execute/edit·orchestration 동의를
확인한다. select→implementation, test, review 제출 차단과 active implement/test/review
취소 경계가 Q-13에 포함됐다. 기존 paused→동의철회→resume 독립 probe도 PASS다.
active tests는 public settings PATCH가 busy409임을 먼저 assert한 뒤 격리 DB에
administrative-state injection을 수행한다. **실 UI/API에서 active job 동의 철회에
성공했다는 증거가 아니다.** active owned job 취소·successor0은 PASS이며, unrelated
실 job을 동시에 둔 취소 격리 시나리오는 NOT TESTED다(소스는 run 소유권 비교).
recovery fixture는 권한을 만족시킨 후 불완전 checkpoint409·docs8·jobs0을 검증한다.
이 전제 수정으로 checkpoint 거부 기준을 완화하지 않았다.

prompt 검토 결과 intake accuracy와 제품 출시 verdict를 구분하되 unresolved intake
claims는 unknowns에서 지울 수 없게 명시한다. 자동 코드 review는 정확한 task
acceptance/required_test_profiles를 verdict 범위로 명시하고 범위 밖 체크는
`supplemental_checks: NOT_TESTED`로 보존한다. supplied supplemental PASS는 Q-13에서
거부됐다. validator의 verdict PASS·unknowns=[]·valid concrete refs·high finding
차단·정확한 acceptance equality·실 test exit0·source/execution fingerprint 일치·
implementation과 별도 observed review session 기준은 유지된다. 이 검토는 실제
모델이 해당 조건을 충족했다는 증거가 아니며 최종 통합 결과와 분리한다.

### QA-AUTO-04 / HIGH / 최초 BLOCKED 이력: 실제 모델이 없는 역할을 계획에 생성

재현은 새 모델 요청 없이 기존 generation `680f6069-ff8f-4982-962d-f47f8baea676`과
Architect job `1e552876-64b5-4157-ae82-07b1daf01354`의 저장된 최종 JSON을 조회한다.
실 tasks의 agent는 backend_developer/qa_engineer/code_reviewer다. 실제 project agents
API의 허용 목록은 backend_developer/business_analyst/growth_analyst/market_research/
mobile_developer/product_planner/qa_reviewer/release_manager/ux_designer이며 후자 두 role이 없다.
기대: 실제 role을 선택한 plan이 별도 Reviewer까지 통과하거나 근거와 함께 BLOCKED.
관측: Inspector·Architect process succeeded/exit0·서로 다른 session이지만
`validate_tasks`가 `Task must select an existing role`로 차단하고 Reviewer는 제출되지 않았다.
**안전 validator 차단은 PASS, 실제 3단계 분석/게시 AC-02는 FAIL**이다.

`submit_analysis`는 Architect 프롬프트에 backend_developer 예시는 주지만 실제
`agents(app['path'])` 목록을 주입하지 않는다. 실제 저장 job.prompt에도 registry,
allowed/existing-role 지시와 qa_reviewer 이름이 없었다. `Runner.ai_argv`는 선택된
product_planner instructions를 붙이며 전체 registry는 붙이지 않는다. 따라서
**role registry 미제공은 확인된 기여 요인**이다. 모델 출력 원인의 유일한 근본 원인으로
단정하지 않는다. invalid role을 alias로 바꾸거나 validator를 완화해서 PASS시키지 않았다.
이번 최종2/2 이후 3차 자동 수정은 하지 않았고 PM에 즉시 HIGH/BLOCKED로 전달했다.

실 model phase metadata는 requested_model=null, model_source=inherited였고 observed_model 정보는 제공되지 않았다.
특정 모델명을 추정하지 않는다. Q-14 때 A run=interrupted/task=reviewing, B는
awaiting_permission/jobs0이었다. 과거 3개 analysis job 성공과 현재 새 generation의
2개 process 성공을 합쳐 3단계 PASS라고 주장하지 않는다.

### PM 증거와 남은 필수 검증

`docs/evidence/autonomy-resume-results.json`은 PM 소유이며 당시 models_observed BLOCKED,
models FAIL을 기록한다. Q-15가 role mismatch를 독립 대조했다.
`docs/evidence/autonomy-backup-results.json`은 PM 실 online backup API·live restore 거부·
별도 offline restore·동일 ID/8문서·세션 폐기·private0600·원래 서비스 보존 PASS 기록이다.
QA가 해당 CLI를 재실행한 증거가 아니며, 독립 maintenance7 tests PASS와 구분한다.
Q-17은 완료된 실제 run을 독립 API로 대조했다. 구현 job
`e65870e2-90fc-4086-86df-39e0d50f05d5`, test
`3c6de536-af7b-492c-88d1-7b43f3c717b6`, review
`9f03ae3d-b50d-4c77-bd0b-f59b4b012543` 모두 succeeded/exit0이며, 구현 전후 source는
달라지고 test 전후·review 전후 source와 세 job execution fingerprint는 일치한다.
구현 observed session `01a26dbf-cc66-7ae0-9d01-eb8cc7f08536`과 review
`01a26dc0-3253-7d82-ac93-98fa4385b1ec`은 다르다. review phases.readonly=true,
verification_status=NEEDS_REVIEW, structured verdict PASS/findings[]/unknowns[] 및
두 exact acceptance 모두 통과, 범위 밖 항목은 supplemental_checks NOT_TESTED다.
run completed/phase select, task SUB-001 checks_passed이며 human release 승인으로
표시되지 않는다. 원본 문서·test file hash 불변과 별도 사후 test exit0은 PM 증거다.
PM browser evidence는 실제 B 계획 폼 저장/jobs 추가0·Enter·1440 light/390 dark·
offline/pageerrors0 PASS를 기록하며 이전 selector harness FAIL도 이력에 보존한다.
이 UI mutation은 QA가 직접 수행하지 않았다. valid-role 수동 plan의 PASS는 실패한
자동 모델 계획 생성 AC-02를 대체하지 않는다.

PM refresh evidence는 완료 후 정적 자동 재분석/version6·task checks_passed 유지·
추가 모델 jobs0을 기록했다. Q-17 이후 갱신이므로 아직 독립 재조회하지 않았다.
실제 서버 run/checkpoint 재시작·백엔드 작업 지속·중복 모델/변경 제출0은 PM 후속
결과를 기다린다.

lint 및 frontend unit 실행 script는 없어 NOT TESTED이며 새 도구/의존성을 설치하지
않았다. Q-02/03의 frontend type/build PASS는 과거 실행 기록으로 유지한다. PM은 이후 frontend 구현 변경 없이 같은 production build를 serving한다고 보고했으며 Q-14가 해당 실서비스를 확인했다. 불필요한 build 재실행은 하지 않았다. 스크린리더,
전체 키보드 순회, 실제 device/emulator, 색 대비·WCAG 전체, 결제 sandbox는
NOT TESTED다(이번 기능에 새 결제 통합 없음). CPU/disk hard quota·실EC2·공개 다중사용자
보안 감사·장시간 부하는 미지원/미실행 범위이며 완료라고 표시하지 않는다.

자동2/2 당시 PM 다음 단계는 추가 승인을 받아 QA04를 해결하는 것이었다. 해당 차단 이력은 보존하며, 아래 사용자 별도 추가 지시에 따른 검증을 최신 결과로 삼는다.

## QA04 사용자 별도 추가 지시에 따른 검증

PM이 QA04 HIGH와 자동 재작업2회 소진을 설명한 뒤 사용자가 새로 “재개”를 지시했다.
`project.json.authorization.autonomous_project_management.qa04_user_directed_followup`에
정확한 registry 전달 수정·기준 유지 회귀·독립 검수·실3단계/no-op 한 회차가 기록됐다.
이 추가 지시는 기존 자동2/2와 구분한다. QA가 구현을 수정하거나 별도 모델/analysis/
개발 요청을 제출하지 않았다. QA04 최초 FAIL/BLOCKED와 selector harness 이력은
PM evidence.previous_stage_results 및 이 문서의 Q-15에 남아 있다.

| ID | 재현 명령 / 관측 | exit | 판정 / 증거 |
| --- | --- | --- | --- |
| Q-18a | 이전 84068 서버의 read-only 사후 GET을 formal host permission으로 요청했으나 도구가 사용자 중단됨 | 미수집 | NOT TESTED; `aborted by user after 208.5s`, 실행 완료/exit/사후 PASS로 간주하지 않음 |
| Q-18b | `timeout 45s env PYTHONPATH=.:tests .venv/bin/python -` httpx live 조회, sandbox | 1 | BLOCKED, chunk `684f5b`; 로그인 연결 전에 Errno1 Operation not permitted, application assertion 미도달 |
| Q-18 | 같은 Python/httpx read-only 조회를 formal host permission으로 재실행; 로그인 외 GET만 수행 | 0 | PASS, chunk `b5f431`; generation `f7b2a274-cd18-407a-8f97-3de3ee24ae54`, 실제 analysis3jobs/3distinct sessions/readonlytrue/exit0, 8reviewed docs v8 |
| Q-19 | Python으로 현재 autonomy.py의 Architect registry 추가 문자열만 메모리상 제거 후 SHA-256 비교(파일 write 없음) | 0 | PASS, chunk `f4ad7e`; 제거 결과가 이전 freeze `00138e0...`와 정확히 일치, 현재 `250ca55b...` |

Q-18은 실제 Inspector `c8d32d62-d320-4e13-9a94-c6a425daed87`(qa_reviewer),
Architect `5d68c41d-6ecb-4840-81cb-562610f5ad61`(product_planner), 별도 Reviewer
`d050f1ca-6c7d-40ef-8616-9c5a29e7788b`(qa_reviewer)를 각각 GET했다. 모두 kind=analysis,
status=succeeded/exit0, readonly=true, 같은 source/execution fingerprint이며 세 observed
session은 `01a26dcf-1701-7e93-b63b-eac085f855c1`,
`01a26dcf-91fc-7483-8b3b-76b32d6bdce9`,
`01a26dd0-ea8d-7623-bdfb-8d74d2572cbf`로 서로 다르다.
요청 모델은 null/model_source inherited이며 observed_model은 제공되지 않아 이름을
추정하지 않는다. 정확한 요청/관측 모델명 대조는 NOT TESTED다.

Architect 실제 저장 prompt의 registry JSON은 GET agents가 반환한 9개 실제 role의
name/description/source 배열과 정확히 같았다. 결과 tasks는 qa_reviewer/qa_reviewer/
product_planner로 모두 현재 registry에 존재한다. 실제 마지막 Reviewer JSON은
verdict PASS/findings[]/unknowns[]/유효 파일 evidence를 포함한다. product_notes에는
실행하지 않은 제품 검증, human release 미승인, 기존 code review NEEDS_REVIEW와 내부
자동 review PASS의 구분을 보존한다. intake evidence PASS를 제품 전체 출시 PASS로
바꾸지 않았다. 8개 documents는 같은 generation/version8·review_status=reviewed다.
따라서 QA04의 실제 재현 경로는 수정 후 PASS이며 전체 회귀 판정은 별도다.

소스 읽기와 Q-19의 이전 SHA 복원으로 구현 변경은 Architect registry 전달뿐임을
확인했다. 원래 unknown-role validator, alias 거부, 권한, readonly, model/fallback,
structured PASS/unknowns/refs/session/실 test/source/config 기준은 변경되지 않았다.
새4case는 기존 role 정상 흐름·project role override/model reasoning 상속 유지·
qa_engineer/code_reviewer invalid role을 계속 BLOCKED하는 회귀다. 실행 결과는
개발자 자체 PASS 신호 후 독립 전체 회귀에서 기록한다.

PM의 `verification/autonomy_resume_check.py models` 명령 실제 exit0을 보고받았으며
`docs/evidence/autonomy-resume-results.json:results.models`에 PASS가 저장됐다.
driver 원문은 incremental/full(use_models=True)와 `dist/report.md` artifact-only full의
세 응답에서 unchanged=True를 assert하고 job count가 같음을 assert한다. 실제 summary는
`unchanged_including_artifact_extra_jobs:0`, source_documents_unchanged=true다.
이 세 HTTP 원문 body는 보존되지 않았다. QA는 driver/assertion source와 저장된
요약·실제 게시 job을 대조했으며, **요약을 HTTP 원문이라고 표시하지 않는다**.
QA가 모델/analysis POST를 재실행하지 않았으므로 해당 no-op mutation 실증은 PM 근거다.

최신 소스 SHA-256 (chunk `fc0885`):

```text
250ca55beb6b762e9578f60466efb6561024c30f76822dce1a28b3f2cfe08e52  backend/autonomy.py
9cbf7174c238af3d6ccd9177a0902334bf4345b3d16a994f2dab74bc50daeb4e  backend/projects.py
fe2ae50995763034305ded4497e3eba85c819890d5b4d37bb93b46bec0994cb6  tests/test_autonomy.py
```

기존 actual restart는 B의 수동 running test job을 interrupted 처리하고 A의 completed
run을 보존한 것이다. 이 PASS만으로 active autodev-run checkpoint 복구를 증명하지는 않았다.
이 한계를 보완한 실제 gated active-run crash/recovery 결과와 독립 사후 대조는 아래 Q-21에 기록한다.

### 최신 독립 전체 회귀 및 실제 복구 최종 대조

개발자 자체 targeted48 PASS/39.66s exit0 신호를 받은 뒤 독립 전체 회귀를 실행했다.
개발자 별도 full125 PASS/64.16s는 자체 결과이며 아래 독립 실행과 구분한다.

| ID | 재현 명령 / 관측 | exit | 판정 / 증거 |
| --- | --- | --- | --- |
| Q-20 | `timeout 180s env PYTHONPATH=.:tests .venv/bin/python -m pytest -q tests verification/test_legacy_cli.py verification/autonomy_qa_probe.py -o faulthandler_timeout=40` with formal host permission | 0 | **PASS `125 passed, 1 warning in 64.17s`**, chunks `ef0ca0`, `f22b3d`, `b3f3a3`, `94e3b0`; 신규 registry4case·기존 독립3probes·API/unit/integration/concurrency/Git/maintenance/legacyCLI 포함 |
| Q-21 | `timeout 45s env PYTHONPATH=.:tests .venv/bin/python -` httpx 로그인 외 GET만 사용; `autonomy-checkpoint-crash-before.json`, `autonomy-restart-before.json`과 current autonomy/documents/jobs 및 원본 파일 SHA-256 비교 | 0 | **PASS**, chunk `40ab1a`; A completed run·v8 reviewed8docs·과거v6보존·17jobs, B 동일run/stopped·checkpoint동일·jobs_submitted0·newjobs0·원본hash불변·기존수동job interrupted |

Q-20의 Starlette/httpx deprecation 1건은 기존 warning이며 실패가 아니다. 이 최종
source snapshot에서 unknown-role2종을 계속 거부하고 project override/model reasoning/
fallback·readonly·별도 session 및 guard가 유지되는 네 새 case도 통과했다.
Q-19의 메모리상 이전 소스 SHA 복원과 함께 QA04의 최소 변경/guard 유지 근거다.
QA-AUTO-04 최종 판정은 **수정 후 PASS**다. 이전 자동2회와 사용자 명시 추가1회는
분리된 이력이며 무승인 세 번째 자동 loop를 수행했다고 표시하지 않는다.

실제 restart 근거는 서로 다른 두 케이스다.

- PM `verification/autonomy_restart.py prepare/verify`: 실제 B 수동 test job/wrapper를
  측정하고 소유 launcher를 정상 종료·같은 DB 재기동했다. job interrupted·owned child
  정리·문서/계획/완료run/history 보존·모델 재제출0 PASS가
  `docs/evidence/autonomy-restart-results.json`에 저장됐다. 실제 active AI child 사례는 아니다.
- PM `.venv/bin/python verification/autonomy_checkpoint_crash.py prepare` exit0,
  소유 launcher42930 exit247(의도한 backend SIGKILL), 같은 DB의 새 launcher50352 기동,
  `... verify` exit0. before/results 파일과 script를 독립 읽기 검토했다(chunk `704be6`).
  `human_gate_required=True` task를 명시 승인 start하고, SIGSTOP 뒤 read-only SQLite에서
  실제 run=running/jobs_submitted0임을 assert한 뒤 backend PID/cwd/parent/port/data-dir
  소유권을 검증하여 그 backend만 SIGKILL했다. 재기동 후 같은 run
  `766fee2d-9b1a-4842-b5be-614346365073`의 interrupted·checkpoint동일·sourcehash불변·
  documents8·plan/history·job추가0을 PM이 assert했다. verify는 정리용 stop을 호출했다.

Q-21은 그 뒤 현재 B run=stopped인 상태를 독립 조회했다. 따라서 **interrupted 순간은
PM 실제 assert evidence**, 독립 관측은 stopped·같은 checkpoint·jobs0 증가·원본 불변이다.
이를 독립 interrupted raw HTTP 관측이라고 바꾸지 않는다. A의 이전 실제 autodev
완료run과 v8 reviewed 문서·기존v6 history도 유지됐다. 실제 AI-child crash나 power-loss는
NOT TESTED이며 results에도 `power_loss_or_active_ai_child_crash_tested:false`로 남는다.

PM 온라인 backup/별도offline restore PASS와 위 두 실제 재시작 사례, Q-20의 독립
recovery/maintenance 회귀, Q-21의 최종 사후 대조를 함께 사용하여 AC-08을 실행한 범위에서
PASS로 판정한다. 원본 문서/Git remote/운영 서버 변경·외부 배포·인간 PASS attestation은
QA가 수행하지 않았다. 실제 control 전체 UI·스크린리더·색대비·device/emulator·장시간 부하·
공개 다중사용자 보안 감사·EC2·결제 sandbox는 앞서 기록한 NOT TESTED 범위를 유지한다.
해당 범위를 수용 기준에 새로 포함하면 추가 검증 전 출시를 승인할 수 없다.

최종 QA 수정 파일은 `docs/autonomy-qa.md` 하나다. `verification/autonomy_qa_probe.py`는
기존 그대로 유지했고 구현·STATE/project·frontend/사용자 파일은 수정하지 않았다.
QA 소유 실행 세션은 모두 종료됐다. PM은 마지막 candidate/source snapshot 및 소유
격리 서버 cleanup 결과를 운영 보고에 기록하고 STATE/project를 갱신해야 한다.
