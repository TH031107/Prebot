# Xavier 실행 환경과 C#3 검사

CUDA 11.4가 설치된 Xavier NX에서 확인했던 Python 3.10.22·PyTorch 2.6.0·torchvision 0.21.0·LeRobot 0.4.4·Transformers 4.57.6 구성을 기록한다. 일반 PC에 Jetson용 패키지를 그대로 설치하는 절차가 아니다.

## 빌드 키트

`build/README.md`와 `build/VALIDATION.md`를 먼저 읽는다. 빌드와 실행 환경을 분리하고 기존 소스·로그·중간 산출물을 보존한다. 기본 점검 명령:

```bash
bash build/build_torch310.sh preflight
```

이 문서가 드라이버·전력 모드·Swap·모터 설정을 자동 변경하라는 의미는 아니다. 전체 소스 빌드는 장시간과 저장공간을 요구한다.

## C#3 준비

다음 파일은 Git에 포함하지 않으며, 팀에서 제공한 모델과 기존 실행 키트에서 준비한다.

- 원본 `prebot_c3_final_model.zip`
- 기존 실행 키트의 `assets/smolvla/vlm/` 전체 폴더
- 필요 패키지가 설치된 Jetson 런타임

VLM 폴더를 이 문서와 같은 디렉터리의 `assets/smolvla/vlm/`에 배치한다. 토크나이저와 정규화 파일은 모델 ZIP 및 호환 사본에 있어야 한다. 아무 모델이나 대신 다운로드해서 사용하는 절차가 아니다.

### 1. 호환 사본 생성

Jetson에서 이 저장소의 루트로 이동하고, 실제 파일 위치에 맞춰 실행한다.

```bash
source ~/prebot-torch260/envs/runtime/bin/activate
python xavier/server/prepare_c3_jetson.py \
  --archive ~/prebot-c3-check/prebot_c3_final_model.zip \
  --output ~/prebot-c3-check/c3_compat044
```

출력 디렉터리가 이미 있으면 덮어쓰지 않고 종료한다. 이 변환기는 검토한 C#3의 가중치 해시에 한정되어 있다. 기존 호환 사본을 삭제하라는 뜻이 아니다.

### 2. 가짜 입력 GPU 검사

```bash
HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 \
python -u xavier/server/check_c3_jetson.py \
  --model ~/prebot-c3-check/c3_compat044 \
  --warmup 1 --runs 3
```

검사는 실제 로봇이나 주문 서버를 호출하지 않는다. `xavier/runs/`에 결과를 저장한다. flow 10·512 패딩·FP16 실행이며, 상태 7차원·출력 16×6과 유한값을 검사한다.

GPU smoke 통과, 고정 입력 출력 일치, 지연시간 합격, 실물 작업 성공은 다른 검증이다. 초기 C#3 공유 로그의 3회 평균은 약 1.74초였다. 팀 최종보고서의 후속 0.79초는 측정 조건·원 로그가 별도로 필요하다.

## 로봇 연결

이 GPU 검사만으로 OMX를 작동시키지 않는다. 카메라·관절 상태·그리퍼 전류·명령 토픽·제어 모드는 Robot 담당자의 실행 키트와 맞춰야 한다. 원격 PC 방식에서 Xavier USB 직결 방식으로 변경한 이력은 `../docs/xavier-mlops/` 문서를 참고한다.
