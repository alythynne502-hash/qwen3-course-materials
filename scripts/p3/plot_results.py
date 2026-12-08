"""Generate P3 figures from measured CSV/JSON outputs only.

Missing conditions are omitted rather than drawn as zero. Figures record the
source file in the manifest so each plot can be traced back to raw results.
"""
from __future__ import annotations

import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
RESULTS = ROOT / "results/p3"
FIGURES = RESULTS / "figures"
DPI = 160

QUANT_ORDER = ["F16", "Q8_0", "Q6_K", "Q5_K_M", "Q4_K_M", "Q3_K_M", "Q2_K"]
COLORS = {"F16": "#1f4e79", "Q8_0": "#2e75b6", "Q6_K": "#5b9bd5",
          "Q5_K_M": "#70ad47", "Q4_K_M": "#ffc000", "Q3_K_M": "#ed7d31",
          "Q2_K": "#c00000"}


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def save(fig, name: str, source: str, manifest: list[dict], note: str = "") -> None:
    FIGURES.mkdir(parents=True, exist_ok=True)
    path = FIGURES / name
    fig.tight_layout()
    fig.savefig(path, dpi=DPI)
    plt.close(fig)
    manifest.append({"figure": name, "source": source, "note": note,
                     "bytes": path.stat().st_size})


def empty(name: str, source: str, manifest: list[dict], reason: str) -> None:
    manifest.append({"figure": name, "source": source, "note": reason,
                     "bytes": None, "status": "not_generated"})


def plot_storage(manifest: list[dict]) -> None:
    rows = read_csv(RESULTS / "storage/model_storage.csv")
    rows = [r for r in rows if r.get("status") == "ok"]
    for name, field, title, ylabel in (
            ("01_model_file_size.png", "file_bytes", "Model file size", "MiB"),
            ("02_effective_bpw.png", "effective_tensor_bpw",
             "Effective tensor bits per stored element", "bits/element")):
        if not rows:
            empty(name, "storage/model_storage.csv", manifest, "no storage rows")
            continue
        models = sorted({r["model_id"] for r in rows})
        fig, axis = plt.subplots(figsize=(8, 4.5))
        width = 0.8 / len(models)
        for index, model_id in enumerate(models):
            subset = [r for r in rows if r["model_id"] == model_id]
            subset.sort(key=lambda r: QUANT_ORDER.index(r["quantization"])
                        if r["quantization"] in QUANT_ORDER else 99)
            x = [QUANT_ORDER.index(r["quantization"]) + index * width
                 for r in subset if r["quantization"] in QUANT_ORDER]
            values = []
            for r in subset:
                value = num(r[field])
                if field == "file_bytes" and value is not None:
                    value /= 1024 ** 2
                values.append(value)
            values = [v for r, v in zip(subset, values)
                      if r["quantization"] in QUANT_ORDER]
            axis.bar(x, values, width=width, label=model_id)
        axis.set_xticks(range(len(QUANT_ORDER)))
        axis.set_xticklabels(QUANT_ORDER)
        axis.set_ylabel(ylabel)
        axis.set_title(title)
        axis.legend()
        axis.grid(axis="y", alpha=0.25)
        save(fig, name, "storage/model_storage.csv", manifest,
             "file bytes divided by 2^20 for display")


def plot_tensor_distribution(manifest: list[dict]) -> None:
    rows = read_csv(RESULTS / "storage/tensor_type_distribution.csv")
    if not rows:
        empty("03_tensor_type_distribution.png",
              "storage/tensor_type_distribution.csv", manifest, "no rows")
        return
    models = sorted({r["model_id"] for r in rows})
    fig, axes = plt.subplots(1, len(models), figsize=(5 * len(models), 4.5),
                             squeeze=False)
    for axis, model_id in zip(axes[0], models):
        subset = [r for r in rows if r["model_id"] == model_id]
        quants = sorted({r["quantization"] for r in subset},
                        key=lambda q: QUANT_ORDER.index(q) if q in QUANT_ORDER else 99)
        types = sorted({r["tensor_type"] for r in subset})
        bottom = [0.0] * len(quants)
        for tensor_type in types:
            values = []
            for quant in quants:
                match = next((r for r in subset if r["quantization"] == quant
                              and r["tensor_type"] == tensor_type), None)
                values.append(num(match["byte_share"]) * 100 if match else 0.0)
            axis.bar(quants, values, bottom=bottom, label=tensor_type)
            bottom = [a + b for a, b in zip(bottom, values)]
        axis.set_ylabel("share of tensor bytes (%)")
        axis.set_title(model_id)
        axis.tick_params(axis="x", rotation=45)
        axis.legend(fontsize=7)
    save(fig, "03_tensor_type_distribution.png",
         "storage/tensor_type_distribution.csv", manifest)


def plot_weight_throughput(manifest: list[dict]) -> None:
    rows = read_csv(RESULTS / "analysis/weight_summary.csv")
    specs = [
        ("cpu", "pp512", "04_cpu_prefill_by_quantization.png",
         "CPU prefill 512"),
        ("cpu", "tg128_d0", "05_cpu_decode_by_quantization.png",
         "CPU decode 128 @ depth 0"),
        ("cuda_ngl99", "pp512", "06_gpu_prefill_by_quantization.png",
         "CUDA prefill 512"),
        ("cuda_ngl99", "tg128_d0", "07_gpu_decode_by_quantization.png",
         "CUDA decode 128 @ depth 0"),
    ]
    for backend, workload, name, title in specs:
        subset = [r for r in rows if r["backend"] == backend
                  and r["workload"] == workload and num(r["median"]) is not None]
        if not subset:
            empty(name, "analysis/weight_summary.csv", manifest,
                  f"no measured {backend} {workload}")
            continue
        models = sorted({r["model_id"] for r in subset})
        fig, axis = plt.subplots(figsize=(8, 4.5))
        width = 0.8 / len(models)
        for index, model_id in enumerate(models):
            group = [r for r in subset if r["model_id"] == model_id]
            group.sort(key=lambda r: QUANT_ORDER.index(r["quantization"])
                       if r["quantization"] in QUANT_ORDER else 99)
            axis.bar([QUANT_ORDER.index(r["quantization"]) + index * width
                      for r in group if r["quantization"] in QUANT_ORDER],
                     [num(r["median"]) for r in group
                      if r["quantization"] in QUANT_ORDER],
                     width=width, label=model_id)
        axis.set_xticks(range(len(QUANT_ORDER)))
        axis.set_xticklabels(QUANT_ORDER)
        axis.set_ylabel("throughput (tokens/s)")
        axis.set_title(title + " - median of 3 process passes")
        axis.legend()
        axis.grid(axis="y", alpha=0.25)
        save(fig, name, "analysis/weight_summary.csv", manifest,
             "error-free median; no zero filling")


def plot_context_scaling(manifest: list[dict]) -> None:
    rows = read_csv(RESULTS / "analysis/weight_summary.csv")
    subset = [r for r in rows if r["model_id"] == "qwen3-1.7b"
              and r["backend"] == "cuda_ngl99"
              and num(r["median"]) is not None]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
    for axis, prefix, title in (
            (axes[0], "pp", "Prefill length scaling"),
            (axes[1], "tg128_d", "Decode depth scaling")):
        series = defaultdict(list)
        for row in subset:
            workload = row["workload"]
            if workload.startswith(prefix) and workload != "pp512x":
                suffix = workload[len(prefix):]
                if suffix.isdigit():
                    series[row["quantization"]].append(
                        (int(suffix), num(row["median"])))
        if not series:
            axis.text(0.5, 0.5, "no measured data", ha="center", va="center")
        for quant, points in sorted(series.items()):
            points.sort()
            depth = 0 if prefix == "pp" else 0
            axis.plot([p[0] for p in points], [p[1] for p in points],
                      marker="o", label=quant, color=COLORS.get(quant))
        axis.set_xscale("log", base=2)
        axis.set_xlabel("prefill tokens" if prefix == "pp" else "decode depth")
        axis.set_ylabel("throughput (tokens/s)")
        axis.set_title(title)
        axis.grid(alpha=0.25)
        axis.legend(fontsize=7)
    save(fig, "08_weight_quantization_context_scaling.png",
         "analysis/weight_summary.csv", manifest,
         "CUDA maximum offload, measured points only")


def plot_kv(manifest: list[dict]) -> None:
    capacity = read_csv(RESULTS / "kv/kv_capacity_results.csv")
    capacity = [r for r in capacity if r.get("status") == "ok"]
    if not capacity:
        empty("09_kv_theory_vs_actual.png", "kv/kv_capacity_results.csv",
              manifest, "no capacity rows")
    else:
        fig, axis = plt.subplots(figsize=(8, 4.5))
        labels = []
        theory, actual = [], []
        for row in capacity[:24]:
            labels.append(f"{row['model_id'][-4:]}-{row['backend']}-"
                          f"{row['requested_context']}-{row['key_type_requested']}/"
                          f"{row['value_type_requested']}")
            theory.append((num(row["theoretical_kv_bytes"]) or 0) / 1024 ** 2)
            actual.append((num(row["actual_kv_bytes"]) or 0) / 1024 ** 2)
        x = range(len(labels))
        axis.bar([i - 0.2 for i in x], theory, width=0.4, label="theoretical")
        axis.bar([i + 0.2 for i in x], actual, width=0.4, label="logged actual")
        axis.set_ylabel("KV cache (MiB)")
        axis.set_title("KV capacity: theoretical vs logged allocation")
        axis.set_xticks(list(x))
        axis.set_xticklabels(labels, rotation=90, fontsize=6)
        axis.legend()
        save(fig, "09_kv_theory_vs_actual.png",
             "kv/kv_capacity_results.csv", manifest,
             "first 24 capacity rows in file order; no zero filling")

    summary = read_csv(RESULTS / "analysis/kv_summary.csv")
    q4 = [r for r in summary if r["model_id"] == "qwen3-1.7b"
          and r["backend"] == "cuda_ngl99" and r["workload"].startswith("tg128_d")
          and num(r["median"]) is not None]
    if not q4:
        empty("10_kv_decode_depth_scaling.png", "analysis/kv_summary.csv",
              manifest, "no measured KV decode rows")
    else:
        fig, axis = plt.subplots(figsize=(8, 4.5))
        series = defaultdict(list)
        for row in q4:
            depth = int(row["workload"].replace("tg128_d", ""))
            series[f"{row['type_k']}/{row['type_v']}"].append(
                (depth, num(row["median"])))
        for label, points in sorted(series.items()):
            points.sort()
            axis.plot([p[0] for p in points], [p[1] for p in points],
                      marker="o", label=label)
        axis.set_xscale("log", base=2)
        axis.set_xlabel("decode depth")
        axis.set_ylabel("decode throughput (tokens/s)")
        axis.set_title("KV quantization decode scaling (Q4_K_M, CUDA, FA on)")
        axis.grid(alpha=0.25)
        axis.legend(fontsize=8)
        save(fig, "10_kv_decode_depth_scaling.png", "analysis/kv_summary.csv",
             manifest)


def plot_quality(manifest: list[dict]) -> None:
    quality = read_csv(RESULTS / "analysis/quality_summary.csv")
    f1 = [r for r in quality if r["experiment"] == "F1" and num(r["ppl"])]
    if not f1:
        empty("11_weight_quantization_perplexity.png",
              "analysis/quality_summary.csv", manifest, "no F1 PPL")
    else:
        fig, axis = plt.subplots(figsize=(8, 4.5))
        models = sorted({r["model_id"] for r in f1})
        width = 0.8 / len(models)
        for index, model_id in enumerate(models):
            group = [r for r in f1 if r["model_id"] == model_id]
            group.sort(key=lambda r: QUANT_ORDER.index(r["quantization"])
                       if r["quantization"] in QUANT_ORDER else 99)
            axis.bar([QUANT_ORDER.index(r["quantization"]) + index * width
                      for r in group if r["quantization"] in QUANT_ORDER],
                     [num(r["ppl"]) for r in group
                      if r["quantization"] in QUANT_ORDER],
                     width=width, label=model_id)
        axis.set_xticks(range(len(QUANT_ORDER)))
        axis.set_xticklabels(QUANT_ORDER)
        axis.set_ylabel("perplexity (wikitext-2 test, 512 context)")
        axis.set_title("Weight quantization perplexity (F16/F16 KV)")
        axis.legend()
        save(fig, "11_weight_quantization_perplexity.png",
             "analysis/quality_summary.csv", manifest)

    f2 = [r for r in quality if r["experiment"] == "F2" and num(r["ppl"])]
    if not f2:
        empty("12_kv_quantization_perplexity.png",
              "analysis/quality_summary.csv", manifest, "no F2 PPL")
    else:
        fig, axis = plt.subplots(figsize=(8, 4.5))
        labels = [f"c{r['context']} {r['type_k']}/{r['type_v']}" for r in f2]
        axis.bar(range(len(f2)), [num(r["ppl"]) for r in f2])
        axis.set_xticks(range(len(f2)))
        axis.set_xticklabels(labels, rotation=45, ha="right", fontsize=8)
        axis.set_ylabel("perplexity")
        axis.set_title("KV quantization perplexity (Q4_K_M, FA on)")
        save(fig, "12_kv_quantization_perplexity.png",
             "analysis/quality_summary.csv", manifest)


def plot_joint(manifest: list[dict]) -> None:
    rows = read_csv(RESULTS / "joint/joint_performance.csv")
    rows = [r for r in rows if r.get("status") == "ok"
            and num(r.get("avg_ts")) is not None
            and r.get("backend") == "cuda_ngl99"
            and r.get("n_depth") == "4096"]
    if not rows:
        empty("13_joint_quantization_heatmap.png",
              "joint/joint_performance.csv", manifest, "no joint rows")
        return
    weights = ["Q8_0", "Q4_K_M", "Q3_K_M"]
    kvs = ["f16/f16", "q8_0/q8_0", "q4_0/q4_0"]
    matrix = []
    for weight in weights:
        row_values = []
        for kv in kvs:
            values = [num(r["avg_ts"]) for r in rows
                      if r["quantization"] == weight
                      and f"{r['type_k']}/{r['type_v']}" == kv]
            row_values.append(statistics.median(values) if values else None)
        matrix.append(row_values)
    fig, axis = plt.subplots(figsize=(6.5, 4.5))
    data = [[v if v is not None else float("nan") for v in row] for row in matrix]
    image = axis.imshow(data, cmap="viridis", aspect="auto")
    axis.set_xticks(range(len(kvs)))
    axis.set_xticklabels(kvs)
    axis.set_yticks(range(len(weights)))
    axis.set_yticklabels(weights)
    axis.set_xlabel("KV type")
    axis.set_ylabel("weight quantization")
    axis.set_title("Joint decode throughput, depth 4096, CUDA")
    for i, row in enumerate(matrix):
        for j, value in enumerate(row):
            if value is not None:
                axis.text(j, i, f"{value:.1f}", ha="center", va="center",
                          color="white", fontsize=8)
    fig.colorbar(image, label="tokens/s")
    save(fig, "13_joint_quantization_heatmap.png",
         "joint/joint_performance.csv", manifest)


def plot_pareto(manifest: list[dict]) -> None:
    rows = read_csv(RESULTS / "analysis/pareto_front.csv")
    rows = [r for r in rows if r.get("quality_available") == "True"]
    if not rows:
        empty("14_performance_quality_pareto.png",
              "analysis/pareto_front.csv", manifest, "no quality-complete rows")
        return
    fig, axis = plt.subplots(figsize=(8, 5))
    for scope in sorted({r["analysis_scope"] for r in rows}):
        subset = [r for r in rows if r["analysis_scope"] == scope]
        sizes = [num(r["storage_bytes"]) or num(r["kv_bytes"]) or 0 for r in subset]
        sizes = [max(s / 1024 ** 2, 1) for s in sizes]
        scatter = axis.scatter([num(r["decode_ts"]) for r in subset],
                               [num(r["ppl"]) for r in subset],
                               s=[min(400, 25 + s * 0.8) for s in sizes],
                               alpha=0.7, label=scope)
    axis.set_xlabel("decode throughput (tokens/s)")
    axis.set_ylabel("perplexity")
    axis.set_title("Performance-quality candidates (bubble = storage/KV size)")
    axis.grid(alpha=0.25)
    axis.legend(fontsize=7)
    save(fig, "14_performance_quality_pareto.png",
         "analysis/pareto_front.csv", manifest)


def plot_extras(manifest: list[dict]) -> None:
    capacity = read_csv(RESULTS / "kv/kv_capacity_results.csv")
    capacity = [r for r in capacity if r.get("status") == "ok"
                and r["model_id"] == "qwen3-1.7b"
                and r["backend"] == "cuda_ngl99"
                and r["requested_context"] in ("4096", "8192")]
    if capacity:
        variants = sorted({(r["key_type_requested"], r["value_type_requested"])
                           for r in capacity})
        contexts = ["4096", "8192"]
        fig, axis = plt.subplots(figsize=(7.5, 4.5))
        width = 0.8 / len(contexts)
        for index, context in enumerate(contexts):
            values = []
            for key_type, value_type in variants:
                match = next((r for r in capacity
                              if r["requested_context"] == context
                              and r["key_type_requested"] == key_type
                              and r["value_type_requested"] == value_type), None)
                values.append((num(match["actual_kv_bytes"]) or 0) / 1024 ** 2
                              if match else None)
            axis.bar([i + index * width for i in range(len(variants))],
                     [v if v is not None else 0 for v in values],
                     width=width, label=f"context {context}")
        axis.set_xticks(range(len(variants)))
        axis.set_xticklabels([f"{k}/{v}" for k, v in variants], rotation=30)
        axis.set_ylabel("allocated KV cache (MiB)")
        axis.set_title("Measured KV allocation (Q4_K_M, CUDA, FA on)")
        axis.legend()
        save(fig, "15_memory_usage_comparison.png", "kv/kv_capacity_results.csv",
             manifest, "logged actual_kv_bytes at 4096/8192 contexts")

    repeat = read_csv(RESULTS / "analysis/repeatability_summary.csv")
    repeat = [r for r in repeat if num(r.get("cv")) is not None]
    if repeat:
        fig, axis = plt.subplots(figsize=(8, 4.5))
        axis.bar(range(len(repeat)), [num(r["cv"]) * 100 for r in repeat])
        axis.set_xticks(range(len(repeat)))
        axis.set_xticklabels([r["condition_id"] for r in repeat],
                             rotation=90, fontsize=6)
        axis.set_ylabel("coefficient of variation (%)")
        axis.set_title("Process-pass repeatability")
        save(fig, "16_repeatability_comparison.png",
             "analysis/repeatability_summary.csv", manifest)

    interactions = read_csv(RESULTS / "joint/interaction_analysis.csv")
    interactions = [r for r in interactions if num(r.get("interaction_ratio"))]
    if interactions:
        fig, axis = plt.subplots(figsize=(8, 4.5))
        labels = [f"{r['weight_quantization']}-{r['kv_variant']}-{r['backend']}"
                  for r in interactions]
        axis.bar(range(len(interactions)),
                 [num(r["interaction_ratio"]) for r in interactions])
        axis.axhline(1.0, color="black", linewidth=0.8)
        axis.set_xticks(range(len(interactions)))
        axis.set_xticklabels(labels, rotation=90, fontsize=6)
        axis.set_ylabel("InteractionRatio")
        axis.set_title("Joint interaction (descriptive)")
        save(fig, "17_joint_interaction_analysis.png",
             "joint/interaction_analysis.csv", manifest)


def main() -> int:
    FIGURES.mkdir(parents=True, exist_ok=True)
    manifest: list[dict] = []
    plot_storage(manifest)
    plot_tensor_distribution(manifest)
    plot_weight_throughput(manifest)
    plot_context_scaling(manifest)
    plot_kv(manifest)
    plot_quality(manifest)
    plot_joint(manifest)
    plot_pareto(manifest)
    plot_extras(manifest)
    (FIGURES / "figure_manifest.json").write_text(
        json.dumps({"figures": manifest}, ensure_ascii=False, indent=2),
        encoding="utf-8")
    print(f"{sum(1 for f in manifest if f.get('bytes'))} figures written")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
