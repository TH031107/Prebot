# Prebot — Xavier와 MLOps 실행 도구

이 파일은 본인 Fork에 추가한 Xavier·MLOps 작업의 진입점이다. 프로젝트의 웹·API·시뮬레이터 원본과 기여 이력은 [AndrewLee20/Prebot](https://github.com/AndrewLee20/Prebot)에 있다. 원본은 팀 저장소로 보존하고, 이 Fork에서 Xavier·MLOps 실행 도구를 추가 관리한다.

| 위치 | 내용 |
|---|---|
| `xavier/build/` | Python 3.10 CUDA PyTorch 빌드 키트와 CUB 패치·검증 |
| `xavier/server/` | C#3 호환 사본 준비·FP16 로더·가짜 입력 GPU 검사 |
| `xavier/README.md` | 장치 실행 준비와 검증 범위 |
| `mlops/` | W&B 읽기 전용 정보 수집·실험 관리 규격 |
| `integration/transport_test/` | 실제 모델·로봇을 구동하지 않는 주문 API 전송 시험 |
| `docs/xavier-mlops/` | 문제 해결·측정·출처 문서 |

## 코드와 포트폴리오의 분리

- 본 Prebot 저장소: 프로젝트 코드, 설정 예시, 실행 절차, 검증 근거.
- [portfolio](https://github.com/TH031107/portfolio): 본인이 맡은 Xavier·MLOps 역할, 문제 해결과 판단, 확인한 성과 및 배운 점.
- 팀원의 학습·웹·로봇 제어를 본인 단독 구현으로 표현하지 않는다.
- AI가 보조한 스크립트·문서와 사용자가 장치에서 실행한 이력을 구분한다.

## 검증 범위

기존 사용자 실행 로그에서 CUDA PyTorch 빌드·GPU 기본 연산·C#3 Action 생성과 초기 추론 측정이 확인되었다. 이 묶음을 정리하는 동안 Jetson·ROS·실물 로봇을 재실행하지 않았다.

모델 가중치·실물 촬영 데이터·팀 HWP 보고서·개인정보·접속 비밀값은 포함하지 않는다. 환경을 새 장치에 설치하거나 로봇을 작동시키기 전 각 실행 문서와 모델·장치 규격을 확인해야 한다.
