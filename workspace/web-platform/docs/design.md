# App Studio Web UI 설계

작성: ux_designer · 2026-12-13. 근거: `prd.md`, `architecture.md`, 고정 `api-contract.md` 및 사용자 UI 요구. 사용자 지정 방향을 구현 가능한 화면 계약으로 정리한 문서다. 실제 서비스 구현·브라우저 검증 완료를 의미하지 않는다. `wireframe.html`은 외부 자산 없는 로컬 디자인 와이어프레임이며 모든 예시 내용을 **설계 예시**로 표시한다. 이번 역할에서는 실제 렌더링을 수행하지 않았다.

## 시각 방향 비교와 선정

| 방향 | 구성 | 장점 / 한계 |
| --- | --- | --- |
| A. Developer desk — 선정 | charcoal 도구 프레임, warm-white 작업 면, mint 상태 강조. 이미지 중심 3열 갤러리, 안쪽은 문서·코드·로그 중심 | 장시간 사용 시 정보 밀도를 조절하기 쉽고 사진·코드·표가 같은 계층에 놓임. 명도 대비와 경계선의 일관성이 필요 |
| B. Repository notebook | 밝은 문서 캔버스, 모노스페이스 텍스트 행과 프로젝트 목록 중심 | Git·기록 스캔에 유리하나 사용자 핵심 요구인 썸네일 갤러리와 실행 화면의 우선순위가 낮음 |

A를 기본으로 선정한다. 대형 통계 카드 4개, 장식 그래프, 실제 근거 없는 퍼센트, 과도한 그라데이션은 사용하지 않는다. 전체 시스템 수치는 상단 얇은 상태 줄의 실제 관측값으로 제공한다.

## 디자인 토큰

| 토큰 | Light | Dark |
| --- | --- | --- |
| canvas | `#F5F5F2` | `#111514` |
| surface / raised | `#FFFFFF` / `#FAFBF9` | `#191E1C` / `#222A26` |
| text / muted | `#17221D` / `#54645A` | `#ECF1ED` / `#A9B7AE` |
| border | `#D5DDD6` | `#3A463E` |
| accent / accent text | `#BCEBD3` / `#174C33` | `#BCEBD3` / `#174C33` |
| success / danger / warning | `#216344` / `#A32E32` / `#825913` | `#9BE0B8` / `#FFB4AB` / `#F0CD8C` |
| navigation | `#18211D`, text `#DDE7E0` | 동일 |

시스템 sans-serif(`Inter` 설치 시 사용, `Noto Sans KR`, `Segoe UI`, sans-serif), 코드에는 `ui-monospace`, `SFMono-Regular`, Consolas. 외부 폰트 다운로드 없음. 본문 14px/1.6, 작은 설명 12px/1.5, 페이지 제목 28px/1.25 weight 600, 섹션 제목 16px/1.4. 코드 13px/1.6. 간격 4/8/12/16/24/32/48px. 컨트롤 최소 높이 40px, 클릭 아이콘 40×40px, 경계 1px, radius 6px(입력·버튼)/10px(카드)/12px(대화상자). 포커스 2px `#277954` + 2px offset. 그림자는 모달·팝오버에만 약하게 적용한다.

## 공통 프레임과 내비게이션

`/apps`는 최대 너비 1500px의 갤러리다. 상단 64px global bar: App Studio wordmark, Applications, 실제 실행 작업 수, 테마, 로그아웃. 이어지는 한 줄은 backend 연결 및 마지막 관측 시각이다. 제목과 등록 버튼 → 검색/상태 필터/정렬 → 썸네일 카드 → 실제 작업 목록 순서. 단일 개발 상태와 운영 상태를 별도 필터·배지로 제공한다. 최근 작업·즐겨찾기·이름순을 제공한다. 보관 프로젝트는 별도 보기로 전환한다.

프로젝트 내부는 좌측 216px sidebar + 나머지 작업 면. sidebar 상단은 전체 앱 복귀, 이름·root 요약; 섹션은 Overview, Develop, Preview, Agents, Git, Tests, Deploy, Logs, Usage, Settings. Code/Terminal은 Develop 내부 탭이며 `/develop?panel=code|terminal` 직접 링크 가능. 현재 항목은 배경·굵기·`aria-current`로 표시한다. 헤더에는 프로젝트명, 개발/운영 두 배지, 현재 브랜치, 현재 작업, 마지막 갱신을 유지한다. 긴 root 전체는 복사 가능한 세부 정보와 title로 제공한다.

1440px 이상 갤러리 3열, 900–1439px 2열, 900px 미만 1열. 워크스페이스 1100px 이상 split pane, 이하 단일 pane 및 탭 전환. 760px 미만 sidebar는 접이식 내비게이션으로 바뀐다. 코드·diff·로그는 가로 스크롤하고 페이지 전체의 가로 overflow를 만들지 않는다. 200% 확대 시 컨트롤이 겹치지 않는다.

## 화면별 계약

| 화면 | 주요 레이아웃과 실제 동작 |
| --- | --- |
| Gallery | 16:10 썸네일 → 이름·설명 → stack chips → 개발/운영 두 상태 → 브랜치·최근 작업·오류/검수. 카드의 주요 링크 영역 전체가 workspace로 연결. 즐겨찾기 버튼은 링크와 형제 요소로 두어 중첩 interactive 방지. 진척도는 분모·근거가 있을 때만 표시 |
| Register | 로컬 / 새 프로젝트 / GitHub 3탭. 필수 입력 → 등록 → 실제 분석 결과 확인. 로컬 경로는 원본 그대로. GitHub 인증·clone 실패는 실패 표시. 명령 자동발견은 실행 버튼과 분리. 기본 실행·편집 권한 꺼짐 |
| Overview | 현재 작업과 이어서 작업 → roadmap 체크리스트·근거 → 최근 Git·검증·배포 이력. 우측 좁은 metadata. 알 수 없는 값은 미확인, 기록이 없으면 기록 없음 |
| Develop | 지시 입력·실제 role 선택·기존 세션 선택 → 실행. 아래 큐/완료 작업 목록과 선택 작업의 스트림·exit code·변경 파일·검수 증거. code/terminal 보조 탭. 새로고침 시 backend job id로 복원 |
| Code | 왼쪽 240px tree/search, 중앙 Monaco, 상단 relative path·read-only·저장 상태, 우측/하단 diff. 저장 시 etag 충돌 409를 별도 배너로 표시하고 재불러오기/내용 복사 제공. AI 변경 작업 중 저장 제한 사유 표시. 파일별 AI 요청은 지시창에 상대 경로를 삽입 |
| Terminal | 실행 권한·격리 수준 설명 후 연결. xterm에 프로젝트 root·실제 연결 상태·종료 버튼. 연결 거부·Origin/인증 실패·프로세스 종료를 terminal 텍스트와 외부 상태 배너로 구분 |
| Preview | 개발/운영 선택 → 실제 URL/port/health/관리 PID → 시작·정지·재시작·새 탭·캡처. 아래 iframe. iframe 불가 시 설명과 실제 URL 새 탭 제공. 캡처 실패 시 직전 정상 이미지와 실패 시각 표시 |
| Agents | 실제 TOML 역할 목록, 설정 상속 표시, 설명·model/reasoning/fallback·작업 이력. 모델 미지정은 상속, 실측 current model과 구분. role 실행은 Develop와 동일 job 생성. 변경 지원이 없으면 변경 기능 미구현으로 명시 |
| Git | branch/status/remote → 변경 파일 목록+diff → 최근 commits. 로컬 변경·원격 작업은 대상·명령 확인 후 실행. push/pull 등 승인 상태 표시. conflict를 파일별 텍스트 배지로 표시 |
| Tests | 설정 명령과 실행 버튼 → 실제 job history·exit code·실패 출력·비교. 독립 reviewer 결과 별도 구역. AI 응답에 PASS가 있어도 테스트 상태로 반영하지 않음 |
| Deploy | Local/Development/Staging/Production 환경 탭, 현재 지원 범위 명시. build/check → 정확한 대상 승인 → 실행 → health·version·history → rollback. 미지원 환경은 설명과 BLOCKED, 실행 가능한 것처럼 보이지 않음 |
| Logs | 유형/검색/작업 필터, follow toggle, reconnect state, cursor, download. 모노스페이스 가상화 또는 bounded 영역. 자동 스크롤은 사용자가 위로 스크롤하면 중지 |
| Usage | 실제 실행 횟수/시간/token과 출처, CPU/RAM 관측시각. 미지원 GPU·API 비용은 미확인. 구독 기반과 별도 API 요금 분리. 가짜 도넛 그래프 없음 |
| Settings | 기본 정보, argv 실행 설정, ports/environment, permissions/limits, thumbnails. env secret은 write-only 입력, 기존 값 반환 금지. 권한 확대는 별도 설명·확인. 보관·등록 해제는 하단 danger zone. 등록 해제가 소스를 삭제하지 않음을 버튼 설명에 표시 |

## API와 상태 표현

API 계약의 list는 plain array, id는 UUID, 알 수 없는 optional 값은 null이다. 모든 저장/실행은 서버 응답이 성공한 다음 상태를 갱신하며 성공 toast는 실제 성공 응답 이후에만 제공한다. `/api/auth/session` 401은 로그인 화면, 다른 403은 권한 부족 패널, fetch/5xx는 연결/서버 오류 패널로 구분한다. token은 password 입력으로 받아 login에만 전송하고 localStorage·URL에 저장하지 않는다. SSE는 cookie 인증, 재연결 cursor와 마지막 수신 시간을 보여준다.

실행 상태는 `queued 대기`, `running 실행 중`, `succeeded 종료 성공`, `failed 실패`, `cancelled 취소`, `interrupted 중단`, `blocked 차단`이다. 프로세스 성공과 검증 PASS는 별도다. 검증은 PASS/FAIL/BLOCKED/NOT TESTED 원문+한국어 설명을 표시한다. 개발/운영 상태는 사용자 설정/관측 출처를 구분하고 임의 추측하지 않는다.

| 상태 | 표시와 복구 |
| --- | --- |
| 로딩 | 기존 구조와 같은 skeleton 또는 상태 텍스트. 전체 화면 무한 spinner 금지. `aria-busy` 사용 |
| 최초 미등록 | 앱 아이콘·프로젝트 없음·등록 CTA. 샘플 카드를 실제 프로젝트처럼 넣지 않음 |
| 검색 결과 없음 | 검색 조건과 초기화 버튼. 최초 미등록 상태와 다른 문구 |
| 데이터 없음/미확인 | 기록 없음 / 미확인 문구. 0과 혼동하지 않음 |
| 오류 | 작업·관측 메시지·재시도. 내부 stack/secret은 미노출. 실패한 mutation 자동 재전송 금지 |
| 연결 실패 | backend 연결 끊김·마지막 관측 시각·읽기 값이 오래됨 표시. 실행 버튼 잠금 |
| 권한 부족 | 필요한 permission과 Settings 링크. 입력 내용 보존, 권한이 있는 것처럼 성공 표시 금지 |
| 인증 만료 | login 재진입, 민감 데이터 cache 정리. 실행된 backend 작업은 유지 |

## 접근성과 한국어

텍스트 대비 WCAG AA 목표(본문 4.5:1), 상태는 색+문자+아이콘으로 중복 전달. icon-only 버튼에 aria-label, 입력에 항상 visible label, 폼 오류에 field 연결. modal은 제목·설명·초기 포커스·focus trap·Esc/취소·원래 포커스 복원. submit 중 중복 전송 방지. 긴 작업명은 최대 두 줄, 상세에서 전체 제공. 한국어 버튼 6–10글자를 예상하고 고정 너비 금지. path와 SHA는 monospace·복사 버튼. 로그는 `aria-live`를 전체 출력에 적용하지 않고 상태 변경만 polite로 알림. 애니메이션 최소, prefers-reduced-motion 존중.

## 검증 인계

구현자는 `/apps` 빈/실제 2개/검색 없음, workspace 직접 URL·새로고침, dark/light, 760·1280·1440px, 긴 한국어·긴 경로, 키보드·200% 확대, 401/403/5xx/연결 끊김, etag 충돌, 실행 중 refresh, 실제 preview/thumbnail을 브라우저로 검증한다. 디자인 와이어프레임만으로 해당 검증을 PASS로 기록하지 않는다.
