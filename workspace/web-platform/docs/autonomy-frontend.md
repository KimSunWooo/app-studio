# 자동 인수·자율 진행 프런트엔드 — development 초안

상태: 구현 및 개발자 정적 검증 PASS. 실제 브라우저·실 API·실제 디바이스 검증은 이 보고서 기준 NOT TESTED이며 PM의 격리 환경 통합 검증이 다음 단계다. 파일 소유 범위는 `frontend/**`와 이 문서이며 다른 개발자의 backend/PM 파일은 수정하지 않았다.

## 구현

- 기존 Overview에 프로젝트 인수 상태·관측 시각·분석 계기·소스/Git/문서/실행 baseline, unknown/stale/차단 사유를 표시한다. 기존 등록 ID로 즉시 조회·분석한다. 증분/전체 정적 갱신과 읽기 전용 모델 분석은 실제 API를 사용한다. `unchanged:true` 응답을 받은 경우에만 모델 호출 0회라고 표시한다.
- Inspector/Architect/Reviewer를 실제 `workflow_phase`와 job ID로 연결하고 요청/관측 모델, 설정 출처, 세션을 표시한다. 미실행은 실제 작업 기록 없음으로 표시하며 가짜 완료·진행률을 만들지 않는다. 기존 JobDetail을 재사용하며 분석 job에 인간 검수 PASS 양식을 추가하지 않는다.
- 동일 generation/version의 8개 내부 문서만 한 묶음으로 표시한다. 과거 버전, stale, 정적 미검토와 모델 교차 검토, evidence의 파일/job·command/exit를 표시한다. 파일 근거는 서버 경계가 적용되는 기존 Code editor로 연결한다. 대량 근거는 처음 12개만 렌더링하고 전체 보기를 제공한다.
- 구조화 로드맵은 목표·실제 역할·의존성·허용 경로·수용 기준·human gate·실행 근거를 표시한다. 실제 역할 API를 사용한 폼으로 작업 추가/수정/삭제 후 명시 확인과 현재 version을 `PUT /roadmap`으로 전달한다. DAG·경로 검증의 최종 권한은 서버에 있다. 저장은 개발 승인이 아니며 클라이언트가 완료 근거를 생성하지 않는다.
- 자동 진행은 선택 작업·고정 계획 버전·허용 경로·수용 기준·한도를 펼쳐 확인한 뒤 `confirmed:true`로 시작한다. pause/stop/resume은 실제 endpoint를 사용한다. 재개는 checkpoint 확인이 필요하며 계획 충돌과 stale는 시작을 차단한다. 토큰/금액 상한을 강제할 capability가 없으면 해당 상한 요청을 BLOCKED한다. 미계측 비용은 미확인이다.
- Settings에 변경 감지·주기·debounce·읽기 전용 모델 opt-in을 추가했다. 수동 모델 분석 활성화가 지속 opt-in을 저장하는 백엔드 계약에 맞춰 이후 변경 시 분석과 Settings 중지 경로를 명시하고 체크박스로 확인한다. AI 실행 권한은 기존 프로젝트 권한 설정에서 별도로 허용한다.
- 갤러리의 수치를 문서 체크 비율로 명시하고 진행 막대를 제거했다. 원본 체크리스트의 percent/progress를 Overview에서 제거하고 `문서 주장: 완료/미완료`로 구분했다. `CHECKS_PASSED`와 인간 확인 완료를 분리한다. 기존 직접 개발·로그·Git·테스트 화면은 계속 사용할 수 있다.
- API 프록시를 build-time rewrite에서 Node dynamic route로 변경했다. `STUDIO_API_BASE`를 요청 시 읽고 HTTP(S) origin의 127.0.0.1/::1만 허용한다. cookie/Origin/쿼리/method/status/error/복수 Set-Cookie를 전달하며 redirect를 따라가지 않는다. SSE body를 버퍼링하지 않는다. 연결 오류는 502와 결과 불명 메시지를 반환한다. 프런트엔드 mutation 결과 불명은 재조회 전 중복 제출을 차단한다.
- PTY는 인증된 `/api/runtime`의 포트를 읽는다. 8765 고정 URL을 제거했으며 기존 WebSocket Origin/인증 경계를 유지한다. 파일/job deep link를 기존 editor/Develop에 연결했다.

## 변경 파일

`frontend/components/autonomy.tsx`(신규), `frontend/app/api/[...path]/route.ts`(신규), `frontend/components/workspace.tsx`, `frontend/components/settings.tsx`, `frontend/components/editor.tsx`, `frontend/components/jobs.tsx`, `frontend/components/gallery.tsx`, `frontend/app/globals.css`, `frontend/next.config.ts`, 이 보고서.

`frontend/next-env.d.ts`는 빌드 직전에 원본 바이트를 `/tmp`에 보관했고 각 build 후 동일하게 복원했다. 사용자의 dev routes/root-params 두 import를 보존했다. 의존성·모델·전역 설정 변경 없음. 별도 이미지·폰트·아이콘 자산 추가 없음. 기존 설치 패키지 메타데이터에서 Lucide React 1.91.0 ISC, Next 16.5.1 MIT, React 19.3.1 MIT를 확인했다. 새 UI는 기존 CSS light/dark 토큰·네이티브 details/summary·라벨·aria-live/alert·44px control을 사용하며 모바일에서 단일 열로 표시한다.

## 명령과 결과

실행 cwd는 명시된 경우를 제외하고 `workspace/web-platform/frontend`다.

| 검증 | 명령 | 종료코드 | 결과 |
| --- | --- | --- | --- |
| 소스/계약/상태 확인 | `git status --short`, `rg --files`, `cat`/`sed`로 AGENTS·project·STATE·autonomy API/UX/plan/reuse·기존 frontend 조회 | 0 | PASS; 기존 사용자/타 담당 변경 확인 및 보존 |
| TypeScript | `npm run typecheck` (구현 후 및 보완 후 3회) | 0 | PASS |
| production build | `npm run build` (초기 구현·최종 보완·갤러리 의미 교정·조회 실패/설정 확인 보완 후 4회) | 0 | PASS; Next 16.5.1, `/api/[...path]` dynamic route |
| diff 공백 | `git diff --check -- . ':!next-env.d.ts'` | 0 | PASS |
| 패키지/자산 라이선스 | `node -e`로 설치된 package.json version/license 조회 | 0 | PASS; 신규 외부 자산 없음 |
| 사용자 타입 파일 보존 | Python 원본 바이트 복원 + 두 dev import assert | 0 | PASS |
| 실제 API·SSE·Origin·cookie·포트 변경 | PM 격리 18765/13000 통합 검증 예정 | 해당 없음 | NOT TESTED (본 담당 미실행) |
| 실제 브라우저·키보드·360px·dark 대비 | PM 실제 브라우저 검증 예정 | 해당 없음 | NOT TESTED (정적 CSS 확인만 수행) |
| 실제 디바이스 | 실행하지 않음 | 해당 없음 | NOT TESTED |

공식 [Next Route Handlers 문서](https://nextjs.org/docs/app/api-reference/file-conventions/route)와 [rewrites 문서](https://nextjs.org/docs/app/api-reference/config/next-config-js/rewrites)를 실제 조회했다. Web Request/Response 기반 handler와 지원 HTTP 메서드를 확인한 뒤 구현했다. 이 작업은 기존 Next 웹 확장으로 Expo/React Native 변경은 없다.

## 한계와 다음 단계

안전 한도는 동결된 API/backend의 고정 상한(작업 12개·3600초·재작업 2회)을 현재 UI에서 보수적으로 적용한다. 서버의 runtime/execution 제한은 별도로 우선 적용된다. 금액/토큰 hard accounting 미지원은 숨기지 않는다. 프록시 loopback IPv4/IPv6 literal만 허용하며 DNS 이름 localhost는 허용하지 않는다. 터널/HTTPS PTY의 실제 원격 연결은 이번 구현의 실검증 범위에 포함되지 않는다.

PM이 최종 빌드로 격리 production 서버를 시작한 뒤 기존 등록 앱·정적 분석·8문서·로드맵 저장·명시 범위·상태 제어·권한/충돌·SSE·모바일/dark/키보드를 실제 데이터로 검증하고 독립 QA에 전달한다. 본 보고서는 정적 검증을 실 모델/브라우저 통과 근거로 사용하지 않는다.
