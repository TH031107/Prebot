"""C#3 loader for the verified Xavier Python 3.10 / torch 2.6 environment."""
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_SHA256 = "1843954dd9b7bdefb4cc2e6e4981c13609d2e4891543309e3fcfb8627c829dc9"
TASKS = {"tall": "Put a tall cup on the tray.", "venti": "Put a venti cup on the tray.",
         "small": "Put a small cup on the tray."}


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


class Policy:
    def __init__(self, path, device="cuda"):
        import torch
        from lerobot.configs.policies import PreTrainedConfig
        from lerobot.policies.factory import make_pre_post_processors
        from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy
        from safetensors.torch import load_file

        if device != "cuda" or not torch.cuda.is_available():
            raise RuntimeError("C3 Xavier test requires CUDA; no CPU fallback")
        path = Path(path).expanduser().resolve()
        if (path / "pretrained_model").is_dir():
            path /= "pretrained_model"
        self.model_sha256 = sha256_file(path / "model.safetensors")
        if self.model_sha256 != EXPECTED_SHA256:
            raise RuntimeError("Unexpected model; this loader is scoped to C#3")
        vlm = ROOT / "assets/smolvla/vlm"
        if not (vlm / "config.json").is_file():
            raise RuntimeError("Local VLM config missing: " + str(vlm))
        stats = {}
        for file in path.glob("policy_preprocessor*normalizer*.safetensors"):
            stats.update(load_file(str(file)))
        if (stats["observation.state.mean"].numel(), stats["action.mean"].numel()) != (7, 6):
            raise RuntimeError("Expected 7 state / 6 action normalization dimensions")
        config = PreTrainedConfig.from_pretrained(str(path))
        if (config.num_steps, config.chunk_size, config.n_action_steps) != (10, 16, 8):
            raise RuntimeError("Inference settings changed")
        if tuple(config.resize_imgs_with_padding) != (512, 512):
            raise RuntimeError("Image resize settings changed")
        config.device = "cpu"
        config.vlm_model_name = str(vlm)
        config.load_vlm_weights = False
        self.policy = SmolVLAPolicy.from_pretrained(str(path), config=config)
        self.policy = self.policy.half().to(device).requires_grad_(False).eval()
        self.pre, self.post = make_pre_post_processors(
            self.policy.config, pretrained_path=str(path),
            preprocessor_overrides={"device_processor": {"device": device}},
        )
        self.torch, self.device, self.execute = torch, device, 8

    def chunk(self, front, wrist, state, task, noise=None):
        import numpy as np
        t = self.torch
        if task not in TASKS.values():
            raise ValueError("Unsupported task sentence")
        for image in (front, wrist):
            if image.shape != (480, 640, 3) or image.dtype != np.uint8:
                raise ValueError("Expected RGB uint8 images of shape (480,640,3)")
        values = np.asarray(state, dtype=np.float32)
        if values.shape != (7,) or not np.isfinite(values).all():
            raise ValueError("Expected seven finite state values")
        def image_tensor(image):
            return t.from_numpy(np.ascontiguousarray(image)).permute(2, 0, 1).float() / 255
        batch = {"observation.state": t.tensor(values, dtype=t.float32),
                 "observation.images.front": image_tensor(front),
                 "observation.images.wrist": image_tensor(wrist), "task": task}
        with t.inference_mode(), t.autocast("cuda", dtype=t.float16):
            kwargs = {} if noise is None else {"noise": noise}
            action = self.post(self.policy.predict_action_chunk(self.pre(batch), **kwargs))
        output = action[0].float().cpu().numpy()
        if output.shape != (16, 6) or not np.isfinite(output).all():
            raise ValueError("Invalid model action output")
        return output
