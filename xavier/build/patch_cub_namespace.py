"""Narrow, reversible PyTorch 2.6 CUB 1.12 namespace compatibility experiment.

Changes only the namespace-selection condition. Never modifies installed CUDA.
The target CUDA translation unit must be tested before a complete rebuild.
"""
import argparse
import hashlib
import subprocess
from pathlib import Path

REL = "aten/src/ATen/cuda/cub_definitions.cuh"
OLD = b"#if defined(CUB_WRAPPED_NAMESPACE) || defined(THRUST_CUB_WRAPPED_NAMESPACE)"
NEW = b"#if (CUB_VERSION >= 101301) && (defined(CUB_WRAPPED_NAMESPACE) || defined(THRUST_CUB_WRAPPED_NAMESPACE))"


def patched_bytes(original):
    if original.count(OLD) != 1:
        raise ValueError("Unexpected upstream condition; refusing to modify source")
    return original.replace(OLD, NEW, 1)


def validate_current(original, current):
    expected = patched_bytes(original)
    if current not in (original, expected):
        raise ValueError("Header contains other changes; refusing to overwrite")
    return expected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--check", action="store_true", help="Read-only validation of this exact patch")
    args = parser.parse_args()
    root = args.root.expanduser().resolve(strict=True)

    def git(*values):
        return subprocess.check_output(["git", "-C", str(root), *values])

    if git("rev-parse", "HEAD").strip() != git("rev-parse", "v2.6.0^{commit}").strip():
        raise ValueError("Only the v2.6.0 checkout is supported")
    changed = git("diff", "--name-only", "HEAD", "--").decode().splitlines()
    if set(changed) - {REL}:
        raise ValueError("Other tracked source changes found; inspect them first")
    original = git("show", "HEAD:" + REL)
    header = root / REL
    if header.is_symlink():
        raise ValueError("Refusing to edit a symlink")
    current = header.read_bytes()
    expected = validate_current(original, current)
    if args.check:
        if current != expected:
            raise ValueError("Namespace patch has not been applied")
        print("Exact CUB namespace patch verified; no other tracked changes")
        return
    manifests = root.parents[1] / "manifests"
    manifests.mkdir(exist_ok=True)
    backup = manifests / "cub_definitions.cuh.before-namespace-patch"
    if backup.exists() and backup.read_bytes() != original:
        raise ValueError("Backup does not match upstream source; inspect manually")
    if not backup.exists():
        backup.write_bytes(original)
    if current != expected:
        header.write_bytes(expected)
    (manifests / "cub-namespace.patch").write_bytes(git("diff", "HEAD", "--", REL))
    digest = hashlib.sha256(expected).hexdigest()
    (manifests / "cub-namespace.sha256").write_text(digest + "  " + REL + "\n", encoding="utf-8")
    print("CUB namespace condition patched/verified (CUB >= 1.13.1 required for global wrapper).")
    print("Backup:", backup)
    print("Existing compiled objects and installed CUDA are preserved.")
    print("Next: compile only cub-RadixSortKeys.cu.o; this patch is not yet GPU-validated.")


if __name__ == "__main__":
    main()
