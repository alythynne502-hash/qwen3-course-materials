"""Trace key defense numbers back to real P3/P5/P6 CSV assets."""

from __future__ import annotations

import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
P5 = ROOT / "results" / "p5" / "analysis" / "main_summary.csv"
P6 = ROOT / "results" / "p6" / "reproduction" / "derived" / "p6_performance_summary.csv"
W = ROOT / "results" / "p3" / "analysis" / "weight_summary.csv"

checks = 0


def ok(cond: bool, label: str):
    global checks
    checks += 1
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}")
    if not cond:
        raise SystemExit(1)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def main() -> None:
    print("P7 experiment evidence trace")
    print(f"repo: {ROOT}")

    print("\n[1] P5 main condition: cpu_l512_np4")
    p5 = [r for r in read_csv(P5) if r["scenario_id"] == "cpu_l512_np4"]
    ok(len(p5) == 1, "P5 main condition row found")
    r = p5[0]
    ratio = float(r["ratio_median"])
    ci_low = float(r["ci95_low"])
    ci_high = float(r["ci95_high"])
    print(f"  orig median={float(r['orig_median']):.4f} t/s")
    print(f"  opt  median={float(r['opt_median']):.4f} t/s")
    print(f"  paired ratio median={ratio:.7f}  CI=[{ci_low:.7f}, {ci_high:.7f}]")
    print(f"  pairs={r['n_pairs']}  positive={r['pairs_positive']}  negative={r['pairs_negative']}")
    print(f"  Wilcoxon p={float(r['wilcoxon_p']):.9f}  throughput gain={float(r['throughput_gain_pct_median']):.2f}%")
    print(f"  TPOT reduction={float(r['tpot_reduction_pct_median']):.2f}%  E2E reduction={float(r['e2e_reduction_pct_median']):.2f}%")
    ok(abs(ratio - 1.0417467875535897) < 1e-12, "ratio matches 1.0417467875535897")
    ok(int(r["n_pairs"]) == 10 and int(r["pairs_positive"]) == 10, "10 pairs, all positive")
    ok(ci_low > 1.0, "P5 CI lower bound > 1")

    print("\n[2] P6 independent reproduction: PM1/PM2/PM3")
    p6 = {row["scenario_id"]: row for row in read_csv(P6)}
    for key in ("PM1_cpu_1.7b_l512_np4", "PM2_cpu_1.7b_l512_np1", "PM3_cuda_1.7b_l512_np4"):
        row = p6[key]
        n = int(row["n_pairs"])
        print(f"  {key}: ratio={float(row['ratio_median']):.7f}  n={n}"
              + (f"  CI=[{float(row['ci95_low']):.7f}, {float(row['ci95_high']):.7f}]"
                 if row["ci95_low"] else "  CI=NA"))
    pm1 = p6["PM1_cpu_1.7b_l512_np4"]
    ok(int(pm1["n_pairs"]) == 3, "PM1 has n=3")
    ok(float(pm1["ci95_low"]) < 1.0 < float(pm1["ci95_high"]), "PM1 CI crosses 1")
    ok(not p6["PM2_cpu_1.7b_l512_np1"]["ci95_low"], "PM2 has no CI")
    ok(not p6["PM3_cuda_1.7b_l512_np4"]["ci95_low"], "PM3 has no CI")

    print("\n[3] P3 weight quantization: Q4_K_M vs F16, 1.7B, tg128, n=3")
    rows = [row for row in read_csv(W) if row["model_id"] == "qwen3-1.7b"
            and row["workload"] == "tg128_d0" and row["quantization"] in ("F16", "Q4_K_M")]
    med = {(row["quantization"], row["backend"]): float(row["median"]) for row in rows}
    cpu_gain = med[("Q4_K_M", "cpu")] / med[("F16", "cpu")]
    cuda_gain = med[("Q4_K_M", "cuda_ngl99")] / med[("F16", "cuda_ngl99")]
    print(f"  CPU  F16={med[('F16', 'cpu')]:.4f} -> Q4={med[('Q4_K_M', 'cpu')]:.4f} t/s  ratio={cpu_gain:.4f}")
    print(f"  CUDA F16={med[('F16', 'cuda_ngl99')]:.4f} -> Q4={med[('Q4_K_M', 'cuda_ngl99')]:.4f} t/s  ratio={cuda_gain:.4f}")
    ok(abs(cpu_gain - 2.6559) < 0.001, "CPU Q4/F16 ratio matches ~2.66x")
    ok(abs(cuda_gain - 2.4400) < 0.001, "CUDA Q4/F16 ratio matches ~2.44x")

    print("\n[4] P5/P6 pooling guard")
    print("  P5 and P6 use different baselines/artifacts; this demo does not pool them.")
    ok(p5[0]["scenario_id"] != pm1["scenario_id"], "scenario ids differ (sanity)")

    print(f"\nevidence trace: PASS ({checks} checks)")


if __name__ == "__main__":
    main()
