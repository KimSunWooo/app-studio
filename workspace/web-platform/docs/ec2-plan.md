# EC2 확장 조건 — 문서 설계만

현재 단계에서 EC2 접속, 설치, 리소스 생성, 보안 그룹/운영 설정 변경, 배포는
실행하지 않는다. 기존 포트폴리오 운영 서비스와 인스턴스·포트·디스크·사용자·DB를
공유하지 않는 별도 환경을 우선한다. 실제 실행은 대상/비용/권한을 구체화한 후
사용자의 별도 승인이 필요하다.

## 네트워크와 인증

App Studio frontend/backend는 서버에서도 127.0.0.1만 사용한다. 3000/8765 또는
설정 포트를 public ingress에 추가하지 않는다. SSH 터널이나 SSM port forwarding을
통해 로컬 브라우저를 연결한다. SSH는 제한된 source에서만 허용하며, SSM은 대상의
IAM·SSM Agent·네트워크 경로를 먼저 검증한다. SSM은 IAM으로 세션 접근을 통제하고
관리형 인스턴스로 연결하는 방식이다.
[AWS Session Manager](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager.html),
[세션·port forwarding 전제](https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager-working-with-sessions-start.html).

터널의 로컬 frontend 포트와 backend origin 설정을 일치시켜야 한다. 기존 cookie,
Host/Origin, WebSocket 인증 검증을 제거하거나 wildcard CORS로 해결하지 않는다.
다중 사용자 인터넷 공개는 별도 인증·TLS·사용자별 권한·프로세스 격리 설계와 QA가
필요하므로 이 범위에서 완료했다고 주장하지 않는다. 보안 그룹은 필요한 연결만
허용하도록 별도로 설계한다.
[AWS 보안 그룹 가이드](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/creating-security-group.html).

## 실행과 데이터

전용 unprivileged OS 사용자, 전용 코드 checkout/venv/node_modules, 전용 private
데이터 볼륨을 사용한다. Python/Node/Git/bubblewrap/Codex의 로컬 검증 버전과
서버 호환성을 확인한다. Codex는 서버 사용자의 정상적인 별도 인증 절차를 거친다.
로컬 인증 디렉터리를 웹 UI나 Git으로 복사하지 않는다. 모델/라우터 전역 설정을
변경하지 않으며 role/model 상속을 유지한다.

승인 후 구현할 systemd 서비스는 `User=<dedicated-user>`, private WorkingDirectory,
설정된 STUDIO_DATA_DIR·포트, `Restart=on-failure`, `KillMode=control-group`을 사용한다.
단일 backend worker만 실행한다. cgroup의 CPUQuota/MemoryMax/TasksMax와 디스크 용량
관리는 호스트별 검증 후 정한다. bubblewrap namespace와 충돌하는 hardening 옵션을
그대로 복사하지 않고 실제 프로젝트 테스트를 통과시킨다. systemd 유닛은 아직
설치하거나 enable하지 않았다. 프로젝트별 CPU/디스크 hard quota와 서버 전체
service cap은 구분한다.

SQLite WAL은 한 호스트의 로컬 파일시스템을 사용한다. 네트워크 공유 DB나 여러
인스턴스 동시 writer는 도입하지 않는다. private 온라인 백업, 암호화된 별도 보관,
offline restore 연습, 소스/Git 백업을 조합한다. admin-token/Codex 인증 파일은 DB
백업과 분리한다. DB 백업에는 프로젝트 환경변수가 포함되므로 비밀값이 들어 있는
경우 암호화된 보관·접근 통제를 동일하게 적용한다.
디스크·메모리·로그 보존량·작업 큐를 계측한 후 용량을 선택한다. 인스턴스 사양이나
비용은 측정/견적 없이 확정하지 않는다.

## 실제 배포 전 수용 조건

- 기존 포트폴리오에 대한 변경 0, 별도 자원/주소/로그/DB 확인.
- 터널 경유 UI·SSE·WebSocket·Codex 인증·sandbox 테스트 PASS.
- 기존 프로젝트 read-only 등록·Git 경계·두 프로젝트 격리 PASS.
- 제한된 자동 개발의 실제 변경·테스트·별도 review·중단/재시작 PASS.
- 백업/복원·프로세스 정리·hard resource cap 검증 PASS.
- 정확한 비용·계정·IAM·보안 그룹·rollback 절차에 대한 별도 승인.

이 문서는 실행 결과가 아니다. EC2 실제 연결/배포/운영 검증 상태는 NOT TESTED이다.
