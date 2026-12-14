# 계층형 오케스트레이션 검증 결과

이 문서는 첫 검증 기록이다. 후속 작업에서 격리된 복사본의 Native 종단 실행과 A/B/C/D 단일 파일럿을 확인했다. [후속 결과](hierarchy-local-followup.md)

최종 상태: **PARTIALLY_VERIFIED_NATIVE_BLOCKED**. 로컬 코드·회귀·실제 API/UI 범위는 PASS.
실제 Native 모델 단계와 4방식 모델 비교는 BLOCKED/NOT TESTED로 남는다.
검증 승인: 사용자 “계층형 오케스트레이션 검증 진행”, 후속 “재개”.
기준 Git `96575279ded22821e3a72bcc458ddb1c101f1a07`, 검증 시작 clean.
검증 중 3건을 1회 재작업으로 수정했다. 검증 세션에서는 commit/push하지 않았다.
후속 사용자 “깃허브 커밋 및 푸시” 지시로 수정·검증 기록의 게시를 별도 승인받았다.

## 실행 결과

| 대상 | 실제 결과 | 명령·증거 |
| --- | --- | --- |
| 초기 개발 대상 / 전체 회귀 | 62 PASS / 187 PASS, exit0 | hierarchy-backend-validation.md 및 hierarchy-backend-validation-summary.json |
| 라운드1 개발 대상 | **100 PASS**, exit0, pytest 2.58초 | hierarchy-backend-fix1-target.json/log. 기존 hierarchy/usage/comparison + 변경하지 않은 QA probe 포함 |
| 라운드1 개발 전체 | **218 PASS**, exit0, 69.33초 | hierarchy-backend-fix1-regression-host.json/log |
| 독립 QA 동일 공격적 probe | **8 PASS**, exit0, pytest 0.37초 | hierarchy-qa-fix1-probes.json/log. 최초 5 PASS / 3 FAIL도 보존 |
| 독립 QA 전체 + probe | **226 PASS**, exit0, pytest 70.04초 | hierarchy-qa-fix1-regression-host.json/log. 2개 pytest warning 보존. 승인·폴링 대기 포함 coordinator 시간과 테스트 실행 시간을 구분 |
| 프런트엔드 타입 검사 / 프로덕션 빌드 | 각각 PASS, exit0, 0.416초 / 7.761초 | hierarchy-frontend-typecheck/build.json/log. 제품 FE 소스 변경 없이 검증 harness만 수정 |
| 실제 브라우저 PROJECT_NATIVE | **11 checks PASS**, exit0, 6.774초 | hierarchy-frontend-native-ui-resume-2-results.json 및 screenshots |
| 실제 브라우저 MANUAL | **11 checks PASS**, exit0, 6.556초 | hierarchy-frontend-manual-ui-resume-2-results.json 및 screenshots |
| 실제 localhost API·프로세스 | PASS 범위 한정 | hierarchy-live-results.json. 인증401/Origin403/traversal403/version409/Reviewer422/중복409, 실제 test command exit0·로그와 프로젝트 분리 |
| 재시작 복구 | PASS 범위 한정 | 같은 live JSON recovery: 등록·모드·task·비교 plan 보존, 종료된 작업 replay0. 실제 active Native child crash를 검증한 것은 아님 |
| 수정 후 실제 HTTP | PASS | live JSON postfix: mode=[]는422, cancelled task sync는취소유지·complete false, 모델 job0. 실제 /api/openapi.json 저장 |
| 4arm fixture 준비 | **PASS_FIXTURE_PREPARATION** | hierarchy-fixture-observed.json. A/B/C/D 4개 독립 .git·프로젝트, SHA/소스/인수 oracle 동일·설정 모드 분리·원본 격리·모델 job0 |
| Native 복사본 CLI doctor | PASS, exit0 | source pin된 격리 복사본 scripts/orchestration/portfolio.py doctor. 원본 Portfolio CLI는 실행하지 않음 |
| 실제 Native 위임 시도 | **BLOCKED before job submission**, exit1 | hierarchy-native-observed.json. 기존 ChatGPT 인증 확인 후 최대1 current-stage/120초/no fallback 계획. host observer UNKNOWN으로409, native job0·모델 실행 전 차단 |
| 정리 | **PASS_CLEANUP**, exit0 | hierarchy-cleanup-observed.json. 두 DB 등록8개, active jobs0, 실행권한 회수·watch/models OFF, 19765/14000 포트 반환, 관측 가능한 fixture process0 |

로그와 JSON은 모두 `docs/evidence/`에 있다. 개발자 보고는
[hierarchy-backend-validation.md](hierarchy-backend-validation.md),
[hierarchy-frontend-validation.md](hierarchy-frontend-validation.md), 독립 판정은
[hierarchy-qa.md](hierarchy-qa.md)를 따른다. 실제 소스/로그 hash와 process exit는 각 메타에 있다.
공유 환경의 AnyIO/브라우저 sandbox 차단은 BLOCKED로 보존하고 승인된 host 실행으로 재검증했다.

## 결함과 수정

독립 검수는 기존 전체 회귀 통과 후에도 다음 결함을 재현했다. QA가 구현을 수정하지 않고
backend_developer에게 반환했고, PM이 승인한 **재작업 라운드1/최대2**에서 수정·재검수했다.

| 결함 | 최초 | 수정·확인 |
| --- | --- | --- |
| HIER-QA-01 설정 세대 변경 후 이전 native 완료 승격 | High / FAIL | task/current config version·mode·계약·부모/자식 결합을 대조. stale 결과는 complete=false, 부모도 강등. 동일 세대의 유효 완료는 보존 |
| HIER-QA-02 취소 task가 sync 후 완료로 부활 | High / FAIL | 명시 취소 표식과 terminal cancellation 보존, resume/반복 sync로 완료 재획득 차단. 부모 상태도 즉시 재확인 |
| HIER-QA-03 잘못된 mode=[]가 TypeError | Medium / FAIL | 관련 입력 타입을 set membership 전에 검증. 서비스 및 실제 HTTP에서422 확인 |

제품 변경은 `backend/hierarchy.py`, `backend/adapters.py`, 자체 회귀는
`tests/test_hierarchy.py`, `tests/test_backend.py`다. 요구사항이나 QA assertion을 완화하지 않았다.
최종 동결 hash:

- hierarchy.py: `5d0a1cf74ed8a3ae9929b8abb0d4918eb79bd557c2d8762c13eccb3033700bdd`
- adapters.py: `62c4adb7799851fc79693421f55dd3e5e4a034c4b002dd142e56b381807db7ac`

부수 검증 코드 변경: `frontend/verification/hierarchy_ui.py`는 counted h1/implicit label에
맞는 실제 semantic selector와 filter/export/offline 증거를 보강했다. 최초 selector timeout과
screenshots를 삭제하지 않았다. HTTP harness는 정상 접수202를 허용하고 이미 제출된 작업을
재접수하지 않고 조회해 이어갔다. `.gitkeep`을 seed에 추가해 Native가 생성하는 metadata의
정확한 파일 경로를 Git에서 관측하게 했다. 애매한 untracked directory 허용으로 정책을 낮추지 않았다.
검증 서버 lifetime·TIME_WAIT·cleanup helpers는 자기 소유의 임시 backend만 관리한다.

## Native 차단과 미검증

실제 Portfolio는 `feat/autonomous-ax-m1` / `1b163d8e774c92cbd39a1bc7fba66efe8543c81b`
기준 읽기 전용으로 취급했다. CLI·policy·role TOML은 disposable fixture로 읽기 복사했다.
원본 config/auth/AGENTS·Git history는 복사하지 않았고 fixture 전용 정책/인수 코드를 사용했다.
원본에는 다른 세션의 미커밋 작업이 있어 source SHA만으로 유휴 상태를 추정하지 않았다.

격리 Native 호출은 constructor-only exact task/config/contract grant와 기존 ChatGPT 인증을 사용하도록
준비했다. paid API 키를 전달하거나 모델·fallback·global auth·원본 정책을 바꾸지 않았다.
그러나 같은 사용자 프로세스 3개의 cwd를 host observer가 확인할 수 없어 `UNKNOWN`을 반환했다.
Hierarchy는 권한 검사에서409로 멈췄다. Native task init/run job은 제출되지 않았고 source도 같았다.
이는 **실제 모델 호환성·사용량·workflow 완료 PASS가 아니라 실행 차단 동작을 관측한 결과**다.

확인 불가능한 프로세스를 이름만으로 안전하다고 간주하거나 observer를 항상 CLEAR로 바꾸지 않았다.
실행 권한은 회수했고 안전 정책을 유지했다. 후속 인수를 위해서는 프로세스/파일 소유권을 증명할
수 있는 격리 UID/컨테이너 또는 동등한 host 관측·공유 lease 계약이 필요하다. 실제 환경의 권한
상승·서버 설정 변경은 이번에 하지 않았다.

남은 항목:

- Native 실제 model current-stage, 독립 Reviewer session 실호출, native PM result/next 완료 연동.
- 실제 active Native child 강제 종료·권한 철회·resume의 종단 동작. 오프라인 회귀는 별도로 통과.
- A/B/C/D 실제 모델 비교·동등 품질 evaluator의 실제 근거. fixture 준비 PASS와 실행 PASS는 다르다.
- 실제 토큰/비용/호출수/절감률/성능 개선율. 보고된 측정이 없어 null/UNKNOWN을 유지한다.
- 전체 접근성·스크린리더·AA 대비·실기기·모든 브라우저/테마 저장 흐름.
- 원격/EC2·운영·다중 사용자 검증. 실제 배포·운영 DB·원격 Git은 변경하지 않았다.

## 다음 세션

1. STATE/project와 본 보고, QA 최종판정·source hashes를 읽는다. 통과한226 회귀와 UI를 이유 없이
   반복하지 않는다. 새 코드/정책/실행 조건이 바뀐 범위만 재검증한다.
2. Native의 프로세스 소유권 UNKNOWN을 해결할 구체적인 격리 방안을 준비·승인한다.
   현재 기록된 차단 작업을 모르고 재제출하지 않는다. private DB/체크포인트/evidence를 먼저 확인한다.
3. 그 조건에서 native current-stage 1회 → 실제 status/usage/evidence 수집 → 필수 독립검수·native PM
   완료 계약을 검증한다. 지원하지 않는 native cancel/full-auto result-next를 가정하지 않는다.
4. 4arm은 source/인수/관측 모델·effort·컨텍스트·cache·환경·품질을 통제한 뒤 별도 실행한다.
   조건이 다르거나 필수 테스트·검수가 미완이면 절감률을 발표하지 않는다.

현재 로컬 검증/수정은 완료했고 Native 필수 종단 검증은 차단 상태다. GitHub에 게시된9657527과
이번 검증·수정 작업 트리는 다르다. 후속 명시 승인에 따라 이 스냅샷을 커밋·푸시하며
Native 차단이나 미검증 범위를 완료로 변경하지 않는다.
