# 로컬 오케스트레이션 후속 독립 검증

사용자가 승인한 1–4번 로컬 범위를 확인했다. 제품 코드와 기존 증거는 각 담당자의 산출물을 그대로 사용했다.

**로컬 검증 PASS.** 최종 독립 회귀 236개가 86.24초에 통과했고 종료코드는 0이다. 단계별 실험과 남은 범위는 아래에 기록한다. [최종 회귀 로그](evidence/hierarchy-local-followup-qa-final.log)

| 기능 | 직접 검증 및 관측 | 판정 |
| --- | --- | --- |
| HIER-M1/M2 Native 실행 경계 | 네이티브 초기화 뒤 허용된 빈 잠금 파일과 내용이 있는 잠금 파일을 각각 테스트했다. 비어 있지 않은 잠금 파일은 소스 변화로 차단된다. 이전 취소·설정 버전·프로젝트 분리 검증도 통과했다. | PASS |
| HIER-M4 계측과 비교 인수 조건 | 확정된 부분합, 미확인 합계, 중복 제거, 비교 결과에 필요한 필수 증거를 검증했다. | PASS |
| AUTO-M5 실행 중단 | 무해한 테스트 자식의 강제 종료와 Runner 종료 후 재시작에서 미완료 단계 종료, 기존 세션 및 관측 토큰 보존, 작업 자동 재생 방지를 확인했다. | PASS |
| WEB-M4 파일 복원 | ASGI 요청으로 이전 버전 저장, 복원, 재복원에 필요한 사본, 확인 요청, 충돌 시 409, 권한 철회, 타 프로젝트·경로 차단, 링크·비밀 파일 경계, 보관 한도를 확인했다. | PASS |
| WEB-M4 터미널 재접속 | 동결 소스의 별도 테스트에서 동일 셸 상태 복구, 다른 로그인·프로젝트 차단, 권한 철회, 만료, 서버 종료를 확인했다. 첫 전체 회귀에서 드러난 테스트의 프레임 순서 가정을 바로잡은 뒤 별도 및 전체 회귀를 통과했다. | PASS |
| AUTO-M3 종속 작업 | 선행 검증 후 사람 승인 지점에서 대기하는 흐름과 후속 작업 실행을 포함하는 최종 회귀가 통과했다. 모델 대체 응답과 실제 로컬 테스트 명령을 사용했다. | PASS |

직접 실행한 명령과 종료 결과는 다음과 같다.

```text
timeout 120s env PYTHONPATH=.:tests .venv/bin/python -m pytest -q tests/test_hierarchy.py tests/test_runner_interruption.py tests/test_usage_ledger.py tests/test_comparisons.py verification/qa_hierarchy_probe.py -o faulthandler_timeout=25
103 passed, 1 warning in 4.51s, exit 0
timeout 40s .venv/bin/python -m pytest -q tests/test_file_versions.py
2 passed in 0.36s, exit 0
timeout 45s env STUDIO_DATA_DIR=/tmp/app-studio-terminal-independent-qa PYTHONPATH=.:tests .venv/bin/python -m pytest -q tests/test_terminal_reconnect.py
최초 3 passed 9.55s, 프레임 순서 수정 뒤 3 passed 9.42s, 모두 exit 0
timeout 180s env STUDIO_DATA_DIR=/tmp/app-studio-hierarchy-local-independent-qa PYTHONPATH=.:tests .venv/bin/python -m pytest -q tests verification/test_legacy_cli.py verification/autonomy_qa_probe.py verification/qa_hierarchy_probe.py -o faulthandler_timeout=40
236 passed, 2 warnings in 86.24s, exit 0
```

기존 Pytest 경고는 빈 문자열 예외 매칭에 관한 경고다. 강제 종료 테스트는 PID와 부모·작업 경로를 확인한 테스트 자식만 정리했다. 공유 호스트의 이전 고아 프로세스 자동 회수는 미검증이다.

실제 모델 실행은 PM의 보존 증거를 교차 대조했다.

- [PID 격리 사전 검사](evidence/hierarchy-isolation-preflight.json) 및 [초기 실행 증거](evidence/hierarchy-isolation-live.json). 초기에는 네이티브 작업 생성까지 진행했고 소스 경계 검사에서 차단됐다.
- [읽기 전용 Native 실행](evidence/hierarchy-isolation-live2.json). Inspector 단계 종료 후 `NEEDS_REVIEW`가 보존됐고 실제 집계는 입력 24,865와 출력 142로 합계 25,007토큰이다. 소스 보존, 소유 프로세스와 실행 중 작업 0을 확인했다.
- [Native 전체 과제 실행](evidence/hierarchy-isolation-develop.json). 개발과 독립 검수 세션이 다르다. 실제 필수 테스트와 명시적 `result/next` 단계의 종료 코드가 모두 0이다. Studio가 해시 증거를 검증하고 `COMPLETED`를 동기화했다. 관측 합계는 112,435토큰이다.
- [계층형 과제 D](evidence/hierarchy-benchmark-arm-d.json). 상위와 하위 작업이 모두 `COMPLETED`에 도달했다. [비교 파일럿](evidence/hierarchy-pilot-report.json)의 4개 실행은 같은 시작 커밋과 소스 지문을 기준으로 했다. 반복 1회, 관측 모델·컨텍스트·캐시 조건 미확정으로 절감률은 `null`이다. 웹 API에서 비교 전체를 자동 실행하는 경로는 미검증이다.

개발 담당자의 프로덕션 Chromium 검증에서 [파일 복원](local-file-versions.md)과 [터미널 재접속](evidence/local-terminal-browser.json)을 확인했다. 새로 고침 뒤 동일 셸의 PID와 변수가 유지됐고 명시 종료 후 소켓과 셸이 정리됐다. 셸이 먼저 종료되거나 Runner가 강제 종료된 상태의 분리 자식 자동 회수, 별도 브라우저·스크린리더·실기기·결제 및 원격 환경은 미검증이다.

첫 독립 전체 회귀는 234 PASS, 1 FAIL, 82.21초, exit 1이었다. 실제 PTY에는 요청과 비동기로 대기 중인 셸 출력이 있을 수 있다. 이 테스트는 잘못된 프레임 직후 첫 읽기가 종료 프레임일 것으로 가정했다. 개발 담당자가 대기 출력을 제한된 횟수로 읽고 연결 종료를 확인하도록 테스트만 고쳤다. 동일 셸 및 권한 검증은 계속 수행한다. [첫 회귀 로그](evidence/hierarchy-local-followup-qa-first.log)
