"""Download a pinned Qwen3 source revision and convert it to an F16 GGUF.

The source checkpoints are BF16. F16 is the common high-precision reference for
P3; it is not a lossless representation of BF16. All downloads and conversions
are sequential and recorded with real commands, sizes and exit codes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = ROOT.parent
LLAMA_ROOT = PROJECT_ROOT / "llama.cpp"
sys.path.insert(0, str(LLAMA_ROOT / "gguf-py"))

import gguf  # noqa: E402

MODELSCOPE_API = "https://modelscope.cn/api/v1"
USER_AGENT = "qwen3-course-p3/1.0"
SOURCE_FILES = (
    "added_tokens.json",
    "config.json",
    "configuration.json",
    "generation_config.json",
    "merges.txt",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "vocab.json",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve(path_str: str) -> Path:
    path = Path(path_str)
    return path if path.is_absolute() else (PROJECT_ROOT / path).resolve()


def load_models(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    models = data.get("models")
    if not isinstance(models, list) or not models:
        raise ValueError("model_variants.json must contain a non-empty models list")
    for model in models:
        for field in ("model_id", "source_repo", "source_revision", "source_dtype",
                      "source_dir", "source_gguf", "output_dir", "target_quantizations"):
            if not model.get(field):
                raise ValueError(f"{model.get('model_id', '?')}: missing {field}")
        source_dir = resolve(model["source_dir"])
        source_gguf = resolve(model["source_gguf"])
        models_root = (PROJECT_ROOT / "models").resolve()
        if models_root not in source_dir.parents and models_root != source_dir:
            raise ValueError(f"source_dir must stay under models/: {source_dir}")
        if source_gguf.suffix != ".gguf":
            raise ValueError(f"source_gguf is not a .gguf path: {source_gguf}")
        p3_root = (PROJECT_ROOT / "models/p3").resolve()
        if p3_root not in source_gguf.parents:
            raise ValueError(f"P3 output must stay under models/p3: {source_gguf}")
    return data


def fetch_json(url: str) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


def resolve_model_source(model: dict) -> dict:
    """Return the pinned file list and the files required for conversion."""
    url = f"{MODELSCOPE_API}/models/{model['source_repo']}/repo/files?" + urllib.parse.urlencode(
        {"Revision": model["source_revision"], "Root": ""})
    payload = fetch_json(url)
    files = (payload.get("Data") or {}).get("Files") or []
    by_path = {entry.get("Path", ""): entry for entry in files}
    required = [name for name in SOURCE_FILES if name in by_path]
    required += [path for path in by_path
                 if path.endswith(".safetensors") or path.endswith("index.json")]
    if not any(path.endswith(".safetensors") for path in required):
        raise ValueError(f"no safetensors at {model['source_repo']}@{model['source_revision']}")
    missing = [name for name in ("config.json", "tokenizer.json", "vocab.json")
               if name not in by_path]
    if missing:
        raise ValueError(f"source repo missing required tokenizer files: {missing}")
    return {
        "repo_id": model["source_repo"],
        "revision": model["source_revision"],
        "platform": "ModelScope",
        "files": [
            {"path": path, "size": by_path[path].get("Size"),
             "sha256": by_path[path].get("Sha256")}
            for path in required
        ],
        "source_url": f"https://modelscope.cn/models/{model['source_repo']}",
    }


def download_file(repo_id: str, revision: str, remote_path: str, destination: Path,
                  expected_size: int | None, expected_sha256: str | None = None) -> dict:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        size = destination.stat().st_size
        digest = sha256_file(destination)
        sha_ok = not expected_sha256 or digest.lower() == expected_sha256.lower()
        if (expected_size is None or size == expected_size) and sha_ok:
            return {"status": "reused", "bytes": size, "command": None,
                    "local_sha256": digest, "sha256_ok": sha_ok}
        destination.unlink()
    url = f"https://modelscope.cn/models/{repo_id}/resolve/{revision}/" + \
        urllib.parse.quote(remote_path)
    part = destination.with_suffix(destination.suffix + ".part")
    offset = part.stat().st_size if part.exists() else 0
    if expected_size is not None and offset == expected_size:
        os.replace(part, destination)
        digest = sha256_file(destination)
        sha_ok = not expected_sha256 or digest.lower() == expected_sha256.lower()
        if not sha_ok:
            destination.unlink()
            raise ValueError(f"sha256 mismatch for completed part: {remote_path}")
        return {"status": "downloaded", "bytes": expected_size,
                "command": f"GET {url} (resume_offset={offset})",
                "local_sha256": digest, "sha256_ok": sha_ok}
    headers = {"User-Agent": USER_AGENT}
    if offset:
        headers["Range"] = f"bytes={offset}-"
    request = urllib.request.Request(url, headers=headers)
    started = utc_now()
    t0 = time.perf_counter()
    with urllib.request.urlopen(request, timeout=180) as response:
        mode = "ab" if offset and response.status == 206 else "wb"
        if mode == "wb":
            offset = 0
        with open(part, mode) as handle:
            while True:
                chunk = response.read(8 * 1024 * 1024)
                if not chunk:
                    break
                handle.write(chunk)
    size = part.stat().st_size
    if expected_size is not None and size != expected_size:
        raise ValueError(f"downloaded {size} bytes, expected {expected_size}: {remote_path}")
    os.replace(part, destination)
    return {
        "status": "downloaded",
        "bytes": size,
        "command": f"GET {url} (resume_offset={offset})",
        "started_utc": started,
        "duration_s": round(time.perf_counter() - t0, 3),
    }


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(16 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download_source_model(model: dict, source: dict) -> list[dict]:
    source_dir = resolve(model["source_dir"])
    records = []
    for entry in source["files"]:
        destination = source_dir / entry["path"]
        try:
            outcome = download_file(model["source_repo"], source["revision"],
                                    entry["path"], destination, entry["size"],
                                    entry["sha256"])
            record = {
                "path": entry["path"],
                "destination": str(destination),
                "remote_size": entry["size"],
                "remote_sha256": entry["sha256"],
                **outcome,
            }
            if destination.exists() and entry["sha256"]:
                actual = sha256_file(destination)
                record["local_sha256"] = actual
                record["sha256_ok"] = actual.lower() == entry["sha256"].lower()
            records.append(record)
            print(f"  {outcome['status']}: {entry['path']} ({destination.stat().st_size} B)")
        except Exception as exc:
            records.append({"path": entry["path"], "status": "failed",
                            "error": f"{type(exc).__name__}: {exc}"})
            raise
    return records


def find_source_index(source_dir: Path) -> Path | None:
    candidates = list(source_dir.glob("*.safetensors.index.json"))
    return candidates[0] if candidates else None


def convert_to_high_precision_gguf(model: dict) -> dict:
    source_dir = resolve(model["source_dir"])
    output = resolve(model["source_gguf"])
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists() and output.stat().st_size > 0:
        return {"status": "reused", "path": str(output),
                "file_bytes": output.stat().st_size, "command": None}
    command = [sys.executable, str(LLAMA_ROOT / "convert_hf_to_gguf.py"),
               str(source_dir), "--outfile", str(output), "--outtype", "f16",
               "--use-temp-file"]
    try:
        free = shutil.disk_usage(output.parent).free
        if free < 4 * 1024**3:
            raise ValueError(f"insufficient disk for conversion: {free} bytes free")
        proc = subprocess.run(command, cwd=str(LLAMA_ROOT), capture_output=True,
                              text=True, encoding="utf-8", errors="replace",
                              timeout=7200)
        log = (proc.stdout or "") + "\n" + (proc.stderr or "")
        log_path = (ROOT / "results/p3/quantization/raw" /
                    f"{model['model_id']}_convert_f16.log")
        log_path.parent.mkdir(parents=True, exist_ok=True)
        log_path.write_text(log, encoding="utf-8")
        if proc.returncode != 0:
            return {"status": "failed", "path": str(output), "command": command,
                    "exit_code": proc.returncode, "log": str(log_path),
                    "error": log[-2000:]}
        return {"status": "converted", "path": str(output),
                "file_bytes": output.stat().st_size, "command": command,
                "exit_code": proc.returncode, "log": str(log_path)}
    except Exception as exc:
        return {"status": "failed", "path": str(output), "command": command,
                "error": f"{type(exc).__name__}: {exc}"}


def validate_model_metadata(model: dict) -> dict:
    path = resolve(model["source_gguf"])
    if not path.exists():
        return {"ok": False, "error": "file missing"}
    try:
        reader = gguf.GGUFReader(str(path))
        arch = reader.fields.get("general.architecture")
        arch_contents = arch.contents() if arch is not None else None
        arch_value = (arch_contents[0] if isinstance(arch_contents, list)
                      else arch_contents)
        return {
            "ok": True,
            "file_size_bytes": path.stat().st_size,
            "tensor_count": len(reader.tensors),
            "architecture": arch_value,
            "has_token_embd": any(t.name == "token_embd.weight" for t in reader.tensors),
            "has_output": any(t.name == "output.weight" for t in reader.tensors),
        }
    except Exception as exc:
        return {"ok": False, "error": f"{type(exc).__name__}: {exc}"}


def load_smoke(model: dict, config: dict) -> dict:
    exe = resolve(config["binaries"]["cpu"]).with_name("llama-cli.exe")
    model_path = resolve(model["source_gguf"])
    command = [str(exe), "-m", str(model_path), "-p", "Hello", "-n", "1",
               "-t", "2", "-ngl", "0", "--no-warmup"]
    try:
        proc = subprocess.run(command, cwd=str(exe.parent), capture_output=True,
                              text=True, encoding="utf-8", errors="replace",
                              timeout=600)
        return {"ok": proc.returncode == 0, "returncode": proc.returncode,
                "command": command,
                "stderr_tail": (proc.stderr or "")[-1000:]}
    except Exception as exc:
        return {"ok": False, "command": command,
                "error": f"{type(exc).__name__}: {exc}"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default=str(ROOT / "configs/p3/model_variants.json"))
    parser.add_argument("--experiment-config",
                        default=str(ROOT / "configs/p3/experiment_config.json"))
    parser.add_argument("--model", action="append", default=None)
    parser.add_argument("--skip-download", action="store_true")
    parser.add_argument("--skip-convert", action="store_true")
    parser.add_argument("--skip-smoke", action="store_true")
    args = parser.parse_args(argv)

    data = load_models(Path(args.config))
    experiment = json.loads(Path(args.experiment_config).read_text(encoding="utf-8"))
    models = [m for m in data["models"]
              if args.model is None or m["model_id"] in set(args.model)]

    out = {"generated_utc": utc_now(), "models": []}
    failures = 0
    for model in models:
        print(f"== {model['model_id']} {model['source_repo']}@{model['source_revision'][:8]}")
        record = {
            "model_id": model["model_id"],
            "role": model["role"],
            "source_repo": model["source_repo"],
            "source_revision": model["source_revision"],
            "source_dtype": model["source_dtype"],
            "license": model["license"],
            "source_dir": str(resolve(model["source_dir"])),
            "source_gguf": str(resolve(model["source_gguf"])),
            "target_quantizations": model["target_quantizations"],
        }
        try:
            source = resolve_model_source(model)
            record["source"] = source
            if not args.skip_download:
                record["downloads"] = download_source_model(model, source)
            if not args.skip_convert:
                record["conversion"] = convert_to_high_precision_gguf(model)
                if record["conversion"]["status"] == "failed":
                    failures += 1
            record["metadata"] = validate_model_metadata(model)
            if not record["metadata"].get("ok"):
                failures += 1
            if not args.skip_smoke and record["metadata"].get("ok"):
                record["load_smoke"] = load_smoke(model, experiment)
                if not record["load_smoke"].get("ok"):
                    failures += 1
        except Exception as exc:
            record["error"] = f"{type(exc).__name__}: {exc}"
            failures += 1
            print(f"  FAILED: {record['error']}")
        out["models"].append(record)

    output_dir = ROOT / "results/p3/model_sources"
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "model_sources.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {output_dir / 'model_sources.json'}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
