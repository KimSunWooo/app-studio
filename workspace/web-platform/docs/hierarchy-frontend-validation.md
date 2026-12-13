# HIER frontend 검증 — development.md 초안

상태: **PASS (타입 검사·프로덕션 빌드·격리 실제 API/UI 범위)**. 사용자 후속 승인 “계층형 오케스트레이션 검증 진행”과 재개 지시에 따른 실행 결과이며, 이전 구현 세션의 NOT TESTED 기록은 역사로 유지한다. 최종 통합·독립 QA·출시 승인은 이 문서의 범위가 아니다.

## 실행 결과

작업 디렉터리: `workspace/web-platform/frontend`. 새 패키지 설치·의존성/버전 변경 없음. 기존 Next.js 웹 앱이므로 Expo/React Native 버전 변경은 해당 없음.

| 명령 | UTC 시작 / 종료 | 시간 | 종료코드 | 결과 |
| --- | --- | --- | --- | --- |
| `npm run typecheck` | 2026-12-13 06:48:04.782707 / 06:48:05.198118 | 0.416초 | 0 | PASS — `tsc --noEmit`, 오류 없음 |
| `npm run build` | 2026-12-13 06:48:12.070465 / 06:48:19.830932 | 7.761초 | 0 | PASS — Next.js 16.5.1 webpack compile/TypeScript/static generation/build traces 완료 |

실행 명령은 순서대로 수행했다. 실패/수정 반복이나 테스트 완화는 없다. 새 오류를 발견하지 않아 제품 소스를 수정하지 않았다. 빌드가 `next-env.d.ts`의 `.next/dev/types` 참조를 `.next/types`로 자동 변경했다. 실행 전 파일 SHA와 HEAD 파일 SHA를 대조한 뒤 자동 변경 두 줄만 실행 전 내용으로 복원했고, 추적 중인 frontend 34개 파일 전체 SHA가 실행 전/후 동일함을 확인했다. 기존 `.next` 빌드 산출물은 보존한다.

## 근거와 변경 파일

- Git HEAD: `96575279ded22821e3a72bcc458ddb1c101f1a07`.
- frontend 34파일 hash manifest: `docs/evidence/hierarchy-frontend-source-before.json`, `hierarchy-frontend-source-final.json`.
- 두 manifest SHA-256 동일: `f006c12dda233f080ccb38a5e52c111a1976223a27d99da71502a2500970a0a0`.
- 원문 stdout/stderr: `docs/evidence/hierarchy-frontend-typecheck.log`, `hierarchy-frontend-build.log`.
- 명령/UTC/시간/exit/status: 대응하는 `hierarchy-frontend-typecheck.json`, `hierarchy-frontend-build.json`.
- 위 근거의 SHA-256 및 소스 복원 기록: `docs/evidence/hierarchy-frontend-validation-summary.json`.
- 최초 타입 검사·빌드 단계의 변경 산출물은 이 문서와 위 `hierarchy-frontend-*` 증거 파일이었다. 이후 실제 UI 단계에서 `frontend/verification/hierarchy_ui.py`의 선택자·증거 기록을 수정했다. 제품 TypeScript/CSS·lockfile·패키지 설정 변경은 없으며 backend/STATE/project/PM verification 문서는 수정하지 않았다.

준비 단계의 `pwd`, `rg --files`, `git status --short`, `cat`, `sed`, `git diff`, `git rev-parse`는 범위/기존 계획/스크립트 확인용 읽기 명령이다. 존재하지 않는 frontend 내부 AGENTS.md 검색은 `rg` exit 1(일치 없음), 나머지 읽기는 exit 0. Python stdlib wrapper는 npm의 실제 exit/time을 기록하고 SHA 계산 및 빌드 자동 변경 복원에만 사용했으며 wrapper exit 0이다. `apply_patch`는 이 보고서를 작성했다. 테스트/빌드 결과를 읽기 명령의 성공으로 대체하지 않는다.

## 실제 API/UI 재개 결과

PM이 관리한 격리 production frontend `127.0.0.1:14000` / backend `19765`와 기존 fixture를 사용했다. Playwright Chromium의 실제 브라우저·실제 HTTP 요청이며 mock, 응답 가로채기, 가짜 관측 값은 없다. 이 담당자는 서버 시작·재시작, fixture 등록·설정 저장, 모델/native 실행을 하지 않았다. 로그인 외 비읽기 요청과 JavaScript pageerror는 최종 두 실행 모두 0이다.

명령 템플릿(작업 디렉터리 `frontend`, 아래 `APP_ID`/`RUN_LABEL`은 표의 값):

```text
../.venv/bin/python verification/hierarchy_ui.py --base-url http://127.0.0.1:14000 --app-id APP_ID --token-file ../data/hierarchy-validation/admin-token --evidence-prefix ../docs/evidence/hierarchy-frontend-RUN_LABEL
```

| RUN_LABEL | APP_ID / 모드 | UTC 시작 | 시간 | 종료코드 | 결과 |
| --- | --- | --- | --- | --- | --- |
| native-ui-initial | d2bd67b2-a0c9-48d9-ad5b-a0a277118779 / PROJECT_NATIVE | 07:19:58.875989 | 25.921초 | 1 | FAIL — `get_by_label('묶기', exact=True)` timeout, 첫 5항목 PASS |
| native-ui-resume-1 | 동일 native | 14:19:31.117029 | 6.911초 | 0 | PASS — 9항목 |
| manual-ui-resume-1 | cbf4d4e0-2843-4163-b408-0658a17f82a7 / MANUAL | 14:19:46.482183 | 22.823초 | 1 | FAIL — `get_by_label('작업 방식', exact=True)` timeout |
| manual-ui-resume-2 | 동일 manual | 14:21:09.280894 | 6.556초 | 0 | PASS — 11항목 |
| native-ui-resume-2 | 동일 native | 14:21:24.931531 | 6.774초 | 0 | PASS — 11항목 |

날짜는 모두 2026-12-13 UTC다. 종료 시각·실제 filter·다운로드 byte/hash·스크린샷 hash·harness hash는 각 `hierarchy-frontend-<RUN_LABEL>-results.json`에 기록했다. 최초 실패의 Usage 스크린샷에서 실제 화면과 select가 렌더된 것을 확인했고, 중첩 label의 텍스트 정확 일치 대신 실제 접근성 이름의 `combobox`를 사용하자 통과했다. Applications 제목은 실제 live count를 포함하는 h1 정규식으로 검사한다. 제품 코드를 바꾸거나 가드를 해제하지 않았다. 기존 실패 JSON/PNG는 덮어쓰지 않았으며, 새 harness는 중복 결과 prefix를 거절한다.

최종 검증 범위:

- 실제 모드와 `NOT_TESTED` 계층형 작업 제출 차단, native 직접 Studio 개발/검수 차단, MANUAL 명시 ai/review 가능·자동 orchestration 차단. 버튼 상태만 확인했으며 작업 제출은 하지 않았다.
- 설정의 요청/적용 모드, 자동 저장 없음, 6개 표준 책임과 별도 native 역할 표시.
- phase 집계와 미확인 값 표시. 적용 전 mode/role/UTC 날짜/day 초안을 편집해도 기존 적용 조건으로 JSON/CSV가 내려오는지 확인.
- 조회 후 실제 mode·registry 역할·UTC 시작 포함/종료 미포함 날짜·day 조건이 요청/응답/두 export에 일치. year-2000 빈 기간은 rows 0과 빈 상태로 표시되고 모델 호출은 null을 유지. native 무필터 phase export에서는 실제 관측 row 2개를 확인했으며, 이를 모델 실행 성공 증거로 해석하지 않는다.
- JSON 다운로드는 실제 조회 결과 전체와 일치. CSV 다운로드는 서버 응답 byte와 일치하고 실제 row 수가 동일. 각 실제 파일의 크기와 SHA-256 기록.
- 비교 계획과 미실행 benchmark 상태 구분. 1440/390 너비의 light/dark Usage 전체 화면 저장·육안 확인, 문서 가로 overflow 없음, 기본 Tab focus 확인. 긴 표는 전용 가로 스크롤 영역을 유지.
- 실제 offline에서 연결 실패 alert와 오래된 관측 표시, JSON/CSV 비활성. online 복구 후 실제 새 조회가 성공하고 export 재활성·alert 제거.

전체 frontend 초기 manifest와 현재 비교는 `hierarchy-frontend-ui-resume-summary.json`에 기록한다. 변경은 검증용 Python 한 파일뿐이며 제품 33파일 hash는 동일하다. TypeScript/CSS/의존성을 변경하지 않았으므로 이미 PASS인 typecheck/build를 반복하지 않았다. 추가 읽기/스크린샷 확인과 범위 diff 검사는 성공했고, `rg`의 없는 경로/일치 없음은 검색용 exit 1/2로서 제품 검증 결과가 아니다.

## 한계·인계

**NOT TESTED:** 실제 디바이스, 전체 접근성/스크린리더/모든 키보드 흐름, 다른 브라우저, 모든 앱 화면의 반응형, theme 버튼·저장 동작. light/dark는 실제 CSS theme 속성을 전환해 확인했다. 이 담당 범위에서 제품 모델/native 단계 실행·benchmark는 하지 않았으며, 다른 PM 검증의 성공 여부를 상속하지 않는다. 실제 유료 거래·신규 자산·의존성이 없어 새 라이선스/결제 항목은 없다.

다음 단계는 PM의 전체 증거 통합과 별도 독립 QA다. 신규 제품 결함은 발견하지 않았다. Portfolio/전역 설정/기존 서비스·실거래·외부 배포·Git commit/push 작업은 없다. 검증 harness와 보고/증거를 PM에게 인계하며 제품 소스는 동결 상태다.
