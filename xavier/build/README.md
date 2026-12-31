> 보존한 2026-12-03 초기 키트 문서입니다. 아래 미검증 표시는 작성 당시 상태입니다. 이후 사용자 실행의 빌드·GPU 검사 결과와 이번 코드 묶음 정리에서 재실행하지 않은 범위는 [구현 기록](../../docs/xavier-mlops/IMPLEMENTATION_RECORD.md)에 구분했습니다.

# Prebot Xavier PyTorch 빌드 키트 v2

작성일: 2026-12-03. 기존 `xavier_torch_build.zip`을 검토하여 새로 구성한 키트입니다.

**상태: 의존성 버전과 환경 분리를 수정한 실험용 키트입니다. Xavier에서 컴파일·GPU 실행·SmolVLA 추론에 성공한 배포본이 아닙니다.** 특히 CUDA 11.4에서 PyTorch 2.6.0의 전체 컴파일 성공은 미검증입니다. 버전 숫자를 맞추는 것만으로 성공이 보장되지 않습니다.

## 1. 무엇이 바뀌었나

| 항목 | 기존 ZIP | 새 키트 |
|---|---|---|
| PyTorch | 2.2.2 | 2.6.0 |
| torchvision | 0.17.2 | 0.21.0 |
| LeRobot | 기존 설치를 그대로 이용 | 0.4.4 지정 |
| Transformers | 기존 설치에 의존 | 4.57.6 지정 |
| CMake | 3.18 이상, 3.28 미만 | 3.31.10 |
| setuptools | 70 미만 | 75.3.4 |
| packaging | 미고정 | 24.2 |
| NumPy | 2 미만 | 2.2.6 |
| OpenCV headless | import 실패 시에만 낮춤 | 4.12.0.88 |
| 병렬 컴파일 | 기본 3개 | 기본 1개 |
| 환경 | 기존 모델 환경 안에서 빌드·설치 | 새 빌드 환경·실행 환경 분리 |
| 시스템 설정 | Swap·전력 모드·클럭 자동 변경 | 자동 변경 없음 |
| 성공 검사 | 행렬곱·NMS·클래스 import | NumPy 연결·행렬곱·NMS·SDPA·클래스 import |

PyTorch 2.6.0과 torchvision 0.21.0은 공식 대응 조합이며 LeRobot 0.4.4의 명시된 범위를 만족합니다. CMake·setuptools도 같은 범위를 만족하도록 정했습니다. NumPy 2.2.6은 기존의 OpenCV·rerun-sdk NumPy 2 요구사항을 고려한 선택이며, PyTorch도 이 NumPy로 새로 빌드합니다. 기존의 NumPy 1.x 기반 2.2.2 wheel에 적용하는 설정이 아닙니다.

핵심 패키지는 constraints.txt로 고정합니다. 모든 전이 의존성의 완전한 lock은 아니므로 ARM64용 패키지 제공 여부·추가 시스템 라이브러리 문제로 설치가 실패할 수 있습니다. 실제 해결된 버전은 단계별 freeze 파일로 기록합니다.

## 2. 기존 작업 보호 및 저장공간

기존 `~/torch-build`, `~/torch-build-kit`, `~/prebot-model-checks/smolvla310-env`, `~/prebot/torch-env`, `~/prebot-order-api/.venv`는 수정·삭제하지 않습니다. 원본 ZIP도 유지합니다.

새 기본 작업 폴더:

```text
~/prebot-torch260/
  envs/build/       Python 3.10 빌드 전용 가상환경
  envs/runtime/     Python 3.10 LeRobot/SmolVLA 실행 환경
  src/pytorch/     PyTorch v2.6.0 소스·중간 결과
  src/vision/      torchvision v0.21.0 소스·중간 결과
  wheels/          완성된 wheel (다음 단계 실패 전에도 보관)
  logs/            단계별 UTC 타임스탬프 로그
  manifests/       소스 커밋, wheel SHA256, 환경 freeze, 설치 계획, 검사 결과
```

**현재 확인한 23GB 여유 공간으로 새 빌드를 바로 시작하지 마세요.** 새 작업 폴더에는 최소 30GiB 여유를 검사하며, 실제 최대 사용량을 보증하는 숫자는 아닙니다. 추가 디스크 Swap이 필요하면 그만큼 더 확보해야 합니다. 외장 SSD의 전용 폴더를 WORK로 지정하는 방법도 가능합니다. 기존 2.2.2 소스는 자동으로 지우거나 재사용하지 않습니다.

```bash
# 예시입니다. 실제로 마운트된 SSD의 쓰기 가능한 전용 경로로 바꾸세요.
export WORK=/실제/SSD/마운트경로/prebot-torch260
```

이 값을 지정했다면 모든 단계와 새 SSH/tmux 셸에서도 동일하게 설정해야 합니다. CUDA toolkit이나 기존 libpython을 변경·이동하는 명령은 포함하지 않았습니다.

기존 빌드가 실행 중일 때 새 빌드를 동시에 실행하지 마세요. preflight는 대표적인 컴파일 프로세스를 발견하면 중지하지만, 모든 외부 빌드 감지를 보장하지는 않습니다.

## 3. 실행 순서

Windows에서 이 ZIP을 Jetson으로 복사하고, Jetson의 별도 키트 폴더에 압축을 풉니다. 아래 `unzip`은 프로그램이 설치돼 있을 때 사용하는 예시이며 키트 추출만 합니다.

```bash
mkdir -p ~/prebot-kit-v2
unzip ~/Prebot_Xavier_Torch_Build_v2.zip -d ~/prebot-kit-v2
cd ~/prebot-kit-v2/xavier_torch_build_v2
```

다른 가상환경이 활성화돼 있어도 대상 Python의 절대 경로로 환경을 생성합니다. 기존 환경에 pip 설치하지 않습니다.

### 3-1. preflight: 장치 상태만 확인

```bash
bash build_torch310.sh preflight
```

Jetson ARM64·L4T R35·Python 3.10·CUDA 컴파일러·Python 헤더·cuDNN 런타임/개발 패키지·메모리·Swap·디스크·진행 중인 컴파일을 검사합니다. CUDA 11.4 지원을 인증하는 검사는 아닙니다. 정상 출력 후 공간 부족 등으로 중지될 수 있으며 이 단계는 설치하지 않습니다.

현재 Python 기본 경로는 `~/.local/bin/python3.10`입니다. 필요하면 다음과 같이 명시합니다.

```bash
export PYTHON310=/home/imes-nx3/.local/bin/python3.10
```

### 3-2. prepare-system: 개발 패키지만 설치

```bash
bash build_torch310.sh prepare-system
```

`apt-get update` 및 build-essential, git, pkg-config, OpenBLAS, JPEG/PNG/zlib 개발 패키지 설치를 요청합니다. 시스템 변경 단계이므로 sudo가 필요합니다. `apt-get install` 제안 내용을 확인하고 진행하세요. NVIDIA 패키지 제거·예상 밖 변경이 제안되면 취소하고 원인을 확인하세요. CUDA·드라이버·전력 모드·Swap을 자동 변경하지 않습니다.

메모리가 부족하면 단순히 재시도하지 말고 실제 디스크 Swap을 별도로 계획하세요. 기존 zram은 디스크 Swap과 다릅니다. 이 키트는 `/swapfile_torch`를 생성·초기화·삭제하지 않습니다. 기존 Swap 파일이 재부팅 후 디스크에 남아 있을 수도 있으므로 공간을 중복 계산하지 마세요.

### 3-3. build: 두 wheel 생성

```bash
tmux new -s prebot260
```

새 화면에서 키트 폴더로 이동하고 (외장 디스크 사용 시 WORK도 설정) 실행합니다.

```bash
cd ~/prebot-kit-v2/xavier_torch_build_v2
MAX_JOBS=1 bash build_torch310.sh build
```

빌드용 새 가상환경에 도구를 설치하고 소스 태그를 검사한 뒤 PyTorch, torchvision을 순서대로 빌드합니다. 새 2.6.0 빌드이며 기존 2.2.2의 15% 결과를 이어 쓰지 않습니다. 각 wheel은 생성 직후 보관합니다. 잘못된 소스 태그나 tracked 소스 변경을 발견하면 중지합니다.

SSH를 끊고 싶으면 `Ctrl+B`를 누른 뒤 손을 떼고 `D`를 누릅니다. 다른 컴퓨터에서 `tmux attach -t prebot260`으로 확인할 수 있습니다. 다른 사용자의 화면을 강제로 떼는 `-d`는 사용하지 않습니다. 키트는 타임스탬프 로그를 자동 기록하므로 추가 tee가 필요 없습니다.

빌드가 실패하면 마지막 로그를 확인하세요. 중간 결과와 wheel을 자동 삭제하지 않습니다. 원인 해결 후 같은 WORK와 설정으로 `build`를 다시 실행하면 기존 중간 결과를 활용합니다. 컴파일러·CUDA·옵션을 바꿨다면 같은 중간 결과를 무조건 재사용하지 마세요.

새 빌드 최소 여유는 30GiB, 이 키트에서 생성한 build.ninja가 있는 재개는 최소 8GiB를 검사합니다. 모두 시작 시점 계획치이며 실시간 용량 보장은 아닙니다. 다른 터미널에서 `df -h`, `free -h`, 로그를 확인하세요. 전원이 꺼지면 빌드는 중지됩니다.

### 3-4. install: 새 모델 환경 구성

```bash
bash build_torch310.sh install
```

새 runtime 환경에 로컬 wheel을 설치하고 LeRobot/SmolVLA 의존성을 해결합니다. 먼저 pip dry-run 계획을 저장하고, 그 계획이 torch/torchvision을 다시 설치하려 하면 거부합니다. 다른 의존성은 constraints를 지키며 정상 해결합니다. 모든 패키지에 무조건 `--no-deps`를 붙여 누락을 숨기지 않습니다. `pip check`가 실패하면 설치 성공으로 표시하지 않습니다.

ARM64에 맞는 av 등 의존성의 wheel이 없으면 별도 소스 빌드·시스템 라이브러리가 필요할 수 있습니다. 오류를 무시하거나 LeRobot 요구사항을 강제로 낮추지 말고 로그로 판단하세요.

### 3-5. verify: 작은 GPU 연산 및 import 검사

```bash
bash build_torch310.sh verify
```

GPU 아키텍처 7.2, NumPy↔torch, FP16 GPU 행렬곱, CUDA NMS, SDPA, SmolVLA 클래스 import를 검사합니다. 실패하면 비정상 종료하며 성공으로 표시하지 않습니다. **여기서 성공해도 모델 가중치 로딩·Action 생성·속도·로봇 동작 검증은 완료되지 않습니다.**

실제 모델 검증은 다음 새 Python으로 실행해야 합니다.

```bash
~/prebot-torch260/envs/runtime/bin/python --version
```

WORK를 바꿨다면 `$WORK/envs/runtime/bin/python`입니다. 가중치/카메라 키/state/action 차원·전처리·dataset stats를 맞춘 별도 테스트가 필요합니다. 기존 benchmark 키트는 이 ZIP에서 검토하거나 포함하지 않았으므로 자동 실행하지 않습니다.

### 3-6. microSD만 사용하는 경우의 제한된 공간 구성

기존 빌드와 비활성 10GiB Swap을 사용자가 삭제한 뒤 약 34GiB 여유가 확인된 경우, 별도 4GiB 디스크 Swap을 마련하고 아래 값을 **같은 셸과 새 tmux 셸에서도** 설정하여 사용할 수 있습니다.

```bash
export MIN_FRESH_FREE_GIB=26
export MAX_JOBS=1
```

이는 새 빌드 시작 시 최소 여유를 26GiB로 낮추는 제한된 공간용 설정입니다. 30GiB 기본값이나 26GiB 값 모두 공식 PyTorch 최소 요구량이 아니며, 컴파일 성공/최대 사용량 보장은 없습니다. 실제 메모리 부족이나 디스크 부족이 생기면 중지하고 원인을 확인해야 합니다. Swap은 별도로 생성·활성화하며 키트는 자동 관리하지 않습니다. 해당 파일은 재부팅 후에도 디스크 공간을 차지하고, `/etc/fstab`에 등록하지 않으면 재활성화가 필요합니다.

이 구성을 선택하면 `preflight`, `prepare-system`, `build`에서 동일한 MIN_FRESH_FREE_GIB 값을 사용하세요. 다른 터미널에서 `df -h ~`와 `free -h`를 확인하며, 루트 여유가 5GiB 아래로 내려가면 빌드 터미널에서 Ctrl+C로 중단하는 것을 권장합니다. 디스크가 완전히 찰 때까지 기다리지 마세요.

## 4. 제한과 실패 대응

- CUDA 11.4에서 PyTorch 2.6.0이 성공한다는 근거로 배포한 키트가 아닙니다. 공식 패키지 의존성 충돌을 제거한 후보 조합입니다. CUDA 관련 컴파일 오류가 나면 지원 조합·패치·대체 실행 방식을 검토해야 하며 무작정 재실행하지 마세요.
- Xavier에서 지원하지 않는 fused attention 경로는 비활성화합니다. 성능은 실제 모델로 측정해야 합니다. 분산 기능도 비활성화하므로 모델 라이브러리가 해당 기능을 요구하면 실패할 수 있습니다.
- GCC 9.4에서 XNNPACK의 SVE2 컴파일 옵션 오류가 보고되어 `USE_XNNPACK=0`을 적용했습니다. CPU 최적화 백엔드 하나를 제외하며 CUDA/cuDNN은 유지합니다. `setup.py --cmake bdist_wheel`로 CMake 설정을 재생성하여 기존 캐시에도 옵션을 반영합니다. 일부 오브젝트는 재컴파일될 수 있습니다. 이 수정 이후 실제 Jetson 재빌드는 아직 검증하지 않았습니다.
- 2026-12-04 보고 오류 대응: CUDA 11.4의 CUB 1.12.1인데 `-DCUB_WRAPPED_NAMESPACE=at_cuda_detail`이 전달되는 상태가 확인됐습니다. 이 기능은 CUB 1.13.1부터 지원되므로 `cub_definitions.cuh`의 조건에 버전 검사를 추가하는 실험적 패치를 포함했습니다. 원본 헤더/patch/SHA256을 manifests에 기록하고 임의의 다른 소스 변경은 거부합니다. 설치된 CUDA 헤더는 수정하지 않습니다. 전체 빌드 전 `ninja -C ~/prebot-torch260/src/pytorch/build -j1 caffe2/CMakeFiles/torch_cuda.dir/__/aten/src/ATen/cuda/cub-RadixSortKeys.cu.o`로 해당 파일을 먼저 확인하세요. build 가상환경의 ninja를 사용해야 합니다. 패치가 실제 파일의 컴파일 또는 전체 GPU 실행을 해결했는지는 아직 미검증입니다.
- 성공한 wheel을 보존하고, 전체 GPU 검증·모델 검증 전에 기존 소스/환경을 삭제하지 마세요.
- TurboVLA 전용 키트가 아닙니다. 현재 후보 torch는 일부 최소 요구사항을 충족할 수 있지만 TurboVLA·DINOv3 실행 성공이나 데이터/로봇 호환을 보장하지 않습니다.
- 모델 환경을 바꿔도 웹 주문용 `.venv`는 바꾸지 않습니다. 주문↔모델 프로그램 연결은 별도 작업입니다.
- 이후 패키지를 추가할 때도 constraints.txt를 사용하고 dry-run 계획과 pip check를 확인하세요. 환경 변경 전에 freeze를 보관하세요. 로컬 wheel이 대체되지 않도록 검토해야 합니다.

## 5. 근거 및 검증 범위

- LeRobot 0.4.4 의존성: https://github.com/huggingface/lerobot/blob/v0.4.4/pyproject.toml
- PyTorch/torchvision 대응: https://pytorch.org/get-started/previous-versions/
- PyTorch 2.6 소스 빌드 옵션: https://github.com/pytorch/pytorch/blob/v2.6.0/setup.py
- torchvision 0.21 소스: https://github.com/pytorch/vision/blob/v0.21.0/setup.py

이 키트 제작 환경은 Windows입니다. Bash 구문·Python 구문·로컬 GPU wheel 대체 방지 검사를 확인하며, 테스트 결과는 VALIDATION.md를 참고하세요. NVIDIA 패키지 설치·Jetson 접속·소스 다운로드·실제 컴파일·모델 실행은 제작 과정에서 수행하지 않습니다.
