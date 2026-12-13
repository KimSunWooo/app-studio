# HIER frontend — development.md 초안

상태: **IMPLEMENTED_PENDING_VERIFICATION**. 실행 검증은 **NOT TESTED**이다.
이번 변경에 테스트·typecheck·build·lint·서버·브라우저·native CLI·실모델·위임시험·
benchmark·최종 독립 QA를 실행하지 않았다. 이전 AUTO 125 PASS와 이전 UI PASS를
이번 변경의 검증 결과로 사용하지 않는다. 실제 디바이스도 **NOT TESTED**이다.

수정 소유 범위는 `frontend/**`, 이 문서뿐이다. PM/backend와 동시에 작업했으며
STATE/project, backend, Portfolio, 전역 설정, dependency/lockfile을 수정하지 않았다.
새 패키지·자산·아이콘·폰트를 추가하지 않았다. 기존 자체 UI와 테마 토큰을 사용해
새 외부 자산 라이선스는 없다. 이 프로젝트는 기존 Next.js 웹 앱이며 Expo/RN
버전 변경은 없다.

## 구현

기존 Overview, Agents, Settings, Usage에 작은 패널을 추가했다. 기존 메뉴·라우트·
작업/Settings/Usage·9개 Studio 역할 registry 읽기를 보존한다.

- Overview: 실제 orchestration view와 tasks, bounded inspect, 계획 조회. 적용/감지/
  추천/로컬 draft/차단을 구분하고 owner, baseline SHA/source/contract/config,
  관계, conflict, STALE, checkpoint, verification, evidence와 실제 job 링크를 읽는다.
  parent/child ID가 같은 응답에 있을 때만 내부 링크를 만든다. 일반 JobDetail에서도
  실제 `hierarchy_task_id`가 있는 경우에만 task 상세를 GET한다.
- Settings: `GET/PUT /api/apps/{id}/orchestration`. 적용 version과 정확한
  `contract_digest`, `confirmed:true`를 전송한다. 저장은 실행·검증 승인과 별개다.
  감지 추천을 자동 적용하지 않는다. draft 충돌은 보존하고 자동 재전송하지 않는다.
  고정 `portfolio-cli-v1`, repository-bound entrypoint/policy만 노출한다. 자유 argv나
  없는 역할 생성 입력은 없다. 모드 전환 시 서버 기본 매핑을 사용하고 저장 후 실제
  해당 모드 registry에서만 세부 매핑을 고른다. 기존 기본 STUDIO_MANAGED는 보존된다.
- Agents: 6개 표준 책임 연결과 실제 wrapper/TOML 역할·출처·경로·선언 모델/effort·
  모델 출처·동적 effort 책임·invokable/readonly를 표시한다. 서버가 제공하지 않은
  필드는 미확인이다. 선언과 실행 관측, 지침 readonly와 실행 격리를 구분한다.
  Studio override는 원본 모드·모드 미확인 시 잠근다. Settings API는 명시 확인된 실제 Studio 역할 override 저장을 허용하므로 수동 모드·소유권 conflict 자체로 메타데이터 저장을 잠그지 않는다. 원본 정책에는 적용되지 않는다.
- 기존 Develop/Agents/Tests/Retry/Autonomy 모델분석·시작·재개도 공유 mode/owner/
  conflict guard를 사용한다. STUDIO_MANAGED 기존 실행 경로를 유지한다. 서버 guard가
  최종 권한 판단이며 UI guard가 실행 권한을 발급하지 않는다. 기존 Studio 소유 작업
  중지/취소를 새 모드 guard로 잠그지 않는다. native 작업을 일반 retry로 복제하지 않는다.
- Native REVIEW는 원본 PM 결과 확인 대기로 표시한다. result/next 입력·쓰기 버튼은
  제공하지 않는다. submit/resume은 gate off·NOT TESTED로 disabled, native cancel은
  UNSUPPORTED다. 이유를 버튼 옆 텍스트와 aria-describedby로 제공한다. inspect/sync는
  지원 capability가 있고 차단 상태가 아닐 때만 읽기 mutation을 호출한다.
- Usage: 실제 per-app metrics의 project/agent/mode/since/until/group_by 필터.
  day/week/month는 단일 group_by의 선택지다. 역할 필터는 실제 registry/관측 이름만
  사용하며 조회·summary·JSON/CSV export가 같은 적용 조건을 전송한다. 날짜 경계 UTC,
  since 포함/until 미포함을 명시했다. 부분합은 known_sums, 관측 범위는 coverage,
  미관측 null은 미확인, 관측 0은 0, row=[]는 기록 없음으로 표시한다.
- Canonical row 상세에 API 응답의 관계·모델·검수·source/completeness를 읽는다.
  wrapper/child 중복 제거는 서버 ledger 기준이다. 캐시/추론 부분집합을 다시 더하거나
  model_calls를 CLI 호출수로 추정하지 않는다. total·시간·금액을 FE에서 합성하지 않는다.
  구독과 API 비용 출처를 구분하고 API가 없는 값을 0으로 만들지 않는다.
- 비교: 실제 list/detail/create/export. A 단일 Codex/B 프로젝트 자체/C Studio 관리형/
  D 계층형을 고정 표시한다. snapshot·요구/수용·필수 테스트 argv·모델/effort·환경/
  컨텍스트/캐시·반복/시간/작업 상한 manifest를 실제 API로 저장한다. 기존 autonomy
  baseline 실제 읽기 버튼이 있고 최신 소스 대조는 서버가 한다. fixture root를 비우면
  서버 private 경로 예약을 사용한다. 모델/effort 미설정은 null이다. 각 arm 독립 fixture,
  native 정책 보존·통제 불가 confounder와 품질 선결 조건을 설명한다. 실측 결과가 없으면
  미확인/NOT TESTED, 절감률 NULL을 유지한다. 승자·절감 공식을 만들지 않는다.
  비교 run 버튼은 disabled이며 페이지 진입/계획 저장 후 run을 호출하지 않는다.
- export는 실 API response blob만 다운로드한다. 실패 시 오류를 보이고 예제 파일로
  대체하지 않는다. 성공/실패는 기존 접근성 패턴을 사용한다. 폼 label, 표 caption/th,
  스크롤 region, 모바일 한 열·버튼 44px·긴 경로 wrap·기존 다크 테마를 추가했다.

`hierarchyApi`에 future submit/cancel/resume의 실제 endpoint 계약을 포함했지만 이번
UI는 gate를 켜지 않는다. 허용 workflow/difficulty를 임의 생성하지 않고 원본 기본값을
사용한다. 여러 group_by, 자유 adapter, cross-project 그래프 탐색, native result/next,
강제 외부 종료·lease 해제 기능은 만들지 않았다.

## 변경 파일

- 신규 `frontend/lib/hierarchy.ts`, `frontend/lib/metrics.ts`: API 타입·경로·guard·
  서버 필터/동일 export·실 다운로드 처리.
- 신규 `frontend/components/hierarchy.tsx`, `hierarchy-usage.tsx`: 조정·매핑·모드·
  task·metrics·비교 패널.
- 기존 `frontend/components/workspace.tsx`, `settings.tsx`, `jobs.tsx`: 기존 화면에 패널 연결.
- 기존 `frontend/components/agent-settings.tsx`, `autonomy.tsx`, `test-profiles.tsx`,
  `job-extras.tsx`, `job-detail.tsx`: 직접 실행 guard와 실제 task readout.
- 기존 `frontend/app/globals.css`: HIER 패널 범위의 테마/모바일/긴 값 대응.
- 신규 `frontend/verification/hierarchy_ui.py`: 후속 실제 API Playwright 검증 코드.
- `docs/hierarchy-frontend.md`: 이 인계 문서.

## 수행한 명령과 정적 확인

| 명령 | 종료코드 | 결과 / 범위 |
| --- | --- | --- |
| `pwd`, `rg --files`, `git status --short` | 0 | PASS · 디렉터리/소유 범위/기존 변경 확인만 |
| `cat`, `sed`, `rg -n` | 0 또는 찾는 파일이 아직 없을 때 1/2 | PASS · AGENTS/STATE/project/API/reuse/design/UX, 실제 기존 UI와 backend 계약 소스 열람. 초기 cwd 미지정 read 실패/동시 작성 전 comparisons.py 부재도 있었으며 해당 명령은 실행 검증이 아니다. |
| `python3 - <<'PY' ...` | 0 | PASS · 소유 frontend 소스의 문자열 편집만. 프로젝트 모듈 import/테스트 실행 없음 |
| `apply_patch` | 성공 | PASS · 지정 소스/문서/후속 검증 코드 작성만 |
| `git diff --check -- frontend` | 0 | PASS · 추적 파일 whitespace 확인만. 컴파일·기능·UI 검증 아님 |
| `git diff -- frontend/...`, `git diff --numstat -- frontend` | 0 | PASS · additive 변경·기존 화면 보존 정적 대조만 |
| 테스트/typecheck/build/lint/server/browser/native/model/benchmark/독립 QA | N/A | NOT TESTED · 이번 세션 실행 금지 |

`frontend/package.json`에 node unit runner가 없으며 신규 runner/패키지를 설치하지 않았다.
후속 브라우저 코드는 기존 Python Playwright 환경을 재사용한다. 작성된 테스트 코드 자체도
실행/compile하지 않았다.

## 다음 세션 검증 계획 — 아래 명령은 실행 안 함

1. PM이 새 작업으로 허용한 뒤 backend tests/typecheck/build를 실행하고 실제 API 스키마를
   확인한다. 현재 이 문서의 상태를 PASS로 바꾸지 않는다.
2. 새 isolated DB/fixture를 준비해 watch/use_models/실행 gate OFF, 실제 Portfolio 쓰기
   금지를 확인한다. 준비·서버 실행은 본 코드에 포함하지 않았다. 등록 fixture의 실제
   backend/프런트엔드가 이미 실행 중인 조건에서만 다음을 사용한다.

```sh
cd workspace/web-platform/frontend
npm run typecheck
npm run build
../.venv/bin/python verification/hierarchy_ui.py --base-url http://127.0.0.1:13000 --app-id ISOLATED_FIXTURE_ID --token-file ../data/HIER_TEST_ONLY/admin-token
```

3. 작성된 browser check는 mock 없이 real API GET/filter/export, 적용 mode/직접 Studio
   잠금, 6표준 역할, 모드 자동저장 없음, model/job/native/config/comparison mutation 0,
   빈/null, 390/1440 light/dark overflow, 기본 Tab focus, offline 오류를 확인하도록 작성했다.
   실모델·native 위임·benchmark는 이 테스트에서도 실행하지 않는다.
4. 별도 승인된 disposable fixture에서 저장 version/digest 충돌·draft 보존·Reviewer
   readonly·parent child/STALE/checkpoint·401/403·export 실패·비교 plan 저장/reload/
   JSON/CSV·같은 snapshot/다른 조건 차단을 추가 검증한다. 이 mutation 검증은 작성된
   read-only browser check에 포함되지 않았다. 실제 model/native 실행은 별도 승인·검증 범위다.
5. 키보드 전체 흐름, 200% 확대, AA 대비 측정, 긴 한국어/경로, 스크린리더, 실제 디바이스와
   모든 control route를 확인한다. 현재 모두 NOT TESTED다. required tests/품질/독립 검수
   증거가 생기기 전 비용 절감률·벤치마크 성공을 발표하지 않는다.

PM 인계: 구현과 후속 검증 코드 작성까지 완료, 실제 기능/타입/렌더링/통합은 미검증.
동시 작성 중인 backend의 최종 응답과 재대조한 후 별도 검증 세션을 진행해야 한다.


## PM 정적 연결 후속 수정

backend `Hierarchy.mode_guard`는 MANUAL에서 명시 단일 `ai/review/test/build`를 허용하고
`analysis/orchestrate` 및 autonomy를 차단한다. `studioBlockReason`/`useStudioGuard`에
`allowManualSingle=false` 기본 정책을 추가했다. Develop은 현재 kind ai/review만,
Agents 단일 실행·Tests 명시 실행은 true, Retry는 해당 단일 kind만 true다.
Autonomy 모델분석·시작·재개는 기본 차단을 유지한다. 소유권/conflict/모드 미확인
실행 guard는 유지하며, 수동 실행을 자동 실행 승인으로 확대하지 않는다.

`PATCH /apps/{id}`의 실제 Settings 계약은 실제 Studio 역할 registry와
`confirm_permissions:true`를 확인하며 모드·owner conflict를 실행 guard로 사용하지 않는다.
ProjectAgentSettings는 native 모드의 편집을 UX상 잠그고 원본 정책 미적용을 설명하며,
MANUAL의 명시 Studio override 저장은 허용한다. unknown/error는 잠근다.

backend `native_roles`를 별도 타입·읽기 전용 원본 역할 표로 표시한다. 적용 registry
`roles`와 합치거나 직접 실행 select에 넣지 않는다. STUDIO_MANAGED에서도 native
전문 역할·모델 출처를 읽을 수 있다. 기존 전문 role과 동적 effort 책임의 미확인 값은
서버 근거 없이 채우지 않는다.

현재 작성된 `backend/comparisons.py`를 정적으로 읽어 실제 `arms[].runs[]`의 repetition,
status/job/task/parent/checkpoint/result를 출력하도록 맞췄다. create controls의 정확한
키 집합, snapshot 최신 SHA/source 대조, private fixture 예약, source별 모델 정책,
기본 차단 run, JSON/CSV export와 대조했다. 실행 결과는 만들지 않았다.

후속 Playwright 코드도 MANUAL 단일 선택 허용·orchestrate 차단과 별도 native_roles를
확인하도록 수정했다. 테스트 코드는 실행하지 않았다. 추가 `sed/rg/cat/git diff` 열람과
소유 파일 편집만 수행했다. `git diff --check -- frontend docs/hierarchy-frontend.md`
exit 0은 whitespace 정적 확인뿐이며 typecheck/tests/build/browser/모델/benchmark는
계속 N/A, NOT TESTED다. 상태는 IMPLEMENTED_PENDING_VERIFICATION을 유지한다.

비교 안내는 “이번 검증용 제품 모델·benchmark는 실행하지 않았습니다. 새 실행 검증 NOT TESTED.”로 한정했다. 내부 개발 위임의 전체 모델 호출·토큰은 미계측이며 전체 사용량 0을 주장하지 않는다.
