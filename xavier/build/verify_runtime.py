"""Explicit GPU smoke test. Does not load weights, download models, or run a robot."""
import json
import sys
from importlib.metadata import version

import numpy as np
import torch
import torchvision

EXPECTED = {"torch": "2.6.0", "torchvision": "0.21.0", "lerobot": "0.4.4"}
for name, expected in EXPECTED.items():
    actual = version(name)
    if actual.split("+")[0] != expected:
        raise RuntimeError(f"Wrong {name}: {actual}, expected {expected}")
if not torch.cuda.is_available():
    raise RuntimeError(f"CUDA unavailable; torch build CUDA={torch.version.cuda}")
if torch.cuda.get_device_capability(0) != (7, 2):
    raise RuntimeError("This test kit targets Xavier compute capability 7.2 only")

torch.from_numpy(np.ones((2, 2), dtype=np.float32)).numpy()
x = torch.randn(64, 64, device="cuda", dtype=torch.float16)
y = x @ x
torch.cuda.synchronize()
assert torch.isfinite(y).all().item()
b = torch.tensor([[0, 0, 10, 10], [1, 1, 11, 11]], device="cuda", dtype=torch.float32)
assert torchvision.ops.nms(b, torch.tensor([0.9, 0.8], device="cuda"), 0.5).tolist() == [0]
# Require the ordinary attention path used when fused attention is disabled.
q = torch.randn(1, 2, 8, 32, device="cuda", dtype=torch.float16)
z = torch.nn.functional.scaled_dot_product_attention(q, q, q)
torch.cuda.synchronize()
assert torch.isfinite(z).all().item()

from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy  # noqa: E402,F401

print(json.dumps({
    "python": sys.version, "torch": torch.__version__,
    "torchvision": torchvision.__version__, "lerobot": version("lerobot"),
    "numpy": np.__version__, "cuda_build": torch.version.cuda,
    "gpu": torch.cuda.get_device_name(0), "arch": torch.cuda.get_device_capability(0),
    "checks": ["numpy_bridge", "fp16_matmul", "cuda_nms", "sdpa", "smolvla_import"],
    "model_weights_loaded": False, "action_generated": False, "robot_executed": False,
}, ensure_ascii=False, indent=2))
