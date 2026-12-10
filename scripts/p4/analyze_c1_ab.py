import json
import statistics
import sys
from pathlib import Path

from p4_common import ROOT

E5 = ROOT / "results" / "p4" / "e5"
RAW = E5 / "c1_ab" / "raw"
OUT = E5 / "c1_ab" / "summary.json"

CONFIGS = ("X", "Y", "N", "Z")


def load():
    blocks = []
    for f in sorted(RAW.glob("*.json")):
        if f.name == "run_manifest.json":
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        if d["phase"] != "run":
            continue
        oks = [r for r in d["requests"] if r.get("ok")]
        if len(oks) != len(d["requests"]):
            d["ok_all"] = False
        gen = sum((r.get("n_predicted") or 0) for r in oks)
        d["total_tps"] = gen / d["wall_s"] if d["wall_s"] else None
        d["tg_mean"] = statistics.fmean([r["tg_tps"] for r in oks]) if oks else None
        d["pp_mean"] = statistics.fmean([r["pp_tps"] for r in oks]) if oks else None
        d["tpot_mean"] = statistics.fmean([r["tpot_ms"] for r in oks]) if oks else None
        d["bg_cpu"] = (d.get("resource") or {}).get("background", {}).get("cpu_total_percent")
        blocks.append(d)
    return blocks


def mean(xs):
    xs = [x for x in xs if x is not None]
    return statistics.fmean(xs) if xs else None


def cv(xs):
    xs = [x for x in xs if x is not None]
    if len(xs) < 2:
        return None
    m = statistics.fmean(xs)
    return statistics.stdev(xs) / m if m else None


def agg(xs):
    return {"n": len(xs), "mean": mean(xs), "cv": cv(xs),
            "min": min(xs) if xs else None, "max": max(xs) if xs else None}


def main():
    blocks = load()
    if not blocks:
        print("no c1_ab run rows")
        return 1
    by_cfg = {c: [b for b in blocks if b["config"] == c] for c in CONFIGS}
    cycles = sorted({b["cycle"] for b in blocks})

    tg = {c: [b["tg_mean"] for b in by_cfg[c]] for c in CONFIGS}
    tot = {c: [b["total_tps"] for b in by_cfg[c]] for c in CONFIGS}
    cyc_tg = {}
    for c in CONFIGS:
        cyc_tg[c] = {}
        for cy in cycles:
            vals = [b["tg_mean"] for b in by_cfg[c] if b["cycle"] == cy]
            cyc_tg[c][cy] = mean(vals)

    summary = {
        "blocks": {c: len(by_cfg[c]) for c in CONFIGS},
        "tg": {c: agg(tg[c]) for c in CONFIGS},
        "total_tps": {c: agg(tot[c]) for c in CONFIGS},
        "pp": {c: agg([b["pp_mean"] for b in by_cfg[c]]) for c in CONFIGS},
        "cycles_tg": cyc_tg,
        "bg_cpu": {c: agg([b["bg_cpu"] for b in by_cfg[c]]) for c in CONFIGS},
    }

    def rel(a, b):
        if a is None or b in (None, 0):
            return None
        return (a - b) / b

    x, y, n, z = (summary["tg"][c]["mean"] for c in CONFIGS)
    pair = {
        "X_minus_Z": rel(x, z), "Y_minus_N": rel(y, n),
        "X_minus_N": rel(x, n), "Y_minus_Z": rel(y, z),
        "X_minus_Y": rel(x, y),
    }
    # per-cycle anchor matching
    match_h1 = 0
    match_h0 = 0
    for cy in cycles:
        vx, vy, vn, vz = (cyc_tg[c][cy] for c in CONFIGS)
        if None in (vx, vy, vn, vz):
            continue
        if abs(rel(vx, vz)) <= abs(rel(vx, vn)) and abs(rel(vy, vn)) <= abs(rel(vy, vz)):
            match_h1 += 1
        if abs(rel(vx, vn)) <= abs(rel(vx, vz)) and abs(rel(vy, vz)) <= abs(rel(vy, vn)):
            match_h0 += 1
    n_cycles = len([c for c in cycles if cyc_tg["X"].get(c) is not None])
    separation = abs(rel(x, y)) or 0.0
    if n_cycles >= 2 and separation >= 0.05:
        if match_h1 == n_cycles and match_h1 > match_h0:
            verdict = "BATCH_POOL_GOVERNS"
        elif match_h0 == n_cycles and match_h0 > match_h1:
            verdict = "DECODE_POOL_GOVERNS"
        else:
            verdict = "INCONCLUSIVE"
    else:
        verdict = "INCONCLUSIVE"
    summary.update({
        "paired_rel": pair,
        "cycle_matches": {"h1": match_h1, "h0": match_h0, "cycles": n_cycles},
        "x_vs_y_separation": separation,
        "verdict": verdict,
        "rule": ("decode TG follows -tb => X(t8,tb16) matches Z(16/16), "
                 "Y(t16,tb8) matches N(8/8); follows -t => reverse. "
                 "Requires |X-Y|>=5% and per-cycle consistency."),
    })
    OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"blocks: {summary['blocks']}")
    for c in CONFIGS:
        t = summary["tg"][c]
        print(f"  {c}: tg {t['mean']:.2f} (cv {t['cv']:.3f}, n={t['n']})  "
              f"total {summary['total_tps'][c]['mean']:.2f}  pp {summary['pp'][c]['mean']:.1f}  "
              f"bgcpu {summary['bg_cpu'][c]['mean']:.1f}")
    print("  cycles(tg):", {c: {k: round(v, 2) if v else None for k, v in cyc_tg[c].items()}
                            for c in CONFIGS})
    print("  paired rel:", {k: round(v, 4) if v is not None else None for k, v in pair.items()})
    print("  matches:", summary["cycle_matches"], "separation:",
          round(separation, 4), "verdict:", verdict)
    print("written", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
