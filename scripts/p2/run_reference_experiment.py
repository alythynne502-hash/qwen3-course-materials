"""Run the P2-C reference conditions (7 conditions, pp512/tg128, 5 reps).

Writes normalized CSV, raw llama-bench output, environment snapshot and a run
manifest. A failed condition is recorded and does not stop the remaining ones.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

from benchmark_runner import (BenchmarkError, BenchmarkRunner, DEFAULT_CONFIG,
                              PROJECT_ROOT, resolve, write_csv)
from resource_monitor import ResourceMonitor, summarize

DEFAULT_OUTPUT = PROJECT_ROOT / "results/p2/reference"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def run_quiet(command: list[str], cwd: Path | None = None) -> dict:
    try:
        proc = subprocess.run(command, cwd=str(cwd) if cwd else None,
                              capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=120)
        return {"command": command, "returncode": proc.returncode,
                "stdout": proc.stdout.strip(), "stderr": proc.stderr.strip()}
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"command": command, "error": str(exc)}


def gpu_snapshot() -> dict:
    query = "name,utilization.gpu,memory.used,memory.total,power.draw,temperature.gpu"
    return run_quiet(["nvidia-smi", f"--query-gpu={query}",
                      "--format=csv,noheader,nounits"])


def background_sample(seconds: float = 3.0, interval: float = 0.5) -> dict:
    monitor = ResourceMonitor(PROJECT_ROOT / "results/p2/reference/raw/background_before.csv",
                              interval_s=interval).start()
    time.sleep(seconds)
    samples = monitor.stop()
    return {
        "duration_s": seconds,
        "cpu_percent_total": summarize(samples, "cpu_percent_total"),
        "mem_percent": summarize(samples, "mem_percent"),
        "gpu_util_percent": summarize(samples, "gpu_util_percent"),
        "gpu_mem_used_mib": summarize(samples, "gpu_mem_used_mib"),
    }


def environment_snapshot(config: dict) -> dict:
    llama_root = PROJECT_ROOT.parent / "llama.cpp"
    hardware_path = PROJECT_ROOT / "results/p2/environment/hardware_actual.json"
    versions = {}
    for backend, path in config["binaries"].items():
        exe = resolve(path)
        versions[backend] = run_quiet([str(exe), "--version"]) if exe.exists() else {
            "error": f"missing binary {exe}"}
    return {
        "background_before_run": background_sample(),
        "captured_utc": utc_now(),
        "llama_cpp_dir": str(llama_root),
        "llama_cpp_commit": run_quiet(["git", "-C", str(llama_root), "rev-parse", "HEAD"]),
        "bench_versions": versions,
        "hardware_actual_file": str(hardware_path),
        "hardware_actual": json.loads(hardware_path.read_text(encoding="utf-8"))
        if hardware_path.exists() else None,
        "gpu_before": gpu_snapshot(),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run P2-C reference experiment")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--conditions", help="comma-separated ids; default all")
    parser.add_argument("--monitor-output", help="CSV path for decile-level resource samples during the pass")
    args = parser.parse_args(argv)

    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    runner = BenchmarkRunner(config, output_dir)
    wanted = set(args.conditions.split(",")) if args.conditions else None
    conditions = [c for c in config["reference_conditions"]
                  if wanted is None or c["id"] in wanted]
    if not conditions:
        parser.error("no matching conditions")

    env = environment_snapshot(config)
    (output_dir / "environment_snapshot.json").write_text(
        json.dumps(env, ensure_ascii=False, indent=2), encoding="utf-8")

    monitor = None
    if args.monitor_output:
        monitor = ResourceMonitor(Path(args.monitor_output), interval_s=1.0).start()
    started = utc_now()
    rows, failures, runs = [], [], []
    for condition in conditions:
        try:
            outcome = runner.run(condition)
            condition_rows = runner.result_rows(condition, outcome["records"])
            rows.extend(condition_rows)
            runs.append(outcome["meta"])
            print(f"[ok] {condition['id']} records={len(outcome['records'])} "
                  f"duration={outcome['meta']['duration_s']}s", flush=True)
        except BenchmarkError as exc:
            failures.append({"condition_id": condition["id"], "error": str(exc)})
            print(f"[fail] {condition['id']}: {exc}", flush=True)

    monitor_summary = None
    if monitor:
        samples = monitor.stop()
        monitor_summary = {
            "samples": len(samples),
            "cpu_percent_total": summarize(samples, "cpu_percent_total"),
            "mem_percent": summarize(samples, "mem_percent"),
            "gpu_util_percent": summarize(samples, "gpu_util_percent"),
            "gpu_mem_used_mib": summarize(samples, "gpu_mem_used_mib"),
            "gpu_power_w": summarize(samples, "gpu_power_w"),
            "gpu_clock_sm_mhz": summarize(samples, "gpu_clock_sm_mhz"),
        }

    write_csv(output_dir / "reference_results.csv", rows)
    (output_dir / "failures.json").write_text(
        json.dumps(failures, ensure_ascii=False, indent=2), encoding="utf-8")
    manifest = {
        "started_utc": started, "finished_utc": utc_now(),
        "config_file": str(Path(args.config).resolve()),
        "conditions_requested": [c["id"] for c in conditions],
        "runs": runs, "failures": failures,
        "monitor_summary": monitor_summary,
        "gpu_after": gpu_snapshot(),
        "note": "Each run yields one PP record and one TG record; samples_ts holds per-rep throughput.",
    }
    (output_dir / "run_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\nrows={len(rows)} failures={len(failures)} -> {output_dir}")
    for row in rows:
        print(f"{row['condition_id']:22s} {row['test_type']:2s} "
              f"threads={row['n_threads']} ngl={row['n_gpu_layers_reported']} "
              f"{float(row['avg_ts']):.2f} t/s (sd {float(row['stddev_ts']):.2f})")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
