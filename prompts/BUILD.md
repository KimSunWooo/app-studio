# 승인 후 개발 프롬프트
AGENTS.md와 대상 프로젝트의 승인 기록을 확인한다. product_planner 및 ux_designer 산출물이 승인되었는지 확인하고, 앱 디렉터리 및 인터페이스를 고정한다. mobile_developer에 구현을 위임하고 서버 필요성이 승인된 경우만 backend_developer에 별도 경로를 할당한다. 각 구현 완료 후 독립 qa_reviewer를 호출한다. QA 실패는 최대 2회의 개발-검수 반복을 수행하고 차단 결함이 남으면 보고한다. 실제 스토어 업로드는 하지 않는다.
