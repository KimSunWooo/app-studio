# 자동 인수·자율 진행 UX 계약

상태: READY FOR IMPLEMENTATION · 2026-12-13. 승인된 기존 Web 확장 범위의 구현용 계약이다. 근거는 `autonomy-api.md`(최종 endpoint/payload 우선), `autonomy-plan.md`, `autonomy-reuse.md`와 실제 `workspace.tsx`, `settings.tsx`, `agent-settings.tsx`, `common.tsx`, `globals.css`다. 기존 사용자 승인을 다시 묻는 디자인 게이트를 추가하지 않는다. 운영자가 제품에서 실행할 때 필요한 권한·구체적인 작업 범위 확인은 서버 실행 계약대로 유지한다.

## 방향 비교와 선정

| 방향 | 시각 구조 | 장점 | 제약 | 결정 |
| --- | --- | --- | --- | --- |
| A 근거 중심 작업대 | 기존 회백색 canvas·흰 panel·짙은 녹색 sidebar를 유지. 분석 기준 → 다음 작업 → 로드맵/문서 → 실행 제어 순서. 상태·경로·job 링크를 작은 행과 펼침으로 표현 | 현재 UI/class 대부분 재사용, 원본 주장과 실행 증거 비교에 유리, 긴 한국어·경로 대응 | 정보량을 접어야 함 | 선정 |
| B 실행 관제 보드 | 상단 큰 단계 타임라인, 좌측 분석/우측 자동 진행 분할, 큰 상태 타일 | 현재 실행 위치가 강하게 보임 | 기존 Overview 이중 구조와 중복, 좁은 화면 과밀, 새 타임라인·타일 컴포넌트 필요 | 보류 |

다른 앱의 이미지·아이콘 자산·레이아웃을 복제하지 않는다. 현재 프로젝트의 CSS와 설치된 Lucide 아이콘만 재사용한다. 별도 제품 시안/mock을 만들지 않고 아래 실제 컴포넌트·API 계약을 개발에 연결한다. 할당 산출물은 이 문서 하나이며 별도 HTML/SVG 파일은 작성 범위 밖이다.

## 화면 배치와 재사용

기존 `/apps/{id}` Overview와 sidebar/상단 경로를 유지한다. 문서·로드맵·제어는 Overview 내 앵커 또는 접기 영역이며 새 필수 메뉴를 만들지 않는다. 기존 Develop/Tests/Agents/Logs/Git/Settings 링크를 그대로 사용한다.

| 화면/영역 | 순서와 내용 | 기존 재사용 |
| --- | --- | --- |
| Overview 상단 | 프로젝트 제목/설명 → `프로젝트 인수` panel: 분석 상태·마지막 관측 시각·trigger·정적/모델 검토 구분·최신 baseline → unknown/stale/차단 이유 → `정적 정보 갱신` / `읽기 전용 모델 분석` | SectionHead, panel, metadata, Badge, notice, ErrorBox, Loading, useResource/useMutation |
| Overview 본문 좌열 | `개발 로드맵` 구조화 task 목록 → `내부 인수 문서 · vN` 8개 접기 → 최근 작업·Git 기록 유지 | Roadmap의 row 구조, ProjectDocuments의 details/summary/pre, rows, job 링크 |
| Overview 우열 | `다음 작업` goal·선정/차단 이유 → `자동 진행` 상태·현재 task/job·한도·실측 카운터·제어 → 기존 프로젝트 정보/정책 문서 | overview-grid/primary/aside, panel, actions, metadata |
| 로드맵 task 펼침 | goal, 상태, 실제 역할, dependencies, expected_paths, acceptance, evidence, human_gate_required. 원본 체크리스트는 별도 `문서의 완료 주장`으로 표시 | details/summary, roadmap-item, Badge, mono, data-table-scroll |
| 내부 문서 viewer | 버전 선택 → 공통 generation/baseline/시각/검토 수준 → 문서 제목·본문·근거. 과거 버전은 `과거 버전` 표시 | select, details, document-content, job/file 링크 |
| 자동 진행 승인 | Overview의 펼침 승인 폼: plan version·선택 task·예상 경로·수용 기준 요약·한도·현재 권한 → 명시 확인 checkbox → `이 범위로 시작` | form-grid, form-columns, approval-box/notice, button; 긴 scope는 Modal보다 본문 펼침 우선 |
| Settings | 기존 권한 설정 아래 `인수 및 자동 진행`: 변경 감지·읽기 전용 모델 분석 opt-in·한도. 설정 저장과 자동 진행 시작은 다른 행동 | settings-section, permission-option, 기존 권한 확대 확인과 감사 경로 |

새 도메인 컴포넌트는 `프로젝트 인수`, `내부 문서/로드맵`, `자동 진행` 정도로 한정한다. Badge·알림·오류·입력·테마·라우팅·job 상세 viewer를 복제하지 않는다. API JSON은 진단용 접기에서만 제공하고 일반 UI의 주 정보는 한국어 필드로 표시한다.

내부 문서는 `PROJECT_CONTEXT=프로젝트 맥락`, `ARCHITECTURE=구조`, `CURRENT_STATE=현재 상태`, `ROADMAP=로드맵`, `DEVELOPMENT_HISTORY=개발 이력`, `VERIFICATION=검증`, `TECHNICAL_DEBT=기술 부채`, `NEXT_ACTION=다음 작업` 순서다. 원본 정책 문서와 구분해 `App Studio 내부 문서 · 원본 파일과 별도 보관`을 한 번 표시한다. key는 보조 코드이며 제목을 대체하지 않는다. 8개가 동일 generation으로 게시되지 않았으면 부분 완료로 조합하지 않는다.

## 근거와 상태의 의미

모든 현황에는 관측 시각과 baseline을 붙인다. 짧은 Git SHA 8자·source fingerprint 앞 12자를 읽기 쉽게 표시하되 전체 값은 펼쳐 복사할 수 있어야 한다. Git이 없거나 차단되면 `Git 기준 미확인 · 사유`로 표시한다. SHA만으로 최신이라고 판단하지 않고 서버 baseline/stale 값을 사용한다. 파일 근거는 허용된 상대 경로·가능하면 행, 실행 근거는 job ID·command·exit·result·실행 기준을 제공한다. 안전한 기존 Code/Tests/Develop 링크를 재사용하고 사용자 입력 경로로 임의 URL을 생성하지 않는다.

| 서버 값/의미 | 한국어 표시 | 행동 |
| --- | --- | --- |
| idle / no generation | 아직 인수하지 않음 | 정적 정보 갱신 |
| debouncing | 변경 모으는 중 | 마지막 게시본 보존, 다음 분석 예정 이유 표시 |
| queued / running | 분석 대기 / 분석 중 | 현재 단계·실제 job 링크, 중복 요청 방지 |
| current | 현재 기준 반영 | `정적 수집 · 모델 미검토` 또는 `모델 교차 검토 완료`를 별도로 명시 |
| stale | 최신 변경 미반영 | 이전 결과를 보존하되 경고·사유·기준 시각, 자동 진행 시작 차단 |
| awaiting_permission | 모델 분석 권한 필요 | 정적 결과는 열람 가능, Settings 링크·opt-in 안내 |
| blocked | 분석 차단 | 사유와 해결 가능한 설정/근거 링크 |
| failed / interrupted | 분석 실패 / 분석 중단 | 이전 버전 보존, 수동 갱신 경로 |
| unknown | 미확인 | 값 대신 사유. 0·없음·PASS로 치환 금지 |
| NOT TESTED | 미검증 | 실제 실행 증거가 없음을 명시 |
| CHECKS_PASSED | 자동 검사 통과 | 실제 test+별도 review 근거. 인간 검증/완료/PASS로 바꾸지 않음 |
| VERIFIED / DONE | 인간 확인 완료 / 완료 | 서버의 실제 인간 확인 기록이 있는 경우만 |
| AWAITING_APPROVAL | 승인 대기 | 실제 정책 게이트 사유와 기존 승인 경로 |

문서 checkbox는 `문서 주장: 완료`로만 표시한다. 실제 test/review 근거 없는 항목에 기존 체크 모양의 검증 완료 상태를 적용하지 않는다. `FAIL/BLOCKED/NOT TESTED/PASS` 실행 결과는 원문 값도 함께 보인다. 미확인 항목은 최초 3개와 총 개수, 펼친 전체 목록을 제공한다.

읽기 전용 모델 분석은 Inspector(`qa_reviewer`) → Architect(`product_planner`) → Evidence Reviewer(`qa_reviewer`, 별도 job/session)의 3행으로 표시한다. 각각 역할·실제 job ID·대기/실행/완료·요청 모델/관측 모델을 기존 Agents/job 상세로 연결한다. 별칭을 신규 agent·모델로 표시하지 않는다. 모델 실행이 없으면 `미실행 · 권한 필요/변경 없음`이며 가짜 완료 단계를 만들지 않는다. `변경 없음 · 모델 호출 0회`는 API의 unchanged 결과를 받았을 때만 표시한다. GET/poll은 모델 호출하지 않는다.

진행률·비용: 임의 %와 진행 막대를 추가하지 않는다. 기존 imported-checklist percent는 프로젝트 검증 진행률로 재사용하지 않는다. 표시 가능한 수치는 서버의 `제출 작업 3/12`, `재작업 1/2`, 실제 경과 시간/한도와 제공된 measured usage뿐이다. 데이터가 없으면 `토큰 미확인`, `비용 미확인 · 금액 계측 없음`. 비용을 0원으로 표시하지 않는다. 통화 상한 강제가 불가능한 서버 capability라면 금액 상한 사용 시 시작을 차단하고 작업 수/시간 한도를 안내한다.

## 승인·제어 계약

정적 분석·모델 분석·자동 진행을 구분한다. 기본 모델 분석 opt-in/자동 진행은 꺼짐. `읽기 전용 모델 분석` 클릭은 권한이 있을 때 명시 use_models 요청이며 자동 개발을 허용하지 않는다. ai 권한 부족은 기존 Settings에서 확대 확인한다. 자동 모델 분석 opt-in은 설명이 있는 checkbox로 명시 저장하며 기본 체크 금지다. 실행 가능한 권한을 추가하는 경우만 서버 계약의 명시 확인을 사용한다. 단순 조회·동일 범위 설정 저장에 추가 확인을 붙이지 않는다.

시작 폼은 최신 plan version, 선택 task IDs/goal/agent, 합산 expected_paths, dependencies/acceptance, 실제 적용 limits를 표시한다. 전체 task 선택을 강제하지 않는다. 한도 단위는 `작업 수`, `전체 실행 시간(초)`, `재작업 횟수(0~2)`, 선택 `토큰 상한`, 선택 `금액 상한`이다. 기본/최대치는 서버 설정에서 읽으며 전역/프로젝트 한도를 UI가 완화하지 않는다. 확인문: `이 계획 버전의 선택 작업·경로·한도를 확인했습니다.` 버튼은 `이 범위로 시작`. 서버에 `{confirmed:true,plan_version,task_ids,limits}` 전달 후 반환 run을 렌더링한다. 권한 opt-in을 시작 버튼이 몰래 저장하지 않는다.

| 상황 | 주 행동 | 피드백/후속 |
| --- | --- | --- |
| idle/완료·유효 plan | 범위 확인 후 시작 | mutation 중 버튼 비활성, 실제 서버 수락 뒤 실행 상태 |
| running/queued | `현재 작업 후 일시정지` / `지금 중지` | pause: 현재 job 유지·다음 제출 차단. stop: 관리 job 취소 요청; 응답 전 중지 완료 표시 금지 |
| pause 요청 | 일시정지 요청됨 | 활성 job 링크/완료 대기. 반복 pause 비활성 |
| paused/interrupted | `기준 확인 후 재개` | 저장 scope·plan·checkpoint·최신 기준 확인 후 `/resume {confirmed:true}`. POST 자동 재전송 금지 |
| plan/scope 변경·stale | 갱신·범위 다시 확인 | 기존 승인으로 더 넓은 범위 실행 불가. 기존 한도 내 일상 진행에는 재승인 추가 금지 |
| human gate/필수 증거 부재 | 기존 승인/Tests 경로 | 앱 전체 개발 승인을 새로 요청하지 않고 해당 정책 게이트만 표시 |
| limit/path 위반/실패 | 중지 사유와 근거 보기 | 자동 rollback·모델 변경·반복 재시작 금지 |

stop은 중지 자체에 추가 확인을 요구하지 않는다. 브라우저 닫기·다른 탭 이동은 실행 중지로 간주하지 않는다. 승인 패널에 `백엔드에서 계속 실행됩니다. 중지는 이 화면에서 요청하세요.`를 표시한다. 실행 중 한도·scope를 편집해 즉시 적용하는 UI는 만들지 않는다. Git/배포 외부 작업은 이번 자동 진행 권한에 포함되지 않는다는 짧은 범위 문구를 승인 폼에 한 번 표시한다.

## 정상·빈·로딩·오류·연결

| 상태 | 표시와 동작 |
| --- | --- |
| 최초 로딩 | 해당 panel에 Loading `인수 정보를 불러오는 중…`. 페이지 전체를 지우지 않음 |
| 갱신 로딩 | 기존 값·문서·선택·키보드 focus 유지, `갱신 중` 텍스트. 읽기 요청 중 실행으로 추정하지 않음 |
| 분석/로드맵 없음 | Empty `아직 인수 결과가 없습니다` / `정적 정보를 갱신하면 확인된 사실과 미확인 항목을 정리합니다.` 명시 갱신 버튼 |
| task 없음 | `현재 제안된 작업이 없습니다`와 next_action/unknown 사유. 빈 배열을 완료/100%로 표현하지 않음 |
| 문서/버전 없음 | `게시된 내부 문서가 없습니다`. 원본 문서 영역은 그대로 유지 |
| 403 | ErrorBox `권한이 필요합니다`, 기존 Settings 연결. 자동 권한 확대 금지 |
| 409 stale/plan 충돌 | `계획 또는 소스 기준이 변경되었습니다`와 다시 조회. 제출한 scope 폼 보존 후 최신 버전 확인; 자동 start 재시도 금지 |
| 422 limits/schema | 필드 근처 한국어 사유와 focus 가능한 오류. 입력 값 보존 |
| 분석/모델 실패 | 마지막 게시본+실패 단계/job/사유. blocked와 NOT TESTED를 완료로 표시하지 않음 |
| 서버 연결 끊김 | `서버 연결 끊김 · 마지막 확인 {시각}`. 마지막 데이터는 과거 관측으로 보존. run 상태를 stopped로 바꾸지 않고 시작/제어 요청 비활성. `다시 조회`로 상태 복원 |
| mutation 응답 불명 | `요청 결과를 확인하지 못했습니다. 상태를 다시 조회하세요.` POST 재시도 전 GET으로 실제 run/job 확인. 중복 실행 방지 |
| 재연결/재시작 | 저장된 run·version·job/event 기준으로 복원. interrupted/paused면 명시 재개를 기다림 |

## 토큰·반응형·접근성·한국어

현재 CSS 변수를 그대로 쓴다. Light: canvas `#f5f5f2`, surface `#fff`, raised `#fafbf9`, text `#17221d`, muted `#68746c`, border `#dde3dc`, accent `#bcebd3`, success `#216344`, warning `#825913`, danger `#a32e32`. Dark: canvas `#111514`, surface `#191e1c`, raised `#222a26`, text `#ecf1ed`, muted `#a9b7ae`, border `#354039`, success `#9be0b8`, warning `#f0cd8c`, danger `#ffb4ab`. 기존 ThemeToggle/localStorage 선택을 따르므로 다크모드는 필요하며 별도 스위치를 만들지 않는다. 새 색상을 추가하지 않는다.

타이포는 현재 Inter/시스템 한국어 fallback, 경로·SHA·job ID만 monospace. 새 panel 본문/버튼/라벨 14px, 보조 근거 12px 이상, 제목 16px/600, page h2 23px를 기준으로 한다. 기존 mobile 8~10px 규칙을 새 도메인 영역에 확대 적용하지 않는다. 본문 line-height 1.6, 긴 한국어 설명 1.7. 공간 단위 4/8/12/16/24/32px, panel padding 24px(좁은 화면 16px), panel 간 20~24px, 행 padding 12~16px, radius 6px control/9px panel. 버튼·summary 실제 누름 영역은 최소 44px로 확보한다.

1100px 이하 한 열 흐름, 760px 이하 overview-aside도 한 열. DOM 읽기 순서는 인수 → 다음 작업 → 자동 진행 → 로드맵 → 내부 문서 → 기존 기록이 자연스럽게 이어지도록 한다. CSS 재배치로 탭 순서를 시각 순서와 어긋나게 만들지 않는다. 길고 좁은 승인 scope는 내부 가로스크롤 대신 줄바꿈한다. 세부 근거 테이블만 제한된 가로스크롤 허용.

상태 색과 함께 한국어 텍스트·원문 코드 제공. 기본 focus-visible 유지, details/summary 네이티브 키보드 동작 사용. 폼 label/id 연결, group은 fieldset/legend, mutation 결과 `role=status`, 실제 오류 `role=alert`, phase 변화는 `aria-live=polite`로 한 번 알린다. poll마다 전체 문서를 live 영역에 넣지 않는다. disabled 이유는 옆에 읽을 수 있는 텍스트로 제공. Modal 사용 시 기존 focus trap/Escape/복귀를 재사용한다. reduced-motion을 존중한다. 기본/보조 텍스트 4.5:1·큰 글자/중요 비문자 UI 3:1 대비가 최종 브라우저 검증 대상이다.

버튼은 2~12자 내 의미 단위(시작/일시정지/지금 중지/기준 확인 후 재개), 설명은 1~2문장/권장 100자 이내. task goal은 고정 줄 수로 자르지 않고 2~3줄 이상도 펼쳐 읽을 수 있다. 경로/해시/긴 한글·영문 혼합은 `overflow-wrap:anywhere`, 일반 문장은 한국어 단어 경계를 우선하며 필요 시 줄바꿈한다. `자동 검사 통과`, `승인 대기`, `최신 변경 미반영`이 360px 폭에서도 잘리면 안 된다. 아이콘만으로 start/pause/stop을 표현하지 않는다. 전체 SHA/오류 사유를 hover tooltip에만 숨기지 않는다.

## 검증·한계·인계

- PASS: 기존 소스/API 계약 대조. 명령 `cat`/`sed`/`head`로 위 문서와 실제 UI 파일 읽기(exit 0), `git status --short` 읽기(exit 0). 하위 AGENTS 탐색 `rg --files ... -g AGENTS.md` exit 1은 일치 파일 없음이며 루트 공통 AGENTS를 적용했다.
- NOT TESTED: 이 문서 작성 중 실제 브라우저 렌더링, 명암비 측정, 키보드·360px·다크모드, 실제 모델/자동 진행 API 실행. 정적 코드 확인을 렌더링 확인으로 보고하지 않는다.
- 프런트엔드 다음 단계: 위 기존 component/class 재사용 → API의 analysis/documents/roadmap/autonomy 연결 → 승인·제어·오류 상태 구현 → 실 브라우저에서 정상/빈/unknown/stale/권한/연결 오류·한글 길이·키보드·light/dark 검증. API `/resume`은 `autonomy-api.md`를 우선한다.
- PM 인계: 파일 소유 범위는 `docs/autonomy-design.md` 하나. STATE/project/원본 docs/프런트엔드/백엔드 수정 없음. 디자인 계약 완료, 구현/제품 QA 완료 아님. 근거 부족/계측 부재를 명시하는 방향을 선정했으며 추가 사용자 재승인 대기는 없다.
