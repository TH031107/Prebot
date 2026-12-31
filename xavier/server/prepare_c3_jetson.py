"""Create a Jetson compatibility copy from the original C#3 ZIP; no ML imports."""
import argparse
import hashlib
import json
from pathlib import Path
import stat
import zipfile

EXPECTED_WEIGHT_SHA256 = "1843954dd9b7bdefb4cc2e6e4981c13609d2e4891543309e3fcfb8627c829dc9"


def save_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def adapt(target):
    model = target / "pretrained_model"
    cfg_path = model / "config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    if cfg["num_steps"] != 10 or cfg["resize_imgs_with_padding"] != [512, 512]:
        raise RuntimeError("Unexpected inference settings; refusing conversion")
    for key in ("dtype", "pretrained_revision", "optimizer_fused"):
        if key in cfg:
            if cfg[key] is not None:
                raise RuntimeError(f"Unexpected non-null setting: {key}")
            del cfg[key]
    save_json(cfg_path, cfg)
    pre_path = model / "policy_preprocessor.json"
    pre = json.loads(pre_path.read_text(encoding="utf-8"))
    steps = [s for s in pre["steps"] if s.get("registry_name") == "tokenizer_processor"]
    if len(steps) != 1:
        raise RuntimeError("Unexpected tokenizer processor layout")
    steps[0]["config"]["tokenizer_name"] = str(model / "tokenizer")
    save_json(pre_path, pre)
    tok_path = model / "tokenizer/tokenizer_config.json"
    tok = json.loads(tok_path.read_text(encoding="utf-8"))
    if tok.get("tokenizer_class") != "TokenizersBackend":
        raise RuntimeError("Unexpected original tokenizer class")
    extra = tok.pop("extra_special_tokens", [])
    additional = tok.get("additional_special_tokens", [])
    if not isinstance(extra, list) or not isinstance(additional, list):
        raise RuntimeError("Unexpected special token format")
    tok["tokenizer_class"] = "PreTrainedTokenizerFast"
    tok["additional_special_tokens"] = list(dict.fromkeys(additional + extra))
    save_json(tok_path, tok)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    archive = Path(args.archive).expanduser().resolve()
    target = Path(args.output).expanduser().resolve()
    if target.exists():
        raise SystemExit("Output already exists; refusing overwrite: " + str(target))
    prefix = "prebot_c3_final/"
    hashes = {}
    with zipfile.ZipFile(archive) as source:
        entries = []
        for member in source.infolist():
            if member.is_dir():
                continue
            if not member.filename.startswith(prefix) or stat.S_ISLNK(member.external_attr >> 16):
                raise RuntimeError("Unexpected ZIP member")
            relative = member.filename[len(prefix):]
            path = (target / relative).resolve()
            if not path.is_relative_to(target) or "\\" in relative:
                raise RuntimeError("Unsafe ZIP path")
            entries.append((member, relative, path))
        expected = {}
        for line in source.read(prefix + "SHA256SUMS").decode("ascii").splitlines():
            if line.strip():
                digest, name = line.split(None, 1)
                expected[name.strip().lstrip("*")] = digest
        if expected.get("pretrained_model/model.safetensors") != EXPECTED_WEIGHT_SHA256:
            raise RuntimeError("This is not the reviewed C#3 model")
        target.mkdir(parents=True, exist_ok=False)
        for member, relative, path in entries:
            path.parent.mkdir(parents=True, exist_ok=True)
            digest = hashlib.sha256()
            with source.open(member) as reader, path.open("xb") as writer:
                for block in iter(lambda: reader.read(4 * 1024 * 1024), b""):
                    writer.write(block)
                    digest.update(block)
            hashes[relative] = digest.hexdigest()
        for name, digest in expected.items():
            if hashes.get(name) != digest:
                raise RuntimeError("Original checksum mismatch: " + name)
    adapt(target)
    manifest = {
        "source_archive": str(archive), "original_file_sha256": hashes,
        "weight_sha256": EXPECTED_WEIGHT_SHA256, "conversion_version": 1,
        "changes": ["remove three null unsupported config fields", "absolute tokenizer path",
                    "fast tokenizer compatibility metadata"],
        "inference_settings_changed": False,
        "note": "Original ZIP and model weights preserved; tokenizer equivalence still requires reference evaluation",
    }
    manifest["converted_file_sha256"] = {
        name: hashlib.sha256((target / name).read_bytes()).hexdigest()
        for name in ("pretrained_model/config.json", "pretrained_model/policy_preprocessor.json",
                     "pretrained_model/tokenizer/tokenizer_config.json")
    }
    save_json(target / "JETSON_COMPAT_MANIFEST.json", manifest)
    print("C3 compatibility copy prepared:", target, flush=True)
    print("Model SHA256:", EXPECTED_WEIGHT_SHA256)
    print("Original SHA256SUMS describes the original files; converted metadata is in JETSON_COMPAT_MANIFEST.json")


if __name__ == "__main__":
    main()
