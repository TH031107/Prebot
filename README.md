# Prebot — 카페 컵 준비 로봇

웹 주문을 받아 SmolVLA·Jetson Xavier NX·OMX-F로 컵 준비를 지원하는 팀 프로젝트다. [AndrewLee20/Prebot](https://github.com/AndrewLee20/Prebot)을 Fork한 [TH031107/Prebot](https://github.com/TH031107/Prebot)에서 팀 원본과 Xavier·MLOps 추가 작업을 함께 관리한다.

| 부분 | 진입점 |
|---|---|
| 팀 웹·API·시뮬레이터 | [팀 통합 문서](docs/upstream/INTEGRATION_README.md), 기존 `web/`·`python/` |
| Xavier·MLOps 도구 | [XAVIER_MLOPS.md](XAVIER_MLOPS.md) |
| Jetson 환경·모델 검사 | [xavier/README.md](xavier/README.md) |
| 실험 정보 수집·관리 | [mlops/README.md](mlops/README.md) |
| 본인의 기여 설명 | [portfolio](https://github.com/TH031107/portfolio/blob/main/docs/projects/prebot/README.md) |

팀원의 학습·Web·로봇 구현과 본인의 Xavier·MLOps 기여를 구분한다. 원본 기여 이력과 라이선스를 보존한다.

지원 범위는 컵 준비이며 음료 제조 전체를 자동화한 것으로 표현하지 않는다. 모델 가중치·촬영 데이터·인증정보는 별도로 관리한다. 각 실행 문서에서 초기 검증과 최종 보고 수치를 구분한다.

팀 원본의 변경 이력과 라이선스는 유지하며, 추가 코드의 검증 범위는 각 문서에 기록한다.
