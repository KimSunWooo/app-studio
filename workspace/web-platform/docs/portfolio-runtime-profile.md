# Portfolio 로컬 검증 실행 프로필

기준 Portfolio `feat/autonomous-ax-m1`의 `6fe9b3e`. 실행할 프로젝트 루트는 App Studio 등록 대상의 독립 Git 복사본이다. `verify` 프로필과 기존 `compose.verify.yml`, `current-schema.sql`, Gradle Wrapper 및 npm 스크립트를 사용한다.

| 모듈 | 작업 디렉터리 | 로컬 포트 | 실행 및 검증 |
| --- | --- | ---: | --- |
| MySQL | App Studio `data/portfolio-intake-infra` | `127.0.0.1:13307` | `studio-portfolio-intake-mysql`, 검증 전용 `portfolio_verify`, MySQL 8.4 |
| Redis | 같은 Compose 프로젝트 | `127.0.0.1:16380` | `studio-portfolio-intake-redis`, Redis 7 Alpine |
| Spring Boot | 복사본 `backend/` | `127.0.0.1:18081` | Java 21, `./gradlew bootJar --offline --no-daemon`, 생성한 JAR을 `verify` 환경으로 실행 |
| Next.js | 복사본 `frontend/` | `127.0.0.1:13001` | `npm run dev -- --hostname 127.0.0.1 --port 13001`, `npm test`, `npm run typecheck`, `npm run build` |

## 생성한 검증 인프라

기존 Compose를 `docker compose --env-file /dev/null -f compose.verify.yml config --format json`으로 해석했다. 같은 서비스 이미지로 별도 Compose 프로젝트를 만들고 컨테이너 이름, 호스트 포트, 로컬 DB 자격과 수명을 분리했다. MySQL과 Redis 모두 임시 저장소를 사용한다. MySQL에는 빈 검증 DB와 해당 DB만 접근하는 앱 계정을 지정했다. Redis는 이 검증 환경에서 스냅샷과 AOF를 끈다. 두 이미지 모두 로컬에 있어 pull 없이 기동했다. 기존 `portfolio-verify-mysql`은 `127.0.0.1:3307`에서 별도로 관측됐다.

App Studio 저장소 루트에서 실행하는 명령이다.

```sh
docker compose --env-file /dev/null -p studio-portfolio-intake \
  -f workspace/web-platform/data/portfolio-intake-infra/compose.json up -d --pull never --no-build

docker compose --env-file /dev/null -p studio-portfolio-intake \
  -f workspace/web-platform/data/portfolio-intake-infra/compose.json ps
```

`compose.json`과 `backend.env`는 기존 런타임 무시 경로 안의 0600 로컬 파일이다. 종료 시 이 프로필의 `compose down`만 사용한다. `down` 이후 다시 올리면 빈 검증 DB가 만들어지고 Spring Boot 시작 시 기존 Flyway가 설치한다.

최초 환경에서는 `current-schema.sql`을 사전 적용해 18개 테이블이 있었고, Spring Boot 첫 기동은 V1이 `cart_sync_requests`를 다시 만들려 하면서 SQL State `42S01`, 오류 `1050`으로 실패했다. 첫 Flyway 이력의 baseline `0`은 성공했고 V1은 실패했다. 기존 `V4__CreateCurrentSchemaWhenEmpty`가 V1 이후에 같은 DDL을 실행하므로 사전 적용용 마운트를 제거했다. 이 검증 전용 MySQL의 tmpfs만 다음 명령으로 재생성했고 동일한 검증 앱 계정으로 `portfolio_verify`에 테이블 0개를 확인했다. 실패 로그는 `data/portfolio-intake-infra/spring-verify-initial-failed.log`에 보관했다. 기존 `verify` 프로필과 Flyway 마이그레이션은 유지했다.

```sh
docker compose --env-file /dev/null -p studio-portfolio-intake \
  -f workspace/web-platform/data/portfolio-intake-infra/compose.json \
  up -d --pull never --no-build --no-deps --force-recreate verify-mysql
```

Compose 최초 및 다시 생성한 기동 exit 0, 검증용 앱 계정의 MySQL TCP 읽기 조회 exit 0, Redis `PING`의 `PONG` 및 exit 0을 관측했다. 복구 후 실제 Spring Boot 시작 로그에서 14개 Flyway 마이그레이션이 적용되고 v14에 도달했다. 별도 MySQL 읽기 쿼리에서 14행, 실패 0행, 최대 버전 14를 재확인했다. 컨테이너 이름·포트·종료코드 정리는 근거에 있다. [인프라 검증 결과](evidence/portfolio-runtime-compose.json)

## 실행 설정과 App Studio에서의 연결

- 백엔드의 `backend.env`는 `SPRING_PROFILES_ACTIVE=verify`, 루프백 DB·Redis, 포트 `18081`, 프런트 `13001` CORS 및 `APP_AX_ENABLED=false`를 제공한다. `KEY=value`로 한 줄씩 파싱하고 필요한 키만 전달한다. JDBC URL에 쉘 메타문자가 있어 파일을 직접 실행하지 않는다. `java -jar`에는 이 복사본에서 빌드한 JAR을 사용한다. 검증 헬스체크는 `GET http://127.0.0.1:18081/api/products`로 시작한다. 제품 테스트와 실제 연결 여부는 빌드·서버 관측 결과로 따로 기록한다.
- 프런트 실행과 production build 모두 `NEXT_PUBLIC_API_URL`과 `INTERNAL_API_URL`을 `http://127.0.0.1:18081`로 지정한다. 이 값은 브라우저 API와 서버 측 요청의 기본 주소가 일치하는지 검증하기 위한 것이다. `NODE_ENV`는 기존 Next 스크립트에서 설정한다.
- 등록 루트에서 프런트를 App Studio Preview로 띄울 때는 `dev_command=["npm","--prefix","frontend","run","dev","--","--hostname","{host}","--port","{port}"]`, `port=13001`을 사용한다. 앱이 별도 로컬 프로세스를 관리하면 `preview_url=http://127.0.0.1:13001`로 연결할 수 있다. 한 프로젝트에서 현재 managed Preview는 한 프로세스를 소유하므로 백엔드와 인프라는 전용 로컬 실행기로 관리한다.
- 테스트 argv 후보는 프런트 `['npm','--prefix','frontend','test']`, 백엔드 `['./backend/gradlew','-p','backend','test','--offline','--no-daemon','--tests','<승인 작업의 테스트 클래스>']`다. Docker/Testcontainers 의존 테스트는 별도 개발 검증 경로로 구분한다. App Studio 기본 sandbox는 일반 호스트의 Gradle 캐시와 Docker socket을 노출하지 않는다. 기존 권한을 완화하기 전에 전용 실행 경로를 사용한다.
- `PROJECT_NATIVE`의 계층형 작업은 일반 Runner의 테스트·빌드 제출도 차단한다. 실제 변경 검증은 Native 작업의 개발·독립 검수 사이에서 기존 격리 검증 명령을 실행하고, 명령·종료코드·근거를 Native PM 결과에 반영한 뒤 Studio 상태를 동기화한다. 프로젝트 모드 변경으로 이 소유권 계약을 피해 가지 않는다.

원본 Portfolio의 실행 중인 작업이나 기존 DB·Redis를 건드리지 않았다. 여기에서 확인한 것은 새 로컬 인프라의 설정·기동·초기 접근이다. 앱 빌드·브라우저·App Studio API·실제 Native 수행은 각 실증 산출물에서 판정한다.
