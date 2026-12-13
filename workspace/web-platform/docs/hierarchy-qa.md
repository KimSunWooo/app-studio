# HIER 독립 QA — 라운드 1 최종: 로컬 범위 PASS / native E2E BLOCKED

아래 초기 FAIL 원문과 실패 증거는 보존한다. 라운드 1 수정 후 같은 QA probe를 요구 완화 없이
다시 실행했고, probe 포함 전체 회귀를 승인된 host에서 독립 실행했다. **8 PASS 및 전체
226 PASS, 각각 실제 exit 0**이다. 새 실행의 backend/tests/fixture/probe SHA-256은 실행
전후 동일하며, 제품 구현은 QA가 수정하지 않았다. 자동 재작업 **1/2회** 범위의 재검수다.

| 재검수 | 판정 | 실제 명령·관측 | 증거 |
| --- | --- | --- | --- |
| 독립 8개 probe | PASS | `timeout 120s env PYTHONPATH=.:tests .venv/bin/python -m pytest -q verification/qa_hierarchy_probe.py -o faulthandler_timeout=25` → 8 passed, pytest 0.37s, wrapper 0.604s, exit 0 | `docs/evidence/hierarchy-qa-fix1-probes.log`, `.json` |
| 독립 전체 회귀 + QA probe | PASS | `timeout 180s env PYTHONPATH=.:tests .venv/bin/python -m pytest -q tests verification/test_legacy_cli.py verification/autonomy_qa_probe.py verification/qa_hierarchy_probe.py -o faulthandler_timeout=40` → **226 passed**, 2 warnings, pytest **70.04s**, 실제 process exit **0** | `docs/evidence/hierarchy-qa-fix1-regression-host.log`, `.json` |
| UI 후속 교차검토 | PASS (부분) | PROJECT_NATIVE/MANUAL 각각 11 checks, exit0, page_errors=0, 비인증 mutation=0. 결과 JSON 및 총12장 screenshot의 실제 SHA-256 일치 확인. QA가 브라우저를 독립 재실행한 결과는 아님 | `docs/evidence/hierarchy-frontend-ui-resume-summary.json`, `hierarchy-frontend-{native,manual}-ui-resume-2-results.json` |
| 수정 후 실제 HTTP 교차검토 | PASS (부분) | PM postfix 항목: mode=[] → 422, 취소 작업 sync 후 CANCELLED 및 completion=false, model jobs0 | `docs/evidence/hierarchy-live-results.json`의 `postfix_real_http_validation_and_terminal_state` |
| 4arm fixture 교차검토 | PASS (준비 한정) | A/B/C/D 독립 등록·모드·동일 Git/source/oracle baseline 및 교차 fixture 원본 격리. 초기 미구현 acceptance exit1은 기대된 결과이며 품질 PASS 아님. 실제 benchmark BLOCKED_GATE_OFF, savings=null | `docs/evidence/hierarchy-fixture-observed.json` |
| 실제 native current-stage 교차검토 | BLOCKED | trusted observer가 동일 사용자3 process의 cwd를 확인하지 못해 UNKNOWN → 409, **job 제출 전 차단**. job_count0, 소스 보존, 소유 process0, active jobs0, 실행 권한 회수. native/model을 실행한 것으로 기록하지 않음 | `docs/evidence/hierarchy-native-observed.json` |

회귀의 2 warning은 FastAPI TestClient/httpx deprecation과 기존 빈 문자열 pytest match 경고다.
프로세스 실제 시작/정확한 전체 wall time을 계측한 wrapper는 이 full 실행에 없으므로 null이다.
pytest가 보고한 70.04s와 tool이 반환한 종료코드0은 실제 관측이며, JSON의 coordinator 시간은
승인·polling을 포함하는 관측 구간임을 구분했다. 이전 187 PASS의 exit 미보존 문제를 새 실행으로
보완했으며 이전 기록의 UNKNOWN 값을 소급 변경하지 않았다.

동결 구현 해시:

- `backend/hierarchy.py`: `5d0a1cf74ed8a3ae9929b8abb0d4918eb79bd557c2d8762c13eccb3033700bdd`
- `backend/adapters.py`: `62c4adb7799851fc79693421f55dd3e5e4a034c4b002dd142e56b381807db7ac`

## 라운드 1 결함·기능별 최종 판정

| ID / 최초 심각도 | 최종 상태 | 재검수 근거 |
| --- | --- | --- |
| HIER-QA-01 / High | PASS — 해당 재현 해소 | 동일8 probe의 세대 변경 사례 통과. 전체 회귀 test_hierarchy 32에서 3모드 재확인 후 이전 child sync2회 모두 STALE, complete=false, PASS/completed_at 제거. 34에서 부모도 demote하고 기존 사용량 보존 |
| HIER-QA-02 / High | PASS — 해당 재현 해소 | 동일8 probe 통과. 전체 회귀 33에서 cancel 후 sync2회 CANCELLED 불변, complete=false, cancel timestamp 보존, resume409. 34에서 child/master 취소 시 부모 완료 철회와 사용량24 보존 |
| HIER-QA-03 / Medium | PASS — 해당 재현 해소 | 동일8 mode=[] probe422 통과. 전체 회귀 30/31 및 실제 HTTP postfix에서 잘못된 mode/버전/adapter/role/요청 타입422, 상태 mutation/실행 없음 |
| HIER-01 / WEB-M3 ORCHESTRATION·M8 SETTINGS | PASS (로컬 검증 범위) | 실제 역할/readonly mapping/model 보존/세 모드/검증 오류 회귀 및 native/manual UI 교차검토. 실제 모델 invocation은 포함하지 않음 |
| HIER-02 / WEB-M2 LOCK·DURABILITY, M3 RESUME, M6 TEST | PASS (격리 로컬 범위) | 위 세대/취소/부모 경계, test_hierarchy21의 유효 동일세대 완료·마스터 반영 허용 경로 유지, 22/23의 공유session/누락result/hash 변조 차단, 35의 record/source/hash/contract 무효화 후 complete=false. 실제 native 완전 workflow는 BLOCKED |
| HIER-03 / WEB-M8 USAGE | PASS (오프라인 계측·준비 범위) | record 삭제 시 완전합계null/known합계24 보존, unknown·비독립review·무효evidence·결함에서 절감 주장 차단 유지. 실모델 4arm 측정·성공률·절감값은 NOT TESTED/BLOCKED |
| WEB-M9 SECURITY | PASS (사례 한정) | auth/origin/프로젝트·hash/session·symlink/hardlink/secret export masking 회귀와 API 사례. 전체 보안/개인정보 audit 승인 아님 |
| WEB-M9 QUALITY | PASS (검증된 로컬 subset) / 전체 BLOCKED | unit/integration/regression, FE typecheck/build, 범위 내 UI 교차검토 통과. 별도 lint 미구성/미검증, 전체 접근성·실기기·다른 browser engine/전체 화면 흐름 미검증 |

실제 offline fetch 오류·stale export 비활성·online refresh 회복과 1440/390 light/dark 패널·기본
keyboard focus는 UI 후속 증거에서 PASS로 갱신한다. 전체 screen-reader/keyboard/contrast와
physical device는 여전히 NOT TESTED다. 결제 sandbox는 이 변경에 결제 기능이 없어 NOT TESTED
(비범위)이며 실행하지 않았다. frontend 제품 소스가 초기 typecheck/build 이후 바뀌지 않은
담당자 manifest를 교차검토했으며 QA 소유 밖 제품/테스트 파일을 수정하지 않았다.

**최종 판정은 부분 검증이다.** 이 수정의 로컬 범위에서 초기 High2/Medium1 재현은 해소되었다.
native E2E와 실제4arm 모델·독립검수 품질은 BLOCKED/NOT TESTED로 유지한다. 필수 전체 검증을
충족하지 않은 제품의 전체 출시·완료·절감 주장은 차단한다. 권한/소유권 관측을 완화하거나 외부
세션을 종료하여 통과시키지 않는다. PM 다음 단계는 현재 부분검증 상태/증거/미검증을 STATE와
최종보고에 반영하고, 실제 native E2E가 필요하면 소유권을 증명할 수 있는 허용된 환경에서 별도
재개하는 것이다. 신규 구현 변경 시 해당 소스에서 다시 검증해야 한다.

PM cleanup 증거도 교차검토했다: 두 격리 DB의 apps 7+1/jobs 1+0, active jobs 모두0,
실행 권한 회수/watch·models off, 19765/14000 포트 반환, 관측 가능한 fixture process0,
SQLite/source 보존이다. 다른 process의 읽을 수 없는 cwd는 UNKNOWN으로 유지했다.
`docs/evidence/hierarchy-cleanup-observed.json` 기준이며 QA가 서버를 직접 조작하지 않았다.

최종 메타·증거 인덱스: `docs/evidence/hierarchy-qa-fix1-summary.json`.

---

# 초기 HIER 독립 QA — FAIL / 출시 차단 (역사 기록)

2026-12-13. 기준 Git HEAD `96575279ded22821e3a72bcc458ddb1c101f1a07`.
사용자의 후속 검증 승인과 PM의 격리 오프라인 QA 위임에 따라 수행했다. 구현 소스는 수정하지
않았다. QA 소유물은 `verification/qa_hierarchy_probe.py`, 이 문서,
`docs/evidence/hierarchy-qa-*`다. 다른 담당자의 변경은 유지했다.

독립 회귀 **187 PASS**와 독립 공격적 probe **5 PASS / 3 FAIL**은 서로 다른 결과다.
회귀 통과가 새 결함을 해소하지 않는다. High 2건은 완료 상태와 승인 세대의 신뢰성을 깨므로
출시 차단한다. 실제 모델/native 호환성, 전체 브라우저/접근성 필수 범위도 아직 승인 근거가 없다.

## 실행·증거

작업 디렉터리는 `workspace/web-platform`이다.

| 검증 | 상태 | 명령 / 관측 결과 / 종료코드 | 증거 |
| --- | --- | --- | --- |
| 독립 전체 회귀 | PASS (로그 결과) | PM이 전달한 명령: `timeout 180s env PYTHONPATH=.:tests .venv/bin/python -m pytest -q tests verification/test_legacy_cli.py verification/autonomy_qa_probe.py -o faulthandler_timeout=40` → 로그에 187 passed, 2 warnings, 74.17s. 전임 QA 실행 출처이며 exact process exit는 메타 부재로 UNKNOWN. 수정 후 확정 exit 메타가 있는 전체 회귀 필요 | `docs/evidence/hierarchy-qa-regression-host.log` |
| 초기 QA probe | BLOCKED | qa_hierarchy_probe.py 초기 로그: 1 passed / 7 setup ERROR, 0.35s. 당시 정확한 wrapper/exit 메타 미보존, UNKNOWN. `defaults({})`가 실제 계약의 dev/build/test/port 필수 키를 누락한 QA fixture 오류 | `docs/evidence/hierarchy-qa-probes.log` |
| 수정된 QA probe | FAIL | `timeout 120s env PYTHONPATH=.:tests .venv/bin/python -m pytest -q verification/qa_hierarchy_probe.py -o faulthandler_timeout=25` → 5 passed / 3 failed, 0.45s, 실제 exit 1 | `docs/evidence/hierarchy-qa-probes-retry.log`, `hierarchy-qa-probes-retry.json` |
| FE typecheck 교차검토 | PASS | 개발 담당자가 실행한 `npm run typecheck`, exit 0; 독립 재실행하지 않음 | `docs/evidence/hierarchy-frontend-typecheck.json`, `.log` |
| FE build 교차검토 | PASS | 개발 담당자가 실행한 `npm run build`, exit 0; 독립 재실행하지 않음 | `docs/evidence/hierarchy-frontend-build.json`, `.log` |
| lint | BLOCKED | frontend/package.json에 lint script 없음. backend linter 실행 설정 미확인, 임의 설치/추정 명령 실행 안 함; exit 해당 없음 | `frontend/package.json` 정적 확인 |
| 실제 격리 API/process/restart | PASS (부분 교차검토) | PM 실행 증거에서 인증401/Origin403/traversal403/version409/writable Reviewer422/duplicate409, 실제 test exit0, restart no replay 확인. QA가 직접 서버 실행하지 않음. 초기 잘못된 응답기대에 의한 FAIL도 원본에 보존되어 있으며 여기서 지우지 않음 | `docs/evidence/hierarchy-live-results.json` |
| 브라우저 E2E | BLOCKED | 초기 native UI 실패 증거만 확인. PM/FE 후속 검증 진행 중, 이 보고 시점 전체 통과 미확인 | `docs/evidence/hierarchy-frontend-native-ui-initial-results.json`, `hierarchy-frontend-native-ui-initial-failure.png` |

QA fixture 수정은 실제 `defaults` 계약에 맞게 빈 명령 목록과 port=None을 제공하고,
configure helper가 payload를 만든 뒤 override하도록 바꾼 것뿐이다. 요구 조건과 assertion은
완화하지 않았다. 초기 오류 로그를 덮어쓰지 않았다. retry JSON에는 **pytest 실제 종료코드**,
backend/probe의 실행 전후 SHA-256을 기록했다. 실행 shell wrapper의 exit0과 pytest exit1을
혼동하지 않는다. 전후 소스 해시는 동일하다. 증거 해시·교차검토 provenance는
`docs/evidence/hierarchy-qa-summary.json`에 보존한다.

## 재현 결함

아래 명령의 공통 접두사는
`timeout 120s env PYTHONPATH=.:tests .venv/bin/python -m pytest -q`이고,
끝에 `-o faulthandler_timeout=25`를 붙인다. 전체 재현 명령은 위 표와 retry JSON에 있다.
소스 위치는 검사 당시 기준이며 구현 수정은 개발 담당자의 책임이다.

| ID / 심각도 | 기능 / 상태 | 재현 대상 | 기대 / 실제 / 영향 |
| --- | --- | --- | --- |
| HIER-QA-01 / High | HIER-02 baseline·동일 generation 게시 / FAIL | `verification/qa_hierarchy_probe.py::test_configuration_generation_change_prevents_old_completion_promotion` | generation1에서 BLOCKED child 준비 → configure로 generation2 → 이전 child에 결합된 synthetic 완료 record 생성 → sync. 기대 STALE/CONFLICT 및 complete!=true. 실제 COMPLETED. `backend/hierarchy.py:356` sync가 현재 config_version과 task config_version을 비교하지 않고 완료 승격. 오래된 승인/설정 결과가 현재 완료로 반영됨 |
| HIER-QA-02 / High | HIER-02 취소·완료 상태 / FAIL | `verification/qa_hierarchy_probe.py::test_cancelled_handoff_does_not_reacquire_completion` | BLOCKED handoff cancel → 동일 child의 synthetic 완료 기록 생성 → sync. 기대 취소 유지 또는 명시 충돌/검수 필요, 자동 완료 불가. 실제 COMPLETED로 부활. `backend/hierarchy.py:356` cancel 상태 이후 sync가 terminal cancellation을 고려하지 않고 완료 분기 진입 |
| HIER-QA-03 / Medium | HIER-01 입력 검증·오류 처리 / FAIL | `verification/qa_hierarchy_probe.py::test_mutable_mode_input_returns_validation_error` | 유효 version에 mode=[] configure. 기대 HTTPException 422 및 실행0회. 실제 `backend/hierarchy.py:121`의 set membership에서 `TypeError: unhashable type: 'list'`. 서비스 수준 직접 호출 재현이며 실제 HTTP500 응답은 이 probe에서 별도 관측하지 않음 |

HIER-QA-01/02에는 native CLI, 모델, 외부 세션, 실제 Portfolio가 관여하지 않는다.
프로젝트 fixture를 pytest tmp_path에 복사하고 synthetic PM/evidence record를 작성하며,
spy Runner 제출은 0회다. 이는 상태 전이 결함을 입증하지만 실제 native workflow의 성공을
입증하지 않는다. 동일 세대의 유효 외부 완료를 읽는 기존 허용 경로는 수정 후에도 보존해야 한다.

## 기능 ID별 판정

`docs/hierarchy-design.md`의 HIER-01~03을 이 변경의 기능 ID로 사용한다.
`docs/prd.md`의 WEB 기능은 관련 회귀만 연결하며 과거 전체 출시 승인을 상속하지 않는다.

| 기능 ID / 관련 PRD | 상태 | 근거·한계 |
| --- | --- | --- |
| HIER-01 / WEB-M3 ORCHESTRATION, WEB-M8 SETTINGS | FAIL | 실제 없는 역할 거부 probe PASS, Reviewer prompt 변조 차단 PASS. 세 모드/registry/model 보존은 회귀 test_hierarchy 01~11 통과. 잘못된 mode=[] 검증은 QA-03 FAIL |
| HIER-02 / WEB-M2 LOCK·DURABILITY, WEB-M3 RESUME, WEB-M6 TEST | FAIL | request binding 변조 거부 probe PASS. hash/session/role/source 변조는 회귀 test_hierarchy 17,21~25 통과. 동일 config generation 및 취소 후 완료는 QA-01/02 FAIL. 실제 독립 readonly Reviewer 모델 실행은 NOT TESTED |
| HIER-03 / WEB-M8 USAGE | PASS (오프라인 범위) | native record 삭제 시 완전 total=null, known_sums=24 보존 probe PASS. 불완전 usage/독립검수 실패/미해결 결함/무효 evidence에 savings=null probe PASS. usage_ledger/comparisons 회귀 포함. 실제 모델 계측·4arm 성능/절감 주장 NOT TESTED |
| WEB-M9 SECURITY / 프로젝트·권한·개인정보 경계 | PASS (부분) | 회귀의 auth/origin/symlink/hardlink/다른 프로젝트/session/CSV formula/secret masking 사례와 PM API 증거. 전체 보안 감사·침투 검증을 의미하지 않음 |
| WEB-M9 QUALITY | FAIL | 전체 회귀 PASS와 별개로 새 probe 3 FAIL. 전체 UI/접근성·오프라인 범위 미확인 |

## 필수 환경·예외 범위

| 항목 | 상태 | 사유 / 다음 검증 |
| --- | --- | --- |
| 오프라인 UI·연결 끊김·재연결·오류 | NOT TESTED | 오프라인 synthetic pytest는 브라우저 offline UX 검증을 대신하지 않음. 소유 UI 담당의 실제 증거 필요 |
| 권한·오류 | FAIL (부분) | 명시 gate off/권한/잘못 역할은 회귀·API에서 차단, mode type 입력의 처리 실패는 QA-03 |
| 접근성 | NOT TESTED | 전체 keyboard/focus/screen-reader/contrast 증거 없음 |
| Emulator/device E2E | NOT TESTED | 승인 범위가 로컬 Web 인프라. Android/emulator 실행하지 않음. 모바일 웹 반응형도 전체 완료 미확인 |
| 결제 sandbox | NOT TESTED | HIER Web 인프라 변경에 결제 기능/계정 작업 없음. 결제 시험 실행하지 않음 |
| 개인정보·보안 | PASS (부분) | synthetic 데이터 사용, secret export masking 회귀 포함. 실제 사용자 데이터/비밀 키 수집 없음. 전체 로그·저장소 보안 감사 미완료 |
| 실제 native/모델·4arm benchmark | NOT TESTED | PM 위임상 금지. 원본 Portfolio/전역 설정/운영/Git/모델을 호출하거나 변경하지 않음. 제품 전체 실행 가능·비용절감 승인 근거 없음 |

PM 다음 단계: High 2건과 Medium 1건을 개발 담당에게 반환하고 승인된 재작업 라운드를 기록한다.
수정 후 동일 8개 probe와 config/cancel/sync 관련 기존 회귀를 독립 재검수한다. 소스가 바뀐 뒤에는
이전 187 PASS를 새 소스의 통과로 재사용하지 않는다. 자동 수정 루프 최대2회는 PM이 관리한다.
본 QA는 프로세스/서버를 시작하거나 종료하지 않았으며 STATE.md/project.json은 PM만 갱신한다.
