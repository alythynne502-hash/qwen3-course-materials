import csv
import glob
import json
import math
import statistics
from pathlib import Path

from p4_common import ROOT

P4 = ROOT / "results" / "p4"
E2 = P4 / "e2"
E5 = P4 / "e5"


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def mean(xs):
    xs = [x for x in xs if x is not None]
    return statistics.fmean(xs) if xs else None


def std(xs):
    xs = [x for x in xs if x is not None]
    return statistics.stdev(xs) if len(xs) > 1 else 0.0


def cv(xs):
    m, s = mean(xs), std(xs)
    if m in (None, 0):
        return None
    return s / abs(m)


def pct(xs, p):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    k = (len(xs) - 1) * p / 100.0
    lo, hi = math.floor(k), math.ceil(k)
    return xs[lo] if lo == hi else xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def e2_rows():
    rows = []
    for f in sorted(glob.glob(str(E2 / "raw" / "*_run*.json"))):
        d = load_json(f)
        if not d.get("ok"):
            continue
        rows.append(d)
    return rows


def agg_e2(rows, group_key):
    out = {}
    for r in rows:
        k = r[group_key]
        out.setdefault(k, []).append(r)
    return out


def summarize_e2_group(rs, extra=None):
    def g(field):
        return [r.get(field) for r in rs]

    rec = {
        "reps": len(rs),
        "pp_tps_mean": mean(g("pp_tps")),
        "pp_tps_std": std(g("pp_tps")),
        "pp_tps_cv": cv(g("pp_tps")),
        "tg_tps_mean": mean(g("tg_tps")),
        "tg_tps_std": std(g("tg_tps")),
        "tg_tps_cv": cv(g("tg_tps")),
        "ttft_ms_mean": mean(g("prompt_ms")),
        "ttft_ms_std": std(g("prompt_ms")),
        "tpot_ms_mean": mean(g("tpot_ms")),
        "tpot_ms_std": std(g("tpot_ms")),
        "total_ms_mean": mean([(r.get("prompt_ms") or 0) + (r.get("predicted_ms") or 0) for r in rs]),
        "wall_ms_mean": mean(g("wall_ms")),
        "n_prompt_tokens": rs[0].get("n_prompt_tokens"),
        "n_predicted": rs[0].get("n_predicted"),
    }
    res = [r.get("resource") or {} for r in rs]
    rec.update({
        "cpu_total_mean": mean([x.get("cpu_total_mean") for x in res]),
        "cpu_total_max": max([x.get("cpu_total_max") or 0 for x in res], default=None),
        "cpu_process_max": max([x.get("cpu_process_max") or 0 for x in res], default=None),
        "rss_max_mb": max([x.get("rss_max_mb") or 0 for x in res], default=None),
        "rss_mean_mb": mean([x.get("rss_mean_mb") for x in res]),
        "gpu_util_max": max([x.get("gpu_util_max") or 0 for x in res], default=None),
        "gpu_mem_max_mib": max([x.get("gpu_mem_max_mib") or 0 for x in res], default=None),
        "cpu_freq_mhz_mean": mean([x.get("cpu_freq_mhz_mean") for x in res]),
        "cpu_freq_mhz_max": max([x.get("cpu_freq_mhz_max") or 0 for x in res], default=None),
        "cpu_thermal_zone_c_max": max([x.get("cpu_thermal_zone_c_max") or 0 for x in res], default=None),
        "per_core_max": json.dumps(res[0].get("cpu_per_core_max") if res else None),
    })
    if extra:
        rec.update(extra)
    return rec


def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    keys = []
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def analyze_e2():
    rows = e2_rows()
    if not rows:
        return {"error": "no e2 rows"}
    E2.joinpath("processed").mkdir(parents=True, exist_ok=True)

    groups = agg_e2(rows, "condition_id")
    summary = {}
    for cid, rs in groups.items():
        suite = rs[0]["suite"]
        summary[cid] = summarize_e2_group(rs, {
            "suite": suite,
            "model": Path(rs[0]["model"]).name,
            "prompt_len": rs[0]["prompt_tokens_requested"],
        })

    # thread scaling (A1) and Q8 supplement
    thread_rows = []
    for cid, s in summary.items():
        if s["suite"] not in ("A1", "Q8-A1"):
            continue
        args = groups[cid][0]["server_args"]
        t = None
        for i, a in enumerate(args):
            if a == "-t":
                t = int(args[i + 1])
        if t is None:
            t = 10
        thread_rows.append({
            "condition_id": cid, "suite": s["suite"], "model": s["model"],
            "threads": t, **{k: s[k] for k in (
                "reps", "pp_tps_mean", "pp_tps_std", "pp_tps_cv", "tg_tps_mean",
                "tg_tps_std", "tg_tps_cv", "ttft_ms_mean", "tpot_ms_mean",
                "total_ms_mean", "rss_max_mb", "cpu_total_mean", "cpu_freq_mhz_mean",
                "cpu_thermal_zone_c_max")},
        })
    write_csv(E2 / "processed" / "thread_scaling.csv", thread_rows)

    aff_rows = []
    for cid, s in summary.items():
        if s["suite"] != "A2":
            continue
        d = groups[cid][0]
        args = d["server_args"]
        mask = args[args.index("-C") + 1] if "-C" in args else "default"
        t = int(args[args.index("-t") + 1]) if "-t" in args else "default"
        aff_rows.append({"condition_id": cid, "threads": t, "mask": mask,
                         **{k: s[k] for k in ("pp_tps_mean", "tg_tps_mean", "ttft_ms_mean",
                                              "tpot_ms_mean", "total_ms_mean", "rss_max_mb",
                                              "cpu_total_mean", "cpu_freq_mhz_mean",
                                              "cpu_thermal_zone_c_max", "per_core_max")}})
    write_csv(E2 / "processed" / "affinity_results.csv", aff_rows)

    a3_rows = []
    for cid, s in summary.items():
        if s["suite"] != "A3":
            continue
        args = groups[cid][0]["server_args"]
        tb = int(args[args.index("-tb") + 1])
        t = int(args[args.index("-t") + 1])
        a3_rows.append({"condition_id": cid, "prefill_threads": tb, "decode_threads": t,
                        **{k: s[k] for k in ("pp_tps_mean", "pp_tps_std", "tg_tps_mean",
                                             "tg_tps_std", "ttft_ms_mean", "tpot_ms_mean",
                                             "total_ms_mean", "rss_max_mb", "cpu_total_mean",
                                             "cpu_freq_mhz_mean", "cpu_thermal_zone_c_max")}})
    write_csv(E2 / "processed" / "pp_tg_comparison.csv", a3_rows)

    depth_rows = []
    for cid, s in summary.items():
        if s["suite"] != "A4":
            continue
        depth_rows.append({"condition_id": cid, "depth": s["prompt_len"],
                           **{k: s[k] for k in ("pp_tps_mean", "tg_tps_mean", "ttft_ms_mean",
                                                "tpot_ms_mean", "total_ms_mean", "rss_max_mb",
                                                "cpu_freq_mhz_mean", "cpu_thermal_zone_c_max")}})
    write_csv(E2 / "processed" / "context_length.csv", depth_rows)

    res_rows = []
    for cid, s in summary.items():
        res_rows.append({"condition_id": cid, "suite": s["suite"],
                         **{k: s[k] for k in ("cpu_total_mean", "cpu_total_max", "cpu_process_max",
                                              "rss_max_mb", "rss_mean_mb", "gpu_util_max",
                                              "gpu_mem_max_mib", "cpu_freq_mhz_mean",
                                              "cpu_freq_mhz_max", "cpu_thermal_zone_c_max",
                                              "per_core_max")}})
    write_csv(E2 / "processed" / "resource_metrics.csv", res_rows)

    (E2 / "processed" / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return summary


def analyze_e5():
    files = sorted(glob.glob(str(E5 / "raw" / "*_run*.json")))
    if not files:
        return {"error": "no e5 rows"}
    E5.joinpath("processed").mkdir(parents=True, exist_ok=True)
    round_rows, req_rows, res_rows, fail_rows = [], [], [], []
    for f in files:
        d = load_json(f)
        cfg = d["config"]
        wall = d["wall_s"]
        reqs = d["requests"]
        ok = [r for r in reqs if r.get("ok")]
        total_gen = sum((r.get("n_predicted") or 0) for r in ok)
        sum_tps = sum((r.get("tg_tps") or 0) for r in ok)
        round_rows.append({
            "config_id": cfg["config_id"], "suite": cfg["suite"], "backend": cfg["backend"],
            "concurrency": cfg["np"], "length": cfg["length"], "n_batch": cfg["b"],
            "n_ubatch": cfg["ub"], "threads": cfg["threads"], "threads_batch": cfg["tb"],
            "rep": d["rep"], "ok_requests": len(ok), "failed_requests": len(reqs) - len(ok),
            "total_generated_tokens": total_gen, "round_wall_s": wall,
            "total_throughput_tps": total_gen / wall if wall else None,
            "sum_request_tg_tps": sum_tps,
            "mean_ttft_ms": mean([r.get("prompt_ms") for r in ok]),
            "mean_tpot_ms": mean([r.get("tpot_ms") for r in ok]),
            "mean_e2e_ms": mean([r.get("wall_ms") for r in ok]),
        })
        for r in reqs:
            req_rows.append({
                "config_id": cfg["config_id"], "suite": cfg["suite"], "backend": cfg["backend"],
                "concurrency": cfg["np"], "length": cfg["length"], "n_batch": cfg["b"],
                "n_ubatch": cfg["ub"], "rep": d["rep"], "queue": r.get("queue"),
                "ok": r.get("ok"), "n_prompt_tokens": r.get("n_prompt_tokens"),
                "n_predicted": r.get("n_predicted"), "ttft_ms": r.get("prompt_ms"),
                "tpot_ms": r.get("tpot_ms"), "pp_tps": r.get("pp_tps"),
                "tg_tps": r.get("tg_tps"), "e2e_ms": r.get("wall_ms"),
                "http_status": r.get("http_status"), "error": r.get("error"),
            })
            if not r.get("ok"):
                fail_rows.append(req_rows[-1])
        res = d["resource"]
        res_rows.append({
            "config_id": cfg["config_id"], "backend": cfg["backend"], "concurrency": cfg["np"],
            "length": cfg["length"], "n_batch": cfg["b"], "n_ubatch": cfg["ub"],
            "rep": d["rep"],
            **{k: res.get(k) for k in ("cpu_total_mean", "cpu_total_max", "cpu_process_max",
                                       "rss_max_mb", "gpu_util_mean", "gpu_util_max",
                                       "gpu_mem_max_mib", "gpu_temp_max_c",
                                       "gpu_power_max_w", "cpu_freq_mhz_mean",
                                       "cpu_thermal_zone_c_max")},
        })

    write_csv(E5 / "processed" / "batch_throughput.csv", round_rows)
    write_csv(E5 / "processed" / "request_latency.csv", req_rows)
    write_csv(E5 / "processed" / "resource_metrics.csv", res_rows)
    write_csv(E5 / "processed" / "failures.csv", fail_rows)

    groups = {}
    for r in req_rows:
        groups.setdefault(r["config_id"], []).append(r)
    summary = {}
    for cid, rs in groups.items():
        oks = [r for r in rs if r["ok"]]
        first = rs[0]
        summary[cid] = {
            "backend": first["backend"], "concurrency": first["concurrency"],
            "length": first["length"], "n_batch": first["n_batch"],
            "n_ubatch": first["n_ubatch"],
            "requests": len(rs), "failed": len(rs) - len(oks),
            "ttft_p50_ms": pct([r["ttft_ms"] for r in oks], 50),
            "ttft_p95_ms": pct([r["ttft_ms"] for r in oks], 95),
            "tpot_p50_ms": pct([r["tpot_ms"] for r in oks], 50),
            "tpot_p95_ms": pct([r["tpot_ms"] for r in oks], 95),
            "e2e_p50_ms": pct([r["e2e_ms"] for r in oks], 50),
            "e2e_p95_ms": pct([r["e2e_ms"] for r in oks], 95),
            "tg_tps_mean": mean([r["tg_tps"] for r in oks]),
            "pp_tps_mean": mean([r["pp_tps"] for r in oks]),
            "total_generated_tokens": sum((r["n_predicted"] or 0) for r in oks),
        }
    (E5 / "processed" / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    return summary


def analyze_e7():
    files = sorted(glob.glob(str(P4 / "e7" / "raw" / "*_run*.json")))
    if not files:
        return {"error": "no e7 rows"}
    out = P4 / "e7" / "processed"
    out.mkdir(parents=True, exist_ok=True)
    req_rows, round_rows, res_rows = [], [], []
    for f in files:
        d = load_json(f)
        sc = d["scenario"]
        wall = d["wall_s"]
        reqs = d["requests"]
        ok = [r for r in reqs if r.get("ok")]
        total_gen = sum((r.get("n_predicted") or 0) for r in ok)
        round_rows.append({
            "scenario_id": sc["scenario_id"], "backend": sc["backend"], "np": sc["np"],
            "length": sc["length"], "model_key": sc.get("model_key"),
            "side": d["side"], "rep": d["rep"], "ok_requests": len(ok),
            "failed_requests": len(reqs) - len(ok), "round_wall_s": wall,
            "total_generated_tokens": total_gen,
            "total_throughput_tps": total_gen / wall if wall else None,
            "sum_request_tg_tps": sum((r.get("tg_tps") or 0) for r in ok),
            "mean_ttft_ms": mean([r.get("prompt_ms") for r in ok]),
            "mean_tpot_ms": mean([r.get("tpot_ms") for r in ok]),
            "mean_e2e_ms": mean([r.get("wall_ms") for r in ok]),
        })
        for r in reqs:
            req_rows.append({
                "scenario_id": sc["scenario_id"], "backend": sc["backend"], "np": sc["np"],
                "length": sc["length"], "model_key": sc.get("model_key"),
                "side": d["side"], "rep": d["rep"], "queue": r.get("queue"),
                "ok": r.get("ok"), "ttft_ms": r.get("prompt_ms"), "tpot_ms": r.get("tpot_ms"),
                "pp_tps": r.get("pp_tps"), "tg_tps": r.get("tg_tps"),
                "e2e_ms": r.get("wall_ms"), "n_predicted": r.get("n_predicted"),
                "content_sha1": r.get("content_sha1"),
                "content_chars": r.get("content_chars"),
                "error": r.get("error"),
            })
        res = d["resource"]
        res_rows.append({
            "scenario_id": sc["scenario_id"], "backend": sc["backend"], "np": sc["np"],
            "side": d["side"], "rep": d["rep"],
            **{k: res.get(k) for k in ("cpu_total_mean", "cpu_process_max", "rss_max_mb",
                                       "gpu_util_max", "gpu_mem_max_mib", "gpu_power_max_w",
                                       "cpu_freq_mhz_mean", "cpu_thermal_zone_c_max")},
        })

    write_csv(out / "e7_rounds.csv", round_rows)
    write_csv(out / "e7_requests.csv", req_rows)
    write_csv(out / "e7_resources.csv", res_rows)

    grp = {}
    for r in round_rows:
        grp.setdefault((r["scenario_id"], r["side"]), []).append(r)
    summary = {}
    for (sid, side), rs in grp.items():
        summary[f"{sid}/{side}"] = {
            "reps": len(rs),
            "total_throughput_tps_mean": mean([r["total_throughput_tps"] for r in rs]),
            "total_throughput_tps_std": std([r["total_throughput_tps"] for r in rs]),
            "sum_request_tg_tps_mean": mean([r["sum_request_tg_tps"] for r in rs]),
            "mean_ttft_ms_mean": mean([r["mean_ttft_ms"] for r in rs]),
            "mean_tpot_ms_mean": mean([r["mean_tpot_ms"] for r in rs]),
            "mean_e2e_ms_mean": mean([r["mean_e2e_ms"] for r in rs]),
        }
    for sid in {r["scenario_id"] for r in round_rows}:
        hashes = {}
        for side in ("orig", "opt"):
            hs = {r["content_sha1"] for r in req_rows
                  if r["scenario_id"] == sid and r["side"] == side and r["ok"]}
            hashes[side] = hs
        if hashes.get("orig") is not None and hashes.get("opt") is not None:
            summary[f"{sid}/correctness"] = {
                "orig_distinct_hashes": len(hashes["orig"]),
                "opt_distinct_hashes": len(hashes["opt"]),
                "identical_outputs": hashes["orig"] == hashes["opt"],
            }
    (out / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1),
                                      encoding="utf-8")
    return summary


def main():
    s2 = analyze_e2()
    s5 = analyze_e5()
    s7 = analyze_e7()
    print("e2 conditions:", len(s2) if isinstance(s2, dict) else s2)
    print("e5 configs:", len(s5) if isinstance(s5, dict) else s5)
    print("e7 groups:", len(s7) if isinstance(s7, dict) else s7)


if __name__ == "__main__":
    main()
