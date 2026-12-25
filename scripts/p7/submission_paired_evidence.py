"""Recompute paired throughput and latency summaries from submission evidence."""

from __future__ import annotations

import csv
import importlib.util
from collections import defaultdict
from pathlib import Path
from statistics import median

from scipy.stats import wilcoxon

ROOT = Path(__file__).resolve().parents[2]
P5 = ROOT / "results/p5/main/window_metrics.csv"
PM1 = ROOT / "results/p6/reproduction/performance/PM1_cpu_1.7b_l512_np4/window_metrics.csv"
P8 = ROOT / "results/p8/PR34649_cpu_l512_np4/window_metrics.csv"
SCENARIO = "cpu_l512_np4"


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def paired_summary(path: Path, scenario: str) -> dict:
    windows = defaultdict(dict)
    for row in read_csv(path):
        if row["scenario_id"] != scenario or row["error"]:
            continue
        if int(row["valid_requests"]) != int(row["total_requests"]):
            continue
        group = windows[int(row["pair_id"])]
        side = row["implementation"]
        if side in group:
            raise ValueError(f"Duplicate window in {scenario}: pair {row['pair_id']}, {side}")
        group[side] = row
    pairs = [(group["orig"], group["opt"]) for _, group in sorted(windows.items())]
    if len(pairs) < 3:
        raise ValueError(f"Expected at least three valid pairs in {path} for {scenario}")
    orig, opt = ([int(row["total_generated_tokens"]) / float(row["window_wall_time_s"])
                  for row in rows] for rows in zip(*pairs))
    ratios = [b / a for a, b in zip(orig, opt)]
    spec = importlib.util.spec_from_file_location("paired_stats", ROOT / "scripts/p5/statistics.py")
    stats = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(stats)
    changes = {}
    for metric in ("ttft", "tpot", "e2e"):
        key = f"mean_{metric}_ms"
        changes[metric] = 100 * median(float(b[key]) / float(a[key]) - 1 for a, b in pairs)
    return {
        "n": len(ratios), "ratio": median(ratios), "ci": stats.bootstrap_median_ci(ratios),
        "p": float(wilcoxon([x - 1 for x in ratios], method="exact").pvalue),
        "positive": sum(x > 1 for x in ratios), "negative": sum(x < 1 for x in ratios),
        "orig_tps": median(orig), "opt_tps": median(opt), "ratios": ratios,
        "latency_change_pct": changes,
        "background_cpu_pct": [median(float(row["bg_cpu_percent"]) for row in rows) for rows in zip(*pairs)],
    }


def build_interval_figure(path: Path, summaries: list[tuple[str, dict]]) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(7.9, 2.7), layout="constrained")
    ax.axvline(1, color="#707780", linestyle="--", linewidth=1)
    for y, (_, s) in enumerate(summaries):
        lo, hi = s["ci"]
        ax.hlines(y, lo, hi, color="#23577d", linewidth=2)
        ax.scatter(s["ratio"], y, color="#23577d", zorder=3)
    ax.set_yticks(range(len(summaries)), [label for label, _ in summaries])
    ax.invert_yaxis()
    ax.set_xlabel("Paired output-throughput ratio (OPT / ORIG), 95% bootstrap CI")
    ax.grid(axis="x", alpha=0.25)
    ax.spines[["top", "right", "left"]].set_visible(False)
    fig.savefig(path, dpi=300)
    plt.close(fig)
