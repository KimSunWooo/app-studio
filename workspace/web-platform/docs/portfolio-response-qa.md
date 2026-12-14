# Portfolio 연동 추가 요구사항 독립 QA

2026-12-14, App Studio 기준 커밋 `40d7bf0`과 작업 트리에서 응답 표시 및 AI 입력 변경을 독립 검증했다. 사용자 요구사항의 번호가 기능 ID를 따로 정의하지 않아 아래에서 RESP와 KEY로 식별한다. QA는 제품 코드, 운영 서버, Portfolio 저장소를 수정하지 않았다. 백엔드는 임시 DB, 브라우저는 임시 Next.js 빌드와 로컬 fixture를 사용했다. [검증 대상 소스 해시](evidence/portfolio-response-qa-source.sha256)

| ID | 수용 기준 | 판정 | 근거와 한계 |
| --- | --- | --- | --- |
| RESP-01 | 한국어 사용자 응답과 원본 실행 출력 분리 | **PASS** | 새 실시간 응답의 요약, Markdown 제목·문단·목록·표 및 중복 메시지를 Chromium에서 확인했다. 일반 이벤트, 원시 명령·검색 결과, 내부 세션, 기본 오류 상세는 표시되지 않았다. 문장 안에 인용된 JSON·명령·오류·경로는 QA-R01 재검증을 통과했다. 모델의 한국어 정책 적용 결과는 RESP-08을 따른다. |
| RESP-02 | 분할·중복·비정상 Codex JSONL 보존과 필터링 | **PASS** | `tests/test_job_response.py`의 실제 자식 프로세스가 UTF-8 바이트를 나누고 중복, 잘못된 형식, 미완결 레코드를 출력했다. 동일 메시지는 한 번 저장됐다. 명령 종료 코드 1이 작업 실패 판정을 바꾸지 않았다. 원본과 사용량을 각각 확인했다. 자식은 Codex 형태의 fixture를 출력했다. |
| RESP-03 | 기본 요약, 상세 개발, 원본 로그 및 Code/Git 링크 | **PASS** | 실제 브라우저에서 모드 선택, 변경 파일·Code/Git 이동 링크, 원본 출력·Logs·오류 상세 확인과 다시 불러온 뒤 설정 복구를 확인했다. 저장 범위는 동일 브라우저·프로젝트다. 요청 시 기존 Code/Git, 상세 오류 펼치기 또는 원본 출력으로 확인할 수 있다. 요약 답변에서 요청받은 코드 블록을 직접 펼치는 표시는 제공되지 않는다. |
| RESP-04 | 자연어 오류·검증에서 성공/실패를 정확히 표시 | **PASS** | 인증·호출 제한·타임아웃 등의 처리와 테스트 상태 판정을 백엔드 fixture로 재확인했다. Chromium에서는 테스트 실패, 작업 실패 및 권한 충돌의 한국어 설명과 상세 로그가 각각 표시됐다. |
| RESP-05 | 인증된 상세 로그, 요약 SSE와 재접속 cursor | **PASS** | 비로그인 `/logs` 및 `/events`가 401이었다. 요약의 부가 데이터는 비었고 출력 이벤트는 제외됐다. `Last-Event-ID`와 `after` 각각의 재접속 지점 및 원본 로그 보존을 ASGI로 확인했다. |
| RESP-06 | 기존 사용량·검수 판정과 실행 권한 | **PASS** | 자식 프로세스 사용량 입력 8·출력 2, 읽기 전용 독립 검수와 Native 증거 검증, 기존 권한 및 실행 제약을 회귀와 소스 대조로 확인했다. 실측 사용량은 RESP-08이 필요하다. |
| RESP-07 | 조작된 Markdown이 활성 콘텐츠를 만들지 않음 | **PASS** | Chromium에서 합성 HTML이 이미지 노드를 만들지 않았다. 제목과 목록·표는 읽을 수 있었고 포커스 가능한 표 영역 및 이름이 있는 라디오·텍스트 영역을 확인했다. 접근성 전수 검사와 보조기기는 범위 내 실행하지 못했다. |
| RESP-08A | 실제 Studio Codex·브라우저 종단 간 검증 | **PASS** | PM의 격리 실행 증거 23개가 모두 통과했다. Enter가 단일 읽기 전용 Reviewer 요청을 전송했고 새로고침 전에 한국어 메시지 두 개를 표시했다. 원본 명령·세션을 숨긴 요약 및 인증된 원본 로그 조회, 로그 모드 저장, CLI 사용량과 조회 결과 일치가 확인됐다. [실제 Studio 실행 증거](evidence/portfolio-response-live.json) |
| RESP-08B | 실제 Portfolio Native 브라우저 종단 간 검증 | **NOT TESTED** | 이 QA는 모델을 호출하지 않았다. 역할별 Native 결과, 중단 후 재접속, 실측 사용량 및 변경 근거는 PM의 격리 실행 증거가 필요하다. Native 응답은 검증된 저장 시도에서 읽으므로 Studio 응답과 갱신 시점이 다르다. |
| RESP-09 | 서버 재시작 후 출력 설정과 작업 응답·로그 복원 | **NOT TESTED** | Chromium 페이지 다시 불러오기는 통과했다. 이번 브라우저 fixture는 실제 DB에 쓰지 않았으므로 서버와 DB를 함께 재시작한 검증은 별도다. |
| KEY-01 | Enter 제출, Shift+Enter 줄바꿈, 빈 입력 제외 | **PASS** | 실제 Chromium에서 키 입력과 요청 횟수, 여러 줄 입력 본문을 확인했다. |
| KEY-02 | IME 조합 Enter와 반복 입력이 제출을 일으키지 않음 | **PASS** | Chromium 조합 이벤트, 조합 종료 직후 Enter, `keyCode=229`, 긴 누름의 반복 이벤트 및 연속 폼 제출을 재현했다. 실제 OS 한글 입력기는 **NOT TESTED**다. |
| KEY-03 | 높이 확장, 최대 높이 이후 스크롤, 붙여넣기 | **PASS** | Chromium에서 25줄 붙여넣기의 줄바꿈이 유지되고 입력 내부 스크롤이 발생했다. |
| KEY-04 | 실패 시 초안 보존, 성공 후 초기화, 중복 방지 | **PASS** | 실제 Chromium과 fixture에서 동기 제출 2회에 요청 1건, 409와 403 및 연결 중단 시 원문 보존, 정상 응답 후 초기화를 확인했다. |
| KEY-05 | Develop, 역할별 에이전트, Native 준비 요청 | **PASS** | 동일 입력 구현을 세 경로에서 확인했다. Native 계획 확인의 Enter는 준비 요청을 실행하고 후속 실제 작업 제출은 기존 승인 제어를 유지했다. 실제 모델 호출은 RESP-08 범위다. |
| KEY-06 | 코드 편집기, 웹 터미널과 기타 입력의 기존 Enter 보존 | **PASS** | 별도 브라우저 검사에서 텍스트 편집기는 줄바꿈, xterm.js는 웹소켓으로 `\r`를 전송했다. fixture는 셸을 시작하지 않았다. 전역 키 핸들러 추가가 없는지 소스를 대조했다. |

## 결함과 재검수

### QA-R01 · 높음 · 수정 후 PASS

초기 버전의 응답 필터는 줄 시작이 자연어인 경우 뒤에 인용된 Codex JSON, 터미널 명령, 스택 상세 및 `/srv/` 절대 경로를 기본 응답에 남겼다. 초기 출력은 [재현 기록](evidence/portfolio-response-qa-projection.log)에 있다. 이 사례는 가독성 요구와 내부 경로 노출 제한에 모두 해당해 수정 전 출시를 차단했다.

담당 개발자가 `backend/job_response.py`를 수정한 뒤, 독립 테스트는 합성 `agent_message`를 `observe_response`로 보관하고 인증된 작업 조회 API를 호출했다. 정상 한국어 메시지는 유지됐고 네 종류의 상세 정보가 모두 요약에서 제외됐다. 동일한 출력 원문이 작업·로그에 남았으며, 요약 스트림 필터와 재접속 cursor도 정상 동작했다. [재현 코드](evidence/portfolio-response-qa-probe.py), [재검증 결과](evidence/portfolio-response-qa-probe.log)

## 실행 기록

다음 명령은 `workspace/web-platform`을 기준으로 기록한다. 빌드·브라우저는 프런트엔드 소스를 임시 디렉터리에 복사하고 설치된 의존성을 참조했다. 검사한 변경 소스와 작업 트리의 내용이 같음을 비교했다.

| 검사 | 명령 | 종료 코드 | 증거 |
| --- | --- | --- | --- |
| 1차 백엔드 전체 회귀 | `timeout 180s env STUDIO_DATA_DIR=/tmp/app-studio-portfolio-response-independent-qa-host PYTHONPATH=.:tests .venv/bin/python -m pytest -q tests verification/test_legacy_cli.py verification/autonomy_qa_probe.py verification/qa_hierarchy_probe.py -o faulthandler_timeout=40` | 0 | 245건, 경고 2건, 87.91초. [초기 호스트 로그](evidence/portfolio-response-qa-backend-regression-before-rework.log) |
| 격리 정책 하의 백엔드 실행 | 위 명령에서 별도 `STUDIO_DATA_DIR` 사용 | 124 | 샌드박스의 TestClient 초기화에서 중단됐다. 승인된 호스트 재실행을 판정에 사용했다. [타임아웃 로그](evidence/portfolio-response-qa-backend-regression.log) |
| 재작업 중 백엔드 전체 회귀 | 1차와 동일 | 1 | 246건 통과 1건 실패. 재작업 초반 상대경로 뒤에 한국어 조사가 붙을 때 요약에 표시됐다. [중간 회귀 로그](evidence/portfolio-response-qa-backend-regression-during-rework.log) |
| 최종 백엔드 집중 회귀 | `timeout 30s env PYTHONPATH=.:tests .venv/bin/python -m pytest -q tests/test_job_response.py` | 0 | 11건 통과. 최종 상대경로 필터와 한국어 조합을 함께 검증했다. [집중 회귀 로그](evidence/portfolio-response-qa-backend-focused.log) |
| 최종 백엔드 전체 회귀 | 1차와 동일 | 0 | 247건 통과, 경고 2건, 88.07초. [최종 호스트 로그](evidence/portfolio-response-qa-backend-regression-host.log) |
| SSR 생산 빌드 | 임시 프런트엔드에서 `env NEXT_TELEMETRY_DISABLED=1 npm run build` | 0 | [빌드 로그](evidence/portfolio-response-qa-frontend-build.log) |
| TypeScript | 임시 프런트엔드에서 `npm run typecheck` | 0 | [타입 검사 로그](evidence/portfolio-response-qa-frontend-typecheck.log) |
| 독립 API/SSE 프로브 | `timeout 20s env PYTHONPATH=. .venv/bin/python docs/evidence/portfolio-response-qa-probe.py` | 0 | [API와 SSE 결과](evidence/portfolio-response-qa-probe.log) |
| Chromium UI 회귀 | 임시 Next 서버 실행 후 `.venv/bin/python frontend/verification/ai_composer_response_ui.py --base-url http://127.0.0.1:38742` | 0 | [Chromium 로그](evidence/portfolio-response-qa-browser-host.log) |
| 독립 Chromium 입력 경계·권한·연결 오류 | `env PYTHONPATH=frontend/verification .venv/bin/python docs/evidence/portfolio-response-qa-browser-probe.py --base-url http://127.0.0.1:38742` | 0 | [Chromium 독립 프로브](evidence/portfolio-response-qa-browser-probe.py), [결과](evidence/portfolio-response-qa-browser-probe.log) |
| 테스트 서버 정리 | `ss -ltnp 'sport = :38742'` | 0 | 임시 프런트엔드 포트에 리스너가 없었다. [정리 결과](evidence/portfolio-response-qa-cleanup.log) |
| 변경 확인 | `git diff --check` | 0 | 출력 없음. |

전용 린트 명령, 모바일 앱, 결제 변경이 없는 범위여서 해당 검사에는 별도 성공 판정을 부여하지 않았다. 테스트 서버는 루프백 포트에서 시작했고 각 실행의 정리 루틴이 종료를 담당했다. 실제 운영 변경에는 이 증거를 사용할 수 없다.

최종 안내 문구를 세 입력 화면에 통일한 뒤 격리 생산 빌드와 타입 검사를 다시 통과했고, Chromium 회귀가 종료 코드 0이었다. [최종 Chromium 결과](evidence/portfolio-response-keyboard-final.log)

별도 PM 검증에서 실제 앱 백엔드 재시작 후 합성 작업의 중단 상태, 응답, 로그와 표시 설정이 복원됐다. 실측한 Native Inspector 결과의 저장 근거도 기본 응답으로 변환됐으며 원문이 보존됐다. [재시작](evidence/portfolio-response-restart.json) · [Native 저장 응답](evidence/portfolio-native-response-projection.json)

**출시 상태** · `BLOCKED` · Studio 실제 Codex와 로컬 응답·입력은 검증했다. Portfolio Native 전체 개발 단계는 실행 제한에 걸렸으며, 별도 검수 통과 후에도 계층형 작업은 `NEEDS_REVIEW`다. [Portfolio 인수 보고서](portfolio-real-use.md)
