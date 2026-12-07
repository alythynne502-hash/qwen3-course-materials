"""Run the P1-H llama-bench smoke matrix and save raw machine-readable output."""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path


def load_benchmark_config(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    for key in ("cases", "threads", "repetitions", "prompt_tokens", "generation_tokens"):
        if key not in data:
            raise ValueError(f"benchmark config missing '{key}'")
    return data


def resolve_bench(project_root: Path, build: str) -> Path:
    mapping = {"cpu": "build-cpu", "cuda": "build-cuda"}
    exe = project_root / "llama.cpp" / mapping[build] / "bin" / "Release" / "llama-bench.exe"
    if not exe.exists():
        raise FileNotFoundError(f"llama-bench not found: {exe}")
    return exe


def build_benchmark_command(exe: Path, model_path: Path, n_prompt: int, n_gen: int,
                            threads: int, ngl: int, repetitions: int, help_text: str) -> list[str]:
    required = ["-m", "-p", "-n", "-t", "-ngl", "-r", "-o"]
    missing = [flag for flag in required if flag not in help_text]
    if missing:
        raise ValueError(f"llama-bench help does not list expected flags: {missing}")
    return [
        str(exe),
        "-m", str(model_path),
        "-p", str(n_prompt),
        "-n", str(n_gen),
        "-t", str(threads),
        "-ngl", str(ngl),
        "-r", str(repetitions),
        "-o", "json",
    ]


def run_benchmark_case(case: dict, exe: Path, model_path: Path, config: dict,
                       out_dir: Path, help_text: str) -> dict:
    cmd = build_benchmark_command(
        exe, model_path, config["prompt_tokens"], config["generation_tokens"],
        config["threads"], case["gpu_layers"], config["repetitions"], help_text)
    started = time.time()
    start_iso = datetime.now(timezone.utc).isoformat()
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=config.get("timeout_seconds", 900))
        timed_out = False
    except subprocess.TimeoutExpired as exc:
        proc = None
        timed_out = True
        stdout = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        stderr = (exc.stderr or "") if isinstance(exc.stderr, str) else ""
    wall = time.time() - started

    if proc is not None:
        stdout, stderr, exit_code = proc.stdout, proc.stderr, proc.returncode
    else:
        exit_code = None
    status = "success" if (exit_code == 0 and not timed_out) else "failed"

    raw_records = []
    parse_error = None
    if status == "success":
        try:
            parsed = json.loads(stdout)
            raw_records = parsed if isinstance(parsed, list) else [parsed]
        except json.JSONDecodeError as exc:
            parse_error = f"JSONDecodeError: {exc}"
            status = "failed"

    (out_dir / f"{case['id']}_raw.json").write_text(
        json.dumps(raw_records, ensure_ascii=False, indent=2), encoding="utf-8")
    (out_dir / f"{case['id']}_stdout.txt").write_text(stdout or "", encoding="utf-8")
    (out_dir / f"{case['id']}_stderr.txt").write_text(stderr or "", encoding="utf-8")
    execution = {
        "case_id": case["id"],
        "model_id": case["model_id"],
        "build_type": case["build"],
        "requested_gpu_layers": case["gpu_layers"],
        "command": cmd,
        "started_utc": start_iso,
        "wall_time_s": round(wall, 3),
        "exit_code": exit_code,
        "timed_out": timed_out,
        "status": status,
        "parse_error": parse_error,
        "record_count": len(raw_records),
        "repetitions": config["repetitions"],
    }
    (out_dir / f"{case['id']}_execution.json").write_text(
        json.dumps(execution, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"execution": execution, "records": raw_records}


def parse_benchmark_output(records: list, execution: dict, model_id: str, quantization: str) -> list[dict]:
    """Normalize llama-bench records. Missing fields stay None; no values are inferred."""
    rows = []
    for record in records:
        n_prompt = record.get("n_prompt")
        n_gen = record.get("n_gen")
        if n_prompt and not n_gen:
            test_type = "prompt_processing"
        elif n_gen and not n_prompt:
            test_type = "token_generation"
        else:
            test_type = None
        rows.append({
            "case_id": execution["case_id"],
            "model_id": model_id,
            "quantization": quantization,
            "build_type": execution["build_type"],
            "backend": record.get("backends"),
            "requested_gpu_layers": execution["requested_gpu_layers"],
            "reported_gpu_layers": record.get("n_gpu_layers"),
            "actual_offloaded_layers": None,
            "threads": record.get("n_threads"),
            "test_type": test_type,
            "prompt_tokens": n_prompt,
            "generation_tokens": n_gen,
            "repetitions": execution.get("repetitions"),
            "mean_tokens_per_second": record.get("avg_ts"),
            "std_tokens_per_second": record.get("stddev_ts"),
            "mean_time_ns": record.get("avg_ns"),
            "std_time_ns": record.get("stddev_ns"),
            "wall_time_s": execution.get("wall_time_s"),
            "status": execution.get("status"),
            "error_message": execution.get("parse_error") or "",
            "model_type": record.get("model_type"),
            "model_size": record.get("model_size"),
            "model_n_params": record.get("model_n_params"),
            "samples_ts": record.get("samples_ts"),
            "samples_ns": record.get("samples_ns"),
        })
    return rows


def compute_speedup(baseline: dict, candidate: dict) -> float:
    """Throughput ratio, only for rows that are actually comparable."""
    keys = ("model_id", "quantization", "test_type", "prompt_tokens", "generation_tokens", "threads")
    mismatched = [key for key in keys if baseline.get(key) != candidate.get(key)]
    if mismatched:
        raise ValueError(f"rows are not comparable: {', '.join(mismatched)} differ")
    if baseline.get("status") != "success" or candidate.get("status") != "success":
        raise ValueError("only successful rows can be compared")
    try:
        base_ts = float(baseline.get("mean_tokens_per_second"))
        cand_ts = float(candidate.get("mean_tokens_per_second"))
    except (TypeError, ValueError):
        raise ValueError("throughput value missing")
    if base_ts == 0:
        raise ValueError("baseline throughput is zero")
    return cand_ts / base_ts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", default=str(Path(__file__).resolve().parents[3]))
    parser.add_argument("--only", action="append", default=None)
    args = parser.parse_args(argv)

    project_root = Path(args.project_root).resolve()
    config = load_benchmark_config(project_root / "qwen3-course-materials/configs/p1/smoke_benchmark.json")
    models = json.loads((project_root / "qwen3-course-materials/configs/p1/models.json")
                        .read_text(encoding="utf-8"))["models"]
    model_info = {m["model_id"]: m for m in models}
    out_dir = project_root / "qwen3-course-materials/results/p1/benchmark"
    out_dir.mkdir(parents=True, exist_ok=True)

    cases = config["cases"] if not args.only else [c for c in config["cases"] if c["id"] in set(args.only)]
    all_rows = []
    for case in cases:
        model = model_info[case["model_id"]]
        model_path = project_root / model["local_dir"] / model["filename"]
        exe = resolve_bench(project_root, case["build"])
        help_text = subprocess.run([str(exe), "--help"], capture_output=True, text=True,
                                   encoding="utf-8", errors="replace", timeout=60).stdout
        print(f"== {case['id']}: {case['model_id']} {case['build']} ngl={case['gpu_layers']}")
        try:
            outcome = run_benchmark_case(case, exe, model_path, config, out_dir, help_text)
            rows = parse_benchmark_output(outcome["records"], outcome["execution"],
                                          case["model_id"], model["quantization"])
            record_count = len(outcome["records"])
        except Exception as exc:
            execution = {"case_id": case["id"], "model_id": case["model_id"],
                         "build_type": case["build"], "requested_gpu_layers": case["gpu_layers"],
                         "status": "failed", "error": f"{type(exc).__name__}: {exc}",
                         "exit_code": None, "wall_time_s": None}
            (out_dir / f"{case['id']}_execution.json").write_text(
                json.dumps(execution, ensure_ascii=False, indent=2), encoding="utf-8")
            rows = [{"case_id": case["id"], "model_id": case["model_id"], "build_type": case["build"],
                     "requested_gpu_layers": case["gpu_layers"], "status": "failed",
                     "error_message": execution["error"]}]
            record_count = 0
        all_rows.extend(rows)
        print(f"   status={rows[0].get('status') if rows else 'none'} records={record_count}")

    fields = ["case_id", "model_id", "quantization", "build_type", "backend", "requested_gpu_layers",
              "reported_gpu_layers", "actual_offloaded_layers", "threads", "test_type",
              "prompt_tokens", "generation_tokens", "repetitions", "mean_tokens_per_second",
              "std_tokens_per_second", "mean_time_ns", "std_time_ns", "wall_time_s", "status",
              "error_message", "model_type", "model_size", "model_n_params"]
    with open(out_dir / "benchmark_results.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(all_rows)
    failed = sum(1 for row in all_rows if row.get("status") != "success")
    print(f"Benchmark cases: {len(cases)}, normalized rows: {len(all_rows)}, failed rows: {failed}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
