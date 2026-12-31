#!/usr/bin/env bash
# Experimental Xavier/JetPack 5 source build. No remote actions on extraction.
set -euo pipefail
trap 'echo "FAILED at line $LINENO. Preserve sources and logs; no automatic cleanup." >&2' ERR
KIT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
WORK="${WORK:-$HOME/prebot-torch260}"
PYTHON310="${PYTHON310:-$HOME/.local/bin/python3.10}"
MAX_JOBS="${MAX_JOBS:-1}"
MIN_FRESH_FREE_GIB="${MIN_FRESH_FREE_GIB:-30}"
CUDA_HOME="${CUDA_HOME:-/usr/local/cuda}"
CONSTRAINTS="$KIT/constraints.txt"
ACTION="${1:-help}"
die() { echo "ERROR: $*" >&2; exit 1; }
require() { command -v "$1" >/dev/null || die "Missing command: $1"; }
case "$ACTION" in
  preflight|prepare-system|build|install|verify) ;;
  *) printf '%s\n' 'Usage: bash build_torch310.sh {preflight|prepare-system|build|install|verify}' \
       'Read README.md first. Default work folder: ~/prebot-torch260.'; exit 0 ;;
esac
[[ "$WORK" = /* && "$WORK" != / && "$WORK" != "$HOME" ]] || die 'WORK must be a dedicated absolute path'
[[ "$MAX_JOBS" =~ ^[1-9][0-9]*$ ]] || die 'MAX_JOBS must be positive'
[[ "$MIN_FRESH_FREE_GIB" =~ ^[1-9][0-9]*$ ]] || die 'MIN_FRESH_FREE_GIB must be positive'
[[ -x "$PYTHON310" ]] || die "Python not found: $PYTHON310"
"$PYTHON310" -c 'import sys, ssl, sqlite3, venv; assert sys.version_info[:2] == (3,10)'
[[ "$(uname -m)" = aarch64 && -f /etc/nv_tegra_release ]] || die 'Run on Jetson ARM64 only'
grep -q 'R35 ' /etc/nv_tegra_release || die 'This kit targets L4T R35 only'
[[ -x "$CUDA_HOME/bin/nvcc" ]] || die "nvcc missing: $CUDA_HOME"
# Avoid inherited venv and source paths changing imports or package resolution.
unset PYTHONPATH PYTHONHOME PIP_TARGET PIP_PREFIX PIP_USER PYTORCH_EXTRA_INSTALL_REQUIREMENTS
export PYTHONNOUSERSITE=1 PIP_DISABLE_PIP_VERSION_CHECK=1
BP="$WORK/envs/build/bin/python"
RP="$WORK/envs/runtime/bin/python"

disk_check() {
  local base="$WORK" minimum="$MIN_FRESH_FREE_GIB"
  while [[ ! -d "$base" ]]; do base="$(dirname "$base")"; done
  # A managed resume already consumed source/intermediate space. Never count the
  # old 2.2.2 tree as a resume of this 2.6.0 tree.
  if [[ -f "$WORK/.prebot-kit-v2" && -f "$WORK/src/pytorch/build/build.ninja" ]]; then minimum=8; fi
  local available
  available=$(df -Pk "$base" | awk 'END {print $4}')
  echo "Available KiB=$available; required free GiB=$minimum (planning threshold, not a guarantee)"
  (( available >= minimum * 1024 * 1024 )) || die 'Insufficient disk. Do not delete the old build automatically; use more storage.'
}
preflight() {
  require gcc; require g++; require git; require flock
  head -1 /etc/nv_tegra_release
  "$CUDA_HOME/bin/nvcc" --version
  gcc --version | head -1
  free -h
  swapon --show
  df -h "$HOME"
  "$PYTHON310" - <<'PY'
import sysconfig
from pathlib import Path
p = Path(sysconfig.get_path('include')) / 'Python.h'
print('Python.h:', p, p.is_file())
assert p.is_file(), 'Python development header missing'
PY
  dpkg-query -W -f='${Package}\t${Version}\n' libcudnn8 libcudnn8-dev || die 'cuDNN runtime/development packages required'
  for process in nvcc cc1plus cicc ptxas ninja; do
    if pgrep -x "$process" >/dev/null; then die "Another compiler process is active: $process. Coordinate first."; fi
  done
  echo 'No swap, power mode, clocks, CUDA symlink or drivers will be changed by this kit.'
  echo 'CUDA 11.4 + PyTorch 2.6.0 remains UNVERIFIED; a build failure may require a different approach.'
  disk_check
}
if [[ "$ACTION" = preflight ]]; then preflight; exit 0; fi
if [[ "$ACTION" = prepare-system ]]; then
  preflight
  sudo apt-get update
  # Deliberately no -y: inspect the proposed system package changes.
  sudo apt-get install --no-install-recommends build-essential git pkg-config \
    libopenblas-dev libjpeg-dev libpng-dev zlib1g-dev
  exit 0
fi

if [[ "$ACTION" = build ]]; then preflight; fi
if [[ -d "$WORK" && ! -f "$WORK/.prebot-kit-v2" ]]; then
  [[ -z "$(find "$WORK" -mindepth 1 -maxdepth 1 -print -quit)" ]] || die 'WORK is not an empty/managed kit directory'
fi
mkdir -p "$WORK"
WORK="$(cd "$WORK" && pwd -P)"
BP="$WORK/envs/build/bin/python"; RP="$WORK/envs/runtime/bin/python"
exec 9>"$WORK/.kit.lock"
flock -n 9 || die 'Another kit command is already running'
touch "$WORK/.prebot-kit-v2"
mkdir -p "$WORK/logs" "$WORK/wheels" "$WORK/manifests" "$WORK/envs" "$WORK/src"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
exec > >(tee -a "$WORK/logs/$ACTION-$STAMP.log") 2>&1
echo "Action=$ACTION Work=$WORK UTC=$STAMP"

make_env() {
  local name="$1"
  if [[ ! -d "$WORK/envs/$name" ]]; then "$PYTHON310" -m venv "$WORK/envs/$name"; fi
  "$WORK/envs/$name/bin/python" -c 'import sys; assert sys.version_info[:2] == (3,10)'
}
clone_tag() {
  local repo="$1" folder="$2" tag="$3"
  [[ -d "$folder" ]] || git clone --branch "$tag" --depth 1 "$repo" "$folder"
  [[ "$(git -C "$folder" rev-parse HEAD)" = "$(git -C "$folder" rev-parse "$tag^{commit}")" ]] || die "Wrong checkout: $folder"
  # Building writes generated files. Only tracked source changes are rejected.
  if ! git -C "$folder" diff --quiet HEAD; then
    # Allow only the exact, recorded CUB compatibility experiment, not arbitrary edits.
    if [[ "$folder" = "$WORK/src/pytorch" ]]; then
      "$PYTHON310" "$KIT/patch_cub_namespace.py" --root "$folder" --check
    else
      die "Tracked source changes detected: $folder"
    fi
  fi
  git -C "$folder" submodule update --init --recursive --depth 1
  git -C "$folder" rev-parse HEAD
}
wheel_for() {
  local pattern="$1" matches=()
  mapfile -t matches < <(find "$WORK/wheels" -maxdepth 1 -type f -name "$pattern" | sort)
  [[ ${#matches[@]} -eq 1 ]] || die "Need exactly one wheel: $pattern"
  printf '%s\n' "${matches[0]}"
}
copy_wheel() {
  local src="$1" pattern="$2" matches=()
  mapfile -t matches < <(find "$src/dist" -maxdepth 1 -type f -name "$pattern" | sort)
  [[ ${#matches[@]} -eq 1 ]] || die "Expected exactly one newly built wheel in $src/dist"
  cp -p -- "${matches[0]}" "$WORK/wheels/"
}

if [[ "$ACTION" = build ]]; then
  for package in libopenblas-dev libjpeg-dev libpng-dev zlib1g-dev; do
    [[ "$(dpkg-query -W -f='${Status}' "$package" 2>/dev/null)" = 'install ok installed' ]] || die "Install system dependency first: $package"
  done
  make_env build
  "$BP" -m pip install 'pip==25.0.1'
  "$BP" -m pip install -c "$CONSTRAINTS" setuptools wheel cmake ninja packaging numpy pyyaml \
    'typing-extensions>=4.10' sympy filelock jinja2 networkx fsspec requests six pillow \
    astunparse psutil 'optree>=0.13'
  export PATH="$WORK/envs/build/bin:$CUDA_HOME/bin:$PATH" CUDA_HOME MAX_JOBS
  export CMAKE_PREFIX_PATH="$WORK/envs/build" BLAS=OpenBLAS
  export USE_CUDA=1 USE_CUDNN=1 TORCH_CUDA_ARCH_LIST=7.2
  export USE_NCCL=0 USE_DISTRIBUTED=0 USE_MPI=0 USE_GLOO=0 USE_TENSORPIPE=0
  export USE_FBGEMM=0 USE_KINETO=0 USE_NNPACK=0 USE_QNNPACK=0 USE_PYTORCH_QNNPACK=0
  # GCC 9.4 cannot compile the SVE2 kernels selected by bundled XNNPACK.
  # This disables a CPU backend, not CUDA or cuDNN.
  export USE_XNNPACK=0
  export USE_MKLDNN=0 USE_ITT=0 BUILD_TEST=0 USE_CUSPARSELT=0
  export USE_FLASH_ATTENTION=0 USE_MEM_EFF_ATTENTION=0
  export PYTORCH_BUILD_VERSION=2.6.0 PYTORCH_BUILD_NUMBER=1
  clone_tag https://github.com/pytorch/pytorch.git "$WORK/src/pytorch" v2.6.0
  "$PYTHON310" "$KIT/patch_cub_namespace.py" --root "$WORK/src/pytorch"
  git -C "$WORK/src/pytorch" rev-parse HEAD > "$WORK/manifests/torch.commit"
  "$CUDA_HOME/bin/nvcc" --version > "$WORK/manifests/cuda.txt"
  printf '%s\n' "MAX_JOBS=$MAX_JOBS CUDA_HOME=$CUDA_HOME ARCH=7.2 USE_XNNPACK=0" > "$WORK/manifests/build-settings.txt"
  if ! compgen -G "$WORK/wheels/torch-2.6.0-*.whl" >/dev/null; then
    # Environment changes alone do not invalidate PyTorch's CMakeCache.txt.
    # Regenerate configuration while preserving compiled object files.
    (cd "$WORK/src/pytorch"; "$BP" setup.py --cmake bdist_wheel)
    copy_wheel "$WORK/src/pytorch" 'torch-2.6.0-*.whl'
  fi
  TORCH_WHL="$(wheel_for 'torch-2.6.0-*.whl')"
  # Wheels are archived BEFORE installation and testing, including partial success.
  sha256sum "$TORCH_WHL" > "$WORK/manifests/torch.sha256"
  cd "$WORK"
  "$BP" -m pip install --no-deps "$TORCH_WHL"
  "$BP" -I -c 'import torch; assert torch.cuda.is_available(); x=torch.ones(2,2,device="cuda"); print(x@x); torch.cuda.synchronize()'
  clone_tag https://github.com/pytorch/vision.git "$WORK/src/vision" v0.21.0
  git -C "$WORK/src/vision" rev-parse HEAD > "$WORK/manifests/vision.commit"
  export FORCE_CUDA=1 BUILD_VERSION=0.21.0 PYTORCH_VERSION=2.6.0
  export TORCHVISION_USE_FFMPEG=0 TORCHVISION_USE_VIDEO_CODEC=0 TORCHVISION_USE_NVJPEG=0
  if ! compgen -G "$WORK/wheels/torchvision-0.21.0-*.whl" >/dev/null; then
    (cd "$WORK/src/vision"; "$BP" setup.py bdist_wheel)
    copy_wheel "$WORK/src/vision" 'torchvision-0.21.0-*.whl'
  fi
  TV_WHL="$(wheel_for 'torchvision-0.21.0-*.whl')"
  sha256sum "$TV_WHL" > "$WORK/manifests/vision.sha256"
  "$BP" -m pip install --no-deps "$TV_WHL"
  "$BP" -m pip freeze > "$WORK/manifests/build.freeze.txt"
  echo 'BUILD COMPLETE. Model runtime is not installed or verified yet.'
elif [[ "$ACTION" = install ]]; then
  TORCH_WHL="$(wheel_for 'torch-2.6.0-*.whl')"
  TV_WHL="$(wheel_for 'torchvision-0.21.0-*.whl')"
  (cd "$WORK"; sha256sum -c manifests/torch.sha256; sha256sum -c manifests/vision.sha256)
  make_env runtime
  "$RP" -m pip install 'pip==25.0.1'
  "$RP" -m pip install -c "$CONSTRAINTS" setuptools wheel cmake packaging numpy
  "$RP" -m pip install --no-deps "$TORCH_WHL" "$TV_WHL"
  # Resolve all runtime dependencies with constraints; never use blanket --no-deps.
  "$RP" -m pip install --dry-run --report "$WORK/manifests/runtime-plan.json" \
    -c "$CONSTRAINTS" 'lerobot[smolvla]==0.4.4' opencv-python-headless sympy
  "$RP" "$KIT/check_plan.py" "$WORK/manifests/runtime-plan.json"
  "$RP" -m pip install -c "$CONSTRAINTS" 'lerobot[smolvla]==0.4.4' opencv-python-headless sympy
  "$RP" -m pip check
  "$RP" -m pip freeze > "$WORK/manifests/runtime.freeze.txt"
  "$RP" -m pip inspect > "$WORK/manifests/runtime.inspect.json"
  echo 'INSTALL COMPLETE. Run verify separately; model inference is not yet verified.'
elif [[ "$ACTION" = verify ]]; then
  [[ -x "$RP" ]] || die 'Run install first'
  cd "$WORK"
  "$RP" -m pip check
  "$RP" -I "$KIT/verify_runtime.py" | tee "$WORK/manifests/gpu-smoke.json"
  echo 'GPU/IMPORT SMOKE PASS. SmolVLA weights and action generation still need separate evaluation.'
fi
