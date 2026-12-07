"""P2-H plotting module: every figure is built from result CSVs on disk."""
from __future__ import annotations

import csv
import json
import statistics
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RESULTS = PROJECT_ROOT / "results/p2"
FIGURES = RESULTS / "figures"
MODELS = [("qwen3-1.7b", "Qwen3-1.7B"), ("qwen3-0.6b", "Qwen3-0.6B")]


def load_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def save(fig, name: str) -> str:
    FIGURES.mkdir(parents=True, exist_ok=True)
    path = FIGURES / name
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return str(path)


def reference_bars(test_type: str, name: str, title: str) -> str | None:
    rows = load_csv(RESULTS / "reference/repeat1/reference_results.csv")
    if not rows:
        return None
    fig, ax = plt.subplots(figsize=(7.5, 4.6))
    width = 0.26
    conditions = [("cpu", 0, "CPU"), ("cuda", 0, "CUDA ngl0"),
                  ("cuda", 99, "CUDA ngl99")]
    x = range(len(MODELS))
    for offset, (backend, ngl, label) in zip((-width, 0, width), conditions):
        values, errors = [], []
        for model_id, _ in MODELS:
            row = next((r for r in rows if r["model_id"] == model_id
                        and r["backend"] == backend
                        and int(r["requested_n_gpu_layers"]) == ngl
                        and r["test_type"] == test_type), None)
            values.append(num(row["avg_ts"]) if row else 0)
            errors.append(num(row["stddev_ts"]) if row else 0)
        ax.bar([i + offset for i in x], values, width=width, yerr=errors,
               capsize=3, label=label)
    ax.set_xticks(list(x))
    ax.set_xticklabels([label for _, label in MODELS])
    ax.set_ylabel("throughput (tokens/s)")
    ax.set_yscale("log")
    ax.set_title(title)
    ax.grid(axis="y", alpha=0.3)
    ax.legend()
    return save(fig, name)


def plot_reference() -> list[str]:
    produced = []
    for test_type, name, title in (
            ("pp", "reference_pp_comparison.png",
             "Reference prefill (p512) by backend"),
            ("tg", "reference_tg_comparison.png",
             "Reference decode (n128) by backend")):
        path = reference_bars(test_type, name, title)
        if path:
            produced.append(path)
    return produced


def plot_thread_scaling() -> list[str]:
    rows = load_csv(RESULTS / "cpu/thread_scaling.csv")
    if not rows:
        return []
    produced = []
    for test_type, name in (("pp", "cpu_thread_scaling.png"),
                            ("tg", "cpu_thread_scaling_tg.png")):
        fig, ax = plt.subplots(figsize=(7.5, 4.6))
        for model_id, label in MODELS:
            pts = sorted((int(r["threads"]), num(r["avg_ts"]), num(r["stddev_ts"]))
                         for r in rows if r["model_id"] == model_id
                         and r["test_type"] == test_type)
            if pts:
                ax.errorbar([p[0] for p in pts], [p[1] for p in pts],
                            yerr=[p[2] for p in pts], marker="o", capsize=3,
                            label=label)
        ax.set_xlabel("threads")
        ax.set_ylabel("throughput (tokens/s)")
        ax.set_title(f"CPU {test_type.upper()} throughput vs threads (p512/n128)")
        ax.grid(alpha=0.3)
        ax.legend()
        produced.append(save(fig, name))
    fig, ax = plt.subplots(figsize=(7.5, 4.6))
    for model_id, label in MODELS:
        for test_type in ("pp", "tg"):
            pts = sorted((int(r["threads"]), num(r["parallel_efficiency"]))
                         for r in rows if r["model_id"] == model_id
                         and r["test_type"] == test_type)
            if pts:
                ax.plot([p[0] for p in pts], [p[1] for p in pts], marker="o",
                        label=f"{label} {test_type.upper()}")
    ax.set_xlabel("threads")
    ax.set_ylabel("speedup / threads")
    ax.set_title("CPU parallel efficiency")
    ax.grid(alpha=0.3)
    ax.legend(fontsize=8)
    produced.append(save(fig, "cpu_parallel_efficiency.png"))
    return produced


def plot_affinity() -> list[str]:
    rows = load_csv(RESULTS / "cpu/core_type_comparison.csv")
    rows = [r for r in rows if r["test_type"] in ("pp", "tg")]
    if not rows:
        return []
    cases = []
    for row in rows:
        if row["condition_id"] not in cases:
            cases.append(row["condition_id"])
    fig, ax = plt.subplots(figsize=(10, 4.8))
    width = 0.38
    x = range(len(cases))
    for offset, test_type in ((-width / 2, "pp"), (width / 2, "tg")):
        values, errors = [], []
        for case in cases:
            row = next((r for r in rows if r["condition_id"] == case
                        and r["test_type"] == test_type), None)
            values.append(num(row["avg_ts"]) if row else 0)
            errors.append(num(row["stddev_ts"]) if row else 0)
        ax.bar([i + offset for i in x], values, width=width, yerr=errors,
               capsize=2, label=test_type.upper())
    ax.set_xticks(list(x))
    ax.set_xticklabels(cases, rotation=25, ha="right", fontsize=8)
    ax.set_ylabel("throughput (tokens/s)")
    ax.set_title("Qwen3-1.7B CPU affinity cases (verified masks)")
    ax.grid(axis="y", alpha=0.3)
    ax.legend()
    return [save(fig, "pcore_ecore_comparison.png")]


def plot_offload() -> list[str]:
    rows = load_csv(RESULTS / "offload/offload_results.csv")
    if not rows:
        return []
    produced = []
    for test_type, name in (("pp", "offload_pp_curve.png"),
                            ("tg", "offload_tg_curve.png")):
        fig, ax = plt.subplots(figsize=(7.5, 4.6))
        for model_id, label in MODELS:
            pts = sorted((int(r["requested_gpu_layers"]), num(r["avg_ts"]),
                          num(r["stddev_ts"])) for r in rows
                         if r["model_id"] == model_id and r["test_type"] == test_type)
            if pts:
                ax.errorbar([p[0] for p in pts], [p[1] for p in pts],
                            yerr=[p[2] for p in pts], marker="o", capsize=3,
                            label=label)
        ax.set_xlabel("requested -ngl (99 = max)")
        ax.set_ylabel("throughput (tokens/s)")
        ax.set_yscale("log")
        ax.set_title(f"CUDA offload {test_type.upper()} curve (t=6, p512/n128)")
        ax.grid(alpha=0.3)
        ax.legend()
        produced.append(save(fig, name))
    return produced


def plot_context() -> list[str]:
    produced = []
    rows = load_csv(RESULTS / "context/prefill_length_results.csv")
    if rows:
        fig, ax = plt.subplots(figsize=(7.5, 4.6))
        for ngl in (0, 8, 99):
            pts = sorted((num(r["requested_context"]), num(r["avg_ts"]),
                          num(r["stddev_ts"])) for r in rows
                         if int(r["n_gpu_layers"]) == ngl)
            if pts:
                ax.errorbar([p[0] for p in pts], [p[1] for p in pts],
                            yerr=[p[2] for p in pts], marker="o", capsize=3,
                            label=f"ngl={ngl}")
        ax.set_xlabel("prompt length (tokens)")
        ax.set_ylabel("prefill throughput (tokens/s)")
        ax.set_title("Qwen3-1.7B prefill length curve")
        ax.grid(alpha=0.3)
        ax.legend()
        produced.append(save(fig, "prefill_length_curve.png"))

    rows = load_csv(RESULTS / "context/decode_depth_results.csv")
    if rows:
        fig, ax = plt.subplots(figsize=(7.5, 4.6))
        for backend, ngl, label in (("cpu", 0, "CPU"), ("cuda", 8, "CUDA ngl8"),
                                    ("cuda", 99, "CUDA ngl99")):
            pts = sorted((num(r["requested_context"]) - 128, num(r["avg_ts"]),
                          num(r["stddev_ts"])) for r in rows
                         if r["backend"] == backend
                         and int(r["n_gpu_layers"]) == ngl)
            if pts:
                ax.errorbar([p[0] for p in pts], [p[1] for p in pts],
                            yerr=[p[2] for p in pts], marker="o", capsize=3,
                            label=label)
        ax.set_xlabel("context depth before decode (tokens)")
        ax.set_ylabel("decode throughput (tokens/s)")
        ax.set_title("Qwen3-1.7B decode depth curve")
        ax.grid(alpha=0.3)
        ax.legend()
        produced.append(save(fig, "decode_depth_curve.png"))
    return produced


def plot_kv() -> list[str]:
    rows = load_csv(RESULTS / "context/kv_cache_results.csv")
    if not rows:
        return []
    labels = [r["condition_id"].replace("kv_", "") for r in rows]
    theory = [num(r["theoretical_kv_mib"]) for r in rows]
    actual = [num(r["actual_allocated_kv_mib"]) for r in rows]
    fig, ax = plt.subplots(figsize=(11, 4.8))
    x = range(len(rows))
    ax.bar([i - 0.2 for i in x], theory, width=0.4, label="theoretical f16 KV")
    ax.bar([i + 0.2 for i in x], actual, width=0.4,
           label="preallocated buffer (log)")
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels, rotation=30, ha="right", fontsize=7)
    ax.set_ylabel("KV cache (MiB)")
    ax.set_title("KV cache: theoretical capacity vs preallocated buffer (-c)")
    ax.grid(axis="y", alpha=0.3)
    ax.legend()
    return [save(fig, "kv_cache_comparison.png")]


def plot_microbench() -> list[str]:
    produced = []
    cpu = load_csv(RESULTS / "microbench/cpu_memory_bandwidth.csv")
    if cpu:
        fig, ax = plt.subplots(figsize=(7.5, 4.6))
        for op in ("copy", "scale", "add", "triad"):
            pts = []
            for threads in sorted({int(r["threads"]) for r in cpu}):
                values = [num(r["effective_bandwidth_gbps"]) for r in cpu
                          if r["operation"] == op and int(r["threads"]) == threads]
                values = [v for v in values if v is not None]
                if values:
                    pts.append((threads, statistics.median(values)))
            if pts:
                ax.plot([p[0] for p in pts], [p[1] for p in pts], marker="o",
                        label=op)
        ax.set_xlabel("threads")
        ax.set_ylabel("effective bandwidth (GB/s)")
        ax.set_title("CPU memory bandwidth (128 MiB arrays, median)")
        ax.grid(alpha=0.3)
        ax.legend()
        produced.append(save(fig, "cpu_memory_bandwidth.png"))

    gpu = load_csv(RESULTS / "microbench/gpu_memory_bandwidth.csv")
    if gpu:
        fig, ax = plt.subplots(figsize=(7.5, 4.6))
        for test in sorted({r["test"] for r in gpu}):
            pts = []
            for size in sorted({float(r["size_mib"]) for r in gpu}):
                values = [num(r["gbps_event"]) for r in gpu
                          if r["test"] == test and float(r["size_mib"]) == size]
                values = [v for v in values if v is not None]
                if values:
                    pts.append((size, statistics.median(values)))
            if pts:
                ax.plot([p[0] for p in pts], [p[1] for p in pts], marker="o",
                        label=test)
        ax.set_xlabel("buffer size (MiB)")
        ax.set_ylabel("effective bandwidth (GB/s)")
        ax.set_title("GPU device copy bandwidth (event time, median)")
        ax.grid(alpha=0.3)
        ax.legend()
        produced.append(save(fig, "gpu_memory_bandwidth.png"))

    pcie = load_csv(RESULTS / "microbench/pcie_bandwidth.csv")
    if pcie:
        fig, ax = plt.subplots(figsize=(8, 4.6))
        tests = sorted({r["test"] for r in pcie})
        size = 256.0
        event = [statistics.median([num(r["gbps_event"]) for r in pcie
                                    if r["test"] == t
                                    and float(r["size_mib"]) == size])
                 for t in tests]
        wall = [statistics.median([num(r["gbps_wall"]) for r in pcie
                                   if r["test"] == t
                                   and float(r["size_mib"]) == size])
                for t in tests]
        x = range(len(tests))
        ax.bar([i - 0.2 for i in x], event, width=0.4, label="CUDA event")
        ax.bar([i + 0.2 for i in x], wall, width=0.4, label="host wall")
        ax.set_xticks(list(x))
        ax.set_xticklabels(tests, rotation=15, fontsize=8)
        ax.set_ylabel("transfer bandwidth (GB/s)")
        ax.set_title("PCIe transfer bandwidth at 256 MiB (median)")
        ax.grid(axis="y", alpha=0.3)
        ax.legend()
        produced.append(save(fig, "pcie_bandwidth.png"))
    return produced


def plot_resource() -> list[str]:
    rows = load_csv(RESULTS / "resource/resource_summary.csv")
    if not rows:
        return []
    labels = sorted({r["condition_id"] for r in rows})
    x = range(len(labels))
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4))
    for ax, field, title in ((axes[0], "cpu_process_median", "process CPU (%)"),
                             (axes[1], "gpu_util_median", "GPU utilization (%)")):
        width = 0.38
        for offset, workload in zip((-width / 2, width / 2), ("prefill", "decode")):
            values = [num(next((r[field] for r in rows
                                if r["condition_id"] == label
                                and r["workload"] == workload), None))
                      for label in labels]
            ax.bar([i + offset for i in x], values, width=width, label=workload)
        ax.set_xticks(list(x))
        ax.set_xticklabels(labels, rotation=15, fontsize=8)
        ax.set_title(title)
        ax.grid(axis="y", alpha=0.3)
        ax.legend(fontsize=8)
    return [save(fig, "resource_comparison.png")]


def plot_roofline(device: str, name: str) -> str | None:
    theory = load_csv(RESULTS / "analysis/theory_vs_measurement.csv")
    compute = load_csv(RESULTS / "theory/model_compute.csv")
    if not theory:
        return None
    fig, ax = plt.subplots(figsize=(7.5, 4.8))
    bw = None
    points = []
    mode = "cpu" if device == "cpu" else "cuda_ngl99"
    for row in theory:
        if row["model_id"] != "qwen3-1.7b" or row["mode"] != mode:
            continue
        context = int(row["context"])
        workload = row["workload"]
        comp = next((c for c in compute if c["model_id"] == "qwen3-1.7b"
                     and int(c["context"]) == context), None)
        if not comp:
            continue
        flops = (num(comp["decode_total_flops"]) if workload == "tg"
                 else num(comp["prefill_total_flops"]) / context)
        bytes_ = num(row["bytes_per_token_assumed"])
        ts = num(row["measured_ts"])
        if not flops or not bytes_ or not ts:
            continue
        ai = flops / bytes_
        achieved = flops * ts
        points.append((ai, achieved, f"{workload}@{context}"))
        bw = bw or num(row["measured_hardware_bandwidth_gbps"])
    if bw:
        xs = [10 ** (i / 20) for i in range(-20, 61)]
        ax.plot(xs, [x * bw * 1e9 for x in xs], "--", color="gray",
                label=f"bandwidth roofline ({bw:.1f} GB/s)")
    for ai, achieved, label in points:
        ax.scatter([ai], [achieved], s=40)
        ax.annotate(label, (ai, achieved), fontsize=7,
                    textcoords="offset points", xytext=(4, 4))
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("arithmetic intensity (FLOP/byte, estimated)")
    ax.set_ylabel("throughput (FLOP/s)")
    ax.set_title(f"Qwen3-1.7B bandwidth-only roofline ({device.upper()}); "
                 "compute peak unavailable")
    ax.grid(alpha=0.3, which="both")
    ax.legend()
    return save(fig, name)


def main() -> int:
    produced = []
    produced += plot_reference()
    produced += plot_thread_scaling()
    produced += plot_affinity()
    produced += plot_offload()
    produced += plot_context()
    produced += plot_kv()
    produced += plot_microbench()
    produced += plot_resource()
    for device, name in (("cpu", "roofline_cpu.png"), ("gpu", "roofline_gpu.png")):
        path = plot_roofline(device, name)
        if path:
            produced.append(path)
    manifest = {"figures": produced, "count": len(produced)}
    (FIGURES / "figure_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
