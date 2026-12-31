"""No robot/network calls: C#3 CUDA loading and fixed-input inference smoke test."""
import argparse
from datetime import datetime, timezone
from importlib.metadata import version
import json
from pathlib import Path
import time
import traceback


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--warmup", type=int, default=1)
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()
    if args.runs < 1 or args.warmup < 0:
        parser.error("runs must be positive and warmup nonnegative")
    from jetson_policy import Policy, ROOT, TASKS
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ")
    out = ROOT / "runs" / f"c3_smoke_{stamp}.json"
    out.parent.mkdir(exist_ok=True)
    result = {"robot_executed": False, "reference_comparison": "NOT PERFORMED: C3 server reference not provided",
              "flow_steps": 10, "resize": [512, 512], "precision": "FP16 weights + CUDA autocast"}
    try:
        import numpy as np
        import torch
        result["versions"] = {name: version(name) for name in ("torch", "lerobot", "transformers", "numpy")}
        start = time.perf_counter()
        print("Loading C#3 on CPU, converting to FP16, then moving to CUDA...", flush=True)
        policy = Policy(Path(args.model))
        torch.cuda.synchronize()
        result["load_s"] = time.perf_counter() - start
        result["model_sha256"] = policy.model_sha256
        print("Loaded in", round(result["load_s"], 2), "s", flush=True)
        rng = np.random.default_rng(0)
        front = rng.integers(0, 256, (480, 640, 3), dtype=np.uint8)
        wrist = rng.integers(0, 256, (480, 640, 3), dtype=np.uint8)
        state = [0.0, -0.5, 0.3, 0.8, 0.0, 0.5, 0.0]
        noise = torch.randn(1, 16, policy.policy.config.max_action_dim,
                            generator=torch.Generator().manual_seed(0)).to("cuda")
        torch.cuda.reset_peak_memory_stats()
        def run(task):
            fixed_noise = noise.clone()
            torch.cuda.synchronize()
            start = time.perf_counter()
            action = policy.chunk(front, wrist, state, task, noise=fixed_noise)
            torch.cuda.synchronize()
            return action, (time.perf_counter()-start)*1000
        action, result["first_inference_ms"] = run(TASKS["tall"])
        result["fixed_tall_action"] = action.tolist()
        print("Action shape:", action.shape, "finite:", bool(np.isfinite(action).all()), flush=True)
        for i in range(args.warmup):
            _, elapsed = run(TASKS["tall"])
            print(f"warmup {i+1}/{args.warmup}: {elapsed:.1f} ms", flush=True)
        samples = result["samples_ms"] = []
        for i in range(args.runs):
            _, elapsed = run(TASKS["tall"])
            samples.append(elapsed)
            print(f"measure {i+1}/{args.runs}: {elapsed:.1f} ms", flush=True)
        result["latency"] = {"mean_ms": float(np.mean(samples)), "p90_ms": float(np.percentile(samples,90)),
                             "max_ms": max(samples), "over_800ms": sum(x>800 for x in samples)}
        result["task_shape_checks"] = {}
        for name in ("venti", "small"):
            output, _ = run(TASKS[name])
            result["task_shape_checks"][name] = list(output.shape)
        result["peak_torch_allocated_mib_since_load"] = torch.cuda.max_memory_allocated()/2**20
        print(json.dumps(result["latency"], indent=2), flush=True)
        print("C3 GPU SMOKE PASS. No server-reference or real-robot success evaluation performed.", flush=True)
    except Exception:
        result["error"] = traceback.format_exc()
        raise
    finally:
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
        print("Saved diagnostic:" if "error" in result else "Saved:", out, flush=True)


if __name__ == "__main__":
    main()
