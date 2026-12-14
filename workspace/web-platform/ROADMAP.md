# App Studio Web ROADMAP

Existing CLI commercialization stages remain unchanged. WEB milestones are a separate
infrastructure delivery track authorized by the user on 2026-12-13.

| Milestone | Scope | Implementation | Verification / independent review |
| --- | --- | --- | --- |
| WEB-M0 | Repository inventory, PRD, UX, architecture, API/security contracts | Implemented | PASS: direct inventory/CLI and independent review |
| WEB-M1 | Gallery, local/new/GitHub registration, source-preserving analysis | Implemented local/public-GitHub flow; complete legacy gate UI partial | PASS actual browser registration/gallery and public branch/clone/PR read |
| WEB-M2 | Project workspace, SQLite persistence, permissions and isolation | Core implemented | PASS actual multi-project/restart and independent API boundaries; forced power-loss NOT TESTED |
| WEB-M3 | Actual existing Codex CLI and role integration, durable queue | Implemented inherited execution/scoped settings/retry | PASS actual edit/test/readonly review/resume/disconnect/full multi-phase orchestration; alternate fallback provider NOT TESTED |
| WEB-M4 | Streams, code editor, terminal, conflict control | Implemented current session lifecycle | PASS actual local Monaco save/ETag/PTY/SSE/history; PTY reattachment missing |
| WEB-M5 | Managed preview lifecycle, ports, real thumbnails | Development/env custom images/normalization implemented | PASS actual two servers/capture/ports/restart/full raster decode; remote production capture missing |
| WEB-M6 | Git, configured tests, independent review evidence | Profiles/compare/branches/PR reads implemented; Git scope corrected for supported standalone repositories | PASS actual commands/reviewer/public reads; ancestor Git boundary reproduction blocked; remote writes NOT TESTED |
| WEB-M7 | Build, isolated local deployment, approvals and rollback | Local static and independent development runtime implemented; external adapters missing | PASS final v2 two versions/HTTP rollback/dev independence and actual FROM-scratch Docker build; remote deployment NOT TESTED |
| WEB-M8 | Actual usage/resource metrics, unknown-cost handling | Phase/agent usage and measured process resources implemented | PASS actual phase aggregation/CPU-RSS/profile/model UI; hardware GPU/alternate provider not established; costs unavailable |
| WEB-M9 | Security review, real integration/browser tests, docs | Two automatic loops plus user-authorized Git correction implemented; final agent reporting limited | PASS developer/PM70 tests, type/build, core/additional and Git-boundary browser flows; completed independent Git artifacts retained; provider final-report step BLOCKED and full scope incomplete |

No milestone is reported fully complete solely because its UI exists. Each final row
must link concrete test evidence and independent QA before receiving completion status.
Known unavailable functionality stays partial/BLOCKED rather than silently removed.

Source evidence: `docs/m0-inventory.md`, `docs/prd.md`, `docs/design.md`,
`docs/architecture.md`, `docs/api-contract.md`, `docs/security.md`,
`docs/integration.md`, `docs/qa.md`, `docs/api-additions.md`.

## Portfolio 로컬 인수 후속

| 작업 | 현재 판정 |
| --- | --- |
| 격리 인수 및 멀티모듈 Preview | PASS · 격리 등록, 문서 8종, 브라우저 및 실제 API. 기본 Gradle Runner의 파일 한도는 별도 실행 경로로 보완. |
| 승인된 `/shop` 변경 | PASS · 허용된 두 파일의 실제 코드 변경과 타입·단위·E2E, 별도 Native Reviewer 완료. |
| Portfolio Native 전체 계층형 완료 | BLOCKED · Developer 시간 제한 후 Native CLI 재개 전환 미지원. Studio 상위·하위 `NEEDS_REVIEW`. |
| 개발 응답 및 공통 입력 | PASS · 파서·원본 보존·세 모드·공통 입력, 실제 Codex와 Chromium, 독립 247건, 합성 재시작 복구. |
| 기존 작업 응답 소급 | PASS · 과거 단계·Native 증거 복원, 원본 로그 보존, 기존 SQLite 사본의 재시작·Chromium 및 1,003건 목록 검증. 전체 회귀 252건. |
| 다음 검증 | 로컬 Native 재개 계약, 실제 OS IME 및 지원 환경, 브라우저 연결 유지 중 종료. 원격 운영 범위는 후속 과제로 유지. |

검증과 재개 지점은 [Portfolio 인수 보고서](docs/portfolio-real-use.md)와 [독립 QA](docs/portfolio-response-qa.md)에 있다.

## Recovery

Read `project.json`, `STATE.md`, this file and `docs/qa.md` (when available), then inspect
Git status. All platform files live in this workspace. No original repository files,
router configuration or external application sources have been changed by the PM.

## AUTO — 프로젝트 인수·자율 개발 확장

이번 로컬 핵심 검증 범위는 PASS. 원격/운영/미지원 범위는 완료 처리하지 않는다.

| Milestone | 구현 및 실제 검증 | 판정 |
| --- | --- | --- |
| AUTO-M0 | 현행 분석·14개 재사용 분류·상세 설계·API/UX 계약 | PASS |
| AUTO-M1 | 내부 8문서·버전·지문·debounce·STALE·프로젝트 분리·정적/모델 활성/산출물 no-op | PASS |
| AUTO-M2 | 실제 readonly Inspector/Architect/별도Reviewer와 reviewed 8문서 v8 게시 | PASS; QA04 사용자 추가 지시 후 해결 |
| AUTO-M3 | 승인된 실제 개발→실테스트→별도 검수·작업 한도·체크포인트 | 단일 SUB-001 3jobs/rework0 PASS; 장기 연속 실행/인간 게이트 UI는 부분 |
| AUTO-M4 | Overview 인수·문서·로드맵·제어·설정 | 폼 저장/키보드/1440·390dark/offline PASS; 전체 접근성·실기기 NOT TESTED |
| AUTO-M5 | 포트/DB 분리·실제 백업/복원·재시작·active-run checkpoint crash | PASS 범위 한정; active AI child crash/전원 장애는 미검증, EC2는 문서만 |
| AUTO-M6 | 독립 회귀·실 모델·브라우저·정리·보고 | 개발자/독립125 PASS, QA01–04 해결·소유 프로세스 정리 |

근거: `docs/autonomy-report.md`, `docs/autonomy-qa.md`,
`docs/evidence/autonomy-resume-results.json`, `docs/evidence/autonomy-restart-results.json`,
`docs/evidence/autonomy-checkpoint-crash-results.json`.
자동 2회 후 QA04는 사용자 추가 “재개”에 따른 한 건의 별도 수정·검증으로 기록했다.
Git remote/운영/EC2 변경은 없다. 사용자 기존 변경은 보존했고 재개는 STATE.md를 따른다.

## HIER — 계층형 프로젝트 조정·usage 비교

2026-12-13 구현 후 사용자 검증 승인·재개를 수행했다. **PARTIALLY_VERIFIED_NATIVE_BLOCKED**.
로컬 검증·독립 QA 및 수정 라운드1은 통과했고 실제 Native 모델 종단/비교 실행은 차단 상태다.
기존 AUTO/WEB PASS는 새 변경의 회귀/인수 결과가 아니다.

| Milestone | 작성 범위 | 현재 상태 |
| --- | --- | --- |
| HIER-M0 | 양쪽 실제 소스/정책/CLI 분석·재사용 분류·설계/API/UX 계약 | 분석 보존, 실제 복사본 doctor PASS |
| HIER-M1 | versioned Adapter·실제 역할 mapping·세 모드·승인 digest | 오프라인/실HTTP PASS; 실제 Native 호출 BLOCKED |
| HIER-M2 | master-child 소유권·중복 writer guard·evidence sync·recovery | QA01~03 수정 후 독립회귀/프로세스·재시작 PASS; active Native child crash 미검증 |
| HIER-M3 | 기존 Overview/Agents/Settings/Usage·직접 실행 guard 확장 | typecheck/build 및 두 모드 실제UI22checks PASS; 전체a11y/실기기 미검증 |
| HIER-M4 | canonical usage·부분합/중복/UTC/export·4arm 계획/fixture/checkpoint coordinator | 오프라인·실API/export/4개 독립fixture PASS; 실제 모델 계측/벤치마크 BLOCKED·NOT TESTED |
| HIER-M5 | 합성 테스트·동일 acceptance fixture·검증/정리 계획·재개 기록 | 대상100/전체개발218/독립226 PASS, evidence·cleanup·재개기록 완료 |
| HIER-M6 | 전체 회귀·격리 native/모델/비교·최종 독립 검수 | 로컬 독립 QA PASS; 실제 Native E2E는 host process ownership UNKNOWN으로 BLOCKED |

이 표는 첫 검증 세션의 기준 기록이다. 후속 진행 결과는 아래 로컬 운용 개선 항목을 따른다. 결과·한계: `docs/hierarchy-validation-report.md`.
실제 Portfolio·EC2·Git commit/push/merge는 변경하지 않는다. Native cancel/full-workflow
자동 result/next는 미지원이며, 원본 dirty/외부 세션 UNKNOWN은 실행 차단 대상이다.

## 로컬 운용 개선 및 후속 검증

- 사용자가 승인한 범위는 격리 환경, Native 위임, A/B/C/D 비교, 장시간 사용 보완까지다.
- PID·마운트 격리에서 기존 Portfolio 정책과 CLI를 사용했다. 읽기 전용 실행과 개발→실제 테스트→별도 검수→Studio 상태 동기화가 격리 복사본에서 통과했다.
- A/B/C/D 단일 파일럿의 과제 검증이 각각 통과했다. 관측 모델·캐시 등 실험 통제가 부족해 절감률은 미확인이다. 최종 독립 회귀 236개가 통과했다. [후속 보고](docs/hierarchy-local-followup.md)
- 장시간 사용 보완에는 실행 중단 기록, 짧은 터미널 재접속, 파일 버전 복원, 다음 작업 승인 지점 검증을 포함한다. 실제 장시간 운용과 실기기·전체 접근성 인수는 후속 확인 대상이다.
- **추후 과제**: 원격 배포 파이프라인, 운영 모니터링·롤백, 다중 사용자 인증·권한 및 강제 리소스 제한. 현재 계획에는 편성하지 않는다.
