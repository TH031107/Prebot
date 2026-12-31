"""Read-only W&B project export. No wandb.init, uploads, model downloads or updates.

Uses existing local W&B authentication. Never pass an API key as an argument.
Histories are SAMPLED; checkpoint selection must not assume complete evaluation.
"""
import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import zipfile

PRIVATE_FIELD = re.compile(
    r"api[_-]?key|password|passwd|secret|authorization|credential|cookie|private[_-]?key|"
    r"access[_-]?token|refresh[_-]?token|(^|[_.-])token($|[_.-])", re.I
)


def redact(value):
    if isinstance(value, dict):
        return {str(k): "[REDACTED]" if PRIVATE_FIELD.search(str(k)) else redact(v)
                for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(v) for v in value]
    if isinstance(value, str):
        value = re.sub(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+", "Bearer [REDACTED]", value)
        value = re.sub(r"(?i)\b(?:wandb|forge)_v\d+_[A-Za-z0-9_-]+", "[REDACTED]", value)
        value = re.sub(r"(?i)((?:\w*(?:api[_-]?key|password|secret|access[_-]?token))\s*[=:]\s*)[^\s,;]+",
                       r"\1[REDACTED]", value)
        # Signed URLs / embedded URL credentials are not necessary for analysis.
        from urllib.parse import urlsplit, urlunsplit
        def clean_url(match):
            text = match.group(0)
            try:
                u = urlsplit(text)
                netloc = u.netloc.rsplit("@", 1)[-1]
                return urlunsplit((u.scheme, netloc, u.path, "", ""))
            except ValueError:
                return "[URL OMITTED]"
        return re.sub(r"https?://[^\s\"<>]+", clean_url, value)
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return redact(str(value))


def write_json(path, value):
    path.write_text(json.dumps(redact(value), ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")


def collect_run(run, history_samples):
    errors = []
    def read(name, operation, default=None):
        try:
            return operation()
        except Exception as exc:
            errors.append({"field": name, "error": redact(f"{type(exc).__name__}: {exc}")})
            return default
    record = {
        "id": run.id, "name": run.name,
        "url": read("url", lambda: run.url),
        "state": read("state", lambda: run.state),
        "created_at": read("created_at", lambda: run.created_at),
        "tags": read("tags", lambda: list(run.tags), []),
        "config": read("config", lambda: dict(run.config), {}),
        "summary": read("summary", lambda: dict(run.summary), {}),
        "history_keys": read("history_keys", lambda: run.history_keys, {}),
        "output_artifacts": [], "input_artifacts": [], "errors": errors,
    }
    for direction, getter in (("output_artifacts", run.logged_artifacts),
                              ("input_artifacts", run.used_artifacts)):
        try:
            for artifact in getter():
                entry = {}
                for key in ("name", "type", "version", "aliases", "metadata", "digest", "size", "created_at"):
                    entry[key] = read(f"artifact.{key}", lambda key=key: getattr(artifact, key))
                if entry.get("type") in ("checkpoint", "model"):
                    entry["file_manifest"] = read("artifact.manifest", lambda: [
                        {"path": name, "digest": item.digest, "size": item.size}
                        for name, item in artifact.manifest.entries.items()
                    ], [])
                    entry["digest_note"] = "W&B digests are not assumed to be the model file SHA256."
                record[direction].append(entry)
        except Exception as exc:
            errors.append({"field": direction, "error": redact(f"{type(exc).__name__}: {exc}")})
    if history_samples:
        record["history_sample"] = read(
            "history_sample", lambda: run.history(samples=history_samples, pandas=False), []
        )
    record["history_note"] = "Sampled history, not guaranteed complete. Missing metrics are not zero."
    return redact(record)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", default="prebot/prebot-rl")
    parser.add_argument("--out", default="artifacts")
    parser.add_argument("--max-runs", type=int, default=200)
    parser.add_argument("--history-samples", type=int, default=1000)
    args = parser.parse_args()
    if args.max_runs < 1 or args.history_samples < 0:
        parser.error("Invalid limits")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    folder = Path(args.out).resolve() / f"prebot_wandb_export_{stamp}"
    folder.mkdir(parents=True, exist_ok=False)
    result = {
        "project": args.project, "exported_at_utc": stamp,
        "read_only": True, "model_weights_downloaded": False,
        "history_sampling_requested": args.history_samples,
        "runs": [], "errors": [], "run_limit_reached": False,
        "note": "No ranking is inferred. Compare only matching evaluation protocols and checkpoint mappings.",
    }
    failed = False
    try:
        import wandb
        result["wandb_sdk_version"] = wandb.__version__
        api = wandb.Api(timeout=30)
        print("Reading project:", args.project, flush=True)
        runs = api.runs(args.project, per_page=50, order="-created_at")
        for index, run in enumerate(runs):
            if index >= args.max_runs:
                result["run_limit_reached"] = True
                break
            print(f"[{index+1}] {run.name} ({run.id})", flush=True)
            record = collect_run(run, args.history_samples)
            result["runs"].append(record)
            write_json(folder / f"run_{run.id}.json", record)
        result["export_complete"] = not result["run_limit_reached"] and not any(
            run["errors"] for run in result["runs"]
        )
    except Exception as exc:
        failed = True
        result["export_complete"] = False
        result["errors"].append(redact(f"{type(exc).__name__}: {exc}"))
        print("Read failed:", type(exc).__name__, flush=True)
    write_json(folder / "project_export.json", result)
    with (folder / "runs_index.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("run_id", "name", "state", "url", "output_checkpoints", "read_errors"))
        for run in result["runs"]:
            models = [a.get("name") for a in run["output_artifacts"] if a.get("type") in ("model", "checkpoint")]
            writer.writerow((run["id"], run["name"], run["state"], run["url"], "; ".join(str(m) for m in models), len(run["errors"])))
    (folder / "README.txt").write_text(
        "Prebot W&B read-only export\n"
        "project_export.json: all collected run records; run_*.json: individual runs.\n"
        "runs_index.csv: run/checkpoint index.\n"
        "Model weights, console logs, source files and local credentials were not downloaded/exported.\n"
        "Sensitive field names and common credential patterns are redacted. Review before sharing.\n"
        "History is sampled; missing data is not zero. Check export_complete and errors.\n"
        "Artifact digest is not necessarily a model-file SHA256.\n",
        encoding="utf-8",
    )
    archive = folder.with_suffix(".zip")
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        for path in sorted(folder.iterdir()):
            bundle.write(path, arcname=path.name)
    print("Runs collected:", len(result["runs"]), flush=True)
    print("Export complete:", result.get("export_complete"), flush=True)
    print("Saved:", archive, flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
