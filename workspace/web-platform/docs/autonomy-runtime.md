# 로컬 실행·복구·백업

기본 주소는 기존과 같이 frontend 3000 / backend 8765, 바인딩은 항상
127.0.0.1이다. 원격 listen 옵션은 제공하지 않는다. Git 원본 위치는 등록된
실제 경로를 유지하며 데이터 디렉터리는 SQLite·세션·로그 등 제어 상태만 저장한다.

```bash
python3 run.py --check --backend-port 18765 --frontend-port 13000
python3 run.py --backend-port 18765 --frontend-port 13000 \
  --data-dir "$PWD/data/autonomy-verification"
```

검증 주소는 http://127.0.0.1:13000/apps 이다. 실제 사용 DB와 섞지 않는다.
`--production`은 기존 frontend production build를 사용한다. 런타임 API 프록시는
서버 환경의 loopback API 주소를 사용하므로 배포 빌드마다 포트를 고정하지 않는다.
환경변수 `STUDIO_BACKEND_PORT`, `STUDIO_FRONTEND_PORT`, `STUDIO_DATA_DIR`도 지원하며
CLI 값이 우선한다. 포트는 1024–65535, 두 서버는 서로 다른 포트를 사용한다.

launcher는 지정 포트가 사용 중이면 실패하고 기존 서비스를 건드리지 않는다.
자신이 생성한 process group만 종료한다. 포트 가용성 확인과 실제 bind 사이의
경합은 피할 수 없으므로 한 서버의 시작 실패 시 다른 자식도 정리한다.
backend의 데이터 디렉터리 lease는 한 DB에 여러 backend 실행을 차단한다.
브라우저 종료는 작업 취소가 아니다. 서버 재시작 시 기존 runner의 중단 작업
복구와 자율 실행 체크포인트를 이용하며, 중단된 코드 변경을 임의로 재실행하지 않는다.

## SQLite 백업 및 복원

DB 본체만 복사하면 WAL의 커밋을 놓칠 수 있다. `maintenance.py`는 실행 중에도
SQLite online backup API로 일관된 스냅샷을 만들고 integrity/foreign-key 검사를
실행한다. [SQLite 공식 설명](https://sqlite.org/backup.html).
백업 디렉터리는 0700, DB 스냅샷은 0600이다. 파일/디렉터리 symlink와 hardlinked
DB는 거절한다. 신뢰하는 운영자가 생성한 백업만 사용한다.

```bash
python3 maintenance.py --data-dir "$PWD/data" backup
# 먼저 해당 data-dir을 사용하는 backend를 정상 종료한다.
python3 maintenance.py --data-dir "$PWD/data" restore \
  "$PWD/data/backups/studio-<timestamp>.sqlite3" --confirm-restore
```

복원은 backend와 같은 exclusive lease를 획득해야 하며 실행 중이면 차단된다.
이전 DB 백업을 남기고, WAL checkpoint·새 DB 검사를 거쳐 원자적으로 교체한다.
복원된 브라우저 세션은 삭제하므로 다시 로그인해야 한다. 대상의 admin-token은
그대로 유지한다. admin-token 파일, Codex 인증 파일, 프로젝트 소스, 썸네일은 DB 백업에 포함하지
않는다. DB에 기록된 경로의 원본 파일은 별도의 Git/소스 백업으로 관리해야 한다.
백업에 들어 있는 경로가 다른 서버에도 존재하는지 확인하고 권한을 재검토한다.
백업에는 내부 분석/작업 기록과 DB에 저장한 프로젝트 환경변수가 들어 있다.
환경변수에 비밀값을 넣었다면 백업도 같은 민감도로 취급한다. Git 등록이나 공개
업로드를 금하며, 외부 보관 시 별도의 암호화·접근 통제를 적용해야 한다.

권장 운영 절차는 일별 백업과 변경 전 백업, 별도 암호화 저장소의 보존 정책,
격리 데이터 디렉터리에서 주기적 복원 연습이다. 이 일정이나 외부 저장소는 자동
설정하지 않았다. 전원 장애 복구·대용량 장시간 부하·외부 백업 서비스는 미검증이다.

## 자원 제한의 범위

기존 runner의 동시 작업 수·프로젝트 잠금·프로세스 수·메모리 감시·실행시간 제한을
재사용한다. 자율 진행은 추가로 작업 수·총 시간·재작업 수를 제한한다. 토큰/과금
정보를 확인할 수 없다면 hard budget을 만족했다고 표시하지 않는다. 프로젝트별
CPU/디스크의 OS hard quota는 별도 cgroup/volume 설계가 필요하며 현행 기능과
혼동하지 않는다. 실제 구현 여부는 autonomy-backend/QA 보고서를 따른다.

검증용 서버는 별도 포트/DB/테스트 소스를 사용하고 끝날 때 소유 process만 종료한다.
서버 프로세스·테스트 자식·리스닝 포트가 남지 않았는지 실측 확인한다.
