"""Summarize P1 environment, build, inference, benchmark and test artifacts."""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return ""


def _read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _read_csv(path: Path) -> list[dict]:
    try:
        with open(path, "r", encoding="utf-8", newline="") as handle:
            return list(csv.DictReader(handle))
    except FileNotFoundError:
        return []


def _env_lines(path: Path) -> dict:
    result = {}
    for line in _read_text(path).splitlines():
        if "=" in line and not line.startswith(" "):
            key, value = line.split("=", 1)
            result[key.strip()] = value.strip()
    return result


def _log_exit_code(path: Path) -> int | None:
    for line in reversed(_read_text(path).splitlines()):
        if line.startswith("EXIT CODE:"):
            try:
                return int(line.split(":", 1)[1].strip())
            except ValueError:
                return None
    return None


def build_summary(project_root: Path) -> dict:
    results = project_root / "qwen3-course-materials/results/p1"
    env_dir = results / "environment"
    build_dir = results / "build"
    llama = project_root / "llama.cpp"

    environment = {
        "host": _env_lines(env_dir / "environment.txt"),
        "cuda": _read_text(env_dir / "cuda_environment.txt"),
        "models": _read_json(env_dir / "model_sources.json", {"models": []}),
    }
    build = {
        "cpu": {
            "configure_exit": _log_exit_code(build_dir / "cpu_configure.log"),
            "build_exit": _log_exit_code(build_dir / "cpu_build.log"),
            "llama_cli": str(llama / "build-cpu/bin/Release/llama-cli.exe"),
            "llama_cli_exists": (llama / "build-cpu/bin/Release/llama-cli.exe").exists(),
            "llama_bench_exists": (llama / "build-cpu/bin/Release/llama-bench.exe").exists(),
        },
        "cuda": {
            "configure_exit": _log_exit_code(build_dir / "cuda_configure.log"),
            "build_exit": _log_exit_code(build_dir / "cuda_build.log"),
            "llama_cli": str(llama / "build-cuda/bin/Release/llama-cli.exe"),
            "llama_cli_exists": (llama / "build-cuda/bin/Release/llama-cli.exe").exists(),
            "llama_bench_exists": (llama / "build-cuda/bin/Release/llama-bench.exe").exists(),
        },
    }
    inference_rows = _read_csv(results / "inference/inference_results.csv")
    benchmark_rows = _read_csv(results / "benchmark/benchmark_results.csv")
    inference = {
        "total": len(inference_rows),
        "success": sum(1 for row in inference_rows if row.get("status") == "success"),
        "failed": sum(1 for row in inference_rows if row.get("status") != "success"),
        "rows": inference_rows,
    }
    benchmark = {
        "total": len(benchmark_rows),
        "success": sum(1 for row in benchmark_rows if row.get("status") == "success"),
        "failed": sum(1 for row in benchmark_rows if row.get("status") != "success"),
        "rows": benchmark_rows,
    }
    tests = _read_json(results / "summary/test_results.json", {"status": "not_run"})
    return {
        "environment": environment,
        "build": build,
        "models": environment["models"].get("models", []),
        "inference": inference,
        "benchmark": benchmark,
        "tests": tests,
    }


def write_summary(project_root: Path) -> dict:
    summary = build_summary(project_root)
    out_dir = project_root / "qwen3-course-materials/results/p1/summary"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "p1_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    with open(out_dir / "p1_inference_summary.csv", "w", newline="", encoding="utf-8") as handle:
        fields = ["case_id", "model_id", "build_type", "requested_gpu_layers",
                  "actual_offloaded_layers", "total_offloadable_layers", "prompt_tokens",
                  "generated_tokens", "prompt_eval_tokens_per_second",
                  "generation_tokens_per_second", "status"]
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(summary["inference"]["rows"])

    with open(out_dir / "p1_benchmark_summary.csv", "w", newline="", encoding="utf-8") as handle:
        fields = ["case_id", "model_id", "build_type", "backend", "requested_gpu_layers",
                  "reported_gpu_layers", "actual_offloaded_layers", "threads", "test_type",
                  "mean_tokens_per_second", "std_tokens_per_second", "status"]
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(summary["benchmark"]["rows"])
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", default=str(Path(__file__).resolve().parents[3]))
    args = parser.parse_args(argv)
    project_root = Path(args.project_root).resolve()
    summary = write_summary(project_root)
    print(json.dumps({
        "cpu_build": summary["build"]["cpu"],
        "cuda_build": summary["build"]["cuda"],
        "inference": {k: summary["inference"][k] for k in ("total", "success", "failed")},
        "benchmark": {k: summary["benchmark"][k] for k in ("total", "success", "failed")},
        "tests": summary["tests"].get("status"),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
