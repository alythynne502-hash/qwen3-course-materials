import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from p4_common import ROOT

P4 = ROOT / "results" / "p4"
FIG = P4 / "figures"
FIG.mkdir(parents=True, exist_ok=True)


def read_csv(path):
    p = Path(path)
    if not p.exists():
        return []
    with open(p, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def f(row, key, default=None):
    try:
        return float(row[key])
    except (KeyError, TypeError, ValueError):
        return default


def save(fig, name):
    path = FIG / name
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
    print("saved", path)


def plot_e2():
    rows = read_csv(P4 / "e2/processed/thread_scaling.csv")
    a1 = [r for r in rows if r["suite"] == "A1"]
    q8 = [r for r in rows if r["suite"] == "Q8-A1"]
    if a1:
        fig, ax = plt.subplots(figsize=(7, 4.2))
        for data, label in ((a1, "Q4_K_M"), (q8, "Q8_0")):
            xs = sorted(int(r["threads"]) for r in data)
            ys = [f(next(x for x in data if int(x["threads"]) == t), "pp_tps_mean") for t in xs]
            ax.plot(xs, ys, marker="o", label=label)
        ax.set_xlabel("threads (-t, -tb inherits)")
        ax.set_ylabel("PP tokens/s (512 prompt)")
        ax.set_title("E2-A1 thread scaling: Prefill")
        ax.grid(alpha=0.3)
        ax.legend()
        save(fig, "e2_thread_pp.png")

        fig, ax = plt.subplots(figsize=(7, 4.2))
        for data, label in ((a1, "Q4_K_M"), (q8, "Q8_0")):
            xs = sorted(int(r["threads"]) for r in data)
            ys = [f(next(x for x in data if int(x["threads"]) == t), "tg_tps_mean") for t in xs]
            ax.plot(xs, ys, marker="o", label=label)
        ax.set_xlabel("threads (-t, -tb inherits)")
        ax.set_ylabel("TG tokens/s (128 generated)")
        ax.set_title("E2-A1 thread scaling: Decode")
        ax.grid(alpha=0.3)
        ax.legend()
        save(fig, "e2_thread_tg.png")

    aff = read_csv(P4 / "e2/processed/affinity_results.csv")
    if aff:
        labels = [r["condition_id"].replace("A2_", "") for r in aff]
        pp = [f(r, "pp_tps_mean") for r in aff]
        tg = [f(r, "tg_tps_mean") for r in aff]
        x = range(len(labels))
        fig, ax1 = plt.subplots(figsize=(7, 4.2))
        ax1.bar([i - 0.2 for i in x], pp, width=0.4, label="PP t/s")
        ax1.set_ylabel("PP tokens/s")
        ax2 = ax1.twinx()
        ax2.bar([i + 0.2 for i in x], tg, width=0.4, color="tab:orange", label="TG t/s")
        ax2.set_ylabel("TG tokens/s")
        ax1.set_xticks(list(x))
        ax1.set_xticklabels(labels)
        ax1.set_title("E2-A2 core type / affinity")
        fig.legend(loc="upper right", bbox_to_anchor=(0.9, 0.88))
        save(fig, "e2_core_type.png")

    a3 = read_csv(P4 / "e2/processed/pp_tg_comparison.csv")
    if a3:
        labels = [f"PP{r['prefill_threads']}/TG{r['decode_threads']}" for r in a3]
        pp = [f(r, "pp_tps_mean") for r in a3]
        tg = [f(r, "tg_tps_mean") for r in a3]
        x = range(len(labels))
        fig, ax1 = plt.subplots(figsize=(7, 4.2))
        ax1.bar([i - 0.2 for i in x], pp, width=0.4, label="PP t/s")
        ax1.set_ylabel("PP tokens/s")
        ax2 = ax1.twinx()
        ax2.bar([i + 0.2 for i in x], tg, width=0.4, color="tab:orange", label="TG t/s")
        ax2.set_ylabel("TG tokens/s")
        ax1.set_xticks(list(x))
        ax1.set_xticklabels(labels)
        ax1.set_title("E2-A3 Prefill/Decode thread combinations")
        fig.legend(loc="upper right", bbox_to_anchor=(0.9, 0.88))
        save(fig, "e2_pp_tg_combo.png")

    depth = read_csv(P4 / "e2/processed/context_length.csv")
    if depth:
        depth = sorted(depth, key=lambda r: int(r["depth"]))
        fig, ax = plt.subplots(figsize=(7, 4.2))
        ax.plot([int(r["depth"]) for r in depth], [f(r, "tg_tps_mean") for r in depth],
                marker="o", label="TG t/s")
        ax.set_xlabel("prompt/context depth (tokens)")
        ax.set_ylabel("TG tokens/s")
        ax.set_title("E2-A4 context depth: Decode")
        ax.grid(alpha=0.3)
        ax.legend()
        save(fig, "e2_depth_decode.png")


def plot_e5():
    rounds = read_csv(P4 / "e5/processed/batch_throughput.csv")
    reqs = read_csv(P4 / "e5/processed/request_latency.csv")
    if not rounds:
        return
    core = [r for r in rounds if r["suite"] == "core"]
    if core:
        fig, ax = plt.subplots(figsize=(7, 4.2))
        for backend in ("cpu", "cuda"):
            for length in ("512", "4096"):
                pts = [r for r in core if r["backend"] == backend and r["length"] == length]
                if not pts:
                    continue
                xs = sorted({int(r["concurrency"]) for r in pts})
                ys = []
                for c in xs:
                    vals = [f(r, "total_throughput_tps") for r in pts if int(r["concurrency"]) == c]
                    ys.append(statistics.fmean([v for v in vals if v is not None]))
                ax.plot(xs, ys, marker="o", label=f"{backend.upper()} len={length}")
        ax.set_xlabel("concurrent requests (-np)")
        ax.set_ylabel("total generated tokens/s")
        ax.set_title("E5 concurrency: total throughput")
        ax.grid(alpha=0.3)
        ax.legend()
        save(fig, "e5_concurrency_throughput.png")

        fig, ax = plt.subplots(figsize=(7, 4.2))
        for backend in ("cpu", "cuda"):
            for length in ("512", "4096"):
                pts = [r for r in reqs if r["suite"] == "core" and r["backend"] == backend
                       and r["length"] == length and r["ok"] == "True"]
                if not pts:
                    continue
                xs = sorted({int(r["concurrency"]) for r in pts})
                ys = []
                for c in xs:
                    e2e = sorted(float(r["e2e_ms"]) for r in pts if int(r["concurrency"]) == c)
                    ys.append(e2e[int(0.95 * (len(e2e) - 1))])
                ax.plot(xs, ys, marker="o", label=f"{backend.upper()} len={length}")
        ax.set_xlabel("concurrent requests (-np)")
        ax.set_ylabel("request E2E latency P95 (ms)")
        ax.set_title("E5 concurrency: request latency")
        ax.grid(alpha=0.3)
        ax.legend()
        save(fig, "e5_concurrency_latency.png")

    batch = [r for r in rounds if r["suite"] == "batch"]
    if batch:
        labels, vals = [], []
        for r in sorted(batch, key=lambda x: x["config_id"]):
            key = f"{r['backend']} b{r['n_batch']}/ub{r['n_ubatch']}"
            if key not in labels:
                labels.append(key)
                v = [f(x, "total_throughput_tps") for x in batch if
                     f"{x['backend']} b{x['n_batch']}/ub{x['n_ubatch']}" == key]
                vals.append(statistics.fmean([x for x in v if x is not None]))
        fig, ax = plt.subplots(figsize=(8, 4.2))
        ax.bar(range(len(labels)), vals)
        ax.set_xticks(range(len(labels)))
        ax.set_xticklabels(labels, rotation=20, ha="right")
        ax.set_ylabel("total tokens/s")
        ax.set_title("E5 internal batch settings (c=4, 512 input)")
        save(fig, "e5_batch_config.png")

    if core:
        fig, ax = plt.subplots(figsize=(7, 4.2))
        labels = ["CPU 512", "CUDA 512", "CPU 4096", "CUDA 4096"]
        vals = []
        for backend, length in (("cpu", "512"), ("cuda", "512"), ("cpu", "4096"), ("cuda", "4096")):
            pts = [r for r in core if r["backend"] == backend and r["length"] == length]
            v = [f(r, "total_throughput_tps") for r in pts]
            vals.append(statistics.fmean([x for x in v if x is not None]) if v else 0)
        ax.bar(labels, vals)
        ax.set_ylabel("total tokens/s")
        ax.set_title("E5 CPU vs CUDA backend (all concurrency)")
        save(fig, "e5_backend_compare.png")


def plot_e7():
    rounds = read_csv(P4 / "e7/processed/e7_rounds.csv")
    if not rounds:
        return
    scen = []
    for r in rounds:
        if r["scenario_id"] not in scen:
            scen.append(r["scenario_id"])
    fig, ax = plt.subplots(figsize=(8, 4.2))
    width = 0.35
    for k, side in enumerate(("orig", "opt")):
        vals = []
        for sid in scen:
            v = [f(r, "total_throughput_tps") for r in rounds
                 if r["scenario_id"] == sid and r["side"] == side]
            vals.append(statistics.fmean([x for x in v if x is not None]) if v else 0)
        ax.bar([i + (k - 0.5) * width for i in range(len(scen))], vals,
               width=width, label=side)
    ax.set_xticks(range(len(scen)))
    ax.set_xticklabels(scen)
    ax.set_ylabel("total tokens/s")
    ax.set_title("E7 original vs optimized build: throughput")
    ax.legend()
    save(fig, "e7_throughput.png")

    fig, ax = plt.subplots(figsize=(8, 4.2))
    for k, side in enumerate(("orig", "opt")):
        vals = []
        for sid in scen:
            v = [f(r, "mean_ttft_ms") for r in rounds
                 if r["scenario_id"] == sid and r["side"] == side]
            vals.append(statistics.fmean([x for x in v if x is not None]) if v else 0)
        ax.bar([i + (k - 0.5) * width for i in range(len(scen))], vals,
               width=width, label=side)
    ax.set_xticks(range(len(scen)))
    ax.set_xticklabels(scen)
    ax.set_ylabel("TTFT (ms)")
    ax.set_title("E7 original vs optimized build: TTFT")
    ax.legend()
    save(fig, "e7_ttft.png")


if __name__ == "__main__":
    plot_e2()
    plot_e5()
    plot_e7()
