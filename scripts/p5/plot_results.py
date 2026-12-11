"""P5-H figure generation from recorded CSVs only (no hand-entered values)."""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

P5 = Path(__file__).resolve().parents[2] / "results" / "p5"
ANA = P5 / "analysis"
FIG = P5 / "figures"

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 9,
    "axes.titlesize": 10, "axes.labelsize": 9,
    "legend.fontsize": 8, "figure.dpi": 120,
})

COL = {"orig": "#4c72b0", "opt": "#dd8452"}


def read_csv(path):
    p = Path(path)
    if not p.exists():
        return []
    return list(csv.DictReader(open(p, encoding="utf-8")))


def f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def have(rows):
    return bool(rows) and any(f(r.get("ratio_median")) is not None for r in rows)


class Fig:
    def __init__(self):
        self.manifest = []

    def save(self, fig, name, sources, caption, n_note):
        png = FIG / f"{name}.png"
        svg = FIG / f"{name}.svg"
        fig.savefig(png, dpi=300, bbox_inches="tight")
        fig.savefig(svg, bbox_inches="tight")
        plt.close(fig)
        self.manifest.append({"fig": name, "png": str(png), "svg": str(svg),
                              "sources": [str(s) for s in sources],
                              "caption": caption, "n": n_note})
        print(f"  wrote {name}")

    def skip(self, name, reason):
        self.manifest.append({"fig": name, "status": "not_generated",
                              "reason": reason})
        print(f"  skip {name}: {reason}")


def scenario_sort(rows, key="scenario_id"):
    order = {"cpu": 0, "cuda": 1}

    def k(r):
        sid = r[key]
        parts = sid.split("_")
        backend = parts[0]
        length = int(parts[1][1:])
        npv = int(parts[2][2:])
        return (order.get(backend, 9), length, npv)
    return sorted(rows, key=k)


def throughput_by_backend(fg, backend):
    rows = [r for r in scenario_sort(read_csv(ANA / "main_paired_windows.csv"))
            if r["scenario_id"].startswith(backend + "_")]
    if not rows:
        fg.skip(f"Fig-P5-0{1 if backend == 'cpu' else 2}",
                "main paired windows missing")
        return
    sid_order = []
    for r in rows:
        if r["scenario_id"] not in sid_order:
            sid_order.append(r["scenario_id"])
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    x = np.arange(len(sid_order))
    width = 0.38
    for j, side in enumerate(("orig", "opt")):
        vals, errs = [], []
        for sid in sid_order:
            xs = [f(r[side]) for r in rows if r["scenario_id"] == sid]
            xs = [v for v in xs if v is not None]
            vals.append(np.median(xs) if xs else np.nan)
            errs.append(np.std(xs, ddof=1) if len(xs) > 1 else 0)
        ax.bar(x + (j - 0.5) * width, vals, width, yerr=errs, capsize=2,
               color=COL[side], label=side.upper(), edgecolor="black",
               linewidth=0.4)
    ax.set_xticks(x)
    ax.set_xticklabels([s.replace(backend + "_", "") for s in sid_order])
    ax.set_ylabel("Aggregate throughput (tokens/s)")
    ax.set_xlabel("Workload (input length / slots)")
    ax.set_title(f"Fig-P5-0{1 if backend == 'cpu' else 2}: "
                 f"{backend.upper()} throughput, ORIG vs OPT")
    ax.legend(ncol=2)
    ax.set_ylim(bottom=0)
    n = {sid: sum(1 for r in rows if r["scenario_id"] == sid)
         for sid in sid_order}
    ax.text(0.01, 0.98, "bars = median; whiskers = SD across paired windows; "
            f"n={min(n.values())} pairs per workload",
            transform=ax.transAxes, va="top", fontsize=7)
    fg.save(fig, f"Fig-P5-0{1 if backend == 'cpu' else 2}",
            [ANA / "main_paired_windows.csv"],
            f"{backend.upper()} aggregate throughput by workload.",
            f"{min(n.values())} pairs per workload")


def fig_speedup(fg):
    rows = scenario_sort(read_csv(ANA / "main_summary.csv"))
    if not have(rows):
        fg.skip("Fig-P5-03", "main summary missing")
        return
    fig, ax = plt.subplots(figsize=(7.2, 3.4))
    labels = [r["scenario_id"] for r in rows]
    med = [f(r["ratio_median"]) for r in rows]
    lo = [f(r["ci95_low"]) for r in rows]
    hi = [f(r["ci95_high"]) for r in rows]
    err = [[m - l if l is not None else 0 for m, l in zip(med, lo)],
           [h - m if h is not None else 0 for m, h in zip(med, hi)]]
    colors = [COL["opt"] if r["scenario_id"].startswith("cuda") else COL["orig"]
              for r in rows]
    ax.bar(range(len(rows)), med, yerr=err, capsize=2, color=colors,
           edgecolor="black", linewidth=0.4)
    ax.axhline(1.0, color="black", linewidth=0.8, linestyle="--")
    ax.set_xticks(range(len(rows)))
    ax.set_xticklabels(labels, rotation=35, ha="right")
    ax.set_ylabel("Paired throughput ratio (OPT / ORIG)")
    ax.set_title("Fig-P5-03: paired speed-up (OPT vs ORIG)")
    ax.set_ylim(bottom=0)
    ns = sorted({int(float(r["n_pairs"])) for r in rows if f(r.get("n_pairs"))})
    n_note = (f"{ns[0]} pairs per workload" if len(ns) == 1
              else f"n={ns[0]}–{ns[-1]} pairs per workload")
    ax.text(0.01, 0.98, "bars = median ratio; whiskers = 95% bootstrap CI; "
            f"{n_note}; >1 means OPT faster", transform=ax.transAxes,
            va="top", fontsize=7)
    fg.save(fig, "Fig-P5-03",
            [ANA / "main_summary.csv"],
            "Paired throughput ratios with bootstrap CI.", n_note)


def latency_fig(fg, metric, num):
    rows = read_csv(ANA / "main_latency_pairs.csv")
    rows = [r for r in rows if r["latency_metric"] == metric]
    if not rows:
        fg.skip(f"Fig-P5-0{num}", f"{metric} pairs missing")
        return
    sid_order = []
    for r in scenario_sort(rows):
        if r["scenario_id"] not in sid_order:
            sid_order.append(r["scenario_id"])
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    x = np.arange(len(sid_order))
    width = 0.38
    for j, side in enumerate(("orig", "opt")):
        vals = []
        for sid in sid_order:
            xs = [f(r[side]) for r in rows if r["scenario_id"] == sid]
            xs = [v for v in xs if v is not None]
            vals.append(np.median(xs) if xs else np.nan)
        ax.bar(x + (j - 0.5) * width, vals, width, color=COL[side],
               label=side.upper(), edgecolor="black", linewidth=0.4)
    ax.set_xticks(x)
    ax.set_xticklabels([s.replace("_l", "\nl").replace("_np", " np")
                        for s in sid_order], fontsize=7)
    unit = {"tpot": "TPOT (ms/token)", "e2e": "E2E latency (ms)",
            "ttft": "TTFT (ms)"}[metric]
    ax.set_ylabel(unit)
    title = {"tpot": "Fig-P5-04: TPOT comparison",
             "e2e": "Fig-P5-05: end-to-end latency comparison",
             "ttft": "Fig-P5-06: TTFT comparison (client-side, includes queueing)"
             }[metric]
    caption = title.split(": ", 1)[-1]
    ax.set_title(title)
    ax.legend(ncol=2)
    ax.set_ylim(bottom=0)
    ns = sorted({sum(1 for r in rows if r["scenario_id"] == sid)
                 for sid in sid_order})
    n_note = (f"{ns[0]} pairs per workload" if len(ns) == 1
              else f"n={ns[0]}–{ns[-1]} pairs per workload")
    note = f"bars = median; {n_note}"
    if metric == "ttft":
        note += "; TTFT is client-observed and includes request queueing"
    ax.text(0.01, 0.98, note, transform=ax.transAxes, va="top", fontsize=7)
    fg.save(fig, f"Fig-P5-0{num}", [ANA / "main_latency_pairs.csv"],
            caption, n_note)


def fig_ablation(fg):
    cells = read_csv(ANA / "ablation_cells.csv")
    if not cells:
        fg.skip("Fig-P5-07", "ablation cells missing")
        return
    fig, axes = plt.subplots(1, 2, figsize=(7.6, 3.4), sharey=True)
    cell_order = [f"C{i}" for i in range(1, 9)]
    for ax, npv in zip(axes, ("1", "4")):
        rows = [r for r in cells if r["parallel"] == npv]
        vals = [f(next((r["median_tps"] for r in rows if r["cell"] == c), None))
                for c in cell_order]
        colors = [COL["orig"] if c in ("C1", "C3", "C5", "C7") else COL["opt"]
                  for c in cell_order]
        ax.bar(range(8), vals, color=colors, edgecolor="black", linewidth=0.4)
        ax.set_xticks(range(8))
        ax.set_xticklabels([f"{c}\n{t}/{tb}" for c, t, tb in
                            zip(cell_order, (8, 8, 8, 8, 16, 16, 16, 16),
                                (8, 16, 8, 16, 8, 16, 8, 16))], fontsize=6.5)
        ax.set_title(f"parallel = {npv}")
        ax.set_ylim(bottom=0)
        ax.text(0.02, 0.97, "bars = median; n=5", transform=ax.transAxes,
                va="top", fontsize=7)
    axes[0].set_ylabel("Aggregate throughput (tokens/s)")
    fig.suptitle("Fig-P5-07: thread-configuration ablation "
                 "(C1-C4 threads 8, C5-C8 threads 16; blue=ORIG, orange=OPT)")
    fg.save(fig, "Fig-P5-07", [ANA / "ablation_cells.csv"],
            "Thread/pool configuration ablation.", "5 pairs per cell")


def fig_interaction(fg):
    rows = read_csv(ANA / "ablation_hypotheses.csv")
    if not rows or all(f(r.get("median")) is None for r in rows):
        fg.skip("Fig-P5-08", "ablation hypotheses missing")
        return
    tests = [("H4_C1_over_C3", "config gain\nORIG 8/16\nvs 8/8"),
             ("H2_C4_over_C3", "source gain\nOPT vs ORIG\n(8/16)"),
             ("H4_C4_over_C1", "joint gain\nOPT 8/16 vs\nORIG 8/8")]
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 3.4), sharey=True)
    for ax, npv in zip(axes, ("1", "4")):
        vals = []
        for tid, _ in tests:
            r = next((x for x in rows if x["parallel"] == npv and x["test"] == tid), None)
            vals.append(f(r["median"]) if r else np.nan)
        ax.bar(range(3), vals, color=["#55a868", "#dd8452", "#8172b2"],
               edgecolor="black", linewidth=0.4)
        ax.axhline(1.0, color="black", linestyle="--", linewidth=0.8)
        for xi, v in enumerate(vals):
            if v is not None and not np.isnan(v):
                ax.text(xi, v + 0.012, f"x{v:.3f}", ha="center", va="bottom",
                        fontsize=6.5)
        ax.set_xticks(range(3))
        ax.set_xticklabels([t[1] for t in tests], fontsize=6.5)
        ax.set_title(f"parallel = {npv}")
        ax.set_ylim(0, 1.12)
    axes[0].set_ylabel("Median throughput ratio")
    fig.suptitle("Fig-P5-08: source-patch and thread-configuration interaction")
    fg.save(fig, "Fig-P5-08", [ANA / "ablation_hypotheses.csv"],
            "Interaction between source fix and thread configuration.",
            "5 pairs per cell")


def fig_group(fg, group, num, title, ylabel="Median aggregate throughput (tokens/s)"):
    rows = read_csv(ANA / "generalization_summary.csv")
    rows = [r for r in rows if r.get("group") == group]
    if not rows:
        fg.skip(f"Fig-P5-{num:02d}", f"generalization group {group} missing")
        return
    fig, ax = plt.subplots(figsize=(7.4, 3.4))
    x = np.arange(len(rows))
    width = 0.38
    for j, side in enumerate(("orig", "opt")):
        vals = [f(r[f"{side}_median"]) for r in rows]
        ax.bar(x + (j - 0.5) * width, vals, width, color=COL[side],
               label=side.upper(), edgecolor="black", linewidth=0.4)
    labels = [r["condition_id"].replace("d1_", "").replace("d2_", "")
              .replace("d3_", "").replace("d4_", "").replace("d5_", "")
              for r in rows]
    ax.set_xticks(x)
    ax.set_xticklabels(labels, rotation=25, ha="right", fontsize=7)
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.legend(ncol=2)
    top = max([v for side in ("orig_median", "opt_median")
               for v in (f(r[side]) for r in rows) if v is not None] or [1])
    ax.set_ylim(0, top * 1.18)
    ns = sorted({int(float(r["n_pairs"])) for r in rows
                 if f(r.get("n_pairs"))})
    n_note = (f"{ns[0]} pairs per condition" if len(ns) == 1
              else f"n={ns[0]}–{ns[-1]} pairs per condition")
    ax.text(0.01, 0.98, f"bars = median; {n_note}; ratio labels show OPT/ORIG",
            transform=ax.transAxes, va="top", fontsize=7)
    for xi, r in zip(x, rows):
        ratio = f(r["ratio_median"])
        if ratio:
            ax.text(xi, max(f(r["orig_median"]) or 0, f(r["opt_median"]) or 0),
                    f"x{ratio:.2f}", ha="center", va="bottom", fontsize=7)
    fg.save(fig, f"Fig-P5-{num:02d}", [ANA / "generalization_summary.csv"],
            title.split(": ", 1)[-1], n_note)


def fig_quality(fg):
    rows = read_csv(ANA / "quality_summary.csv")
    e1 = [r for r in rows if r["experiment"] == "E1"]
    e4 = [r for r in rows if r["experiment"] == "E4"]
    if not e1:
        fg.skip("Fig-P5-14", "quality summary missing")
        return
    fig, axes = plt.subplots(1, 2, figsize=(7.6, 3.2))
    ax = axes[0]
    labels = [r["item"] for r in e1]
    lens = [int(f(r["orig_len"]) or 0) for r in e1]
    equal = [str(r["orig_vs_opt_equal"]).lower() == "true" for r in e1]
    vals = [l if eq else (int(f(r["orig_vs_opt_first_div"]) or 0))
            for l, eq in zip(lens, equal)]
    ax.bar(range(len(e1)), vals,
           color=["#55a868" if eq else "#c44e52" for eq in equal],
           edgecolor="black", linewidth=0.4)
    ax.set_xticks(range(len(e1)))
    ax.set_xticklabels(labels, rotation=30, ha="right", fontsize=7)
    ax.set_ylabel("Identical prefix length (tokens)")
    ax.set_title("E1 greedy generation: ORIG vs OPT")
    ax.text(0.02, 0.97, "green = entire sequence identical\n(bar = sequence length);\n"
                        "red = first divergence index",
            transform=ax.transAxes, va="top", fontsize=7)
    ax = axes[1]
    if e4:
        conds = []
        for r in e4:
            c = r["item"].rsplit("_", 1)[0]
            if c not in conds:
                conds.append(c)
        x = np.arange(len(conds))
        for j, side in enumerate(("orig", "opt")):
            vals = [f(next((r["ppl"] for r in e4 if r["item"] == f"{c}_{side}"), None))
                    for c in conds]
            ax.bar(x + (j - 0.5) * 0.38, vals, 0.38, color=COL[side],
                   label=side.upper(), edgecolor="black", linewidth=0.4)
        ax.set_xticks(x)
        ax.set_xticklabels(conds, rotation=25, ha="right", fontsize=7)
        ax.set_ylabel("Perplexity (WikiText-2)")
        ax.set_title("E4 PPL (lower is better)")
        ax.legend()
        ax.set_ylim(bottom=0)
    else:
        ax.text(0.5, 0.5, "E4 not available", ha="center", va="center")
        ax.axis("off")
    fig.suptitle("Fig-P5-14: model-quality comparison")
    fg.save(fig, "Fig-P5-14", [ANA / "quality_summary.csv"],
            "Quality: greedy token equality and PPL.",
            "7 prompts, 2 reps; 3 PPL conditions")


def fig_resources(fg):
    rows = read_csv(ANA / "resource_summary.csv")
    if not rows:
        fg.skip("Fig-P5-15", "resource summary missing")
        return
    fig, axes = plt.subplots(1, 2, figsize=(7.8, 3.4))
    ax = axes[0]
    cpu = [r for r in rows if r["scenario_id"].startswith("cpu_")]
    sids = []
    for r in scenario_sort(cpu):
        if r["scenario_id"] not in sids:
            sids.append(r["scenario_id"])
    x = np.arange(len(sids))
    for j, side in enumerate(("orig", "opt")):
        vals = [f(next((r["peak_rss_mib_max"] for r in cpu
                        if r["scenario_id"] == s and r["implementation"] == side), None))
                for s in sids]
        ax.bar(x + (j - 0.5) * 0.38, vals, 0.38, color=COL[side],
               label=side.upper(), edgecolor="black", linewidth=0.4)
    ax.set_xticks(x)
    ax.set_xticklabels([s.replace("cpu_l", "l").replace("_np", " np") for s in sids],
                       rotation=25, ha="right", fontsize=7)
    ax.set_ylabel("Peak RSS (MiB)")
    ax.set_title("CPU workload process memory")
    ax.legend()
    ax.set_ylim(bottom=0)
    ax = axes[1]
    cuda = [r for r in rows if r["scenario_id"].startswith("cuda_")]
    sids = []
    for r in scenario_sort(cuda):
        if r["scenario_id"] not in sids:
            sids.append(r["scenario_id"])
    x = np.arange(len(sids))
    for j, side in enumerate(("orig", "opt")):
        vals = [f(next((r["peak_vram_mib_max"] for r in cuda
                        if r["scenario_id"] == s and r["implementation"] == side), None))
                for s in sids]
        ax.bar(x + (j - 0.5) * 0.38, vals, 0.38, color=COL[side],
               label=side.upper(), edgecolor="black", linewidth=0.4)
    ax.set_xticks(x)
    ax.set_xticklabels([s.replace("cuda_l", "l").replace("_np", " np") for s in sids],
                       rotation=25, ha="right", fontsize=7)
    ax.set_ylabel("Peak VRAM (MiB)")
    ax.set_title("CUDA workload device memory")
    ax.legend()
    ax.set_ylim(bottom=0)
    ns = sorted({int(float(r["n_windows"])) for r in rows
                 if f(r.get("n_windows"))})
    n_note = (f"{ns[0]} windows per side" if len(ns) == 1
              else f"n={ns[0]}–{ns[-1]} windows per side")
    fig.suptitle("Fig-P5-15: RAM/VRAM resource comparison (max across windows)")
    fg.save(fig, "Fig-P5-15", [ANA / "resource_summary.csv"],
            "Peak memory per workload.", n_note)


def fig_stability(fg):
    rows = read_csv(P5 / "stability" / "request_metrics.csv")
    rows = [r for r in rows if r.get("phase") == "sustained"]
    if not rows:
        fg.skip("Fig-P5-16", "stability request metrics missing")
        return
    fig, axes = plt.subplots(1, 2, figsize=(7.8, 3.3), sharey=True)
    for ax, backend in zip(axes, ("cpu", "cuda")):
        for side in ("orig", "opt"):
            sel = [r for r in rows if r["backend"] == backend
                   and r["implementation"] == side]
            sel.sort(key=lambda r: int(float(r["round"])))
            xs = [int(float(r["round"])) for r in sel]
            ys = [f(r["aggregate_output_throughput"]) for r in sel]
            ax.plot(xs, ys, marker="o", markersize=2.5, linewidth=1,
                    color=COL[side], label=side.upper())
        ax.set_xlabel("Consecutive round")
        ax.set_title(f"{backend.upper()} sustained (np=4, 128 tokens/request)")
        ax.set_ylim(bottom=0)
        ax.grid(alpha=0.25, linewidth=0.4)
        ax.legend()
    axes[0].set_ylabel("Aggregate throughput (tokens/s)")
    fig.suptitle("Fig-P5-16: sustained concurrency stability "
                 "(CPU 20 rounds/side, CUDA 5 rounds/side)")
    fg.save(fig, "Fig-P5-16", [P5 / "stability" / "request_metrics.csv"],
            "Per-round throughput during sustained load.",
            "CPU 20 rounds/side; CUDA 5 rounds/side")


def write_paper_results():
    """Compact paper-ready table built only from analysis CSVs."""
    rows = []

    def add(**kw):
        rows.append(kw)

    for b in read_csv(ANA / "main_summary.csv"):
        add(section="main", condition=b["scenario_id"], metric="throughput_ratio",
            value=b.get("ratio_median"), ci_low=b.get("ci95_low"),
            ci_high=b.get("ci95_high"), n=b.get("n_pairs"), unit="ratio",
            source="results/p5/analysis/main_summary.csv", note="OPT/ORIG, paired windows")
        add(section="main", condition=b["scenario_id"], metric="tpot_reduction",
            value=b.get("tpot_reduction_pct_median"), n=b.get("n_pairs"),
            unit="percent", source="results/p5/analysis/main_summary.csv",
            note="median of per-pair reduction")
    for r in read_csv(ANA / "ablation_summary.csv"):
        if r.get("kind") not in ("hypothesis", "interaction"):
            continue
        add(section="ablation", condition=f"np{r['parallel']}:{r['test']}",
            metric="throughput_ratio", value=r.get("median"), n=r.get("n"),
            unit="ratio", source="results/p5/analysis/ablation_summary.csv",
            note="designated cells only")
    for r in read_csv(ANA / "generalization_summary.csv"):
        add(section=f"generalization:{r.get('group')}",
            condition=r["condition_id"], metric="throughput_ratio",
            value=r.get("ratio_median"), ci_low=r.get("ci95_low"),
            ci_high=r.get("ci95_high"), n=r.get("n_pairs"), unit="ratio",
            source="results/p5/analysis/generalization_summary.csv",
            note=f"model={r.get('model')} kv={r.get('kv')} ngl={r.get('ngl')}")
    for r in read_csv(ANA / "quality_summary.csv"):
        if r.get("experiment") == "E4" and r.get("ppl"):
            add(section="quality", condition=r["item"], metric="perplexity",
                value=r.get("ppl"), unit="PPL",
                source="results/p5/analysis/quality_summary.csv",
                note=f"kv_logged={r.get('kv_logged')} fa={r.get('fa_logged')}")
    for r in read_csv(ANA / "stability_summary.csv"):
        add(section="stability", condition=f"{r['backend']}:{r['implementation']}",
            metric="median_throughput", value=r.get("median_tps"),
            n=r.get("rounds"), unit="tokens/s",
            source="results/p5/analysis/stability_summary.csv",
            note=f"cv={r.get('cv')} first5={r.get('first5_median')} "
                 f"last5={r.get('last5_median')}")
    for r in read_csv(ANA / "resource_summary.csv"):
        add(section="resource", condition=f"{r['scenario_id']}:{r['implementation']}",
            metric="peak_vram_mib", value=r.get("peak_vram_mib_max"),
            n=r.get("n_windows"), unit="MiB",
            source="results/p5/analysis/resource_summary.csv", note="max window")
    out = P5 / "summary" / "paper_results.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    fields = ["section", "condition", "metric", "value", "ci_low", "ci_high",
              "n", "unit", "source", "note"]
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print(f"  wrote {out.name} rows={len(rows)}")


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    fg = Fig()
    for backend in ("cpu", "cuda"):
        throughput_by_backend(fg, backend)
    fig_speedup(fg)
    for metric, num in (("tpot", 4), ("e2e", 5), ("ttft", 6)):
        latency_fig(fg, metric, num)
    fig_ablation(fg)
    fig_interaction(fg)
    fig_group(fg, "model", 9, "Fig-P5-09: cross-model generalization (0.6B)")
    fig_group(fg, "quantization", 10, "Fig-P5-10: cross-quantization generalization")
    fig_group(fg, "kv", 11, "Fig-P5-11: KV-cache type sensitivity")
    fig_group(fg, "offload", 12, "Fig-P5-12: GPU offload sensitivity")
    fig_group(fg, "context", 13, "Fig-P5-13: long-context sensitivity (8192, np=2)")
    fig_quality(fg)
    fig_resources(fg)
    fig_stability(fg)
    (FIG / "figure_manifest.json").write_text(
        json.dumps({"generated": __import__("time").strftime("%Y-%m-%dT%H:%M:%S%z"),
                    "figures": fg.manifest}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    write_paper_results()
    print(f"figures={sum(1 for x in fg.manifest if 'png' in x)} "
          f"skipped={sum(1 for x in fg.manifest if x.get('status'))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
