#!/usr/bin/env python3
"""Generate the P7 paper figure set from audited P1-P6 result files.

Every figure is drawn from existing CSV/JSON data; no value is retyped from a
report. Figures are written as SVG (editable) and 300-dpi PNG.
"""

from __future__ import annotations

import csv
import json
import math
import statistics as st
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
FIG_DIR = ROOT / "figures" / "p7"
FIG_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update(
    {
        "font.size": 9,
        "axes.titlesize": 10,
        "axes.labelsize": 9,
        "legend.fontsize": 7.5,
        "xtick.labelsize": 8,
        "ytick.labelsize": 8,
        "axes.grid": True,
        "grid.alpha": 0.28,
        "grid.linewidth": 0.6,
        "figure.dpi": 150,
        "savefig.dpi": 300,
        "svg.fonttype": "none",
        "axes.spines.top": False,
        "axes.spines.right": False,
    }
)

C_BLUE = "#0072B2"
C_ORANGE = "#D55E00"
C_GREEN = "#009E73"
C_PINK = "#CC79A7"
C_YELLOW = "#E69F00"
C_SKY = "#56B4E9"
C_GREY = "#666666"
C_LIGHT = "#B0B0B0"
PALETTE = [C_BLUE, C_ORANGE, C_GREEN, C_PINK, C_YELLOW, C_SKY]


def read(rel: str) -> list[dict[str, str]]:
    with (ROOT / rel).open("r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def flt(value) -> float:
    return float(str(value).strip())


def save(fig, name: str) -> None:
    fig.savefig(FIG_DIR / f"{name}.svg", bbox_inches="tight")
    fig.savefig(FIG_DIR / f"{name}.png", bbox_inches="tight", dpi=300)
    plt.close(fig)


def note(ax, text: str, loc: str = "upper left") -> None:
    x, y = {"upper left": (0.01, 0.99), "upper right": (0.99, 0.99),
            "lower left": (0.01, 0.01), "lower right": (0.99, 0.01)}[loc]
    ax.text(
        x, y, text, transform=ax.transAxes, ha="left" if "left" in loc else "right",
        va="top" if "upper" in loc else "bottom", fontsize=7, color=C_GREY,
    )


def short_condition(name: str) -> str:
    parts = name.split("_")
    backend = parts[0].upper()
    length = next(p for p in parts if p.startswith("l"))
    parallel = next(p for p in parts if p.startswith("np"))
    return f"{backend} {length.upper()} {parallel.upper()}"


# ---------------------------------------------------------------- Fig01
def fig01() -> None:
    rel = "results/p2/reference/repeat1/reference_results.csv"
    rows = {r["condition_id"]: r for r in read(rel)}
    conditions = [
        ("ref_17b_cpu", "1.7B CPU"),
        ("ref_17b_cuda_ngl0", "1.7B CUDA ngl0"),
        ("ref_17b_cuda_ngl99", "1.7B CUDA ngl99"),
        ("ref_06b_cpu", "0.6B CPU"),
        ("ref_06b_cuda_ngl0", "0.6B CUDA ngl0"),
        ("ref_06b_cuda_ngl99", "0.6B CUDA ngl99"),
    ]
    fig, axes = plt.subplots(1, 2, figsize=(9.2, 3.6))
    for ax, test, title in zip(axes, ("pp", "tg"), ("Prefill (pp512)", "Decode (tg128)")):
        values = [
            flt(next(r["avg_ts"] for r in read(rel)
                     if r["condition_id"] == c and r["test_type"] == test))
            for c, _ in conditions
        ]
        labels = [label for _, label in conditions]
        bars = ax.bar(range(len(values)), values, color=[PALETTE[i % len(PALETTE)] for i in range(len(values))])
        ax.set_xticks(range(len(values)))
        ax.set_xticklabels(labels, rotation=35, ha="right")
        ax.set_yscale("log")
        ax.set_ylabel("throughput (tokens/s, log scale)")
        ax.set_title(title)
        for bar, value in zip(bars, values):
            ax.text(bar.get_x() + bar.get_width() / 2, value * 1.08, f"{value:.1f}",
                    ha="center", va="bottom", fontsize=6.5, rotation=0)
        note(ax, "P2 reference; n=5 per bar\nQ4_K_M, 6 threads, 512-token prompt / 128-token generation")
    fig.suptitle("CPU vs CUDA prefill/decode throughput (same batch)", fontsize=11)
    fig.tight_layout()
    save(fig, "Fig01_cpu_cuda_prefill_decode")


# ---------------------------------------------------------------- Fig02
def fig02() -> None:
    rel = "results/p2/cpu/thread_scaling.csv"
    rows = read(rel)
    threads = sorted({int(r["threads"]) for r in rows})
    fig, axes = plt.subplots(1, 2, figsize=(9.2, 3.6), sharex=True)
    for ax, test, title in zip(axes, ("pp", "tg"), ("Prefill 512 tokens", "Decode 128 tokens")):
        for idx, model in enumerate(("qwen3-1.7b", "qwen3-0.6b")):
            by_thread = {
                int(r["threads"]): flt(r["avg_ts"])
                for r in rows
                if r["model_id"] == model and r["test_type"] == test
            }
            ys = [by_thread.get(t) for t in threads]
            ax.plot(threads, ys, marker="o", ms=4, lw=1.5, color=PALETTE[idx],
                    label="1.7B Q4_K_M" if model.startswith("qwen3-1.7b") else "0.6B Q4_K_M")
        ax.set_xlabel("CPU threads (-t)")
        ax.set_ylabel("throughput (tokens/s)")
        ax.set_title(title)
        ax.legend()
        note(ax, "P2 thread scaling; n=5\nP-core/E-core topology fixed on this laptop")
    fig.suptitle("CPU thread count vs inference throughput", fontsize=11)
    fig.tight_layout()
    save(fig, "Fig02_cpu_thread_scaling")


# ---------------------------------------------------------------- Fig03
def fig03() -> None:
    rel = "results/p2/cpu/core_type_comparison.csv"
    rows = read(rel)
    order = ["D-P1", "D-E1", "D-P4", "D-E4", "D-P6", "D-M10", "D-P12", "D-M16"]
    labels = {"D-P1": "P-core 1t", "D-E1": "E-core 1t", "D-P4": "P-core 4t",
              "D-E4": "E-core 4t", "D-P6": "P-core 6t", "D-M10": "Mixed 10t",
              "D-P12": "P-core 12t", "D-M16": "Mixed 16t"}
    colors = {"P-core": C_BLUE, "E-core": C_ORANGE, "Mixed": C_GREEN}
    fig, axes = plt.subplots(1, 2, figsize=(9.2, 3.6))
    for ax, test, title in zip(axes, ("pp", "tg"), ("Prefill 512 tokens", "Decode 128 tokens")):
        values, bar_colors = [], []
        for case in order:
            row = next(r for r in rows if r["case_id"] == case and r["test_type"] == test)
            values.append(flt(row["avg_ts"]))
            bar_colors.append(colors[row["core_type"]])
        bars = ax.bar(range(len(order)), values, color=bar_colors)
        ax.set_xticks(range(len(order)))
        ax.set_xticklabels([labels[c] for c in order], rotation=30, ha="right")
        ax.set_ylabel("throughput (tokens/s)")
        ax.set_title(title)
        for bar, value in zip(bars, values):
            ax.text(bar.get_x() + bar.get_width() / 2, value, f"{value:.1f}",
                    ha="center", va="bottom", fontsize=6.5)
        ax.set_ylim(0, max(values) * 1.25)
        handles = [Line2D([0], [0], color=c, lw=5, label=k) for k, c in colors.items()]
        ax.legend(handles=handles, loc="upper left")
        note(ax, "P2 affinity test; n=5\nP/E labels from process affinity mask", "upper right")
    fig.suptitle("P-core / E-core / mixed affinity comparison (1.7B)", fontsize=11)
    fig.tight_layout()
    save(fig, "Fig03_core_type_comparison")


# ---------------------------------------------------------------- Fig04
def fig04() -> None:
    rel = "results/p2/offload/offload_results.csv"
    rows = [r for r in read(rel) if r["model_id"] == "qwen3-1.7b"]
    ngls = sorted({int(r["requested_gpu_layers"]) for r in rows})
    fig, ax = plt.subplots(figsize=(7.6, 3.8))
    for idx, test in enumerate(("pp", "tg")):
        values = [
            flt(next(r["avg_ts"] for r in rows if int(r["requested_gpu_layers"]) == ngl and r["test_type"] == test))
            for ngl in ngls
        ]
        ax.plot(range(len(ngls)), values, marker="o", ms=4, lw=1.5, color=PALETTE[idx],
                label="Prefill 512" if test == "pp" else "Decode 128")
    ax.set_xticks(range(len(ngls)))
    ax.set_xticklabels([str(n) for n in ngls])
    ax.set_xlabel("GPU layers offloaded (-ngl)")
    ax.set_ylabel("throughput (tokens/s, log scale)")
    ax.set_yscale("log")
    ax.legend()
    note(ax, "P2 E1 offload series; n=5\nRTX 4060 Laptop 8 GB, 6 CPU threads")
    ax.set_title("GPU offload vs inference throughput (1.7B Q4_K_M)")
    fig.tight_layout()
    save(fig, "Fig04_gpu_offload")


# ---------------------------------------------------------------- Fig05
def fig05() -> None:
    rel = "results/p2/context/decode_depth_results.csv"
    rows = read(rel)
    depths = sorted({int(r["n_depth"]) for r in rows})
    fig, ax = plt.subplots(figsize=(7.6, 3.8))
    for idx, (backend, ngl) in enumerate((("cpu", "0"), ("cuda", "8"), ("cuda", "99"))):
        values = []
        for depth in depths:
            row = next(
                r for r in rows
                if r["backend"] == backend and r["n_gpu_layers"] == ngl and int(r["n_depth"]) == depth
            )
            values.append(flt(row["avg_ts"]))
        label = "CPU" if backend == "cpu" else f"CUDA ngl{ngl}"
        ax.plot(depths, values, marker="o", ms=4, lw=1.5, color=PALETTE[idx], label=label)
    ax.set_xscale("log", base=2)
    ax.set_xticks(depths)
    ax.set_xticklabels([str(d) for d in depths])
    ax.set_ylim(0, ax.get_ylim()[1] * 1.18)
    ax.set_xlabel("KV depth (tokens)")
    ax.set_ylabel("decode throughput (tokens/s)")
    ax.legend()
    note(ax, "P2 F2 decode-depth series; n=5\n128 generated tokens after the given depth")
    ax.set_title("Context depth vs decode throughput (1.7B Q4_K_M)")
    fig.tight_layout()
    save(fig, "Fig05_context_depth_decode")


# ---------------------------------------------------------------- Fig06
def fig06() -> None:
    cpu = read("results/p2/microbench/cpu_memory_bandwidth.csv")
    gpu = read("results/p2/microbench/gpu_memory_bandwidth.csv")
    pcie = read("results/p2/microbench/pcie_bandwidth.csv")
    items = []
    for threads in ("1", "4", "6"):
        vals = [flt(r["effective_bandwidth_gbps"]) for r in cpu if r["operation"] == "triad" and r["threads"] == threads]
        items.append((f"CPU triad {threads}t", st.median(vals), C_BLUE))
    vals = [flt(r["gbps_event"]) for r in gpu if r["test"] == "d2d_triad" and r["size_mib"] == "256.0"]
    items.append(("GPU d2d triad 256 MiB", st.median(vals), C_ORANGE))
    for test, label in (
        ("h2d_pageable", "PCIe H2D pageable"),
        ("h2d_pinned", "PCIe H2D pinned"),
        ("d2h_pageable", "PCIe D2H pageable"),
        ("d2h_pinned", "PCIe D2H pinned"),
    ):
        vals = [flt(r["gbps_event"]) for r in pcie if r["test"] == test and r["size_mib"] == "256.0"]
        items.append((label, st.median(vals), C_GREEN))
    fig, ax = plt.subplots(figsize=(8.2, 3.8))
    bars = ax.bar(range(len(items)), [v for _, v, _ in items], color=[c for _, _, c in items])
    ax.set_xticks(range(len(items)))
    ax.set_xticklabels([k for k, _, _ in items], rotation=30, ha="right")
    ax.set_ylabel("effective bandwidth (GB/s)")
    for bar, (_, value, _) in zip(bars, items):
        ax.text(bar.get_x() + bar.get_width() / 2, value, f"{value:.1f}",
                ha="center", va="bottom", fontsize=7)
    note(ax, "P2 microbench; median of 5 CPU / 15 GPU-PCIe passes\nCPU 128 MiB arrays; GPU/PCIe 256 MiB (event timing)")
    ax.set_title("Measured memory, VRAM and PCIe bandwidth")
    fig.tight_layout()
    save(fig, "Fig06_memory_pcie_bandwidth")


# ---------------------------------------------------------------- Fig07
def fig07() -> None:
    rel = "results/p3/storage/model_storage.csv"
    order = ["F16", "Q8_0", "Q6_K", "Q5_K_M", "Q4_K_M", "Q3_K_M", "Q2_K"]
    rows = {r["quantization"]: r for r in read(rel)
            if r["model_id"] == "qwen3-1.7b"}
    values = [flt(rows[q]["file_bytes"]) / 2**20 for q in order]
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    bars = ax.bar(range(len(order)), values, color=[PALETTE[i % len(PALETTE)] for i in range(len(order))])
    ax.set_xticks(range(len(order)))
    ax.set_xticklabels(order)
    ax.set_ylabel("GGUF file size (MiB)")
    ax.set_ylim(0, max(values) * 1.15)
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value, f"{value:.0f}",
                ha="center", va="bottom", fontsize=7)
    note(ax, "P3 storage inventory; 1.7B; file bytes include metadata/alignment")
    ax.set_title("Model size by weight quantization (1.7B)")
    fig.tight_layout()
    save(fig, "Fig07_weight_quantization_size")


# ---------------------------------------------------------------- Fig08
def fig08() -> None:
    rel = "results/p3/analysis/weight_summary.csv"
    rows = read(rel)
    order = ["F16", "Q8_0", "Q6_K", "Q5_K_M", "Q4_K_M", "Q3_K_M", "Q2_K"]
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.6), sharey=False)
    for ax, backend, title in zip(axes, ("cpu", "cuda_ngl99"), ("CPU", "CUDA (ngl99)")):
        values = [
            flt(next(r["median"] for r in rows if r["model_id"] == "qwen3-1.7b"
                     and r["backend"] == backend and r["workload"] == "tg128_d0"
                     and r["quantization"] == q))
            for q in order
        ]
        bars = ax.bar(range(len(order)), values, color=[PALETTE[i % len(PALETTE)] for i in range(len(order))])
        ax.set_xticks(range(len(order)))
        ax.set_xticklabels(order, rotation=30, ha="right")
        ax.set_ylabel("decode throughput (tokens/s)")
        ax.set_title(title)
        for bar, value in zip(bars, values):
            ax.text(bar.get_x() + bar.get_width() / 2, value, f"{value:.1f}",
                    ha="center", va="bottom", fontsize=6.5)
        note(ax, "P3 D1; median of 3 process passes\n1.7B, tg128 d0, KV f16/f16")
    fig.suptitle("Weight quantization vs decode throughput", fontsize=11)
    fig.tight_layout()
    save(fig, "Fig08_weight_quantization_performance")


# ---------------------------------------------------------------- Fig09
def fig09() -> None:
    rel = "results/p3/quality/weight_perplexity.csv"
    rows = {r["quantization"]: r for r in read(rel)
            if r["model_id"] == "qwen3-1.7b"}
    order = ["F16", "Q8_0", "Q6_K", "Q5_K_M", "Q4_K_M", "Q3_K_M", "Q2_K"]
    values = [flt(rows[q]["ppl"]) for q in order]
    fig, ax = plt.subplots(figsize=(7.4, 3.8))
    bars = ax.bar(range(len(order)), values, color=[PALETTE[i % len(PALETTE)] for i in range(len(order))])
    ax.set_xticks(range(len(order)))
    ax.set_xticklabels(order)
    ax.set_yscale("log")
    ax.set_ylabel("WikiText-2 perplexity (log scale)")
    for bar, q, value in zip(bars, order, values):
        base = flt(rows["F16"]["ppl"])
        change = (value / base - 1) * 100
        ax.text(bar.get_x() + bar.get_width() / 2, value * 1.10,
                f"{value:.2f}\n({change:+.1f}%)" if q != "F16" else f"{value:.2f}",
                ha="center", va="bottom", fontsize=6.3)
    note(ax, "P3 F1; single-pass PPL, c512, CUDA ngl99\nQ4_K_M +11.4%, Q3_K_M +30.6%, Q2_K +725.5% vs F16")
    ax.set_title("Weight quantization vs perplexity (1.7B)")
    fig.tight_layout()
    save(fig, "Fig09_weight_quantization_ppl")


# ---------------------------------------------------------------- Fig10
def fig10() -> None:
    rel = "results/p3/kv/kv_capacity_results.csv"
    rows = read(rel)
    variants = [("f16", "f16", "KV f16/f16", C_BLUE), ("q8_0", "q8_0", "KV q8/q8", C_ORANGE),
                ("q8_0", "q4_0", "KV q8/q4 (mixed)", C_GREEN), ("q4_0", "q4_0", "KV q4/q4", C_PINK)]
    contexts = [1024, 4096, 8192]
    fig, ax = plt.subplots(figsize=(7.6, 3.8))
    for k, v, label, color in variants:
        values = []
        for context in contexts:
            row = next(
                r for r in rows
                if r["model_id"] == "qwen3-1.7b" and r["backend"] == "cpu"
                and r["key_type_requested"] == k and r["value_type_requested"] == v
                and int(r["requested_context"]) == context
            )
            values.append(flt(row["actual_kv_bytes"]) / 2**20)
        ax.plot(contexts, values, marker="o", ms=4, lw=1.5, color=color, label=label)
        for x, y in zip(contexts, values):
            ax.text(x, y, f"{y:.0f}", fontsize=6.3, ha="center", va="bottom", color=color)
    ax.set_xscale("log", base=2)
    ax.set_xticks(contexts)
    ax.set_xticklabels([str(c) for c in contexts])
    ax.set_xlabel("context capacity (tokens)")
    ax.set_ylabel("actual KV buffer (MiB)")
    ax.legend()
    note(ax, "P3 KV capacity; 1.7B Q4_K_M, CPU; llama-server reported buffers")
    ax.set_title("KV cache capacity vs context length")
    fig.tight_layout()
    save(fig, "Fig10_kv_capacity")


# ---------------------------------------------------------------- Fig11
def fig11() -> None:
    rel = "results/p3/analysis/kv_summary.csv"
    rows = [r for r in read(rel) if r["model_id"] == "qwen3-1.7b" and r["n_depth"] == "4096"]
    variants = [("f16", "f16", "f16/f16"), ("q8_0", "q8_0", "q8/q8"),
                ("q8_0", "q4_0", "q8/q4"), ("q4_0", "q4_0", "q4/q4")]
    fig, ax = plt.subplots(figsize=(7.6, 3.6))
    width = 0.36
    for idx, backend in enumerate(("cpu", "cuda_ngl99")):
        values = [
            flt(next(r["median"] for r in rows if r["backend"] == backend
                     and r["type_k"] == k and r["type_v"] == v))
            for k, v, _ in variants
        ]
        xs = [i + (idx - 0.5) * width for i in range(len(variants))]
        bars = ax.bar(xs, values, width=width, color=PALETTE[idx],
                      label="CPU" if backend == "cpu" else "CUDA ngl99")
        for bar, value in zip(bars, values):
            ax.text(bar.get_x() + bar.get_width() / 2, value, f"{value:.1f}",
                    ha="center", va="bottom", fontsize=6.3)
    ax.set_ylim(0, ax.get_ylim()[1] * 1.15)
    ax.set_xticks(range(len(variants)))
    ax.set_xticklabels([label for _, _, label in variants])
    ax.set_ylabel("decode throughput (tokens/s)")
    ax.set_xlabel("KV cache quantization (K/V)")
    ax.legend()
    note(ax, "P3 E2; depth 4096, 1.7B Q4_K_M; median of 3 passes")
    ax.set_title("KV cache quantization vs decode throughput")
    fig.tight_layout()
    save(fig, "Fig11_kv_quantization_performance")


# ---------------------------------------------------------------- Fig12
def fig12() -> None:
    storage = {r["quantization"]: flt(r["file_bytes"]) / 2**20
               for r in read("results/p3/storage/model_storage.csv")
               if r["model_id"] == "qwen3-1.7b"}
    ppl = {r["quantization"]: flt(r["ppl"])
           for r in read("results/p3/quality/weight_perplexity.csv")
           if r["model_id"] == "qwen3-1.7b"}
    perf = [r for r in read("results/p3/analysis/weight_summary.csv")
            if r["model_id"] == "qwen3-1.7b"]
    order = ["F16", "Q8_0", "Q6_K", "Q5_K_M", "Q4_K_M", "Q3_K_M", "Q2_K"]
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.8), sharey=False)
    for ax, backend, title in zip(axes, ("cpu", "cuda_ngl99"), ("CPU decode", "CUDA decode (ngl99)")):
        for q in order:
            row = next(r for r in perf if r["model_id"] == "qwen3-1.7b"
                       and r["backend"] == backend and r["workload"] == "tg128_d0"
                       and r["quantization"] == q)
            ax.scatter(storage[q], flt(row["median"]), s=46, color=C_BLUE,
                       edgecolor="black", linewidth=0.4, zorder=3)
            ax.annotate(q, (storage[q], flt(row["median"])), textcoords="offset points",
                        xytext=(4, 3), fontsize=6.3)
        ax.set_xlabel("GGUF file size (MiB)")
        ax.set_ylabel("decode throughput (tokens/s)")
        ax.set_title(title)
        note(ax, "P3 D1 + storage; 1.7B\nPPL shown in the perplexity figure; Pareto uses 4 objectives", "upper right")
    fig.suptitle("Quantization performance-size trade-off (quality shown separately)", fontsize=11)
    fig.tight_layout()
    save(fig, "Fig12_quantization_tradeoff")


# ---------------------------------------------------------------- Fig13
def fig13() -> None:
    data = json.loads((ROOT / "results/p4/e7/processed/summary.json").read_text(encoding="utf-8"))
    scenarios = ["cpu_np1_l4096", "cpu_np1_l512", "cpu_np1_l512_q8", "cpu_np4_l512",
                 "cuda_np1_l4096", "cuda_np1_l512", "cuda_np1_l512_q8", "cuda_np4_l512"]
    labels = {
        "cpu_np1_l4096": "CPU L4096 NP1",
        "cpu_np1_l512": "CPU L512 NP1",
        "cpu_np1_l512_q8": "CPU L512 NP1 KV q8",
        "cpu_np4_l512": "CPU L512 NP4",
        "cuda_np1_l4096": "CUDA L4096 NP1",
        "cuda_np1_l512": "CUDA L512 NP1",
        "cuda_np1_l512_q8": "CUDA L512 NP1 KV q8",
        "cuda_np4_l512": "CUDA L512 NP4",
    }
    ratios = []
    for scenario in scenarios:
        orig = data[f"{scenario}/orig"]["total_throughput_tps_mean"]
        opt = data[f"{scenario}/opt"]["total_throughput_tps_mean"]
        ratios.append(opt / orig)
    fig, ax = plt.subplots(figsize=(8.2, 3.8))
    colors = [C_GREEN if r >= 1 else C_ORANGE for r in ratios]
    bars = ax.bar(range(len(ratios)), ratios, color=colors)
    ax.axhline(1.0, color="black", lw=0.8, ls="--")
    ax.set_ylim(0, max(ratios) * 1.22)
    ax.set_xticks(range(len(ratios)))
    ax.set_xticklabels([labels[s] for s in scenarios], rotation=30, ha="right")
    ax.set_ylabel("OPT / ORIG total throughput")
    for bar, value in zip(bars, ratios):
        ax.text(bar.get_x() + bar.get_width() / 2, value, f"{value:.3f}",
                ha="center", va="bottom", fontsize=6.8)
    ax.text(0.5, 0.98, "EXPLORATORY - no confidence interval, no formal paired test",
            transform=ax.transAxes, ha="center", va="top", color=C_ORANGE, fontsize=9, fontweight="bold",
            bbox=dict(facecolor="white", edgecolor=C_ORANGE, alpha=0.9))
    ax.text(0.01, 0.82, "P4 E7; mean of 5 repeats per side\nQ4_K_M, t8/tb16, ctx 16384",
            transform=ax.transAxes, ha="left", va="top", fontsize=7, color=C_GREY)
    ax.set_title("P4 E7 exploratory throughput ratios")
    fig.tight_layout()
    save(fig, "Fig13_p4_e7_exploratory")


# ---------------------------------------------------------------- Fig14
def p5_main_rows() -> list[dict[str, str]]:
    return read("results/p5/analysis/main_summary.csv")


def fig14() -> None:
    rows = p5_main_rows()
    cpu = [r for r in rows if r["scenario_id"].startswith("cpu")]
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.8), sharey=False)
    for ax, length, title in zip(axes, ("l512", "l4096"),
                                 ("Input 512 (Q4_K_M, t8/tb16, ctx 16384)",
                                  "Input 4096 (Q4_K_M, t8/tb16, ctx 16384)")):
        subset = [r for r in cpu if f"_{length}_" in r["scenario_id"]]
        subset.sort(key=lambda r: int(next(p for p in r["scenario_id"].split("_") if p.startswith("np"))[2:]))
        xs = range(len(subset))
        width = 0.36
        orig = [flt(r["orig_median"]) for r in subset]
        opt = [flt(r["opt_median"]) for r in subset]
        ax.bar([x - width / 2 for x in xs], orig, width=width, color=C_GREY, label="ORIG")
        ax.bar([x + width / 2 for x in xs], opt, width=width, color=C_BLUE, label="OPT")
        ax.set_xticks(list(xs))
        ax.set_xticklabels([next(p.upper() for p in r["scenario_id"].split("_") if p.startswith("np")) for r in subset])
        ax.set_xlabel("parallel requests")
        ax.set_title(title, fontsize=9.5)
        for x, r in zip(xs, subset):
            top = max(flt(r["orig_median"]), flt(r["opt_median"]))
            ax.text(x, top * 1.07, f"ratio {flt(r['ratio_median']):.3f}", ha="center", fontsize=6.5)
        ax.legend(loc="upper left")
        ax.set_ylim(0, max(max(orig), max(opt)) * 1.22)
    axes[0].set_ylabel("throughput (tokens/s)")
    fig.suptitle("P5 formal CPU throughput: ORIG vs OPT (panels have separate scales)", fontsize=11)
    fig.tight_layout()
    save(fig, "Fig14_p5_cpu_throughput")


# ---------------------------------------------------------------- Fig15
def fig15() -> None:
    rows = p5_main_rows()
    fig, axes = plt.subplots(1, 2, figsize=(9.8, 4.0), sharex=False)
    for ax, prefix, title in zip(axes, ("cpu", "cuda"), ("CPU", "CUDA (ngl99)")):
        subset = [r for r in rows if r["scenario_id"].startswith(prefix + "_")]
        subset.sort(key=lambda r: (r["scenario_id"].split("_")[1], int(next(p for p in r["scenario_id"].split("_") if p.startswith("np"))[2:])))
        labels = [short_condition(r["scenario_id"]).replace(prefix.upper() + " ", "") for r in subset]
        tpot = [flt(r["tpot_reduction_pct_median"]) for r in subset]
        e2e = [flt(r["e2e_reduction_pct_median"]) for r in subset]
        xs = range(len(subset))
        width = 0.38
        b1 = ax.barh([x - width / 2 for x in xs], tpot, height=width, color=C_BLUE, label="TPOT reduction")
        b2 = ax.barh([x + width / 2 for x in xs], e2e, height=width, color=C_ORANGE, label="E2E reduction")
        ax.set_yticks(list(xs))
        ax.set_yticklabels(labels)
        ax.axvline(0, color="black", lw=0.8)
        ax.set_xlabel("reduction vs ORIG (%, positive = faster; median paired)")
        ax.set_title(title)
        ax.legend(loc="lower right")
    fig.suptitle("P5 formal TPOT and E2E latency reductions", fontsize=11)
    fig.tight_layout()
    save(fig, "Fig15_p5_tpot_e2e")


# ---------------------------------------------------------------- Fig16
def forest(ax, labels, medians, lows, highs, xlabel="OPT / ORIG throughput ratio"):
    ys = list(range(len(labels)))[::-1]
    for y, m, lo, hi in zip(ys, medians, lows, highs):
        ax.plot([lo, hi], [y, y], color=C_BLUE, lw=1.6)
        ax.plot([m], [y], marker="o", ms=5, color=C_BLUE)
    ax.axvline(1.0, color="black", lw=0.8, ls="--")
    ax.set_yticks(ys)
    ax.set_yticklabels(labels)
    ax.set_xlabel(xlabel)
    ax.grid(axis="x", alpha=0.28)
    ax.grid(axis="y", visible=False)


def fig16() -> None:
    rows = p5_main_rows()
    labels, medians, lows, highs = [], [], [], []
    for r in rows:
        labels.append(short_condition(r["scenario_id"]))
        medians.append(flt(r["ratio_median"]))
        lows.append(flt(r["ci95_low"]))
        highs.append(flt(r["ci95_high"]))
    fig, ax = plt.subplots(figsize=(7.8, 4.6))
    forest(ax, labels, medians, lows, highs)
    note(ax, "P5-B formal; 95% bootstrap CI\nn=5 pairs except CPU l512 np4 n=10", "upper left")
    ax.set_title("P5 formal throughput ratios with 95% CI")
    fig.tight_layout()
    save(fig, "Fig16_p5_ratio_forest")


# ---------------------------------------------------------------- Fig17
ABLATION_LABELS = {
    "H1_C2_over_C1": "H1 C2/C1 (t8/tb8)",
    "H1_C8_over_C7": "H1 C8/C7 (t16/tb16)",
    "H2_C4_over_C3": "H2 C4/C3 (t8/tb16)",
    "H3_C6_over_C5": "H3 C6/C5 (t16/tb8)",
    "H4_C1_over_C3": "H4 ORIG 8/8 vs 8/16",
    "H4_C4_over_C1": "H4 OPT 8/16 vs ORIG 8/8",
    "H4_C4_over_C7": "H4 OPT 8/16 vs ORIG 16/16",
    "OPT_config_C4_over_C2": "OPT config C4/C2",
    "ORIG_config_C3_over_C1": "ORIG config C3/C1",
}


def fig17() -> None:
    rel = "results/p7/reconciliation/p5_ablation_recomputed.csv"
    rows = read(rel)
    fig, axes = plt.subplots(1, 2, figsize=(10.4, 4.4), sharex=True)
    tests = list(ABLATION_LABELS)
    for ax, parallel in zip(axes, ("1", "4")):
        subset = {r["test"]: r for r in rows if r["parallel"] == parallel and r["test"] in tests}
        labels = [ABLATION_LABELS[t] for t in tests]
        medians = [flt(subset[t]["median"]) for t in tests]
        lows = [flt(subset[t]["ci_low"]) for t in tests]
        highs = [flt(subset[t]["ci_high"]) for t in tests]
        forest(ax, labels, medians, lows, highs)
        ax.set_title(f"np{parallel}")
        note(ax, "P5-C ablation, 5 pairs\n95% bootstrap CI; offline recompute", "upper right")
    fig.suptitle("P5 H1-H4 thread-configuration ablation (H2 = t8/tb16, H3 = t16/tb8)", fontsize=11)
    fig.tight_layout()
    save(fig, "Fig17_p5_ablation")


# ---------------------------------------------------------------- Fig18
def fig18() -> None:
    rows = read("results/p5/analysis/generalization_summary.csv")
    group_color = {"model": C_BLUE, "context": C_ORANGE, "quantization": C_GREEN,
                   "offload": C_PINK, "kv": C_YELLOW}
    labels = []
    for r in rows:
        label = r["condition_id"].replace("d5_", "").replace("d4_", "").replace("d3_", "").replace("d2_", "").replace("d1_", "")
        labels.append(label.replace("_", " "))
    medians = [flt(r["ratio_median"]) for r in rows]
    lows = [flt(r["ci95_low"]) for r in rows]
    highs = [flt(r["ci95_high"]) for r in rows]
    fig, ax = plt.subplots(figsize=(8.6, 5.0))
    ys = list(range(len(labels)))[::-1]
    for y, r, m, lo, hi in zip(ys, rows, medians, lows, highs):
        color = group_color[r["group"]]
        ax.plot([lo, hi], [y, y], color=color, lw=1.5)
        ax.plot([m], [y], marker="o", ms=5, color=color)
        ax.text(hi + 0.004, y, f"{r['pairs_positive']}/{r['n_pairs']}", va="center", fontsize=6.2, color=C_GREY)
    ax.axvline(1.0, color="black", lw=0.8, ls="--")
    ax.set_yticks(ys)
    ax.set_yticklabels(labels, fontsize=6.5)
    ax.set_xlabel("OPT / ORIG throughput ratio")
    handles = [Line2D([0], [0], color=c, lw=4, label=g) for g, c in group_color.items()]
    ax.legend(handles=handles, title="group", loc="lower right")
    note(ax, "P5 generalization; 5 pairs (KV/offload 3 pairs)\n95% bootstrap CI; text = positive/n")
    ax.set_title("P5 extended-condition results, including negative findings")
    fig.tight_layout()
    save(fig, "Fig18_p5_generalization_negative")


# ---------------------------------------------------------------- Fig19
def fig19() -> None:
    rows = read("results/p5/stability/request_metrics.csv")
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.6))
    styles = {
        ("orig", "orig"): (C_GREY, "o", "ORIG"),
        ("opt", "opt"): (C_BLUE, "s", "OPT"),
    }
    for ax, backend, title in zip(axes, ("cpu", "cuda"), ("CPU (20 rounds)", "CUDA (5 rounds)")):
        for (_, impl), (color, marker, label) in styles.items():
            subset = sorted(
                [r for r in rows if r["backend"] == backend and r["implementation"] == impl],
                key=lambda r: int(r["round"]),
            )
            xs = [int(r["round"]) for r in subset]
            ys = [flt(r["aggregate_output_throughput"]) for r in subset]
            ax.plot(xs, ys, marker=marker, ms=3.4, lw=1.2, color=color, label=label)
        ax.set_xlabel("sustained round")
        ax.set_ylabel("aggregate output throughput (tokens/s)")
        ax.set_title(title)
        ax.legend()
        note(ax, "P5 stability; np4, l512; raw rounds, no smoothing", "lower right")
    fig.suptitle("P5 stability rounds (separate backend scales)", fontsize=11)
    fig.tight_layout()
    save(fig, "Fig19_p5_stability")


# ---------------------------------------------------------------- Fig20
def fig20() -> None:
    rel = "results/p6/reproduction/derived/p6_performance_summary.csv"
    rows = read(rel)
    labels = [r["scenario_id"].replace("_cpu_", "\nCPU ").replace("_cuda_", "\nCUDA ") for r in rows]
    x = range(len(rows))
    fig, axes = plt.subplots(1, 2, figsize=(9.8, 3.9), gridspec_kw={"width_ratios": [1.15, 1]})
    ax = axes[0]
    width = 0.36
    orig = [flt(r["orig_median"]) for r in rows]
    opt = [flt(r["opt_median"]) for r in rows]
    b1 = ax.bar([i - width / 2 for i in x], orig, width=width, color=C_GREY, label="ORIG")
    b2 = ax.bar([i + width / 2 for i in x], opt, width=width, color=C_BLUE, label="OPT")
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels, fontsize=7)
    ax.set_ylabel("throughput (tokens/s)")
    ax.legend()
    note(ax, "P6 PM1-PM3; raw medians\nPM1 n=3, PM2/PM3 n=1; no error bars for n=1", "lower right")
    ax.set_title("Absolute throughput")

    ax = axes[1]
    ys = list(range(len(rows)))[::-1]
    for y, r in zip(ys, rows):
        m = flt(r["ratio_median"])
        if r["ci95_low"] != "" and r["n_pairs"] != "1":
            lo, hi = flt(r["ci95_low"]), flt(r["ci95_high"])
            ax.plot([lo, hi], [y, y], color=C_BLUE, lw=1.6)
        ax.plot([m], [y], marker="o", ms=5, color=C_BLUE)
        ax.text(m, y + 0.18, f"n={r['n_pairs']}", ha="center", fontsize=6.2, color=C_GREY)
    ax.axvline(1.0, color="black", lw=0.8, ls="--")
    ax.set_yticks(ys)
    ax.set_yticklabels([r["scenario_id"].split("_")[0] for r in rows])
    ax.set_xlabel("OPT / ORIG ratio")
    note(ax, "Only PM1 has a 95% bootstrap CI\nPM2/PM3 single pairs: point only", "upper right")
    ax.set_title("Ratio (no pooled estimate)")
    fig.suptitle("P6 independent reproduction (PM1-PM3)", fontsize=11)
    fig.tight_layout()
    save(fig, "Fig20_p6_reproduction")


# ---------------------------------------------------------------- Fig21
def fig21() -> None:
    p5 = next(r for r in p5_main_rows() if r["scenario_id"] == "cpu_l512_np4")
    p6 = read("results/p6/reproduction/derived/p6_performance_summary.csv")
    fig, axes = plt.subplots(1, 2, figsize=(9.8, 3.6))
    ax = axes[0]
    ax.errorbar([0], [flt(p5["ratio_median"])],
                yerr=[[flt(p5["ratio_median"]) - flt(p5["ci95_low"])],
                      [flt(p5["ci95_high"]) - flt(p5["ratio_median"])]],
                fmt="o", ms=7, capsize=4, color=C_BLUE)
    ax.axhline(1.0, color="black", lw=0.8, ls="--")
    ax.set_xticks([0])
    ax.set_xticklabels([f"P5 CPU l512 np4\nn={p5['n_pairs']} pairs"])
    ax.set_ylabel("OPT / ORIG ratio")
    note(ax, "P5-B formal; 95% bootstrap CI\nnot a pooled statistic", "upper left")
    ax.set_title("P5 formal evidence")

    ax = axes[1]
    for y, r in zip([0, 1, 2], p6):
        m = flt(r["ratio_median"])
        if r["n_pairs"] != "1":
            ax.plot([flt(r["ci95_low"]), flt(r["ci95_high"])], [y, y], color=C_ORANGE, lw=1.6)
        ax.plot([m], [y], marker="s", ms=5, color=C_ORANGE)
        ax.text(m, y + 0.15, f"n={r['n_pairs']}", ha="center", fontsize=6.3, color=C_GREY)
    ax.axvline(1.0, color="black", lw=0.8, ls="--")
    ax.set_yticks([0, 1, 2])
    ax.set_yticklabels(["PM1 CPU l512 np4", "PM2 CPU l512 np1", "PM3 CUDA l512 np4"])
    ax.set_ylim(-0.5, 2.6)
    ax.set_xlabel("OPT / ORIG ratio (PM2/PM3: n=1, no CI)")
    ax.set_xlim(0.96, 1.055)
    ax.set_title("P6 independent evidence")
    fig.suptitle("P5 vs P6 evidence side by side (no combined statistic)", fontsize=11)
    fig.tight_layout()
    save(fig, "Fig21_p5_p6_evidence_comparison")


def main() -> None:
    functions = [
        fig01, fig02, fig03, fig04, fig05, fig06, fig07, fig08, fig09, fig10,
        fig11, fig12, fig13, fig14, fig15, fig16, fig17, fig18, fig19, fig20, fig21,
    ]
    for func in functions:
        func()
        print(f"generated {func.__name__}")
    print(f"figure_dir={FIG_DIR.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
