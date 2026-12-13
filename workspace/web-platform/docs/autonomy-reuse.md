# 자동 인수·개발 재사용 판정

상태: 설계 계약. 2026-12-13 사용자가 승인한 Web 추가 기능 범위이며 구현 완료 보고가 아니다. 조사 대상은 현재 소스와 기존 계약·테스트다. 과거 `architecture.md`의 “엔진 없음”은 WEB-M0 당시 기록이다. 현재에는 아래 실행기와 영속 큐가 존재하므로 새 엔진을 만들지 않는다.

| 기능 ID / 판정 | 실제 경로·호출 관계 | 이유와 변경 경계 | 검증 기준 |
| --- | --- | --- | --- |
| AUT-01 / EXTEND | `backend/main.py` 등록 API → `projects.register()` → `analyze()`; `/overview` → `roadmap()` | 기존·신규 등록을 유지하고 이미 등록된 apps에도 내부 인수 상태를 지연 생성. 기존 정적 발견은 evidence 수집기로 사용하고 모델 분석을 별도로 연결. | 재등록 없이 기존 ID로 인수 가능. 등록·읽기 전후 원본 해시와 Git 상태 동일. |
| AUT-02 / REUSE | `projects.source_fingerprint()`, `file_snapshot()`, `current_fingerprint()` → `security.bounded_tree()` | framed v2 fingerprint, 경로·크기·symlink·특수파일 제한을 재사용. 독립 무제한 파일 순회 금지. | 기존 `test_backend.py` fingerprint 경계와 `test_concurrency.py` 중첩 artifact/rename 검증 유지. |
| AUT-03 / EXTEND | `projects.git_info()` → `git_boundary.repository_identity()/run_owned_git()` | 안전한 Git SHA/dirty/identity를 baseline에 추가. Git 불가를 “빈 정상 Git”으로 해석하지 않음. | ancestor/shared/linked 저장소 차단 회귀. 비Git 파일 인수는 가능하되 Git unknown과 AI 실행 BLOCKED 사유 표시. |
| AUT-04 / REUSE | `.codex/agents/*.toml` → `projects.agents()` → `Runner.ai_argv()` | 실제 9개 역할·프로젝트 override·모델/추론 설정을 그대로 사용. workflow 별칭은 메타데이터이며 새 role TOML/전역 설정을 만들지 않음. | 9역할 목록, 요청 역할·effective model source·관측 모델을 표시. 설정 전후 모델 값 동일. |
| AUT-05 / EXTEND | `Runner.submit()` → durable jobs → `schedule()` → `run_job()` → `execute()/ai_argv()` | Inspector→Architect→별도 Reviewer도 기존 큐의 read-only job. 기존 `orchestrate`의 고정 구현 역할을 task.agent 기반으로 확장하거나 기존 ai/test/review job을 순차 제출. | 분석·개발 모두 기존 job ID/event/usage가 존재. 별도 subprocess 실행기나 중복 scheduler 없음. |
| AUT-06 / REUSE | `Runner.claim()/busy()`; `main.py` 파일·Git·설정·PTY 변경 경계 | 같은 프로젝트의 분석/개발/외부변경 경쟁을 기존 claim 정책과 전후 fingerprint로 감지. 프로젝트별 직렬·전역 2 job 유지. | `test_concurrency.py` claim 소유권/타 프로젝트 진행 회귀. 분석 중 변경 시 STALE, 최신 완료로 승격 금지. |
| AUT-07 / EXTEND | `backend/store.py` SQLite WAL/lock/transactions; `Runner.event()/clean()` | 같은 DB에 versioned artifacts, analysis baseline, task/approval/limit/checkpoint 추가. 권한 없는 경우에도 bounded snapshot·actual job facts·8문서의 UNKNOWN을 갱신. 마스킹 후 저장·응답. | 재시작 후 버전·근거·중단 상태 유지. 다른 app_id·시크릿 노출 없음. |
| AUT-08 / NEW | 기존 Runner 위 프로젝트별 자동화 coordinator | debounce·fingerprint no-op·의존성 선택·정지 조건만 담당. 실행/권한/리소스/모델 계층 복제 금지. | 변경 없는 tick·수동 요청·재시작의 모델 호출 0회. 동일 trigger 폭주가 1 analysis generation으로 합쳐짐. |
| AUT-09 / EXTEND | `execution.configured_command()`, `Runner.run_job()` test/review phases; `main.py` `/verification` | 설정된 실제 테스트·read-only qa_reviewer와 source/execution fingerprint를 재사용. 자동 `CHECKS_PASSED`와 인간 `VERIFIED/DONE` attestation 분리. | 실제 command/exit/log/동일 source 증거 없으면 검사 통과 불가. 기존 `verification_status=NEEDS_REVIEW`를 자동 PASS로 바꾸지 않음. |
| AUT-10 / REUSE | `Runner.submit()` retry 계보·2회 제한, timeout; `watch_resources()/kill()/close()` | 기존 fallback은 명시 선택만. coordinator에 run 전체 jobs/runtime/budget/rework 제한을 추가하되 기존 제한을 완화하지 않음. | 제한 도달 전 다음 job 제출 차단. pause/stop/restart 뒤 중복 job·관리 자식 누수 없음. |
| AUT-11 / EXTEND | `main.py` `/approvals`, Git/배포 endpoint와 `git-boundary-contract.md` | autoprogress 승인은 작업 scope·plan version·한도 승인이다. Git write/deploy 승인과 별개. | 승인 없는 start 403/409. autoprogress 승인으로 commit/push/deploy 또는 human QA PASS 불가. |
| AUT-12 / EXTEND | `frontend/components/workspace.tsx` Overview/Roadmap/Documents; `jobs.tsx` Develop/Tests/Agents; `job-detail.tsx` | 기존 화면에 내부 문서·baseline·분석 상태·의존 task·자동 진행 control 추가. 원본 체크리스트의 완료 주장과 검증된 task 상태를 구분. | 기존 앱 URL 유지, 오류/빈/STALE/unknown 표시, job·evidence 원문으로 이동 가능. |
| AUT-13 / EXTEND | `run.py`, frontend API proxy 설정, `Store` data dir; 기존 `README.md` | 환경별 loopback ports/data/path 설정, checkpoint, SQLite backup/restore와 소유 프로세스 종료 문서 보완. | 다른 포트·임시 data dir 기동/재시작/복원, 비소유 PID·기존 서비스 불변. |
| AUT-14 / DEFER | EC2 실행·remote exposure·실배포 | 이번 범위는 재현 가능한 EC2 운영 안내만. 실접속, 전역 router/계정/권한 변경, Git commit/push는 승인되지 않음. | 실행 이력에 해당 외부 변경 없음. 문서에 loopback·tunnel·백업/복원·정지 절차와 미검증을 명시. |

## 실제 역할과 workflow 별칭

| workflow | 기존 역할 | 실행 제한 |
| --- | --- | --- |
| Inspector | `qa_reviewer` | read-only, 코드·Git·문서·실행 증거 현행 분석. 구현 평가와 증거 부재 구분. |
| Architect | `product_planner` | read-only, Inspector 근거로 내부 문서·의존 task 제안. JSON/구조화 결과는 백엔드가 검증 후 DB 저장. |
| Evidence Reviewer | `qa_reviewer` | Inspector와 별도 job·세션. Architect 결과·실제 파일/증거 교차 검증. 작성 job resume 금지. |
| Implementation | `mobile_developer`, `backend_developer` | task.agent에 따라 허용 경로 안에서 구현. 두 역할이 같은 파일을 병행 수정하지 않음. |
| UX | `ux_designer` | 승인 task의 UX 산출물 범위만. |
| Research / Business | `market_research`, `business_analyst` | 요구되는 task에만 사용. 사업 분석은 시장 근거 뒤. 기존 승인 게이트 유지. |
| Release / Growth | `release_manager`, `growth_analyst` | 출시 준비·실측 분석/계측 계획. 자동화로 외부 출시·실제 없는 운영 지표 생성 불가. |

총 9개 실제 역할을 재사용한다. 별칭별 모델을 만들거나 자동 fallback·전역 설정 변경을 하지 않는다. 프로젝트 정책이 기존 오케스트레이터를 선언하면 기존 `orchestration_opt_in` 확인을 유지한다.

## 확인한 증거와 한계

- 소스 확인 PASS: 위 경로·함수와 기존 `docs/api-contract.md`, `api-additions.md`, `git-boundary-contract.md`, `tests/test_backend.py`, `test_additions.py`, `test_concurrency.py`, `test_git_boundary.py`의 해당 경계 확인.
- 이번 문서 작업에서 런타임 테스트는 NOT TESTED. 기존 STATE의 70 tests PASS는 과거 기준이며 이번 자동화 기능의 검증 증거가 아니다.
- 실제 Inspector→Architect→Reviewer 모델 실행, 자동 구현 loop, 브라우저·복원 검증은 구현 후 실행 대상. 모델/권한/네트워크로 실패하면 BLOCKED이며 test double을 완료 증거로 대체하지 않는다.
