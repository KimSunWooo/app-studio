# Portfolio 실사용 인수 결과

2026-12-14, App Studio `main`의 `40d7bf0`과 Portfolio `feat/autonomous-ax-m1`의 `6fe9b3e`를 기준으로 검증했다. 사용자의 `+승인`은 격리 복사본에서 `/shop` 검색어와 카테고리의 URL 저장·복원을 구현하고 테스트·검수하는 범위에 적용했다. 승인 파일은 `frontend/src/app/shop/page.tsx`와 `frontend/e2e/product-network.spec.ts` 두 개다.

| 항목 | 판정 | 근거 |
| --- | --- | --- |
| Portfolio 인수 | PASS | 원본 읽기 접근에서 스냅샷 파일·용량 제한 HTTP 422를 재현했다. 추적 소스와 정책·테스트를 포함한 독립 Git 복사본을 등록해 8종 문서와 소스 지문을 얻었다. 모델 분석은 `awaiting_permission`이다. |
| 멀티모듈 개발 환경 | PASS | 격리 MySQL·Redis 및 Spring Boot Flyway 14개 적용, 상품 API HTTP 200, App Studio 관리형 Next.js Preview 시작·중지·재시작. 갤러리에서 전용 워크스페이스로 이동하고 Chromium iframe 및 파일·Git·Native 어댑터 조회를 확인했다. 문서의 실행기로 격리 Spring을 재기동한 뒤 상품 E2E를 재실행해 1건 통과했다. |
| App Studio 기본 Java Runner | BLOCKED | Gradle의 열린 파일 한도에서 테스트·빌드가 종료됐다. 동일 격리 코드의 별도 오프라인 Gradle 실행에서 `ProductListCacheTest` 5건 및 JAR 빌드 통과, 종료 코드 0. |
| 승인된 소스 변경 및 테스트 | PASS | Native Inspector 완료, Developer가 승인된 두 파일만 수정했다. TypeScript, Node 테스트 단위 6건, 실제 API를 사용하는 Chromium E2E 1건, `git diff --check`가 모두 종료 코드 0이었다. |
| 원래 계층형 개발 작업 | BLOCKED | Portfolio CLI의 120초 제한에서 Developer가 124로 종료됐으며 종료 이벤트가 불완전했다. CLI는 `BLOCKED` 상태의 결과 전환을 거부했다. Studio로 동기화한 상위·하위 상태는 `NEEDS_REVIEW`, Native 상태는 `BLOCKED`다. |
| 수정된 코드의 독립 검수 | PASS | 다른 격리 복사본에서 같은 기준 SHA와 변경 파일 해시를 사용했다. Portfolio의 `review` 워크플로와 별도 읽기 전용 Reviewer가 실제 테스트 증거 및 코드를 검수했다. 검수 워크플로 자체는 결과 기록 후 `COMPLETED`다. |
| 수동 편집 및 연속 개발 | 제한 | 읽기 전용 소스 확인과 승인된 Native 변경을 검증했다. 일반 사용자 등록의 수동 편집, 무인 Native 개발·검수 성공, 실제 실행 중 사용자 취소 및 재개는 미검증이다. |

소스 스냅샷 한도나 민감 경로 정책은 유지했다. 원본에 혼재했던 빌드 결과물, JAR, `node_modules`, 캐시 및 임시 파일은 독립 Git 복사본의 인수 시점에 들어오지 않았다. 검증 Gradle 캐시와 산출물은 복사본의 비공개 `data`에, Next 생성물은 기존 무시 경로에 둔다. 연결된 worktree는 기존 Git 경계 검증에서 지원되지 않아 독립 Git 복사본을 선택했다. 원본이나 다른 프로젝트에 변경을 적용할 수 있는 권한은 부여하지 않았다.

App Studio 내부 원래 작업의 사용량은 Inspector 96,039토큰이 확인됐고, 제한으로 종료된 Developer 사용량은 미확인이다. 별도 Reviewer는 입력 41,938토큰과 출력 771토큰을 보고했고, 캐시 입력 18,952토큰은 입력에 포함된다. 비용과 절감 효과는 미확인이다. [인수](evidence/portfolio-isolated-intake.json) · [런타임](evidence/portfolio-runtime-compose.json) · [브라우저](evidence/portfolio-runtime-browser.json) · [소스 및 검수](evidence/portfolio-shop-native-review.json)

## 사용 순서

1. App Studio 로컬 서버의 갤러리에서 **Portfolio — 격리 개발**을 연다. 기본 App Studio UI는 `http://127.0.0.1:3000`으로 실행 중이다. 다시 실행할 때는 `workspace/web-platform`에서 `python3 run.py --production`을 사용한다.
2. **Code**에서 승인된 변경의 소스를, **Git**에서 기준 브랜치와 차이를 확인할 수 있다. 기본 등록에는 Preview 실행 권한만 있다.
3. 인프라가 중지되어 있으면 로컬 설정과 기존 Compose를 [실행 프로필](portfolio-runtime-profile.md)에 따라 기동한다. 오프라인으로 만든 Gradle JAR과 전용 `backend.env`를 준비한 뒤 같은 디렉터리에서 `.venv/bin/python verification/portfolio_verify_backend.py`로 Spring Boot를 기동한다. 외부 DB·Redis 및 AI API는 이 실행 환경에서 사용하지 않는다.
4. 해당 등록의 **Preview**에서 Next.js를 시작하거나 중지한다. 실제 API는 루프백 `18081`을 사용한다. 별도 탭과 App Studio 내부 iframe을 확인했다. Next를 끄더라도 검증용 Spring과 Compose는 별도로 종료해야 한다.
5. 새 Native 변경은 승인된 작업과 깨끗한 소스 기준을 확보한 뒤 격리 실행한다. 이번 등록은 Preview 용도이며 별도 PID·마운트 격리에서 수행한 Native 작업의 상태와 근거는 검증 데이터에 보존했다. 기존 원본 등록은 읽기 전용이다.

## 다음 세션

차단된 Native 실행은 중단 기록과 수정 파일을 보존했다. `review` 재실행은 상태만 동기화하고 차단을 보고한다. 두 번째 독립 검수는 이미 끝났으므로 재실행할 필요가 없다. Portfolio Native CLI에서 시간 제한 후 소스를 보존한 상태로 재개할 수 있는 지원 경로를 확인한 뒤 원래 상위 작업의 완료를 다시 검증한다. 정책 변경이 필요하면 별도 Portfolio 변경으로 범위를 정한다. 승인되지 않은 Git 작업과 운영 서비스 변경은 발생하지 않았다.

사용자 응답과 입력 변경은 [독립 QA](portfolio-response-qa.md) 및 [실제 Codex와 재시작 결과](portfolio-response-live.md)에 기록했다. 격리 빌드에서 검증한 뒤 사용자 지시에 따라 로컬 App Studio에 반영했다. [로컬 재시작 검증](job-history.md)
