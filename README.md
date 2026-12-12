# App Studio — Codex 팀형 앱 개발 워크스페이스
한국어 운영용. 기존 Codex 환경을 수정하지 않는 독립 프로젝트 템플릿이다. 실제 에이전트 호출/웹 검색/앱 빌드는 로컬 Codex에서 검증해야 한다.

## 시작
```bash
mkdir -p ~/DevSpace
cd ~/DevSpace
unzip ~/Downloads/app-studio.zip
cd app-studio
python3 scripts/studio.py doctor
python3 scripts/studio.py init first-app
git init
codex
```
파일 다운로드 경로는 실제 경로에 맞춘다. Codex에서 `prompts/START.md`를 읽고 실행하라고 지시한다. 프로젝트 신뢰 요청은 파일을 검토한 후 처리한다. 기존 OmniRoute 기반 실행 명령은 이미 설치 및 검증된 경우에만 대체 사용한다. 기본은 `codex`.

## 운영
`python3 scripts/studio.py status first-app`로 상태 확인. `prompts/RESUME.md`를 사용해 세션 재개. 각 단계 산출물은 workspace/<slug>/docs/에 저장한다. app/은 개발 승인 이후 생성할 앱 디렉터리다.

## 승인
`advance`는 필요한 파일 존재 및 사용자 승인 플래그를 확인하는 보조 도구다. 파일의 진실성/품질은 자동 판정하지 않는다. 승인 플래그는 사용자가 명시적으로 해당 결정을 승인한 후에만 입력한다. 상태 변경은 앱 출시 자체를 실행하지 않는다.
```bash
python3 scripts/studio.py advance first-app --to decision
python3 scripts/studio.py advance first-app --to design --approved
python3 scripts/studio.py advance first-app --to build --approved
python3 scripts/studio.py advance first-app --to qa
python3 scripts/studio.py advance first-app --to release
python3 scripts/studio.py advance first-app --to growth --approved
```
QA 실패 시 `python3 scripts/studio.py rework first-app` (qa → build). PM은 STATE.md와 qa.md에 재작업 이유를 남기고 QA 재진입 시 이전 보고서가 최신인지 점검한다. 마지막 growth 전환은 실제 출시 증거가 필요하다.

## 출처와 제약
- Codex subagents: https://learn.chatgpt.com/docs/agent-configuration/subagents
- Google Play 개인 계정 테스트: https://support.google.com/googleplay/android-developer/answer/14151465 (신규 개인 계정 조건 해당 시 12명, 14일 연속 참여; 출시 시 재확인)
- Apple 심사: https://developer.apple.com/app-store/review/guidelines/
- 에이전트 TOML은 필수 세 필드만 사용하여 공급자/모델 설정을 상속한다. 모델 라우팅 설치나 자동 전환은 포함하지 않는다.
- 스크래퍼, 유료 데이터 API, CI, 실제 배포 자동화는 포함되지 않는다. 스토어 웹 접근 가능 여부 및 실제 Codex 버전 호환성 검증 필요.
