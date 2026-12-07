"""Run llama-bench conditions and normalize their JSON output.

The runner never edits upstream files; it only invokes release binaries with
explicit parameters and stores the raw stdout/stderr plus a CSV summary.
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = PROJECT_ROOT / "configs/p2/experiment_config.json"

RESULT_FIELDS = [
    "condition_id", "model_id", "backend", "requested_n_gpu_layers",
    "test_type", "n_prompt", "n_gen", "n_depth",
    "avg_ns", "stddev_ns", "avg_ts", "stddev_ts", "repetitions",
    "n_threads", "n_gpu_layers_reported", "n_batch", "n_ubatch",
    "type_k", "type_v", "flash_attn", "no_op_offload", "no_host",
    "build_commit", "build_number", "backends", "gpu_info",
    "model_size", "model_n_params", "test_time", "samples_ts",
]


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def resolve(path_str: str) -> Path:
    path = Path(path_str)
    return path if path.is_absolute() else (PROJECT_ROOT / path).resolve()


class BenchmarkError(RuntimeError):
    pass


def gpu_state() -> dict:
    query = "name,utilization.gpu,memory.used,power.draw,temperature.gpu,clocks.sm,clocks.mem"
    try:
        proc = subprocess.run(
            ["nvidia-smi", f"--query-gpu={query}", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5)
        if proc.returncode != 0:
            return {"error": proc.stderr.strip()[:200]}
        parts = [p.strip() for p in proc.stdout.strip().split(",")]
        keys = ["name", "util_percent", "mem_used_mib", "power_w", "temp_c",
                "sm_clock_mhz", "mem_clock_mhz"]
        return dict(zip(keys, parts))
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"error": str(exc)[:200]}


def parse_bench_json(text: str) -> list[dict]:
    text = text.strip()
    if not text:
        raise BenchmarkError("llama-bench produced empty stdout")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise BenchmarkError(f"invalid JSON from llama-bench: {exc}") from exc
    if not isinstance(data, list) or not data:
        raise BenchmarkError("llama-bench JSON is not a non-empty list")
    return data


def _pick(condition: dict, defaults: dict, key: str, fallback=None):
    return condition.get(key, defaults.get(key, fallback))


def build_command(exe: Path, model_path: Path, condition: dict, defaults: dict) -> list[str]:
    args = [
        str(exe),
        "-m", str(model_path),
        "-p", str(_pick(condition, defaults, "n_prompt")),
        "-n", str(_pick(condition, defaults, "n_gen")),
        "-t", str(_pick(condition, defaults, "threads")),
        "-b", str(_pick(condition, defaults, "batch_size")),
        "-ub", str(_pick(condition, defaults, "ubatch_size")),
        "-r", str(_pick(condition, defaults, "repetitions")),
        "-ngl", str(condition["n_gpu_layers"]),
        "-o", "json",
    ]
    n_depth = _pick(condition, defaults, "n_depth", 0)
    if n_depth:
        args += ["-d", str(n_depth)]
    flash = _pick(condition, defaults, "flash_attn", "auto")
    if flash and flash != "auto":
        args += ["-fa", str(flash)]
    nopo = _pick(condition, defaults, "no_op_offload")
    if nopo is not None:
        args += ["-nopo", str(nopo)]
    if condition.get("cpu_mask"):
        args += ["-C", str(condition["cpu_mask"])]
    if condition.get("cpu_strict") is not None:
        args += ["--cpu-strict", str(condition["cpu_strict"])]
    args += list(condition.get("extra_args", []))
    return args


class BenchmarkRunner:
    def __init__(self, config: dict, output_dir: Path):
        self.config = config
        self.output_dir = Path(output_dir)
        self.raw_dir = self.output_dir / "raw"
        self.raw_dir.mkdir(parents=True, exist_ok=True)

    def _paths(self, condition: dict) -> tuple[Path, Path]:
        model = self.config["models"][condition["model_id"]]
        exe = resolve(self.config["binaries"][condition["backend"]])
        model_path = resolve(model["path"])
        if not exe.exists():
            raise BenchmarkError(f"benchmark binary not found: {exe}")
        if not model_path.exists():
            raise BenchmarkError(f"model not found: {model_path}")
        return exe, model_path

    def run(self, condition: dict, tag: str | None = None) -> dict:
        defaults = self.config["defaults"]
        exe, model_path = self._paths(condition)
        command = build_command(exe, model_path, condition, defaults)
        tag = tag or condition["id"]
        stdout_path = self.raw_dir / f"{tag}.json"
        stderr_path = self.raw_dir / f"{tag}.stderr.txt"
        meta_path = self.raw_dir / f"{tag}.meta.json"

        started = utc_now()
        gpu_before = gpu_state()
        t0 = time.perf_counter()
        try:
            proc = subprocess.run(
                command, cwd=str(PROJECT_ROOT), capture_output=True,
                text=True, encoding="utf-8", errors="replace",
                timeout=int(self.config.get("timeout_seconds", 1800)),
            )
            returncode = proc.returncode
            stdout, stderr = proc.stdout, proc.stderr
        except subprocess.TimeoutExpired as exc:
            returncode = -9
            stdout = getattr(exc, "output", "") or ""
            stderr = (exc.stderr or "") + "\nTIMEOUT"
        duration = time.perf_counter() - t0
        finished = utc_now()

        stdout_path.write_text(stdout, encoding="utf-8")
        stderr_path.write_text(stderr, encoding="utf-8")

        meta = {
            "condition_id": condition["id"], "tag": tag,
            "command": command, "started_utc": started, "finished_utc": finished,
            "duration_s": round(duration, 3), "returncode": returncode,
            "stdout_file": stdout_path.name, "stderr_file": stderr_path.name,
            "gpu_before": gpu_before, "gpu_after": gpu_state(),
        }
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

        if returncode != 0:
            raise BenchmarkError(
                f"{condition['id']} failed with exit code {returncode}; see {stderr_path}"
            )
        records = parse_bench_json(stdout)
        meta["records"] = len(records)
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"condition": condition, "records": records, "meta": meta}

    def result_rows(self, condition: dict, records: list[dict]) -> list[dict]:
        rows = []
        for record in records:
            n_prompt = int(record.get("n_prompt", 0))
            n_gen = int(record.get("n_gen", 0))
            test_type = "pp" if n_prompt > 0 else ("tg" if n_gen > 0 else "unknown")
            samples = record.get("samples_ts", [])
            row = {
                "condition_id": condition["id"],
                "model_id": condition["model_id"],
                "backend": condition["backend"],
                "requested_n_gpu_layers": condition["n_gpu_layers"],
                "test_type": test_type,
                "n_prompt": n_prompt, "n_gen": n_gen,
                "n_depth": record.get("n_depth", 0),
                "avg_ns": record.get("avg_ns"),
                "stddev_ns": record.get("stddev_ns"),
                "avg_ts": record.get("avg_ts"),
                "stddev_ts": record.get("stddev_ts"),
                "repetitions": len(samples),
                "n_threads": record.get("n_threads"),
                "n_gpu_layers_reported": record.get("n_gpu_layers"),
                "n_batch": record.get("n_batch"),
                "n_ubatch": record.get("n_ubatch"),
                "type_k": record.get("type_k"),
                "type_v": record.get("type_v"),
                "flash_attn": record.get("flash_attn"),
                "no_op_offload": record.get("no_op_offload"),
                "no_host": record.get("no_host"),
                "build_commit": record.get("build_commit"),
                "build_number": record.get("build_number"),
                "backends": record.get("backends"),
                "gpu_info": record.get("gpu_info"),
                "model_size": record.get("model_size"),
                "model_n_params": record.get("model_n_params"),
                "test_time": record.get("test_time"),
                "samples_ts": ";".join(f"{v:.6f}" for v in samples),
            }
            rows.append({key: row.get(key) for key in RESULT_FIELDS})
        return rows


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=RESULT_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run llama-bench conditions")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--output-dir", default=str(PROJECT_ROOT / "results/p2/reference"))
    parser.add_argument("--conditions", help="comma-separated condition ids; default all")
    parser.add_argument("--tag-suffix", default="")
    args = parser.parse_args(argv)

    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    output_dir = Path(args.output_dir)
    runner = BenchmarkRunner(config, output_dir)
    wanted = set(args.conditions.split(",")) if args.conditions else None
    conditions = [c for c in config["reference_conditions"]
                  if wanted is None or c["id"] in wanted]
    if not conditions:
        parser.error("no matching conditions")

    rows, failures = [], []
    for condition in conditions:
        tag = condition["id"] + args.tag_suffix
        try:
            outcome = runner.run(condition, tag=tag)
            rows.extend(runner.result_rows(condition, outcome["records"]))
            pp = [r["avg_ts"] for r in rows if r["condition_id"] == condition["id"]
                  and r["test_type"] == "pp"]
            tg = [r["avg_ts"] for r in rows if r["condition_id"] == condition["id"]
                  and r["test_type"] == "tg"]
            print(f"[ok] {condition['id']}: pp={pp[-1] if pp else 'n/a'} "
                  f"tg={tg[-1] if tg else 'n/a'}", flush=True)
        except BenchmarkError as exc:
            failures.append((condition["id"], str(exc)))
            print(f"[fail] {condition['id']}: {exc}", flush=True)

    write_csv(output_dir / "reference_results.csv", rows)
    with open(output_dir / "failures.json", "w", encoding="utf-8") as handle:
        json.dump([{"condition_id": cid, "error": err} for cid, err in failures],
                  handle, ensure_ascii=False, indent=2)
    print(f"wrote {len(rows)} rows to {output_dir / 'reference_results.csv'}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
