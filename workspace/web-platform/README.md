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
