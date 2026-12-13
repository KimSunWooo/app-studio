# App Studio Web

기존 App Studio CLI 위에서 실행되는 로컬 웹 제어 계층입니다. 기존 CLI와 9개
에이전트 역할은 그대로 읽고, Codex CLI를 실제 서브프로세스로 실행합니다.
프로젝트별 SQLite 작업 이력과 프로세스는 브라우저 수명과 분리됩니다.

## 설치

Python 3.12+, Node.js 20.9+, Git, 설치·인증된 Codex CLI가 필요합니다.
프로젝트 명령 격리는 Linux bubblewrap을 사용하며 지원 여부는 실행 시 확인합니다.
Python 및 npm 의존성은 프로젝트 내부에 설치합니다. 새 유료 API는 없습니다.

```bash
cd /home/sw/DevSpace/app-studio/workspace/web-platform
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
cd frontend
npm ci --ignore-scripts
cd ..
PLAYWRIGHT_BROWSERS_PATH="$PWD/data/browsers" .venv/bin/python -m playwright install chromium
python3 run.py --check
python3 run.py
```

브라우저에서 http://127.0.0.1:3000/apps 를 엽니다. 최초 실행 시 `data/admin-token`
파일에 생성되는 로컬 로그인 비밀값을 로그인 창에 입력합니다. 토큰은 Git이나
메신저에 올리지 않습니다. 서버는 토큰 값을 콘솔에 출력하지 않습니다.

```bash
# 본인의 로컬 터미널에서만 확인
cat data/admin-token
```

운영 모드도 localhost 전용입니다. 외부 배포를 실행하지 않습니다.

```bash
cd frontend
npm run build
cd ..
python3 run.py --production
```

기존 서비스가 사용하는 3000/8765 포트를 강제로 종료하지 않습니다. 충돌이 있으면
실행을 멈추므로 해당 서비스를 유지한 상태에서 설정을 조정해야 합니다.
`--backend-port 18765 --frontend-port 13000 --data-dir "$PWD/data/autonomy-verification"`
옵션으로 포트와 데이터 경로를 분리할 수 있습니다. 상세 실행·백업·복원은
`docs/autonomy-runtime.md`, EC2 문서 설계는 `docs/ec2-plan.md`를 참고하세요.
종료는 실행한 터미널에서 Ctrl+C. 재시작 시 등록·이력은 보존하고, 중단된 작업을
완료나 실행 중으로 오인하지 않도록 복구합니다.

## 사용 흐름

1. 갤러리에서 로컬 프로젝트 경로를 등록하거나 신규 프로젝트를 생성합니다.
2. 분석된 스택·Git·명령과 미확인 정보를 확인합니다. 등록은 원본을 수정하지 않습니다.
3. Settings에서 필요한 명령을 argv JSON 배열로 설정하고 실행·편집 권한을 승인합니다.
4. Develop에서 실제 역할과 작업을 선택합니다. 테스트 결과는 Tests, 변경은 Code/Git,
   로그는 Logs에서 확인합니다. 브라우저를 닫아도 백엔드 실행은 유지됩니다.
5. Preview에서 관리형 개발 서버를 실행하고 실제 화면을 캡처합니다.
6. 배포는 격리된 local 어댑터 범위에서 검증 후 개별 승인합니다. 지원하지 않는
   원격/운영 환경은 차단 상태로 표시합니다.

터미널과 프로젝트 명령은 높은 권한의 기능입니다. 기본 sandbox 정책을 사용하고,
trusted 모드의 한계는 `docs/security.md`를 확인합니다. 외부 네트워크에 이 서버를
노출하지 마세요. `.env`, 인증 파일, 비밀 키는 파일 API로 열거나 검색하지 않습니다.

## 자동 인수와 로드맵 개발

신규·기등록 프로젝트 모두 Overview에서 내부 분석 문서와 기준 커밋을 조회합니다.
최초 정적 수집은 모델을 호출하지 않습니다. 원본 문서를 바꾸지 않고 App Studio
DB에 8개 문서를 버전별로 보관하며, 문서 체크와 검증된 구현 상태를 구분합니다.

1. Settings에서 AI 권한과 읽기 전용 모델 분석 동의를 별도로 확인합니다.
2. Overview의 모델 분석은 Inspector → Architect → 별도 Reviewer를 실행합니다.
   읽기 전용 분석의 성공은 제품 출시 승인이나 테스트 통과가 아닙니다.
3. 제안된 로드맵을 검토·편집하고 작업·허용 경로·수용 기준·선행 조건을 확인합니다.
   자동 개발에는 AI·명령 실행·파일 편집 권한과 고정 계획 버전의 별도 승인이 필요합니다.
4. 작업 수·전체 시간·재작업 한도 안에서 개발 → 실제 테스트 → 별도 검수를 진행합니다.
   미지원 토큰·금액 hard cap을 지정하면 차단하며 비용을 임의로 계산하지 않습니다.
5. 일시정지는 현재 작업 뒤 멈추고, 중지는 관리 중인 작업을 취소합니다. 재시작이나
   외부 수정으로 기준이 바뀌면 체크포인트를 확인하고 새 분석·계획 승인을 진행합니다.

프로젝트 자체 에이전트가 있으면 기존 orchestration 동의도 필요합니다. 분석의
동일 입력 재요청은 모델을 중복 호출하지 않습니다. 전체 구현·부분 구현·미검증은
`docs/autonomy-report.md`, 독립 검수는 `docs/autonomy-qa.md`에 기록합니다.

## 검증과 문서

```bash
.venv/bin/python -m pytest tests verification -q
cd frontend
npm run typecheck
npm run build
```

- 설계/요구사항: `docs/architecture.md`, `docs/prd.md`, `docs/design.md`
- API 계약: `docs/api-contract.md`, 로그인 후 `/api/openapi.json` (인증된 OpenAPI)
- 보안: `docs/security.md`
- 구현/테스트: `docs/backend.md`, `docs/frontend.md`, `docs/qa.md` (생성 시)
- 마일스톤: `ROADMAP.md`
- 세션 재개: `STATE.md`, `project.json`

완료·부분·차단 기능과 실제 실행 증거는 최종 QA 보고서를 기준으로 판단합니다.
CLI `doctor`는 실제 AI·라우터·외부 배포 검증을 대신하지 않습니다.
전역 모델/라우팅은 변경하지 않으며 비용을 추정하여 실제 과금처럼 표시하지 않습니다.
