"""P7-B1: independent offline recomputation of P5 batch-B ablation.

Reads only results/p5/ablation/ablation_metrics_rerun.csv (80 rows, batch B)
and writes results/p7/reconciliation/*. Never starts a server, never touches
P5 raw or derived files.

Statistical protocol copied from P5-C:
  - effect = within-pair throughput ratio (num / den), summarized by median;
  - 95% CI = bootstrap median CI, n_boot=10000, alpha=0.05, seed=20261210
    (scripts/p5/statistics.py:bootstrap_median_ci);
  - direction count = number of pairs with ratio > 1.
"""
from __future__ import annotations

import csv
import importlib.util
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P5 = ROOT / "results/p5/ablation"
RERUN = P5 / "ablation_metrics_rerun.csv"
HIST = P5 / "summary.json"
OUT = ROOT / "results/p7/reconciliation"


def _load_p5_statistics():
    # scripts/p5/statistics.py shadows the stdlib name, so load it explicitly.
    path = ROOT / "scripts/p5/statistics.py"
    spec = importlib.util.spec_from_file_location("p5_statistics", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


bootstrap_median_ci = _load_p5_statistics().bootstrap_median_ci

CELL_IMPL = {"C1": "orig", "C2": "opt", "C3": "orig", "C4": "opt",
             "C5": "orig", "C6": "opt", "C7": "orig", "C8": "opt"}
CELL_THREADS = {"C1": (8, 8), "C2": (8, 8), "C3": (8, 16), "C4": (8, 16),
                "C5": (16, 8), "C6": (16, 8), "C7": (16, 16), "C8": (16, 16)}

TESTS = [
    ("H1_C2_over_C1", ("C2", "opt"), ("C1", "orig")),
    ("H1_C8_over_C7", ("C8", "opt"), ("C7", "orig")),
    ("H2_C4_over_C3", ("C4", "opt"), ("C3", "orig")),
    ("H3_C6_over_C5", ("C6", "opt"), ("C5", "orig")),
    ("H4_C1_over_C3", ("C1", "orig"), ("C3", "orig")),
    ("H4_C4_over_C1", ("C4", "opt"), ("C1", "orig")),
    ("H4_C4_over_C7", ("C4", "opt"), ("C7", "orig")),
    ("OPT_config_C4_over_C2", ("C4", "opt"), ("C2", "opt")),
    ("ORIG_config_C3_over_C1", ("C3", "orig"), ("C1", "orig")),
]

# Historical CI bounds quoted in reports/p5/P5_C_ABLATION.md section 3.2.
HIST_CI = {
    (1, "H1_C2_over_C1"): (0.612, 1.075),
    (1, "H1_C8_over_C7"): (0.961, 1.238),
    (1, "H2_C4_over_C3"): (0.958, 1.015),
    (1, "H3_C6_over_C5"): (0.883, 1.208),
    (1, "H4_C1_over_C3"): (0.902, 1.052),
    (1, "H4_C4_over_C1"): (0.937, 1.103),
    (1, "H4_C4_over_C7"): (0.883, 1.253),
    (4, "H1_C2_over_C1"): (0.872, 1.054),
    (4, "H1_C8_over_C7"): (0.975, 1.084),
    (4, "H2_C4_over_C3"): (0.791, 1.132),
    (4, "H3_C6_over_C5"): (0.794, 1.174),
    (4, "H4_C1_over_C3"): (0.919, 0.995),
    (4, "H4_C4_over_C1"): (0.825, 1.138),
    (4, "H4_C4_over_C7"): (0.710, 1.072),
}


def read_rows(path):
    rows = list(csv.DictReader(open(path, encoding="utf-8")))
    for r in rows:
        r["parallel"] = int(r["parallel"])
        r["pair_id"] = int(r["pair_id"])
        for k in ("aggregate_output_throughput", "mean_tpot_ms", "mean_e2e_ms"):
            r[k] = float(r[k]) if r[k] not in ("", None) else None
    return rows


def validate(rows):
    assert len(rows) == 80, f"expected 80 rows, got {len(rows)}"
    seen = set()
    by_cell = {}
    for r in rows:
        key = (r["cell"], r["parallel"], r["pair_id"])
        assert key not in seen, f"duplicate {key}"
        seen.add(key)
        assert r["implementation"] == CELL_IMPL[r["cell"]], r
        assert (int(r["threads"]), int(r["threads_batch"])) == CELL_THREADS[r["cell"]], r
        assert r["error"] in ("", None), r
        assert int(r["valid_requests"]) == int(r["total_requests"]), r
        assert r["aggregate_output_throughput"] and r["aggregate_output_throughput"] > 0, r
        by_cell.setdefault((r["cell"], r["parallel"]), []).append(r["pair_id"])
    assert len(by_cell) == 16, f"expected 16 cells, got {len(by_cell)}"
    for key, pairs in by_cell.items():
        assert sorted(pairs) == [0, 1, 2, 3, 4], (key, pairs)
    return by_cell


def pair_map(rows, np_):
    by = {}
    for r in rows:
        if r["parallel"] != np_:
            continue
        by.setdefault(r["pair_id"], {})[(r["cell"], r["implementation"])] = r
    return by


def ratios(rows, np_, num_key, den_key, field="aggregate_output_throughput"):
    by = pair_map(rows, np_)
    out = []
    for pair in sorted(by):
        a = by[pair].get(num_key)
        b = by[pair].get(den_key)
        if a and b and a[field] and b[field]:
            out.append(a[field] / b[field])
    return out


def summarize(xs):
    s = sorted(xs)
    n = len(s)
    med = statistics.median(s)
    mean = statistics.mean(s)
    sd = statistics.stdev(s) if n > 1 else 0.0
    q1 = s[int(0.25 * (n - 1))]
    q3 = s[int(0.75 * (n - 1))]
    return {
        "n": n, "median": med, "mean": mean, "sd": sd, "iqr": q3 - q1,
        "min": s[0], "max": s[-1],
        "positive": sum(1 for x in s if x > 1),
        "negative": sum(1 for x in s if x < 1),
        "ci_low": None, "ci_high": None,
    }


def boot(xs):
    ci = bootstrap_median_ci(xs, n_boot=10000, alpha=0.05, seed=20261210)
    return (ci[0], ci[1]) if ci else (None, None)


def build(rows):
    out = []
    for np_ in (1, 4):
        for name, num_key, den_key in TESTS:
            xs = ratios(rows, np_, num_key, den_key)
            st = summarize(xs)
            lo, hi = boot(xs)
            tpot = ratios(rows, np_, num_key, den_key, "mean_tpot_ms")
            e2e = ratios(rows, np_, num_key, den_key, "mean_e2e_ms")
            out.append({
                "parallel": np_, "test": name,
                "numerator": f"{num_key[0]}:{num_key[1]}",
                "denominator": f"{den_key[0]}:{den_key[1]}",
                "n": st["n"], "median": st["median"], "mean": st["mean"],
                "sd": st["sd"], "iqr": st["iqr"], "min": st["min"],
                "max": st["max"], "positive": st["positive"],
                "negative": st["negative"],
                "ci_low": lo, "ci_high": hi,
                "median_tpot_change_pct": (statistics.median(tpot) - 1) * 100
                if tpot else None,
                "median_e2e_change_pct": (statistics.median(e2e) - 1) * 100
                if e2e else None,
            })
        # interaction ratio, historical protocol: median(OPT cfg) / median(ORIG cfg)
        opt_cfg = summarize(ratios(rows, np_, ("C4", "opt"), ("C2", "opt")))
        orig_cfg = summarize(ratios(rows, np_, ("C3", "orig"), ("C1", "orig")))
        pair_int = []
        by = pair_map(rows, np_)
        for pair in sorted(by):
            d = by[pair]
            a, b = d.get(("C4", "opt")), d.get(("C2", "opt"))
            c, e = d.get(("C3", "orig")), d.get(("C1", "orig"))
            if all(x and x["aggregate_output_throughput"] for x in (a, b, c, e)):
                pair_int.append(
                    (a["aggregate_output_throughput"] / b["aggregate_output_throughput"]) /
                    (c["aggregate_output_throughput"] / e["aggregate_output_throughput"]))
        st = summarize(pair_int)
        lo, hi = boot(pair_int)
        out.append({
            "parallel": np_, "test": "interaction_ratio",
            "numerator": "OPT(C4/C2)", "denominator": "ORIG(C3/C1)",
            "n": st["n"],
            "median": opt_cfg["median"] / orig_cfg["median"],
            "mean": None, "sd": None, "iqr": None, "min": None, "max": None,
            "positive": st["positive"], "negative": st["negative"],
            "ci_low": None, "ci_high": None,
            "median_tpot_change_pct": None, "median_e2e_change_pct": None,
            "note": f"pairwise median={st['median']:.6f}",
            "pairwise_ci_low": lo, "pairwise_ci_high": hi,
        })
    return out


def compare(recomputed):
    hist = json.loads(HIST.read_text(encoding="utf-8"))
    hist_hyp = hist["hypotheses"]
    hist_int = {b["parallel"]: b for b in hist["interaction"]}
    out = []
    for r in recomputed:
        np_ = r["parallel"]
        if r["test"] == "interaction_ratio":
            hm = hist_int[np_]["interaction_ratio"]
            hpos = None
            hlo = hhi = None
            src = "results/p5/ablation/summary.json"
        else:
            h = hist_hyp.get(f"np{np_}", {}).get(r["test"])
            if h is None:
                hm = None
                hpos = None
                hlo = hhi = None
                src = "no historical row; recomputed only"
            else:
                hm = h["median"]
                hpos = h["positive"]
                hlo, hhi = HIST_CI.get((np_, r["test"]), (None, None))
                src = "summary.json (median/positive) + P5_C_ABLATION.md §3.2 (CI)"
        rm = r["median"]
        out.append({
            "parallel": np_, "test": r["test"],
            "recomputed_median": rm, "historical_median": hm,
            "abs_diff": abs(rm - hm) if rm is not None and hm is not None else None,
            "recomputed_ci_low": r["ci_low"],
            "recomputed_ci_high": r["ci_high"],
            "historical_ci_low": hlo, "historical_ci_high": hhi,
            "recomputed_positive": r["positive"],
            "historical_positive": hpos,
            "match": (abs(rm - hm) < 1e-9 if rm is not None and hm is not None
                      else None),
            "historical_source": src,
        })
    return out


def write_csv(path, rows, fields):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rows = read_rows(RERUN)
    validate(rows)
    rec = build(rows)
    comp = compare(rec)
    fields = ["parallel", "test", "numerator", "denominator", "n", "median",
              "mean", "sd", "iqr", "min", "max", "positive", "negative",
              "ci_low", "ci_high", "median_tpot_change_pct",
              "median_e2e_change_pct", "note", "pairwise_ci_low",
              "pairwise_ci_high"]
    write_csv(OUT / "p5_ablation_recomputed.csv", rec, fields)
    write_csv(OUT / "p5_ablation_comparison.csv", comp, list(comp[0].keys()))
    mismatches = [c for c in comp if c["match"] is False]
    print(f"rows={len(rows)} cells=16 tests={len(rec)} "
          f"point_mismatches={len(mismatches)}")
    for c in comp:
        hm = ("NA" if c["historical_median"] is None
              else f"{c['historical_median']:.7f}")
        print(f"np{c['parallel']:>1} {c['test']:<22} "
              f"recomputed={c['recomputed_median']:.7f} "
              f"historical={hm} match={c['match']}")
    return 1 if mismatches else 0


if __name__ == "__main__":
    raise SystemExit(main())
