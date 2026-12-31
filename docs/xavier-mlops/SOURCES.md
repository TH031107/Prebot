# Prebot 출처와 검증 범위

[구현 기록](IMPLEMENTATION_RECORD.md) · [활동 기록](https://github.com/TH031107/portfolio/blob/main/docs/activities-wiki/activities/prebot/Home.md)

원본 문서, 가중치, 학습 데이터, 전체 터미널 출력, 계정 인증정보는 이 저장소에 복사하지 않는다. 사용자 제공 자료의 요약과 재확인할 위치만 남긴다.

| 출처 | 확인한 내용 | 증거의 범위 |
|---|---|---|
| 사용자 제공 Jetson 터미널 기록 | PyTorch 빌드, GPU smoke, C700·C#3 측정, SSH 연결 | 사용자 장치에서 실행된 기록. 이번 문서화에서 GPU 재실행 없음 |
| `build_torch310.sh`, CUB 패치와 관련 실행 기록 | XNNPACK 비활성화, CUB 조건 수정, 증분 빌드 | 환경 구성·문제 해결 이력 |
| `prebot_c3_final_model.zip`의 MODEL_INFO·SHA256SUMS·설정·safetensors 헤더 | 모델 식별, flow 10, 상태·Action 규격, 저장 dtype | 파일·메타데이터 검사. 작업 성공률 재평가 아님 |
| `server/prepare_c3_jetson.py`, `jetson_policy.py`, `check_c3_jetson.py` | 호환 사본, CPU→FP16→CUDA, shape·finite 검사 | 코드 검사와 사용자 GPU 실행 결과를 구분 |
| `c3_smoke_20261214T064753_306228Z.json`의 사용자 공유 출력 | 로딩 107.72초, 평균 1,737.9ms, 3회 | 가짜 입력 GPU smoke |
| `c700_kvcache10_fp16w_20261213T083226_093873Z.json`의 사용자 공유 출력 | 평균 1,311.9ms, 30회, 제한된 paired check | C700 전용 결과 |
| `rl_mini_test_eval.csv` | 4개 run·169행, iteration·성공·들기 비율 | 학습 중 평가. 저장 가중치 목록·최종 실물 성능은 없음 |
| `il_learning_rate.csv` | 109행, 30,000·100,000스텝 학습률 일정 | 학습률은 성공률이 아님 |
| W&B 화면·사용자 제공 모델 목록 | C#3 Run·Artifact와 모델 계보 | 화면·제공 설명. API 일괄 수집 완료 증거는 아님 |
| `Prebot_WandB_강화학습_MLOps_담당분담_및_구현규격_v1.md` | 역할·기록·모델 선정 규격 | 제안 문서이며 코드 반영 완료와 구분 |
| `export_prebot_wandb.py`와 실패 내보내기 | 읽기 전용 API 수집, 샘플 history·오류 표시 | 실제 시도는 인증 오류, 0 runs·완료 false |
| 팀 진로탐색학점제 결과보고서 | 시뮬 57.9%, 실물 52%, 평균 0.79초·통합 보고 | 보고 수치. 조건·판정·원 로그 보완 필요 |
| [팀 저장소 README](https://github.com/AndrewLee20/Prebot/blob/main/README.md) | 웹·API·대기열·Python 실행기 구조 | 저장소 문서는 시뮬레이션과 실제 로봇 실행을 구분 |

## 최종 C#3 식별자

- W&B 프로젝트: `prebot/prebot-rl`
- 학습 Run: `3nf2o1j4`
- 사용 체크포인트: 200
- 모델 SHA256: `1843954dd9b7bdefb4cc2e6e4981c13609d2e4891543309e3fcfb8627c829dc9`
- 모델 저장 요소: BF16 446,772,624개, FP32 3,273,552개.
- Jetson 실행: FP16 변환. BF16 저장과 FP16 추론을 혼동하지 않는다.

## 평가를 비교할 때 확인할 항목

- 평가 세트·장면·seed·반복 수·성공 및 부분 점수 정의
- 기반 모델·Run·체크포인트·가중치 해시
- 추론 정밀도·flow·이미지 처리·제어 모드
- 측정 구간·워밍업·CUDA 동기화·전력 모드
- 고정 입력 출력 비교와 실제 작업 성공률의 차이

모델 가중치나 원본 시험 로그가 없는 과거 최고점은 그래프만으로 복원하거나 배포하지 않는다.
