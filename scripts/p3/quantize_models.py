"""Quantize every P3 variant from the single high-precision F16 GGUF.

No variant is produced from another quantized model, and no importance matrix is
used. Existing outputs are reused only when their GGUF metadata can be read.
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PROJECT_ROOT = ROOT.parent
LLAMA_ROOT = PROJECT_ROOT / "llama.cpp"
sys.path.insert(0, str(LLAMA_ROOT / "gguf-py"))

import gguf  # noqa: E402

FIELDS = [
    "model_id", "source_repo", "source_revision", "source_dtype", "source_gguf",
    "quantization", "output_path", "output_file_bytes", "quantization_time_s",
    "command", "exit_code", "status", "error",
]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve(path_str: str) -> Path:
    path = Path(path_str)
    return path if path.is_absolute() else (PROJECT_ROOT / path).resolve()


def load_config(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def output_path(model: dict, quantization: str) -> Path:
    if quantization.upper() == "F16":
        return resolve(model["source_gguf"])
    prefix = {"qwen3-1.7b": "Qwen3-1.7B", "qwen3-0.6b": "Qwen3-0.6B"}.get(
        model["model_id"], model["model_id"])
    return resolve(model["output_dir"]) / f"{prefix}-{quantization}.gguf"


def build_quantize_command(executable: Path, source_model: Path,
                           output_model: Path, quantization: str,
                           threads: int) -> list[str]:
    return [str(executable), str(source_model), str(output_model),
            quantization, str(threads)]


def gguf_readable(path: Path) -> tuple[bool, str | None]:
    try:
        reader = gguf.GGUFReader(str(path))
        if not reader.tensors:
            return False, "GGUF has no tensors"
        return True, None
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}"


def smoke_load(exe: Path, model_path: Path, timeout: int = 600) -> dict:
    command = [str(exe), "-m", str(model_path), "-p", "Hello", "-n", "1",
               "-t", "2", "-ngl", "0", "--no-warmup"]
    try:
        proc = subprocess.run(command, cwd=str(exe.parent), capture_output=True,
                              text=True, encoding="utf-8", errors="replace",
                              timeout=timeout)
        return {"ok": proc.returncode == 0, "returncode": proc.returncode,
                "command": command,
                "output_tail": ((proc.stdout or "") + (proc.stderr or ""))[-1200:]}
    except Exception as exc:
        return {"ok": False, "command": command,
                "error": f"{type(exc).__name__}: {exc}"}


def quantize_one_model(model: dict, quantization: str, config: dict,
                       force: bool = False) -> dict:
    source = resolve(model["source_gguf"])
    target = output_path(model, quantization)
    record = {
        "model_id": model["model_id"], "source_repo": model["source_repo"],
        "source_revision": model["source_revision"],
        "source_dtype": model["source_dtype"], "source_gguf": str(source),
        "quantization": quantization, "output_path": str(target),
        "output_file_bytes": None, "quantization_time_s": None,
        "command": "", "exit_code": None, "status": "failed", "error": None,
    }
    if quantization.upper() == "F16":
        ok, error = gguf_readable(source)
        record.update(status="source_f16" if ok else "failed",
                      output_file_bytes=source.stat().st_size if source.exists() else None,
                      error=error)
        return record
    if not source.exists():
        record["error"] = f"source F16 GGUF missing: {source}"
        return record
    if target.exists() and not force:
        ok, error = gguf_readable(target)
        record.update(status="reused" if ok else "invalid_existing",
                      output_file_bytes=target.stat().st_size, error=error)
        return record

    executable = resolve(config["quantize_binaries"]["cpu"])
    threads = int(config["threads"])
    command = build_quantize_command(executable, source, target, quantization, threads)
    record["command"] = command
    log_path = ROOT / "results/p3/quantization/raw" / f"{model['model_id']}_{quantization}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    started = utc_now()
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(command, cwd=str(executable.parent), capture_output=True,
                              text=True, encoding="utf-8", errors="replace",
                              timeout=7200)
        elapsed = time.perf_counter() - t0
        log_path.write_text((proc.stdout or "") + "\n" + (proc.stderr or ""),
                            encoding="utf-8")
        record["exit_code"] = proc.returncode
        record["quantization_time_s"] = round(elapsed, 3)
        record["started_utc"] = started
        if proc.returncode != 0:
            record["error"] = ((proc.stdout or "") + (proc.stderr or ""))[-2000:]
            return record
        ok, error = gguf_readable(target)
        if not ok:
            record["error"] = error
            return record
        record["output_file_bytes"] = target.stat().st_size
        record["status"] = "ok"
    except Exception as exc:
        record["error"] = f"{type(exc).__name__}: {exc}"
        record["quantization_time_s"] = round(time.perf_counter() - t0, 3)
    return record


def quantize_all_models(config: dict, variants: dict, force: bool = False,
                        only: set[str] | None = None) -> list[dict]:
    records = []
    cli = resolve(config["binaries"]["cpu"]).with_name("llama-cli.exe")
    for model in variants["models"]:
        if only and model["model_id"] not in only:
            continue
        quantizations = list(model["target_quantizations"])
        for quantization in quantizations:
            print(f"== {model['model_id']} {quantization}", flush=True)
            record = quantize_one_model(model, quantization, config, force=force)
            if record["status"] in ("ok", "reused"):
                record["load_smoke"] = smoke_load(cli, Path(record["output_path"]))
            else:
                record["load_smoke"] = {"ok": False, "skipped": True}
            if not record["load_smoke"].get("ok") and record["status"] in ("ok", "reused"):
                record["status"] = "load_failed"
            print(f"  {record['status']} {record['output_file_bytes']} B "
                  f"{record['quantization_time_s']} s", flush=True)
            records.append(record)
    return records


def write_csv(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(records)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variants", default=str(ROOT / "configs/p3/model_variants.json"))
    parser.add_argument("--config", default=str(ROOT / "configs/p3/experiment_config.json"))
    parser.add_argument("--model", action="append", default=None)
    parser.add_argument("--quantization", action="append", default=None)
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)

    variants = load_config(Path(args.variants))
    config = load_config(Path(args.config))
    only = set(args.model) if args.model else None
    records = quantize_all_models(config, variants, force=args.force, only=only)
    if args.quantization:
        wanted = {q.upper() for q in args.quantization}
        records = [r for r in records if r["quantization"].upper() in wanted]
    write_csv(ROOT / "results/p3/quantization/quantization_results.csv", records)
    (ROOT / "results/p3/quantization/quantization_results.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")
    failed = [r for r in records if r["status"] not in ("ok", "reused", "source_f16")]
    print(f"{len(records)} variants, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
