# 지역별 집값 주간 비교

웹페이지: https://claude.ai/artifact/UfTNZCm5d7FEKyfYqYe5gz

- `index.html`: 화면
- `data/`: 화면이 읽는 자료
- `pipeline/`: 갱신 코드와 시험, 설계 메모(DESIGN.md)

## 자료가 갱신되는 순서

1. 매주 금·토 오전에 예약 작업이 웹페이지의 자료를 갱신한다. 이때 최근 3주의 정부 발표를 읽고(`pipeline/read_gov.py`) 주요한 새 부동산 대책을 더한다(`pipeline/add_policy.py`).
2. 이어서 다른 예약 작업이 페이지의 `weekly.json`, `prices.json`, `meta.json`, `events.json`을 이 저장소의 `data/`에 저장한다(`pipeline/save_repo.py`).

자료의 기준은 웹페이지다. 저장소에서 파일을 고쳐도 페이지에는 저절로 반영되지 않는다.
