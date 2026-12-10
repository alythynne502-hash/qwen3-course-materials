import csv
import json
import statistics
from pathlib import Path

from p4_common import ROOT

E5 = ROOT / "results" / "p4" / "e5"
PROC = E5 / "processed"


def load_rows():
    path = PROC / "batch_throughput.csv"
    with open(path, encoding="utf-8") as f:
        return [r for r in csv.DictReader(f) if r["suite"] == "c1"]


def agg(rows, cid):
    rs = [r for r in rows if r["config_id"] == cid]
    if not rs:
        return None
    def vals(key):
        return [float(r[key]) for r in rs if r[key] not in ("", "None")]
    def mean(xs):
        return statistics.fmean(xs) if xs else None
    def cv(xs):
        return (statistics.stdev(xs) / statistics.fmean(xs)) if len(xs) > 1 and statistics.fmean(xs) else None
    tps = vals("total_throughput_tps")
    return {
        "config_id": cid,
        "reps": len(rs),
        "total_throughput_tps_mean": mean(tps),
        "total_throughput_tps_std": statistics.stdev(tps) if len(tps) > 1 else 0.0,
        "total_throughput_tps_cv": cv(tps),
        "tpot_ms_mean": mean(vals("mean_tpot_ms")),
        "ttft_ms_mean": mean(vals("mean_ttft_ms")),
        "e2e_ms_mean": mean(vals("mean_e2e_ms")),
        "threads": int(rs[0]["threads"]),
        "threads_batch": int(rs[0]["threads_batch"]),
    }


def main():
    rows = load_rows()
    configs = {}
    for cid in sorted({r["config_id"] for r in rows}):
        configs[cid] = agg(rows, cid)
    x = configs.get("C1_X_t8_tb16_c4_l512")
    y = configs.get("C1_Y_t16_tb8_c4_l512")
    none = configs.get("C1_NONE_t8_c4_l512")
    both = configs.get("C1_BOTH16_c4_l512")
    verdict = {"configs": configs}
    if x and y and none and both:
        tx, ty = x["total_throughput_tps_mean"], y["total_throughput_tps_mean"]
        n8, b16 = none["total_throughput_tps_mean"], both["total_throughput_tps_mean"]
        diff_pct = (ty - tx) / tx * 100.0 if tx else None
        noise = max(x["total_throughput_tps_cv"] or 0.0, y["total_throughput_tps_cv"] or 0.0)
        x_near_16 = abs(tx - b16) < abs(tx - n8)
        x_near_8 = abs(tx - n8) < abs(tx - b16)
        y_near_16 = abs(ty - b16) < abs(ty - n8)
        y_near_8 = abs(ty - n8) < abs(ty - b16)
        if diff_pct is not None and diff_pct > 5.0 and noise < 0.1 and x_near_16 and y_near_8:
            v = "BATCH_POOL_GOVERNS"
        elif diff_pct is not None and diff_pct < -5.0 and noise < 0.1 and x_near_8 and y_near_16:
            v = "DECODE_POOL_GOVERNS"
        else:
            v = "INCONCLUSIVE"
        verdict.update({
            "x_t8_tb16_tps": tx, "y_t16_tb8_tps": ty,
            "none_8_8_tps": n8, "both_16_16_tps": b16,
            "y_gt_x_pct": diff_pct, "max_cv": noise,
            "x_matches_both16": x_near_16, "x_matches_none8": x_near_8,
            "y_matches_both16": y_near_16, "y_matches_none8": y_near_8,
            "verdict": v,
            "rule": "TG follows tb => X(t8,tb16)~BOTH16 and Y(t16,tb8)~NONE(8/8), so Y>X",
        })
    out = PROC / "c1_verdict.json"
    out.write_text(json.dumps(verdict, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({k: verdict[k] for k in ("x_t8_tb16_tps", "y_t16_tb8_tps",
                                              "y_gt_x_pct", "max_cv", "verdict")
                      if k in verdict}, indent=1))
    print("written", out)


if __name__ == "__main__":
    main()
