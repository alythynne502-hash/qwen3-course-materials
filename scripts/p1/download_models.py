"""Download the required Qwen3 GGUF files from ModelScope and record provenance.

Hugging Face is not reachable on this network (DNS resolves to an unrelated
address), while ModelScope is reachable and hosts the same Qwen3 GGUF releases.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import urllib.parse
import urllib.request
from pathlib import Path

MODELSCOPE_API = "https://modelscope.cn/api/v1"
USER_AGENT = "qwen3-course-p1/1.0"
REQUIRED_FIELDS = (
    "model_id",
    "role",
    "repo_id",
    "quantization",
    "filename",
    "revision",
    "local_dir",
    "required",
)


class ModelConfigError(ValueError):
    pass


def load_model_config(config_path: Path, project_root: Path) -> list[dict]:
    with open(config_path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    models = data.get("models")
    if not isinstance(models, list) or not models:
        raise ModelConfigError("config must contain a non-empty 'models' list")

    resolved_root = project_root.resolve()
    result = []
    for index, model in enumerate(models):
        missing = [field for field in REQUIRED_FIELDS if field not in model]
        if missing:
            raise ModelConfigError(f"model[{index}] missing fields: {', '.join(missing)}")
        local_dir = (project_root / model["local_dir"]).resolve()
        if resolved_root not in local_dir.parents and local_dir != resolved_root:
            raise ModelConfigError(f"model[{index}] local_dir escapes project root: {local_dir}")
        if not model["filename"].lower().endswith(".gguf"):
            raise ModelConfigError(f"model[{index}] filename is not a GGUF file")
        entry = dict(model)
        entry["local_path"] = local_dir / model["filename"]
        entry["local_dir_resolved"] = local_dir
        result.append(entry)
    return result


def _fetch_json(url: str) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


def resolve_model_file(repo_id: str, quantization: str, filename: str | None = None, revision: str = "master") -> dict:
    """Return the unique GGUF entry for the requested quantization."""
    url = f"{MODELSCOPE_API}/models/{repo_id}/repo/files?" + urllib.parse.urlencode(
        {"Revision": revision, "Root": ""}
    )
    payload = _fetch_json(url)
    files = (payload.get("Data") or {}).get("Files") or []
    ggufs = [f for f in files if str(f.get("Path", "")).lower().endswith(".gguf")]

    if filename:
        matches = [f for f in ggufs if f.get("Path") == filename]
        if not matches:
            raise ModelConfigError(f"{filename} not present in {repo_id}@{revision}")
    else:
        token = quantization.lower()
        matches = [f for f in ggufs if token in Path(f.get("Path", "")).stem.lower()]
        if len(matches) > 1:
            names = ", ".join(f.get("Path", "") for f in matches)
            raise ModelConfigError(f"ambiguous GGUF candidates for {quantization}: {names}")
        if not matches:
            raise ModelConfigError(f"no GGUF file matching {quantization} in {repo_id}")
    entry = matches[0]
    path = entry.get("Path", "")
    if "-00001-of-" in path or path.endswith(".gguf.part1"):
        raise ModelConfigError(f"sharded GGUF is not supported by this P1 script: {path}")
    return entry


def _download_url(repo_id: str, revision: str, filename: str) -> str:
    query = urllib.parse.urlencode({"Revision": revision, "FilePath": filename})
    return f"{MODELSCOPE_API}/models/{repo_id}/repo?{query}"


def download_model(url: str, destination: Path, expected_size: int | None = None) -> str:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists() and destination.stat().st_size > 0:
        if expected_size is None or destination.stat().st_size == expected_size:
            return "reused"
        raise ModelConfigError(
            f"existing file size {destination.stat().st_size} != expected {expected_size}: {destination}"
        )

    free_bytes = shutil.disk_usage(destination.parent).free
    if expected_size is not None and free_bytes < expected_size:
        raise ModelConfigError(
            f"insufficient disk space: need {expected_size} bytes, free {free_bytes} at {destination.parent}"
        )

    part = destination.with_suffix(destination.suffix + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    downloaded = 0
    with urllib.request.urlopen(request, timeout=120) as response, open(part, "wb") as handle:
        while True:
            chunk = response.read(8 * 1024 * 1024)
            if not chunk:
                break
            handle.write(chunk)
            downloaded += len(chunk)
            if expected_size:
                pct = downloaded * 100.0 / expected_size
                print(f"\r  {downloaded/1e9:.2f}/{expected_size/1e9:.2f} GB ({pct:.1f}%)", end="")
    print()
    if expected_size is not None and downloaded != expected_size:
        raise ModelConfigError(f"downloaded {downloaded} bytes, expected {expected_size}")
    os.replace(part, destination)
    return "downloaded"


def inspect_local_model(path: Path) -> dict:
    exists = path.exists()
    size = path.stat().st_size if exists else 0
    magic = ""
    if exists and size >= 4:
        with open(path, "rb") as handle:
            magic = handle.read(4).decode("latin-1")
    return {
        "exists": exists,
        "file_size_bytes": size,
        "gguf_magic_ok": magic == "GGUF",
        "gguf_magic": magic,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", default=str(Path(__file__).resolve().parents[3]))
    parser.add_argument("--config", default=None)
    parser.add_argument("--only", action="append", default=None, help="model_id to download (repeatable)")
    args = parser.parse_args(argv)

    project_root = Path(args.project_root).resolve()
    config_path = Path(args.config) if args.config else project_root / "qwen3-course-materials/configs/p1/models.json"
    models = load_model_config(config_path, project_root)
    if args.only:
        models = [m for m in models if m["model_id"] in set(args.only)]

    results = []
    failures = 0
    for model in models:
        print(f"== {model['model_id']} ({model['repo_id']})")
        record = {
            "model_id": model["model_id"],
            "repo_id": model["repo_id"],
            "revision": model["revision"],
            "filename": model["filename"],
            "quantization": model["quantization"],
            "local_path": str(model["local_path"]),
            "file_size_bytes": None,
            "download_status": "failed",
            "license": model.get("license", "unknown"),
            "source_url": "",
            "source_platform": "ModelScope",
        }
        try:
            entry = resolve_model_file(
                model["repo_id"], model["quantization"], model["filename"], model["revision"]
            )
            url = _download_url(model["repo_id"], model["revision"], entry["Path"])
            record["source_url"] = url
            record["remote_size_bytes"] = entry.get("Size")
            record["remote_sha256"] = entry.get("Sha256")
            status = download_model(url, model["local_path"], entry.get("Size"))
            info = inspect_local_model(model["local_path"])
            record.update(info)
            record["download_status"] = status if info["gguf_magic_ok"] else "invalid_gguf"
            if not info["gguf_magic_ok"]:
                failures += 1
            print(f"  {status}: {model['local_path']} ({info['file_size_bytes']} bytes)")
        except Exception as exc:  # preserve the real failure in the record
            record["error"] = f"{type(exc).__name__}: {exc}"
            failures += 1
            print(f"  FAILED: {record['error']}")
        results.append(record)

    out_dir = project_root / "qwen3-course-materials/results/p1/environment"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "model_sources.json"
    out_path.write_text(json.dumps({"models": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Provenance written to {out_path}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
