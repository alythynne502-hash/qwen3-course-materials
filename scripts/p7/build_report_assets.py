#!/usr/bin/env python3
"""Assemble the report figure set and the body-figure mapping.

P7-B figures are copied unchanged, except Fig07/Fig09/Fig12.  Their original
generator built a {quantization: row} dictionary without filtering the model,
so the later Qwen3-0.6B rows silently overwrote the Qwen3-1.7B rows.  The
corrected versions are regenerated here from the same source CSV files with an
explicit qwen3-1.7b filter and written only under report/figures/.
"""

from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "figures" / "p7"
MECH = SRC / "mechanism"
DST = ROOT / "report" / "figures"
MAP_PATH = ROOT / "report" / "meta" / "report_figure_mapping.csv"

C_BLUE = "#0072B2"
C_ORANGE = "#D55E00"
C_GREEN = "#009E73"
C_PINK = "#CC79A7"
C_YELLOW = "#E69F00"
C_SKY = "#56B4E9"
C_GREY = "#666666"
PALETTE = [C_BLUE, C_ORANGE, C_GREEN, C_PINK, C_YELLOW, C_SKY]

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


def read(rel: str) -> list[dict[str, str]]:
    with (ROOT / rel).open("r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def flt(value) -> float:
    return float(str(value).strip())


def save(fig, name: str) -> None:
    fig.savefig(DST / f"{name}.svg", bbox_inches="tight")
    fig.savefig(DST / f"{name}.png", bbox_inches="tight", dpi=300)
    plt.close(fig)


def note(ax, text: str, loc: str = "upper left") -> None:
    x, y = {
        "upper left": (0.01, 0.99),
        "upper right": (0.99, 0.99),
        "lower left": (0.01, 0.01),
        "lower right": (0.99, 0.01),
    }[loc]
    ax.text(
        x, y, text, transform=ax.transAxes,
        ha="left" if "left" in loc else "right",
        va="top" if "upper" in loc else "bottom",
        fontsize=7, color=C_GREY,
    )


def fig07_corrected() -> None:
    rows = {
        r["quantization"]: r
        for r in read("results/p3/storage/model_storage.csv")
        if r["model_id"] == "qwen3-1.7b"
    }
    order = ["F16", "Q8_0", "Q6_K", "Q5_K_M", "Q4_K_M", "Q3_K_M", "Q2_K"]
    values = [flt(rows[q]["file_bytes"]) / 2**20 for q in order]
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    bars = ax.bar(range(len(order)), values,
                  color=[PALETTE[i % len(PALETTE)] for i in range(len(order))])
    ax.set_xticks(range(len(order)))
    ax.set_xticklabels(order)
    ax.set_ylabel("GGUF file size (MiB)")
    ax.set_ylim(0, max(values) * 1.15)
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value, f"{value:.0f}",
                ha="center", va="bottom", fontsize=7)
    note(ax, "P3 storage inventory; Qwen3-1.7B; file bytes include metadata/alignment")
    ax.set_title("Model size by weight quantization (1.7B)")
    fig.tight_layout()
    save(fig, "Fig07_weight_quantization_size")


def fig09_corrected() -> None:
    rows = {
        r["quantization"]: r
        for r in read("results/p3/quality/weight_perplexity.csv")
        if r["model_id"] == "qwen3-1.7b"
    }
    order = ["F16", "Q8_0", "Q6_K", "Q5_K_M", "Q4_K_M", "Q3_K_M", "Q2_K"]
    values = [flt(rows[q]["ppl"]) for q in order]
    base = values[0]
    fig, ax = plt.subplots(figsize=(7.4, 3.8))
    bars = ax.bar(range(len(order)), values,
                  color=[PALETTE[i % len(PALETTE)] for i in range(len(order))])
    ax.set_xticks(range(len(order)))
    ax.set_xticklabels(order)
    ax.set_yscale("log")
    ax.set_ylabel("WikiText-2 perplexity (log scale)")
    for bar, q, value in zip(bars, order, values):
        change = (value / base - 1) * 100
        label = f"{value:.2f}" if q == "F16" else f"{value:.2f}\n({change:+.1f}%)"
        ax.text(bar.get_x() + bar.get_width() / 2, value * 1.10, label,
                ha="center", va="bottom", fontsize=6.3)
    note(ax, "P3 F1; Qwen3-1.7B; c512; CUDA ngl99\nQ4_K_M +11.4%, Q3_K_M +30.6%, Q2_K +725.5% vs F16")
    ax.set_title("Weight quantization vs perplexity (1.7B)")
    fig.tight_layout()
    save(fig, "Fig09_weight_quantization_ppl")


def fig12_corrected() -> None:
    storage = {
        r["quantization"]: flt(r["file_bytes"]) / 2**20
        for r in read("results/p3/storage/model_storage.csv")
        if r["model_id"] == "qwen3-1.7b"
    }
    ppl = {
        r["quantization"]: flt(r["ppl"])
        for r in read("results/p3/quality/weight_perplexity.csv")
        if r["model_id"] == "qwen3-1.7b"
    }
    perf = [r for r in read("results/p3/analysis/weight_summary.csv")
            if r["model_id"] == "qwen3-1.7b"]
    order = ["F16", "Q8_0", "Q6_K", "Q5_K_M", "Q4_K_M", "Q3_K_M", "Q2_K"]
    fig, axes = plt.subplots(1, 2, figsize=(9.4, 3.8), sharey=False)
    for ax, backend, title in zip(axes, ("cpu", "cuda_ngl99"),
                                  ("CPU decode", "CUDA decode (ngl99)")):
        for q in order:
            row = next(r for r in perf if r["backend"] == backend
                       and r["workload"] == "tg128_d0" and r["quantization"] == q)
            ax.scatter(storage[q], flt(row["median"]), s=46, color=C_BLUE,
                       edgecolor="black", linewidth=0.4, zorder=3)
            offsets = {
                "Q5_K_M": (4, 4), "Q6_K": (4, -10),
                "Q2_K": (-8, 4), "F16": (-10, 4),
            }
            ax.annotate(q, (storage[q], flt(row["median"])),
                        textcoords="offset points",
                        xytext=offsets.get(q, (4, 3)), fontsize=6.3)
        ax.set_xlabel("GGUF file size (MiB)")
        ax.set_ylabel("decode throughput (tokens/s)")
        ax.set_title(title)
        note(ax, "P3 D1 + storage; Qwen3-1.7B\nPPL shown in the perplexity figure", "upper right")
    fig.suptitle("Quantization performance-size trade-off (1.7B)", fontsize=11)
    fig.tight_layout()
    save(fig, "Fig12_quantization_tradeoff")


def copy_fig(name: str, subdir: Path = SRC) -> None:
    shutil.copy2(subdir / f"{name}.svg", DST / f"{name}.svg")
    png = subdir / f"{name}.png"
    if png.exists():
        shutil.copy2(png, DST / f"{name}.png")


# (final number, id, filename, chapter, section, caption, in_body)
ORDER = [
    ("图1", "Mech06", "Mech06_research_flow", "第一章", "1.5",
     "P1–P7研究流程、实验证据与工程边界（机制图）", "yes"),
    ("图2", "Mech02", "Mech02_prefill_decode", "第二章", "2.2",
     "Prefill与Decode阶段的权重读取和KV Cache访问形态（机制图）", "yes"),
    ("图3", "Mech01", "Mech01_cpu_gpu_architecture", "第三章", "3.4",
     "llama.cpp在CPU-GPU异构平台上的推理系统架构（机制图）", "yes"),
    ("图4", "Fig01", "Fig01_cpu_cuda_prefill_decode", "第四章", "4.1",
     "CPU与CUDA后端的基础Prefill/Decode吞吐对比（P2，n=5）", "yes"),
    ("图5", "Fig02", "Fig02_cpu_thread_scaling", "第四章", "4.2",
     "CPU线程数与Prefill/Decode吞吐（P2，n=5）", "yes"),
    ("图6", "Fig03", "Fig03_core_type_comparison", "第四章", "4.3",
     "P-core、E-core与混合亲和性条件下的吞吐（P2，n=5）", "yes"),
    ("图7", "Fig04", "Fig04_gpu_offload", "第四章", "4.4",
     "GPU offload层数与推理吞吐（P2 E1，1.7B Q4_K_M，n=5）", "yes"),
    ("图8", "Fig05", "Fig05_context_depth_decode", "第四章", "4.5",
     "上下文深度与Decode吞吐（P2 F2，1.7B Q4_K_M，n=5）", "yes"),
    ("图9", "Fig06", "Fig06_memory_pcie_bandwidth", "第四章", "4.6",
     "实测CPU内存、GPU设备内与PCIe有效带宽（P2微基准）", "yes"),
    ("图10", "Fig07", "Fig07_weight_quantization_size", "第五章", "5.2",
     "Qwen3-1.7B各权重量化档位的GGUF文件大小（P3存储清单）", "yes"),
    ("图11", "Fig08", "Fig08_weight_quantization_performance", "第五章", "5.3",
     "权重量化档位与CPU/CUDA Decode吞吐（P3 D1，3轮中位数）", "yes"),
    ("图12", "Fig09", "Fig09_weight_quantization_ppl", "第五章", "5.4",
     "Qwen3-1.7B权重量化档位的WikiText-2 PPL（P3 F1，c512）", "yes"),
    ("图13", "Fig10", "Fig10_kv_capacity", "第五章", "5.5",
     "KV Cache实际容量随上下文长度的变化（P3 E1，1.7B Q4_K_M，CPU）", "yes"),
    ("图14", "Fig11", "Fig11_kv_quantization_performance", "第五章", "5.6",
     "KV Cache量化组合与Decode吞吐（P3 E2，depth 4096，3轮中位数）", "yes"),
    ("图15", "Fig12", "Fig12_quantization_tradeoff", "第五章", "5.7",
     "Qwen3-1.7B量化档位的性能—体积权衡（P3 D1与存储清单）", "yes"),
    ("图16", "Mech03", "Mech03_threadpool_selection", "第六章", "6.1",
     "原始线程池选择与P5候选判据（机制图，对应llama-context.cpp调用点）", "yes"),
    ("图17", "Fig13", "Fig13_p4_e7_exploratory", "第六章", "6.3",
     "P4 E7八场景探索性吞吐比（单批次、无置信区间，不得作为正式收益）", "yes"),
    ("图18", "Mech04", "Mech04_p6_predicate", "第六章", "6.6",
     "P6最终谓词与共享序列边界的三个ubatch实例（机制图）", "yes"),
    ("图19", "Mech05", "Mech05_p6_call_path", "第六章", "6.7",
     "P6补丁在生产代码中的调用路径与行号（机制图）", "yes"),
    ("图20", "Fig14", "Fig14_p5_cpu_throughput", "第七章", "7.2",
     "P5正式实验CPU吞吐：ORIG与OPT配对窗口（注意面板量纲不同）", "yes"),
    ("图21", "Fig15", "Fig15_p5_tpot_e2e", "第七章", "7.2",
     "P5正式实验TPOT与E2E时延降幅（配对窗口中位数）", "yes"),
    ("图22", "Fig16", "Fig16_p5_ratio_forest", "第七章", "7.3",
     "P5十二个主条件的吞吐比值与95% bootstrap置信区间", "yes"),
    ("图23", "Fig17", "Fig17_p5_ablation", "第七章", "7.4",
     "P5线程配置消融（H2=C4/C3=8/16，H3=C6/C5=16/8）", "yes"),
    ("图24", "Fig18", "Fig18_p5_generalization_negative", "第七章", "7.6",
     "P5泛化与敏感性条件，包括Q5_K_M/Q3_K_M负向结果", "yes"),
    ("图25", "Fig20", "Fig20_p6_reproduction", "第七章", "7.7",
     "P6独立复现PM1–PM3（PM1 n=3；PM2/PM3单配对，无置信区间）", "yes"),
    ("图26", "Fig21", "Fig21_p5_p6_evidence_comparison", "第七章", "7.8",
     "P5与P6证据并列展示（不同基线、不同批次，不合并统计）", "yes"),
    ("附图A-1", "Fig19", "Fig19_p5_stability", "附录A", "A.2",
     "P5持续并发稳定性（CPU 20轮/侧，CUDA 5轮/侧）", "no"),
]


def main() -> None:
    DST.mkdir(parents=True, exist_ok=True)
    for name in (
        "Fig01_cpu_cuda_prefill_decode", "Fig02_cpu_thread_scaling",
        "Fig03_core_type_comparison", "Fig04_gpu_offload",
        "Fig05_context_depth_decode", "Fig06_memory_pcie_bandwidth",
        "Fig08_weight_quantization_performance", "Fig10_kv_capacity",
        "Fig11_kv_quantization_performance", "Fig13_p4_e7_exploratory",
        "Fig14_p5_cpu_throughput", "Fig15_p5_tpot_e2e",
        "Fig16_p5_ratio_forest", "Fig17_p5_ablation",
        "Fig18_p5_generalization_negative", "Fig19_p5_stability",
        "Fig20_p6_reproduction", "Fig21_p5_p6_evidence_comparison",
    ):
        copy_fig(name)
    for name in (
        "Mech01_cpu_gpu_architecture", "Mech02_prefill_decode",
        "Mech03_threadpool_selection", "Mech04_p6_predicate",
        "Mech05_p6_call_path", "Mech06_research_flow",
    ):
        copy_fig(name, MECH)

    fig07_corrected()
    fig09_corrected()
    fig12_corrected()

    index = {
        r["figure_id"]: r
        for r in csv.DictReader(
            (ROOT / "report" / "meta" / "figure_index.csv").open(
                encoding="utf-8-sig", newline="")
        )
    }
    with MAP_PATH.open("w", encoding="utf-8", newline="") as fh:
        fields = [
            "final_figure_no", "original_figure_id", "file_path",
            "vector_source", "chapter", "section", "source_files",
            "evidence_type", "caption", "in_body", "notes",
        ]
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        for number, fid, filename, chapter, section, caption, in_body in ORDER:
            rec = index[fid]
            source_files = rec["source_files"]
            notes = ""
            if fid in {"Fig07", "Fig09", "Fig12"}:
                notes = ("P7-C重新生成：显式过滤qwen3-1.7b，修正P7-B生成器中"
                         "0.6B行覆盖1.7B行的缺陷；P7-B原图未覆盖")
            elif fid == "Fig19":
                notes = "正文第8.2节引用，图置于附录"
            writer.writerow(
                {
                    "final_figure_no": number,
                    "original_figure_id": fid,
                    "file_path": f"report/figures/{filename}.png",
                    "vector_source": f"report/figures/{filename}.svg",
                    "chapter": chapter,
                    "section": section,
                    "source_files": source_files,
                    "evidence_type": rec["evidence_type"],
                    "caption": caption,
                    "in_body": in_body,
                    "notes": (notes + ("；" if notes else "") +
                              "PDF构建使用300 dpi PNG（Chromium本地SVG加载失败）"),
                }
            )
    print(f"figures={len(ORDER)} mapping={MAP_PATH.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
