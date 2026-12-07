"""P2-G3/G4: resource sampling during prefill/decode and monitor overhead.

Each invocation is one llama-bench process; the monitor covers the whole
process (model load included), which is recorded as sample_window=process.
Workloads are sized so timed repetitions dominate the window. G4 compares
identical decode workloads with the monitor OFF and ON.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
from datetime import datetime, timezone
from pathlib import Path

from benchmark_runner import BenchmarkRunner, DEFAULT_CONFIG, PROJECT_ROOT
from resource_monitor import ResourceMonitor

OUT = PROJECT_ROOT / "results/p2/resource"
FIGURES = PROJECT_ROOT / "results/p2/figures"

WORKLOADS = {
    "prefill": {"n_prompt": 2048, "n_gen": 0, "n_depth": 0},
    "decode": {"n_prompt": 0, "n_gen": 512, "n_depth": 512},
}
REPS = {
    "prefill": {"g3_1_cpu6": 2, "g3_2_cpuopt": 2, "g3_3_cuda8": 2, "g3_4_cuda99": 64},
    "decode": {"g3_1_cpu6": 1, "g3_2_cpuopt": 1, "g3_3_cuda8": 1, "g3_4_cuda99": 5},
}
G4_REPS = 1
G4_PAIRS = 5
G4_DECODE = {"n_prompt": 0, "n_gen": 256, "n_depth": 512}


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def best_decode_threads() -> tuple[int, str]:
    path = PROJECT_ROOT / "results/p2/cpu/thread_scaling.csv"
    if not path.exists():
        return 6, "thread_scaling.csv missing; default 6"
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    candidates = [r for r in rows if r["model_id"] == "qwen3-1.7b"
                  and r["test_type"] == "tg" and r["avg_ts"]]
    if not candidates:
        return 6, "no TG rows; default 6"
    best = max(candidates, key=lambda r: float(r["avg_ts"]))
    return int(best["threads"]), f"max TG t/s in {path.name}"


def modes() -> list[dict]:
    threads, basis = best_decode_threads()
    return [
        {"id": "g3_1_cpu6", "backend": "cpu", "n_gpu_layers": 0, "threads": 6,
         "mode": "CPU-only", "thread_basis": "fixed reference"},
        {"id": "g3_2_cpuopt", "backend": "cpu", "n_gpu_layers": 0, "threads": threads,
         "mode": "CPU-only", "thread_basis": basis},
        {"id": "g3_3_cuda8", "backend": "cuda", "n_gpu_layers": 8, "threads": 6,
         "mode": "partial offload", "thread_basis": "fixed reference"},
        {"id": "g3_4_cuda99", "backend": "cuda", "n_gpu_layers": 99, "threads": 6,
         "mode": "max offload", "thread_basis": "fixed reference"},
    ]


def run_with_monitor(runner: BenchmarkRunner, condition: dict, workload: str,
                     repetition: int, samples: list[dict]) -> dict:
    monitor_csv = OUT / "raw" / f"{condition['id']}_{workload}_r{repetition}_monitor.csv"
    monitor = ResourceMonitor(monitor_csv, interval_s=1.0).start()
    try:
        outcome = runner.run(condition, tag=condition["id"] + f"_{workload}_r{repetition}")
    finally:
        collected = monitor.stop()
    for sample in collected:
        sample.update({"condition_id": condition["id"], "workload": workload,
                       "repetition": repetition})
        samples.append(sample)
    record = outcome["records"][0]
    return {"condition_id": condition["id"], "workload": workload,
            "repetition": repetition, "avg_ts": record["avg_ts"],
            "avg_ns": record["avg_ns"], "stddev_ts": record["stddev_ts"],
            "samples": len(collected), "tag": outcome["meta"]["tag"]}


def median(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def write_csv(path: Path, rows: list[dict]) -> None:
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def summarize(samples: list[dict], runs: list[dict], mode_list: list[dict]) -> list[dict]:
    by_mode = {m["id"]: m for m in mode_list}
    rows = []
    keys = sorted({(r["condition_id"], r["workload"]) for r in runs})
    for condition_id, workload in keys:
        subset = [s for s in samples
                  if s["condition_id"] == condition_id and s["workload"] == workload]
        run_subset = [r for r in runs
                      if r["condition_id"] == condition_id and r["workload"] == workload]
        mode = by_mode[condition_id]
        rows.append({
            "condition_id": condition_id, "workload": workload,
            "mode": mode["mode"], "backend": mode["backend"],
            "n_gpu_layers": mode["n_gpu_layers"], "threads": mode["threads"],
            "thread_basis": mode["thread_basis"],
            "repetitions": len(run_subset),
            "avg_ts_median": round(median([r["avg_ts"] for r in run_subset]), 3),
            "avg_ns_median_ms": round(median([r["avg_ns"] for r in run_subset]) / 1e6, 3),
            "cpu_total_median": median([s.get("cpu_percent_total") for s in subset]),
            "cpu_process_median": median([s.get("cpu_percent_process") for s in subset]),
            "mem_percent_median": median([s.get("mem_percent") for s in subset]),
            "process_rss_median_mib": round((median(
                [s.get("process_rss_bytes") for s in subset]) or 0) / 1024**2, 1),
            "gpu_util_median": median([s.get("gpu_util_percent") for s in subset]),
            "gpu_mem_median_mib": median([s.get("gpu_mem_used_mib") for s in subset]),
            "power_median_w": median([s.get("gpu_power_w") for s in subset]),
            "temp_median_c": median([s.get("gpu_temp_c") for s in subset]),
            "n_samples": len(subset),
            "sample_window": "whole process including model load",
        })
    return rows


def run_g3(runner: BenchmarkRunner, samples: list[dict]) -> list[dict]:
    runs = []
    for mode in modes():
        for workload, params in WORKLOADS.items():
            reps = REPS[workload][mode["id"]]
            for repetition in range(1, 4):
                condition = {
                    "id": mode["id"], "model_id": "qwen3-1.7b",
                    "backend": mode["backend"], "n_gpu_layers": mode["n_gpu_layers"],
                    "threads": mode["threads"], **params, "repetitions": reps,
                }
                print(f"[g3] {mode['id']} {workload} r{repetition} reps={reps}",
                      flush=True)
                runs.append(run_with_monitor(runner, condition, workload,
                                             repetition, samples))
    return runs


def run_g4(runner: BenchmarkRunner, samples: list[dict]) -> list[dict]:
    rows = []
    n_gen = G4_DECODE["n_gen"]
    for mode in (m for m in modes() if m["id"] in ("g3_1_cpu6", "g3_4_cuda99")):
        condition = {
            "id": mode["id"], "model_id": "qwen3-1.7b", "backend": mode["backend"],
            "n_gpu_layers": mode["n_gpu_layers"], "threads": mode["threads"],
            **G4_DECODE, "repetitions": G4_REPS,
        }
        off_values, on_values = [], []
        for pair in range(1, G4_PAIRS + 1):
            # Alternate the order so slow drift in the shared machine does not
            # systematically favour either side.
            order = ("off", "on") if pair % 2 else ("on", "off")
            for action in order:
                if action == "off":
                    outcome = runner.run(
                        condition, tag=f"g4_{mode['id']}_off_r{pair}")
                    off_values.append(outcome["records"][0]["avg_ns"])
                else:
                    run = run_with_monitor(runner, condition, "g4_decode",
                                           pair, samples)
                    on_values.append(run["avg_ns"])
        off_ns, on_ns = median(off_values), median(on_values)
        off_ms, on_ms = off_ns / 1e6, on_ns / 1e6
        rows.append({
            "condition_id": mode["id"], "mode": mode["mode"],
            "workload": "decode 256 tokens from depth 512",
            "pairs": G4_PAIRS, "interleaved": "alternating order",
            "monitor_off_median_ms": round(off_ms, 3),
            "monitor_on_median_ms": round(on_ms, 3),
            "monitor_off_ts": round(n_gen * 1e9 / off_ns, 3),
            "monitor_on_ts": round(n_gen * 1e9 / on_ns, 3),
            "off_values_ms": ";".join(f"{v / 1e6:.3f}" for v in off_values),
            "on_values_ms": ";".join(f"{v / 1e6:.3f}" for v in on_values),
            "overhead_pct_ns": round((on_ms - off_ms) / off_ms * 100.0, 3),
            "definition": "(T_on - T_off) / T_off using the median avg_ns "
                          "(total time of the same 256-token timed section)",
        })
    return rows


def plot_timelines(samples: list[dict]) -> list[str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    FIGURES.mkdir(parents=True, exist_ok=True)
    produced = []
    for metric, name, ylabel in (
            ("cpu_percent_process", "cpu_utilization_timeline", "process CPU (%)"),
            ("gpu_util_percent", "gpu_utilization_timeline", "GPU utilization (%)")):
        fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
        for ax, workload in zip(axes, ("prefill", "decode")):
            for condition_id in ("g3_1_cpu6", "g3_3_cuda8", "g3_4_cuda99"):
                pts = [(s["elapsed_s"], s.get(metric)) for s in samples
                       if s["condition_id"] == condition_id
                       and s["workload"] == workload and s["repetition"] == 1
                       and s.get(metric) is not None]
                if pts:
                    ax.plot([p[0] for p in pts], [p[1] for p in pts],
                            label=condition_id)
            ax.set_title(workload)
            ax.set_xlabel("elapsed (s)")
            ax.grid(alpha=0.3)
            ax.legend(fontsize=7)
        axes[0].set_ylabel(ylabel)
        fig.tight_layout()
        path = FIGURES / f"{name}.png"
        fig.savefig(path, dpi=140)
        plt.close(fig)
        produced.append(str(path))
    return produced


def plot_memory(summary_rows: list[dict]) -> list[str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    produced = []
    for field, name, ylabel in (
            ("process_rss_median_mib", "memory_usage_comparison", "process RSS (MiB)"),
            ("gpu_mem_median_mib", "gpu_memory_usage_comparison", "GPU memory (MiB)")):
        labels = sorted({r["condition_id"] for r in summary_rows})
        workloads = ("prefill", "decode")
        x = range(len(labels))
        fig, ax = plt.subplots(figsize=(8, 4.2))
        width = 0.38
        for offset, workload in zip((-width / 2, width / 2), workloads):
            values = [next((r[field] for r in summary_rows
                            if r["condition_id"] == label and r["workload"] == workload),
                           None) for label in labels]
            ax.bar([i + offset for i in x], values, width=width, label=workload)
        ax.set_xticks(list(x))
        ax.set_xticklabels(labels, rotation=15, fontsize=8)
        ax.set_ylabel(ylabel)
        ax.set_title(f"{ylabel} by condition (median samples)")
        ax.grid(axis="y", alpha=0.3)
        ax.legend(fontsize=8)
        fig.tight_layout()
        path = FIGURES / f"{name}.png"
        fig.savefig(path, dpi=140)
        plt.close(fig)
        produced.append(str(path))
    return produced


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="P2-G3/G4 resource experiments")
    parser.add_argument("--config", default=str(DEFAULT_CONFIG))
    parser.add_argument("--suite", choices=["all", "g3", "g4"], default="all")
    args = parser.parse_args(argv)

    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    (OUT / "raw").mkdir(parents=True, exist_ok=True)
    runner = BenchmarkRunner(config, OUT)
    samples: list[dict] = []
    runs = run_g3(runner, samples) if args.suite in ("all", "g3") else []
    summary_rows = summarize(samples, runs, modes()) if runs else []
    write_csv(OUT / "resource_summary.csv", summary_rows)
    overhead = run_g4(runner, samples) if args.suite in ("all", "g4") else []
    if args.suite != "g4":
        write_csv(OUT / "resource_samples.csv", samples)
    write_csv(OUT / "monitor_overhead.csv", overhead)
    manifest_path = OUT / "run_manifest.json"
    manifest = {}
    if args.suite == "g4" and manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if args.suite != "g4":
        manifest["finished_utc"] = utc_now()
        manifest["g3_runs"] = runs
        manifest["figures"] = plot_timelines(samples) + plot_memory(summary_rows)
        manifest["note"] = ("monitor covers the whole process including model load; "
                            "GPU utilization includes unrelated resident workloads")
    manifest["g4_overhead"] = overhead
    manifest["g4_finished_utc"] = utc_now()
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(overhead, ensure_ascii=False, indent=2))
    print(f"samples={len(samples)} summary={len(summary_rows)} "
          f"figures={len(manifest.get('figures', []))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
