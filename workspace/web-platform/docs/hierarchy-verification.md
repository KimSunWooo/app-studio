# HIER 후속 검증 계획 — 이번 세션 실행 금지

후속 사용자 검증 승인으로 아래 계획의 로컬 실행을 수행했다. 결과는
[hierarchy-validation-report.md](hierarchy-validation-report.md), 최종 QA는
[hierarchy-qa.md](hierarchy-qa.md)에 있다. 로컬 독립226 PASS, Native 모델 종단은
소유권 UNKNOWN으로 BLOCKED다. 아래 실행 금지 문구는 최초 구현 세션의 역사적 제한이다.
다음 세션은 STATE의 차단 지점부터 재개하며 이미 완료한 분석·검증을 반복하지 않는다.

상태 **IMPLEMENTED_PENDING_VERIFICATION**. 작성한 test/fixture/harness는 모두 NOT TESTED.
아래는 다음 검증 세션의 절차이며 이번에 실행한 명령 목록이 아니다.
기존 AUTO 125 PASS와 이전 WEB 검증은 이 변경의 근거가 아니다.

## 재개 순서

1. STATE.md, project.json, 이 문서와 hierarchy-report.md를 읽고 현재 diff/정책을 확인한다.
   기존 분석·설계를 반복하지 않는다. 사용자로부터 **검증 실행 범위**를 확인한다.
2. 오프라인 unit/회귀 → FE typecheck/build → 격리 API/UI → 독립 구현 검수 순으로 진행한다.
   새 결함은 개발 담당에게 반환하며 자동 검수 재작업 최대2회, 초과는 블로커 보고.
3. 실제 모델/native/benchmark는 별도 허용된 disposable 환경과 호출 예산·sandbox·fresh grants·
   host observer가 준비된 경우만 진행한다. 실제 Portfolio/EC2/운영 서비스에는 쓰지 않는다.
4. exit code, 명령, source SHA/지문, 로그·evidence 해시, PASS/FAIL/BLOCKED/NOT TESTED를 저장한다.
   `IMPLEMENTED_PENDING_VERIFICATION`을 검증 결과 확인 전에 PASS로 바꾸지 않는다.

오프라인 명령(working directory `workspace/web-platform`):

```bash
PYTHONPATH=.:tests .venv/bin/python -m pytest -q tests/test_hierarchy.py tests/test_usage_ledger.py tests/test_comparisons.py
PYTHONPATH=.:tests .venv/bin/python -m pytest -q tests verification/test_legacy_cli.py verification/autonomy_qa_probe.py
```

Frontend 명령(working directory `workspace/web-platform/frontend`):

```bash
npm run typecheck
npm run build
```

설치된 package.json에 해당 script가 있는지 먼저 확인한다. 임의 script 추정으로 실행하지 않는다.
네트워크/패키지 설치가 필요하면 별도 환경 승인 정책을 따른다. 위 명령은 **미실행**.

UI driver 인수는 `frontend/verification/hierarchy_ui.py`의 argparse·선행조건을 먼저 읽고
격리 서버/테스트 DB/등록 synthetic fixture에만 적용한다. server/browser 역시 현재 미실행이다.
새 production build/서버의 포트는 기존 서비스와 다른 것으로 선택하며 기존 프로세스를 종료하지 않는다.

## 시나리오 / 실패 기준

| 번호 | 준비 fixture·실행 경로 | 기대 결과 / 실패 판정 | 현재 |
| --- | --- | --- | --- |
| 1 | tests/fixtures/hierarchy/native-profile, AdapterRegistry.detect | 포트폴리오형 CLI/6역할/alias·specialist 읽기, detect가 applied mode를 바꾸지 않음. 스크립트 호출 발생 시 FAIL | NOT TESTED |
| 2 | configure 세 모드·version/digest CAS | stale version, 없는 agent, 잘못 digest 거부. MANUAL의 명시 단일 작업 유지 | NOT TESTED |
| 3 | 프로젝트 mapping·TOML·native policy fixture | 실제 존재 역할 우선, native model 보존, Reviewer 실 readonly·새 session 강제 | NOT TESTED |
| 4 | trusted fake host·executor spy, 이후 승인된 실제 isolated CLI | init/run 정확 argv, 실제 REVIEW는 NEEDS_REVIEW. 증거 없는 PASS/없는 cancel 명령은 FAIL | NOT TESTED |
| 5 | 기존 Studio tests + CLI regression | 기존 queue/claim/autonomy·9역할·8문서·프리뷰 등 기존 기능 회귀 없음 | NOT TESTED |
| 6 | master→native child와 같은 app Studio 제출 | 같은 범위 Architect/test/Reviewer 이중 호출 차단. envelope usage 합산 없음 | NOT TESTED |
| 7 | dirty/untracked/conflict/Git경계·UNKNOWN 외부세션/lease | 초기 상태 또는 단계 전 외부변경 시 fail closed. 실제 Portfolio는 이 상황이며 쓰기 금지 | NOT TESTED |
| 8 | native 기록을 합성 fixture로 제공 | stage REVIEW≠complete; SHA/hash/session/source 범위가 모두 맞는 native 완료만 반영. 변조/변경시 STALE/CONFLICT/demote | NOT TESTED |
| 9 | 권한 off, opt-in 철회, cancel | 재실행 차단, Studio 소유 process만 취소. 외부 native cancel 미지원 명시 | NOT TESTED |
| 10 | SQLite reopen/recover fixture, 이후 owned test child crash | RUNNING→INTERRUPTED, 원본 job replay 없음. fresh observer/process proof 없이 resume 거부 | NOT TESTED |
| 11 | budget/timeout/retry fixture | job/time/재작업 상한에서 stop, auto result/next나 무한 loop 없음 | NOT TESTED |
| 12 | sibling app, symlink/hardlink/traversal/shared Git fixture | 원본/다른 app 접근·외부 root·소유권 불명확 쓰기 거부 | NOT TESTED |
| 13 | usage JSON/direct+nested/subsets/mirror/replay fixtures | UNKNOWN≠0, total=input+output, 중복 session/attempt 한 번, native 비용 추정 없음 | NOT TESTED |
| 14 | AUTO 기존 fixtures + 새 mode guard | 8종 문서·증분/no-op·roadmap/approval/checkpoint의 모드별 책임 유지 | NOT TESTED |
| 15 | 실제 Portfolio 읽기 baseline + disposable copied profile | 원본 hash/상태 대조만, 모델 위임은 격리 copy·별도승인 후. 실제 원본 수정 시 FAIL | NOT TESTED |
| 16 | benchmark fixture 4방식·반복 독립 Git·condition digest | 시작 snapshot 동일, A/B/C/D 매핑 정확, native 단계를 중복 제어하지 않음 | NOT TESTED |
| 17 | quality 실패/unknown/다른 모델/cache fixtures | 모든 품질 조건·실측 완전성 충족 전 절감률 null. 실패 저토큰을 개선으로 표시 시 FAIL | NOT TESTED |
| 18 | UTC 일/주/月·agent/mode·CSV/JSON·공식 API | 화면과 export 조건 동일, 수식 escape·민감값 masking·다른 프로젝트 분리 | NOT TESTED |
| 19 | 실제 격리 웹 UI 1440/390·light/dark/offline | backend 오류/미확인/gateoff를 실제 표시, 동작 없는 활성 버튼·가상 PASS 없음 | NOT TESTED |

단위 synthetic fixture의 native 프로그램은 data-only fake이며 실제 Portfolio와 호환됨을 증명하지 않는다.
검증별 origin SHA/소스/정책 digest를 기록하고 진행 중 다른 writer가 바꾸면 STALE로 중단한다.

## 비교 fixture 준비와 실행

`verification/fixtures/hierarchy-comparison`은 currency.py 미구현 baseline과 동일 acceptance oracle이다.
플랫폼 테스트에서는 실행하지 않는다. 향후 각각의 격리 복사에서만 실행한다.
native role/model profile을 seed에 읽기 복사할 수 있지만 실제 Portfolio의 Git history/config/auth/AGENTS는
복사하지 않는다. seed의 전용 AGENTS/config는 fixture 정책이다. source policy/TOML/CLI는 그대로 복사한다.
새 snapshot/fixture에 승인 후 initial Git commit을 만드는 옵션은 후속 세션 전용이며 지금 실행하지 않는다.

향후 명령 예시(실행 전 data path/승인/복사 목록 확인):

```bash
.venv/bin/python verification/hierarchy_benchmark.py --data-dir data/hierarchy-verification seed currency-v1 --native-source-root /home/sw/DevSpace/portfolio --allow-fixture-git
.venv/bin/python verification/hierarchy_benchmark.py --data-dir data/hierarchy-verification manifest EXPERIMENT_ID
.venv/bin/python verification/hierarchy_benchmark.py --data-dir data/hierarchy-verification prepare EXPERIMENT_ID --allow-fixture-copy
```

seed를 별도 등록 → 실제 SHA/지문으로 계획 저장 → prepare → 네 copy를 서로 다른 app으로 등록한다.
manifest.app_id는 자동 생성하지 않으며 운영 DB 권한을 복사하지 않는다. exact expected_paths와 실제
required test commands를 설정·확인하고 B/D native 모드를 별도 승인한다. source와 각 copy의 SHA/지문,
test oracle hash, 환경/컨텍스트/cache 조건이 동일한지 확인해야 한다.

Trusted operator harness에서 기존 Runner lifecycle을 시작하고 `Comparisons(...,trusted=...,evaluator=...)`
및 Hierarchy의 host observer·exact task grant를 연결한다. `hierarchy_benchmark.advance`로 checkpoint를
한정 진행할 수 있다. B/D는 task ID가 예약된 뒤 grant를 pin하고 명시 resume해야 한다. REVIEW에서
무조건 중단하며 native PM이 실제 검증 근거와 next 절차를 수행해야 한다. 이 과정의 모델/테스트/
검수 작업은 지금 금지되고 다음 세션에서 허용된 범위로만 실행한다. 사용량 비용을 임의로 늘리는
자동 재승인은 없다. `evaluator=None`은 NEEDS_REVIEW이며 승률을 계산하지 않는다.

품질 evaluator는 필수 test exit·실행 기록/원본 oracle hash·현재 source, 별도 readonly reviewer session,
최초/최종 검수·결함·재작업을 실제 artifacts로 대조해야 한다. 사용자 JSON의 PASS 주장은 받지 않는다.
아직 실제 host 연결/종단 검증이 없으므로 benchmark 기능 전체의 실행 완료를 보고하지 않는다.

## 정리

실행한 경우에만 소유 PID/start-time/PGID·포트·lease·pending jobs를 기록하여 기존 Runner로 종료한다.
외부 Codex·Portfolio·운영 프로세스를 kill하지 않는다. 검증 결과/evidence/manifest/DB backup은 보존하고
원본 경로는 삭제하지 않는다. 외부 native process 종료가 확인되지 않으면 CANCELLED 성공 대신
NEEDS_REVIEW/BLOCKED로 남긴다. 이후 STATE에 마지막 checkpoint/command/exit/블로커를 기록한다.
이번 구현 세션에서 새 검증 서버·브라우저·제품 agent process는 시작하지 않았다.
