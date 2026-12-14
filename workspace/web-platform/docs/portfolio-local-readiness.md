# Portfolio 로컬 실사용 준비 검수

Portfolio 원본 `/home/sw/DevSpace/portfolio`를 기본 로컬 등록부에 등록했다. 앱 ID는 `056df367-4ffd-4e21-85da-535dc35113a9`다. 브랜치는 `feat/autonomous-ax-m1`, 검수 당시 HEAD는 `e18bb3b`였다. 모델과 감시를 껐으며 편집·실행·터미널·Git 변경·배포 권한은 기본값으로 모두 비활성이다.

등록부, Overview, 파일 목록, 읽기 전용 파일, Git, 역할, 메트릭은 인증된 실제 ASGI 경로에서 조회했다. 백엔드 잠금을 잡고 스케줄러를 시작하지 않은 상태로 검수했다. 최초 요청은 앱 행 저장 후 종료했으며 행을 조회해 이어갔다. 동일 프로젝트를 재등록하지 않았다. 원본 HEAD, 작업 트리 상태 지문과 검수 대상 파일 해시가 전후 일치했다. [실행 증거](evidence/portfolio-local-intake.json)

| 기능 | 결과 | 실제 근거 |
| --- | --- | --- |
| 로컬 등록과 읽기 전용 작업공간 | PASS | 기본 SQLite 등록부 저장, Overview·파일·Git 확인 |
| Portfolio Adapter·역할 탐지 | PASS | `portfolio-cli-v1`과 역할 항목 18개 관측, PROJECT_NATIVE 추천. 적용 모드는 STUDIO_MANAGED |
| 자동 인수와 소스 지문 | BLOCKED | HTTP 422, 스냅샷 미완성, 생성 문서 0개. 파일당 20MiB·합계 100MiB인 한도 안에 포함되는 `backend/build`·`tmp`의 대형 JAR 관측 |
| Studio AI 쓰기 | BLOCKED | HTTP 409, Git 미추적 변경 1건. 외부 Codex 세션 소유권도 UNKNOWN |
| Native 실행 | BLOCKED | 일반 로컬 서버에는 검증용 프로세스 관측과 Native 실행 승인이 연결돼 있지 않다 |
| 테스트·관리형 프리뷰 | BLOCKED | 실행 권한 검사 HTTP 403. 루트 기준 감지에서 하위 Next.js·Spring Boot 명령/포트를 찾지 못했다 |
| Portfolio 브라우저·전체 서비스 실행 | NOT TESTED | 이 검수는 API와 저장 상태에 한정했다 |

현재는 소스·Git·역할을 읽는 작업공간으로 쓸 수 있다. 다음 과정은 실행 가능한 소스와 생성물을 경로별로 구분하는 설정, 프런트엔드·백엔드 하위 경로와 격리 DB·Redis·포트를 지정하는 프로필, 전용 실행 환경의 소유권 관측 순서다. 생성물 제외 후 소스 지문과 8종 문서를 확인하고, 읽기 전용 Native 단계와 로컬 프리뷰부터 연결한다. 원격 운영은 추후 과제로 유지한다.
