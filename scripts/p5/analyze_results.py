"""P5-G aggregation: paired summaries, evidence grading, execution accounting.

Reads only recorded artifacts under results/p5; computes within-pair ratios and
never pools tokens across windows.  Outputs derived CSVs/JSON under
results/p5/analysis.
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

from statistics import (bootstrap_median_ci, signed_rank_effect, summarize,
                        wilcoxon_p)

P5 = Path(__file__).resolve().parents[2] / "results" / "p5"
OUT = P5 / "analysis"


def read_csv(path):
    p = Path(path)
    if not p.exists():
        return []
    return list(csv.DictReader(open(p, encoding="utf-8")))


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def pair_windows(rows, group_keys, value="aggregate_output_throughput"):
    """Return {(group tuple, pair_id): {"orig": x, "opt": y}}."""
    out = {}
    for r in rows:
        g = tuple(r.get(k) for k in group_keys)
        pid = r.get("pair_id")
        side = r.get("implementation")
        if side not in ("orig", "opt"):
            continue
        err = r.get("error")
        valid = num(r.get("valid_requests"))
        total = num(r.get("total_requests"))
        if err not in (None, "", "None") or valid is None or valid <= 0:
            continue
        if total is not None and valid < total:
            continue
        v = num(r.get(value))
        if v is None:
            continue
        out.setdefault(g, {}).setdefault(pid, {})[side] = v
    return out


def paired_rows(rows, group_keys, metric="aggregate_output_throughput",
                latency=False):
    grouped = pair_windows(rows, group_keys, metric)
    out = []
    for g, pairs in sorted(grouped.items(), key=lambda kv: str(kv[0])):
        for pid, d in sorted(pairs.items()):
            if "orig" not in d or "opt" not in d:
                continue
            o, p = d["orig"], d["opt"]
            ratio = (p / o) if o else None
            out.append({**dict(zip(group_keys, g)), "pair_id": pid,
                        "orig": o, "opt": p, "ratio_opt_over_orig": ratio,
                        "change_pct": (ratio - 1) * 100 if ratio else None})
    return out


def write_csv(path, rows, fields=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    fields = fields or list(rows[0].keys())
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def block_from_rows(rows, group_keys, metric, *, archived_upper_middle=False):
    """Group paired_rows by condition, then run paired statistics (OPT/ORIG)."""
    groups = {}
    for r in rows:
        key = tuple(r[k] for k in group_keys)
        groups.setdefault(key, []).append(r)
    out = []
    for key, pairs in sorted(groups.items(), key=lambda kv: str(kv[0])):
        ratios = [r["ratio_opt_over_orig"] for r in pairs
                  if r.get("ratio_opt_over_orig") is not None]
        st = summarize(ratios)
        ci = bootstrap_median_ci(ratios, archived_upper_middle=archived_upper_middle) or [None, None]
        diffs = [x - 1.0 for x in ratios]
        out.append({**dict(zip(group_keys, key)),
                    "orig_median": summarize([p["orig"] for p in pairs]).get("median"),
                    "opt_median": summarize([p["opt"] for p in pairs]).get("median"),
                    "ratio_median": st.get("median"),
                    "ratio_mean": st.get("mean"),
                    "ratio_sd": st.get("sd"),
                    "ratio_iqr": st.get("iqr"),
                    "ratio_cv": st.get("cv"),
                    "ratio_min": st.get("min"),
                    "ratio_max": st.get("max"),
                    "ci95_low": ci[0], "ci95_high": ci[1],
                    "n_pairs": len(ratios),
                    "pairs_positive": sum(1 for x in ratios if x > 1),
                    "pairs_negative": sum(1 for x in ratios if x < 1),
                    "wilcoxon_p": wilcoxon_p(diffs),
                    "rank_biserial": signed_rank_effect(diffs)})
    return out


def latency_rows(main):
    out = []
    for metric, name in (("mean_tpot_ms", "tpot"),
                         ("mean_e2e_ms", "e2e"),
                         ("mean_ttft_ms", "ttft")):
        prs = paired_rows(main, ["scenario_id"], metric)
        for r in prs:
            r["latency_metric"] = name
            r["reduction_pct"] = ((1 - r["opt"] / r["orig"]) * 100
                                  if r["orig"] else None)
        out += prs
    return out


def main_summary(main, *, archived_upper_middle=False):
    tps = paired_rows(main, ["scenario_id"])
    blk = block_from_rows(tps, ["scenario_id"], "aggregate_output_throughput",
                          archived_upper_middle=archived_upper_middle)
    lat = latency_rows(main)
    for b in blk:
        for name in ("tpot", "e2e", "ttft"):
            vals = [r["reduction_pct"] for r in lat
                    if r["scenario_id"] == b["scenario_id"]
                    and r["latency_metric"] == name and r["reduction_pct"] is not None]
            b[f"{name}_reduction_pct_median"] = summarize(vals).get("median")
        b["throughput_gain_pct_median"] = ((b["ratio_median"] or 1) - 1) * 100
    return tps, blk


CELL_SIDE = {"C1": "orig", "C2": "opt", "C3": "orig", "C4": "opt",
             "C5": "orig", "C6": "opt", "C7": "orig", "C8": "opt"}


def ablation_rows():
    """Designated-side rows, with rerun cells replacing contended windows."""
    rows = read_csv(P5 / "ablation" / "ablation_metrics.csv")
    rp = P5 / "ablation" / "ablation_metrics_rerun.csv"
    if rp.exists():
        rr = read_csv(rp)
        cells = {(r["cell"], r["parallel"]) for r in rr}
        rows = [r for r in rows if (r["cell"], r["parallel"]) not in cells]
        rows += rr
    return [r for r in rows if CELL_SIDE.get(r["cell"]) == r.get("implementation")]


def ablation_summary():
    rows = ablation_rows()
    cells = []
    grouped = {}
    for r in rows:
        if r.get("error") not in (None, "", "None"):
            continue
        v = num(r.get("aggregate_output_throughput"))
        if v is None:
            continue
        key = (r["cell"], r["implementation"], int(float(r["parallel"])))
        grouped.setdefault(key, []).append(v)
    for (cell, impl, np_), xs in sorted(grouped.items()):
        st = summarize(xs)
        cells.append({"cell": cell, "implementation": impl, "parallel": np_,
                      "n": st["n"], "median_tps": st.get("median"),
                      "mean_tps": st.get("mean"), "cv": st.get("cv")})
    hyps = []
    by_pair = {}
    for r in rows:
        v = num(r.get("aggregate_output_throughput"))
        if v is None or r.get("error") not in (None, "", "None"):
            continue
        by_pair.setdefault((r["parallel"], r["pair_id"]), {})[
            (r["cell"], r["implementation"])] = v

    def rat(num_key, den_key, np_):
        out = []
        for (nps, pid), d in by_pair.items():
            if int(float(nps)) != np_:
                continue
            a, b = d.get(num_key), d.get(den_key)
            if a and b:
                out.append(a / b)
        return out

    tests = [("H1_C2_over_C1", ("C2", "opt"), ("C1", "orig")),
             ("H1_C8_over_C7", ("C8", "opt"), ("C7", "orig")),
             ("H2_C4_over_C3", ("C4", "opt"), ("C3", "orig")),
             ("H3_C6_over_C5", ("C6", "opt"), ("C5", "orig")),
             ("H4_C1_over_C3", ("C1", "orig"), ("C3", "orig")),
             ("H4_C4_over_C1", ("C4", "opt"), ("C1", "orig")),
             ("H4_C4_over_C7", ("C4", "opt"), ("C7", "orig")),
             ("interaction_opt_config", ("C4", "opt"), ("C2", "opt"))]
    for np_ in (1, 4):
        for name, a, b in tests:
            xs = rat(a, b, np_)
            st = summarize(xs)
            hyps.append({"parallel": np_, "test": name, "n": st.get("n"),
                         "median": st.get("median"), "mean": st.get("mean"),
                         "sd": st.get("sd"), "iqr": st.get("iqr"),
                         "cv": st.get("cv"), "min": st.get("min"),
                         "max": st.get("max"),
                         "positive": sum(1 for x in xs if x > 1)})
    return cells, hyps


def generalization_summary():
    base = P5 / "generalization"
    out = []
    for gdir in sorted(p for p in base.iterdir() if p.is_dir()) if base.exists() else []:
        rows = read_csv(gdir / "window_metrics.csv")
        rows = [r for r in rows if r.get("condition_id")]
        if not rows:
            continue
        prs = paired_rows(rows, ["condition_id"])
        blk = block_from_rows(prs, ["condition_id"], "aggregate_output_throughput")
        meta = {r["condition_id"]: r for r in rows}
        for b in blk:
            m = meta.get(b["condition_id"], {})
            b["group"] = gdir.name
            b["source"] = m.get("source")
            b["model"] = m.get("model")
            b["quantization"] = m.get("quantization")
            b["kv"] = f"{m.get('kv_type_k')}/{m.get('kv_type_v')}"
            b["ngl"] = m.get("ngl")
            b["input_length"] = m.get("input_length")
            b["parallel"] = m.get("parallel")
            out.append(b)
    return out


def stability_summary():
    rows = read_csv(P5 / "stability" / "request_metrics.csv")
    out = []
    groups = {}
    for r in rows:
        if r.get("phase") != "sustained":
            continue
        v = num(r.get("aggregate_output_throughput"))
        if v is None:
            continue
        groups.setdefault((r["backend"], r["implementation"]), []).append({
            "round": int(float(r["round"])), "tps": v,
            "ttft": num(r.get("mean_ttft_ms")), "tpot": num(r.get("mean_tpot_ms")),
            "e2e": num(r.get("mean_e2e_ms")), "rss": num(r.get("rss_max_mb")),
            "gpu_mem": num(r.get("gpu_mem_max_mib")),
        })
    for (backend, side), xs in sorted(groups.items()):
        tv = [x["tps"] for x in xs]
        st = summarize(tv)
        first = [x["tps"] for x in xs if x["round"] < 5]
        last = [x["tps"] for x in xs if x["round"] >= len(xs) - 5]
        out.append({"backend": backend, "implementation": side,
                    "rounds": len(xs), "median_tps": st.get("median"),
                    "mean_tps": st.get("mean"), "sd": st.get("sd"),
                    "cv": st.get("cv"), "min": st.get("min"),
                    "max": st.get("max"),
                    "first5_median": summarize(first).get("median"),
                    "last5_median": summarize(last).get("median"),
                    "ttft_median": summarize([x["ttft"] for x in xs if x["ttft"] is not None]).get("median"),
                    "tpot_median": summarize([x["tpot"] for x in xs if x["tpot"] is not None]).get("median"),
                    "rss_max": max((x["rss"] for x in xs if x["rss"] is not None), default=None),
                    "gpu_mem_max": max((x["gpu_mem"] for x in xs if x["gpu_mem"] is not None), default=None)})
    dyn = None
    sp = P5 / "stability" / "raw" / "dynamic.json"
    if sp.exists():
        dyn = json.loads(sp.read_text(encoding="utf-8"))
    return out, dyn


def quality_summary():
    base = P5 / "quality"
    rows = []
    gen = base / "generation" / "comparisons.json"
    if gen.exists():
        comp = json.loads(gen.read_text(encoding="utf-8"))
        for pid, c in comp.items():
            rows.append({
                "experiment": "E1", "item": pid,
                "orig_self_equal": c["orig_self"]["equal_tokens"],
                "opt_self_equal": c["opt_self"]["equal_tokens"],
                "orig_vs_opt_equal": c["orig_vs_opt"]["equal_tokens"],
                "orig_vs_opt_first_div": c["orig_vs_opt"]["first_divergence"],
                "orig_len": c["lengths"]["orig"][0],
                "opt_len": c["lengths"]["opt"][0],
            })
    con = base / "concurrent" / "comparisons.json"
    if con.exists():
        d = json.loads(con.read_text(encoding="utf-8"))
        for c in d.get("comparisons", []):
            rows.append({
                "experiment": "E2", "item": f"queue{c['queue']}",
                "orig_self_equal": f"{c['orig_within_equal']}/"
                                   f"{len(c['orig_within_first_div'])}",
                "orig_vs_opt_equal": f"{c['orig_vs_opt_equal']}/"
                                     f"{len(c['orig_vs_opt_first_div'])}",
                "orig_vs_opt_first_div": c["orig_vs_opt_first_div"],
                "orig_len": c["lengths_orig"], "opt_len": c["lengths_opt"],
            })
    log = base / "logits" / "logits_compare.json"
    if log.exists():
        d = json.loads(log.read_text(encoding="utf-8"))
        np4 = d.get("np4_concurrent", {})
        for r in np4.get("requests", []):
            tk = r.get("topk") or {}
            rows.append({
                "experiment": "E3", "item": f"np4_queue{r['queue']}",
                "orig_vs_opt_equal": r.get("token_sequences_equal"),
                "orig_vs_opt_first_div": r.get("first_divergence"),
                "steps": r.get("steps"),
                "top1_agreement": tk.get("top1_agreement"),
                "topk_overlap_mean": tk.get("mean_topk_overlap"),
                "chosen_logprob_absdiff_mean": tk.get("chosen_logprob_mean_abs_diff"),
                "chosen_logprob_absdiff_max": tk.get("chosen_logprob_max_abs_diff"),
            })
        ctl = d.get("np1_control", {})
        tk = ctl.get("topk") or {}
        rows.append({"experiment": "E3", "item": "np1_t8_tb8_control",
                     "orig_vs_opt_equal": ctl.get("token_sequences_equal"),
                     "top1_agreement": tk.get("top1_agreement"),
                     "topk_overlap_mean": tk.get("mean_topk_overlap"),
                     "chosen_logprob_absdiff_mean": tk.get("chosen_logprob_mean_abs_diff")})
    for r in read_csv(base / "ppl" / "ppl_compare.csv"):
        rows.append({"experiment": "E4", "item": f"{r['condition_id']}_{r['implementation']}",
                     "orig_vs_opt_equal": None,
                     "ppl": r.get("ppl"), "kv_logged": f"{r.get('k_type_logged')}/{r.get('v_type_logged')}",
                     "fa_logged": r.get("flash_attn_logged"),
                     "status": r.get("status")})
    kvp = base / "ppl" / "kv_effectiveness.json"
    if kvp.exists():
        for r in json.loads(kvp.read_text(encoding="utf-8")):
            rows.append({"experiment": "E5", "item": f"{r['condition_id']}_{r['implementation']}",
                         "orig_vs_opt_equal": None, "ppl": r.get("ppl"),
                         "kv_logged": f"{r.get('k_type_logged')}/{r.get('v_type_logged')}",
                         "fa_logged": r.get("flash_attn_logged"),
                         "status": r.get("status")})
    return rows


def resource_summary(main):
    out = []
    grouped = {}
    for r in main:
        if r.get("error") not in (None, "", "None"):
            continue
        key = (r["scenario_id"], r["implementation"])
        grouped.setdefault(key, []).append(r)
    for (sid, side), rows in sorted(grouped.items()):
        def vals(k):
            return [num(r.get(k)) for r in rows if num(r.get(k)) is not None]
        out.append({
            "scenario_id": sid, "implementation": side, "n_windows": len(rows),
            "peak_rss_mib_max": max(vals("peak_rss_mib"), default=None),
            "peak_rss_mib_median": summarize(vals("peak_rss_mib")).get("median"),
            "peak_vram_mib_max": max(vals("peak_vram_mib"), default=None),
            "peak_vram_mib_median": summarize(vals("peak_vram_mib")).get("median"),
            "gpu_util_max": max(vals("gpu_util_max"), default=None),
            "gpu_power_max_w": max(vals("gpu_power_max_w"), default=None),
            "cpu_total_mean_median": summarize(vals("cpu_total_mean")).get("median"),
            "bg_cpu_percent_median": summarize(vals("bg_cpu_percent")).get("median"),
            "bg_mem_available_mb_median": summarize(vals("bg_mem_available_mb")).get("median"),
        })
    return out


def evidence_table(main_blk, abl_hyp, gen_rows, stab, quality_rows, corr):
    ev = []

    def add(claim, grade, evidence, note=""):
        ev.append({"claim": claim, "grade": grade, "evidence": evidence,
                   "note": note})

    a12 = (corr or {}).get("anchors") or {}
    add("多序列纯解码在 ORIG 中走 batch 线程池，在 OPT 中走 decode 线程池",
        "直接观测", "results/p5/correctness/raw/A3,A4,A5,A7,A9 的 LLAMA_POOL_DIAG 轨迹",
        "A1 单序列解码两版均走 decode 池；A2 显示上游 split_simple 记账 quirk")
    add("P4 补丁在多序列解码上提升聚合吞吐", "直接测量",
        "results/p5/main/window_metrics.csv 成对窗口（np2/np4）",
        "以配对中位比为效应量；np1 不适用")
    add("提升来自线程池路由而非 -t/-tb 配置", "直接测量",
        "results/p5/ablation/ablation_metrics.csv C3→C4 同配置对照",
        "-t/-tb 在 ORIG 中无法修复路由")
    add("收益随并发数增加", "直接测量", "main np1/np2/np4 成对比较",
        "np1 理论上不受影响")
    add("泛化到 0.6B/Q8/Q5/Q3/KV 量化/offload/长上下文", "直接测量/部分",
        "results/p5/generalization/*/window_metrics.csv",
        "D3 F16 与 D4 ngl0/99 复用 P5-B 同参数窗口")
    add("单请求默认配置无回退", "直接测量",
        "main np1 场景、A1/A12、稳定性首轮", "按配对区间与符号描述")
    add("输出质量不变", "直接测量/描述",
        "results/p5/quality/{generation,concurrent,logits,ppl}",
        "贪心解码逐 token 对照；线程数改变浮点归约顺序，logprob 差异只作描述")
    add("长时间运行稳定", "直接测量", "results/p5/stability/summary.json",
        "CPU 20 轮、CUDA 5 轮；记录 RSS/VRAM/温度")
    return ev


def execution_accounting():
    win = read_csv(P5 / "main" / "window_metrics.csv")
    req = read_csv(P5 / "main" / "request_metrics.csv")
    abl = ablation_rows()
    gen = (sum(len(read_csv(p)) for p in
               (P5 / "generalization").glob("*/window_metrics.csv"))
           if (P5 / "generalization").exists() else 0)
    stab = read_csv(P5 / "stability" / "request_metrics.csv")
    corr = (P5 / "correctness" / "raw").glob("A[0-9]*.json")
    quality_files = list((P5 / "quality").rglob("*.json")) if (P5 / "quality").exists() else []
    reuse_main = sum(1 for r in abl if r.get("source") == "reused_p5b")
    raw_abl = read_csv(P5 / "ablation" / "ablation_metrics.csv")
    rp = P5 / "ablation" / "ablation_metrics_rerun.csv"
    if rp.exists():
        raw_abl += read_csv(rp)
    offdesign = sum(1 for r in raw_abl
                    if CELL_SIDE.get(r.get("cell")) != r.get("implementation"))
    return {
        "main_windows": len(win),
        "main_requests": len(req),
        "main_failed_windows": sum(1 for r in win if r.get("error") not in (None, "", "None")),
        "ablation_windows": len(abl),
        "ablation_reused_from_main": reuse_main,
        "ablation_offdesign_windows_retained": offdesign,
        "generalization_rows": gen,
        "stability_rounds": len(stab),
        "correctness_scenarios": len(list(corr)),
        "quality_artifacts": len(quality_files),
        "aggregate_official_windows": len(win) + len(abl) + len(stab),
        "note": "reused rows are not counted as new independent windows",
    }


def p3_audit():
    items = [
        ("GPU Prefill 瓶颈归因", "已修正",
         "reports/p3/P3_E_KV_EXPERIMENT.md §E4；P3_FINAL_REPORT 第六章",
         "P3 将 GPU Prefill 归因改为计算/调度受限，量化只降低权重流量；CUDA 轮间 CV 高时不排序"),
        ("PPL KV/FA 生效证据", "部分修正，P5-E5 补充",
         "reports/p3/P3_FINAL_REPORT.md 第 267 行；results/p5/quality/ppl/kv_effectiveness.json",
         "P3 F2 未开 -v，用 E1 日志与 PPL 差异替代；P5 用四种 KV 组合的 -v 日志直接核实"),
        ("跨批次联合量化可比性", "已修正",
         "reports/p3/P3_G_JOINT_EXPERIMENT.md 第 10/24 行；P3_FINAL_REPORT §11.1",
         "限定同后端/深度/batch/线程配对批次，不跨批次拼接绝对值；复用保留 raw_file"),
        ("Pareto 支配与质量预算筛选的区别", "已修正",
         "reports/p3/P3_H_COMPREHENSIVE_ANALYSIS.md §3；P3_FINAL_REPORT 第十章",
         "Pareto 只用于支配判定；1/3/5% 预算为描述性场景，不是合格门禁"),
        ("推荐配置的质量证据对应关系", "已修正",
         "reports/p3/P3_FINAL_REPORT.md 第 454 行；results/p3/analysis/recommended_configurations.csv",
         "推荐逐项对到实测 PPL/吞吐行；Q2_K 明确仅作吞吐上限，不作质量推荐"),
        ("成功进程、失败尝试与未解决失败统计", "已修正",
         "reports/p3/P3_FINAL_REPORT.md §11.3/执行台账",
         "区分 702 个成功进程与首次生成 72/72 失败批次；失败保留并重跑；未解决问题单列"),
    ]
    return [{"item": i, "status": s, "evidence": e, "detail": d}
            for i, s, e, d in items]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    main = read_csv(P5 / "main" / "window_metrics.csv")
    tps, blk = main_summary(main)
    write_csv(OUT / "main_paired_windows.csv", tps)
    write_csv(OUT / "main_summary.csv", blk)
    lat = latency_rows(main)
    write_csv(OUT / "main_latency_pairs.csv", lat)
    effects = []
    for r in tps:
        effects.append({"scenario_id": r["scenario_id"], "pair_id": r["pair_id"],
                        "metric": "aggregate_output_throughput",
                        "orig": r["orig"], "opt": r["opt"],
                        "ratio_opt_over_orig": r["ratio_opt_over_orig"],
                        "change_pct": r["change_pct"], "reduction_pct": None})
    for r in lat:
        effects.append({"scenario_id": r["scenario_id"], "pair_id": r["pair_id"],
                        "metric": f"latency_{r['latency_metric']}",
                        "orig": r["orig"], "opt": r["opt"],
                        "ratio_opt_over_orig": r["opt"] / r["orig"] if r["orig"] else None,
                        "change_pct": r["change_pct"],
                        "reduction_pct": r["reduction_pct"]})
    write_csv(OUT / "paired_effects.csv", effects)
    cells, hyps = ablation_summary()
    write_csv(OUT / "ablation_cells.csv", cells)
    write_csv(OUT / "ablation_hypotheses.csv", hyps)
    abl_rows = ([{"kind": "cell", **c} for c in cells] +
                [{"kind": "hypothesis", **h} for h in hyps])
    for np_ in (1, 4):
        by_test = {h["test"]: h for h in hyps if h["parallel"] == np_}
        opt_cfg = by_test.get("interaction_opt_config", {}).get("median")
        h4 = by_test.get("H4_C1_over_C3", {}).get("median")
        if opt_cfg and h4:
            abl_rows.append({"kind": "interaction", "parallel": np_,
                             "test": "interaction_ratio",
                             "n": by_test["H4_C1_over_C3"].get("n"),
                             "median": opt_cfg * h4})
    abl_fields = []
    for r in abl_rows:
        for k in r:
            if k not in abl_fields:
                abl_fields.append(k)
    write_csv(OUT / "ablation_summary.csv", abl_rows, fields=abl_fields)
    gen = generalization_summary()
    write_csv(OUT / "generalization_summary.csv", gen)
    stab, dyn = stability_summary()
    write_csv(OUT / "stability_summary.csv", stab)
    q = quality_summary()
    write_csv(OUT / "quality_summary.csv", q, fields=[
        "experiment", "item", "orig_self_equal", "opt_self_equal",
        "orig_vs_opt_equal", "orig_vs_opt_first_div", "orig_len", "opt_len",
        "steps", "top1_agreement", "topk_overlap_mean",
        "chosen_logprob_absdiff_mean", "chosen_logprob_absdiff_max",
        "ppl", "kv_logged", "fa_logged", "status"])
    res = resource_summary(main)
    write_csv(OUT / "resource_summary.csv", res)
    corr_path = P5 / "correctness" / "summary.json"
    corr = json.loads(corr_path.read_text(encoding="utf-8")) if corr_path.exists() else None
    ev = evidence_table(blk, hyps, gen, stab, q, corr)
    write_csv(OUT / "evidence_summary.csv", ev)
    acc = execution_accounting()
    (OUT / "execution_accounting.json").write_text(
        json.dumps(acc, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / "p3_legacy_audit.json").write_text(
        json.dumps(p3_audit(), ensure_ascii=False, indent=1), encoding="utf-8")
    claims = []
    for b in blk:
        claims.append({
            "scope": "main", "condition": b["scenario_id"],
            "metric": "aggregate_output_throughput",
            "effect_ratio_median": b["ratio_median"],
            "ci95": [b["ci95_low"], b["ci95_high"]],
            "n_pairs": b["n_pairs"], "direction": b["pairs_positive"],
            "tpot_reduction_pct_median": b.get("tpot_reduction_pct_median"),
        })
    for h in hyps:
        claims.append({"scope": "ablation", "condition": f"np{h['parallel']}:{h['test']}",
                       "metric": "throughput_ratio", "effect_ratio_median": h["median"],
                       "n_pairs": h["n"], "direction": h["positive"]})
    for g in gen:
        claims.append({"scope": "generalization", "condition": g["condition_id"],
                       "metric": "aggregate_output_throughput",
                       "effect_ratio_median": g["ratio_median"],
                       "ci95": [g["ci95_low"], g["ci95_high"]],
                       "n_pairs": g["n_pairs"], "direction": g["pairs_positive"]})
    write_csv(OUT / "research_claims.csv", claims)
    (P5 / "summary").mkdir(parents=True, exist_ok=True)
    write_csv(P5 / "summary" / "research_claims.csv", claims)
    print(json.dumps({"main_conditions": len(blk), "ablation_tests": len(hyps),
                      "generalization": len(gen), "stability": len(stab),
                      "quality_rows": len(q), "execution": acc}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
