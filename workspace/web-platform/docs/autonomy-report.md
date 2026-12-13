# App Studio AUTO — 구현 및 검증 보고서

현재 판정은 **PASS — 이번 로컬 핵심 인수·개발 검증 범위**다. QA01–04를
수정·재검증했고, 실제 인수 분석 3단계·검토 완료 8문서 게시·모델 no-op,
자동 개발·실테스트·별도 검수·브라우저·백업/복원·재시작을 검증했다.
개발자와 독립 QA의 최신 전체 회귀는 각각 125개 모두 통과했다.
전체 WEB 잔여 기능이나 원격 운영 출시까지 완료했다는 뜻은 아니다.

## 재사용과 아키텍처

| 구분 | 실제 변경 |
| --- | --- |
| REUSE | 기존 9개 역할·모델 상속, Runner의 Codex/명령 실행·queue·claim·취소·자원 감시, SQLite WAL, source fingerprint, standalone Git 경계, 인증·권한, 기존 Overview/Settings/editor/JobDetail |
| EXTEND | main.py의 additive API/runtime, runner.py의 readonly analysis 종류와 coordinator tick/recovery, store.py의 동일 DB 테이블, projects.py의 선택적 artifact 제외, 기존 workspace/gallery/terminal/UI |
| NEW | autonomy.py의 내부 인수·8문서 버전·DAG·승인된 제한 실행·체크포인트, dynamic runtime API proxy, maintenance.py의 온라인 백업/오프라인 복원, 검증 drivers와 AUTO 문서 |
| DEFER/BLOCKED | EC2 실제 실행, 원격 다중 사용자, CPU/디스크 hard quota, 확인 불가한 토큰/금액 hard cap. hard budget 요청은 차단하며 미계측 비용은 UNKNOWN |

기존 실행기를 호출하는 제어 계층이며 별도 프로세스 실행기를 만들지 않았다.
Inspector/Architect는 기존 qa_reviewer/product_planner의 workflow 별칭이다.
Reviewer는 별도의 실제 job/session으로 실행한다. 모델·추론·전역 라우팅 설정과
외부 프로젝트·운영 환경은 변경하지 않았다.

분류 근거와 호출 관계는 [재사용 조사](autonomy-reuse.md), [설계](autonomy-plan.md),
[API 계약](autonomy-api.md), 인증된 API에서 갱신한 [OpenAPI](openapi.json)를 따른다.

## 완료·부분·미완료 구분

| 기능 | 구현/검증 상태 |
| --- | --- |
| 신규·기등록 프로젝트 정적 인수 | 구현 및 실제 두 프로젝트 검증 PASS. 원본 이동/문서 덮어쓰기 없음 |
| 내부 8문서·버전·근거·UNKNOWN | 구현, 같은 generation의 8문서·과거 버전·재시작 보존 PASS. 정적 문서와 모델 검토 완료를 구분 |
| 증분/no-op/debounce/STALE | 구현, 실제 외부 파일/Git 변경·정적/모델 활성 no-op·산출물-only no-op·경계 테스트 PASS |
| Inspector→Architect→Reviewer 자동 인수 | 실제 3단계·별도 session·검토 완료 8문서 v8 게시 PASS. 이전 잘못된 역할 출력은 거절 이력으로 보존 |
| 로드맵/DAG/고정 버전·경로 승인 | 구현. 의존성·경로·역할·승인·한도 회귀 PASS, 실제 브라우저 편집·저장 PASS |
| 승인된 자동 개발→테스트→별도 검수 | 실제 SUB-001 fixture PASS. 3 jobs, 재작업 0, checks_passed. 인간 PASS/출시 승인 없음 |
| 개발 후 상태·로드맵 갱신 | 실제 watcher 갱신 PASS. 완료 직후 정적 문서 v6 생성(이후 모델 검토 v8), 기존 완료 근거·run 보존, 추가 모델 job 0 |
| 중지·재개·제한 재작업·권한 철회 | 단위/통합 회귀 PASS. 활성 설정 변경은 기존 API claim에 따라 409; DB 관리 상태 주입 테스트를 UI 철회로 주장하지 않음 |
| 실제 서버 재시작 복구 | PASS: 실제 테스트 자식 정리·기록 보존 및 첫 제출 전 active 자동 run의 backend crash→interrupted·체크포인트/파일/8문서 보존·모델 재제출 0. 전원 장애/active AI child crash는 NOT TESTED |
| runtime 포트·데이터 분리 | production13000/backend18765 실제 cookie/Origin/SSE/PTY PASS. 기존 3000 서비스 유지 |
| SQLite 백업·복원 | 실제 온라인 snapshot·live restore 차단·별도 offline restore·8문서/상태·세션 무효화 PASS |
| 상용 UI 전체 접근성·장시간 부하 | 핵심 브라우저 검증 PASS. 전체 키보드 탐색/스크린리더/실기기/부하/전원 장애/원격 운영은 NOT TESTED |

## 실제 검증 결과

| 주체/검증 | 명령 또는 증거 | 결과 |
| --- | --- | --- |
| 개발자 경계 검사 | target autonomy + 기존 독립 probe | 48 PASS, exit0, 39.66s |
| 개발자 전체 회귀 | `pytest -q tests verification/test_legacy_cli.py verification/autonomy_qa_probe.py` (bounded host 실행) | 125 PASS, exit0, 64.16s |
| 독립 QA 동일 전체 회귀 | 동일 최종 명령·frozen 소스 확인 | 125 PASS, exit0, 64.17s |
| 프런트엔드 | 기존 최종 typecheck/build exit0 후 소스 변경 없음, 같은 production 빌드 실제 사용 | PASS; 사용자 next-env 바이트 보존 |
| 실제 개발 | `autonomy_resume_check.py develop` 및 독립 GET 대조 | PASS exit0; 실제 ai/test/review 각각 exit0·별도 session·source/config 일치·review NEEDS_REVIEW |
| 실제 UI | `autonomy_resume_check.py browser` 및 독립 readonly browser | PASS exit0; 1440 light/390 dark, 8문서·Enter, 폼 저장, offline 오류, pageerror0·가로 overflow 없음 |
| 실제 갱신/재시작 | `autonomy_resume_check.py refresh`, `autonomy_restart.py`와 `autonomy_checkpoint_crash.py` prepare/verify | PASS exit0; 정적 갱신 및 기록/자식 프로세스 검증 |
| 실제 백업/복원 | `autonomy_backup_check.py` | PASS exit0; 원본 DB는 교체하지 않음 |
| 후보 위생 검사 | runtime/secret 후보 검사, diffcheck, py_compile | PASS 범위 한정; 실제 stage/commit/push 없음 |

유닛 테스트의 AI double은 실제 모델 호출 증거로 세지 않는다. 개발자 첫 target 실행의
40 PASS/4 FAIL은 테스트 준비 조건 불일치였으며, 복구 권한과 DB 관리 상태 주입을
명시한 뒤 재검증했다. 제품 요구·거절 기준은 축소하지 않았다. PM 브라우저 첫 실행은
역할 select의 정확한 label 선택자에서 timeout; 검증 스크립트의 선택자만 수정하고
재실행했다. 이전 결과는 resume evidence의 previous_stage_results에 보존했다.

핵심 증거:
[재개 결과](evidence/autonomy-resume-results.json),
[최종 관측](evidence/autonomy-final-observed.json),
[백업](evidence/autonomy-backup-results.json),
[재시작](evidence/autonomy-restart-results.json),
[active 체크포인트](evidence/autonomy-checkpoint-crash-results.json),
[독립 QA](autonomy-qa.md), [개발자 기록](autonomy-backend.md).

## QA-AUTO-04 발견과 사용자 추가 지시 후 해결

실제 Architect가 `qa_engineer`, `code_reviewer`를 제안했다. 실제 역할 목록에 없는
이름이므로 서버는 올바르게 `Task must select an existing role`로 차단했다.
독립 QA는 Architect 지시문에 실제 9개 역할 목록이 없음을 확인했다. 목록 누락은
확인된 기여 요인이며 모델 오류의 유일한 원인으로 단정하지 않는다.

자동 두 회차 뒤 이 차단을 보고하고 구체적인 수정안만 준비했다. 이후 사용자가
다시 “재개”를 지시해 역할 목록 전달 한 건과 재검증 한 회차로 범위를 명시했다.
[후속 수정 기록](autonomy-followup.md)과 [적용 전 검토 diff](autonomy-followup.patch)를
보존했다. 실제 변경은 Architect에 기존 역할 레지스트리를 전달하는 5개 물리행과
4개 회귀 사례다. 기존 guard·모델·readonly·검증 기준은 변경하지 않았음을
이전 동결 SHA의 정확한 역산으로 개발자와 독립 QA가 확인했다.

최종 실제 분석 f7b2a274는 Inspector/Architect/Reviewer 모두 exit0·별도 session,
Reviewer structured PASS/findings[]/unknowns[], 같은 generation의 reviewed 8문서
v8 게시를 확인했다. 동일 입력 incremental/full 및 dist/report.md만 생성한 full
요청은 unchanged이며 추가 model jobs 0이다. 이전 BLOCKED와 PM selector 실패는
previous_stage_results에 남겼다. PM 요약은 HTTP 원문 응답이라고 부르지 않는다.
기존 UI screenshot `autonomy-resumed-*.png`는 registry 수정 전 상태를 담은 이력이다.

## 보안·운영 경계와 다음 단계

분석은 실제 read-only sandbox다. 자동 개발의 예상 경로는 기존 workspace-write
안에서 지시문과 전후 snapshot으로 확인한다. 파일별 OS 사전 쓰기 차단은 지원하지
않으며 범위 위반은 BLOCKED 후 변경을 보존한다. 임의 정책 문장의 모든 의미를
해석할 수 없으므로 기존 명시 게이트와 승인 절차를 유지한다.

토큰은 CLI 관측값만 보고하고 금액은 미확인이다. CPU/디스크 hard quota, 필수
토큰/과금 hard cap과 원격 다중 사용자는 완료 기능이 아니다. 백업에는 DB의 프로젝트
환경변수가 포함될 수 있어 비밀값과 같은 수준으로 보호해야 한다. admin-token과
Codex 인증 파일은 별도다. [실행/백업 가이드](autonomy-runtime.md),
[EC2 문서 설계](ec2-plan.md)를 참고한다. EC2 접속·설치·배포·포트폴리오 변경은 없다.

Git 후보 위생 검사와 기능 인수는 별개다. 사용자 기존 Makefile 삭제와 next-env
변경을 보존했고 자동 stage/commit/push하지 않았다. 이번 범위는 검토·커밋 가능한
상태로 정리했다. 기존 WEB의 잔여 기능은 [기존 최종 보고](FINAL-REPORT.md)에
남아 있으며 이번 확장으로 완료 처리하지 않는다. 다음 단계는 사용자 별도 Git 지시,
미지원 자원 hard quota/원격 다중 사용자 등 후속 범위 선정이다.

검증 소유 서버는 최종 정상 종료했고 18765/13000 포트 해제를 확인했다.
fixture watch/use_models는 false, active jobs는 0이며 기존 서비스는 변경하지 않았다.
