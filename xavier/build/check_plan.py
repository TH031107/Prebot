"""Reject a dependency plan which would replace either locally built wheel."""
import json
import sys
from pathlib import Path


def check_plan(plan):
    for item in plan.get("install", []):
        name = item["metadata"]["name"].lower().replace("_", "-")
        if name in {"torch", "torchvision"}:
            raise ValueError(f"Resolver would replace the local GPU package: {name}")


if __name__ == "__main__":
    check_plan(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")))
    print("Dependency plan preserves local torch and torchvision.")
