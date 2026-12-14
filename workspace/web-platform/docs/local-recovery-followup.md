# 실행 중 작업 중단 및 재시작 검증

**로컬 프로세스 검증 PASS.** 실행 중인 AI 작업의 자식이 종료되거나 Runner가 재시작되면 해당 단계의 표시도 `failed` 또는 `interrupted`로 닫힌다. SQLite에 저장된 세션과 이미 보고된 토큰을 보존하며, 중단된 단계의 토큰 총계에는 완전한 관측이라는 표시를 붙이지 않는다. 재시작은 이전 작업을 재실행하지 않고 프로젝트의 활성 작업 표시를 해제한다.

`backend/runner.py`는 작업 종료 및 재시작에 같은 단계 상태 정리 규칙을 적용한다. `backend/execution.py`는 실패·중단·취소·차단된 단계의 보고값을 부분합으로만 처리한다. 기존 작업 조회와 사용량 API 계약을 그대로 사용한다.

`tests/test_runner_interruption.py`는 임시 프로젝트와 전용 SQLite에서 실제 Runner와 Python 자식을 실행한다. 자식은 모의 Codex JSONL을 먼저 출력한다. 한 사례는 자식을 `SIGKILL`로 종료하고 Runner가 종료 코드와 실패 상태를 기록하는지 확인한다. 다른 사례는 자식 가동 중 Runner를 `SIGKILL`로 종료한 뒤 새 Runner로 같은 DB를 열어 중단 상태, 세션·부분합 보존, 자동 재제출 없음과 활성 작업 해제를 확인한다. 두 사례에서 관측 부분합 10, 완전 총계 `null`을 확인했다. 임시 Runner와 확인된 소유 자식만 테스트 정리 대상으로 삼았다.

`workspace/web-platform`에서 실행한 검증 명령과 결과다.

```sh
timeout 45s env PYTHONPATH=.:tests .venv/bin/python -m pytest -q tests/test_runner_interruption.py tests/test_usage_ledger.py
timeout 60s env PYTHONPATH=.:tests .venv/bin/python -m pytest -q tests/test_runner_interruption.py tests/test_usage_ledger.py tests/test_hierarchy.py tests/test_comparisons.py verification/qa_hierarchy_probe.py
```

첫 실행은 18 PASS, 2.58초, 종료코드 0이었다. 두 번째 실행은 102 PASS, 4.78초, 종료코드 0이었다. 기존 pytest 경고 한 건이 있었다. 소유 코드의 `git diff --check`도 종료코드 0이었다.

실제 Codex 자식·전원 장애·컨테이너 강제 종료는 **NOT TESTED**다. Runner 강제 종료 시 남은 자식의 자동 회수는 이 검증 범위를 벗어난다. 현재 재시작은 소유를 확인할 수 없는 이전 PID에 신호를 보내지 않으며, 이 검증의 자식 정리는 테스트가 직접 관측한 프로세스만 대상으로 했다. 플랫폼이 이전 실행의 자식 전체를 자동 종료하려면 자식 실행 경계와 수명이 함께 관리되는 환경이 필요하다.

## 웹 터미널 재접속

**실제 PTY 회귀 PASS.** 연결이 끊기면 같은 프로젝트와 같은 로그인 세션에 15초 동안 기존 셸을 다시 연결할 수 있다. WebSocket 핸드셰이크에서 기존 Host·Origin·인증 및 터미널·실행 권한을 검증한다. 서버는 프로젝트별 단일 연결만 받으며 로그인의 다이제스트를 세션 소유 기준으로 사용한다. WebSocket 주소 `?resume=true`는 등록된 셸이 없거나 유예 시간이 지났을 때 새 셸을 만들지 않는다.

PTY는 기존 작업 제한 시간까지 유지한다. 연결 중 출력은 RAM의 제한된 전송 큐를 거쳐 전달하고, 연결이 끊긴 동안 출력은 폐기한다. 감사 기록에는 시작·재접속·종료의 상태만 남긴다. 클라이언트가 전송 속도를 감당하지 못하면 세션을 종료한다.

터미널의 **세션 종료** 버튼은 인증된 `DELETE /api/apps/{app_id}/terminal`을 호출한다. 권한 철회만 있는 Settings 저장은 실행 중에도 가능하며 셸을 닫는다. 연결·분리 동안 서버는 로그인 만료·로그아웃과 권한 변경을 주기적으로 확인한다. 유예나 작업 제한 시간이 끝나거나 서버가 정상 종료될 때 소유 셸과 추적 가능한 프로세스에 기존 Runner 정리 절차를 적용한다. 셸이 먼저 종료한 뒤 분리된 자식이나 서버 강제 종료 이후의 모든 프로세스를 자동 회수하는 기능은 미검증이다.

`workspace/web-platform`에서 아래를 실행했다.

```sh
timeout 40s .venv/bin/python -m pytest -q tests/test_terminal_reconnect.py -o faulthandler_timeout=8
```

최종 호스트 실행은 3 PASS, 9.46초, 종료코드 0이었다. 중단 전후 같은 Bash PID와 셸 변수, 동시 연결·다른 로그인 거부, 다른 프로젝트 접근 차단, 비텍스트 입력의 정상 종료, 명시 종료, 실행 권한 철회, 유예 만료, 서버 정상 종료를 확인했다. 실행 제한이 있는 첫 시도는 종료코드 124였다. 첫 호스트 실행의 재접속 실패는 WebSocket 취소 전에 연결 소유권을 즉시 해제하도록 수정했다. `frontend`에서 `npm run typecheck`가 통과했다. 브라우저에서 터미널을 재접속하는 종단 시나리오는 이 검증에서 실행하지 않았다.
