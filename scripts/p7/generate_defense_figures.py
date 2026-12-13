"""Generate 16:9 defense figures from real experiment data.

Mechanism figures are reused from the P7-C-R corrected assets; data figures are
regenerated from the original summary CSVs without touching raw measurements.
"""

from __future__ import annotations

import csv
import shutil
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "slides" / "figures"
REPORT_FIG = ROOT / "report" / "figures"

NAVY = "#12355B"
CYAN = "#0E7C86"
ORANGE = "#C05621"
GRAY = "#6B7280"
LIGHT = "#E8EEF4"

for name in ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC"):
    if any(f.name == name for f in font_manager.fontManager.ttflist):
        plt.rcParams["font.sans-serif"] = [name]
        break
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 150
plt.rcParams["savefig.dpi"] = 300
plt.rcParams["axes.edgecolor"] = "#9AA5B1"
plt.rcParams["axes.labelcolor"] = "#1F2933"
plt.rcParams["xtick.color"] = "#3E4C59"
plt.rcParams["ytick.color"] = "#3E4C59"


def read(rel: str) -> list[dict]:
    with (ROOT / rel).open(newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def style(ax):
    ax.grid(axis="y", color="#D9E2EC", linewidth=0.7, alpha=0.8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.tick_params(labelsize=13)


def save(fig, stem: str):
    fig.savefig(OUT / f"{stem}.png", bbox_inches="tight", facecolor="white")
    fig.savefig(OUT / f"{stem}.svg", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def copy_mech(src_stem: str, dst_stem: str):
    for ext in (".png", ".svg"):
        shutil.copyfile(REPORT_FIG / f"{src_stem}{ext}", OUT / f"{dst_stem}{ext}")


def fig03():
    rows = read("results/p2/reference/repeat1/reference_results.csv")
    labels, pp, tg = [], [], []
    for backend, ngl, label in [
        ("cpu", "0", "CPU"),
        ("cuda", "0", "CUDA ngl0"),
        ("cuda", "8", "CUDA ngl8"),
        ("cuda", "99", "CUDA ngl99"),
    ]:
        sub = [r for r in rows if r["model_id"] == "qwen3-1.7b"
               and r["backend"] == backend and r["requested_n_gpu_layers"] == ngl]
        labels.append(label)
        pp.append(float(next(r["avg_ts"] for r in sub if r["test_type"] == "pp")))
        tg.append(float(next(r["avg_ts"] for r in sub if r["test_type"] == "tg")))
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 5.9))
    for ax, vals, title, color, logy in [
        (axes[0], pp, "Prefill (pp512)", CYAN, True),
        (axes[1], tg, "Decode (tg128)", NAVY, False),
    ]:
        bars = ax.bar(labels, vals, color=color, width=0.58)
        ax.set_title(title, fontsize=16, color="#1F2933", pad=10)
        if logy:
            ax.set_yscale("log")
            ax.set_ylim(8, max(vals) * 2.6)
        else:
            ax.set_ylim(0, max(vals) * 1.25)
        style(ax)
        for b, v in zip(bars, vals):
            offset = 1.12 if logy else 1.02
            ax.text(b.get_x() + b.get_width() / 2, v * offset, f"{v:.1f}",
                    ha="center", va="bottom", fontsize=12)
    axes[0].set_ylabel("吞吐 (tokens/s, log)", fontsize=14)
    fig.suptitle("Qwen3-1.7B Q4_K_M：全量 offload 的收益远大于部分 offload",
                 fontsize=18, color=NAVY, y=1.03)
    fig.tight_layout()
    save(fig, "DFig03_cpu_cuda_throughput")


def fig04():
    rows = [r for r in read("results/p2/cpu/thread_scaling.csv")
            if r["model_id"] == "qwen3-1.7b"]
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 5.6))
    for ax, test, title, color in [
        (axes[0], "pp", "Prefill (pp512)", CYAN),
        (axes[1], "tg", "Decode (tg128)", NAVY),
    ]:
        sub = sorted((r for r in rows if r["test_type"] == test),
                     key=lambda r: int(r["threads"]))
        x = [int(r["threads"]) for r in sub]
        y = [float(r["avg_ts"]) for r in sub]
        ax.plot(x, y, "-o", color=color, linewidth=2.2, markersize=7)
        best = max(range(len(y)), key=lambda i: y[i])
        ax.plot([x[best]], [y[best]], "o", markersize=11, markerfacecolor="white",
                markeredgecolor=ORANGE, markeredgewidth=2.2, zorder=5)
        ax.annotate(f"峰值 {y[best]:.2f} @ {x[best]}线程",
                    (x[best], y[best]), textcoords="offset points", xytext=(8, -18),
                    fontsize=12, color=ORANGE)
        ax.set_xlabel("CPU 线程数", fontsize=14)
        ax.set_ylabel("吞吐 (tokens/s)", fontsize=14)
        ax.set_title(title, fontsize=16, color="#1F2933", pad=10)
        ax.set_xticks(x)
        style(ax)
    fig.suptitle("线程数增加并非持续加速：Decode 在 8 线程后回落",
                 fontsize=18, color=NAVY, y=1.02)
    fig.tight_layout()
    save(fig, "DFig04_cpu_thread_scaling")


def fig05():
    rows = [r for r in read("results/p2/offload/offload_results.csv")
            if r["suite"] == "E1"]
    ngls = sorted({int(r["requested_gpu_layers"]) for r in rows})
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 5.6))
    for ax, test, title, color in [
        (axes[0], "pp", "Prefill (pp512)", CYAN),
        (axes[1], "tg", "Decode (tg128)", NAVY),
    ]:
        vals = [float(next(r["avg_ts"] for r in rows
                          if int(r["requested_gpu_layers"]) == n and r["test_type"] == test))
                for n in ngls]
        ax.plot(ngls, vals, "-o", color=color, linewidth=2.2, markersize=6)
        if test == "pp":
            ax.set_yscale("log")
        ax.set_xlabel("GPU offload 层数 (-ngl)", fontsize=14)
        ax.set_ylabel("吞吐 (tokens/s)", fontsize=14)
        ax.set_title(title, fontsize=16, color="#1F2933", pad=10)
        ax.set_xticks(ngls)
        ax.tick_params(axis="x", labelrotation=30)
        style(ax)
        for n in (24, 99):
            v = vals[ngls.index(n)]
            ax.annotate(f"{v:.1f}", (n, v), textcoords="offset points",
                        xytext=(0, 10), ha="center", fontsize=11, color=ORANGE)
    fig.suptitle("GPU offload：Prefill 随层数持续上升，Decode 在 24 层后趋平",
                 fontsize=18, color=NAVY, y=1.02)
    fig.tight_layout()
    save(fig, "DFig05_gpu_offload")


def fig06():
    rows = [r for r in read("results/p3/analysis/weight_summary.csv")
            if r["model_id"] == "qwen3-1.7b"]
    storage = {r["quantization"]: int(r["file_bytes"]) for r in
               read("results/p3/storage/model_storage.csv") if r["model_id"] == "qwen3-1.7b"}
    quants = ["F16", "Q8_0", "Q6_K", "Q5_K_M", "Q4_K_M", "Q3_K_M", "Q2_K"]
    sizes = [storage[q] / 2**20 for q in quants]
    cpu = [float(next(r["median"] for r in rows
                      if r["quantization"] == q and r["backend"] == "cpu"
                      and r["workload"] == "tg128_d0")) for q in quants]
    cuda = [float(next(r["median"] for r in rows
                       if r["quantization"] == q and r["backend"] == "cuda_ngl99"
                       and r["workload"] == "tg128_d0")) for q in quants]
    fig, axes = plt.subplots(1, 2, figsize=(13.4, 5.8))
    bars = axes[0].bar(quants, sizes, color=[GRAY if q != "Q4_K_M" else ORANGE for q in quants])
    axes[0].set_ylabel("GGUF 文件大小 (MiB)", fontsize=14)
    axes[0].set_title("模型体积：Q4_K_M 较 F16 减少 68.5%", fontsize=15, color="#1F2933")
    for b, v in zip(bars, sizes):
        axes[0].text(b.get_x() + b.get_width() / 2, v + 40, f"{v:.0f}",
                     ha="center", fontsize=11)
    axes[0].set_ylim(0, max(sizes) * 1.18)
    style(axes[0])
    axes[1].plot(quants, cpu, "-o", color=NAVY, linewidth=2.2, markersize=6, label="CPU Decode")
    axes[1].plot(quants, cuda, "-s", color=CYAN, linewidth=2.2, markersize=6, label="CUDA ngl99 Decode")
    axes[1].set_ylabel("Decode 吞吐 (tokens/s)", fontsize=14)
    axes[1].set_title("吞吐非单调：Q2_K 的 CPU 收益依赖阶段", fontsize=15, color="#1F2933")
    axes[1].legend(fontsize=12, frameon=False)
    axes[1].tick_params(axis="x", labelrotation=25)
    style(axes[1])
    fig.suptitle("权重量化：体积、吞吐与质量需要共同权衡", fontsize=18, color=NAVY, y=1.02)
    fig.tight_layout()
    save(fig, "DFig06_weight_quantization")


def fig07():
    ppl = [r for r in read("results/p3/quality/weight_perplexity.csv")
           if r["model_id"] == "qwen3-1.7b"]
    storage = {r["quantization"]: int(r["file_bytes"]) for r in
               read("results/p3/storage/model_storage.csv") if r["model_id"] == "qwen3-1.7b"}
    quants = ["F16", "Q8_0", "Q6_K", "Q5_K_M", "Q4_K_M", "Q3_K_M", "Q2_K"]
    x = [storage[q] / 2**20 for q in quants]
    y = [float(next(r["ppl"] for r in ppl if r["quantization"] == q)) for q in quants]
    fig, ax = plt.subplots(figsize=(11.2, 6.2))
    ax.plot(x, y, "-o", color=NAVY, linewidth=2, markersize=7, zorder=2)
    for q, xi, yi in zip(quants, x, y):
        color = ORANGE if q in ("Q4_K_M", "Q2_K") else "#1F2933"
        ax.scatter([xi], [yi], color=color, s=70, zorder=3)
        ax.annotate(q, (xi, yi), textcoords="offset points", xytext=(6, 8),
                    fontsize=12, color=color)
    ax.set_yscale("log")
    ax.set_xlabel("GGUF 文件大小 (MiB)", fontsize=14)
    ax.set_ylabel("WikiText-2 PPL (c512, log)", fontsize=14)
    ax.set_title("质量权衡：Q4_K_M PPL +11.35%，Q2_K 已严重退化 (+725%)",
                 fontsize=16, color=NAVY, pad=12)
    ax.axhspan(14.7, 15.0, color=CYAN, alpha=0.10)
    style(ax)
    fig.tight_layout()
    save(fig, "DFig07_weight_quality_tradeoff")


def fig08():
    cap = read("results/p3/kv/kv_capacity_results.csv")
    combos = [("f16", "f16", "F16/F16"), ("q8_0", "q4_0", "Q8/Q4"), ("q4_0", "q4_0", "Q4/Q4")]
    contexts = [1024, 4096, 8192]
    fig, axes = plt.subplots(1, 2, figsize=(13.4, 5.8))
    width = 0.26
    for i, (k, v, label) in enumerate(combos):
        vals = []
        for c in contexts:
            row = next(r for r in cap if r["model_id"] == "qwen3-1.7b"
                       and r["backend"] == "cpu" and int(r["requested_context"]) == c
                       and r["key_type_actual"] == k and r["value_type_actual"] == v)
            vals.append(int(row["actual_kv_bytes"]) / 2**20)
        xs = [j + (i - 1) * width for j in range(len(contexts))]
        axes[0].bar(xs, vals, width=width, label=label)
    axes[0].set_xticks(range(len(contexts)))
    axes[0].set_xticklabels([f"c{c}" for c in contexts])
    axes[0].set_ylabel("KV Cache 实际容量 (MiB)", fontsize=14)
    axes[0].set_title("容量：c4096 下 Q8/Q4 约 −59%，Q4/Q4 约 −72%", fontsize=15)
    axes[0].legend(fontsize=11, frameon=False)
    style(axes[0])
    ppl = [r for r in read("results/p3/quality/kv_perplexity.csv")
           if r["model_id"] == "qwen3-1.7b" and r["context_length"] == "4096"]
    labels, vals = [], []
    for k, v, label in [("f16", "f16", "F16/F16"), ("q8_0", "q8_0", "Q8/Q8"),
                        ("q8_0", "q4_0", "Q8/Q4"), ("q4_0", "q4_0", "Q4/Q4")]:
        labels.append(label)
        vals.append(float(next(r["ppl"] for r in ppl
                               if r["type_k"] == k and r["type_v"] == v)))
    bars = axes[1].bar(labels, vals, color=[GRAY, CYAN, CYAN, ORANGE])
    for b, v in zip(bars, vals):
        axes[1].text(b.get_x() + b.get_width() / 2, v + 0.3, f"{v:.2f}",
                     ha="center", fontsize=12)
    axes[1].axhline(vals[0], color=NAVY, linestyle="--", linewidth=1.2)
    axes[1].set_ylabel("PPL (c4096)", fontsize=14)
    axes[1].set_title("质量：Q4/Q4 的 PPL +30.9%，不能声称无损", fontsize=15)
    axes[1].set_ylim(0, max(vals) * 1.18)
    style(axes[1])
    fig.suptitle("KV Cache 量化：容量下降不等于吞吐同比提升", fontsize=18, color=NAVY, y=1.02)
    fig.tight_layout()
    save(fig, "DFig08_kv_capacity_quality")


def fig11():
    rows = [r for r in read("results/p5/analysis/main_paired_windows.csv")
            if r["scenario_id"] == "cpu_l512_np4"]
    rows.sort(key=lambda r: int(r["pair_id"]))
    orig = [float(r["orig"]) for r in rows]
    opt = [float(r["opt"]) for r in rows]
    ratio = [float(r["ratio_opt_over_orig"]) for r in rows]
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 5.8))
    lims = [min(orig + opt) * 0.97, max(orig + opt) * 1.03]
    axes[0].plot(lims, lims, "--", color=GRAY, linewidth=1.3, label="y=x")
    axes[0].scatter(orig, opt, s=70, color=CYAN, edgecolor="white", linewidth=1.2, zorder=3)
    axes[0].set_xlim(lims)
    axes[0].set_ylim(lims)
    axes[0].set_xlabel("基线吞吐 (tokens/s)", fontsize=14)
    axes[0].set_ylabel("候选版吞吐 (tokens/s)", fontsize=14)
    axes[0].set_title("10 对配对窗口：多数点位于 y=x 上方", fontsize=15)
    axes[0].legend(fontsize=11, frameon=False)
    style(axes[0])
    idx = list(range(1, len(ratio) + 1))
    colors = [CYAN if r > 1 else ORANGE for r in ratio]
    axes[1].bar(idx, [r - 1 for r in ratio], color=colors, width=0.6)
    axes[1].axhline(0, color=NAVY, linewidth=1.2)
    axes[1].axhline(0.0417468, color=ORANGE, linestyle="--", linewidth=1.3,
                    label="中位比值 1.0417")
    axes[1].set_xticks(idx)
    axes[1].set_xlabel("配对序号", fontsize=14)
    axes[1].set_ylabel("相对基线变化", fontsize=14)
    axes[1].set_title("逐对变化：10/10 为正", fontsize=15)
    axes[1].legend(fontsize=11, frameon=False, loc="upper left")
    style(axes[1])
    fig.suptitle("P5 候选补丁：CPU l512 np4，比值 1.0417，95% CI [1.0118, 1.0741]",
                 fontsize=17, color=NAVY, y=1.02)
    fig.tight_layout()
    save(fig, "DFig11_p5_paired_experiment")


def fig12():
    fig, ax = plt.subplots(figsize=(11.6, 5.4))
    items = [
        ("P5 候选 CPU np4 (n=10)", 1.0417468, 1.0118483, 1.0741285, CYAN),
        ("P6 最终 PM1 CPU np4 (n=3)", 1.0119662, 0.9763464, 1.0434618, NAVY),
    ]
    for i, (label, v, lo, hi, color) in enumerate(items):
        ax.errorbar([v], [i], xerr=[[v - lo], [hi - v]], fmt="o", color=color,
                    ecolor=color, elinewidth=2.4, capsize=8, markersize=10)
        ax.text(hi + 0.002, i, f"{v:.4f}  [{lo:.4f}, {hi:.4f}]",
                va="center", fontsize=12, color=color)
    ax.scatter([0.9723606], [2], color=ORANGE, marker="s", s=70, zorder=3)
    ax.scatter([1.0092811], [3], color=ORANGE, marker="s", s=70, zorder=3)
    ax.text(0.9745, 2.12, "PM2 0.9724（单配对，无 CI）", fontsize=11, color=ORANGE)
    ax.text(1.0115, 3.12, "PM3 1.0093（单配对，无 CI）", fontsize=11, color=ORANGE)
    ax.axvline(1.0, color=GRAY, linestyle="--", linewidth=1.3)
    ax.set_yticks([0, 1, 2, 3])
    ax.set_yticklabels(["P5 候选", "P6 PM1", "P6 PM2", "P6 PM3"], fontsize=13)
    ax.set_xlabel("优化版 / 基线 吞吐比值", fontsize=14)
    ax.set_xlim(0.95, 1.105)
    ax.set_title("P5 与 P6 不合并统计：PM1 的 95% CI 跨越 1",
                 fontsize=16, color=NAVY, pad=12)
    ax.grid(axis="x", color="#D9E2EC", linewidth=0.7)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.tick_params(labelsize=13)
    fig.tight_layout()
    save(fig, "DFig12_p5_p6_ci_comparison")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    copy_mech("Mech01_cpu_gpu_architecture", "DFig01_cpu_gpu_architecture")
    copy_mech("Mech02_prefill_decode", "DFig02_prefill_decode")
    fig03()
    fig04()
    fig05()
    fig06()
    fig07()
    fig08()
    copy_mech("Mech03_threadpool_selection", "DFig09_threadpool_problem")
    copy_mech("Mech04_p6_predicate", "DFig10_p6_predicate")
    fig11()
    fig12()
    print("defense figures generated:", len(list(OUT.glob("DFig*.png"))))


if __name__ == "__main__":
    main()
