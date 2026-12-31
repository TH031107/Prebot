# 제작 시 검증 기록

기준일: 2026-12-04. 아래는 제작 환경에서 수행한 검사이며 Jetson 빌드 성공 기록이 아닙니다.

- Windows 로컬 Python: `check_plan.py`, `verify_runtime.py` 구문 컴파일 통과.
- 단위 테스트 7건 통과: GPU wheel 교체 방지 3건, CUB 조건문 수정/재적용/불명확한 원본 거부/다른 변경 거부 4건.
- 임시 Git 저장소로 CUB 패치 CLI 통합 검사 통과: 원본 백업, 적용, 재적용, 읽기 전용 확인, 관계없는 소스 변경 거부.
- Git Bash: `bash -n build_torch310.sh` 구문 검사 통과. 스크립트는 실행하지 않음.
- 공식 LeRobot v0.4.4의 Python, torch, torchvision, setuptools, CMake, packaging, Transformers 요구 범위에 핵심 버전 선택을 대조함.
- 패키징 과정에서 ZIP 무결성, 필수 파일, UTF-8 및 LF 줄바꿈을 검사함.

수행하지 않은 항목: Jetson 시스템 패키지 설치, 전체 의존성 해결, PyTorch/torchvision 컴파일, CUDA 11.4 호환성 검증, GPU smoke test, 모델 로딩 및 Action 생성.

사용자 보고: Jetson에서 XNNPACK/SVE2 컴파일 오류와 CUB 1.12.1 네임스페이스 오류가 발생했습니다. 후자의 수정은 조건문 패치 후보이며 아직 해당 CUDA 파일 컴파일 성공을 보고받지 않았습니다.

핵심 버전 지정은 전이 의존성 전체를 고정한 lock이 아니며, Xavier GPU 빌드 성공을 보장하지 않습니다.
