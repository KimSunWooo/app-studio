# 계층형 오케스트레이션과 로컬 운용 후속 검증

승인 범위는 격리 환경 준비, 실제 Native 위임, A/B/C/D 비교, 로컬 운용 개선이다. 기준 커밋은 `09eedd8`이다. 원격 운영과 출시는 ROADMAP의 추후 과제에 둔다.

최종 독립 회귀 **236개 통과**, 종료코드 0, 86.24초. 실제 PTY 종료 검사에서 먼저 도착하는 셸 출력을 처리하도록 테스트의 수신 순서를 보완했다. 초기 실패 기록과 재검증을 함께 보존했다. [독립 검증 보고서](hierarchy-local-followup-qa.md)

| 과정 | 결과 | 근거 |
| --- | --- | --- |
| 1. 실행 환경 격리 | **PASS**. PID·마운트 네임스페이스에서 기존 프로세스·lease 소유권 검사를 통과했다. 모델 실행용 CLI는 기존 인증 파일을 읽기 전용으로 사용하고 별도 환경에서 실행했다. | [사전 검사](evidence/hierarchy-isolation-preflight.json), [격리 실행기](../verification/hierarchy_native_isolated.py) |
| 2. 읽기 전용 Native | **PASS**. 실제 Inspector 실행과 사용량 반영, 소스 보존을 확인했다. 작업은 `NEEDS_REVIEW`에 도달했다. 입력 24,865와 출력 142로 총 25,007토큰이 기록됐다. | [Inspector 증거](evidence/hierarchy-isolation-live2.json) |
| 3. 개발 흐름 | **PASS, 격리 과제 범위**. 실제 Developer와 별도 Reviewer가 실행됐다. 원본 테스트가 통과했고 Native CLI의 명시적 `result/next` 결과를 Studio가 검증해 완료를 반영했다. D에서는 상위 작업에도 완료가 반영됐다. | [Native 개발](evidence/hierarchy-isolation-develop.json), [계층형 D](evidence/hierarchy-benchmark-arm-d.json) |
| 4. 운용 개선 | Runner 중단 상태·부분 사용량 보존, 파일 복원, 터미널 재접속을 구현했다. 종속 작업 두 개가 정해진 순서로 완료되는 사례와 승인 지점에서 다음 작업이 멈추는 사례를 확인했다. | [실행 및 터미널 복구](local-recovery-followup.md), [파일 복원](local-file-versions.md), [터미널 브라우저 확인](evidence/local-terminal-browser.json), [독립 QA](hierarchy-local-followup-qa.md) |

처음 격리 실행에서는 실제 Native 초기화가 빈 작업 잠금 파일을 만들었고 Studio가 이를 소스 변경으로 판정했다. 초기 차단 기록을 보존했다. 검증된 어댑터의 정확한 경로와 빈 파일 해시가 일치하는 경우만 허용했다. 파일 내용이 바뀌거나 소스 스냅샷이 불완전하면 기존 경계가 유지된다. [초기 차단 증거](evidence/hierarchy-isolation-live.json)

## A/B/C/D 실행

같은 커밋과 소스 지문, 테스트를 갖는 독립 복사본으로 조건별 1회 실행했다. A의 구현 세션은 하나이며 공통 테스트와 별도 검수는 계측에 포함했다. C는 설계 단계가 추가된다. B와 D의 모델 정책 및 검수는 원본 Native 정책을 사용한다. D는 상위 작업 예약과 상태 동기화까지 포함한다. 기존 비교 웹 API의 자동 실행과는 별도로 격리된 실행기를 통해 확인한 결과다. [비교 관측 기록](evidence/hierarchy-pilot-report.json)

| 방식 | 해당 과제 | 관측 총 토큰 | 캐시 입력 토큰 |
| --- | --- | ---: | ---: |
| A. 단일 Codex 구현 | PASS | 147,130 | 129,920 |
| B. 프로젝트 자체 오케스트레이션 | PASS | 112,435 | 87,680 |
| C. Studio 관리형 | PASS | 199,256 | 177,792 |
| D. 계층형 | PASS | 112,117 | 66,944 |

관측된 토큰 총량은 이번 과제와 실행의 결과다. 역할별 모델 정책이 다르고 관측 모델·추론 설정 일부가 누락됐으며 캐시와 공급자 부하도 통제되지 않았다. 절감률과 비용은 미확인으로 유지한다. 별도 실험에서 조건과 반복을 확보해야 효과를 판단할 수 있다.

## 남은 로컬 검증

- 여러 실제 모델 작업이 이어지는 장시간 자율 실행과 전원 장애 후 분리 프로세스 자동 회수는 미검증이다. 종속 작업 시험은 모델 대체 응답과 실제 로컬 테스트를 사용했다. `timeout 40s env PYTHONPATH=.:tests .venv/bin/python -m pytest -q tests/test_autonomy.py -k dependent_task`는 2개 통과, 6.49초, 종료코드 0이었다.
- 실기기, 스크린리더 및 전체 접근성 검증은 남아 있다. 확인된 범위는 브라우저의 편집·복원과 터미널 재접속 경로다.
- 전체 워크플로 직접 위임의 취소·강제 중단 후 원본 Native 프로세스 재개는 실제 모델에서 미검증이다. 취소·재시작·중복 제출 차단의 로컬 회귀 및 제어된 프로세스 장애 증거가 있다.

격리 모델 실행 후 각 DB에서 활성 작업 0건과 실행 권한 회수를 확인했다. 검증 복사본의 작업 경로를 가진 관측 가능한 프로세스도 남아 있지 않았다. [정리 증거](evidence/hierarchy-followup-cleanup.json)
